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
def reports_seed(db_session: Session):
    event = Event(
        code=f"REP-{uuid.uuid4().hex[:6]}",
        name="Gathering Reports",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 20),
        zones=["Ghat 12", "Main Entrance"],
        config={},
        is_active=True,
    )
    db_session.add(event)
    db_session.flush()

    desk_a = Helpdesk(
        event_id=event.id,
        code=f"DA-{uuid.uuid4().hex[:4]}",
        name="Desk A",
        zone="Ghat 12",
        location_desc="Gate A",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    desk_b = Helpdesk(
        event_id=event.id,
        code=f"DB-{uuid.uuid4().hex[:4]}",
        name="Desk B",
        zone="Main Entrance",
        location_desc="Gate B",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    db_session.add_all([desk_a, desk_b])
    db_session.flush()

    admin = User(
        user_type=UserType.STAFF,
        email="repadmin@sangam.org",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.SUPER_ADMIN,
        full_name="Rep Admin",
        is_active=True,
    )
    vol_a = User(
        user_type=UserType.STAFF,
        email="vola@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="Volunteer A",
        is_active=True,
    )
    officer = User(
        user_type=UserType.STAFF,
        email="officer@sangam.org",
        password_hash=hash_password("OffPass123!"),
        role=UserRole.OFFICER,
        full_name="Police Officer",
        is_active=True,
    )
    db_session.add_all([admin, vol_a, officer])
    db_session.flush()

    db_session.add(
        StaffAssignment(
            user_id=vol_a.id,
            helpdesk_id=desk_a.id,
            event_id=event.id,
            assigned_role=UserRole.VOLUNTEER,
            is_active=True,
            assigned_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()
    return {
        "event": event,
        "desk_a": desk_a,
        "desk_b": desk_b,
        "admin": admin,
        "vol_a": vol_a,
        "officer": officer,
    }


def _login_staff(client: TestClient, email: str, pw: str) -> str:
    r = client.post("/api/v1/auth/staff/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["access_token"]


def _login_guardian(client: TestClient, phone: str, name: str) -> str:
    client.post("/api/v1/auth/guardian/otp/request", json={"phone": phone, "preferred_lang": "en"})
    r = client.post(
        "/api/v1/auth/guardian/otp/verify",
        json={"phone": phone, "code": "123456", "full_name": name, "preferred_lang": "en"},
    )
    assert r.status_code == 200
    return r.json()["access_token"]


def test_missing_report_idempotency_and_explicit_disclosure_privacy(
    client: TestClient, reports_seed
) -> None:
    admin_token = _login_staff(client, "repadmin@sangam.org", "AdminPass123!")
    off_token = _login_staff(client, "officer@sangam.org", "OffPass123!")

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "event_id": str(reports_seed["event"].id),
            "batch_code": "RPT1",
            "pack_count": 1,
            "pack_size": 2,
        },
    ).json()
    pack = batch["packs"][0]
    tag1 = pack["tags"][0]

    g1_token = _login_guardian(client, "+919877771111", "Suresh")
    claim = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g1_token}"},
        json={
            "token": tag1["raw_token"],
            "activation_code": pack["activation_code"],
            "consent_accepted": True,
            "member": {
                "full_name": "Little Arjun",
                "approx_age": 6,
                "relationship_to_guardian": "Son",
                "event_clothing": "Red cap and blue shirt",
            },
        },
    ).json()
    member_id = claim["member"]["id"]

    # Other guardian cannot report Suresh's child missing
    g2_token = _login_guardian(client, "+919877772222", "Stranger")
    cross = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g2_token}"},
        json={"member_id": member_id, "last_seen_zone": "Ghat 12"},
    )
    assert cross.status_code == 403

    # Guardian 1 creates missing report with client_request_id
    req_id = f"req-{uuid.uuid4()}"
    mr1 = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g1_token}"},
        json={
            "member_id": member_id,
            "last_seen_zone": "Ghat 12",
            "notes": "Near steps",
            "client_request_id": req_id,
        },
    )
    assert mr1.status_code == 201
    report_id = mr1.json()["id"]
    assert mr1.json()["has_active_disclosure"] is False

    # Idempotent replay returns same report
    mr_replay = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g1_token}"},
        json={
            "member_id": member_id,
            "last_seen_zone": "Ghat 12",
            "client_request_id": req_id,
        },
    )
    assert mr_replay.status_code == 201
    assert mr_replay.json()["id"] == report_id

    # Different client_request_id for same active member -> 409 duplicate prevented
    mr_dup = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g1_token}"},
        json={"member_id": member_id, "last_seen_zone": "Ghat 12"},
    )
    assert mr_dup.status_code == 409

    # Public tag scan BEFORE explicit disclosure still hides missing report & name
    client.cookies.clear()
    scan_before = client.get(f"/api/v1/public/tags/{tag1['raw_token']}")
    assert scan_before.status_code == 200
    assert scan_before.json()["approved_missing_summary"] is None
    assert "Arjun" not in scan_before.text

    # Officer approves redacted public disclosure (display_name_approved=False)
    disc = client.post(
        f"/api/v1/staff/missing-reports/{report_id}/disclosure",
        headers={"Authorization": f"Bearer {off_token}"},
        json={"display_name_approved": False},
    )
    assert disc.status_code == 200
    assert disc.json()["is_active"] is True

    client.cookies.clear()
    scan_after = client.get(f"/api/v1/public/tags/{tag1['raw_token']}")
    assert scan_after.status_code == 200
    summary = scan_after.json()["approved_missing_summary"]
    assert summary is not None
    assert summary["display_name"] is None
    assert summary["last_seen_zone"] == "Ghat 12"
    assert "Red cap" in summary["redacted_summary"]
    assert "Arjun" not in scan_after.text


def test_found_report_scope_and_public_tip_triage(client: TestClient, reports_seed) -> None:
    vol_token = _login_staff(client, "vola@sangam.org", "VolPass123!")
    desk_a = reports_seed["desk_a"]
    desk_b = reports_seed["desk_b"]
    event = reports_seed["event"]

    # Public cannot access staff found reports
    client.cookies.clear()
    assert client.get("/api/v1/staff/found-reports").status_code == 401

    # Volunteer A cannot create a found report at unassigned Desk B
    wrong_desk = client.post(
        "/api/v1/staff/found-reports",
        headers={"Authorization": f"Bearer {vol_token}"},
        json={
            "event_id": str(event.id),
            "receiving_helpdesk_id": str(desk_b.id),
            "found_zone": "Main Entrance",
            "clothing_desc": "Green kurta",
        },
    )
    assert wrong_desk.status_code == 403

    # Volunteer A creates unregistered found report at Desk A
    fr = client.post(
        "/api/v1/staff/found-reports",
        headers={"Authorization": f"Bearer {vol_token}"},
        json={
            "event_id": str(event.id),
            "receiving_helpdesk_id": str(desk_a.id),
            "found_zone": "Ghat 12",
            "approx_age": 70,
            "spoken_lang": "te",
            "clothing_desc": "White saree",
        },
    )
    assert fr.status_code == 201
    assert fr.json()["identity_status"] == "UNKNOWN"
    assert fr.json()["confirmed_member_id"] is None

    # Public finder submits unverified tip
    client.cookies.clear()
    tip_resp = client.post(
        "/api/v1/public/found-tips",
        json={
            "event_id": str(event.id),
            "observed_zone": "Ghat 12",
            "description": "Young boy in yellow shirt near tea stall",
            "safe_location_note": "Waiting near police booth",
        },
    )
    assert tip_resp.status_code == 201
    tip_id = tip_resp.json()["id"]
    assert tip_resp.json()["triage_status"] == "NEW"

    # Tip did not auto-create a FoundReport; staff triages and converts it
    convert = client.post(
        f"/api/v1/staff/public-tips/{tip_id}/triage",
        headers={"Authorization": f"Bearer {vol_token}"},
        json={
            "action": "CONVERT",
            "helpdesk_id": str(desk_a.id),
            "custody_status": "AT_HELPDESK",
        },
    )
    assert convert.status_code == 200
    assert convert.json()["tip"]["triage_status"] == "CONVERTED"
    assert convert.json()["found_report"]["receiving_helpdesk_id"] == str(desk_a.id)


def test_missing_report_with_claim_creates_and_updates_member_details(
    client: TestClient, reports_seed
) -> None:
    admin_token = _login_staff(client, "repadmin@sangam.org", "AdminPass123!")
    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "event_id": str(reports_seed["event"].id),
            "batch_code": "RPTUPD",
            "pack_count": 1,
            "pack_size": 1,
        },
    ).json()
    tag = batch["packs"][0]["tags"][0]

    g_token = _login_guardian(client, "+919877773333", "Meera")
    claim = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_token}"},
        json={
            "token": tag["raw_token"],
            "consent_accepted": True,
            "member": {
                "full_name": "Kiran",
                "approx_age": 9,
                "relationship_to_guardian": "Son",
                "event_clothing": "White shirt",
            },
        },
    )
    assert claim.status_code == 201
    member_id = claim.json()["member"]["id"]

    # Create missing report via with-claim and confirm updated clothing persists on member too
    created = client.post(
        "/api/v1/family/missing-reports/with-claim",
        headers={"Authorization": f"Bearer {g_token}"},
        json={
            "member_id": member_id,
            "last_seen_zone": "Pushkar Ghat Entrance B",
            "clothing_desc": "Yellow T-shirt, blue shorts",
            "notes": "Time: Today, 10:20 AM",
            "client_request_id": f"req-{uuid.uuid4()}",
        },
    )
    assert created.status_code == 201
    mr = created.json()["missing_report"]
    assert mr["last_seen_zone"] == "Pushkar Ghat Entrance B"
    assert mr["clothing_desc"] == "Yellow T-shirt, blue shorts"

    fams = client.get("/api/v1/families/me", headers={"Authorization": f"Bearer {g_token}"}).json()
    assert fams[0]["members"][0]["event_clothing"] == "Yellow T-shirt, blue shorts"

    # Patch existing active missing report and verify both report & member rows update
    patched = client.patch(
        f"/api/v1/family/missing-reports/{mr['id']}",
        headers={"Authorization": f"Bearer {g_token}"},
        json={
            "last_seen_zone": "Kotilingala Gate 3",
            "clothing_desc": "Orange T-shirt, black shorts",
            "notes": "Time: Today, 10:45 AM",
        },
    )
    assert patched.status_code == 200
    assert patched.json()["last_seen_zone"] == "Kotilingala Gate 3"
    assert patched.json()["clothing_desc"] == "Orange T-shirt, black shorts"
    assert patched.json()["version"] == 2

    fams_after = client.get("/api/v1/families/me", headers={"Authorization": f"Bearer {g_token}"}).json()
    assert fams_after[0]["members"][0]["event_clothing"] == "Orange T-shirt, black shorts"


def test_public_missed_qr_scan_details_and_location_updates_guardian(client, reports_seed):
    admin_token = _login_staff(client, "repadmin@sangam.org", "AdminPass123!")
    g_token = _login_guardian(client, "+919876548881", "Lakshmi Devi")

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "event_id": str(reports_seed["event"].id),
            "batch_code": f"SCAN-{uuid.uuid4().hex[:4]}",
            "pack_count": 1,
            "pack_size": 1,
        },
    ).json()
    pack = batch["packs"][0]
    raw_token = pack["tags"][0]["raw_token"]
    printable_ref = pack["tags"][0]["printable_ref"]

    claim = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_token}"},
        json={
            "token": raw_token,
            "activation_code": pack["activation_code"],
            "consent_accepted": True,
            "member": {
                "full_name": "Kiran Kumar",
                "approx_age": 9,
                "preferred_lang": "te",
                "relationship_to_guardian": "Son",
                "event_clothing": "Green kurta",
            },
        },
    )
    assert claim.status_code == 201
    member_id = claim.json()["member"]["id"]
    expected_reg_id = client.get(
        "/api/v1/families/me",
        headers={"Authorization": f"Bearer {g_token}"},
    ).json()[0]["family_ref"]

    # SAFE scan initially: status SAFE, missed-details returns 404
    safe_scan = client.get(f"/api/v1/public/tags/{raw_token}")
    assert safe_scan.status_code == 200
    assert safe_scan.json()["reg_id"] == expected_reg_id
    assert safe_scan.json()["printable_ref"] == printable_ref
    assert safe_scan.json()["pilgrim_status"] == "SAFE"
    assert client.get(f"/api/v1/public/tags/{raw_token}/missed-details").status_code == 404

    # Guardian submits missing report
    mr_res = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g_token}"},
        json={
            "member_id": member_id,
            "last_seen_zone": "Saraswati Ghat Gate 2",
            "clothing_desc": "Green kurta",
            "client_request_id": f"req-{uuid.uuid4()}",
        },
    )
    assert mr_res.status_code == 201

    # Public scan now reports MISSED + reg_id, and missed-details returns full info
    missed_scan = client.get(f"/api/v1/public/tags/{raw_token}")
    assert missed_scan.status_code == 200
    assert missed_scan.json()["pilgrim_status"] == "MISSED"
    assert missed_scan.json()["reg_id"] == expected_reg_id

    details = client.get(f"/api/v1/public/tags/{raw_token}/missed-details")
    assert details.status_code == 200
    d = details.json()
    assert d["full_name"] == "Kiran Kumar"
    assert d["reg_id"] == expected_reg_id
    assert d["printable_ref"] == printable_ref
    assert d["clothing_desc"] == "Green kurta"
    assert d["guardian_phone"] == "+919876548881"
    assert d["guardian_name"] == "Lakshmi Devi"

    # Scanner reports coordinates + OSM label; DB updates & guardian notified
    loc = client.post(
        f"/api/v1/public/tags/{raw_token}/report-location",
        json={
            "lat": 16.999123,
            "lng": 81.766432,
            "location_label": "Kotilingala Ghat Steps, Rajamahendravaram",
        },
    )
    assert loc.status_code == 200
    loc_data = loc.json()
    assert loc_data["last_found_zone"] == "Kotilingala Ghat Steps, Rajamahendravaram"
    assert abs(loc_data["last_found_lat"] - 16.999123) < 1e-6
    assert abs(loc_data["last_found_lng"] - 81.766432) < 1e-6

    family_reports = client.get(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g_token}"},
    ).json()
    assert family_reports[0]["last_found_zone"] == "Kotilingala Ghat Steps, Rajamahendravaram"
    assert abs(family_reports[0]["last_found_lat"] - 16.999123) < 1e-6

    notifs = client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {g_token}"},
    ).json()
    assert any(n["title_key"] == "notif.missed_qr_scanned" for n in notifs["items"])

    # Unknown person brings child to Desk A -> Volunteer updates location from Cases tab
    vol_token = _login_staff(client, "vola@sangam.org", "VolPass123!")
    mr_id = mr_res.json()["id"]
    staff_reports = client.get(
        "/api/v1/staff/missing-reports",
        headers={"Authorization": f"Bearer {vol_token}"},
    )
    assert staff_reports.status_code == 200
    assert any(r["id"] == mr_id and r["guardian_phone"] == "+919876548881" for r in staff_reports.json())

    vol_loc = client.post(
        f"/api/v1/staff/missing-reports/{mr_id}/location",
        headers={"Authorization": f"Bearer {vol_token}"},
        json={
            "helpdesk_id": str(reports_seed["desk_a"].id),
            "location_label": "Desk A · Ghat 12 Gate A",
            "lat": 17.001234,
            "lng": 81.771234,
            "notes": "Child dropped safely at Desk A",
        },
    )
    assert vol_loc.status_code == 200
    assert vol_loc.json()["last_found_zone"] == "Desk A · Ghat 12 Gate A"

    # Wrong parent phone/name is rejected with 422
    bad_close = client.post(
        f"/api/v1/staff/missing-reports/{mr_id}/close",
        headers={"Authorization": f"Bearer {vol_token}"},
        json={
            "verification_mode": "PARENT_DETAILS",
            "parent_name": "Wrong Name",
            "parent_phone": "+919999999999",
            "recipient_rel": "Mother",
        },
    )
    assert bad_close.status_code == 422

    # Scanning lost child's own QR as parent QR is rejected with 422
    self_qr_close = client.post(
        f"/api/v1/staff/missing-reports/{mr_id}/close",
        headers={"Authorization": f"Bearer {vol_token}"},
        json={
            "verification_mode": "PARENT_QR",
            "parent_qr_token": raw_token,
            "recipient_rel": "Mother",
        },
    )
    assert self_qr_close.status_code == 422

    # Volunteer hands child to consent parent with matching Parent Name + Phone and closes case
    closed = client.post(
        f"/api/v1/staff/missing-reports/{mr_id}/close",
        headers={"Authorization": f"Bearer {vol_token}"},
        json={
            "verification_mode": "PARENT_DETAILS",
            "parent_name": "Lakshmi Devi",
            "parent_phone": "+919876548881",
            "recipient_name": "Lakshmi Devi",
            "recipient_rel": "Mother",
            "helpdesk_id": str(reports_seed["desk_a"].id),
            "notes": "Verified parent phone + name and handed child over in person",
        },
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"

    # Parent's missing reports list shows CLOSED and QR returns SAFE again
    fam_after_close = client.get(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g_token}"},
    ).json()
    assert fam_after_close[0]["status"] == "CLOSED"
    assert client.get(f"/api/v1/public/tags/{raw_token}").json()["pilgrim_status"] == "SAFE"

    notifs_after = client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {g_token}"},
    ).json()
    assert any(n["title_key"] == "notif.handover_done" for n in notifs_after["items"])


def test_generate_missing_from_active_qr_and_close_via_parent_qr(client, reports_seed):
    admin_token = _login_staff(client, "repadmin@sangam.org", "AdminPass123!")
    vol_token = _login_staff(client, "vola@sangam.org", "VolPass123!")
    g_token = _login_guardian(client, "+919876547770", "Rama Rao")

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "event_id": str(reports_seed["event"].id),
            "batch_code": f"FAMQ-{uuid.uuid4().hex[:4]}",
            "pack_count": 2,
            "pack_size": 1,
        },
    ).json()
    parent_tag = batch["packs"][0]["tags"][0]
    child_tag = batch["packs"][1]["tags"][0]

    # Claim parent tag first, then child tag under same family
    p_claim = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_token}"},
        json={
            "token": parent_tag["raw_token"],
            "activation_code": batch["packs"][0]["activation_code"],
            "consent_accepted": True,
            "member": {"full_name": "Rama Rao", "approx_age": 38, "relationship_to_guardian": "Self"},
        },
    )
    assert p_claim.status_code == 201
    fam_id = p_claim.json()["family"]["id"]

    c_claim = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_token}"},
        json={
            "token": child_tag["raw_token"],
            "activation_code": batch["packs"][1]["activation_code"],
            "family_id": fam_id,
            "consent_accepted": True,
            "member": {
                "full_name": "Little Teja",
                "approx_age": 7,
                "relationship_to_guardian": "Son",
                "identifying_desc": "Confidential birthmark on left wrist",
                "event_clothing": "Blue shirt",
            },
        },
    )
    assert c_claim.status_code == 201

    # Child is SAFE/active initially -> unknown public finder generates missing report from QR
    client.cookies.clear()
    gen = client.post(
        f"/api/v1/public/tags/{child_tag['raw_token']}/report-missing",
        json={
            "lat": 17.0022,
            "lng": 81.7733,
            "location_label": "Pushkar Ghat Gate 4",
            "notes": "Confidential finder note: child near water booth",
        },
    )
    assert gen.status_code == 201
    mr_id = gen.json()["id"]
    assert gen.json()["status"] == "SEARCHING"
    assert gen.json()["last_found_zone"] == "Pushkar Ghat Gate 4"

    # Public missed-details masks confidential identifying_desc & notes, while Volunteer sees all
    pub_det = client.get(f"/api/v1/public/tags/{child_tag['raw_token']}/missed-details").json()
    assert pub_det["identifying_desc"] is None
    assert pub_det["notes"] is None

    vol_det = client.get(
        f"/api/v1/public/tags/{child_tag['raw_token']}/missed-details",
        headers={"Authorization": f"Bearer {vol_token}"},
    ).json()
    assert vol_det["identifying_desc"] == "Confidential birthmark on left wrist"
    assert vol_det["notes"] is not None

    # Parent receives notification and family missing report list shows child as missed
    g_notifs = client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {g_token}"},
    ).json()
    assert any(n["title_key"] == "notif.missing_qr_generated" for n in g_notifs["items"])

    # Volunteer closes case cleanly by scanning the parent's same-family QR tag
    closed_qr = client.post(
        f"/api/v1/staff/missing-reports/{mr_id}/close",
        headers={"Authorization": f"Bearer {vol_token}"},
        json={
            "verification_mode": "PARENT_QR",
            "parent_qr_token": parent_tag["printable_ref"],
            "recipient_rel": "Father",
            "notes": "Verified parent QR wristband at Desk A",
        },
    )
    assert closed_qr.status_code == 200
    assert closed_qr.json()["status"] == "CLOSED"


