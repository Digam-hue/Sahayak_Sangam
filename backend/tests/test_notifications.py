from datetime import date, datetime, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.models.auth import Helpdesk, HelpdeskStatus, StaffAssignment, User, UserRole, UserType
from app.models.event import Event
from app.security.passwords import hash_password
from app.security.rate_limit import rate_limiter


@pytest.fixture(autouse=True)
def reset_lim():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def notif_seed(db_session: Session):
    event = Event(
        code=f"NTF-{uuid.uuid4().hex[:6]}",
        name="Notif Event",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 20),
        zones=["Ghat 12"],
        config={},
        is_active=True,
    )
    db_session.add(event)
    db_session.flush()

    desk = Helpdesk(
        event_id=event.id,
        code=f"ND1-{uuid.uuid4().hex[:4]}",
        name="Ghat 12 Desk",
        zone="Ghat 12",
        location_desc="Gate 12",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    db_session.add(desk)
    db_session.flush()

    admin = User(
        user_type=UserType.STAFF,
        email="nadmin@sangam.org",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.SUPER_ADMIN,
        full_name="Notif Admin",
        is_active=True,
    )
    vol = User(
        user_type=UserType.STAFF,
        email="nvol@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="Notif Vol",
        is_active=True,
    )
    officer = User(
        user_type=UserType.STAFF,
        email="noff@sangam.org",
        password_hash=hash_password("OffPass123!"),
        role=UserRole.OFFICER,
        full_name="Notif Officer",
        is_active=True,
    )
    db_session.add_all([admin, vol, officer])
    db_session.flush()
    db_session.add(
        StaffAssignment(
            user_id=vol.id,
            helpdesk_id=desk.id,
            event_id=event.id,
            assigned_role=UserRole.VOLUNTEER,
            is_active=True,
            assigned_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()
    return {"event": event, "desk": desk}


def test_durable_notifications_for_qr_found_and_localization_endpoint(
    client: TestClient, notif_seed
) -> None:
    langs = client.get("/api/v1/localization/languages")
    assert langs.status_code == 200
    assert {l["code"] for l in langs.json()} == {"en", "te", "hi"}

    admin_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "nadmin@sangam.org", "password": "AdminPass123!"},
    ).json()["access_token"]
    vol_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "nvol@sangam.org", "password": "VolPass123!"},
    ).json()["access_token"]
    off_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "noff@sangam.org", "password": "OffPass123!"},
    ).json()["access_token"]

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "event_id": str(notif_seed["event"].id),
            "batch_code": "NTF1",
            "pack_count": 1,
            "pack_size": 1,
        },
    ).json()
    pack = batch["packs"][0]
    tag = pack["tags"][0]

    # Guardian registers child
    client.post("/api/v1/auth/guardian/otp/request", json={"phone": "+919822223333", "preferred_lang": "te"})
    g_tok = client.post(
        "/api/v1/auth/guardian/otp/verify",
        json={"phone": "+919822223333", "code": "123456", "full_name": "Padma", "preferred_lang": "te"},
    ).json()["access_token"]

    client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "token": tag["raw_token"],
            "activation_code": pack["activation_code"],
            "consent_accepted": True,
            "member": {"full_name": "Chintu", "approx_age": 5, "relationship_to_guardian": "Son"},
        },
    )

    # Volunteer scans QR and creates FoundReport even though no missing report exists yet
    fr = client.post(
        "/api/v1/staff/found-reports",
        headers={"Authorization": f"Bearer {vol_tok}"},
        json={
            "event_id": str(notif_seed["event"].id),
            "receiving_helpdesk_id": str(notif_seed["desk"].id),
            "qr_token_or_ref": tag["printable_ref"],
            "found_zone": "Ghat 12",
        },
    )
    assert fr.status_code == 201

    # Guardian receives durable CRITICAL notification
    g_notifs = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {g_tok}"})
    assert g_notifs.status_code == 200
    assert g_notifs.json()["unread_count"] >= 1
    assert g_notifs.json()["items"][0]["title_key"] == "notif.found_qr_match"
    notif_id = g_notifs.json()["items"][0]["id"]

    # Officer receives FOUND_REPORT notification
    off_notifs = client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {off_tok}"})
    assert off_notifs.status_code == 200
    assert off_notifs.json()["unread_count"] >= 1

    # Mark guardian notification read
    mark = client.post(
        f"/api/v1/notifications/{notif_id}/read",
        headers={"Authorization": f"Bearer {g_tok}"},
    )
    assert mark.status_code == 200
    assert mark.json()["is_read"] is True
