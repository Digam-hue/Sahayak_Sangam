from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.models.auth import User
from app.models.ops import DeliveryStatus, Notification, NotificationChannel, NotificationPriority
from app.security.deps import get_current_user

router = APIRouter(tags=["Notifications & Localization"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    category: str
    priority: NotificationPriority
    title_key: str
    body_params: dict[str, Any]
    case_ref: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    is_read: bool
    read_at: datetime | None = None
    channel: NotificationChannel
    delivery_status: DeliveryStatus
    retry_count: int
    created_at: datetime


class NotificationListOut(BaseModel):
    unread_count: int
    items: list[NotificationOut]


@router.get("/notifications", response_model=NotificationListOut)
def list_my_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationListOut:
    unread_count = db.execute(
        select(func.count(Notification.id)).where(
            Notification.user_id == current_user.id,
            Notification.is_read.is_(False),
        )
    ).scalar_one()

    stmt = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = db.execute(stmt.order_by(Notification.created_at.desc()).limit(limit)).scalars().all()
    return NotificationListOut(
        unread_count=unread_count,
        items=[NotificationOut.model_validate(r) for r in rows],
    )


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationOut:
    notif = db.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
        )
    ).scalar_one_or_none()
    if notif is None:
        raise AppError("NOTIFICATION_NOT_FOUND", "Notification not found", status_code=404)
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notif)
    return NotificationOut.model_validate(notif)


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=now)
    )
    db.commit()
    return {"status": "ok"}


@router.get("/localization/languages")
def list_supported_languages() -> list[dict[str, str]]:
    return [
        {"code": "en", "label": "English", "native_label": "English"},
        {"code": "te", "label": "Telugu", "native_label": "తెలుగు"},
        {"code": "hi", "label": "Hindi", "native_label": "हिन्दी"},
    ]
