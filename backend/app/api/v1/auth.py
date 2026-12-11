from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.auth import User
from app.schemas.auth import (
    AuthResponse,
    OtpRequestIn,
    OtpRequestOut,
    OtpVerifyIn,
    RefreshTokenIn,
    StaffLoginIn,
    UserMeOut,
)
from app.security.deps import get_current_user
from app.security.rate_limit import rate_limit
from app.services.auth_service import (
    build_user_me,
    refresh_user_session,
    request_guardian_otp,
    revoke_session,
    staff_login,
    verify_guardian_otp_and_login,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/guardian/otp/request",
    response_model=OtpRequestOut,
    dependencies=[Depends(rate_limit("otp_request", max_requests=10, window_seconds=60))],
)
def guardian_otp_request(
    payload: OtpRequestIn,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OtpRequestOut:
    phone_e164, expires_at, delivery_mode, demo_mode = request_guardian_otp(
        db, phone=payload.phone, settings=settings
    )
    return OtpRequestOut(
        phone_e164=phone_e164,
        expires_at=expires_at,
        delivery_mode=delivery_mode,
        demo_mode=demo_mode,
    )


@router.post(
    "/guardian/otp/verify",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit("otp_verify", max_requests=15, window_seconds=60))],
)
def guardian_otp_verify(
    payload: OtpVerifyIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    return verify_guardian_otp_and_login(
        db,
        phone=payload.phone,
        code=payload.code,
        full_name=payload.full_name,
        preferred_lang=payload.preferred_lang,
        device_id=payload.device_id,
        request=request,
        response=response,
        settings=settings,
    )


@router.post(
    "/staff/login",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit("staff_login", max_requests=10, window_seconds=60))],
)
def login_staff(
    payload: StaffLoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    return staff_login(
        db,
        email=payload.email,
        password=payload.password,
        device_id=payload.device_id,
        request=request,
        response=response,
        settings=settings,
    )


@router.post("/refresh", response_model=AuthResponse)
def refresh_token(
    request: Request,
    response: Response,
    payload: RefreshTokenIn | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    return refresh_user_session(
        db,
        raw_refresh_token=payload.refresh_token if payload else None,
        request=request,
        response=response,
        settings=settings,
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session_record = getattr(request.state, "session_record", None)
    revoke_session(db, session_record=session_record, response=response)
    return {"status": "logged_out", "user_id": str(current_user.id)}


@router.get("/me", response_model=UserMeOut)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserMeOut:
    return build_user_me(db, current_user)
