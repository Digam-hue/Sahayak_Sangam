import csv
from datetime import datetime
import io
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.auth import Helpdesk, User, UserRole
from app.models.case import CaseStatus, ReunificationCase, VerificationRecord
from app.models.family import Family, Member
from app.models.matching import CandidateStatus, ClaimStatus, MatchCandidate, MatchClaim
from app.models.ops import SyncOperation, SyncState
from app.models.qr import QrTag, TagStatus
from app.models.report import FoundReport, MissingReport, ReportStatus
from app.security.deps import require_roles

router = APIRouter(prefix="/admin/analytics", tags=["Analytics & Reporting"])

_UNMATCHED_REPORT_STATES = [
    ReportStatus.OPEN,
    ReportStatus.SEARCHING,
    ReportStatus.POTENTIAL_MATCH,
]


def _compute_analytics(
    db: Session,
    *,
    helpdesk_id: uuid.UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict:
    total_families = db.execute(select(func.count(Family.id))).scalar_one()
    total_members = db.execute(
        select(func.count(Member.id)).where(Member.deleted_at.is_(None))
    ).scalar_one()

    tag_rows = db.execute(select(QrTag.status, func.count(QrTag.id)).group_by(QrTag.status)).all()
    tag_counts = {s.value: 0 for s in TagStatus}
    for st, cnt in tag_rows:
        tag_counts[st.value] = cnt

    mr_stmt = select(func.count(MissingReport.id)).where(
        MissingReport.status.in_(_UNMATCHED_REPORT_STATES)
    )
    fr_stmt = select(func.count(FoundReport.id)).where(
        FoundReport.status.in_(_UNMATCHED_REPORT_STATES)
    )
    case_pending_stmt = select(func.count(ReunificationCase.id)).where(
        ReunificationCase.status.in_([CaseStatus.VERIFICATION_PENDING, CaseStatus.APPROVED])
    )
    reunited_stmt = select(func.count(ReunificationCase.id)).where(
        ReunificationCase.status.in_([CaseStatus.REUNITED, CaseStatus.CLOSED])
    )
    escalated_stmt = select(func.count(ReunificationCase.id)).where(
        ReunificationCase.is_escalated.is_(True),
        ReunificationCase.status != CaseStatus.CANCELLED,
    )

    if helpdesk_id:
        mr_stmt = mr_stmt.where(MissingReport.assigned_helpdesk_id == helpdesk_id)
        fr_stmt = fr_stmt.where(FoundReport.current_helpdesk_id == helpdesk_id)
        case_pending_stmt = case_pending_stmt.where(ReunificationCase.current_helpdesk_id == helpdesk_id)
        reunited_stmt = reunited_stmt.where(ReunificationCase.current_helpdesk_id == helpdesk_id)
        escalated_stmt = escalated_stmt.where(ReunificationCase.current_helpdesk_id == helpdesk_id)

    if date_from:
        mr_stmt = mr_stmt.where(MissingReport.created_at >= date_from)
        fr_stmt = fr_stmt.where(FoundReport.created_at >= date_from)
        reunited_stmt = reunited_stmt.where(ReunificationCase.created_at >= date_from)
    if date_to:
        mr_stmt = mr_stmt.where(MissingReport.created_at <= date_to)
        fr_stmt = fr_stmt.where(FoundReport.created_at <= date_to)
        reunited_stmt = reunited_stmt.where(ReunificationCase.created_at <= date_to)

    pending_candidates = db.execute(
        select(func.count(MatchCandidate.id)).where(
            MatchCandidate.status.in_([CandidateStatus.SUGGESTED, CandidateStatus.CLAIMED])
        )
    ).scalar_one()
    pending_claims = db.execute(
        select(func.count(MatchClaim.id)).where(MatchClaim.status == ClaimStatus.PENDING)
    ).scalar_one()
    sync_conflicts = db.execute(
        select(func.count(SyncOperation.id)).where(SyncOperation.sync_state == SyncState.CONFLICT)
    ).scalar_one()

    # Average minutes to initial match
    match_pairs = db.execute(
        select(MissingReport.created_at, func.min(MatchCandidate.created_at))
        .join(MatchCandidate, MatchCandidate.missing_report_id == MissingReport.id)
        .group_by(MissingReport.id, MissingReport.created_at)
    ).all()
    match_durations = [
        max(0.0, (first_match - mr_created).total_seconds() / 60.0)
        for mr_created, first_match in match_pairs
        if first_match and mr_created
    ]
    avg_match_min = round(sum(match_durations) / len(match_durations), 2) if match_durations else None

    # Average minutes to verified reunion
    reunion_rows = db.execute(
        select(MissingReport.created_at, VerificationRecord.handover_at)
        .join(ReunificationCase, ReunificationCase.missing_report_id == MissingReport.id)
        .join(VerificationRecord, VerificationRecord.case_id == ReunificationCase.id)
        .where(VerificationRecord.handover_at.is_not(None))
    ).all()
    reunion_durations = [
        max(0.0, (handover_at - mr_created).total_seconds() / 60.0)
        for mr_created, handover_at in reunion_rows
        if handover_at and mr_created
    ]
    avg_reunion_min = (
        round(sum(reunion_durations) / len(reunion_durations), 2) if reunion_durations else None
    )

    # Per-helpdesk breakdown
    desks = db.execute(select(Helpdesk).order_by(Helpdesk.code)).scalars().all()
    desk_activity = []
    for d in desks:
        if helpdesk_id and d.id != helpdesk_id:
            continue
        fr_cnt = db.execute(
            select(func.count(FoundReport.id)).where(FoundReport.current_helpdesk_id == d.id)
        ).scalar_one()
        active_case_cnt = db.execute(
            select(func.count(ReunificationCase.id)).where(
                ReunificationCase.current_helpdesk_id == d.id,
                ReunificationCase.status.in_([CaseStatus.VERIFICATION_PENDING, CaseStatus.APPROVED]),
            )
        ).scalar_one()
        reunited_cnt = db.execute(
            select(func.count(ReunificationCase.id)).where(
                ReunificationCase.current_helpdesk_id == d.id,
                ReunificationCase.status.in_([CaseStatus.REUNITED, CaseStatus.CLOSED]),
            )
        ).scalar_one()
        desk_activity.append(
            {
                "helpdesk_id": str(d.id),
                "code": d.code,
                "name": d.name,
                "zone": d.zone,
                "operating_status": d.operating_status.value,
                "found_reports_count": fr_cnt,
                "active_cases_count": active_case_cnt,
                "reunited_cases_count": reunited_cnt,
            }
        )

    return {
        "total_families": total_families,
        "total_registered_members": total_members,
        "tag_counts": tag_counts,
        "active_unmatched_missing_reports": db.execute(mr_stmt).scalar_one(),
        "active_unmatched_found_reports": db.execute(fr_stmt).scalar_one(),
        "pending_match_candidates": pending_candidates,
        "pending_parent_claims": pending_claims,
        "verification_queue_cases": db.execute(case_pending_stmt).scalar_one(),
        "reunited_cases": db.execute(reunited_stmt).scalar_one(),
        "escalated_cases": db.execute(escalated_stmt).scalar_one(),
        "pending_sync_conflicts": sync_conflicts,
        "avg_minutes_to_initial_match": avg_match_min,
        "avg_minutes_to_verified_reunion": avg_reunion_min,
        "desk_activity": desk_activity,
    }


@router.get("/summary")
def analytics_summary(
    helpdesk_id: uuid.UUID | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    _: User = Depends(
        require_roles(UserRole.HELPDESK_MANAGER, UserRole.OFFICER, UserRole.SUPER_ADMIN)
    ),
    db: Session = Depends(get_db),
) -> dict:
    return _compute_analytics(db, helpdesk_id=helpdesk_id, date_from=date_from, date_to=date_to)


@router.get("/export")
def analytics_export_csv(
    _: User = Depends(require_roles(UserRole.OFFICER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    summary = _compute_analytics(db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Metric", "Value"])
    for k, v in summary.items():
        if k != "desk_activity":
            writer.writerow([k, str(v)])
    writer.writerow([])
    writer.writerow(["Desk Code", "Desk Name", "Zone", "Status", "Found Reports", "Active Cases", "Reunited"])
    for d in summary["desk_activity"]:
        writer.writerow(
            [
                d["code"],
                d["name"],
                d["zone"],
                d["operating_status"],
                d["found_reports_count"],
                d["active_cases_count"],
                d["reunited_cases_count"],
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sangam-analytics.csv"},
    )
