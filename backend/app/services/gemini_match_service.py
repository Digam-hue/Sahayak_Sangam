import base64
import json
import re
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.logger import record_audit_log
from app.core.config import Settings
from app.core.errors import AppError
from app.matching.engine import MatchSubjectProfile, score_profiles
from app.models.auth import User
from app.models.family import Family, Member
from app.models.report import MissingReport, PublicDisclosure, ReportStatus
from app.schemas.matching import (
    AiMatchCandidateOut,
    AiMatchRequestIn,
    AiMatchResponseOut,
    PublicAiCandidateOut,
    PublicAiSearchIn,
    PublicAiSearchResponseOut,
    PublicFaceScanIn,
)
from app.services.embedding_service import compute_image_embedding, cosine_similarity, extract_base64_bytes
from app.services.report_service import serialize_missing_report

_DATA_URL_RE = re.compile(r"^data:([^;]+);base64,(.+)$", re.DOTALL)
_DEFAULT_FALLBACK_MODELS = (
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
)


def _extract_image_payload(raw_b64: str, default_mime: str | None) -> tuple[str, str]:
    cleaned = raw_b64.strip()
    mime = (default_mime or "image/jpeg").strip()
    m = _DATA_URL_RE.match(cleaned)
    if m:
        mime = m.group(1).strip() or mime
        cleaned = m.group(2).strip()
    # Validate base64 cleanly
    try:
        base64.b64decode(cleaned, validate=True)
    except Exception as exc:
        raise AppError("INVALID_IMAGE", "Uploaded image is not valid base64 data.", status_code=422) from exc
    return mime, cleaned


def _extract_json_block(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
    return {"extracted_summary": cleaned[:300], "matches": []}


def _call_gemini_generate_content(
    *,
    api_key: str,
    preferred_model: str,
    parts: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    candidates: list[str] = []
    for m in (preferred_model.strip(), *_DEFAULT_FALLBACK_MODELS):
        if m and m not in candidates:
            candidates.append(m)

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    last_error = "Gemini request failed"
    for model_name in candidates:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        try:
            resp = httpx.post(
                url,
                params={"key": api_key},
                json=payload,
                timeout=35.0,
            )
        except httpx.HTTPError as exc:
            last_error = f"Network error contacting Gemini ({model_name}): {exc}"
            continue

        if resp.status_code == 404 or (
            resp.status_code == 400 and "no longer available" in resp.text.lower()
        ):
            last_error = f"Model {model_name} unavailable ({resp.status_code})"
            continue

        if resp.status_code >= 400:
            try:
                err_msg = resp.json().get("error", {}).get("message") or resp.text[:250]
            except Exception:
                err_msg = resp.text[:250]
            raise AppError("GEMINI_API_ERROR", f"Gemini API error ({model_name}): {err_msg}", status_code=502)

        data = resp.json()
        try:
            text_out = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            text_out = "{}"
        return model_name, _extract_json_block(text_out)

    raise AppError("GEMINI_MODEL_UNAVAILABLE", last_error, status_code=502)


def ai_identify_missing_reports(
    db: Session,
    *,
    acting_user: User,
    payload: AiMatchRequestIn,
    settings: Settings,
) -> AiMatchResponseOut:
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        raise AppError(
            "GEMINI_UNCONFIGURED",
            "GEMINI_API_KEY is not configured on the server.",
            status_code=503,
        )

    has_query = any(
        [
            bool((payload.description or "").strip()),
            payload.approx_age is not None,
            bool((payload.gender or "").strip()),
            bool((payload.zone or "").strip()),
            bool((payload.image_base64 or "").strip()),
        ]
    )
    if not has_query:
        raise AppError(
            "MISSING_QUERY",
            "Provide a description, age/gender/zone, or upload a photo to identify a missing pilgrim.",
            status_code=422,
        )

    active_reports = db.execute(
        select(MissingReport)
        .where(MissingReport.status.notin_([ReportStatus.CLOSED, ReportStatus.REUNITED]))
        .order_by(MissingReport.created_at.desc())
        .limit(80)
    ).scalars().all()

    serialized_by_id = {}
    prompt_records = []
    for rep in active_reports:
        item = serialize_missing_report(db, rep)
        serialized_by_id[str(rep.id)] = item
        prompt_records.append(
            {
                "missing_report_id": str(rep.id),
                "report_ref": item.report_ref,
                "subject_name": item.subject_name,
                "approx_age": item.approx_age,
                "gender": item.gender,
                "preferred_lang": item.preferred_lang,
                "clothing_desc": item.clothing_desc,
                "identifying_desc": item.identifying_desc,
                "last_seen_zone": item.last_seen_zone,
                "last_found_zone": item.last_found_zone,
                "notes": item.notes,
                "status": item.status.value,
            }
        )

    query_summary = {
        "staff_description": (payload.description or "").strip() or None,
        "approx_age": payload.approx_age,
        "gender": (payload.gender or "").strip() or None,
        "zone_found": (payload.zone or "").strip() or None,
        "photo_attached": bool((payload.image_base64 or "").strip()),
    }

    prompt_text = (
        "You are assisting reunited-family desk staff at a large Indian pilgrimage gathering (Sangam Sahayak). "
        "Analyze the uploaded pilgrim/child photo (if provided) and/or staff text description, then compare against the list of ACTIVE missing reports from the database.\n"
        "Instructions:\n"
        "1. First summarize observed traits (approx age, gender, clothing color/type, distinctive marks, language/name hints) in `extracted_summary`.\n"
        "2. Rank the best matching records from `ACTIVE_MISSING_REPORTS` (up to `top_k`). Do NOT invent IDs.\n"
        "3. Score each candidate from 0 to 100 based on clothing, age similarity, gender, physical features, name, and zone.\n"
        "4. Mark `confidence` as HIGH (>=75), MEDIUM (45-74), or LOW (<45). List `matched_signals` and any `conflicts`.\n"
        "5. Respond strictly as JSON matching schema:\n"
        '{"extracted_summary": string, "matches": [{"missing_report_id": string, "score": int, "confidence": "HIGH"|"MEDIUM"|"LOW", "reason": string, "matched_signals": [string], "conflicts": [string]}]}\n\n'
        f"STAFF_QUERY: {json.dumps(query_summary, ensure_ascii=False)}\n"
        f"ACTIVE_MISSING_REPORTS: {json.dumps(prompt_records, ensure_ascii=False)}"
    )

    parts: list[dict[str, Any]] = []
    if (payload.image_base64 or "").strip():
        mime, clean_b64 = _extract_image_payload(payload.image_base64 or "", payload.image_mime_type)
        parts.append({"inline_data": {"mime_type": mime, "data": clean_b64}})
    parts.append({"text": prompt_text})

    model_used, parsed = _call_gemini_generate_content(
        api_key=api_key,
        preferred_model=settings.GEMINI_MODEL,
        parts=parts,
    )

    out_matches: list[AiMatchCandidateOut] = []
    seen_ids: set[str] = set()
    raw_matches = parsed.get("matches") if isinstance(parsed.get("matches"), list) else []

    for m in raw_matches:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("missing_report_id") or "").strip()
        if not mid or mid in seen_ids or mid not in serialized_by_id:
            continue
        seen_ids.add(mid)
        rep_out = serialized_by_id[mid]
        try:
            raw_score = int(round(float(m.get("score", 0))))
        except (TypeError, ValueError):
            raw_score = 0
        clamped_score = max(0, min(100, raw_score))
        conf = str(m.get("confidence") or ("HIGH" if clamped_score >= 75 else "MEDIUM" if clamped_score >= 45 else "LOW")).upper()
        signals = [str(s) for s in (m.get("matched_signals") or []) if s]
        conflicts = [str(c) for c in (m.get("conflicts") or []) if c]

        out_matches.append(
            AiMatchCandidateOut(
                missing_report_id=rep_out.id,
                report_ref=rep_out.report_ref,
                subject_name=rep_out.subject_name,
                approx_age=rep_out.approx_age,
                gender=rep_out.gender,
                preferred_lang=rep_out.preferred_lang,
                clothing_desc=rep_out.clothing_desc,
                identifying_desc=rep_out.identifying_desc,
                last_seen_zone=rep_out.last_seen_zone,
                last_found_zone=rep_out.last_found_zone,
                status=rep_out.status,
                qr_tag_ref=rep_out.qr_tag_ref,
                reg_id=rep_out.reg_id,
                guardian_name=rep_out.guardian_name,
                guardian_phone=rep_out.guardian_phone,
                score=clamped_score,
                confidence=conf,
                reason=str(m.get("reason") or "Visual / descriptive attributes compared."),
                matched_signals=signals,
                conflicts=conflicts,
            )
        )

    out_matches.sort(key=lambda x: x.score, reverse=True)
    out_matches = out_matches[: payload.top_k]

    extracted_summary = str(parsed.get("extracted_summary") or "").strip() or (
        "No active missing reports available in database."
        if not prompt_records
        else "Analyzed photo/description against active missing reports."
    )

    record_audit_log(
        db,
        actor=acting_user,
        action="AI_GEMINI_MATCH",
        entity_type="missing_report",
        entity_id="batch",
        metadata={
            "model_used": model_used,
            "photo_attached": bool((payload.image_base64 or "").strip()),
            "active_reports_checked": len(prompt_records),
            "matches_returned": len(out_matches),
        },
    )
    db.commit()

    return AiMatchResponseOut(
        model_used=model_used,
        extracted_summary=extracted_summary,
        total_active_reports=len(prompt_records),
        matches=out_matches,
    )


def _format_age_range(age: int | None) -> str | None:
    if age is None:
        return None
    low = max(0, age - 2)
    high = age + 2
    return f"{low}–{high} yrs"


def public_ai_search_missing(
    db: Session,
    *,
    payload: PublicAiSearchIn,
    settings: Settings,
) -> PublicAiSearchResponseOut:
    """
    Search active missing reports from PostgreSQL using Gemini AI with the finder's
    description (age, clothing/dress, last seen/found zone), returning privacy-safe summaries.
    """
    rows = db.execute(
        select(MissingReport, PublicDisclosure)
        .outerjoin(
            PublicDisclosure,
            (PublicDisclosure.missing_report_id == MissingReport.id)
            & (PublicDisclosure.is_active.is_(True)),
        )
        .where(MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]))
        .order_by(MissingReport.created_at.desc())
        .limit(80)
    ).all()

    if not rows:
        return PublicAiSearchResponseOut(
            model_used="none",
            extracted_summary="No active missing reports currently in the database.",
            candidates=[],
            neutral_guidance=(
                "No active missing reports match right now. Please share a sighting note and escort "
                "the person to the nearest helpdesk."
            ),
        )

    records_by_id: dict[str, tuple[MissingReport, PublicDisclosure | None]] = {}
    prompt_records = []
    for mr, disc in rows:
        records_by_id[str(mr.id)] = (mr, disc)
        prompt_records.append(
            {
                "missing_report_id": str(mr.id),
                "report_ref": mr.report_ref,
                "approx_age": mr.approx_age,
                "gender": mr.gender,
                "preferred_lang": mr.preferred_lang,
                "clothing_desc": mr.clothing_desc or (disc.redacted_summary if disc else None),
                "identifying_desc": mr.identifying_desc,
                "last_seen_zone": mr.last_seen_zone,
                "last_found_zone": mr.last_found_zone,
            }
        )

    api_key = settings.GEMINI_API_KEY.strip()
    candidates: list[PublicAiCandidateOut] = []
    model_used = "rule-fallback"
    extracted_summary = "Matched active missing cases against description."

    if api_key:
        finder_query = {
            "approx_age": payload.approx_age,
            "clothing_or_dress": (payload.clothing_desc or "").strip() or None,
            "last_seen_or_found_location": (payload.found_zone or "").strip() or None,
            "extra_description": (payload.description or "").strip() or None,
        }
        prompt = (
            "An unknown bystander found a lost person/child at a gathering and entered their age, "
            "dress/clothing, and location. Compare `FINDER_DESCRIPTION` against `ACTIVE_MISSING_CASES` "
            "from the database. Do NOT invent IDs.\n"
            "Return JSON strictly matching:\n"
            '{"extracted_summary": string, "matches": [{"missing_report_id": string, "score": int, "reason": string}]}\n'
            "Include only plausible matches with score >= 45 (up to 5).\n\n"
            f"FINDER_DESCRIPTION: {json.dumps(finder_query, ensure_ascii=False)}\n"
            f"ACTIVE_MISSING_CASES: {json.dumps(prompt_records, ensure_ascii=False)}"
        )
        try:
            model_used, parsed = _call_gemini_generate_content(
                api_key=api_key,
                preferred_model=settings.GEMINI_MODEL,
                parts=[{"text": prompt}],
            )
            extracted_summary = str(parsed.get("extracted_summary") or extracted_summary)
            seen: set[str] = set()
            for item in parsed.get("matches") or []:
                if not isinstance(item, dict):
                    continue
                mid = str(item.get("missing_report_id") or "").strip()
                if not mid or mid in seen or mid not in records_by_id:
                    continue
                seen.add(mid)
                mr, disc = records_by_id[mid]
                score_val = max(0, min(100, int(round(float(item.get("score", 0))))))
                if score_val < 40:
                    continue
                alias = (
                    (mr.subject_name or disc.public_alias)
                    if (disc and disc.display_name_approved)
                    else f"Active Missing Case · {mr.report_ref}"
                )
                candidates.append(
                    PublicAiCandidateOut(
                        missing_report_id=mr.id,
                        public_disclosure_id=disc.id if disc else None,
                        member_id=mr.member_id,
                        report_ref=mr.report_ref,
                        public_alias=alias,
                        approx_age_range=_format_age_range(mr.approx_age)
                        or (disc.approx_age_range if disc else None),
                        last_seen_zone=mr.last_seen_zone,
                        clothing_summary=mr.clothing_desc
                        or (disc.redacted_summary if disc else None),
                        has_active_missing_report=True,
                        score=score_val,
                        reason=str(item.get("reason") or "Matched description details."),
                    )
                )
        except AppError:
            candidates = []

    # Deterministic fallback if Gemini returned nothing or API key not set
    if not candidates and not api_key:
        query_prof = MatchSubjectProfile(
            approx_age=payload.approx_age,
            zone=payload.found_zone,
            clothing=" ".join(
                p for p in [payload.clothing_desc, payload.description] if p
            ).strip()
            or None,
        )
        for mr, disc in rows:
            target = MatchSubjectProfile(
                approx_age=mr.approx_age,
                gender=mr.gender,
                language=mr.preferred_lang,
                zone=mr.last_seen_zone,
                clothing=mr.clothing_desc or (disc.redacted_summary if disc else None),
            )
            res = score_profiles(target, query_prof, missing_is_earlier=False)
            if res.score >= 30:
                alias = (
                    (mr.subject_name or disc.public_alias)
                    if (disc and disc.display_name_approved)
                    else f"Active Missing Case · {mr.report_ref}"
                )
                candidates.append(
                    PublicAiCandidateOut(
                        missing_report_id=mr.id,
                        public_disclosure_id=disc.id if disc else None,
                        member_id=mr.member_id,
                        report_ref=mr.report_ref,
                        public_alias=alias,
                        approx_age_range=_format_age_range(mr.approx_age),
                        last_seen_zone=mr.last_seen_zone,
                        clothing_summary=mr.clothing_desc,
                        has_active_missing_report=True,
                        score=int(round(res.score)),
                        reason=f"Matched: {', '.join(res.matched_fields) or 'age/clothing/zone'}",
                    )
                )

    candidates.sort(key=lambda c: c.score, reverse=True)
    candidates = candidates[: payload.top_k]

    guidance = (
        "Possible matches from active missing cases. Share a sighting tip below and bring the person to a staffed helpdesk."
        if candidates
        else "No active missing case matched your description yet. Please submit a sighting note below and visit the nearest helpdesk."
    )
    return PublicAiSearchResponseOut(
        model_used=model_used,
        extracted_summary=extracted_summary,
        candidates=candidates,
        neutral_guidance=guidance,
    )


def public_face_scan_missing(
    db: Session,
    *,
    payload: PublicFaceScanIn,
    settings: Settings,
) -> PublicAiSearchResponseOut:
    """
    Convert the uploaded pilgrim face photo into a visual embedding vector, match against
    stored Member image embeddings in PostgreSQL via cosine similarity, and optionally
    refine visual comparison with Gemini Vision on top candidates.
    """
    _, query_embedding = compute_image_embedding(payload.image_base64)
    query_mime, query_clean_b64_bytes = extract_base64_bytes(payload.image_base64)
    import base64 as _b64

    query_b64_str = _b64.b64encode(query_clean_b64_bytes).decode("ascii")

    members = db.execute(
        select(Member, Family)
        .join(Family, Member.family_id == Family.id)
        .where(
            Member.deleted_at.is_(None),
            Member.photo_embedding.is_not(None),
        )
    ).all()

    if not members:
        return PublicAiSearchResponseOut(
            model_used="embedding-cosine",
            extracted_summary="No registered individuals currently have stored photo embeddings in the database.",
            candidates=[],
            neutral_guidance=(
                "No stored face embeddings available yet. Search by description or take the person to the nearest helpdesk."
            ),
        )

    # Map active missing reports & disclosures by member_id
    active_mrs = db.execute(
        select(MissingReport, PublicDisclosure)
        .outerjoin(
            PublicDisclosure,
            (PublicDisclosure.missing_report_id == MissingReport.id)
            & (PublicDisclosure.is_active.is_(True)),
        )
        .where(
            MissingReport.member_id.is_not(None),
            MissingReport.status.notin_([ReportStatus.REUNITED, ReportStatus.CLOSED]),
        )
    ).all()
    mr_by_member: dict[str, tuple[MissingReport, PublicDisclosure | None]] = {
        str(mr.member_id): (mr, disc) for mr, disc in active_mrs
    }

    scored_members: list[tuple[float, Member, Family, MissingReport | None, PublicDisclosure | None]] = []
    for member, fam in members:
        if not isinstance(member.photo_embedding, list):
            continue
        sim = cosine_similarity(query_embedding, member.photo_embedding)
        mr_pair = mr_by_member.get(str(member.id))
        mr = mr_pair[0] if mr_pair else None
        disc = mr_pair[1] if mr_pair else None
        scored_members.append((sim, member, fam, mr, disc))

    # Prioritize embedding similarity, slight tie-break toward active missing cases
    scored_members.sort(key=lambda row: (row[0], 1 if row[3] is not None else 0), reverse=True)
    top_pool = scored_members[:5]

    api_key = settings.GEMINI_API_KEY.strip()
    model_used = "embedding-cosine"
    extracted_summary = "Matched uploaded photo embedding against stored individual embeddings in PostgreSQL."
    gemini_scores: dict[str, tuple[int, str]] = {}

    # When Gemini API key is configured and stored photos exist, cross-verify visual face similarity
    if api_key and top_pool and any(row[1].photo_base64 for row in top_pool):
        parts: list[dict[str, Any]] = [
            {
                "text": (
                    "Compare the FIRST image (UPLOADED_FOUND_PHOTO) against each subsequent stored "
                    "database photo labeled by member_id. Score visual similarity (0-100) focusing on "
                    "facial appearance, approximate age, hair, and clothing. Do NOT invent member_ids.\n"
                    'Respond strictly as JSON: {"extracted_summary": string, "matches": [{"member_id": string, "visual_score": int, "reason": string}]}\n'
                    "UPLOADED_FOUND_PHOTO:"
                )
            },
            {"inline_data": {"mime_type": query_mime, "data": query_b64_str}},
        ]
        for sim, member, _, mr, _ in top_pool:
            if not member.photo_base64:
                continue
            c_mime, c_bytes = extract_base64_bytes(member.photo_base64)
            parts.append(
                {
                    "text": (
                        f"CANDIDATE member_id={member.id}, embedding_similarity={round(sim * 100)}%, "
                        f"age={member.approx_age}, clothing={member.event_clothing or 'unknown'}, "
                        f"active_missing={mr is not None}:"
                    )
                }
            )
            parts.append(
                {
                    "inline_data": {
                        "mime_type": c_mime,
                        "data": _b64.b64encode(c_bytes).decode("ascii"),
                    }
                }
            )
        try:
            model_used_name, parsed = _call_gemini_generate_content(
                api_key=api_key,
                preferred_model=settings.GEMINI_MODEL,
                parts=parts,
            )
            model_used = f"embedding+{model_used_name}"
            if parsed.get("extracted_summary"):
                extracted_summary = str(parsed["extracted_summary"])
            for g in parsed.get("matches") or []:
                if isinstance(g, dict) and g.get("member_id"):
                    v_score = max(0, min(100, int(round(float(g.get("visual_score", 0))))))
                    gemini_scores[str(g["member_id"])] = (
                        v_score,
                        str(g.get("reason") or "Visual comparison completed."),
                    )
        except AppError:
            pass

    candidates: list[PublicAiCandidateOut] = []
    for sim, member, _fam, mr, disc in top_pool:
        emb_pct = int(round(sim * 100))
        vis_tuple = gemini_scores.get(str(member.id))
        if vis_tuple is not None:
            vis_score, vis_reason = vis_tuple
            combined = int(round(0.45 * emb_pct + 0.55 * vis_score))
            reason = f"{vis_reason} (Embedding similarity: {emb_pct}%)"
        else:
            combined = emb_pct
            reason = f"Image embedding cosine similarity: {emb_pct}%"

        # Include strong embedding matches (>=72%) or strong Gemini visual matches (>=55%)
        if emb_pct < 72 and (vis_tuple is None or vis_tuple[0] < 55):
            continue

        if mr and disc and disc.display_name_approved:
            alias = mr.subject_name or disc.public_alias
        elif mr:
            alias = f"Active Missing Case · {mr.report_ref}"
        else:
            alias = "Registered Pilgrim Match (Helpdesk verification needed)"

        candidates.append(
            PublicAiCandidateOut(
                missing_report_id=mr.id if mr else None,
                public_disclosure_id=disc.id if disc else None,
                member_id=member.id,
                report_ref=mr.report_ref if mr else f"EMB-{str(member.id)[:6].upper()}",
                public_alias=alias,
                approx_age_range=_format_age_range(member.approx_age),
                last_seen_zone=mr.last_seen_zone if mr else (payload.found_zone or "Helpdesk verification required"),
                clothing_summary=(mr.clothing_desc if mr else None) or member.event_clothing,
                has_active_missing_report=mr is not None,
                embedding_similarity=emb_pct,
                score=combined,
                reason=reason,
            )
        )

    candidates.sort(key=lambda c: c.score, reverse=True)
    candidates = candidates[: payload.top_k]
    guidance = (
        "Face embedding match found! Share a sighting tip below and bring them to the nearest helpdesk for verification."
        if candidates
        else "No stored database face embedding matched this photo above threshold. Please search by description or visit a staffed helpdesk."
    )
    return PublicAiSearchResponseOut(
        model_used=model_used,
        extracted_summary=extracted_summary,
        candidates=candidates,
        neutral_guidance=guidance,
    )
