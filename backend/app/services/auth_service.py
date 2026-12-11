from datetime import datetime, timedelta, timezone
import uuid

from fastapi import Request, Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.auth import (
    Helpdesk,
    OtpPurpose,
    SessionRecord,
    StaffAssignment,
    User,
    UserRole,
    UserType,
)
from app.schemas.auth import AssignedHelpdeskSummary, AuthResponse, UserMeOut
from app.security.deps import ACCESS_COOKIE_NAME, CSRF_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.security.otp import issue_otp_challenge, verify_otp_challenge
from app.security.passwords import generate_opaque_token, hash_password, hash_token, verify_password
from app.security.tokens import create_access_token, create_refresh_token, decode_token


def build_user_me(db: Session, user: User) -> UserMeOut:
    rows = db.execute(
        select(StaffAssignment, Helpdesk)
        .join(Helpdesk, StaffAssignment.helpdesk_id == Helpdesk.id)
        .where(
            StaffAssignment.user_id == user.id,
            StaffAssignment.is_active.is_(True),
        )
    ).all()
    helpdesks = [
        AssignedHelpdeskSummary(
            helpdesk_id=desk.id,
            code=desk.code,
            name=desk.name,
            zone=desk.zone,
            assigned_role=assignment.assigned_role,
        )
        for assignment, desk in rows
    ]
    return UserMeOut(
        id=user.id,
        user_type=user.user_type,
        role=user.role,
        full_name=user.full_name,
        email=user.email,
        phone_e164=user.phone_e164,
        preferred_lang=user.preferred_lang,
        is_active=user.is_active,
        helpdesks=helpdesks,
    )


def _issue_session_response(
    db: Session,
    *,
    user: User,
    request: Request,
    response: Response,
    settings: Settings,
    device_id: str | None = None,
) -> AuthResponse:
    now = datetime.now(timezone.utc)
    jti = uuid.uuid4().hex
    access_token = create_access_token(
        user_id=user.id,
        role=user.role.value,
        jti=jti,
        settings=settings,
    )
    refresh_token = create_refresh_token(
        user_id=user.id,
        jti=jti,
        settings=settings,
    )
    session_record = SessionRecord(
        user_id=user.id,
        token_jti=jti,
        refresh_token_hash=hash_token(refresh_token),
        device_id=device_id,
        ip_addr=request.client.host if request.client else None,
        user_agent=(request.headers.get("user-agent") or "")[:255],
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        created_at=now,
    )
    db.add(session_record)
    db.commit()

    csrf_token = generate_opaque_token(16)
    is_prod = settings.ENVIRONMENT == "production"
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=is_prod,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )

    return AuthResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=build_user_me(db, user),
    )


def request_guardian_otp(
    db: Session,
    *,
    phone: str,
    settings: Settings,
) -> tuple[str, datetime, str, bool]:
    challenge, delivery_mode = issue_otp_challenge(
        db, phone_raw=phone, purpose=OtpPurpose.LOGIN, settings=settings
    )
    demo_mode = (
        settings.ENVIRONMENT in ("development", "test")
        and settings.ALLOW_DEMO_OTP
        and settings.OTP_PROVIDER == "mock_dev"
    )
    return challenge.phone_e164, challenge.expires_at, delivery_mode, demo_mode


def verify_guardian_otp_and_login(
    db: Session,
    *,
    phone: str,
    code: str,
    full_name: str | None,
    preferred_lang: str,
    device_id: str | None,
    request: Request,
    response: Response,
    settings: Settings,
) -> AuthResponse:
    phone_e164 = verify_otp_challenge(
        db, phone_raw=phone, code=code, purpose=OtpPurpose.LOGIN, settings=settings
    )
    user = db.execute(select(User).where(User.phone_e164 == phone_e164)).scalar_one_or_none()
    if user is None:
        user = User(
            user_type=UserType.GUARDIAN,
            phone_e164=phone_e164,
            role=UserRole.GUARDIAN,
            full_name=(full_name or f"Guardian {phone_e164[-4:]}").strip(),
            preferred_lang=preferred_lang,
            is_active=True,
        )
        db.add(user)
        db.flush()
    elif not user.is_active:
        raise AppError("ACCOUNT_INACTIVE", "Account is deactivated", status_code=403)
    else:
        if full_name:
            user.full_name = full_name.strip()
        user.preferred_lang = preferred_lang

    return _issue_session_response(
        db, user=user, request=request, response=response, settings=settings, device_id=device_id
    )


def staff_login(
    db: Session,
    *,
    email: str,
    password: str,
    device_id: str | None,
    request: Request,
    response: Response,
    settings: Settings,
) -> AuthResponse:
    normalized_email = email.strip().lower()
    user = db.execute(
        select(User).where(User.email == normalized_email, User.user_type == UserType.STAFF)
    ).scalar_one_or_none()

    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Invalid email or password", status_code=401)
    if not user.is_active:
        raise AppError("ACCOUNT_INACTIVE", "Staff account is deactivated", status_code=403)

    return _issue_session_response(
        db, user=user, request=request, response=response, settings=settings, device_id=device_id
    )


def refresh_user_session(
    db: Session,
    *,
    raw_refresh_token: str | None,
    request: Request,
    response: Response,
    settings: Settings,
) -> AuthResponse:
    token = raw_refresh_token or request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise AppError("REFRESH_REQUIRED", "Refresh token is required", status_code=401)

    payload = decode_token(token, settings, expected_type="refresh")
    jti = payload.get("jti")
    sub = payload.get("sub")
    if not jti or not sub:
        raise AppError("INVALID_TOKEN", "Malformed refresh token", status_code=401)

    session_record = db.execute(
        select(SessionRecord).where(SessionRecord.token_jti == jti)
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if (
        session_record is None
        or session_record.revoked_at is not None
        or session_record.expires_at <= now
        or session_record.refresh_token_hash != hash_token(token)
    ):
        raise AppError("SESSION_REVOKED", "Refresh session invalid or revoked", status_code=401)

    user = db.execute(select(User).where(User.id == session_record.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise AppError("ACCOUNT_INACTIVE", "Account is deactivated", status_code=403)

    # Rotate old session
    session_record.revoked_at = now
    db.flush()

    return _issue_session_response(
        db,
        user=user,
        request=request,
        response=response,
        settings=settings,
        device_id=session_record.device_id,
    )


def revoke_session(
    db: Session,
    *,
    session_record: SessionRecord | None,
    response: Response,
) -> None:
    if session_record is not None and session_record.revoked_at is None:
        session_record.revoked_at = datetime.now(timezone.utc)
        db.commit()
    response.delete_cookie(ACCESS_COOKIE_NAME)
    response.delete_cookie(REFRESH_COOKIE_NAME)
    response.delete_cookie(CSRF_COOKIE_NAME)


def deactivate_user_and_revoke_sessions(db: Session, *, user: User) -> User:
    now = datetime.now(timezone.utc)
    user.is_active = False
    user.deactivated_at = now
    db.execute(
        update(SessionRecord)
        .where(SessionRecord.user_id == user.id, SessionRecord.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()
    db.refresh(user)
    return user


def create_staff_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    role: UserRole,
    preferred_lang: str,
    helpdesk_id: uuid.UUID | None,
    event_id: uuid.UUID | None,
) -> User:
    if role in (UserRole.PUBLIC, UserRole.GUARDIAN):
        raise AppError("INVALID_STAFF_ROLE", "Staff user cannot have PUBLIC or GUARDIAN role", status_code=422)

    normalized_email = email.strip().lower()
    existing = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if existing is not None:
        raise AppError("EMAIL_EXISTS", "A user with this email already exists", status_code=409)

    user = User(
        user_type=UserType.STAFF,
        email=normalized_email,
        password_hash=hash_password(password),
        role=role,
        full_name=full_name.strip(),
        preferred_lang=preferred_lang,
        is_active=True,
    )
    db.add(user)
    db.flush()

    if helpdesk_id is not None:
        desk = db.execute(select(Helpdesk).where(Helpdesk.id == helpdesk_id)).scalar_one_or_none()
        if desk is None:
            raise AppError("HELPDESK_NOT_FOUND", "Helpdesk not found", status_code=404)
        assignment = StaffAssignment(
            user_id=user.id,
            helpdesk_id=desk.id,
            event_id=event_id or desk.event_id,
            assigned_role=role,
            is_active=True,
            assigned_at=datetime.now(timezone.utc),
        )
        db.add(assignment)

    db.commit()
    db.refresh(user)
    return user
