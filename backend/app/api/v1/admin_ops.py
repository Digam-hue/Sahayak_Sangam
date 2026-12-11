import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.seed import reset_and_seed_demo_data
from app.db.session import get_db
from app.models.auth import Helpdesk, User, UserRole, UserType
from app.models.event import Event
from app.schemas.auth import (
    AdminHelpdeskOut,
    HelpdeskCreateIn,
    HelpdeskUpdateIn,
    StaffUserCreateIn,
    StaffUserOut,
)
from app.security.deps import assert_helpdesk_scope, get_user_helpdesk_ids, require_roles
from app.services.auth_service import create_staff_user, deactivate_user_and_revoke_sessions

router = APIRouter(tags=["Admin & Staff Operations"])


@router.get("/admin/helpdesks", response_model=list[AdminHelpdeskOut])
def admin_list_helpdesks(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.OFFICER)),
    db: Session = Depends(get_db),
) -> list[AdminHelpdeskOut]:
    desks = db.execute(select(Helpdesk).order_by(Helpdesk.code)).scalars().all()
    return [AdminHelpdeskOut.model_validate(d) for d in desks]


@router.post("/admin/helpdesks", response_model=AdminHelpdeskOut, status_code=201)
def admin_create_helpdesk(
    payload: HelpdeskCreateIn,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminHelpdeskOut:
    event = db.execute(select(Event).where(Event.id == payload.event_id)).scalar_one_or_none()
    if event is None:
        raise AppError("EVENT_NOT_FOUND", "Event not found", status_code=404)
    existing = db.execute(select(Helpdesk).where(Helpdesk.code == payload.code.strip())).scalar_one_or_none()
    if existing is not None:
        raise AppError("HELPDESK_CODE_EXISTS", "Helpdesk code already exists", status_code=409)

    desk = Helpdesk(
        event_id=payload.event_id,
        code=payload.code.strip(),
        name=payload.name.strip(),
        zone=payload.zone.strip(),
        location_desc=payload.location_desc.strip(),
        public_contact=payload.public_contact,
        operating_status=payload.operating_status,
        is_public_listed=payload.is_public_listed,
    )
    db.add(desk)
    db.commit()
    db.refresh(desk)
    return AdminHelpdeskOut.model_validate(desk)


@router.patch("/admin/helpdesks/{helpdesk_id}", response_model=AdminHelpdeskOut)
def admin_update_helpdesk(
    helpdesk_id: uuid.UUID,
    payload: HelpdeskUpdateIn,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.HELPDESK_MANAGER)),
    db: Session = Depends(get_db),
) -> AdminHelpdeskOut:
    assert_helpdesk_scope(db, current_user, helpdesk_id)
    desk = db.execute(select(Helpdesk).where(Helpdesk.id == helpdesk_id)).scalar_one_or_none()
    if desk is None:
        raise AppError("HELPDESK_NOT_FOUND", "Helpdesk not found", status_code=404)

    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "is_public_listed" and current_user.role != UserRole.SUPER_ADMIN:
            raise AppError("FORBIDDEN", "Only super admin may change public listing visibility", status_code=403)
        setattr(desk, field, value)

    db.commit()
    db.refresh(desk)
    return AdminHelpdeskOut.model_validate(desk)


@router.get("/admin/users", response_model=list[StaffUserOut])
def admin_list_users(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> list[StaffUserOut]:
    users = db.execute(
        select(User).where(User.user_type == UserType.STAFF).order_by(User.created_at.desc())
    ).scalars().all()
    return [StaffUserOut.model_validate(u) for u in users]


@router.post("/admin/users", response_model=StaffUserOut, status_code=201)
def admin_create_user(
    payload: StaffUserCreateIn,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> StaffUserOut:
    user = create_staff_user(
        db,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        role=payload.role,
        preferred_lang=payload.preferred_lang,
        helpdesk_id=payload.helpdesk_id,
        event_id=payload.event_id,
    )
    return StaffUserOut.model_validate(user)


@router.post("/admin/users/{user_id}/deactivate", response_model=StaffUserOut)
def admin_deactivate_user(
    user_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> StaffUserOut:
    if current_user.id == user_id:
        raise AppError("SELF_DEACTIVATE_BLOCKED", "Cannot deactivate your own active admin account", status_code=400)
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise AppError("USER_NOT_FOUND", "User not found", status_code=404)
    updated = deactivate_user_and_revoke_sessions(db, user=user)
    return StaffUserOut.model_validate(updated)


@router.post("/admin/demo/reset")
def admin_reset_demo_data(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict:
    if settings.ENVIRONMENT == "production":
        raise AppError("FORBIDDEN_IN_PRODUCTION", "Demo reset is disabled in production", status_code=403)
    return reset_and_seed_demo_data(db)


@router.get("/staff/helpdesks/scoped", response_model=list[AdminHelpdeskOut])
def staff_scoped_helpdesks(
    current_user: User = Depends(
        require_roles(
            UserRole.REG_OPERATOR,
            UserRole.VOLUNTEER,
            UserRole.HELPDESK_MANAGER,
            UserRole.OFFICER,
            UserRole.SUPER_ADMIN,
        )
    ),
    db: Session = Depends(get_db),
) -> list[AdminHelpdeskOut]:
    if current_user.role in (UserRole.SUPER_ADMIN, UserRole.OFFICER):
        desks = db.execute(select(Helpdesk).order_by(Helpdesk.code)).scalars().all()
    else:
        assigned_ids = get_user_helpdesk_ids(db, current_user.id)
        if not assigned_ids:
            return []
        desks = db.execute(select(Helpdesk).where(Helpdesk.id.in_(assigned_ids))).scalars().all()
    return [AdminHelpdeskOut.model_validate(d) for d in desks]
