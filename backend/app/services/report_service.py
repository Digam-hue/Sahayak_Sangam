from datetime import datetime, timezone
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.logger import record_audit_log
from app.core.errors import AppError
from app.models.ops import NotificationPriority
from app.notifications.service import notify_family_guardians, notify_officers_and_managers
from app.models.auth import Helpdesk, User, UserRole
from app.models.case import (
    CaseEvent,
    CaseStatus,
    ReunificationCase,
    VerificationOutcome,
    VerificationRecord,
)
from app.models.event import Event
from app.models.family import Member
from app.models.qr import QrTag, TagStatus
from app.models.report import (
    CustodyStatus,
    FoundReport,
    IdentityStatus,
    MissingReport,
    PublicDisclosure,
    PublicFoundTip,
    ReportPriority,
    ReportStatus,
    TipTriageStatus,
)
from app.realtime.hub import realtime_hub
from app.schemas.qr_family import TagScanLocationIn, TagScanLocationOut
from app.schemas.reports import (
    FamilyMissingReportCreateIn,
    FamilyMissingReportUpdateIn,
    FoundReportCreateIn,
    FoundReportUpdateIn,
    MissingReportOut,
    PublicDisclosureCreateIn,
    PublicFoundTipCreateIn,
    StaffMissingCaseCloseIn,
    StaffMissingLocationUpdateIn,
    StaffMissingReportCreateIn,
    StaffTipTriageIn,
)
from app.security.deps import assert_helpdesk_scope
from app.security.passwords import hash_token
from app.services.qr_service import (
    _reverse_geocode_osm_fallback,
    _verify_guardian_family_access,
    get_family_contact_context,
    verify_parent_handover_credentials,
)


def _age_to_band(age: int | None) -> str | None:
    if age is None:
        return None
    if age <= 5:
        return "0-5 yrs"
    if age <= 12:
        return "6-12 yrs"
    if age <= 17:
        return "13-17 yrs"
    if age >= 60:
        return "60+ yrs"
    return "18-59 yrs"


def serialize_missing_report(db: Session, report: MissingReport) -> MissingReportOut:
    disc = db.execute(
        select(PublicDisclosure).where(
            PublicDisclosure.missing_report_id == report.id,
            PublicDisclosure.is_active.is_(True),
        )
    ).scalar_one_or_none()
    contact_ctx = get_family_contact_context(
        db,
        family_id=report.family_id,
        member_id=report.member_id,
    )
    linked_case = db.execute(
        select(ReunificationCase)
        .where(ReunificationCase.missing_report_id == report.id)
        .order_by(ReunificationCase.updated_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    out = MissingReportOut.model_validate(report)
    out.has_active_disclosure = disc is not None
    out.reg_id = contact_ctx["reg_id"]
    out.qr_tag_ref = contact_ctx["qr_tag_ref"]
    out.guardian_name = contact_ctx["guardian_name"]
    out.guardian_phone = contact_ctx["guardian_phone"]
    out.emergency_contacts = [
        {
            "name": c.name,
            "phone_e164": c.phone_e164,
            "relationship_label": c.relationship_label,
        }
        for c in contact_ctx["emergency_contacts"]
    ]
    if linked_case is not None:
        out.linked_case_id = linked_case.id
        out.linked_case_ref = linked_case.case_ref
        out.linked_case_status = linked_case.status.value
    return out


def create_family_missing_report(
    db: Session,
    *,
    guardian_user: User,
    payload: FamilyMissingReportCreateIn,
) -> MissingReport:
    if payload.client_request_id:
        existing_req = db.execute(
            select(MissingReport).where(
                MissingReport.client_request_id == payload.client_request_id,
                MissingReport.reported_by_user_id == guardian_user.id,
            )
        ).scalar_one_or_none()
        if existing_req is not None:
            return existing_req

    member = db.execute(
        select(Member).where(Member.id == payload.member_id, Member.deleted_at.is_(None))
    ).scalar_one_or_none()
    if member is None:
        raise AppError("MEMBER_NOT_FOUND", "Family member not found", status_code=404)

    family = _verify_guardian_family_access(
        db, family_id=member.family_id, user=guardian_user, require_manage=True
    )

    dup = db.execute(
        select(MissingReport).where(
            MissingReport.member_id == member.id,
            MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise AppError(
            "DUPLICATE_ACTIVE_MISSING_REPORT",
            f"An active missing report ({dup.report_ref}) already exists for this member",
            status_code=409,
        )

    now = datetime.now(timezone.utc)
    cleaned_clothing = payload.clothing_desc.strip() if payload.clothing_desc and payload.clothing_desc.strip() else None
    cleaned_identifying = payload.identifying_desc.strip() if payload.identifying_desc and payload.identifying_desc.strip() else None

    if cleaned_clothing and cleaned_clothing != member.event_clothing:
        member.event_clothing = cleaned_clothing
        member.version += 1
    if cleaned_identifying and cleaned_identifying != member.identifying_desc:
        member.identifying_desc = cleaned_identifying
        member.version += 1

    report = MissingReport(
        event_id=family.event_id,
        report_ref=f"MR-{secrets.token_hex(3).upper()}",
        member_id=member.id,
        family_id=family.id,
        reported_by_user_id=guardian_user.id,
        origin_helpdesk_id=None,
        assigned_helpdesk_id=None,
        subject_name=member.full_name,
        approx_age=member.approx_age,
        gender=member.gender,
        preferred_lang=member.preferred_lang,
        last_seen_zone=payload.last_seen_zone.strip(),
        last_seen_at=payload.last_seen_at or now,
        clothing_desc=cleaned_clothing or member.event_clothing,
        identifying_desc=cleaned_identifying or member.identifying_desc,
        notes=payload.notes.strip() if payload.notes and payload.notes.strip() else None,
        status=ReportStatus.SEARCHING,
        is_escalated=False,
        priority=payload.priority,
        client_request_id=payload.client_request_id,
        version=1,
    )
    db.add(report)
    db.flush()
    record_audit_log(
        db,
        actor=guardian_user,
        action="MISSING_REPORT_CREATED",
        entity_type="missing_report",
        entity_id=report.id,
        metadata={"report_ref": report.report_ref, "zone": report.last_seen_zone},
    )
    db.commit()
    db.refresh(report)
    return report


def update_family_missing_report(
    db: Session,
    *,
    guardian_user: User,
    report_id: uuid.UUID,
    payload: FamilyMissingReportUpdateIn,
) -> MissingReport:
    report = db.execute(
        select(MissingReport).where(MissingReport.id == report_id)
    ).scalar_one_or_none()
    if report is None or report.family_id is None:
        raise AppError("MISSING_REPORT_NOT_FOUND", "Missing report not found", status_code=404)

    _verify_guardian_family_access(
        db, family_id=report.family_id, user=guardian_user, require_manage=True
    )
    if report.status in (ReportStatus.REUNITED, ReportStatus.CLOSED):
        raise AppError(
            "REPORT_ALREADY_CLOSED",
            "Closed or reunited missing reports cannot be modified",
            status_code=409,
        )

    if payload.last_seen_zone is not None:
        report.last_seen_zone = payload.last_seen_zone.strip()
    if payload.last_seen_at is not None:
        report.last_seen_at = payload.last_seen_at
    if payload.clothing_desc is not None:
        cleaned_clothing = payload.clothing_desc.strip() or None
        report.clothing_desc = cleaned_clothing
        if report.member_id is not None and cleaned_clothing:
            member = db.execute(
                select(Member).where(Member.id == report.member_id, Member.deleted_at.is_(None))
            ).scalar_one_or_none()
            if member is not None:
                member.event_clothing = cleaned_clothing
                member.version += 1
    if payload.identifying_desc is not None:
        cleaned_ident = payload.identifying_desc.strip() or None
        report.identifying_desc = cleaned_ident
        if report.member_id is not None and cleaned_ident:
            member = db.execute(
                select(Member).where(Member.id == report.member_id, Member.deleted_at.is_(None))
            ).scalar_one_or_none()
            if member is not None:
                member.identifying_desc = cleaned_ident
                member.version += 1
    if payload.notes is not None:
        report.notes = payload.notes.strip() or None

    report.version += 1
    record_audit_log(
        db,
        actor=guardian_user,
        action="MISSING_REPORT_UPDATED",
        entity_type="missing_report",
        entity_id=report.id,
        metadata={"report_ref": report.report_ref, "zone": report.last_seen_zone},
    )
    db.commit()
    db.refresh(report)
    return report


def create_staff_missing_report(
    db: Session,
    *,
    staff_user: User,
    payload: StaffMissingReportCreateIn,
) -> MissingReport:
    if payload.client_request_id:
        existing_req = db.execute(
            select(MissingReport).where(
                MissingReport.client_request_id == payload.client_request_id,
                MissingReport.reported_by_user_id == staff_user.id,
            )
        ).scalar_one_or_none()
        if existing_req is not None:
            return existing_req

    if payload.origin_helpdesk_id:
        assert_helpdesk_scope(db, staff_user, payload.origin_helpdesk_id)

    member = None
    if payload.member_id:
        member = db.execute(
            select(Member).where(Member.id == payload.member_id, Member.deleted_at.is_(None))
        ).scalar_one_or_none()
        if member is None:
            raise AppError("MEMBER_NOT_FOUND", "Member not found", status_code=404)
        dup = db.execute(
            select(MissingReport).where(
                MissingReport.member_id == member.id,
                MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise AppError(
                "DUPLICATE_ACTIVE_MISSING_REPORT",
                f"Active missing report {dup.report_ref} already exists for this member",
                status_code=409,
            )

    now = datetime.now(timezone.utc)
    report = MissingReport(
        event_id=payload.event_id,
        report_ref=f"MR-{secrets.token_hex(3).upper()}",
        member_id=member.id if member else None,
        family_id=member.family_id if member else None,
        reported_by_user_id=staff_user.id,
        origin_helpdesk_id=payload.origin_helpdesk_id,
        assigned_helpdesk_id=payload.assigned_helpdesk_id or payload.origin_helpdesk_id,
        subject_name=payload.subject_name or (member.full_name if member else None),
        approx_age=payload.approx_age if payload.approx_age is not None else (member.approx_age if member else None),
        gender=payload.gender or (member.gender if member else None),
        preferred_lang=payload.preferred_lang,
        last_seen_zone=payload.last_seen_zone.strip(),
        last_seen_at=payload.last_seen_at or now,
        clothing_desc=payload.clothing_desc or (member.event_clothing if member else None),
        identifying_desc=payload.identifying_desc or (member.identifying_desc if member else None),
        notes=payload.notes,
        status=ReportStatus.SEARCHING,
        is_escalated=False,
        priority=payload.priority,
        client_request_id=payload.client_request_id,
        version=1,
    )
    db.add(report)
    db.flush()
    record_audit_log(
        db,
        actor=staff_user,
        helpdesk_id=payload.origin_helpdesk_id,
        action="STAFF_MISSING_REPORT_CREATED",
        entity_type="missing_report",
        entity_id=report.id,
        metadata={"report_ref": report.report_ref, "zone": report.last_seen_zone},
    )
    db.commit()
    db.refresh(report)
    return report


def create_staff_found_report(
    db: Session,
    *,
    staff_user: User,
    payload: FoundReportCreateIn,
) -> FoundReport:
    if payload.client_request_id:
        existing_req = db.execute(
            select(FoundReport).where(
                FoundReport.client_request_id == payload.client_request_id,
                FoundReport.created_by_user_id == staff_user.id,
            )
        ).scalar_one_or_none()
        if existing_req is not None:
            return existing_req

    assert_helpdesk_scope(db, staff_user, payload.receiving_helpdesk_id)
    desk = db.execute(select(Helpdesk).where(Helpdesk.id == payload.receiving_helpdesk_id)).scalar_one_or_none()
    if desk is None:
        raise AppError("HELPDESK_NOT_FOUND", "Receiving helpdesk not found", status_code=404)

    scanned_tag: QrTag | None = None
    identity_status = IdentityStatus.UNKNOWN
    observed_name = payload.observed_name
    approx_age = payload.approx_age
    gender = payload.gender

    if payload.qr_token_or_ref:
        raw_or_ref = payload.qr_token_or_ref.strip()
        scanned_tag = db.execute(
            select(QrTag).where(QrTag.printable_ref == raw_or_ref.upper())
        ).scalar_one_or_none()
        if scanned_tag is None:
            scanned_tag = db.execute(
                select(QrTag).where(QrTag.token_hash == hash_token(raw_or_ref))
            ).scalar_one_or_none()
        if scanned_tag and scanned_tag.status == TagStatus.ASSIGNED and scanned_tag.active_member_id:
            # QR gives strong PARTIAL signal; officer verification is still required for VERIFIED
            identity_status = IdentityStatus.PARTIAL
            member = db.execute(select(Member).where(Member.id == scanned_tag.active_member_id)).scalar_one_or_none()
            if member:
                observed_name = observed_name or member.full_name
                approx_age = approx_age if approx_age is not None else member.approx_age
                gender = gender or member.gender

    if identity_status == IdentityStatus.UNKNOWN and observed_name:
        identity_status = IdentityStatus.PARTIAL

    now = datetime.now(timezone.utc)
    report = FoundReport(
        event_id=payload.event_id,
        report_ref=f"FR-{secrets.token_hex(3).upper()}",
        receiving_helpdesk_id=payload.receiving_helpdesk_id,
        current_helpdesk_id=payload.receiving_helpdesk_id,
        created_by_user_id=staff_user.id,
        confirmed_member_id=None,
        scanned_qr_tag_id=scanned_tag.id if scanned_tag else None,
        identity_status=identity_status,
        observed_name=observed_name,
        approx_age=approx_age,
        gender=gender,
        spoken_lang=payload.spoken_lang,
        found_zone=payload.found_zone.strip(),
        found_at=payload.found_at or now,
        clothing_desc=payload.clothing_desc,
        identifying_desc=payload.identifying_desc,
        custody_status=payload.custody_status,
        notes=payload.notes,
        status=ReportStatus.SEARCHING,
        is_escalated=False,
        client_request_id=payload.client_request_id,
        version=1,
    )
    db.add(report)
    db.flush()
    record_audit_log(
        db,
        actor=staff_user,
        helpdesk_id=payload.receiving_helpdesk_id,
        action="FOUND_REPORT_CREATED",
        entity_type="found_report",
        entity_id=report.id,
        metadata={"report_ref": report.report_ref, "zone": report.found_zone},
    )
    notify_officers_and_managers(
        db,
        event_id=report.event_id,
        category="FOUND_REPORT",
        priority=NotificationPriority.HIGH,
        title_key="notif.found_report_created",
        body_params={"report_ref": report.report_ref, "zone": report.found_zone},
        entity_type="found_report",
        entity_id=str(report.id),
    )
    if scanned_tag and scanned_tag.active_member_id:
        mem = db.execute(select(Member).where(Member.id == scanned_tag.active_member_id)).scalar_one_or_none()
        if mem is not None:
            notify_family_guardians(
                db,
                family_id=mem.family_id,
                event_id=report.event_id,
                category="QR_FOUND_ALERT",
                priority=NotificationPriority.CRITICAL,
                title_key="notif.found_qr_match",
                body_params={"report_ref": report.report_ref, "desk_name": desk.name, "zone": desk.zone},
                entity_type="found_report",
                entity_id=str(report.id),
            )
    db.commit()
    db.refresh(report)
    return report


def update_staff_found_report(
    db: Session,
    *,
    staff_user: User,
    report_id: uuid.UUID,
    payload: FoundReportUpdateIn,
) -> FoundReport:
    report = db.execute(select(FoundReport).where(FoundReport.id == report_id)).scalar_one_or_none()
    if report is None:
        raise AppError("FOUND_REPORT_NOT_FOUND", "Found report not found", status_code=404)
    assert_helpdesk_scope(db, staff_user, report.current_helpdesk_id)

    if payload.expected_version is not None and payload.expected_version != report.version:
        raise AppError(
            "VERSION_CONFLICT",
            "Found report was modified concurrently. Refresh before updating.",
            status_code=409,
        )

    for k, v in payload.model_dump(exclude={"expected_version"}, exclude_unset=True).items():
        setattr(report, k, v)
    report.version += 1
    db.commit()
    db.refresh(report)
    return report


def approve_public_disclosure(
    db: Session,
    *,
    officer_user: User,
    missing_report_id: uuid.UUID,
    payload: PublicDisclosureCreateIn,
) -> PublicDisclosure:
    report = db.execute(select(MissingReport).where(MissingReport.id == missing_report_id)).scalar_one_or_none()
    if report is None:
        raise AppError("MISSING_REPORT_NOT_FOUND", "Missing report not found", status_code=404)
    if report.status in (ReportStatus.REUNITED, ReportStatus.CLOSED):
        raise AppError("REPORT_CLOSED", "Cannot publicly disclose a closed or reunited report", status_code=409)

    now = datetime.now(timezone.utc)
    age_range = payload.approx_age_range or _age_to_band(report.approx_age) or "Age unknown"
    summary_parts = [p for p in [report.clothing_desc, report.identifying_desc] if p]
    redacted_summary = payload.redacted_summary or (
        "; ".join(summary_parts) if summary_parts else f"Last seen in {report.last_seen_zone}"
    )

    existing = db.execute(
        select(PublicDisclosure).where(PublicDisclosure.missing_report_id == report.id)
    ).scalar_one_or_none()

    if existing is not None:
        existing.approved_by_user_id = officer_user.id
        existing.display_name_approved = payload.display_name_approved
        existing.redacted_summary = redacted_summary
        existing.last_seen_zone = report.last_seen_zone
        existing.approx_age_range = age_range
        existing.is_active = True
        existing.approved_at = now
        existing.revoked_at = None
        db.commit()
        db.refresh(existing)
        return existing

    disclosure = PublicDisclosure(
        missing_report_id=report.id,
        approved_by_user_id=officer_user.id,
        public_alias=f"Alert {report.report_ref}",
        display_name_approved=payload.display_name_approved,
        redacted_summary=redacted_summary,
        last_seen_zone=report.last_seen_zone,
        approx_age_range=age_range,
        is_active=True,
        approved_at=now,
    )
    db.add(disclosure)
    db.flush()
    record_audit_log(
        db,
        actor=officer_user,
        action="PUBLIC_DISCLOSURE_APPROVED",
        entity_type="public_disclosure",
        entity_id=disclosure.id,
        metadata={"public_alias": disclosure.public_alias, "display_name_approved": disclosure.display_name_approved},
    )
    db.commit()
    db.refresh(disclosure)
    return disclosure


def revoke_public_disclosure(
    db: Session,
    *,
    missing_report_id: uuid.UUID,
) -> None:
    disc = db.execute(
        select(PublicDisclosure).where(PublicDisclosure.missing_report_id == missing_report_id)
    ).scalar_one_or_none()
    if disc is None:
        raise AppError("DISCLOSURE_NOT_FOUND", "Public disclosure not found", status_code=404)
    disc.is_active = False
    disc.revoked_at = datetime.now(timezone.utc)
    db.commit()


def submit_public_found_tip(
    db: Session,
    *,
    payload: PublicFoundTipCreateIn,
    client_ip: str | None,
) -> PublicFoundTip:
    event_id = payload.event_id
    qr_tag_id = None

    if payload.qr_token:
        tag = db.execute(
            select(QrTag).where(QrTag.token_hash == hash_token(payload.qr_token.strip()))
        ).scalar_one_or_none()
        if tag is not None:
            qr_tag_id = tag.id
            event_id = tag.event_id

    if event_id is None:
        event = db.execute(select(Event).where(Event.is_active.is_(True)).limit(1)).scalar_one_or_none()
        if event is None:
            raise AppError("EVENT_NOT_FOUND", "No active event found for tip", status_code=404)
        event_id = event.id

    now = datetime.now(timezone.utc)
    tip = PublicFoundTip(
        event_id=event_id,
        qr_tag_id=qr_tag_id,
        public_disclosure_id=payload.public_disclosure_id,
        missing_report_id=payload.missing_report_id,
        tip_ref=f"TIP-{secrets.token_hex(3).upper()}",
        observed_zone=payload.observed_zone.strip(),
        observed_at=payload.observed_at or now,
        description=payload.description.strip(),
        finder_contact_optional=payload.finder_contact_optional,
        safe_location_note=payload.safe_location_note,
        triage_status=TipTriageStatus.NEW,
        ip_hash=hash_token(client_ip) if client_ip else None,
        created_at=now,
    )
    db.add(tip)
    if payload.missing_report_id:
        mr = db.execute(
            select(MissingReport).where(MissingReport.id == payload.missing_report_id)
        ).scalar_one_or_none()
        if mr is not None:
            notify_officers_and_managers(
                db,
                event_id=mr.event_id,
                category="PUBLIC_SIGHTING_TIP",
                priority=NotificationPriority.HIGH,
                title_key="notif.public_tip",
                body_params={"report_ref": mr.report_ref, "zone": tip.observed_zone, "tip_ref": tip.tip_ref},
                case_ref=mr.report_ref,
                entity_type="missing_report",
                entity_id=str(mr.id),
            )
            if mr.family_id:
                notify_family_guardians(
                    db,
                    family_id=mr.family_id,
                    event_id=mr.event_id,
                    category="PUBLIC_SIGHTING_TIP",
                    priority=NotificationPriority.HIGH,
                    title_key="notif.public_tip",
                    body_params={"report_ref": mr.report_ref, "zone": tip.observed_zone, "tip_ref": tip.tip_ref},
                    case_ref=mr.report_ref,
                    entity_type="missing_report",
                    entity_id=str(mr.id),
                )
    db.commit()
    db.refresh(tip)
    return tip


def record_public_matched_report_location(
    db: Session,
    *,
    report_id: uuid.UUID,
    payload: TagScanLocationIn,
    client_ip: str | None,
) -> TagScanLocationOut:
    mr = db.execute(select(MissingReport).where(MissingReport.id == report_id)).scalar_one_or_none()
    if mr is None:
        raise AppError("REPORT_NOT_FOUND", "Missing report not found", status_code=404)
    if mr.status in (ReportStatus.CLOSED, ReportStatus.REUNITED):
        raise AppError("REPORT_ALREADY_CLOSED", "This missing report is already closed.", status_code=409)

    now = datetime.now(timezone.utc)
    label = payload.location_label.strip() if payload.location_label and payload.location_label.strip() else None
    if not label and payload.lat is not None and payload.lng is not None:
        label = _reverse_geocode_osm_fallback(payload.lat, payload.lng)
    if not label:
        label = "Location shared after matched search"

    mr.last_found_zone = label[:255]
    if payload.lat is not None:
        mr.last_found_lat = payload.lat
    if payload.lng is not None:
        mr.last_found_lng = payload.lng
    mr.last_found_at = now
    if mr.status in (ReportStatus.OPEN, ReportStatus.SEARCHING):
        mr.status = ReportStatus.POTENTIAL_MATCH
    mr.version += 1

    coord_note = (
        f"Coordinates: {payload.lat:.5f}, {payload.lng:.5f}"
        if payload.lat is not None and payload.lng is not None
        else "Coordinates pending"
    )
    tip_desc = f"Matched missing report {mr.report_ref} location updated near {label}. {coord_note}."
    if payload.scanner_note and payload.scanner_note.strip():
        tip_desc += f" Note: {payload.scanner_note.strip()}"

    tip = PublicFoundTip(
        event_id=mr.event_id,
        missing_report_id=mr.id,
        tip_ref=f"TIP-{secrets.token_hex(3).upper()}",
        observed_zone=label[:120],
        observed_at=now,
        description=tip_desc,
        safe_location_note=payload.scanner_note.strip() if payload.scanner_note else None,
        triage_status=TipTriageStatus.NEW,
        ip_hash=hash_token(client_ip) if client_ip else None,
        created_at=now,
    )
    db.add(tip)

    record_audit_log(
        db,
        actor=None,
        actor_role="PUBLIC",
        action="MATCHED_REPORT_LOCATION_UPDATED",
        entity_type="missing_report",
        entity_id=mr.id,
        metadata={
            "report_ref": mr.report_ref,
            "last_found_zone": mr.last_found_zone,
            "lat": mr.last_found_lat,
            "lng": mr.last_found_lng,
            "tip_ref": tip.tip_ref,
        },
        client_ip=client_ip,
    )

    if mr.family_id is not None:
        ctx = get_family_contact_context(db, family_id=mr.family_id, member_id=mr.member_id)
        notify_family_guardians(
            db,
            family_id=mr.family_id,
            event_id=mr.event_id,
            category="MATCH_LOCATION_UPDATED",
            priority=NotificationPriority.CRITICAL,
            title_key="notif.qr_missed_scan",
            body_params={
                "name": mr.subject_name or "Your family member",
                "reg_id": ctx.get("reg_id") or mr.report_ref,
                "zone": label[:120],
                "report_ref": mr.report_ref,
            },
            case_ref=mr.report_ref,
            entity_type="missing_report",
            entity_id=str(mr.id),
        )

    notify_officers_and_managers(
        db,
        event_id=mr.event_id,
        category="MATCH_LOCATION_UPDATED",
        priority=NotificationPriority.HIGH,
        title_key="notif.qr_missed_scan",
        body_params={
            "name": mr.subject_name or "Matched pilgrim",
            "reg_id": mr.report_ref,
            "zone": label[:120],
            "report_ref": mr.report_ref,
        },
        case_ref=mr.report_ref,
        entity_type="missing_report",
        entity_id=str(mr.id),
    )

    db.commit()
    db.refresh(mr)
    return TagScanLocationOut(
        report_ref=mr.report_ref,
        status=mr.status.value,
        last_found_zone=mr.last_found_zone or label,
        last_found_lat=mr.last_found_lat,
        last_found_lng=mr.last_found_lng,
        last_found_at=mr.last_found_at or now,
    )


def triage_public_tip(
    db: Session,
    *,
    staff_user: User,
    tip_id: uuid.UUID,
    payload: StaffTipTriageIn,
) -> tuple[PublicFoundTip, FoundReport | None]:
    tip = db.execute(select(PublicFoundTip).where(PublicFoundTip.id == tip_id)).scalar_one_or_none()
    if tip is None:
        raise AppError("TIP_NOT_FOUND", "Public tip not found", status_code=404)

    tip.reviewed_by_user_id = staff_user.id
    converted_report: FoundReport | None = None

    if payload.action == "DISMISSED":
        tip.triage_status = TipTriageStatus.DISMISSED
    elif payload.action == "REVIEWED":
        tip.triage_status = TipTriageStatus.REVIEWED
    elif payload.action == "CONVERT":
        if not payload.helpdesk_id:
            raise AppError("HELPDESK_REQUIRED", "helpdesk_id is required to convert a tip into a found report", status_code=422)
        assert_helpdesk_scope(db, staff_user, payload.helpdesk_id)
        converted_report = FoundReport(
            event_id=tip.event_id,
            report_ref=f"FR-{secrets.token_hex(3).upper()}",
            receiving_helpdesk_id=payload.helpdesk_id,
            current_helpdesk_id=payload.helpdesk_id,
            created_by_user_id=staff_user.id,
            scanned_qr_tag_id=tip.qr_tag_id,
            identity_status=IdentityStatus.UNKNOWN,
            found_zone=tip.observed_zone,
            found_at=tip.observed_at,
            clothing_desc=tip.description,
            custody_status=payload.custody_status,
            notes=payload.notes or f"Converted from public tip {tip.tip_ref}",
            status=ReportStatus.SEARCHING,
            is_escalated=False,
            version=1,
        )
        db.add(converted_report)
        db.flush()
        tip.triage_status = TipTriageStatus.CONVERTED
        tip.converted_found_report_id = converted_report.id

    db.commit()
    db.refresh(tip)
    return tip, converted_report


def update_staff_missing_location(
    db: Session,
    *,
    staff_user: User,
    report_id: uuid.UUID,
    payload: StaffMissingLocationUpdateIn,
) -> MissingReport:
    report = db.execute(
        select(MissingReport).where(MissingReport.id == report_id).with_for_update()
    ).scalar_one_or_none()
    if report is None:
        raise AppError("REPORT_NOT_FOUND", "Missing report not found", status_code=404)
    if report.status in (ReportStatus.CLOSED, ReportStatus.REUNITED):
        raise AppError("REPORT_CLOSED", "Cannot update location on a closed missing report", status_code=409)

    desk = None
    if payload.helpdesk_id is not None:
        desk = db.execute(select(Helpdesk).where(Helpdesk.id == payload.helpdesk_id)).scalar_one_or_none()
        if desk is None:
            raise AppError("HELPDESK_NOT_FOUND", "Helpdesk not found", status_code=404)
        report.assigned_helpdesk_id = desk.id

    label = payload.location_label.strip() if payload.location_label and payload.location_label.strip() else None
    if not label and desk is not None:
        label = f"{desk.name} ({desk.zone})"
    if not label and payload.lat is not None and payload.lng is not None:
        label = _reverse_geocode_osm_fallback(payload.lat, payload.lng)
    if not label:
        raise AppError("LOCATION_REQUIRED", "Provide a location label, helpdesk, or GPS coordinates", status_code=422)

    now = datetime.now(timezone.utc)
    report.last_found_zone = label[:255]
    if payload.lat is not None:
        report.last_found_lat = payload.lat
    if payload.lng is not None:
        report.last_found_lng = payload.lng
    report.last_found_at = now
    report.version += 1

    if payload.notes and payload.notes.strip():
        report.notes = f"{report.notes}\nStaff update: {payload.notes.strip()}" if report.notes else f"Staff update: {payload.notes.strip()}"

    linked_case = db.execute(
        select(ReunificationCase)
        .where(
            ReunificationCase.missing_report_id == report.id,
            ReunificationCase.status.notin_([CaseStatus.CLOSED, CaseStatus.CANCELLED]),
        )
        .with_for_update()
    ).scalar_one_or_none()
    if linked_case is not None:
        if desk is not None:
            linked_case.current_helpdesk_id = desk.id
        linked_case.version += 1
        db.add(
            CaseEvent(
                case_id=linked_case.id,
                actor_user_id=staff_user.id,
                event_type="PILGRIM_LOCATION_UPDATED",
                from_state=linked_case.status.value,
                to_state=linked_case.status.value,
                reason=report.last_found_zone,
                event_metadata={"lat": payload.lat, "lng": payload.lng},
                created_at=now,
            )
        )

    record_audit_log(
        db,
        actor=staff_user,
        helpdesk_id=desk.id if desk else report.assigned_helpdesk_id,
        action="STAFF_UPDATED_PILGRIM_LOCATION",
        entity_type="missing_report",
        entity_id=report.id,
        metadata={
            "report_ref": report.report_ref,
            "last_found_zone": report.last_found_zone,
            "lat": payload.lat,
            "lng": payload.lng,
        },
    )

    if report.family_id is not None:
        contact_ctx = get_family_contact_context(
            db,
            family_id=report.family_id,
            member_id=report.member_id,
        )
        notify_family_guardians(
            db,
            family_id=report.family_id,
            event_id=report.event_id,
            category="QR_MISSED_SCAN",
            priority=NotificationPriority.CRITICAL,
            title_key="notif.missed_qr_scanned",
            body_params={
                "name": report.subject_name or "Family member",
                "reg_id": contact_ctx["reg_id"] or report.report_ref,
                "zone": report.last_found_zone,
                "coords": (
                    f"{payload.lat:.5f}, {payload.lng:.5f}"
                    if payload.lat is not None and payload.lng is not None
                    else "Desk updated"
                ),
                "report_ref": report.report_ref,
            },
            entity_type="missing_report",
            entity_id=str(report.id),
        )

    db.commit()
    db.refresh(report)
    realtime_hub.publish_sync(
        event_type="report.location_updated",
        payload={
            "report_id": str(report.id),
            "report_ref": report.report_ref,
            "last_found_zone": report.last_found_zone,
        },
        helpdesk_ids=[desk.id] if desk else None,
    )
    return report


def close_staff_missing_report(
    db: Session,
    *,
    staff_user: User,
    report_id: uuid.UUID,
    payload: StaffMissingCaseCloseIn,
) -> MissingReport:
    report = db.execute(
        select(MissingReport).where(MissingReport.id == report_id).with_for_update()
    ).scalar_one_or_none()
    if report is None:
        raise AppError("REPORT_NOT_FOUND", "Missing report not found", status_code=404)
    if report.status == ReportStatus.CLOSED:
        raise AppError("REPORT_ALREADY_CLOSED", "Missing case is already closed", status_code=409)

    desk_id = payload.helpdesk_id or report.assigned_helpdesk_id or report.origin_helpdesk_id
    verified_method, verified_recipient_name, evidence_summary = verify_parent_handover_credentials(
        db,
        family_id=report.family_id,
        missing_member_id=report.member_id,
        verification_mode=payload.verification_mode,
        parent_qr_token=payload.parent_qr_token,
        parent_name=payload.parent_name,
        parent_phone=payload.parent_phone,
        recipient_name=payload.recipient_name,
    )

    now = datetime.now(timezone.utc)
    report.status = ReportStatus.CLOSED
    report.version += 1
    handover_line = f"{evidence_summary} · Received by {verified_recipient_name} ({payload.recipient_rel.strip()})"
    if payload.notes and payload.notes.strip():
        handover_line += f": {payload.notes.strip()}"
    report.notes = f"{report.notes}\n{handover_line}" if report.notes else handover_line

    disc = db.execute(
        select(PublicDisclosure).where(PublicDisclosure.missing_report_id == report.id)
    ).scalar_one_or_none()
    if disc and disc.is_active:
        disc.is_active = False
        disc.revoked_at = now

    linked_case = db.execute(
        select(ReunificationCase)
        .where(
            ReunificationCase.missing_report_id == report.id,
            ReunificationCase.status.notin_([CaseStatus.CLOSED, CaseStatus.CANCELLED]),
        )
        .with_for_update()
    ).scalar_one_or_none()
    if linked_case is not None:
        prev_state = linked_case.status.value
        effective_desk_id = desk_id or linked_case.current_helpdesk_id
        linked_case.status = CaseStatus.CLOSED
        linked_case.closed_at = now
        linked_case.version += 1

        fr = db.execute(
            select(FoundReport).where(FoundReport.id == linked_case.found_report_id).with_for_update()
        ).scalar_one()
        fr.custody_status = CustodyStatus.RELEASED
        fr.status = ReportStatus.CLOSED
        fr.version += 1

        db.add(
            VerificationRecord(
                case_id=linked_case.id,
                verifying_officer_id=staff_user.id,
                helpdesk_id=effective_desk_id,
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
                case_id=linked_case.id,
                actor_user_id=staff_user.id,
                event_type="HANDOVER_COMPLETED",
                from_state=prev_state,
                to_state=CaseStatus.CLOSED.value,
                reason=handover_line,
                event_metadata={
                    "recipient_rel": payload.recipient_rel.strip(),
                    "verification_method": verified_method,
                },
                created_at=now,
            )
        )

    record_audit_log(
        db,
        actor=staff_user,
        helpdesk_id=desk_id,
        action="MISSING_REPORT_CLOSED_HANDOVER",
        entity_type="missing_report",
        entity_id=report.id,
        metadata={
            "report_ref": report.report_ref,
            "recipient_name": verified_recipient_name,
            "recipient_rel": payload.recipient_rel.strip(),
            "verification_method": verified_method,
            "evidence_summary": evidence_summary,
        },
    )

    if report.family_id is not None:
        notify_family_guardians(
            db,
            family_id=report.family_id,
            event_id=report.event_id,
            category="CASE_REUNITED",
            priority=NotificationPriority.HIGH,
            title_key="notif.handover_done",
            body_params={"case_ref": linked_case.case_ref if linked_case else report.report_ref},
            case_ref=linked_case.case_ref if linked_case else report.report_ref,
            entity_type="missing_report",
            entity_id=str(report.id),
        )

    db.commit()
    db.refresh(report)
    realtime_hub.publish_sync(
        event_type="case.handover",
        payload={"report_id": str(report.id), "report_ref": report.report_ref, "status": report.status.value},
        helpdesk_ids=[desk_id] if desk_id else None,
    )
    return report
