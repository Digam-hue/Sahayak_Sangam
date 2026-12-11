from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.case import AuditLog
from app.security.passwords import hash_token

_SENSITIVE_KEYS = {"token", "raw_token", "otp", "password", "activation_code", "refresh_token", "secret"}


def _scrub_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    clean: dict[str, Any] = {}
    for k, v in data.items():
        if k.lower() in _SENSITIVE_KEYS:
            clean[k] = "[REDACTED]"
        elif isinstance(v, dict):
            clean[k] = _scrub_metadata(v)
        else:
            clean[k] = v
    return clean


def record_audit_log(
    db: Session,
    *,
    actor: User | None,
    actor_role: str | None = None,
    helpdesk_id: uuid.UUID | None = None,
    action: str,
    entity_type: str,
    entity_id: str | uuid.UUID,
    metadata: dict[str, Any] | None = None,
    client_ip: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor.id if actor else None,
        actor_role=actor_role or (actor.role.value if actor else "SYSTEM"),
        helpdesk_id=helpdesk_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        audit_metadata=_scrub_metadata(metadata),
        ip_hash=hash_token(client_ip) if client_ip else None,
        created_at=datetime.now(timezone.utc),
    )
    db.add(entry)
    return entry
