from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.matching.engine import MatchSubjectProfile, score_profiles
from app.models.auth import Helpdesk, User
from app.models.family import Family, Member
from app.models.matching import CandidateStatus, ClaimStatus, MatchCandidate, MatchClaim
from app.models.qr import QrTag, TagStatus
from app.models.report import FoundReport, MissingReport, PublicDisclosure, ReportStatus
from app.schemas.matching import (
    FamilyFoundCandidateSummary,
    FamilyMissingReportWithClaimIn,
    FamilyPreviewMatchesIn,
    MatchClaimOut,
    PublicAlertCandidateOut,
    PublicSearchIn,
    PublicSearchResponse,
    StaffMatchCandidateOut,
    StaffRegistrationCandidateOut,
    StaffRegistrationSearchIn,
)
from app.schemas.reports import FamilyMissingReportCreateIn
from app.services.qr_service import _verify_guardian_family_access
from app.services.report_service import create_family_missing_report

CANDIDATE_MIN_SCORE = 25.0
POTENTIAL_MATCH_THRESHOLD = 45.0
PUBLIC_MIN_SCORE = 30.0


def _missing_to_profile(db: Session, mr: MissingReport) -> MatchSubjectProfile:
    return MatchSubjectProfile(
        name=mr.subject_name,
        approx_age=mr.approx_age,
        gender=mr.gender,
        language=mr.preferred_lang,
        zone=mr.last_seen_zone,
        event_time=mr.last_seen_at,
        clothing=mr.clothing_desc,
        identifying_desc=mr.identifying_desc,
        member_id=str(mr.member_id) if mr.member_id else None,
    )


def _found_to_profile(db: Session, fr: FoundReport) -> MatchSubjectProfile:
    linked_member_id: str | None = str(fr.confirmed_member_id) if fr.confirmed_member_id else None
    if not linked_member_id and fr.scanned_qr_tag_id:
        tag = db.execute(select(QrTag).where(QrTag.id == fr.scanned_qr_tag_id)).scalar_one_or_none()
        if tag and tag.active_member_id:
            linked_member_id = str(tag.active_member_id)

    return MatchSubjectProfile(
        name=fr.observed_name,
        approx_age=fr.approx_age,
        gender=fr.gender,
        language=fr.spoken_lang,
        zone=fr.found_zone,
        event_time=fr.found_at,
        clothing=fr.clothing_desc,
        identifying_desc=fr.identifying_desc,
        member_id=linked_member_id,
    )


def _upsert_candidate(
    db: Session,
    *,
    mr: MissingReport,
    fr: FoundReport,
) -> MatchCandidate | None:
    result = score_profiles(
        _missing_to_profile(db, mr),
        _found_to_profile(db, fr),
        missing_is_earlier=True,
    )
    if result.score < CANDIDATE_MIN_SCORE:
        return None

    existing = db.execute(
        select(MatchCandidate).where(
            MatchCandidate.missing_report_id == mr.id,
            MatchCandidate.found_report_id == fr.id,
        )
    ).scalar_one_or_none()

    if existing is not None:
        if existing.status in (CandidateStatus.ACCEPTED, CandidateStatus.REJECTED):
            return existing
        existing.score = result.score
        existing.evidence_coverage = result.evidence_coverage
        existing.matched_fields = result.matched_fields
        existing.conflicting_fields = result.conflicting_fields
        existing.explanation = result.explanation
        cand = existing
    else:
        cand = MatchCandidate(
            event_id=mr.event_id,
            missing_report_id=mr.id,
            found_report_id=fr.id,
            score=result.score,
            evidence_coverage=result.evidence_coverage,
            matched_fields=result.matched_fields,
            conflicting_fields=result.conflicting_fields,
            explanation=result.explanation,
            status=CandidateStatus.SUGGESTED,
        )
        db.add(cand)

    if result.score >= POTENTIAL_MATCH_THRESHOLD:
        if mr.status in (ReportStatus.OPEN, ReportStatus.SEARCHING):
            mr.status = ReportStatus.POTENTIAL_MATCH
        if fr.status in (ReportStatus.OPEN, ReportStatus.SEARCHING):
            fr.status = ReportStatus.POTENTIAL_MATCH

    return cand


def sync_candidates_for_missing_report(db: Session, mr: MissingReport) -> list[MatchCandidate]:
    if mr.status in (ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED):
        return []
    found_reports = db.execute(
        select(FoundReport).where(
            FoundReport.event_id == mr.event_id,
            FoundReport.status.notin_(
                [ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED]
            ),
        )
    ).scalars().all()
    created_or_updated: list[MatchCandidate] = []
    for fr in found_reports:
        cand = _upsert_candidate(db, mr=mr, fr=fr)
        if cand is not None:
            created_or_updated.append(cand)
    db.commit()
    return created_or_updated


def sync_candidates_for_found_report(db: Session, fr: FoundReport) -> list[MatchCandidate]:
    if fr.status in (ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED):
        return []
    missing_reports = db.execute(
        select(MissingReport).where(
            MissingReport.event_id == fr.event_id,
            MissingReport.status.notin_(
                [ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED]
            ),
        )
    ).scalars().all()
    created_or_updated: list[MatchCandidate] = []
    for mr in missing_reports:
        cand = _upsert_candidate(db, mr=mr, fr=fr)
        if cand is not None:
            created_or_updated.append(cand)
    db.commit()
    return created_or_updated


def recompute_all_candidates(db: Session, event_id: uuid.UUID | None = None) -> int:
    mr_stmt = select(MissingReport).where(
        MissingReport.status.notin_(
            [ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED]
        )
    )
    if event_id:
        mr_stmt = mr_stmt.where(MissingReport.event_id == event_id)
    missing_reports = db.execute(mr_stmt).scalars().all()

    count = 0
    for mr in missing_reports:
        cands = sync_candidates_for_missing_report(db, mr)
        count += len(cands)
    return count


def public_search_disclosed_missing(db: Session, payload: PublicSearchIn) -> PublicSearchResponse:
    # CRITICAL PRIVACY FILTER: SQL pre-filters exclusively on active PublicDisclosure
    # joined with active MissingReport before any scoring or counting occurs.
    rows = db.execute(
        select(PublicDisclosure, MissingReport)
        .join(MissingReport, PublicDisclosure.missing_report_id == MissingReport.id)
        .where(
            PublicDisclosure.is_active.is_(True),
            MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
        )
    ).all()

    query_profile = MatchSubjectProfile(
        name=payload.observed_name,
        approx_age=payload.approx_age,
        gender=payload.gender,
        language=payload.language,
        zone=payload.found_zone,
        clothing=payload.clothing_desc,
        identifying_desc=payload.identifying_desc,
    )

    scored: list[PublicAlertCandidateOut] = []
    for disc, mr in rows:
        target_profile = MatchSubjectProfile(
            name=mr.subject_name if disc.display_name_approved else None,
            approx_age=mr.approx_age,
            gender=mr.gender,
            language=mr.preferred_lang,
            zone=disc.last_seen_zone,
            clothing=disc.redacted_summary,
        )
        res = score_profiles(target_profile, query_profile, missing_is_earlier=False)
        if res.score >= PUBLIC_MIN_SCORE:
            scored.append(
                PublicAlertCandidateOut(
                    public_disclosure_id=disc.id,
                    public_alias=disc.public_alias,
                    display_name=mr.subject_name if disc.display_name_approved else None,
                    approx_age_range=disc.approx_age_range,
                    last_seen_zone=disc.last_seen_zone,
                    redacted_summary=disc.redacted_summary,
                    score=res.score,
                    evidence_coverage=res.evidence_coverage,
                    matched_fields=res.matched_fields,
                    explanation=res.explanation,
                )
            )

    scored.sort(key=lambda item: item.score, reverse=True)
    top_items = scored[: payload.top_k]

    if not top_items:
        guidance = (
            "No approved public alert matches your description right now. "
            "Please submit a safe found tip below and bring the person to the nearest designated helpdesk."
        )
    else:
        guidance = (
            "These are approved public alerts only. Scores are heuristic hints—please send a found tip "
            "and escort the person to a staffed helpdesk for officer verification."
        )

    return PublicSearchResponse(candidates=top_items, neutral_guidance=guidance)


def staff_search_registrations(
    db: Session, payload: StaffRegistrationSearchIn
) -> list[StaffRegistrationCandidateOut]:
    stmt = (
        select(Member, Family)
        .join(Family, Member.family_id == Family.id)
        .where(Member.deleted_at.is_(None))
    )
    if payload.event_id:
        stmt = stmt.where(Family.event_id == payload.event_id)
    rows = db.execute(stmt).all()

    query_profile = MatchSubjectProfile(
        name=payload.query_name,
        approx_age=payload.approx_age,
        gender=payload.gender,
        language=payload.language,
        clothing=payload.clothing_desc,
        identifying_desc=payload.identifying_desc,
    )

    results: list[StaffRegistrationCandidateOut] = []
    for member, family in rows:
        member_profile = MatchSubjectProfile(
            name=member.full_name,
            approx_age=member.approx_age,
            gender=member.gender,
            language=member.preferred_lang,
            clothing=member.event_clothing,
            identifying_desc=member.identifying_desc,
        )
        res = score_profiles(member_profile, query_profile, missing_is_earlier=False)
        if res.score >= CANDIDATE_MIN_SCORE:
            active_tag = db.execute(
                select(QrTag).where(QrTag.active_member_id == member.id, QrTag.status == TagStatus.ASSIGNED)
            ).scalar_one_or_none()
            results.append(
                StaffRegistrationCandidateOut(
                    member_id=member.id,
                    family_id=family.id,
                    family_ref=family.family_ref,
                    full_name=member.full_name,
                    approx_age=member.approx_age,
                    gender=member.gender,
                    preferred_lang=member.preferred_lang,
                    event_clothing=member.event_clothing,
                    active_tag_ref=active_tag.printable_ref if active_tag else None,
                    score=res.score,
                    evidence_coverage=res.evidence_coverage,
                    matched_fields=res.matched_fields,
                    conflicting_fields=res.conflicting_fields,
                    explanation=res.explanation,
                )
            )

    results.sort(key=lambda item: item.score, reverse=True)
    return results[: payload.top_k]


def family_preview_found_candidates(
    db: Session,
    *,
    guardian_user: User,
    payload: FamilyPreviewMatchesIn,
) -> list[FamilyFoundCandidateSummary]:
    member = db.execute(
        select(Member).where(Member.id == payload.member_id, Member.deleted_at.is_(None))
    ).scalar_one_or_none()
    if member is None:
        raise AppError("MEMBER_NOT_FOUND", "Family member not found", status_code=404)
    family = _verify_guardian_family_access(db, family_id=member.family_id, user=guardian_user, require_manage=True)

    found_rows = db.execute(
        select(FoundReport, Helpdesk)
        .join(Helpdesk, FoundReport.current_helpdesk_id == Helpdesk.id)
        .where(
            FoundReport.event_id == family.event_id,
            FoundReport.status.notin_(
                [ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED]
            ),
        )
    ).all()

    missing_profile = MatchSubjectProfile(
        name=member.full_name,
        approx_age=member.approx_age,
        gender=member.gender,
        language=member.preferred_lang,
        zone=payload.last_seen_zone,
        event_time=payload.last_seen_at or datetime.now(timezone.utc),
        clothing=payload.clothing_desc or member.event_clothing,
        identifying_desc=payload.identifying_desc or member.identifying_desc,
        member_id=str(member.id),
    )

    summaries: list[FamilyFoundCandidateSummary] = []
    for fr, desk in found_rows:
        res = score_profiles(missing_profile, _found_to_profile(db, fr), missing_is_earlier=True)
        if res.score >= CANDIDATE_MIN_SCORE:
            summaries.append(
                FamilyFoundCandidateSummary(
                    found_report_id=fr.id,
                    report_ref=fr.report_ref,
                    found_zone=fr.found_zone,
                    found_at=fr.found_at,
                    helpdesk_name=desk.name,
                    approx_age=fr.approx_age,
                    clothing_summary=fr.clothing_desc,
                    score=res.score,
                    evidence_coverage=res.evidence_coverage,
                    matched_fields=res.matched_fields,
                    conflicting_fields=res.conflicting_fields,
                    explanation=res.explanation,
                )
            )

    summaries.sort(key=lambda item: item.score, reverse=True)
    return summaries[: payload.top_k]


def create_family_missing_with_optional_claim(
    db: Session,
    *,
    guardian_user: User,
    payload: FamilyMissingReportWithClaimIn,
) -> tuple[MissingReport, MatchClaim | None]:
    # Create missing report (handles ownership, idempotency, and duplicate checks)
    mr = create_family_missing_report(
        db,
        guardian_user=guardian_user,
        payload=FamilyMissingReportCreateIn(
            member_id=payload.member_id,
            last_seen_zone=payload.last_seen_zone,
            last_seen_at=payload.last_seen_at,
            clothing_desc=payload.clothing_desc,
            identifying_desc=payload.identifying_desc,
            notes=payload.notes,
            client_request_id=payload.client_request_id,
        ),
    )

    sync_candidates_for_missing_report(db, mr)
    claim: MatchClaim | None = None

    if payload.selected_found_report_id is not None:
        fr = db.execute(
            select(FoundReport).where(FoundReport.id == payload.selected_found_report_id)
        ).scalar_one_or_none()
        if fr is None or fr.event_id != mr.event_id:
            raise AppError("FOUND_REPORT_NOT_FOUND", "Selected found report not found", status_code=404)
        if fr.status in (ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED):
            raise AppError("FOUND_REPORT_UNAVAILABLE", "Selected found report is already linked or closed", status_code=409)

        cand = db.execute(
            select(MatchCandidate).where(
                MatchCandidate.missing_report_id == mr.id,
                MatchCandidate.found_report_id == fr.id,
            )
        ).scalar_one_or_none()
        if cand is None:
            res = score_profiles(_missing_to_profile(db, mr), _found_to_profile(db, fr), missing_is_earlier=True)
            cand = MatchCandidate(
                event_id=mr.event_id,
                missing_report_id=mr.id,
                found_report_id=fr.id,
                score=res.score,
                evidence_coverage=res.evidence_coverage,
                matched_fields=res.matched_fields,
                conflicting_fields=res.conflicting_fields,
                explanation=res.explanation,
                status=CandidateStatus.CLAIMED,
            )
            db.add(cand)
            db.flush()
        else:
            cand.status = CandidateStatus.CLAIMED

        claim = MatchClaim(
            match_candidate_id=cand.id,
            missing_report_id=mr.id,
            found_report_id=fr.id,
            claimed_by_user_id=guardian_user.id,
            claim_notes=payload.claim_notes,
            status=ClaimStatus.PENDING,
            created_at=datetime.now(timezone.utc),
        )
        db.add(claim)
        mr.status = ReportStatus.POTENTIAL_MATCH
        # Note: fr remains searchable/available to other investigations until Officer verifies & links
        db.commit()
        db.refresh(claim)
        db.refresh(mr)

    return mr, claim


def create_family_match_claim(
    db: Session,
    *,
    guardian_user: User,
    missing_report_id: uuid.UUID,
    found_report_id: uuid.UUID,
    claim_notes: str | None,
) -> MatchClaim:
    mr = db.execute(select(MissingReport).where(MissingReport.id == missing_report_id)).scalar_one_or_none()
    if mr is None or mr.family_id is None:
        raise AppError("MISSING_REPORT_NOT_FOUND", "Missing report not found", status_code=404)
    _verify_guardian_family_access(db, family_id=mr.family_id, user=guardian_user, require_manage=True)

    fr = db.execute(select(FoundReport).where(FoundReport.id == found_report_id)).scalar_one_or_none()
    if fr is None or fr.event_id != mr.event_id:
        raise AppError("FOUND_REPORT_NOT_FOUND", "Found report not found", status_code=404)
    if fr.status in (ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED):
        raise AppError("FOUND_REPORT_UNAVAILABLE", "Found report is no longer available", status_code=409)

    existing_pending = db.execute(
        select(MatchClaim).where(
            MatchClaim.missing_report_id == mr.id,
            MatchClaim.found_report_id == fr.id,
            MatchClaim.status == ClaimStatus.PENDING,
        )
    ).scalar_one_or_none()
    if existing_pending is not None:
        return existing_pending

    cand = db.execute(
        select(MatchCandidate).where(
            MatchCandidate.missing_report_id == mr.id,
            MatchCandidate.found_report_id == fr.id,
        )
    ).scalar_one_or_none()
    if cand is None:
        res = score_profiles(_missing_to_profile(db, mr), _found_to_profile(db, fr), missing_is_earlier=True)
        cand = MatchCandidate(
            event_id=mr.event_id,
            missing_report_id=mr.id,
            found_report_id=fr.id,
            score=res.score,
            evidence_coverage=res.evidence_coverage,
            matched_fields=res.matched_fields,
            conflicting_fields=res.conflicting_fields,
            explanation=res.explanation,
            status=CandidateStatus.CLAIMED,
        )
        db.add(cand)
        db.flush()
    else:
        cand.status = CandidateStatus.CLAIMED

    claim = MatchClaim(
        match_candidate_id=cand.id,
        missing_report_id=mr.id,
        found_report_id=fr.id,
        claimed_by_user_id=guardian_user.id,
        claim_notes=claim_notes,
        status=ClaimStatus.PENDING,
        created_at=datetime.now(timezone.utc),
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return claim


def list_staff_match_candidates(
    db: Session,
    *,
    status: CandidateStatus | None = None,
) -> list[StaffMatchCandidateOut]:
    stmt = (
        select(MatchCandidate, MissingReport, FoundReport)
        .join(MissingReport, MatchCandidate.missing_report_id == MissingReport.id)
        .join(FoundReport, MatchCandidate.found_report_id == FoundReport.id)
        .order_by(MatchCandidate.score.desc(), MatchCandidate.created_at.desc())
    )
    if status:
        stmt = stmt.where(MatchCandidate.status == status)
    rows = db.execute(stmt).all()

    out: list[StaffMatchCandidateOut] = []
    for cand, mr, fr in rows:
        claims = db.execute(
            select(MatchClaim).where(
                MatchClaim.missing_report_id == mr.id,
                MatchClaim.found_report_id == fr.id,
            )
        ).scalars().all()
        out.append(
            StaffMatchCandidateOut(
                id=cand.id,
                missing_report_id=mr.id,
                missing_report_ref=mr.report_ref,
                missing_subject_name=mr.subject_name,
                missing_zone=mr.last_seen_zone,
                missing_status=mr.status,
                found_report_id=fr.id,
                found_report_ref=fr.report_ref,
                found_observed_name=fr.observed_name,
                found_zone=fr.found_zone,
                found_status=fr.status,
                found_identity_status=fr.identity_status,
                found_custody_status=fr.custody_status,
                score=cand.score,
                evidence_coverage=cand.evidence_coverage,
                matched_fields=cand.matched_fields,
                conflicting_fields=cand.conflicting_fields,
                explanation=cand.explanation,
                status=cand.status,
                claims=[MatchClaimOut.model_validate(c) for c in claims],
            )
        )
    return out
