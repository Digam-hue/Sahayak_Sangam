import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.models.auth import User, UserRole
from app.models.family import FamilyGuardian
from app.models.report import (
    FoundReport,
    MissingReport,
    PublicDisclosure,
    PublicFoundTip,
    ReportStatus,
    TipTriageStatus,
)
from app.schemas.qr_family import TagScanLocationIn, TagScanLocationOut
from app.schemas.reports import (
    FamilyMissingReportCreateIn,
    FamilyMissingReportUpdateIn,
    FoundReportCreateIn,
    FoundReportOut,
    FoundReportUpdateIn,
    MissingReportOut,
    PublicDisclosureCreateIn,
    PublicDisclosureOut,
    PublicFoundTipCreateIn,
    PublicFoundTipOut,
    StaffMissingCaseCloseIn,
    StaffMissingLocationUpdateIn,
    StaffMissingReportCreateIn,
    StaffTipTriageIn,
)
from app.security.deps import get_user_helpdesk_ids, require_roles
from app.security.rate_limit import rate_limit
from app.services.matching_service import (
    sync_candidates_for_found_report,
    sync_candidates_for_missing_report,
)
from app.services.report_service import (
    approve_public_disclosure,
    close_staff_missing_report,
    create_family_missing_report,
    create_staff_found_report,
    create_staff_missing_report,
    record_public_matched_report_location,
    revoke_public_disclosure,
    serialize_missing_report,
    submit_public_found_tip,
    triage_public_tip,
    update_family_missing_report,
    update_staff_found_report,
    update_staff_missing_location,
)

router = APIRouter(tags=["Reports, Tips & Public Disclosure"])


@router.post("/family/missing-reports", response_model=MissingReportOut, status_code=201)
def family_create_missing_report(
    payload: FamilyMissingReportCreateIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> MissingReportOut:
    report = create_family_missing_report(db, guardian_user=current_user, payload=payload)
    sync_candidates_for_missing_report(db, report)
    db.refresh(report)
    return serialize_missing_report(db, report)


@router.patch("/family/missing-reports/{report_id}", response_model=MissingReportOut)
def family_patch_missing_report(
    report_id: uuid.UUID,
    payload: FamilyMissingReportUpdateIn,
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> MissingReportOut:
    report = update_family_missing_report(
        db, guardian_user=current_user, report_id=report_id, payload=payload
    )
    sync_candidates_for_missing_report(db, report)
    db.refresh(report)
    return serialize_missing_report(db, report)


@router.get("/family/missing-reports", response_model=list[MissingReportOut])
def family_list_missing_reports(
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> list[MissingReportOut]:
    family_ids = db.execute(
        select(FamilyGuardian.family_id).where(
            FamilyGuardian.user_id == current_user.id,
            FamilyGuardian.is_verified.is_(True),
        )
    ).scalars().all()
    if not family_ids:
        return []
    reports = db.execute(
        select(MissingReport)
        .where(MissingReport.family_id.in_(family_ids))
        .order_by(MissingReport.created_at.desc())
    ).scalars().all()
    return [serialize_missing_report(db, r) for r in reports]


@router.post("/staff/missing-reports", response_model=MissingReportOut, status_code=201)
def staff_create_missing_report(
    payload: StaffMissingReportCreateIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> MissingReportOut:
    report = create_staff_missing_report(db, staff_user=current_user, payload=payload)
    sync_candidates_for_missing_report(db, report)
    db.refresh(report)
    return serialize_missing_report(db, report)


@router.get("/staff/missing-reports", response_model=list[MissingReportOut])
def staff_list_missing_reports(
    status: ReportStatus | None = Query(default=None),
    zone: str | None = Query(default=None, max_length=120),
    _: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> list[MissingReportOut]:
    stmt = select(MissingReport).order_by(MissingReport.created_at.desc())
    if status:
        stmt = stmt.where(MissingReport.status == status)
    if zone:
        stmt = stmt.where(MissingReport.last_seen_zone.ilike(f"%{zone.strip()}%"))
    reports = db.execute(stmt).scalars().all()
    return [serialize_missing_report(db, r) for r in reports]


@router.post("/staff/missing-reports/{report_id}/location", response_model=MissingReportOut)
def staff_update_missing_report_location(
    report_id: uuid.UUID,
    payload: StaffMissingLocationUpdateIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> MissingReportOut:
    report = update_staff_missing_location(
        db, staff_user=current_user, report_id=report_id, payload=payload
    )
    return serialize_missing_report(db, report)


@router.post("/staff/missing-reports/{report_id}/close", response_model=MissingReportOut)
def staff_close_missing_report_case(
    report_id: uuid.UUID,
    payload: StaffMissingCaseCloseIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> MissingReportOut:
    report = close_staff_missing_report(
        db, staff_user=current_user, report_id=report_id, payload=payload
    )
    return serialize_missing_report(db, report)


@router.post("/staff/found-reports", response_model=FoundReportOut, status_code=201)
def staff_create_found_report(
    payload: FoundReportCreateIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> FoundReportOut:
    report = create_staff_found_report(db, staff_user=current_user, payload=payload)
    sync_candidates_for_found_report(db, report)
    db.refresh(report)
    return FoundReportOut.model_validate(report)


@router.get("/staff/found-reports", response_model=list[FoundReportOut])
def staff_list_found_reports(
    status: ReportStatus | None = Query(default=None),
    helpdesk_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> list[FoundReportOut]:
    stmt = select(FoundReport).order_by(FoundReport.created_at.desc())
    if status:
        stmt = stmt.where(FoundReport.status == status)
    if helpdesk_id:
        stmt = stmt.where(FoundReport.current_helpdesk_id == helpdesk_id)
    # Note: shared helpdesk network allows staff to coordinate across desks,
    # while mutations remain helpdesk-scoped.
    reports = db.execute(stmt).scalars().all()
    return [FoundReportOut.model_validate(r) for r in reports]


@router.patch("/staff/found-reports/{report_id}", response_model=FoundReportOut)
def staff_update_found_report(
    report_id: uuid.UUID,
    payload: FoundReportUpdateIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> FoundReportOut:
    report = update_staff_found_report(db, staff_user=current_user, report_id=report_id, payload=payload)
    sync_candidates_for_found_report(db, report)
    db.refresh(report)
    return FoundReportOut.model_validate(report)


@router.post("/staff/missing-reports/{report_id}/disclosure", response_model=PublicDisclosureOut)
def staff_approve_disclosure(
    report_id: uuid.UUID,
    payload: PublicDisclosureCreateIn,
    current_user: User = Depends(
        require_roles(UserRole.HELPDESK_MANAGER, UserRole.OFFICER, UserRole.SUPER_ADMIN)
    ),
    db: Session = Depends(get_db),
) -> PublicDisclosureOut:
    disc = approve_public_disclosure(
        db, officer_user=current_user, missing_report_id=report_id, payload=payload
    )
    return PublicDisclosureOut.model_validate(disc)


@router.delete("/staff/missing-reports/{report_id}/disclosure", status_code=204)
def staff_revoke_disclosure(
    report_id: uuid.UUID,
    _: User = Depends(
        require_roles(UserRole.HELPDESK_MANAGER, UserRole.OFFICER, UserRole.SUPER_ADMIN)
    ),
    db: Session = Depends(get_db),
) -> None:
    revoke_public_disclosure(db, missing_report_id=report_id)


@router.post(
    "/public/found-tips",
    response_model=PublicFoundTipOut,
    status_code=201,
    dependencies=[Depends(rate_limit("public_found_tip", max_requests=20, window_seconds=60))],
)
def public_submit_tip(
    payload: PublicFoundTipCreateIn,
    request: Request,
    db: Session = Depends(get_db),
) -> PublicFoundTipOut:
    tip = submit_public_found_tip(
        db,
        payload=payload,
        client_ip=request.client.host if request.client else None,
    )
    return PublicFoundTipOut.model_validate(tip)


@router.post(
    "/public/missing/{report_id}/report-location",
    response_model=TagScanLocationOut,
    dependencies=[Depends(rate_limit("public_report_location", max_requests=25, window_seconds=60))],
)
def public_report_matched_location(
    report_id: uuid.UUID,
    payload: TagScanLocationIn,
    request: Request,
    db: Session = Depends(get_db),
) -> TagScanLocationOut:
    return record_public_matched_report_location(
        db,
        report_id=report_id,
        payload=payload,
        client_ip=request.client.host if request.client else None,
    )


@router.get("/staff/public-tips", response_model=list[PublicFoundTipOut])
def staff_list_public_tips(
    triage_status: TipTriageStatus | None = Query(default=None),
    _: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> list[PublicFoundTipOut]:
    stmt = select(PublicFoundTip).order_by(PublicFoundTip.created_at.desc())
    if triage_status:
        stmt = stmt.where(PublicFoundTip.triage_status == triage_status)
    tips = db.execute(stmt).scalars().all()
    return [PublicFoundTipOut.model_validate(t) for t in tips]


@router.post("/staff/public-tips/{tip_id}/triage")
def staff_triage_tip(
    tip_id: uuid.UUID,
    payload: StaffTipTriageIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> dict:
    tip, found_report = triage_public_tip(
        db, staff_user=current_user, tip_id=tip_id, payload=payload
    )
    if found_report is not None:
        sync_candidates_for_found_report(db, found_report)
        db.refresh(found_report)
    return {
        "tip": PublicFoundTipOut.model_validate(tip),
        "found_report": FoundReportOut.model_validate(found_report) if found_report else None,
    }
