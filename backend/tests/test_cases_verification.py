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
def case_seed(db_session: Session):
    event = Event(
        code=f"CASE-{uuid.uuid4().hex[:6]}",
        name="Case Lifecycle Event",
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
        code=f"CD1-{uuid.uuid4().hex[:4]}",
        name="Ghat 12 Helpdesk",
        zone="Ghat 12",
        location_desc="Gate 12",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    desk2 = Helpdesk(
        event_id=event.id,
        code=f"CD2-{uuid.uuid4().hex[:4]}",
        name="Main Entrance Helpdesk",
        zone="Main Entrance",
        location_desc="Main Gate",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    db_session.add_all([desk1, desk2])
    db_session.flush()

    admin = User(
        user_type=UserType.STAFF,
        email="cadmin@sangam.org",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.SUPER_ADMIN,
        full_name="Case Admin",
        is_active=True,
    )
    vol1 = User(
        user_type=UserType.STAFF,
        email="cvol1@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="Desk 1 Volunteer",
        is_active=True,
    )
    vol2 = User(
        user_type=UserType.STAFF,
        email="cvol2@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="Desk 2 Volunteer",
        is_active=True,
    )
    officer = User(
        user_type=UserType.STAFF,
        email="cofficer@sangam.org",
        password_hash=hash_password("OffPass123!"),
        role=UserRole.OFFICER,
        full_name="Verifying Officer",
        is_active=True,
    )
    db_session.add_all([admin, vol1, vol2, officer])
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


def _staff_tok(client: TestClient, email: str, pw: str) -> str:
    r = client.post("/api/v1/auth/staff/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["access_token"]


def _guard_tok(client: TestClient, phone: str, name: str) -> str:
    client.post("/api/v1/auth/guardian/otp/request", json={"phone": phone, "preferred_lang": "en"})
    r = client.post(
        "/api/v1/auth/guardian/otp/verify",
        json={"phone": phone, "code": "123456", "full_name": name, "preferred_lang": "en"},
    )
    assert r.status_code == 200
    return r.json()["access_token"]


def test_missing_first_verification_handover_and_audit_trail(
    client: TestClient, case_seed
) -> None:
    admin_tok = _staff_tok(client, "cadmin@sangam.org", "AdminPass123!")
    vol2_tok = _staff_tok(client, "cvol2@sangam.org", "VolPass123!")
    off_tok = _staff_tok(client, "cofficer@sangam.org", "OffPass123!")

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "event_id": str(case_seed["event"].id),
            "batch_code": "CASE1",
            "pack_count": 1,
            "pack_size": 2,
        },
    ).json()
    pack = batch["packs"][0]
    tag = pack["tags"][0]

    g_tok = _guard_tok(client, "+919844441111", "Sita")
    claim = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "token": tag["raw_token"],
            "activation_code": pack["activation_code"],
            "consent_accepted": True,
            "member": {
                "full_name": "Vivaan",
                "approx_age": 6,
                "gender": "male",
                "relationship_to_guardian": "Son",
                "event_clothing": "Blue hoodie",
            },
        },
    ).json()
    member_id = claim["member"]["id"]

    # Missing First: Guardian reports Vivaan missing
    mr = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={"member_id": member_id, "last_seen_zone": "Ghat 12"},
    ).json()

    # Officer enables public disclosure
    client.post(
        f"/api/v1/staff/missing-reports/{mr['id']}/disclosure",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"display_name_approved": False},
    )

    # Child arrives at Desk 2 -> Volunteer scans QR & creates Found Report
    fr = client.post(
        "/api/v1/staff/found-reports",
        headers={"Authorization": f"Bearer {vol2_tok}"},
        json={
            "event_id": str(case_seed["event"].id),
            "receiving_helpdesk_id": str(case_seed["desk2"].id),
            "qr_token_or_ref": tag["printable_ref"],
            "found_zone": "Main Entrance",
            "clothing_desc": "Blue hoodie",
        },
    ).json()
    assert fr["identity_status"] == "PARTIAL"

    # Candidate is auto-generated
    cands = client.get(
        "/api/v1/staff/matches",
        headers={"Authorization": f"Bearer {off_tok}"},
    ).json()
    cand = next(c for c in cands if c["missing_report_id"] == mr["id"])
    assert "qr_tag_signal" in cand["matched_fields"]

    # Volunteer CANNOT accept candidate / link case
    assert (
        client.post(
            f"/api/v1/staff/matches/{cand['id']}/review",
            headers={"Authorization": f"Bearer {vol2_tok}"},
            json={"decision": "ACCEPT"},
        ).status_code
        == 403
    )

    # Officer accepts candidate -> creates ReunificationCase
    review = client.post(
        f"/api/v1/staff/matches/{cand['id']}/review",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"decision": "ACCEPT", "reason": "QR + clothing match"},
    )
    assert review.status_code == 200
    case_id = review.json()["case"]["id"]
    assert review.json()["case"]["status"] == "VERIFICATION_PENDING"

    # Handover BEFORE verification approval is blocked
    early_handover = client.post(
        f"/api/v1/staff/cases/{case_id}/handover",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"handover_recipient_name": "Sita", "handover_recipient_rel": "Mother"},
    )
    assert early_handover.status_code == 409

    # Weak single-factor verification is blocked
    weak_verify = client.post(
        f"/api/v1/staff/cases/{case_id}/verify",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={
            "verification_method": "OTP_ONLY",
            "evidence_summary": "Checked OTP",
            "outcome": "APPROVED",
        },
    )
    assert weak_verify.status_code == 422

    # Officer performs proper verification
    ok_verify = client.post(
        f"/api/v1/staff/cases/{case_id}/verify",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={
            "verification_method": "GOVT_ID_AND_FAMILY_QUESTIONS",
            "evidence_summary": "Verified Aadhaar ID, child recognized mother, and QR matched",
            "outcome": "APPROVED",
        },
    )
    assert ok_verify.status_code == 200
    assert ok_verify.json()["case"]["status"] == "APPROVED"

    # Guardian can track case status via /family/cases
    fam_cases = client.get(
        "/api/v1/family/cases",
        headers={"Authorization": f"Bearer {g_tok}"},
    )
    assert fam_cases.status_code == 200
    assert fam_cases.json()[0]["status"] == "APPROVED"

    # Officer completes physical handover
    handover = client.post(
        f"/api/v1/staff/cases/{case_id}/handover",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={
            "handover_recipient_name": "Sita",
            "handover_recipient_rel": "Mother",
            "close_case": True,
        },
    )
    assert handover.status_code == 200
    assert handover.json()["status"] == "CLOSED"

    # Audit trail records lifecycle without leaking raw tokens
    audits = client.get(
        "/api/v1/admin/audit-logs",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert audits.status_code == 200
    actions = {a["action"] for a in audits.json()}
    assert {"QR_BATCH_GENERATED", "QR_TAG_CLAIMED", "CASE_LINKED", "CASE_VERIFICATION_APPROVED", "CASE_HANDOVER_COMPLETED"}.issubset(actions)
    assert tag["raw_token"] not in audits.text


def test_wrong_match_rejection_unlink_and_unregistered_reunion(
    client: TestClient, case_seed
) -> None:
    vol1_tok = _staff_tok(client, "cvol1@sangam.org", "VolPass123!")
    off_tok = _staff_tok(client, "cofficer@sangam.org", "OffPass123!")

    # Staff reports unregistered missing child & unregistered found child
    mr = client.post(
        "/api/v1/staff/missing-reports",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json={
            "event_id": str(case_seed["event"].id),
            "origin_helpdesk_id": str(case_seed["desk1"].id),
            "subject_name": "Raju",
            "approx_age": 9,
            "last_seen_zone": "Ghat 12",
            "clothing_desc": "Yellow shirt",
        },
    ).json()

    fr = client.post(
        "/api/v1/staff/found-reports",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json={
            "event_id": str(case_seed["event"].id),
            "receiving_helpdesk_id": str(case_seed["desk1"].id),
            "observed_name": "Raju",
            "approx_age": 9,
            "found_zone": "Ghat 12",
            "clothing_desc": "Yellow shirt",
        },
    ).json()

    cands = client.get("/api/v1/staff/matches", headers={"Authorization": f"Bearer {off_tok}"}).json()
    cand = next(c for c in cands if c["missing_report_id"] == mr["id"] and c["found_report_id"] == fr["id"])

    # Accept, then unlink due to verification discrepancy
    linked = client.post(
        f"/api/v1/staff/matches/{cand['id']}/review",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"decision": "ACCEPT"},
    ).json()
    case_id = linked["case"]["id"]

    unlinked = client.post(
        f"/api/v1/staff/cases/{case_id}/unlink",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"reason": "Parent stated child has birthmark which was absent"},
    )
    assert unlinked.status_code == 200
    assert unlinked.json()["status"] == "CANCELLED"

    # Both reports are restored to SEARCHING and NOT deleted
    mrs = client.get("/api/v1/staff/missing-reports", headers={"Authorization": f"Bearer {off_tok}"}).json()
    frs = client.get("/api/v1/staff/found-reports", headers={"Authorization": f"Bearer {off_tok}"}).json()
    assert next(r for r in mrs if r["id"] == mr["id"])["status"] == "SEARCHING"
    assert next(r for r in frs if r["id"] == fr["id"])["status"] == "SEARCHING"

    # Staff can initiate a case directly from found report alone (unregistered reunification)
    direct_case = client.post(
        "/api/v1/staff/reunification-cases",
        headers={"Authorization": f"Bearer {vol1_tok}"},
        json={"found_report_id": fr["id"], "notes": "Uncle arrived with photo proof"},
    )
    assert direct_case.status_code == 201
    dc_id = direct_case.json()["id"]

    assert (
        client.post(
            f"/api/v1/staff/cases/{dc_id}/verify",
            headers={"Authorization": f"Bearer {off_tok}"},
            json={
                "verification_method": "GOVT_ID_AND_CHILD_RECOGNITION",
                "evidence_summary": "Child recognized uncle and ID verified",
                "outcome": "APPROVED",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/staff/cases/{dc_id}/handover",
            headers={"Authorization": f"Bearer {off_tok}"},
            json={"handover_recipient_name": "Mohan", "handover_recipient_rel": "Uncle"},
        ).status_code
        == 200
    )
