from datetime import date, datetime, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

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
def rt_seed(db_session: Session):
    event = Event(
        code=f"RT-{uuid.uuid4().hex[:6]}",
        name="Realtime Event",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 20),
        zones=["Ghat 12", "Medical Camp"],
        config={},
        is_active=True,
    )
    db_session.add(event)
    db_session.flush()

    desk1 = Helpdesk(
        event_id=event.id,
        code=f"RT1-{uuid.uuid4().hex[:4]}",
        name="Ghat 12 Desk",
        zone="Ghat 12",
        location_desc="Gate 12",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    desk2 = Helpdesk(
        event_id=event.id,
        code=f"RT2-{uuid.uuid4().hex[:4]}",
        name="Medical Camp Desk",
        zone="Medical Camp",
        location_desc="Tent 2",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    db_session.add_all([desk1, desk2])
    db_session.flush()

    vol = User(
        user_type=UserType.STAFF,
        email="rtvol@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="RT Volunteer",
        is_active=True,
    )
    officer = User(
        user_type=UserType.STAFF,
        email="rtoff@sangam.org",
        password_hash=hash_password("OffPass123!"),
        role=UserRole.OFFICER,
        full_name="RT Officer",
        is_active=True,
    )
    db_session.add_all([vol, officer])
    db_session.flush()
    db_session.add(
        StaffAssignment(
            user_id=vol.id,
            helpdesk_id=desk1.id,
            event_id=event.id,
            assigned_role=UserRole.VOLUNTEER,
            is_active=True,
            assigned_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()
    return {"event": event, "desk1": desk1, "desk2": desk2}


def test_websocket_auth_and_multi_desk_reassignment(client: TestClient, rt_seed) -> None:
    # Unauthenticated WS rejected
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/v1/ws/events?token=invalid-token"):
            pass

    vol_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "rtvol@sangam.org", "password": "VolPass123!"},
    ).json()["access_token"]
    off_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "rtoff@sangam.org", "password": "OffPass123!"},
    ).json()["access_token"]

    # Authenticated WS connects and receives scoped channels
    with client.websocket_connect(f"/api/v1/ws/events?token={vol_tok}") as ws:
        ready = ws.receive_json()
        assert ready["event_type"] == "connection.ready"
        assert f"desk:{rt_seed['desk1'].id}" in ready["payload"]["channels"]

    # Create found report at desk1 -> initiate case -> reassign to desk2 -> escalate
    fr = client.post(
        "/api/v1/staff/found-reports",
        headers={"Authorization": f"Bearer {vol_tok}"},
        json={
            "event_id": str(rt_seed["event"].id),
            "receiving_helpdesk_id": str(rt_seed["desk1"].id),
            "found_zone": "Ghat 12",
            "clothing_desc": "Red jacket",
        },
    ).json()

    case = client.post(
        "/api/v1/staff/reunification-cases",
        headers={"Authorization": f"Bearer {vol_tok}"},
        json={"found_report_id": fr["id"], "notes": "Needs medical desk transfer"},
    ).json()
    case_id = case["id"]

    reassigned = client.post(
        f"/api/v1/staff/cases/{case_id}/assign",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"to_helpdesk_id": str(rt_seed["desk2"].id), "reason": "Transfer to Medical Camp"},
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["current_helpdesk_id"] == str(rt_seed["desk2"].id)

    hist = client.get(
        f"/api/v1/staff/cases/{case_id}/assignments",
        headers={"Authorization": f"Bearer {off_tok}"},
    )
    assert hist.status_code == 200
    assert len(hist.json()) == 1
    assert hist.json()[0]["to_helpdesk_id"] == str(rt_seed["desk2"].id)

    escalated = client.post(
        f"/api/v1/staff/cases/{case_id}/escalate",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"reason": "Unaccompanied infant"},
    )
    assert escalated.status_code == 200
    assert escalated.json()["is_escalated"] is True
    assert escalated.json()["status"] == "VERIFICATION_PENDING"

    filtered = client.get(
        f"/api/v1/staff/reunification-cases?helpdesk_id={rt_seed['desk2'].id}&escalated_only=true&q={case['case_ref']}",
        headers={"Authorization": f"Bearer {off_tok}"},
    )
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
