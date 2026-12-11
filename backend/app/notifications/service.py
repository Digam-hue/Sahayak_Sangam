from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.auth import User, UserRole
from app.models.family import FamilyGuardian
from app.models.ops import (
    DeliveryStatus,
    Notification,
    NotificationChannel,
    NotificationPriority,
)
from app.realtime.hub import realtime_hub


def create_durable_notification(
    db: Session,
    *,
    user_id: uuid.UUID,
    event_id: uuid.UUID | None,
    category: str,
    priority: NotificationPriority,
    title_key: str,
    body_params: dict[str, Any],
    case_ref: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    channel: NotificationChannel = NotificationChannel.IN_APP,
    settings: Settings | None = None,
) -> Notification:
    delivery_status = DeliveryStatus.SENT
    if channel in (NotificationChannel.SMS, NotificationChannel.EMAIL):
        if settings and settings.NOTIFICATION_PROVIDER == "mock":
            delivery_status = DeliveryStatus.MOCK_DELIVERED
        else:
            delivery_status = DeliveryStatus.PENDING

    notif = Notification(
        user_id=user_id,
        event_id=event_id,
        category=category,
        priority=priority,
        title_key=title_key,
        body_params=body_params,
        case_ref=case_ref,
        entity_type=entity_type,
        entity_id=entity_id,
        is_read=False,
        channel=channel,
        delivery_status=delivery_status,
        retry_count=0,
        created_at=datetime.now(timezone.utc),
    )
    db.add(notif)
    db.flush()

    realtime_hub.publish_sync(
        event_type="notification.created",
        payload={
            "id": str(notif.id),
            "title_key": title_key,
            "priority": priority.value,
            "case_ref": case_ref,
        },
        user_ids=[user_id],
        include_global_staff=False,
    )
    return notif


def notify_family_guardians(
    db: Session,
    *,
    family_id: uuid.UUID,
    event_id: uuid.UUID,
    category: str,
    priority: NotificationPriority,
    title_key: str,
    body_params: dict[str, Any],
    case_ref: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> list[Notification]:
    guardian_ids = db.execute(
        select(FamilyGuardian.user_id).where(
            FamilyGuardian.family_id == family_id,
            FamilyGuardian.is_verified.is_(True),
        )
    ).scalars().all()
    created: list[Notification] = []
    for uid in guardian_ids:
        created.append(
            create_durable_notification(
                db,
                user_id=uid,
                event_id=event_id,
                category=category,
                priority=priority,
                title_key=title_key,
                body_params=body_params,
                case_ref=case_ref,
                entity_type=entity_type,
                entity_id=entity_id,
            )
        )
    return created


def notify_officers_and_managers(
    db: Session,
    *,
    event_id: uuid.UUID,
    category: str,
    priority: NotificationPriority,
    title_key: str,
    body_params: dict[str, Any],
    case_ref: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> list[Notification]:
    staff_ids = db.execute(
        select(User.id).where(
            User.is_active.is_(True),
            User.role.in_([UserRole.OFFICER, UserRole.HELPDESK_MANAGER, UserRole.SUPER_ADMIN]),
        )
    ).scalars().all()
    created: list[Notification] = []
    for uid in staff_ids:
        created.append(
            create_durable_notification(
                db,
                user_id=uid,
                event_id=event_id,
                category=category,
                priority=priority,
                title_key=title_key,
                body_params=body_params,
                case_ref=case_ref,
                entity_type=entity_type,
                entity_id=entity_id,
            )
        )
    return created
