from datetime import date, datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.matching.engine import MatchSubjectProfile, score_profiles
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
def match_seed(db_session: Session):
    event = Event(
        code=f"MAT-{uuid.uuid4().hex[:6]}",
        name="Matching Event 2026",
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
        code=f"MDA-{uuid.uuid4().hex[:4]}",
        name="Ghat 12 Desk",
        zone="Ghat 12",
        location_desc="Gate 12",
        operating_status=HelpdeskStatus.OPEN,
        is_public_listed=True,
    )
    db_session.add(desk_a)
    db_session.flush()

    admin = User(
        user_type=UserType.STAFF,
        email="madmin@sangam.org",
        password_hash=hash_password("AdminPass123!"),
        role=UserRole.SUPER_ADMIN,
        full_name="M Admin",
        is_active=True,
    )
    vol = User(
        user_type=UserType.STAFF,
        email="mvol@sangam.org",
        password_hash=hash_password("VolPass123!"),
        role=UserRole.VOLUNTEER,
        full_name="M Vol",
        is_active=True,
    )
    officer = User(
        user_type=UserType.STAFF,
        email="moff@sangam.org",
        password_hash=hash_password("OffPass123!"),
        role=UserRole.OFFICER,
        full_name="M Officer",
        is_active=True,
    )
    db_session.add_all([admin, vol, officer])
    db_session.flush()
    db_session.add(
        StaffAssignment(
            user_id=vol.id,
            helpdesk_id=desk_a.id,
            event_id=event.id,
            assigned_role=UserRole.VOLUNTEER,
            is_active=True,
            assigned_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()
    return {"event": event, "desk_a": desk_a}


def _staff_token(client: TestClient, email: str, pw: str) -> str:
    r = client.post("/api/v1/auth/staff/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["access_token"]


def _guardian_token(client: TestClient, phone: str, name: str) -> str:
    client.post("/api/v1/auth/guardian/otp/request", json={"phone": phone, "preferred_lang": "en"})
    r = client.post(
        "/api/v1/auth/guardian/otp/verify",
        json={"phone": phone, "code": "123456", "full_name": name, "preferred_lang": "en"},
    )
    assert r.status_code == 200
    return r.json()["access_token"]


def test_matching_engine_multilingual_and_conflict_flags() -> None:
    now = datetime.now(timezone.utc)
    # Cross-script Hindi/Telugu vs Latin name + matching clothing/age/zone
    missing = MatchSubjectProfile(
        name="Aarav Sharma",
        approx_age=7,
        gender="male",
        language="te",
        zone="Ghat 12",
        event_time=now - timedelta(hours=1),
        clothing="Yellow t-shirt and blue shorts",
    )
    found_good = MatchSubjectProfile(
        name="ఆరవ్ శర్మ",
        approx_age=8,
        gender="male",
        language="te",
        zone="Ghat 12 steps",
        event_time=now,
        clothing="Bright yellow tshirt with blue shorts",
    )
    good_res = score_profiles(missing, found_good, missing_is_earlier=True)
    assert good_res.score >= 70.0
    assert "clothing_physical" in good_res.matched_fields
    assert "age" in good_res.matched_fields
    assert not good_res.conflicting_fields

    # Gender & age mismatch produces conflict flags and caps score
    found_conflict = MatchSubjectProfile(
        name="Kavya",
        approx_age=25,
        gender="female",
        language="hi",
        zone="Ghat 12",
        event_time=now,
        clothing="Yellow t-shirt",
    )
    bad_res = score_profiles(missing, found_conflict, missing_is_earlier=True)
    assert "gender_mismatch" in bad_res.conflicting_fields
    assert "age_mismatch" in bad_res.conflicting_fields
    assert bad_res.score <= 40.0
    assert bad_res.explanation["requires_manual_review"] is True


def test_public_search_never_leaks_non_disclosed_or_non_missing(
    client: TestClient, match_seed
) -> None:
    admin_tok = _staff_token(client, "madmin@sangam.org", "AdminPass123!")
    off_tok = _staff_token(client, "moff@sangam.org", "OffPass123!")
    vol_tok = _staff_token(client, "mvol@sangam.org", "VolPass123!")

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "event_id": str(match_seed["event"].id),
            "batch_code": "PRV1",
            "pack_count": 1,
            "pack_size": 2,
        },
    ).json()
    pack = batch["packs"][0]

    g_tok = _guardian_token(client, "+919855551111", "Parent")
    c1 = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "token": pack["tags"][0]["raw_token"],
            "activation_code": pack["activation_code"],
            "consent_accepted": True,
            "member": {
                "full_name": "Safe Child",
                "approx_age": 6,
                "gender": "female",
                "relationship_to_guardian": "Daughter",
                "event_clothing": "Pink frock with polka dots",
            },
        },
    ).json()
    c2 = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "token": pack["tags"][1]["raw_token"],
            "activation_code": pack["activation_code"],
            "family_id": c1["family"]["id"],
            "consent_accepted": True,
            "member": {
                "full_name": "Missing Child",
                "approx_age": 9,
                "gender": "male",
                "relationship_to_guardian": "Son",
                "event_clothing": "Orange kurta and white cap",
            },
        },
    ).json()

    # Report Missing Child missing (NOT publicly disclosed yet)
    mr = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={"member_id": c2["member"]["id"], "last_seen_zone": "Ghat 12"},
    ).json()

    # Public search for Safe Child (not missing) -> 0 results, neutral message
    client.cookies.clear()
    s1 = client.post(
        "/api/v1/public/missing/search",
        json={"observed_name": "Safe Child", "approx_age": 6, "clothing_desc": "Pink frock with polka dots"},
    )
    assert s1.status_code == 200
    assert s1.json()["candidates"] == []

    # Public search for Missing Child BEFORE disclosure -> 0 results!
    s2 = client.post(
        "/api/v1/public/missing/search",
        json={"approx_age": 9, "found_zone": "Ghat 12", "clothing_desc": "Orange kurta and white cap"},
    )
    assert s2.status_code == 200
    assert s2.json()["candidates"] == []

    # Staff CAN search registered members (Mode a)
    staff_reg = client.post(
        "/api/v1/staff/registrations/search",
        headers={"Authorization": f"Bearer {vol_tok}"},
        json={"approx_age": 6, "clothing_desc": "Pink frock"},
    )
    assert staff_reg.status_code == 200
    assert any(item["full_name"] == "Safe Child" for item in staff_reg.json())

    # Officer approves disclosure for Missing Child (display_name_approved=False)
    client.post(
        f"/api/v1/staff/missing-reports/{mr['id']}/disclosure",
        headers={"Authorization": f"Bearer {off_tok}"},
        json={"display_name_approved": False},
    )

    client.cookies.clear()
    s3 = client.post(
        "/api/v1/public/missing/search",
        json={"approx_age": 9, "found_zone": "Ghat 12", "clothing_desc": "Orange kurta and white cap"},
    )
    assert s3.status_code == 200
    assert len(s3.json()["candidates"]) == 1
    cand = s3.json()["candidates"][0]
    assert cand["display_name"] is None
    assert "Missing Child" not in str(cand)
    assert "Orange kurta" in cand["redacted_summary"]


def test_bidirectional_found_first_preview_and_atomic_claim(
    client: TestClient, match_seed
) -> None:
    admin_tok = _staff_token(client, "madmin@sangam.org", "AdminPass123!")
    vol_tok = _staff_token(client, "mvol@sangam.org", "VolPass123!")

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "event_id": str(match_seed["event"].id),
            "batch_code": "FFR1",
            "pack_count": 1,
            "pack_size": 2,
        },
    ).json()
    pack = batch["packs"][0]

    g_tok = _guardian_token(client, "+919855552222", "Lakshmi")
    c = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "token": pack["tags"][0]["raw_token"],
            "activation_code": pack["activation_code"],
            "consent_accepted": True,
            "member": {
                "full_name": "Rohan Kumar",
                "approx_age": 8,
                "gender": "male",
                "relationship_to_guardian": "Son",
                "event_clothing": "Green striped shirt",
            },
        },
    ).json()
    member_id = c["member"]["id"]

    # Scenario B (Found First): Helpdesk creates found report without QR
    fr = client.post(
        "/api/v1/staff/found-reports",
        headers={"Authorization": f"Bearer {vol_tok}"},
        json={
            "event_id": str(match_seed["event"].id),
            "receiving_helpdesk_id": str(match_seed["desk_a"].id),
            "found_zone": "Ghat 12",
            "approx_age": 8,
            "gender": "male",
            "clothing_desc": "Green striped t-shirt",
        },
    ).json()

    # Guardian opens Report Missing -> previews matching found reports
    preview = client.post(
        "/api/v1/family/missing/preview-matches",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={"member_id": member_id, "last_seen_zone": "Ghat 12"},
    )
    assert preview.status_code == 200
    assert len(preview.json()) >= 1
    assert preview.json()[0]["found_report_id"] == fr["id"]

    # Guardian submits missing report AND selects found report -> single transaction creates report + pending claim
    with_claim = client.post(
        "/api/v1/family/missing-reports/with-claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "member_id": member_id,
            "last_seen_zone": "Ghat 12",
            "selected_found_report_id": fr["id"],
            "claim_notes": "Green striped shirt matches our son",
        },
    )
    assert with_claim.status_code == 201
    assert with_claim.json()["claim"]["status"] == "PENDING"

    # Staff sees the CLAIMED candidate with explanation & pending claim
    staff_matches = client.get(
        "/api/v1/staff/matches",
        headers={"Authorization": f"Bearer {vol_tok}"},
    )
    assert staff_matches.status_code == 200
    assert any(
        m["found_report_id"] == fr["id"] and m["status"] == "CLAIMED"
        for m in staff_matches.json()
    )


def test_ai_identify_missing_reports_with_photo_and_description(
    client: TestClient, match_seed, monkeypatch: pytest.MonkeyPatch
) -> None:
    import base64
    import json
    from app.core.config import Settings, get_settings

    admin_tok = _staff_token(client, "madmin@sangam.org", "AdminPass123!")
    vol_tok = _staff_token(client, "mvol@sangam.org", "VolPass123!")

    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "event_id": str(match_seed["event"].id),
            "batch_code": "GEM1",
            "pack_count": 1,
            "pack_size": 1,
        },
    ).json()
    pack = batch["packs"][0]

    g_tok = _guardian_token(client, "+919855553333", "Ramesh Sharma")
    c = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "token": pack["tags"][0]["raw_token"],
            "activation_code": pack["activation_code"],
            "consent_accepted": True,
            "member": {
                "full_name": "Aarav Sharma",
                "approx_age": 7,
                "gender": "male",
                "relationship_to_guardian": "Son",
                "event_clothing": "Yellow t-shirt and blue shorts",
            },
        },
    ).json()

    mr = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "member_id": c["member"]["id"],
            "last_seen_zone": "Ghat 12",
            "clothing_desc": "Yellow t-shirt and blue shorts",
        },
    ).json()

    captured_calls: list[dict] = []

    class DummyGeminiResp:
        status_code = 200

        @staticmethod
        def json():
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "extracted_summary": "Young boy ~7 years wearing yellow shirt",
                                            "matches": [
                                                {
                                                    "missing_report_id": mr["id"],
                                                    "score": 94,
                                                    "confidence": "HIGH",
                                                    "reason": "Clothing and age match Aarav Sharma",
                                                    "matched_signals": ["clothing", "age", "zone"],
                                                    "conflicts": [],
                                                }
                                            ],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            }

    def fake_post(url: str, **kwargs):
        captured_calls.append({"url": url, "json": kwargs.get("json")})
        return DummyGeminiResp()

    monkeypatch.setattr("app.services.gemini_match_service.httpx.post", fake_post)

    ai_settings = Settings(
        ENVIRONMENT="test",
        OTP_PROVIDER="mock_dev",
        ALLOW_DEMO_OTP=True,
        GEMINI_API_KEY="TEST_GEMINI_KEY",
        GEMINI_MODEL="gemini-1.5-flash",
    )
    client.app.dependency_overrides[get_settings] = lambda: ai_settings  # type: ignore[attr-defined]
    try:
        tiny_img = base64.b64encode(b"fake-jpeg-bytes").decode()
        resp = client.post(
            "/api/v1/staff/matches/ai-identify",
            headers={"Authorization": f"Bearer {vol_tok}"},
            json={
                "description": "7 year old boy wearing yellow t-shirt near Ghat 12",
                "image_base64": f"data:image/jpeg;base64,{tiny_img}",
                "image_mime_type": "image/jpeg",
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["model_used"] == "gemini-1.5-flash"
        assert len(body["matches"]) == 1
        assert body["matches"][0]["missing_report_id"] == mr["id"]
        assert body["matches"][0]["guardian_name"] == "Ramesh Sharma"
        assert body["matches"][0]["guardian_phone"] == "+919855553333"
        assert len(captured_calls) == 1
        assert "inline_data" in captured_calls[0]["json"]["contents"][0]["parts"][0]
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def test_public_ai_description_search_and_face_embedding_scan(
    client: TestClient, match_seed, monkeypatch: pytest.MonkeyPatch
) -> None:
    import base64
    import io
    import json
    from PIL import Image
    from app.core.config import Settings, get_settings

    admin_tok = _staff_token(client, "madmin@sangam.org", "AdminPass123!")
    batch = client.post(
        "/api/v1/admin/qr-batches",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "event_id": str(match_seed["event"].id),
            "batch_code": "EMB1",
            "pack_count": 1,
            "pack_size": 1,
        },
    ).json()
    pack = batch["packs"][0]

    # Create a real synthetic JPEG portrait in memory
    img = Image.new("RGB", (64, 64), color=(240, 200, 50))
    for y in range(16, 48):
        for x in range(16, 48):
            img.putpixel((x, y), (40, 90, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    photo_b64 = f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"

    g_tok = _guardian_token(client, "+919855554444", "Sita Devi")
    c = client.post(
        "/api/v1/tags/claim",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "token": pack["tags"][0]["raw_token"],
            "activation_code": pack["activation_code"],
            "consent_accepted": True,
            "member": {
                "full_name": "Kiran Rao",
                "approx_age": 6,
                "gender": "male",
                "relationship_to_guardian": "Son",
                "event_clothing": "Yellow shirt and blue shorts",
                "photo_base64": photo_b64,
            },
        },
    )
    assert c.status_code == 201
    member_data = c.json()["member"]
    assert member_data["has_photo"] is True

    mr = client.post(
        "/api/v1/family/missing-reports",
        headers={"Authorization": f"Bearer {g_tok}"},
        json={
            "member_id": member_data["id"],
            "last_seen_zone": "Ghat 12",
            "clothing_desc": "Yellow shirt and blue shorts",
        },
    ).json()

    def fake_gemini_post(url: str, **kwargs):
        body_text = json.dumps(kwargs.get("json", {}))

        class Resp:
            status_code = 200

            @staticmethod
            def json():
                if "CANDIDATE member_id=" in body_text:
                    return {
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {
                                            "text": json.dumps(
                                                {
                                                    "extracted_summary": "Matches uploaded face photo.",
                                                    "matches": [
                                                        {
                                                            "member_id": member_data["id"],
                                                            "visual_score": 96,
                                                            "reason": "Strong face and clothing similarity.",
                                                        }
                                                    ],
                                                }
                                            )
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                return {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "extracted_summary": "Child ~6 yrs wearing yellow shirt near Ghat 12",
                                                "matches": [
                                                    {
                                                        "missing_report_id": mr["id"],
                                                        "score": 91,
                                                        "reason": "Age, yellow shirt clothing, and Ghat 12 match.",
                                                    }
                                                ],
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                }

        return Resp()

    monkeypatch.setattr("app.services.gemini_match_service.httpx.post", fake_gemini_post)
    ai_settings = Settings(
        ENVIRONMENT="test",
        OTP_PROVIDER="mock_dev",
        ALLOW_DEMO_OTP=True,
        GEMINI_API_KEY="TEST_KEY",
        GEMINI_MODEL="gemini-1.5-flash",
    )
    client.app.dependency_overrides[get_settings] = lambda: ai_settings  # type: ignore[attr-defined]
    try:
        client.cookies.clear()
        ai_desc = client.post(
            "/api/v1/public/missing/ai-search",
            json={
                "approx_age": 6,
                "clothing_desc": "Yellow shirt",
                "found_zone": "Ghat 12",
            },
        )
        assert ai_desc.status_code == 200
        assert len(ai_desc.json()["candidates"]) == 1
        assert ai_desc.json()["candidates"][0]["missing_report_id"] == mr["id"]
        # Privacy check: guardian phone never leaked to public finder
        assert "9855554444" not in ai_desc.text

        face_resp = client.post(
            "/api/v1/public/missing/face-scan",
            json={"image_base64": photo_b64, "found_zone": "Ghat 12"},
        )
        assert face_resp.status_code == 200
        face_cands = face_resp.json()["candidates"]
        assert len(face_cands) == 1
        assert face_cands[0]["member_id"] == member_data["id"]
        assert face_cands[0]["embedding_similarity"] >= 90
        assert face_cands[0]["score"] >= 90
        assert "9855554444" not in face_resp.text

        # Finder opens matched report and updates live location -> saves in DB and notifies consent parent
        loc_upd = client.post(
            f"/api/v1/public/missing/{mr['id']}/report-location",
            json={
                "lat": 17.0012,
                "lng": 81.7725,
                "location_label": "Near Kotilingala Ghat Entrance",
                "scanner_note": "Waiting safely near desk",
            },
        )
        assert loc_upd.status_code == 200
        assert loc_upd.json()["last_found_zone"] == "Near Kotilingala Ghat Entrance"
        assert loc_upd.json()["last_found_lat"] == pytest.approx(17.0012)

        # Guardian checks their notifications & active report and receives the location update
        notifs = client.get(
            "/api/v1/notifications",
            headers={"Authorization": f"Bearer {g_tok}"},
        )
        assert notifs.status_code == 200
        assert any(
            n["category"] == "MATCH_LOCATION_UPDATED"
            and n["body_params"].get("zone") == "Near Kotilingala Ghat Entrance"
            for n in notifs.json()["items"]
        )
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]
