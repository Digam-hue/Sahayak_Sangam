from datetime import date, datetime, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.models.auth import Helpdesk, HelpdeskStatus, User, UserRole, UserType
from app.models.event import Event
from app.security.passwords import hash_password
from app.security.rate_limit import rate_limiter


@pytest.fixture(autouse=True)
def reset_lim():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def analytics_seed(db_session: Session):
    event = Event(
        code=f"ANA-{uuid.uuid4().hex[:6]}",
        name="Analytics Event",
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
        code=f"AN1-{uuid.uuid4().hex[:4]}",
        name="Analytics Desk 1",
        zone="Ghat 12",
        location_desc="Gate 12",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    db_session.add(desk)
    db_session.flush()

    admin = User(
        user_type=UserType.STAFF,
        email="anaadmin@sangam.org",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.SUPER_ADMIN,
        full_name="Analytics Admin",
        is_active=True,
    )
    officer = User(
        user_type=UserType.STAFF,
        email="anaoff@sangam.org",
        password_hash=hash_password("OffPass123!"),
        role=UserRole.OFFICER,
        full_name="Analytics Officer",
        is_active=True,
    )
    db_session.add_all([admin, officer])
    db_session.commit()
    return {"event": event, "desk": desk}


def test_real_analytics_avoids_double_counting_linked_reports(
    client: TestClient, analytics_seed
) -> None:
    admin_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "anaadmin@sangam.org", "password": "AdminPass123!"},
    ).json()["access_token"]
    off_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "anaoff@sangam.org", "password": "OffPass123!"},
    ).json()["access_token"]

    # Create 1 missing + 1 found -> matched & linked into 1 case
    mr = client.post(
        "/api/v1/staff/missing-reports",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={
            "event_id": str(analytics_seed["event"].id),
            "subject_name": "Meera",
            "approx_age": 7,
            "last_seen_zone": "Ghat 12",
            "clothing_desc": "Blue frock",
        },
    ).json()
    fr = client.post(
        "/api/v1/staff/found-reports",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={
            "event_id": str(analytics_seed["event"].id),
            "receiving_helpdesk_id": str(analytics_seed["desk"].id),
            "observed_name": "Meera",
            "approx_age": 7,
            "found_zone": "Ghat 12",
            "clothing_desc": "Blue frock",
        },
    ).json()

    before = client.get(
        "/api/v1/admin/analytics/summary",
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).json()
    assert before["active_unmatched_missing_reports"] >= 1
    assert before["active_unmatched_found_reports"] >= 1
    assert before["avg_minutes_to_initial_match"] is not None

    # Link them into a case -> unmatched counts drop by 1, verification_queue increases by 1
    cands = client.get("/api/v1/staff/matches", headers={"Authorization": f"Bearer {off_tok}"}).json()
    cand = next(c for c in cands if c["missing_report_id"] == mr["id"] and c["found_report_id"] == fr["id"])
    client.post(
        f"/api/v1/staff/matches/{cand['id']}/review",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"decision": "ACCEPT"},
    )

    after = client.get(
        "/api/v1/admin/analytics/summary",
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).json()
    assert after["active_unmatched_missing_reports"] == before["active_unmatched_missing_reports"] - 1
    assert after["active_unmatched_found_reports"] == before["active_unmatched_found_reports"] - 1
    assert after["verification_queue_cases"] == before["verification_queue_cases"] + 1

    # Export CSV succeeds
    csv_resp = client.get(
        "/api/v1/admin/analytics/export",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "active_unmatched_missing_reports" in csv_resp.text
