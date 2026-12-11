from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
import re
import secrets

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models.auth import OtpChallenge, OtpPurpose
from app.security.passwords import constant_time_equals, hash_token

E164_REGEX = re.compile(r"^\+?[1-9]\d{7,14}$")
MAX_OTP_ATTEMPTS = 5


def normalize_phone(phone: str) -> str:
    cleaned = re.sub(r"[\s\-()]", "", phone.strip())
    if len(cleaned) == 10 and cleaned.isdigit():
        cleaned = f"+91{cleaned}"
    elif not cleaned.startswith("+") and cleaned.isdigit():
        cleaned = f"+{cleaned}"
    if not E164_REGEX.match(cleaned):
        raise AppError("INVALID_PHONE", "Invalid mobile phone number format", status_code=422)
    return cleaned


class OTPProvider(ABC):
    @abstractmethod
    def send_otp(self, phone_e164: str, code: str) -> str:
        """Deliver OTP code without logging sensitive codes."""


class MockDevOTPProvider(OTPProvider):
    def __init__(self, settings: Settings) -> None:
        if settings.ENVIRONMENT == "production" or not settings.ALLOW_DEMO_OTP:
            raise RuntimeError("MockDevOTPProvider is forbidden outside dev/test environments")

    def send_otp(self, phone_e164: str, code: str) -> str:
        # Intentionally does NOT log OTP code or full phone to stdout/logs
        return "mock_dev_dispatched"


class SMSWebhookOTPProvider(OTPProvider):
    def send_otp(self, phone_e164: str, code: str) -> str:
        raise AppError(
            "OTP_PROVIDER_UNCONFIGURED",
            "External SMS OTP provider is not configured in this environment",
            status_code=503,
        )


class TwilioOTPProvider(OTPProvider):
    """Send real SMS OTP codes using Twilio Programmable SMS or Twilio Verify."""

    def __init__(self, settings: Settings) -> None:
        self.account_sid = settings.TWILIO_ACCOUNT_SID.strip()
        self.auth_token = settings.TWILIO_AUTH_TOKEN.strip()
        self.api_key_sid = settings.TWILIO_API_KEY_SID.strip()
        self.api_key_secret = settings.TWILIO_API_KEY_SECRET.strip()
        self.from_number = settings.TWILIO_FROM_NUMBER.strip()
        self.verify_service_sid = settings.TWILIO_VERIFY_SERVICE_SID.strip()
        self.ttl_minutes = max(1, round(settings.OTP_TTL_SECONDS / 60))

        # Accept either (AC... Account SID + Auth Token) or (SK... API Key SID + Secret)
        if self.account_sid.startswith("SK") and not self.api_key_sid:
            raise AppError(
                "TWILIO_UNCONFIGURED",
                "TWILIO_ACCOUNT_SID must be your AC... Account SID (not SK... API Key SID). Put SK... in TWILIO_API_KEY_SID and its secret in TWILIO_API_KEY_SECRET.",
                status_code=503,
            )

        has_auth = bool(
            (self.api_key_sid and self.api_key_secret)
            or (self.account_sid and self.auth_token)
        )
        needs_account_in_url = not self.uses_verify_service()
        if not has_auth or (needs_account_in_url and not self.account_sid) or (
            not self.from_number and not self.verify_service_sid
        ):
            raise AppError(
                "TWILIO_UNCONFIGURED",
                "Twilio SMS requires TWILIO_ACCOUNT_SID (AC...), auth credentials, and either a Twilio TWILIO_FROM_NUMBER (+...) or TWILIO_VERIFY_SERVICE_SID (VA...).",
                status_code=503,
            )

    def _auth(self) -> tuple[str, str]:
        if self.api_key_sid and self.api_key_secret:
            return (self.api_key_sid, self.api_key_secret)
        return (self.account_sid, self.auth_token)

    def uses_verify_service(self) -> bool:
        return bool(self.verify_service_sid and not self.from_number)

    def send_otp(self, phone_e164: str, code: str) -> str:
        try:
            if self.uses_verify_service():
                resp = httpx.post(
                    f"https://verify.twilio.com/v2/Services/{self.verify_service_sid}/Verifications",
                    auth=self._auth(),
                    data={"To": phone_e164, "Channel": "sms"},
                    timeout=10.0,
                )
            else:
                resp = httpx.post(
                    f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json",
                    auth=self._auth(),
                    data={
                        "From": self.from_number,
                        "To": phone_e164,
                        "Body": (
                            f"Your Sangam Sahayak verification code is {code}. "
                            f"Valid for {self.ttl_minutes} minutes."
                        ),
                    },
                    timeout=10.0,
                )
        except httpx.HTTPError as exc:
            raise AppError(
                "SMS_DELIVERY_FAILED",
                f"Failed to contact Twilio SMS API: {exc}",
                status_code=502,
            ) from exc

        if resp.status_code >= 400:
            detail = "Twilio rejected SMS request"
            try:
                payload = resp.json()
                if isinstance(payload, dict) and payload.get("message"):
                    detail = f"Twilio SMS error: {payload['message']}"
            except ValueError:
                pass
            raise AppError("SMS_DELIVERY_FAILED", detail, status_code=502)

        return "twilio_verify" if self.uses_verify_service() else "twilio_sms"

    def check_verify_code(self, phone_e164: str, code: str) -> bool:
        try:
            resp = httpx.post(
                f"https://verify.twilio.com/v2/Services/{self.verify_service_sid}/VerificationCheck",
                auth=self._auth(),
                data={"To": phone_e164, "Code": code.strip()},
                timeout=10.0,
            )
        except httpx.HTTPError as exc:
            raise AppError(
                "SMS_VERIFICATION_FAILED",
                f"Failed to verify OTP with Twilio Verify: {exc}",
                status_code=502,
            ) from exc
        if resp.status_code >= 400:
            return False
        try:
            data = resp.json()
            return data.get("status") == "approved"
        except ValueError:
            return False


def get_otp_provider(settings: Settings) -> OTPProvider:
    if settings.OTP_PROVIDER == "mock_dev":
        if settings.ENVIRONMENT == "production" or not settings.ALLOW_DEMO_OTP:
            raise AppError(
                "DEMO_OTP_DISABLED",
                "Demo OTP is disabled in production",
                status_code=403,
            )
        return MockDevOTPProvider(settings)
    if settings.OTP_PROVIDER == "twilio":
        return TwilioOTPProvider(settings)
    return SMSWebhookOTPProvider()


def issue_otp_challenge(
    db: Session,
    *,
    phone_raw: str,
    purpose: OtpPurpose,
    settings: Settings,
) -> tuple[OtpChallenge, str]:
    phone_e164 = normalize_phone(phone_raw)
    if (
        settings.OTP_PROVIDER == "mock_dev"
        and settings.ENVIRONMENT in ("development", "test")
        and settings.ALLOW_DEMO_OTP
    ):
        code = settings.DEMO_OTP_CODE
    else:
        code = f"{secrets.randbelow(900000) + 100000}"

    provider = get_otp_provider(settings)
    delivery_mode = provider.send_otp(phone_e164, code)

    now = datetime.now(timezone.utc)
    challenge = OtpChallenge(
        phone_e164=phone_e164,
        purpose=purpose,
        otp_hash=hash_token(f"{phone_e164}:{purpose.value}:{code}"),
        attempts=0,
        expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
        created_at=now,
    )
    db.add(challenge)
    db.commit()
    db.refresh(challenge)
    return challenge, delivery_mode


def verify_otp_challenge(
    db: Session,
    *,
    phone_raw: str,
    code: str,
    purpose: OtpPurpose,
    settings: Settings | None = None,
) -> str:
    phone_e164 = normalize_phone(phone_raw)
    now = datetime.now(timezone.utc)

    challenge = db.execute(
        select(OtpChallenge)
        .where(
            OtpChallenge.phone_e164 == phone_e164,
            OtpChallenge.purpose == purpose,
            OtpChallenge.consumed_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if challenge is None:
        raise AppError("OTP_NOT_FOUND", "No active OTP challenge found", status_code=400)

    if challenge.expires_at <= now:
        raise AppError("OTP_EXPIRED", "OTP challenge has expired", status_code=400)

    if challenge.attempts >= MAX_OTP_ATTEMPTS:
        raise AppError("OTP_LOCKED", "Maximum OTP verification attempts exceeded", status_code=429)

    use_twilio_verify = bool(
        settings
        and settings.OTP_PROVIDER == "twilio"
        and settings.TWILIO_VERIFY_SERVICE_SID.strip()
        and not settings.TWILIO_FROM_NUMBER.strip()
    )
    accept_any_dev_otp = bool(
        settings
        and settings.ENVIRONMENT == "development"
        and settings.OTP_PROVIDER == "mock_dev"
        and settings.ALLOW_DEMO_OTP
    )

    if accept_any_dev_otp:
        is_valid = bool(code.strip())
    elif use_twilio_verify and settings is not None:
        is_valid = TwilioOTPProvider(settings).check_verify_code(phone_e164, code)
    else:
        expected_hash = hash_token(f"{phone_e164}:{purpose.value}:{code.strip()}")
        is_valid = constant_time_equals(challenge.otp_hash, expected_hash)

    if not is_valid:
        challenge.attempts += 1
        db.commit()
        raise AppError("OTP_INVALID", "Invalid verification code", status_code=401)

    challenge.consumed_at = now
    db.commit()
    return phone_e164
