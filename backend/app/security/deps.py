from datetime import datetime, timezone
import uuid

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.auth import SessionRecord, StaffAssignment, User, UserRole
from app.security.passwords import constant_time_equals
from app.security.tokens import decode_token

ACCESS_COOKIE_NAME = "sangam_access_token"
REFRESH_COOKIE_NAME = "sangam_refresh_token"
CSRF_COOKIE_NAME = "sangam_csrf_token"
SAFE_HTTP_METHODS = {"GET", "HEAD", "OPTIONS"}


def _extract_bearer_or_cookie_token(request: Request) -> tuple[str | None, bool]:
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip(), False
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_token:
        return cookie_token, True
    return None, False


def _enforce_csrf_for_cookie_auth(request: Request) -> None:
    if request.method in SAFE_HTTP_METHODS:
        return
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    csrf_header = request.headers.get("X-CSRF-Token")
    if not csrf_cookie or not csrf_header or not constant_time_equals(csrf_cookie, csrf_header):
        raise AppError("CSRF_FAILED", "CSRF token missing or invalid", status_code=403)


def _resolve_user_from_token(
    raw_token: str,
    *,
    used_cookie: bool,
    request: Request,
    db: Session,
    settings: Settings,
) -> tuple[User, SessionRecord]:
    if used_cookie:
        _enforce_csrf_for_cookie_auth(request)

    payload = decode_token(raw_token, settings, expected_type="access")
    jti = payload.get("jti")
    sub = payload.get("sub")
    if not jti or not sub:
        raise AppError("INVALID_TOKEN", "Malformed token claims", status_code=401)

    try:
        user_id = uuid.UUID(sub)
    except ValueError as exc:
        raise AppError("INVALID_TOKEN", "Invalid subject claim", status_code=401) from exc

    now = datetime.now(timezone.utc)
    session_record = db.execute(
        select(SessionRecord).where(
            SessionRecord.token_jti == jti,
            SessionRecord.user_id == user_id,
        )
    ).scalar_one_or_none()

    if (
        session_record is None
        or session_record.revoked_at is not None
        or session_record.expires_at <= now
    ):
        raise AppError("SESSION_REVOKED", "Session is invalid or revoked", status_code=401)

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AppError("ACCOUNT_INACTIVE", "Account is inactive or deactivated", status_code=403)

    return user, session_record


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    raw_token, used_cookie = _extract_bearer_or_cookie_token(request)
    if not raw_token:
        raise AppError("AUTH_REQUIRED", "Authentication required", status_code=401)
    user, session_record = _resolve_user_from_token(
        raw_token, used_cookie=used_cookie, request=request, db=db, settings=settings
    )
    request.state.session_record = session_record
    return user


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User | None:
    raw_token, used_cookie = _extract_bearer_or_cookie_token(request)
    if not raw_token:
        return None
    try:
        user, session_record = _resolve_user_from_token(
            raw_token, used_cookie=used_cookie, request=request, db=db, settings=settings
        )
        request.state.session_record = session_record
        return user
    except AppError:
        return None


def require_roles(*allowed_roles: UserRole):
    allowed = set(allowed_roles)

    def _guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise AppError(
                "FORBIDDEN",
                "You do not have permission to perform this action",
                status_code=403,
            )
        return current_user

    return _guard


def get_user_helpdesk_ids(db: Session, user_id: uuid.UUID) -> list[uuid.UUID]:
    rows = db.execute(
        select(StaffAssignment.helpdesk_id).where(
            StaffAssignment.user_id == user_id,
            StaffAssignment.is_active.is_(True),
        )
    ).scalars()
    return list(rows)


def assert_helpdesk_scope(
    db: Session,
    user: User,
    helpdesk_id: uuid.UUID,
) -> None:
    if user.role in (UserRole.SUPER_ADMIN, UserRole.OFFICER):
        return
    assigned_ids = get_user_helpdesk_ids(db, user.id)
    if helpdesk_id not in assigned_ids:
        raise AppError(
            "HELPDESK_SCOPE_FORBIDDEN",
            "Access denied outside your assigned helpdesk scope",
            status_code=403,
        )
