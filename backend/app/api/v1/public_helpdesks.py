import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.models.auth import Helpdesk, HelpdeskStatus
from app.schemas.auth import PublicHelpdeskOut

router = APIRouter(prefix="/public", tags=["Public Directory"])


@router.get("/helpdesks", response_model=list[PublicHelpdeskOut])
def list_public_helpdesks(
    zone: str | None = Query(default=None, max_length=120),
    status: HelpdeskStatus | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PublicHelpdeskOut]:
    stmt = select(Helpdesk).where(Helpdesk.is_public_listed.is_(True)).order_by(Helpdesk.zone, Helpdesk.name)
    if zone:
        stmt = stmt.where(Helpdesk.zone.ilike(f"%{zone.strip()}%"))
    if status:
        stmt = stmt.where(Helpdesk.operating_status == status)
    desks = db.execute(stmt).scalars().all()
    return [PublicHelpdeskOut.model_validate(d) for d in desks]


@router.get("/helpdesks/{helpdesk_id}", response_model=PublicHelpdeskOut)
def get_public_helpdesk(
    helpdesk_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> PublicHelpdeskOut:
    desk = db.execute(
        select(Helpdesk).where(Helpdesk.id == helpdesk_id, Helpdesk.is_public_listed.is_(True))
    ).scalar_one_or_none()
    if desk is None:
        raise AppError("HELPDESK_NOT_FOUND", "Helpdesk not found", status_code=404)
    return PublicHelpdeskOut.model_validate(desk)
