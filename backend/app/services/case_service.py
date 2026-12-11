from datetime import datetime, timezone
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.logger import record_audit_log
from app.core.errors import AppError
from app.models.ops import NotificationPriority
from app.notifications.service import notify_family_guardians
from app.realtime.hub import realtime_hub
from app.models.auth import Helpdesk, User, UserRole
from app.models.case import (
    CaseAssignment,
    CaseEvent,
    CaseNote,
    CaseStatus,
    ReunificationCase,
    VerificationOutcome,
    VerificationRecord,
)
from app.models.family import FamilyGuardian
from app.models.matching import CandidateStatus, ClaimStatus, MatchCandidate, MatchClaim
from app.models.report import (
    CustodyStatus,
    FoundReport,
    IdentityStatus,
    MissingReport,
    PublicDisclosure,
    ReportStatus,
)
from app.schemas.cases import (
    CaseAssignIn,
    CaseHandoverIn,
    CaseVerifyIn,
    FamilyCaseSummaryOut,
    MatchReviewIn,
    ReunificationCaseDetailOut,
    ReunificationCaseOut,
)
from app.schemas.reports import StaffMissingCaseCloseIn
from app.security.deps import assert_helpdesk_scope
from app.services.qr_service import get_family_contact_context, verify_parent_handover_credentials

_WEAK_ONLY_METHODS = {"OTP_ONLY", "QR_ONLY", "PHONE_ONLY"}


def _refresh_report_search_status(db: Session, mr: MissingReport | None, fr: FoundReport) -> None:
    if mr is not None and mr.status not in (ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED):
        has_active_cand = db.execute(
            select(MatchCandidate.id).where(
                MatchCandidate.missing_report_id == mr.id,
                MatchCandidate.status.in_([CandidateStatus.SUGGESTED, CandidateStatus.CLAIMED]),
            ).limit(1)
        ).scalar_one_or_none()
        mr.status = ReportStatus.POTENTIAL_MATCH if has_active_cand else ReportStatus.SEARCHING

    if fr.status not in (ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED):
        has_active_cand_fr = db.execute(
            select(MatchCandidate.id).where(
                MatchCandidate.found_report_id == fr.id,
                MatchCandidate.status.in_([CandidateStatus.SUGGESTED, CandidateStatus.CLAIMED]),
            ).limit(1)
        ).scalar_one_or_none()
        fr.status = ReportStatus.POTENTIAL_MATCH if has_active_cand_fr else ReportStatus.SEARCHING


def review_match_candidate(
    db: Session,
    *,
    officer_user: User,
    candidate_id: uuid.UUID,
    payload: MatchReviewIn,
) -> tuple[MatchCandidate, ReunificationCase | None]:
    now = datetime.now(timezone.utc)
    cand = db.execute(
        select(MatchCandidate).where(MatchCandidate.id == candidate_id).with_for_update()
    ).scalar_one_or_none()
    if cand is None:
        raise AppError("CANDIDATE_NOT_FOUND", "Match candidate not found", status_code=404)

    mr = db.execute(
        select(MissingReport).where(MissingReport.id == cand.missing_report_id).with_for_update()
    ).scalar_one()
    fr = db.execute(
        select(FoundReport).where(FoundReport.id == cand.found_report_id).with_for_update()
    ).scalar_one()

    if payload.decision == "REJECT":
        if not payload.reason or len(payload.reason.strip()) < 3:
            raise AppError("REASON_REQUIRED", "Rejection reason is required", status_code=422)
        cand.status = CandidateStatus.REJECTED
        cand.reviewed_by_user_id = officer_user.id
        cand.rejection_reason = payload.reason.strip()

        claims = db.execute(
            select(MatchClaim).where(
                MatchClaim.missing_report_id == mr.id,
                MatchClaim.found_report_id == fr.id,
                MatchClaim.status == ClaimStatus.PENDING,
            )
        ).scalars().all()
        for cl in claims:
            cl.status = ClaimStatus.REJECTED
            cl.reviewed_by_user_id = officer_user.id
            cl.review_reason = payload.reason.strip()
            cl.reviewed_at = now

        _refresh_report_search_status(db, mr, fr)
        record_audit_log(
            db,
            actor=officer_user,
            action="CANDIDATE_REJECTED",
            entity_type="match_candidate",
            entity_id=cand.id,
            metadata={"missing_report_ref": mr.report_ref, "found_report_ref": fr.report_ref, "reason": payload.reason.strip()},
        )
        db.commit()
        db.refresh(cand)
        return cand, None

    # ACCEPT -> transactional linking into ReunificationCase
    unavailable_statuses = {
        ReportStatus.LINKED,
        ReportStatus.VERIFICATION_PENDING,
        ReportStatus.REUNITED,
        ReportStatus.CLOSED,
    }
    if mr.status in unavailable_statuses or fr.status in unavailable_statuses:
        raise AppError(
            "REPORT_ALREADY_LINKED",
            "One or both reports are already linked to an active case or closed",
            status_code=409,
        )

    existing_active_case = db.execute(
        select(ReunificationCase).where(
            ReunificationCase.status != CaseStatus.CANCELLED,
            (ReunificationCase.missing_report_id == mr.id) | (ReunificationCase.found_report_id == fr.id),
        )
    ).scalar_one_or_none()
    if existing_active_case is not None:
        raise AppError(
            "ACTIVE_CASE_EXISTS",
            f"Report is already linked to active case {existing_active_case.case_ref}",
            status_code=409,
        )

    cand.status = CandidateStatus.ACCEPTED
    cand.reviewed_by_user_id = officer_user.id

    claims = db.execute(
        select(MatchClaim).where(
            MatchClaim.missing_report_id == mr.id,
            MatchClaim.found_report_id == fr.id,
            MatchClaim.status == ClaimStatus.PENDING,
        )
    ).scalars().all()
    for cl in claims:
        cl.status = ClaimStatus.ACCEPTED
        cl.reviewed_by_user_id = officer_user.id
        cl.review_reason = payload.reason or "Accepted by verifying officer"
        cl.reviewed_at = now

    mr.status = ReportStatus.VERIFICATION_PENDING
    mr.version += 1
    fr.status = ReportStatus.VERIFICATION_PENDING
    fr.identity_status = IdentityStatus.LINKED
    fr.confirmed_member_id = mr.member_id
    fr.version += 1

    desk_id = payload.helpdesk_id or fr.current_helpdesk_id
    case = ReunificationCase(
        event_id=mr.event_id,
        case_ref=f"RC-{secrets.token_hex(3).upper()}",
        missing_report_id=mr.id,
        found_report_id=fr.id,
        member_id=mr.member_id,
        origin_helpdesk_id=fr.receiving_helpdesk_id,
        current_helpdesk_id=desk_id,
        assigned_officer_id=officer_user.id,
        status=CaseStatus.VERIFICATION_PENDING,
        version=1,
    )
    db.add(case)
    db.flush()

    db.add(
        CaseEvent(
            case_id=case.id,
            actor_user_id=officer_user.id,
            event_type="CASE_LINKED",
            from_state=None,
            to_state=CaseStatus.VERIFICATION_PENDING.value,
            reason=payload.reason or f"Linked {mr.report_ref} and {fr.report_ref}",
            event_metadata={"candidate_score": cand.score},
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=officer_user,
        helpdesk_id=desk_id,
        action="CASE_LINKED",
        entity_type="reunification_case",
        entity_id=case.id,
        metadata={"case_ref": case.case_ref, "missing_ref": mr.report_ref, "found_ref": fr.report_ref},
    )
    db.commit()
    db.refresh(cand)
    db.refresh(case)
    realtime_hub.publish_sync(
        event_type="case.linked",
        payload={"case_id": str(case.id), "case_ref": case.case_ref, "status": case.status.value},
        helpdesk_ids=[case.current_helpdesk_id],
    )
    return cand, case


def create_case_from_found_report(
    db: Session,
    *,
    staff_user: User,
    found_report_id: uuid.UUID,
    notes: str | None,
) -> ReunificationCase:
    now = datetime.now(timezone.utc)
    fr = db.execute(
        select(FoundReport).where(FoundReport.id == found_report_id).with_for_update()
    ).scalar_one_or_none()
    if fr is None:
        raise AppError("FOUND_REPORT_NOT_FOUND", "Found report not found", status_code=404)

    assert_helpdesk_scope(db, staff_user, fr.current_helpdesk_id)

    if fr.status in (ReportStatus.LINKED, ReportStatus.VERIFICATION_PENDING, ReportStatus.REUNITED, ReportStatus.CLOSED):
        raise AppError("FOUND_REPORT_UNAVAILABLE", "Found report is already linked or closed", status_code=409)

    existing_active = db.execute(
        select(ReunificationCase).where(
            ReunificationCase.found_report_id == fr.id,
            ReunificationCase.status != CaseStatus.CANCELLED,
        )
    ).scalar_one_or_none()
    if existing_active is not None:
        raise AppError("ACTIVE_CASE_EXISTS", f"Active case {existing_active.case_ref} already exists", status_code=409)

    fr.status = ReportStatus.VERIFICATION_PENDING
    fr.version += 1

    case = ReunificationCase(
        event_id=fr.event_id,
        case_ref=f"RC-{secrets.token_hex(3).upper()}",
        missing_report_id=None,
        found_report_id=fr.id,
        member_id=fr.confirmed_member_id,
        origin_helpdesk_id=fr.receiving_helpdesk_id,
        current_helpdesk_id=fr.current_helpdesk_id,
        assigned_officer_id=staff_user.id if staff_user.role == UserRole.OFFICER else None,
        status=CaseStatus.VERIFICATION_PENDING,
        version=1,
    )
    db.add(case)
    db.flush()

    if notes:
        db.add(
            CaseNote(
                case_id=case.id,
                author_user_id=staff_user.id,
                helpdesk_id=fr.current_helpdesk_id,
                note_text=notes,
                is_internal=True,
                created_at=now,
            )
        )
    db.add(
        CaseEvent(
            case_id=case.id,
            actor_user_id=staff_user.id,
            event_type="CASE_INITIATED_FROM_FOUND",
            from_state=None,
            to_state=CaseStatus.VERIFICATION_PENDING.value,
            reason=notes or f"Initiated from found report {fr.report_ref}",
            event_metadata={},
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=staff_user,
        helpdesk_id=fr.current_helpdesk_id,
        action="CASE_INITIATED_FROM_FOUND",
        entity_type="reunification_case",
        entity_id=case.id,
        metadata={"case_ref": case.case_ref, "found_ref": fr.report_ref},
    )
    db.commit()
    db.refresh(case)
    realtime_hub.publish_sync(
        event_type="case.created",
        payload={"case_id": str(case.id), "case_ref": case.case_ref, "status": case.status.value},
        helpdesk_ids=[case.current_helpdesk_id],
    )
    return case


def verify_case(
    db: Session,
    *,
    officer_user: User,
    case_id: uuid.UUID,
    payload: CaseVerifyIn,
) -> tuple[ReunificationCase, VerificationRecord]:
    if payload.verification_method.strip().upper() in _WEAK_ONLY_METHODS:
        raise AppError(
            "INSUFFICIENT_VERIFICATION_METHOD",
            "OTP, QR possession, or phone number alone is insufficient for handover verification",
            status_code=422,
        )

    now = datetime.now(timezone.utc)
    case = db.execute(
        select(ReunificationCase).where(ReunificationCase.id == case_id).with_for_update()
    ).scalar_one_or_none()
    if case is None:
        raise AppError("CASE_NOT_FOUND", "Reunification case not found", status_code=404)

    if case.status != CaseStatus.VERIFICATION_PENDING:
        raise AppError(
            "INVALID_CASE_STATE",
            f"Case must be VERIFICATION_PENDING to verify (current: {case.status.value})",
            status_code=409,
        )

    fr = db.execute(select(FoundReport).where(FoundReport.id == case.found_report_id).with_for_update()).scalar_one()
    mr = (
        db.execute(select(MissingReport).where(MissingReport.id == case.missing_report_id).with_for_update()).scalar_one()
        if case.missing_report_id
        else None
    )

    desk_id = payload.helpdesk_id or case.current_helpdesk_id
    ver = VerificationRecord(
        case_id=case.id,
        verifying_officer_id=officer_user.id,
        helpdesk_id=desk_id,
        verification_method=payload.verification_method.strip(),
        evidence_summary=payload.evidence_summary.strip(),
        outcome=payload.outcome,
        notes=payload.notes,
        verified_at=now,
    )
    db.add(ver)

    prev_state = case.status.value
    if payload.outcome == VerificationOutcome.APPROVED:
        case.status = CaseStatus.APPROVED
        case.assigned_officer_id = officer_user.id
        case.version += 1
        fr.identity_status = IdentityStatus.VERIFIED
        fr.version += 1
    elif payload.outcome == VerificationOutcome.REJECTED:
        case.status = CaseStatus.CANCELLED
        case.version += 1
        fr.status = ReportStatus.SEARCHING
        fr.identity_status = IdentityStatus.PARTIAL if fr.scanned_qr_tag_id else IdentityStatus.UNKNOWN
        fr.confirmed_member_id = None
        fr.version += 1
        if mr is not None:
            mr.status = ReportStatus.SEARCHING
            mr.version += 1
        _refresh_report_search_status(db, mr, fr)

    db.add(
        CaseEvent(
            case_id=case.id,
            actor_user_id=officer_user.id,
            event_type=f"VERIFICATION_{payload.outcome.value}",
            from_state=prev_state,
            to_state=case.status.value,
            reason=payload.notes or payload.evidence_summary[:200],
            event_metadata={"method": payload.verification_method.strip()},
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=officer_user,
        helpdesk_id=desk_id,
        action=f"CASE_VERIFICATION_{payload.outcome.value}",
        entity_type="reunification_case",
        entity_id=case.id,
        metadata={"case_ref": case.case_ref, "method": payload.verification_method.strip()},
    )
    db.commit()
    db.refresh(case)
    db.refresh(ver)
    return case, ver


def complete_handover(
    db: Session,
    *,
    officer_user: User,
    case_id: uuid.UUID,
    payload: CaseHandoverIn,
) -> ReunificationCase:
    now = datetime.now(timezone.utc)
    case = db.execute(
        select(ReunificationCase).where(ReunificationCase.id == case_id).with_for_update()
    ).scalar_one_or_none()
    if case is None:
        raise AppError("CASE_NOT_FOUND", "Reunification case not found", status_code=404)

    if case.status != CaseStatus.APPROVED:
        raise AppError(
            "HANDOVER_NOT_AUTHORIZED",
            f"Handover requires APPROVED verification status (current: {case.status.value})",
            status_code=409,
        )

    ver = db.execute(
        select(VerificationRecord)
        .where(
            VerificationRecord.case_id == case.id,
            VerificationRecord.outcome == VerificationOutcome.APPROVED,
        )
        .order_by(VerificationRecord.verified_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if ver is None:
        raise AppError("VERIFICATION_RECORD_MISSING", "Approved verification record not found", status_code=409)

    ver.handover_recipient_name = payload.handover_recipient_name.strip()
    ver.handover_recipient_rel = payload.handover_recipient_rel.strip()
    ver.handover_at = now
    if payload.notes:
        ver.notes = f"{ver.notes or ''}\nHandover: {payload.notes}".strip()

    prev_state = case.status.value
    case.status = CaseStatus.CLOSED if payload.close_case else CaseStatus.REUNITED
    case.closed_at = now if payload.close_case else None
    case.version += 1

    fr = db.execute(select(FoundReport).where(FoundReport.id == case.found_report_id).with_for_update()).scalar_one()
    fr.custody_status = CustodyStatus.RELEASED
    fr.status = ReportStatus.CLOSED
    fr.version += 1

    if case.missing_report_id:
        mr = db.execute(select(MissingReport).where(MissingReport.id == case.missing_report_id).with_for_update()).scalar_one()
        mr.status = ReportStatus.CLOSED
        mr.version += 1
        disc = db.execute(
            select(PublicDisclosure).where(PublicDisclosure.missing_report_id == mr.id)
        ).scalar_one_or_none()
        if disc and disc.is_active:
            disc.is_active = False
            disc.revoked_at = now

    db.add(
        CaseEvent(
            case_id=case.id,
            actor_user_id=officer_user.id,
            event_type="HANDOVER_COMPLETED",
            from_state=prev_state,
            to_state=case.status.value,
            reason=f"Handed over to {ver.handover_recipient_name} ({ver.handover_recipient_rel})",
            event_metadata={"recipient_rel": ver.handover_recipient_rel},
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=officer_user,
        helpdesk_id=case.current_helpdesk_id,
        action="CASE_HANDOVER_COMPLETED",
        entity_type="reunification_case",
        entity_id=case.id,
        metadata={"case_ref": case.case_ref, "recipient_rel": ver.handover_recipient_rel},
    )
    if case.missing_report_id:
        mr_for_notif = db.execute(select(MissingReport).where(MissingReport.id == case.missing_report_id)).scalar_one_or_none()
        if mr_for_notif and mr_for_notif.family_id:
            notify_family_guardians(
                db,
                family_id=mr_for_notif.family_id,
                event_id=case.event_id,
                category="CASE_REUNITED",
                priority=NotificationPriority.HIGH,
                title_key="notif.handover_done",
                body_params={"case_ref": case.case_ref},
                case_ref=case.case_ref,
                entity_type="reunification_case",
                entity_id=str(case.id),
            )
    db.commit()
    db.refresh(case)
    realtime_hub.publish_sync(
        event_type="case.handover",
        payload={"case_id": str(case.id), "case_ref": case.case_ref, "status": case.status.value},
        helpdesk_ids=[case.current_helpdesk_id],
    )
    return case


def unlink_case(
    db: Session,
    *,
    officer_user: User,
    case_id: uuid.UUID,
    reason: str,
) -> ReunificationCase:
    now = datetime.now(timezone.utc)
    case = db.execute(
        select(ReunificationCase).where(ReunificationCase.id == case_id).with_for_update()
    ).scalar_one_or_none()
    if case is None:
        raise AppError("CASE_NOT_FOUND", "Reunification case not found", status_code=404)
    if case.status in (CaseStatus.REUNITED, CaseStatus.CLOSED, CaseStatus.CANCELLED):
        raise AppError("CASE_CANNOT_UNLINK", f"Cannot unlink case in status {case.status.value}", status_code=409)

    prev_state = case.status.value
    case.status = CaseStatus.CANCELLED
    case.version += 1

    fr = db.execute(select(FoundReport).where(FoundReport.id == case.found_report_id).with_for_update()).scalar_one()
    fr.status = ReportStatus.SEARCHING
    fr.identity_status = IdentityStatus.PARTIAL if fr.scanned_qr_tag_id else IdentityStatus.UNKNOWN
    fr.confirmed_member_id = None
    fr.version += 1

    mr = None
    if case.missing_report_id:
        mr = db.execute(select(MissingReport).where(MissingReport.id == case.missing_report_id).with_for_update()).scalar_one()
        mr.status = ReportStatus.SEARCHING
        mr.version += 1

        # Also mark accepted candidate as rejected so it doesn't silently re-pair
        accepted_cand = db.execute(
            select(MatchCandidate).where(
                MatchCandidate.missing_report_id == mr.id,
                MatchCandidate.found_report_id == fr.id,
            )
        ).scalar_one_or_none()
        if accepted_cand:
            accepted_cand.status = CandidateStatus.REJECTED
            accepted_cand.rejection_reason = reason.strip()

    _refresh_report_search_status(db, mr, fr)

    db.add(
        CaseEvent(
            case_id=case.id,
            actor_user_id=officer_user.id,
            event_type="CASE_UNLINKED",
            from_state=prev_state,
            to_state=CaseStatus.CANCELLED.value,
            reason=reason.strip(),
            event_metadata={},
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=officer_user,
        helpdesk_id=case.current_helpdesk_id,
        action="CASE_UNLINKED",
        entity_type="reunification_case",
        entity_id=case.id,
        metadata={"case_ref": case.case_ref, "reason": reason.strip()},
    )
    db.commit()
    db.refresh(case)
    realtime_hub.publish_sync(
        event_type="case.unlinked",
        payload={"case_id": str(case.id), "case_ref": case.case_ref, "status": case.status.value},
        helpdesk_ids=[case.current_helpdesk_id],
    )
    return case


def escalate_case(
    db: Session,
    *,
    staff_user: User,
    case_id: uuid.UUID,
    reason: str,
) -> ReunificationCase:
    now = datetime.now(timezone.utc)
    case = db.execute(select(ReunificationCase).where(ReunificationCase.id == case_id)).scalar_one_or_none()
    if case is None:
        raise AppError("CASE_NOT_FOUND", "Case not found", status_code=404)
    assert_helpdesk_scope(db, staff_user, case.current_helpdesk_id)

    case.is_escalated = True
    case.escalation_reason = reason.strip()
    case.version += 1

    db.add(
        CaseEvent(
            case_id=case.id,
            actor_user_id=staff_user.id,
            event_type="CASE_ESCALATED",
            from_state=case.status.value,
            to_state=case.status.value,
            reason=reason.strip(),
            event_metadata={},
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=staff_user,
        helpdesk_id=case.current_helpdesk_id,
        action="CASE_ESCALATED",
        entity_type="reunification_case",
        entity_id=case.id,
        metadata={"case_ref": case.case_ref, "reason": reason.strip()},
    )
    db.commit()
    db.refresh(case)
    realtime_hub.publish_sync(
        event_type="case.escalated",
        payload={"case_id": str(case.id), "case_ref": case.case_ref, "reason": case.escalation_reason},
        helpdesk_ids=[case.current_helpdesk_id],
    )
    return case


def assign_case(
    db: Session,
    *,
    staff_user: User,
    case_id: uuid.UUID,
    payload: CaseAssignIn,
) -> ReunificationCase:
    now = datetime.now(timezone.utc)
    case = db.execute(select(ReunificationCase).where(ReunificationCase.id == case_id)).scalar_one_or_none()
    if case is None:
        raise AppError("CASE_NOT_FOUND", "Case not found", status_code=404)

    desk = db.execute(select(Helpdesk).where(Helpdesk.id == payload.to_helpdesk_id)).scalar_one_or_none()
    if desk is None:
        raise AppError("HELPDESK_NOT_FOUND", "Target helpdesk not found", status_code=404)

    prev_desk = case.current_helpdesk_id
    case.current_helpdesk_id = desk.id
    if payload.assigned_officer_id:
        case.assigned_officer_id = payload.assigned_officer_id
    case.version += 1

    db.add(
        CaseAssignment(
            case_id=case.id,
            from_helpdesk_id=prev_desk,
            to_helpdesk_id=desk.id,
            assigned_officer_id=payload.assigned_officer_id,
            assigned_by_user_id=staff_user.id,
            reason=payload.reason,
            created_at=now,
        )
    )
    db.add(
        CaseEvent(
            case_id=case.id,
            actor_user_id=staff_user.id,
            event_type="CASE_REASSIGNED",
            from_state=case.status.value,
            to_state=case.status.value,
            reason=payload.reason or f"Transferred to {desk.name}",
            event_metadata={"to_helpdesk_id": str(desk.id)},
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=staff_user,
        helpdesk_id=desk.id,
        action="CASE_REASSIGNED",
        entity_type="reunification_case",
        entity_id=case.id,
        metadata={"case_ref": case.case_ref, "to_desk": desk.code},
    )
    db.commit()
    db.refresh(case)
    realtime_hub.publish_sync(
        event_type="case.assigned",
        payload={"case_id": str(case.id), "case_ref": case.case_ref, "to_helpdesk_id": str(desk.id)},
        helpdesk_ids=[desk.id],
    )
    return case


def add_case_note(
    db: Session,
    *,
    staff_user: User,
    case_id: uuid.UUID,
    note_text: str,
    is_internal: bool,
) -> CaseNote:
    case = db.execute(select(ReunificationCase).where(ReunificationCase.id == case_id)).scalar_one_or_none()
    if case is None:
        raise AppError("CASE_NOT_FOUND", "Case not found", status_code=404)
    note = CaseNote(
        case_id=case.id,
        author_user_id=staff_user.id,
        helpdesk_id=case.current_helpdesk_id,
        note_text=note_text.strip(),
        is_internal=is_internal,
        created_at=datetime.now(timezone.utc),
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def _load_case_context(db: Session, case: ReunificationCase) -> dict:
    fr = db.execute(select(FoundReport).where(FoundReport.id == case.found_report_id)).scalar_one()
    mr = (
        db.execute(select(MissingReport).where(MissingReport.id == case.missing_report_id)).scalar_one_or_none()
        if case.missing_report_id
        else None
    )
    desk = db.execute(select(Helpdesk).where(Helpdesk.id == case.current_helpdesk_id)).scalar_one_or_none()
    contact_ctx = get_family_contact_context(
        db,
        family_id=mr.family_id if mr else None,
        member_id=mr.member_id if mr else case.member_id,
    )
    return {
        "missing_report_ref": mr.report_ref if mr else None,
        "found_report_ref": fr.report_ref,
        "subject_name": (mr.subject_name if mr else None) or fr.observed_name,
        "reg_id": contact_ctx["reg_id"],
        "qr_tag_ref": contact_ctx["qr_tag_ref"],
        "guardian_name": contact_ctx["guardian_name"],
        "guardian_phone": contact_ctx["guardian_phone"],
        "last_seen_zone": mr.last_seen_zone if mr else fr.found_zone,
        "last_found_zone": (mr.last_found_zone if mr else None) or fr.found_zone,
        "last_found_lat": mr.last_found_lat if mr else None,
        "last_found_lng": mr.last_found_lng if mr else None,
        "last_found_at": mr.last_found_at if mr else fr.found_at,
        "current_helpdesk_name": desk.name if desk else None,
        "current_helpdesk_zone": desk.zone if desk else None,
    }


def serialize_reunification_case(db: Session, case: ReunificationCase) -> ReunificationCaseOut:
    ctx = _load_case_context(db, case)
    return ReunificationCaseOut(
        id=case.id,
        event_id=case.event_id,
        case_ref=case.case_ref,
        missing_report_id=case.missing_report_id,
        found_report_id=case.found_report_id,
        member_id=case.member_id,
        origin_helpdesk_id=case.origin_helpdesk_id,
        current_helpdesk_id=case.current_helpdesk_id,
        assigned_officer_id=case.assigned_officer_id,
        status=case.status,
        is_escalated=case.is_escalated,
        escalation_reason=case.escalation_reason,
        version=case.version,
        closed_at=case.closed_at,
        created_at=case.created_at,
        updated_at=case.updated_at,
        **ctx,
    )


def get_case_detail(db: Session, *, case_id: uuid.UUID) -> ReunificationCaseDetailOut:
    case = db.execute(select(ReunificationCase).where(ReunificationCase.id == case_id)).scalar_one_or_none()
    if case is None:
        raise AppError("CASE_NOT_FOUND", "Case not found", status_code=404)

    ctx = _load_case_context(db, case)
    verifications = db.execute(
        select(VerificationRecord).where(VerificationRecord.case_id == case.id).order_by(VerificationRecord.verified_at.desc())
    ).scalars().all()
    notes = db.execute(
        select(CaseNote).where(CaseNote.case_id == case.id).order_by(CaseNote.created_at.desc())
    ).scalars().all()
    events = db.execute(
        select(CaseEvent).where(CaseEvent.case_id == case.id).order_by(CaseEvent.created_at.asc())
    ).scalars().all()

    return ReunificationCaseDetailOut(
        id=case.id,
        event_id=case.event_id,
        case_ref=case.case_ref,
        missing_report_id=case.missing_report_id,
        found_report_id=case.found_report_id,
        member_id=case.member_id,
        origin_helpdesk_id=case.origin_helpdesk_id,
        current_helpdesk_id=case.current_helpdesk_id,
        assigned_officer_id=case.assigned_officer_id,
        status=case.status,
        is_escalated=case.is_escalated,
        escalation_reason=case.escalation_reason,
        version=case.version,
        closed_at=case.closed_at,
        created_at=case.created_at,
        updated_at=case.updated_at,
        verifications=verifications,
        notes=notes,
        events=events,
        **ctx,
    )


def list_family_cases(db: Session, *, guardian_user: User) -> list[FamilyCaseSummaryOut]:
    family_ids = db.execute(
        select(FamilyGuardian.family_id).where(
            FamilyGuardian.user_id == guardian_user.id,
            FamilyGuardian.is_verified.is_(True),
        )
    ).scalars().all()
    if not family_ids:
        return []

    rows = db.execute(
        select(ReunificationCase, MissingReport, Helpdesk)
        .join(MissingReport, ReunificationCase.missing_report_id == MissingReport.id)
        .join(Helpdesk, ReunificationCase.current_helpdesk_id == Helpdesk.id)
        .where(MissingReport.family_id.in_(family_ids))
        .order_by(ReunificationCase.updated_at.desc())
    ).all()

    return [
        FamilyCaseSummaryOut(
            id=case.id,
            case_ref=case.case_ref,
            missing_report_id=mr.id,
            status=case.status,
            is_escalated=case.is_escalated,
            current_helpdesk_name=desk.name,
            current_helpdesk_zone=desk.zone,
            updated_at=case.updated_at,
        )
        for case, mr, desk in rows
    ]


def close_reunification_case_verified(
    db: Session,
    *,
    staff_user: User,
    case_id: uuid.UUID,
    payload: StaffMissingCaseCloseIn,
) -> ReunificationCase:
    now = datetime.now(timezone.utc)
    case = db.execute(
        select(ReunificationCase).where(ReunificationCase.id == case_id).with_for_update()
    ).scalar_one_or_none()
    if case is None:
        raise AppError("CASE_NOT_FOUND", "Reunification case not found", status_code=404)
    if case.status == CaseStatus.CLOSED:
        raise AppError("CASE_ALREADY_CLOSED", "Reunification case is already closed", status_code=409)

    mr = (
        db.execute(
            select(MissingReport).where(MissingReport.id == case.missing_report_id).with_for_update()
        ).scalar_one_or_none()
        if case.missing_report_id
        else None
    )
    verified_method, verified_recipient_name, evidence_summary = verify_parent_handover_credentials(
        db,
        family_id=mr.family_id if mr else None,
        missing_member_id=mr.member_id if mr else case.member_id,
        verification_mode=payload.verification_mode,
        parent_qr_token=payload.parent_qr_token,
        parent_name=payload.parent_name,
        parent_phone=payload.parent_phone,
        recipient_name=payload.recipient_name,
    )

    desk_id = payload.helpdesk_id or case.current_helpdesk_id
    prev_state = case.status.value
    case.status = CaseStatus.CLOSED
    case.closed_at = now
    case.version += 1

    fr = db.execute(
        select(FoundReport).where(FoundReport.id == case.found_report_id).with_for_update()
    ).scalar_one()
    fr.custody_status = CustodyStatus.RELEASED
    fr.status = ReportStatus.CLOSED
    fr.version += 1

    if mr is not None:
        mr.status = ReportStatus.CLOSED
        mr.version += 1
        disc = db.execute(
            select(PublicDisclosure).where(PublicDisclosure.missing_report_id == mr.id)
        ).scalar_one_or_none()
        if disc and disc.is_active:
            disc.is_active = False
            disc.revoked_at = now

    db.add(
        VerificationRecord(
            case_id=case.id,
            verifying_officer_id=staff_user.id,
            helpdesk_id=desk_id,
            verification_method=verified_method,
            evidence_summary=evidence_summary,
            outcome=VerificationOutcome.APPROVED,
            notes=payload.notes,
            verified_at=now,
            handover_recipient_name=verified_recipient_name,
            handover_recipient_rel=payload.recipient_rel.strip(),
            handover_at=now,
        )
    )
    db.add(
        CaseEvent(
            case_id=case.id,
            actor_user_id=staff_user.id,
            event_type="HANDOVER_COMPLETED",
            from_state=prev_state,
            to_state=CaseStatus.CLOSED.value,
            reason=f"{evidence_summary} · Received by {verified_recipient_name} ({payload.recipient_rel.strip()})",
            event_metadata={"verification_method": verified_method},
            created_at=now,
        )
    )
    record_audit_log(
        db,
        actor=staff_user,
        helpdesk_id=desk_id,
        action="CASE_CLOSED_VERIFIED_PARENT",
        entity_type="reunification_case",
        entity_id=case.id,
        metadata={
            "case_ref": case.case_ref,
            "recipient_name": verified_recipient_name,
            "verification_method": verified_method,
        },
    )
    if mr and mr.family_id:
        notify_family_guardians(
            db,
            family_id=mr.family_id,
            event_id=case.event_id,
            category="CASE_REUNITED",
            priority=NotificationPriority.HIGH,
            title_key="notif.handover_done",
            body_params={"case_ref": case.case_ref},
            case_ref=case.case_ref,
            entity_type="reunification_case",
            entity_id=str(case.id),
        )
    db.commit()
    db.refresh(case)
    realtime_hub.publish_sync(
        event_type="case.handover",
        payload={"case_id": str(case.id), "case_ref": case.case_ref, "status": case.status.value},
        helpdesk_ids=[desk_id],
    )
    return case
