from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest

from app.matching.engine import MatchSubjectProfile, score_profiles
from app.security.rate_limit import rate_limiter


@pytest.fixture(autouse=True)
def reset_lim():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def test_security_headers_and_no_store_cache_control(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"

    otp_req = client.post(
        "/api/v1/auth/guardian/otp/request",
        json={"phone": "+919800009999", "preferred_lang": "en"},
    )
    assert otp_req.status_code == 200
    assert "no-store" in otp_req.headers.get("Cache-Control", "")


def test_public_search_rate_limit_prevents_scraping(client: TestClient) -> None:
    for _ in range(30):
        resp = client.post("/api/v1/public/missing/search", json={"approx_age": 7})
        assert resp.status_code == 200

    blocked = client.post("/api/v1/public/missing/search", json={"approx_age": 7})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"


def test_synthetic_matching_benchmark_recall_and_false_positives() -> None:
    now = datetime.now(timezone.utc)
    # 6 synthetic ground-truth missing cases paired against a pool of 8 found candidates (6 true + 2 distractors)
    missing_cases = [
        ("m1", MatchSubjectProfile(name="Aarav", approx_age=7, gender="male", language="hi", zone="Ghat 12", event_time=now - timedelta(hours=1), clothing="Yellow t-shirt blue shorts")),
        ("m2", MatchSubjectProfile(name="Lakshmi", approx_age=68, gender="female", language="te", zone="Main Entrance", event_time=now - timedelta(hours=2), clothing="Green cotton saree white shawl")),
        ("m3", MatchSubjectProfile(name="Rohan", approx_age=5, gender="male", language="en", zone="Medical Camp", event_time=now - timedelta(minutes=45), clothing="Red hoodie denim jeans")),
        ("m4", MatchSubjectProfile(name="Ananya", approx_age=9, gender="female", language="te", zone="Ghat 12", event_time=now - timedelta(hours=1), clothing="Pink salwar kameez")),
        ("m5", MatchSubjectProfile(name="Kiran", approx_age=11, gender="male", language="hi", zone="Main Entrance", event_time=now - timedelta(hours=3), clothing="Orange kurta black sandals")),
        ("m6", MatchSubjectProfile(name="Sita", approx_age=72, gender="female", language="hi", zone="Ghat 4", event_time=now - timedelta(hours=2), clothing="Maroon saree spectacles")),
    ]
    found_pool = [
        ("m1", MatchSubjectProfile(name="आरव", approx_age=7, gender="male", language="hi", zone="Ghat 12 steps", event_time=now, clothing="Bright yellow tshirt blue shorts")),
        ("m2", MatchSubjectProfile(name="లక్ష్మి", approx_age=67, gender="female", language="te", zone="Main Entrance", event_time=now, clothing="Green saree with white shawl")),
        ("m3", MatchSubjectProfile(name="Rohan", approx_age=6, gender="male", language="en", zone="Medical Camp", event_time=now, clothing="Red hoodie and jeans")),
        ("m4", MatchSubjectProfile(name="అనన్య", approx_age=9, gender="female", language="te", zone="Ghat 12", event_time=now, clothing="Pink salwar")),
        ("m5", MatchSubjectProfile(name="Kiran", approx_age=10, gender="male", language="hi", zone="Main Entrance", event_time=now, clothing="Orange kurta sandals")),
        ("m6", MatchSubjectProfile(name="Sita Devi", approx_age=70, gender="female", language="hi", zone="Ghat 4", event_time=now, clothing="Maroon saree wearing glasses")),
        ("neg1", MatchSubjectProfile(name="Vikram", approx_age=35, gender="male", language="en", zone="Parking", event_time=now, clothing="Black suit")),
        ("neg2", MatchSubjectProfile(name="Meena", approx_age=4, gender="female", language="te", zone="Bridge", event_time=now, clothing="Silver frock")),
    ]

    top1_hits = 0
    top3_hits = 0
    false_high_positives = 0

    for true_id, m_prof in missing_cases:
        ranked = sorted(
            ((fid, score_profiles(m_prof, f_prof, missing_is_earlier=True)) for fid, f_prof in found_pool),
            key=lambda x: x[1].score,
            reverse=True,
        )
        if ranked[0][0] == true_id:
            top1_hits += 1
        if any(fid == true_id for fid, _ in ranked[:3]):
            top3_hits += 1
        for fid, res in ranked:
            if fid != true_id and fid.startswith("neg") and res.score >= 60.0:
                false_high_positives += 1

    assert top1_hits == 6
    assert top3_hits == 6
    assert false_high_positives == 0
