from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.logger import record_audit_log
from app.core.errors import AppError
from app.models.auth import Helpdesk, User
from app.models.family import Member
from app.models.ops import SyncOperation, SyncState
from app.models.qr import QrTag, TagStatus
from app.models.report import CustodyStatus, FoundReport, MissingReport
from app.realtime.hub import realtime_hub
from app.schemas.reports import FoundReportCreateIn, StaffMissingReportCreateIn
from app.schemas.sync import SyncOperationIn, SyncPullOut, SyncPushOut
from app.security.deps import assert_helpdesk_scope
from app.services.case_service import add_case_note
from app.services.matching_service import (
    sync_candidates_for_found_report,
    sync_candidates_for_missing_report,
)
from app.services.report_service import create_staff_found_report, create_staff_missing_report


def _found_snapshot(fr: FoundReport) -> dict:
    return {
        "id": str(fr.id),
        "report_ref": fr.report_ref,
        "observed_name": fr.observed_name,
        "approx_age": fr.approx_age,
        "found_zone": fr.found_zone,
        "clothing_desc": fr.clothing_desc,
        "custody_status": fr.custody_status.value,
        "notes": fr.notes,
        "status": fr.status.value,
        "version": fr.version,
        "updated_at": fr.updated_at.isoformat(),
    }


def process_sync_push(
    db: Session,
    *,
    staff_user: User,
    operations: list[SyncOperationIn],
) -> SyncPushOut:
    now = datetime.now(timezone.utc)
    results: list[SyncOperation] = []
    applied = 0
    conflicts = 0
    rejected = 0

    for op in operations:
        # 1. Exact-once idempotency check
        existing = db.execute(
            select(SyncOperation).where(SyncOperation.operation_id == op.operation_id)
        ).scalar_one_or_none()
        if existing is not None:
            results.append(existing)
            if existing.sync_state == SyncState.APPLIED:
                applied += 1
            elif existing.sync_state == SyncState.CONFLICT:
                conflicts += 1
            else:
                rejected += 1
            continue

        # 2. Server-side revalidation of live helpdesk scope (never trust queued role/desk)
        try:
            assert_helpdesk_scope(db, staff_user, op.helpdesk_id)
        except AppError as exc:
            sync_rec = SyncOperation(
                operation_id=op.operation_id,
                client_uuid=op.client_uuid,
                device_id=op.device_id,
                user_id=staff_user.id,
                helpdesk_id=op.helpdesk_id,
                operation_type=op.operation_type,
                entity_type=op.entity_type,
                entity_id=op.entity_id,
                base_version=op.base_version,
                payload=op.payload,
                sync_state=SyncState.REJECTED,
                conflict_reason=exc.message,
                processed_at=now,
            )
            db.add(sync_rec)
            db.commit()
            results.append(sync_rec)
            rejected += 1
            continue

        if op.operation_type == "CREATE_FOUND_REPORT":
            p = op.payload
            fr = create_staff_found_report(
                db,
                staff_user=staff_user,
                payload=FoundReportCreateIn(
                    event_id=uuid.UUID(p["event_id"]),
                    receiving_helpdesk_id=op.helpdesk_id,
                    qr_token_or_ref=p.get("qr_token_or_ref"),
                    observed_name=p.get("observed_name"),
                    approx_age=p.get("approx_age"),
                    gender=p.get("gender"),
                    spoken_lang=p.get("spoken_lang", "en"),
                    found_zone=p["found_zone"],
                    clothing_desc=p.get("clothing_desc"),
                    identifying_desc=p.get("identifying_desc"),
                    custody_status=CustodyStatus(p.get("custody_status", "AT_HELPDESK")),
                    notes=p.get("notes"),
                    client_request_id=str(op.operation_id),
                ),
            )
            sync_candidates_for_found_report(db, fr)
            db.refresh(fr)
            sync_rec = SyncOperation(
                operation_id=op.operation_id,
                client_uuid=op.client_uuid,
                device_id=op.device_id,
                user_id=staff_user.id,
                helpdesk_id=op.helpdesk_id,
                operation_type=op.operation_type,
                entity_type="found_report",
                entity_id=fr.id,
                base_version=op.base_version,
                payload=op.payload,
                sync_state=SyncState.APPLIED,
                server_snapshot=_found_snapshot(fr),
                processed_at=now,
            )
            db.add(sync_rec)
            db.commit()
            realtime_hub.publish_sync(
                event_type="report.synced",
                payload={"report_ref": fr.report_ref, "type": "found"},
                helpdesk_ids=[op.helpdesk_id],
            )
            results.append(sync_rec)
            applied += 1

        elif op.operation_type == "UPDATE_FOUND_REPORT":
            if not op.entity_id:
                raise AppError("ENTITY_ID_REQUIRED", "entity_id is required for UPDATE_FOUND_REPORT", status_code=422)
            fr = db.execute(
                select(FoundReport).where(FoundReport.id == op.entity_id).with_for_update()
            ).scalar_one_or_none()
            if fr is None:
                sync_rec = SyncOperation(
                    operation_id=op.operation_id,
                    client_uuid=op.client_uuid,
                    device_id=op.device_id,
                    user_id=staff_user.id,
                    helpdesk_id=op.helpdesk_id,
                    operation_type=op.operation_type,
                    entity_type="found_report",
                    entity_id=op.entity_id,
                    base_version=op.base_version,
                    payload=op.payload,
                    sync_state=SyncState.REJECTED,
                    conflict_reason="Target found report no longer exists",
                    processed_at=now,
                )
                db.add(sync_rec)
                db.commit()
                results.append(sync_rec)
                rejected += 1
                continue

            if op.base_version is not None and op.base_version != fr.version:
                sync_rec = SyncOperation(
                    operation_id=op.operation_id,
                    client_uuid=op.client_uuid,
                    device_id=op.device_id,
                    user_id=staff_user.id,
                    helpdesk_id=op.helpdesk_id,
                    operation_type=op.operation_type,
                    entity_type="found_report",
                    entity_id=fr.id,
                    base_version=op.base_version,
                    payload=op.payload,
                    sync_state=SyncState.CONFLICT,
                    server_snapshot=_found_snapshot(fr),
                    conflict_reason=f"Version conflict: client base_version={op.base_version}, server version={fr.version}",
                    processed_at=now,
                )
                db.add(sync_rec)
                record_audit_log(
                    db,
                    actor=staff_user,
                    helpdesk_id=op.helpdesk_id,
                    action="SYNC_VERSION_CONFLICT",
                    entity_type="found_report",
                    entity_id=fr.id,
                    metadata={"operation_id": str(op.operation_id), "base_version": op.base_version, "server_version": fr.version},
                )
                db.commit()
                results.append(sync_rec)
                conflicts += 1
                continue

            for field in ("observed_name", "approx_age", "clothing_desc", "identifying_desc", "notes"):
                if field in op.payload:
                    setattr(fr, field, op.payload[field])
            if "custody_status" in op.payload:
                fr.custody_status = CustodyStatus(op.payload["custody_status"])
            fr.version += 1
            db.commit()
            sync_candidates_for_found_report(db, fr)
            db.refresh(fr)

            sync_rec = SyncOperation(
                operation_id=op.operation_id,
                client_uuid=op.client_uuid,
                device_id=op.device_id,
                user_id=staff_user.id,
                helpdesk_id=op.helpdesk_id,
                operation_type=op.operation_type,
                entity_type="found_report",
                entity_id=fr.id,
                base_version=op.base_version,
                payload=op.payload,
                sync_state=SyncState.APPLIED,
                server_snapshot=_found_snapshot(fr),
                processed_at=now,
            )
            db.add(sync_rec)
            db.commit()
            results.append(sync_rec)
            applied += 1

        elif op.operation_type == "CREATE_MISSING_REPORT":
            p = op.payload
            mr = create_staff_missing_report(
                db,
                staff_user=staff_user,
                payload=StaffMissingReportCreateIn(
                    event_id=uuid.UUID(p["event_id"]),
                    origin_helpdesk_id=op.helpdesk_id,
                    subject_name=p.get("subject_name"),
                    approx_age=p.get("approx_age"),
                    gender=p.get("gender"),
                    preferred_lang=p.get("preferred_lang", "en"),
                    last_seen_zone=p["last_seen_zone"],
                    clothing_desc=p.get("clothing_desc"),
                    identifying_desc=p.get("identifying_desc"),
                    notes=p.get("notes"),
                    client_request_id=str(op.operation_id),
                ),
            )
            sync_candidates_for_missing_report(db, mr)
            db.refresh(mr)
            sync_rec = SyncOperation(
                operation_id=op.operation_id,
                client_uuid=op.client_uuid,
                device_id=op.device_id,
                user_id=staff_user.id,
                helpdesk_id=op.helpdesk_id,
                operation_type=op.operation_type,
                entity_type="missing_report",
                entity_id=mr.id,
                base_version=op.base_version,
                payload=op.payload,
                sync_state=SyncState.APPLIED,
                server_snapshot={"id": str(mr.id), "report_ref": mr.report_ref, "version": mr.version},
                processed_at=now,
            )
            db.add(sync_rec)
            db.commit()
            results.append(sync_rec)
            applied += 1

        elif op.operation_type == "ADD_CASE_NOTE":
            if not op.entity_id:
                raise AppError("ENTITY_ID_REQUIRED", "entity_id (case_id) is required for ADD_CASE_NOTE", status_code=422)
            note = add_case_note(
                db,
                staff_user=staff_user,
                case_id=op.entity_id,
                note_text=op.payload.get("note_text", ""),
                is_internal=True,
            )
            sync_rec = SyncOperation(
                operation_id=op.operation_id,
                client_uuid=op.client_uuid,
                device_id=op.device_id,
                user_id=staff_user.id,
                helpdesk_id=op.helpdesk_id,
                operation_type=op.operation_type,
                entity_type="case_note",
                entity_id=note.id,
                base_version=op.base_version,
                payload=op.payload,
                sync_state=SyncState.APPLIED,
                processed_at=now,
            )
            db.add(sync_rec)
            db.commit()
            results.append(sync_rec)
            applied += 1

    return SyncPushOut(
        results=results,
        applied_count=applied,
        conflict_count=conflicts,
        rejected_count=rejected,
    )


def resolve_sync_conflict(
    db: Session,
    *,
    staff_user: User,
    sync_op_id: uuid.UUID,
    resolution: str,
) -> SyncOperation:
    op = db.execute(select(SyncOperation).where(SyncOperation.id == sync_op_id)).scalar_one_or_none()
    if op is None:
        raise AppError("SYNC_OP_NOT_FOUND", "Sync operation not found", status_code=404)
    assert_helpdesk_scope(db, staff_user, op.helpdesk_id)
    if op.sync_state != SyncState.CONFLICT:
        raise AppError("NOT_IN_CONFLICT", "Sync operation is not in CONFLICT state", status_code=409)

    if resolution == "KEEP_SERVER":
        op.sync_state = SyncState.REJECTED
        op.conflict_reason = "Resolved by keeping newer server version"
        record_audit_log(
            db,
            actor=staff_user,
            helpdesk_id=op.helpdesk_id,
            action="SYNC_CONFLICT_RESOLVED_KEEP_SERVER",
            entity_type="sync_operation",
            entity_id=op.id,
            metadata={"entity_id": str(op.entity_id)},
        )
        db.commit()
        db.refresh(op)
        return op

    # APPLY_CLIENT_OVERRIDE
    if op.entity_type == "found_report" and op.entity_id:
        fr = db.execute(select(FoundReport).where(FoundReport.id == op.entity_id).with_for_update()).scalar_one()
        for field in ("observed_name", "approx_age", "clothing_desc", "identifying_desc", "notes"):
            if field in op.payload:
                setattr(fr, field, op.payload[field])
        if "custody_status" in op.payload:
            fr.custody_status = CustodyStatus(op.payload["custody_status"])
        fr.version += 1
        op.sync_state = SyncState.APPLIED
        op.server_snapshot = _found_snapshot(fr)
        op.conflict_reason = "Resolved via explicit client override"
        record_audit_log(
            db,
            actor=staff_user,
            helpdesk_id=op.helpdesk_id,
            action="SYNC_CONFLICT_RESOLVED_OVERRIDE",
            entity_type="found_report",
            entity_id=fr.id,
            metadata={"new_version": fr.version},
        )
        db.commit()
        sync_candidates_for_found_report(db, fr)
        db.refresh(op)
    return op


def pull_scoped_offline_bundle(db: Session, *, since: datetime | None = None) -> SyncPullOut:
    now = datetime.now(timezone.utc)
    desks = db.execute(select(Helpdesk).where(Helpdesk.is_public_listed.is_(True))).scalars().all()

    fr_stmt = select(FoundReport).order_by(FoundReport.updated_at.desc()).limit(200)
    mr_stmt = select(MissingReport).order_by(MissingReport.updated_at.desc()).limit(200)
    if since:
        fr_stmt = fr_stmt.where(FoundReport.updated_at >= since)
        mr_stmt = mr_stmt.where(MissingReport.updated_at >= since)

    found_reports = db.execute(fr_stmt).scalars().all()
    missing_reports = db.execute(mr_stmt).scalars().all()

    # Minimal cached active tags for offline staff lookup (no guardian passwords/OTPs)
    tag_rows = db.execute(
        select(QrTag, Member)
        .outerjoin(Member, QrTag.active_member_id == Member.id)
        .where(QrTag.status == TagStatus.ASSIGNED)
        .limit(500)
    ).all()

    return SyncPullOut(
        server_time=now,
        helpdesks=[
            {
                "id": str(d.id),
                "event_id": str(d.event_id),
                "code": d.code,
                "name": d.name,
                "zone": d.zone,
                "operating_status": d.operating_status.value,
            }
            for d in desks
        ],
        found_reports=[_found_snapshot(fr) for fr in found_reports],
        missing_reports=[
            {
                "id": str(mr.id),
                "report_ref": mr.report_ref,
                "subject_name": mr.subject_name,
                "approx_age": mr.approx_age,
                "last_seen_zone": mr.last_seen_zone,
                "clothing_desc": mr.clothing_desc,
                "status": mr.status.value,
                "version": mr.version,
                "updated_at": mr.updated_at.isoformat(),
            }
            for mr in missing_reports
        ],
        cached_tags=[
            {
                "printable_ref": tag.printable_ref,
                "token_hash": tag.token_hash,
                "status": tag.status.value,
                "member_name": member.full_name if member else None,
                "approx_age": member.approx_age if member else None,
                "event_clothing": member.event_clothing if member else None,
            }
            for tag, member in tag_rows
        ],
    )
