from datetime import date
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.auth import User, UserRole, UserType
from app.models.event import Event
from app.models.qr import QrTag
from app.security.passwords import hash_password
from app.security.rate_limit import rate_limiter


@pytest.fixture(autouse=True)
def reset_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture
def qr_seed(db_session: Session):
    event = Event(
        code=f"FEST-{uuid.uuid4().hex[:6]}",
        name="Festival 2026",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 20),
        zones=["Ghat 12", "Main Entrance"],
        config={},
        is_active=True,
    )
    admin = User(
        user_type=UserType.STAFF,
        email="qradmin@sangam.org",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.SUPER_ADMIN,
        full_name="QR Admin",
        is_active=True,
    )
    operator = User(
        user_type=UserType.STAFF,
        email="regop@sangam.org",
        password_hash=hash_password("OpPass123!"),
        role=UserRole.REG_OPERATOR,
        full_name="Reg Operator",
        is_active=True,
    )
    staff_vol = User(
        user_type=UserType.STAFF,
        email="volqr@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="Helpdesk Volunteer",
        is_active=True,
    )
    db_session.add_all([event, admin, operator, staff_vol])
    db_session.commit()
    return {
        "event": event,
        "admin": admin,
        "operator": operator,
        "volunteer": staff_vol,
    }


def _staff_token(client: TestClient, email: str, password: str) -> str:
    resp = client.post(
        "/api/v1/auth/staff/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def _guardian_token(client: TestClient, phone: str, name: str) -> str:
    assert (
        client.post(
            "/api/v1/auth/guardian/otp/request",
            json={"phone": phone, "preferred_lang": "en"},
        ).status_code
        == 200
    )
    resp = client.post(
        "/api/v1/auth/guardian/otp/verify",
        json={"phone": phone, "code": "123456", "full_name": name, "preferred_lang": "en"},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_four_tag_family_registration_and_role_aware_scan(
    client: TestClient, db_session: Session, qr_seed
) -> None:
    admin_token = _staff_token(client, "qradmin@sangam.org", "AdminPass123!")
    vol_token = _staff_token(client, "volqr@sangam.org", "VolPass123!")

    # Admin generates a batch with 2 packs of 4 tags each
    batch_resp = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "event_id": str(qr_seed["event"].id),
            "batch_code": "KMB26",
            "pack_count": 2,
            "pack_size": 4,
        },
    )
    assert batch_resp.status_code == 201
    batch = batch_resp.json()
    assert batch["tag_count"] == 8
    pack1 = batch["packs"][0]
    pack2 = batch["packs"][1]
    tag1, tag2, tag3, tag4 = pack1["tags"]

    # Verify token_hash stored in DB does NOT equal raw_token
    db_tag1 = db_session.execute(
        select(QrTag).where(QrTag.id == uuid.UUID(tag1["id"]))
    ).scalar_one()
    assert db_tag1.token_hash != tag1["raw_token"]

    # Unassigned public scan reveals zero personal data
    unassigned_scan = client.get(f"/api/v1/public/tags/{tag1['raw_token']}")
    assert unassigned_scan.status_code == 200
    assert unassigned_scan.json()["viewer_scope"] == "UNASSIGNED"
    assert unassigned_scan.json()["member"] is None

    # Unauthenticated user cannot claim a tag
    client.cookies.clear()
    unauth_claim = client.post(
        "/api/v1/tags/claim",
        json={
            "token": tag1["raw_token"],
            "consent_accepted": True,
            "member": {"full_name": "Anon", "approx_age": 38, "relationship_to_guardian": "Self"},
        },
    )
    assert unauth_claim.status_code == 401

    # Guardian 1 logs in and claims Tag 1 directly (no activation code needed)
    g1_token = _guardian_token(client, "+919800001111", "Ramesh Rao")

    claim1 = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g1_token}"},
        json={
            "token": tag1["raw_token"],
            "consent_accepted": True,
            "member": {
                "full_name": "Ramesh Rao",
                "approx_age": 38,
                "relationship_to_guardian": "Self",
                "event_clothing": "White kurta",
            },
            "emergency_contact": {
                "name": "Sita Devi",
                "phone": "+919800002222",
                "relationship_label": "Aunt",
            },
        },
    )
    assert claim1.status_code == 201
    family_id = claim1.json()["family"]["id"]

    # Claim Tags 2, 3, 4 under same Family ID
    members_payload = [
        (tag2, {"full_name": "Anitha Rao", "approx_age": 34, "relationship_to_guardian": "Spouse"}),
        (tag3, {"full_name": "Aarav Rao", "approx_age": 7, "relationship_to_guardian": "Son", "event_clothing": "Yellow T-shirt"}),
        (tag4, {"full_name": "Meena Rao", "approx_age": 68, "relationship_to_guardian": "Mother"}),
    ]
    for tag, mem in members_payload:
        c_resp = client.post(
            "/api/v1/tags/claim",
            headers={"Authorization": f"Bearer {g1_token}"},
            json={
                "token": tag["raw_token"],
                "activation_code": pack1["activation_code"],
                "family_id": family_id,
                "consent_accepted": True,
                "member": mem,
            },
        )
        assert c_resp.status_code == 201
        assert c_resp.json()["family"]["id"] == family_id

    # Duplicate claim on Tag 3 fails
    dup = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g1_token}"},
        json={
            "token": tag3["raw_token"],
            "activation_code": pack1["activation_code"],
            "family_id": family_id,
            "consent_accepted": True,
            "member": {"full_name": "Duplicate", "relationship_to_guardian": "Other"},
        },
    )
    assert dup.status_code == 409

    # Verify /families/me returns all 4 members & emergency contact
    fam_me = client.get("/api/v1/families/me", headers={"Authorization": f"Bearer {g1_token}"})
    assert fam_me.status_code == 200
    assert len(fam_me.json()) == 1
    assert len(fam_me.json()[0]["members"]) == 4
    assert len(fam_me.json()[0]["emergency_contacts"]) == 1

    # Role-aware scanning of child Aarav's tag (tag3):
    # 1. Stranger / Public Finder (no auth / cleared cookies) -> PUBLIC scope, zero PII
    client.cookies.clear()
    pub_scan = client.get(f"/api/v1/public/tags/{tag3['raw_token']}")
    assert pub_scan.status_code == 200
    assert pub_scan.json()["viewer_scope"] == "PUBLIC"
    assert pub_scan.json()["member"] is None
    assert "Aarav" not in pub_scan.text
    assert "9800001111" not in pub_scan.text

    # 2. Unrelated Guardian -> still PUBLIC scope, zero PII
    g2_token = _guardian_token(client, "+919800003333", "Other Parent")
    stranger_scan = client.get(
        f"/api/v1/public/tags/{tag3['raw_token']}",
        headers={"Authorization": f"Bearer {g2_token}"},
    )
    assert stranger_scan.status_code == 200
    assert stranger_scan.json()["viewer_scope"] == "PUBLIC"
    assert stranger_scan.json()["member"] is None

    # Unrelated guardian cannot add member to Guardian 1's family
    cross_fam = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g2_token}"},
        json={
            "token": pack2["tags"][0]["raw_token"],
            "activation_code": pack2["activation_code"],
            "family_id": family_id,
            "consent_accepted": True,
            "member": {"full_name": "Intruder", "relationship_to_guardian": "Other"},
        },
    )
    assert cross_fam.status_code == 403

    # 3. Owning Guardian -> OWN_FAMILY scope with member details
    own_scan = client.get(
        f"/api/v1/public/tags/{tag3['raw_token']}",
        headers={"Authorization": f"Bearer {g1_token}"},
    )
    assert own_scan.status_code == 200
    assert own_scan.json()["viewer_scope"] == "OWN_FAMILY"
    assert own_scan.json()["member"]["full_name"] == "Aarav Rao"

    # 4. Authorized Staff -> STAFF scope with member + emergency contacts
    staff_scan = client.get(
        f"/api/v1/public/tags/{tag3['raw_token']}",
        headers={"Authorization": f"Bearer {vol_token}"},
    )
    assert staff_scan.status_code == 200
    assert staff_scan.json()["viewer_scope"] == "STAFF"
    assert staff_scan.json()["member"]["full_name"] == "Aarav Rao"
    assert len(staff_scan.json()["emergency_contacts"]) == 1

    # Replace Aarav's tag with a tag from pack2 -> old tag3 becomes REVOKED
    child_id = own_scan.json()["member"]["id"]
    rep = client.post(
        "/api/v1/tags/replace",
        headers={"Authorization": f"Bearer {g1_token}"},
        json={
            "member_id": child_id,
            "new_token": pack2["tags"][0]["raw_token"],
            "activation_code": pack2["activation_code"],
            "reason": "Wristband torn",
        },
    )
    assert rep.status_code == 200
    assert rep.json()["active_tag_ref"] == pack2["tags"][0]["printable_ref"]

    # Scanning old revoked tag3 never leaks historical identity (even as public)
    client.cookies.clear()
    revoked_scan = client.get(f"/api/v1/public/tags/{tag3['raw_token']}")
    assert revoked_scan.status_code == 200
    assert revoked_scan.json()["viewer_scope"] == "UNAVAILABLE"
    assert revoked_scan.json()["tag_status"] == "REVOKED"
    assert revoked_scan.json()["member"] is None


def test_assisted_registration_by_operator(client: TestClient, qr_seed) -> None:
    admin_token = _staff_token(client, "qradmin@sangam.org", "AdminPass123!")
    op_token = _staff_token(client, "regop@sangam.org", "OpPass123!")

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "event_id": str(qr_seed["event"].id),
            "batch_code": "ASSI1",
            "pack_count": 1,
            "pack_size": 2,
        },
    ).json()
    tag = batch["packs"][0]["tags"][0]

    resp = client.post(
        "/api/v1/staff/registrations",
        headers={"Authorization": f"Bearer {op_token}"},
        json={
            "guardian_phone": "+919811112222",
            "guardian_name": "Babu Rao",
            "preferred_lang": "hi",
            "printable_ref": tag["printable_ref"],
            "consent_accepted": True,
            "member": {
                "full_name": "Kiran Rao",
                "approx_age": 65,
                "relationship_to_guardian": "Father",
            },
        },
    )
    assert resp.status_code == 201
    assert resp.json()["member"]["full_name"] == "Kiran Rao"
    assert resp.json()["tag_ref"] == tag["printable_ref"]


def test_independent_qr_tags_group_into_family_when_claimed(
    client: TestClient, db_session: Session, qr_seed
) -> None:
    admin_token = _staff_token(client, "qradmin@sangam.org", "AdminPass123!")

    # Generate 4 completely independent QR codes (pack_size=1)
    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "event_id": str(qr_seed["event"].id),
            "batch_code": "IND",
            "pack_count": 4,
            "pack_size": 1,
        },
    ).json()
    assert len(batch["packs"]) == 4
    assert batch["packs"][0]["tags"][0]["printable_ref"] == "IND-001"

    g_tok = _guardian_token(client, "+919866661111", "Sita Ram")

    # Claim independent tag 1 -> creates family
    p1 = batch["packs"][0]
    c1 = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "token": p1["tags"][0]["raw_token"],
            "activation_code": p1["activation_code"],
            "consent_accepted": True,
            "member": {"full_name": "Sita Ram", "approx_age": 35, "relationship_to_guardian": "Self"},
        },
    ).json()
    fam_id = c1["family"]["id"]

    # Claim independent tags 2 and 3 into the same family
    for idx, name in [(1, "Child One"), (2, "Child Two")]:
        pk = batch["packs"][idx]
        res = client.post(
            "/api/v1/tags/claim",
            headers={"Authorization": f"Bearer {g_tok}"},
            json={
                "printable_ref": pk["tags"][0]["printable_ref"],
                "activation_code": pk["activation_code"],
                "family_id": fam_id,
                "consent_accepted": True,
                "member": {"full_name": name, "approx_age": 8, "relationship_to_guardian": "Child"},
            },
        )
        assert res.status_code == 201
        assert res.json()["family"]["id"] == fam_id

    fam_me = client.get("/api/v1/families/me", headers={"Authorization": f"Bearer {g_tok}"}).json()
    assert len(fam_me[0]["members"]) == 3
    assert {m["active_tag_ref"] for m in fam_me[0]["members"]} == {"IND-001", "IND-002", "IND-003"}

