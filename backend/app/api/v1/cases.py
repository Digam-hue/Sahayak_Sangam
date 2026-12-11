import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.auth import User, UserRole
from app.models.case import AuditLog, CaseAssignment, CaseStatus, ReunificationCase
from app.schemas.cases import (
    AuditLogOut,
    CaseAssignIn,
    CaseCreateFromFoundIn,
    CaseEscalateIn,
    CaseHandoverIn,
    CaseNoteCreateIn,
    CaseNoteOut,
    CaseUnlinkIn,
    CaseVerifyIn,
    FamilyCaseSummaryOut,
    MatchReviewIn,
    ReunificationCaseDetailOut,
    ReunificationCaseOut,
    VerificationRecordOut,
)
from app.schemas.reports import StaffMissingCaseCloseIn
from app.security.deps import require_roles
from app.services.case_service import (
    add_case_note,
    assign_case,
    close_reunification_case_verified,
    complete_handover,
    create_case_from_found_report,
    escalate_case,
    get_case_detail,
    list_family_cases,
    review_match_candidate,
    serialize_reunification_case,
    unlink_case,
    verify_case,
)

router = APIRouter(tags=["Cases, Verification & Audit"])


@router.post("/staff/matches/{candidate_id}/review")
def officer_review_candidate(
    candidate_id: uuid.UUID,
    payload: MatchReviewIn,
    current_user: User = Depends(require_roles(UserRole.OFFICER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    cand, case = review_match_candidate(
        db, officer_user=current_user, candidate_id=candidate_id, payload=payload
    )
    return {
        "candidate_id": str(cand.id),
        "candidate_status": cand.status.value,
        "case": ReunificationCaseOut.model_validate(case) if case else None,
    }


@router.get("/staff/reunification-cases", response_model=list[ReunificationCaseOut])
def staff_list_cases(
    status: CaseStatus | None = Query(default=None),
    helpdesk_id: uuid.UUID | None = Query(default=None),
    escalated_only: bool = Query(default=False),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> list[ReunificationCaseOut]:
    stmt = select(ReunificationCase).order_by(ReunificationCase.updated_at.desc())
    if status:
        stmt = stmt.where(ReunificationCase.status == status)
    if helpdesk_id:
        stmt = stmt.where(ReunificationCase.current_helpdesk_id == helpdesk_id)
    if escalated_only:
        stmt = stmt.where(ReunificationCase.is_escalated.is_(True))
    if q:
        stmt = stmt.where(ReunificationCase.case_ref.ilike(f"%{q.strip()}%"))
    cases = db.execute(stmt.offset(offset).limit(limit)).scalars().all()
    return [serialize_reunification_case(db, c) for c in cases]


@router.get("/staff/cases/{case_id}/assignments")
def staff_list_case_assignments(
    case_id: uuid.UUID,
    _: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.execute(
        select(CaseAssignment)
        .where(CaseAssignment.case_id == case_id)
        .order_by(CaseAssignment.created_at.desc())
    ).scalars().all()
    return [
        {
            "id": str(a.id),
            "case_id": str(a.case_id),
            "from_helpdesk_id": str(a.from_helpdesk_id) if a.from_helpdesk_id else None,
            "to_helpdesk_id": str(a.to_helpdesk_id),
            "assigned_officer_id": str(a.assigned_officer_id) if a.assigned_officer_id else None,
            "reason": a.reason,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.post("/staff/reunification-cases", response_model=ReunificationCaseOut, status_code=201)
def staff_initiate_case_from_found(
    payload: CaseCreateFromFoundIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> ReunificationCaseOut:
    case = create_case_from_found_report(
        db, staff_user=current_user, found_report_id=payload.found_report_id, notes=payload.notes
    )
    return ReunificationCaseOut.model_validate(case)


@router.get("/staff/cases/{case_id}", response_model=ReunificationCaseDetailOut)
def staff_get_case_detail(
    case_id: uuid.UUID,
    _: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> ReunificationCaseDetailOut:
    return get_case_detail(db, case_id=case_id)


@router.post("/staff/cases/{case_id}/verify")
def officer_verify_case(
    case_id: uuid.UUID,
    payload: CaseVerifyIn,
    current_user: User = Depends(require_roles(UserRole.OFFICER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    case, ver = verify_case(db, officer_user=current_user, case_id=case_id, payload=payload)
    return {
        "case": ReunificationCaseOut.model_validate(case),
        "verification": VerificationRecordOut.model_validate(ver),
    }


@router.post("/staff/cases/{case_id}/handover", response_model=ReunificationCaseOut)
def officer_complete_handover(
    case_id: uuid.UUID,
    payload: CaseHandoverIn,
    current_user: User = Depends(require_roles(UserRole.OFFICER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> ReunificationCaseOut:
    case = complete_handover(db, officer_user=current_user, case_id=case_id, payload=payload)
    return ReunificationCaseOut.model_validate(case)


@router.post("/staff/cases/{case_id}/close", response_model=ReunificationCaseOut)
def staff_close_verified_case(
    case_id: uuid.UUID,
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
) -> ReunificationCaseOut:
    case = close_reunification_case_verified(db, staff_user=current_user, case_id=case_id, payload=payload)
    return serialize_reunification_case(db, case)


@router.post("/staff/cases/{case_id}/unlink", response_model=ReunificationCaseOut)
def officer_unlink_case(
    case_id: uuid.UUID,
    payload: CaseUnlinkIn,
    current_user: User = Depends(require_roles(UserRole.OFFICER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> ReunificationCaseOut:
    case = unlink_case(db, officer_user=current_user, case_id=case_id, reason=payload.reason)
    return ReunificationCaseOut.model_validate(case)


@router.post("/staff/cases/{case_id}/escalate", response_model=ReunificationCaseOut)
def staff_escalate_case(
    case_id: uuid.UUID,
    payload: CaseEscalateIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> ReunificationCaseOut:
    case = escalate_case(db, staff_user=current_user, case_id=case_id, reason=payload.reason)
    return ReunificationCaseOut.model_validate(case)


@router.post("/staff/cases/{case_id}/assign", response_model=ReunificationCaseOut)
def staff_assign_case(
    case_id: uuid.UUID,
    payload: CaseAssignIn,
    current_user: User = Depends(
        require_roles(UserRole.HELPDESK_MANAGER, UserRole.OFFICER, UserRole.SUPER_ADMIN)
    ),
    db: Session = Depends(get_db),
) -> ReunificationCaseOut:
    case = assign_case(db, staff_user=current_user, case_id=case_id, payload=payload)
    return ReunificationCaseOut.model_validate(case)


@router.post("/staff/cases/{case_id}/notes", response_model=CaseNoteOut, status_code=201)
def staff_add_case_note(
    case_id: uuid.UUID,
    payload: CaseNoteCreateIn,
    current_user: User = Depends(
        require_roles(
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> CaseNoteOut:
    note = add_case_note(
        db,
        staff_user=current_user,
        case_id=case_id,
        note_text=payload.note_text,
        is_internal=payload.is_internal,
    )
    return CaseNoteOut.model_validate(note)


@router.get("/family/cases", response_model=list[FamilyCaseSummaryOut])
def guardian_list_cases(
    current_user: User = Depends(require_roles(UserRole.GUARDIAN)),
    db: Session = Depends(get_db),
) -> list[FamilyCaseSummaryOut]:
    return list_family_cases(db, guardian_user=current_user)


@router.get("/admin/audit-logs", response_model=list[AuditLogOut])
def admin_list_audit_logs(
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.OFFICER)),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    logs = db.execute(stmt.limit(limit)).scalars().all()
    return [AuditLogOut.model_validate(log) for log in logs]
