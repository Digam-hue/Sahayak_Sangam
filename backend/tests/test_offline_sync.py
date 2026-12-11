from datetime import date, datetime, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.auth import Helpdesk, HelpdeskStatus, StaffAssignment, User, UserRole, UserType
from app.models.event import Event
from app.models.matching import MatchCandidate
from app.models.report import FoundReport
from app.security.passwords import hash_password
from app.security.rate_limit import rate_limiter


@pytest.fixture(autouse=True)
def reset_lim():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def sync_seed(db_session: Session):
    event = Event(
        code=f"SYNC-{uuid.uuid4().hex[:6]}",
        name="Sync Event",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 20),
        zones=["Ghat 12", "Main Entrance"],
        config={},
        is_active=True,
    )
    db_session.add(event)
    db_session.flush()

    desk1 = Helpdesk(
        event_id=event.id,
        code=f"SD1-{uuid.uuid4().hex[:4]}",
        name="Sync Desk 1",
        zone="Ghat 12",
        location_desc="Gate 1",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    desk2 = Helpdesk(
        event_id=event.id,
        code=f"SD2-{uuid.uuid4().hex[:4]}",
        name="Sync Desk 2",
        zone="Main Entrance",
        location_desc="Gate 2",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    db_session.add_all([desk1, desk2])
    db_session.flush()

    vol1 = User(
        user_type=UserType.STAFF,
        email="svol1@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="Sync Vol 1",
        is_active=True,
    )
    vol2 = User(
        user_type=UserType.STAFF,
        email="svol2@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="Sync Vol 2",
        is_active=True,
    )
    db_session.add_all([vol1, vol2])
    db_session.flush()
    db_session.add_all(
        [
            StaffAssignment(
                user_id=vol1.id,
                helpdesk_id=desk1.id,
                event_id=event.id,
                assigned_role=UserRole.VOLUNTEER,
                is_active=True,
                assigned_at=datetime.now(timezone.utc),
            ),
            StaffAssignment(
                user_id=vol2.id,
                helpdesk_id=desk2.id,
                event_id=event.id,
                assigned_role=UserRole.VOLUNTEER,
                is_active=True,
                assigned_at=datetime.now(timezone.utc),
            ),
        ]
    )
    db_session.commit()
    return {"event": event, "desk1": desk1, "desk2": desk2}


def test_offline_sync_idempotency_matching_and_conflict_handling(
    client: TestClient, db_session: Session, sync_seed
) -> None:
    vol1_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "svol1@sangam.org", "password": "VolPass123!"},
    ).json()["access_token"]
    vol2_tok = client.post(
        "/api/v1/auth/staff/login",
        json={"email": "svol2@sangam.org", "password": "VolPass123!"},
    ).json()["access_token"]

    # Desk 2 has an existing missing report waiting
    mr = client.post(
        "/api/v1/staff/missing-reports",
        headers={"Authorization": f"Bearer {vol2_tok}"},
        json={
            "event_id": str(sync_seed["event"].id),
            "origin_helpdesk_id": str(sync_seed["desk2"].id),
            "subject_name": "Kavya",
            "approx_age": 5,
            "last_seen_zone": "Ghat 12",
            "clothing_desc": "Pink dress",
        },
    ).json()

    # Offline staff at Desk 1 queues CREATE_FOUND_REPORT
    op_id = str(uuid.uuid4())
    push_payload = {
        "operations": [
            {
                "operation_id": op_id,
                "client_uuid": str(uuid.uuid4()),
                "device_id": "tablet-desk1",
                "helpdesk_id": str(sync_seed["desk1"].id),
                "operation_type": "CREATE_FOUND_REPORT",
                "entity_type": "found_report",
                "payload": {
                    "event_id": str(sync_seed["event"].id),
                    "observed_name": "Kavya",
                    "approx_age": 5,
                    "found_zone": "Ghat 12",
                    "clothing_desc": "Pink dress",
                },
            }
        ]
    }

    p1 = client.post(
        "/api/v1/sync/push",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json=push_payload,
    )
    assert p1.status_code == 200
    assert p1.json()["applied_count"] == 1
    created_fr_id = p1.json()["results"][0]["entity_id"]

    # Replay the exact same push twice -> still 1 FoundReport, idempotent!
    p2 = client.post(
        "/api/v1/sync/push",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json=push_payload,
    )
    assert p2.status_code == 200
    assert p2.json()["results"][0]["entity_id"] == created_fr_id
    total_fr = db_session.execute(
        select(func.count(FoundReport.id)).where(FoundReport.client_request_id == op_id)
    ).scalar_one()
    assert total_fr == 1

    # Matching ran automatically after sync
    cand = db_session.execute(
        select(MatchCandidate).where(
            MatchCandidate.missing_report_id == uuid.UUID(mr["id"]),
            MatchCandidate.found_report_id == uuid.UUID(created_fr_id),
        )
    ).scalar_one_or_none()
    assert cand is not None

    # Other desk (vol2) pulls updated bundle and receives the synced FoundReport
    pull2 = client.get(
        "/api/v1/sync/pull",
        headers={"Authorization": f"Bearer {vol2_tok}"},
    )
    assert pull2.status_code == 200
    assert any(r["id"] == created_fr_id for r in pull2.json()["found_reports"])

    # Server updates FoundReport to version 2 while offline device still holds base_version=1
    client.patch(
        f"/api/v1/staff/found-reports/{created_fr_id}",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json={"notes": "Server-side newer update", "expected_version": 1},
    )

    # Stale offline UPDATE_FOUND_REPORT with base_version=1 triggers explicit CONFLICT
    conflict_op_id = str(uuid.uuid4())
    conflict_push = client.post(
        "/api/v1/sync/push",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json={
            "operations": [
                {
                    "operation_id": conflict_op_id,
                    "client_uuid": str(uuid.uuid4()),
                    "device_id": "tablet-desk1",
                    "helpdesk_id": str(sync_seed["desk1"].id),
                    "operation_type": "UPDATE_FOUND_REPORT",
                    "entity_type": "found_report",
                    "entity_id": created_fr_id,
                    "base_version": 1,
                    "payload": {"notes": "Stale offline note"},
                }
            ]
        },
    )
    assert conflict_push.status_code == 200
    assert conflict_push.json()["conflict_count"] == 1
    sync_op_db_id = conflict_push.json()["results"][0]["id"]
    assert conflict_push.json()["results"][0]["server_snapshot"]["notes"] == "Server-side newer update"

    # Resolve conflict explicitly via APPLY_CLIENT_OVERRIDE
    resolved = client.post(
        f"/api/v1/sync/conflicts/{sync_op_db_id}/resolve",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json={"resolution": "APPLY_CLIENT_OVERRIDE"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["sync_state"] == "APPLIED"
    assert resolved.json()["server_snapshot"]["notes"] == "Stale offline note"

    # Volunteer 1 cannot push operations scoped to unassigned Desk 2
    bad_scope = client.post(
        "/api/v1/sync/push",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json={
            "operations": [
                {
                    "operation_id": str(uuid.uuid4()),
                    "client_uuid": str(uuid.uuid4()),
                    "device_id": "tablet-desk1",
                    "helpdesk_id": str(sync_seed["desk2"].id),
                    "operation_type": "CREATE_FOUND_REPORT",
                    "entity_type": "found_report",
                    "payload": {"event_id": str(sync_seed["event"].id), "found_zone": "Main Entrance"},
                }
            ]
        },
    )
    assert bad_scope.status_code == 200
    assert bad_scope.json()["rejected_count"] == 1
