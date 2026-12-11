from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re
import unicodedata

from rapidfuzz import fuzz


@dataclass(frozen=True)
class MatchWeights:
    clothing_physical: float = 0.35
    name: float = 0.20
    age: float = 0.15
    location: float = 0.15
    time: float = 0.10
    language: float = 0.05


@dataclass
class MatchSubjectProfile:
    name: str | None = None
    approx_age: int | None = None
    gender: str | None = None
    language: str | None = None
    zone: str | None = None
    event_time: datetime | None = None
    clothing: str | None = None
    identifying_desc: str | None = None
    member_id: str | None = None


@dataclass
class MatchScoreResult:
    score: float
    evidence_coverage: float
    matched_fields: list[str] = field(default_factory=list)
    conflicting_fields: list[str] = field(default_factory=list)
    explanation: dict = field(default_factory=dict)


# Lightweight Devanagari (Hindi) and Telugu phonetic Romanization table
# Preserves original text in DB while enabling cross-script fuzzy matching.
_INDIC_TO_LATIN: dict[str, str] = {
    # Devanagari vowels & consonants
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
    "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "्": "", "ं": "n",
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    # Telugu vowels & consonants
    "అ": "a", "ఆ": "aa", "ఇ": "i", "ఈ": "ee", "ఉ": "u", "ఊ": "oo", "ఎ": "e", "ఏ": "e", "ఐ": "ai", "ఒ": "o", "ఓ": "o", "ఔ": "au",
    "ా": "a", "ి": "i", "ీ": "ee", "ు": "u", "ూ": "oo", "ె": "e", "ే": "e", "ై": "ai", "ొ": "o", "ో": "o", "ౌ": "au", "్": "", "ం": "m",
    "క": "k", "ఖ": "kh", "గ": "g", "ఘ": "gh", "చ": "ch", "ఛ": "chh", "జ": "j", "ఝ": "jh",
    "ట": "t", "ఠ": "th", "డ": "d", "ఢ": "dh", "ణ": "n",
    "త": "t", "థ": "th", "ద": "d", "ధ": "dh", "న": "n",
    "ప": "p", "ఫ": "ph", "బ": "b", "భ": "bh", "మ": "m",
    "య": "y", "ర": "r", "ల": "l", "వ": "v", "శ": "sh", "ష": "sh", "స": "s", "హ": "h", "ళ": "l",
}


def normalize_multilingual_text(text: str | None) -> str:
    if not text:
        return ""
    norm = unicodedata.normalize("NFKC", text).strip().lower()
    out_chars: list[str] = []
    for ch in norm:
        if ch in _INDIC_TO_LATIN:
            out_chars.append(_INDIC_TO_LATIN[ch])
        elif ch.isalnum() or ch.isspace():
            out_chars.append(ch)
        else:
            out_chars.append(" ")
    return re.sub(r"\s+", " ", "".join(out_chars)).strip()


def _normalize_gender(g: str | None) -> str | None:
    if not g:
        return None
    val = g.strip().lower()
    if val in ("m", "male", "boy", "man"):
        return "male"
    if val in ("f", "female", "girl", "woman"):
        return "female"
    return val


def score_profiles(
    left: MatchSubjectProfile,
    right: MatchSubjectProfile,
    *,
    weights: MatchWeights = MatchWeights(),
    missing_is_earlier: bool = True,
) -> MatchScoreResult:
    matched_fields: list[str] = []
    conflicting_fields: list[str] = []
    field_scores: dict[str, float] = {}
    notes: list[str] = []

    # Strong QR / confirmed member signal
    if left.member_id and right.member_id and left.member_id == right.member_id:
        matched_fields.append("qr_tag_signal")
        notes.append("Direct QR wristband / registered member association (requires officer verification).")

    comparable_weight = 0.0
    weighted_sum = 0.0

    # 1. Clothing & physical description (35%)
    desc_left = normalize_multilingual_text(
        " ".join(p for p in [left.clothing, left.identifying_desc] if p)
    )
    desc_right = normalize_multilingual_text(
        " ".join(p for p in [right.clothing, right.identifying_desc] if p)
    )
    if desc_left and desc_right:
        comparable_weight += weights.clothing_physical
        token_score = fuzz.token_set_ratio(desc_left, desc_right)
        partial_score = fuzz.partial_ratio(desc_left, desc_right)
        desc_sim = (0.65 * token_score + 0.35 * partial_score) / 100.0
        weighted_sum += weights.clothing_physical * desc_sim
        field_scores["clothing_physical"] = round(desc_sim * 100, 1)
        if desc_sim >= 0.55:
            matched_fields.append("clothing_physical")
            notes.append(f"Clothing/physical description similarity ({field_scores['clothing_physical']}%).")

    # 2. Name (20%)
    name_left = normalize_multilingual_text(left.name)
    name_right = normalize_multilingual_text(right.name)
    if name_left and name_right:
        comparable_weight += weights.name
        name_sim = fuzz.WRatio(name_left, name_right) / 100.0
        weighted_sum += weights.name * name_sim
        field_scores["name"] = round(name_sim * 100, 1)
        if name_sim >= 0.70:
            matched_fields.append("name")
            notes.append(f"Name similarity ({field_scores['name']}%).")
        elif name_sim < 0.35:
            conflicting_fields.append("name_mismatch")
            notes.append("Reported names differ significantly.")

    # 3. Age (15%)
    if left.approx_age is not None and right.approx_age is not None:
        comparable_weight += weights.age
        diff = abs(left.approx_age - right.approx_age)
        if diff <= 1:
            age_sim = 1.0
        elif diff <= 3:
            age_sim = 0.85
        elif diff <= 6:
            age_sim = 0.55
        elif diff <= 10:
            age_sim = 0.20
        else:
            age_sim = 0.0
            conflicting_fields.append("age_mismatch")
            notes.append(f"Age discrepancy of {diff} years requires manual review.")
        weighted_sum += weights.age * age_sim
        field_scores["age"] = round(age_sim * 100, 1)
        if age_sim >= 0.55:
            matched_fields.append("age")

    # 4. Location / Zone (15%)
    zone_left = normalize_multilingual_text(left.zone)
    zone_right = normalize_multilingual_text(right.zone)
    if zone_left and zone_right:
        comparable_weight += weights.location
        zone_sim = fuzz.token_set_ratio(zone_left, zone_right) / 100.0
        weighted_sum += weights.location * zone_sim
        field_scores["location"] = round(zone_sim * 100, 1)
        if zone_sim >= 0.65:
            matched_fields.append("location")

    # 5. Time plausibility (10%)
    if left.event_time is not None and right.event_time is not None:
        comparable_weight += weights.time
        if missing_is_earlier:
            # left = missing time, right = found time
            delta_hours = (right.event_time - left.event_time).total_seconds() / 3600.0
        else:
            delta_hours = abs((right.event_time - left.event_time).total_seconds()) / 3600.0

        if missing_is_earlier and delta_hours < -24.0:
            time_sim = 0.0
            conflicting_fields.append("time_order_conflict")
            notes.append("Found timestamp is >24h earlier than reported missing timestamp.")
        elif -1.0 <= delta_hours <= 6.0:
            time_sim = 1.0
            matched_fields.append("time")
        elif -6.0 <= delta_hours <= 48.0:
            time_sim = 0.7
            matched_fields.append("time")
        else:
            time_sim = 0.3
        weighted_sum += weights.time * time_sim
        field_scores["time"] = round(time_sim * 100, 1)

    # 6. Language (5%)
    if left.language and right.language:
        comparable_weight += weights.language
        lang_sim = 1.0 if left.language.lower() == right.language.lower() else 0.0
        weighted_sum += weights.language * lang_sim
        field_scores["language"] = round(lang_sim * 100, 1)
        if lang_sim == 1.0:
            matched_fields.append("language")

    # Explicit gender conflict check (soft manual-review guard)
    g_left = _normalize_gender(left.gender)
    g_right = _normalize_gender(right.gender)
    if g_left and g_right and g_left != g_right:
        conflicting_fields.append("gender_mismatch")
        notes.append("Recorded gender differs; flagged for manual officer review.")

    if comparable_weight == 0:
        raw_score = 0.0
        evidence_coverage = 0.0
    else:
        raw_score = (weighted_sum / comparable_weight) * 100.0
        evidence_coverage = min(1.0, comparable_weight)

    # Penalize sparse evidence so 1 matching trivial field cannot look like a strong match
    coverage_factor = 0.45 + 0.55 * evidence_coverage
    final_score = raw_score * coverage_factor

    if "qr_tag_signal" in matched_fields:
        final_score = max(final_score, 98.0)

    if conflicting_fields and "qr_tag_signal" not in matched_fields:
        final_score = min(final_score, 40.0)

    return MatchScoreResult(
        score=round(min(100.0, max(0.0, final_score)), 2),
        evidence_coverage=round(evidence_coverage, 3),
        matched_fields=matched_fields,
        conflicting_fields=conflicting_fields,
        explanation={
            "field_scores": field_scores,
            "notes": notes,
            "requires_manual_review": bool(conflicting_fields),
            "disclaimer": "Heuristic similarity score only; officer identity verification is mandatory.",
        },
    )
