from datetime import date, datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.auth import Helpdesk, HelpdeskStatus, OtpChallenge, OtpPurpose, StaffAssignment, User, UserRole, UserType
from app.models.event import Event
from app.security.passwords import hash_password, hash_token
from app.security.rate_limit import rate_limiter


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def seed_auth_world(db_session: Session):
    event = Event(
        code=f"KUMBH-{uuid.uuid4().hex[:6]}",
        name="Sangam Gathering 2026",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        zones=["Ghat 12", "Main Entrance"],
        config={},
        is_active=True,
    )
    db_session.add(event)
    db_session.flush()

    desk1 = Helpdesk(
        event_id=event.id,
        code=f"DESK1-{uuid.uuid4().hex[:4]}",
        name="Ghat 12 Helpdesk",
        zone="Ghat 12",
        location_desc="Near Gate B",
        public_contact="+91-9000000001",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    desk2 = Helpdesk(
        event_id=event.id,
        code=f"DESK2-{uuid.uuid4().hex[:4]}",
        name="Internal Control Desk",
        zone="Control Room",
        location_desc="Back Office",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=False,
    )
    db_session.add_all([desk1, desk2])
    db_session.flush()

    admin = User(
        user_type=UserType.STAFF,
        email="admin@sangam.org",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.SUPER_ADMIN,
        full_name="Super Admin",
        is_active=True,
    )
    manager1 = User(
        user_type=UserType.STAFF,
        email="mgr1@sangam.org",
        password_hash=hash_password("MgrPass123!"),
        role=UserRole.HELPDESK_MANAGER,
        full_name="Desk 1 Manager",
        is_active=True,
    )
    volunteer1 = User(
        user_type=UserType.STAFF,
        email="vol1@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="Desk 1 Volunteer",
        is_active=True,
    )
    db_session.add_all([admin, manager1, volunteer1])
    db_session.flush()

    db_session.add_all(
        [
            StaffAssignment(
                user_id=manager1.id,
                helpdesk_id=desk1.id,
                event_id=event.id,
                assigned_role=UserRole.HELPDESK_MANAGER,
                is_active=True,
                assigned_at=datetime.now(timezone.utc),
            ),
            StaffAssignment(
                user_id=volunteer1.id,
                helpdesk_id=desk1.id,
                event_id=event.id,
                assigned_role=UserRole.VOLUNTEER,
                is_active=True,
                assigned_at=datetime.now(timezone.utc),
            ),
        ]
    )
    db_session.commit()
    return {
        "event": event,
        "desk1": desk1,
        "desk2": desk2,
        "admin": admin,
        "manager1": manager1,
        "volunteer1": volunteer1,
    }


def test_guardian_otp_flow_and_invalid_lockout(client: TestClient) -> None:
    req_resp = client.post(
        "/api/v1/auth/guardian/otp/request",
        json={"phone": "9876543210", "preferred_lang": "te"},
    )
    assert req_resp.status_code == 200
    assert req_resp.json()["phone_e164"] == "+919876543210"
    assert req_resp.json()["demo_mode"] is True

    # Wrong code 5 times locks out
    for _ in range(5):
        bad = client.post(
            "/api/v1/auth/guardian/otp/verify",
            json={"phone": "9876543210", "code": "000000"},
        )
        assert bad.status_code == 401

    locked = client.post(
        "/api/v1/auth/guardian/otp/verify",
        json={"phone": "9876543210", "code": "123456"},
    )
    assert locked.status_code == 429

    # Request fresh OTP and verify
    req2 = client.post(
        "/api/v1/auth/guardian/otp/request",
        json={"phone": "9876543210", "preferred_lang": "te"},
    )
    assert req2.status_code == 200

    ok = client.post(
        "/api/v1/auth/guardian/otp/verify",
        json={
            "phone": "9876543210",
            "code": "123456",
            "full_name": "Lakshmi Devi",
            "preferred_lang": "te",
        },
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["user"]["role"] == "GUARDIAN"
    assert data["user"]["preferred_lang"] == "te"
    assert data["user"]["phone_e164"] == "+919876543210"


def test_expired_otp_rejected(client: TestClient, db_session: Session) -> None:
    now = datetime.now(timezone.utc)
    db_session.add(
        OtpChallenge(
            phone_e164="+919999888877",
            purpose=OtpPurpose.LOGIN,
            otp_hash=hash_token("+919999888877:LOGIN:123456"),
            attempts=0,
            expires_at=now - timedelta(seconds=10),
            created_at=now - timedelta(minutes=6),
        )
    )
    db_session.commit()
    resp = client.post(
        "/api/v1/auth/guardian/otp/verify",
        json={"phone": "+919999888877", "code": "123456"},
    )
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "OTP_EXPIRED"


def test_staff_login_logout_refresh_rotation_and_deactivation(
    client: TestClient, seed_auth_world
) -> None:
    # Login as admin
    admin_login = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "admin@sangam.org", "password": "AdminPass123!"},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["access_token"]

    # Login as volunteer
    vol_login = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "vol1@sangam.org", "password": "VolPass123!"},
    )
    assert vol_login.status_code == 200
    vol_access = vol_login.json()["access_token"]
    vol_refresh = vol_login.json()["refresh_token"]

    # Refresh rotates token
    ref_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": vol_refresh})
    assert ref_resp.status_code == 200
    new_vol_access = ref_resp.json()["access_token"]

    # Old refresh token cannot be reused
    reuse_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": vol_refresh})
    assert reuse_resp.status_code == 401

    # Admin deactivates volunteer -> active session is immediately revoked
    vol_id = seed_auth_world["volunteer1"].id
    deact = client.post(
        f"/api/v1/admin/users/{vol_id}/deactivate",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    me_after = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_vol_access}"},
    )
    assert me_after.status_code == 401

    # Admin logs out -> token revoked
    logout = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert logout.status_code == 200
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 401
    )


def test_rbac_helpdesk_scope_and_public_listing(client: TestClient, seed_auth_world) -> None:
    desk1 = seed_auth_world["desk1"]
    desk2 = seed_auth_world["desk2"]

    # Public helpdesk directory excludes unlisted desk2
    pub = client.get("/api/v1/public/helpdesks")
    assert pub.status_code == 200
    codes = {d["code"] for d in pub.json()}
    assert desk1.code in codes
    assert desk2.code not in codes

    # Manager1 logs in
    mgr_login = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "mgr1@sangam.org", "password": "MgrPass123!"},
    )
    assert mgr_login.status_code == 200
    mgr_token = mgr_login.json()["access_token"]

    # Manager cannot create admin users
    assert (
        client.post(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {mgr_token}"},
            json={
                "email": "rogue@sangam.org",
                "password": "Password123!",
                "full_name": "Rogue",
                "role": "SUPER_ADMIN",
            },
        ).status_code
        == 403
    )

    # Manager can update assigned desk1, but NOT unassigned desk2
    ok_patch = client.patch(
        f"/api/v1/admin/helpdesks/{desk1.id}",
        headers={"Authorization": f"Bearer {mgr_token}"},
        json={"operating_status": "BUSY"},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["operating_status"] == "BUSY"

    forbidden_patch = client.patch(
        f"/api/v1/admin/helpdesks/{desk2.id}",
        headers={"Authorization": f"Bearer {mgr_token}"},
        json={"operating_status": "CLOSED"},
    )
    assert forbidden_patch.status_code == 403

    # Scoped helpdesks only returns desk1 for manager1
    scoped = client.get(
        "/api/v1/staff/helpdesks/scoped",
        headers={"Authorization": f"Bearer {mgr_token}"},
    )
    assert scoped.status_code == 200
    assert [d["id"] for d in scoped.json()] == [str(desk1.id)]


def test_cookie_csrf_enforcement(client: TestClient, seed_auth_world) -> None:
    login = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "admin@sangam.org", "password": "AdminPass123!"},
    )
    assert login.status_code == 200
    csrf_cookie = client.cookies.get("sangam_csrf_token")
    assert csrf_cookie

    # State-changing request using cookie auth WITHOUT X-CSRF-Token header fails
    no_csrf = client.post("/api/v1/auth/logout")
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"

    # With matching X-CSRF-Token header it succeeds
    with_csrf = client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": csrf_cookie},
    )
    assert with_csrf.status_code == 200


def test_staff_login_rate_limiting(client: TestClient, seed_auth_world) -> None:
    for _ in range(10):
        resp = client.post(
            "/api/v1/auth/staff/login",
            json={"email": "admin@sangam.org", "password": "WrongPassword1!"},
        )
        assert resp.status_code == 401

    limited = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "admin@sangam.org", "password": "WrongPassword1!"},
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"


def test_twilio_sms_otp_delivery_and_verification(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent_payloads: list[dict] = []

    class DummyResp:
        status_code = 201

        @staticmethod
        def json():
            return {"sid": "SM_TEST_123"}

    def fake_httpx_post(url: str, **kwargs):
        sent_payloads.append({"url": url, "auth": kwargs.get("auth"), "data": kwargs.get("data")})
        return DummyResp()

    monkeypatch.setattr("app.security.otp.httpx.post", fake_httpx_post)

    twilio_settings = Settings(
        ENVIRONMENT="development",
        OTP_PROVIDER="twilio",
        ALLOW_DEMO_OTP=False,
        TWILIO_ACCOUNT_SID="AC_TEST_SID",
        TWILIO_AUTH_TOKEN="test_auth_token",
        TWILIO_FROM_NUMBER="+15005550006",
    )
    client.app.dependency_overrides[get_settings] = lambda: twilio_settings  # type: ignore[attr-defined]
    try:
        req_resp = client.post(
            "/api/v1/auth/guardian/otp/request",
            json={"phone": "7700000972", "preferred_lang": "en"},
        )
        assert req_resp.status_code == 200
        body = req_resp.json()
        assert body["phone_e164"] == "+917700000972"
        assert body["delivery_mode"] == "twilio_sms"
        assert body["demo_mode"] is False
        assert len(sent_payloads) == 1
        assert sent_payloads[0]["data"]["To"] == "+917700000972"

        sms_body: str = sent_payloads[0]["data"]["Body"]
        import re

        m = re.search(r"\b(\d{6})\b", sms_body)
        assert m is not None
        real_code = m.group(1)

        # Wrong OTP rejected
        wrong_resp = client.post(
            "/api/v1/auth/guardian/otp/verify",
            json={"phone": "7700000972", "code": "000000"},
        )
        assert wrong_resp.status_code == 401

        # Exact OTP accepted
        ok_resp = client.post(
            "/api/v1/auth/guardian/otp/verify",
            json={"phone": "7700000972", "code": real_code},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["user"]["phone_e164"] == "+917700000972"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def test_twilio_requires_credentials_when_unconfigured(client: TestClient) -> None:
    missing_creds = Settings(
        ENVIRONMENT="development",
        OTP_PROVIDER="twilio",
        ALLOW_DEMO_OTP=False,
    )
    client.app.dependency_overrides[get_settings] = lambda: missing_creds  # type: ignore[attr-defined]
    try:
        resp = client.post(
            "/api/v1/auth/guardian/otp/request",
            json={"phone": "7700000972", "preferred_lang": "en"},
        )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "TWILIO_UNCONFIGURED"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def test_development_accepts_any_random_guardian_otp(client: TestClient) -> None:
    dev_settings = Settings(
        ENVIRONMENT="development",
        OTP_PROVIDER="mock_dev",
        ALLOW_DEMO_OTP=True,
    )
    client.app.dependency_overrides[get_settings] = lambda: dev_settings  # type: ignore[attr-defined]
    try:
        req = client.post(
            "/api/v1/auth/guardian/otp/request",
            json={"phone": "7702511972", "preferred_lang": "en"},
        )
        assert req.status_code == 200
        ver = client.post(
            "/api/v1/auth/guardian/otp/verify",
            json={"phone": "7702511972", "code": "849201", "preferred_lang": "en"},
        )
        assert ver.status_code == 200
        assert ver.json()["user"]["phone_e164"] == "+917702511972"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]
