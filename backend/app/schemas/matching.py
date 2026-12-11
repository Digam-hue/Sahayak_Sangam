from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.matching import CandidateStatus, ClaimStatus
from app.models.report import CustodyStatus, IdentityStatus, ReportStatus


class PublicSearchIn(BaseModel):
    approx_age: int | None = Field(default=None, ge=0, le=120)
    gender: str | None = Field(default=None, max_length=32)
    language: str | None = Field(default=None, max_length=8)
    found_zone: str | None = Field(default=None, max_length=120)
    clothing_desc: str | None = Field(default=None, max_length=500)
    identifying_desc: str | None = Field(default=None, max_length=500)
    observed_name: str | None = Field(default=None, max_length=200)
    top_k: int = Field(default=5, ge=1, le=10)


class PublicAlertCandidateOut(BaseModel):
    public_disclosure_id: uuid.UUID
    public_alias: str
    display_name: str | None = None
    approx_age_range: str | None = None
    last_seen_zone: str
    redacted_summary: str
    score: float
    evidence_coverage: float
    matched_fields: list[str]
    explanation: dict


class PublicSearchResponse(BaseModel):
    candidates: list[PublicAlertCandidateOut]
    neutral_guidance: str


class FamilyPreviewMatchesIn(BaseModel):
    member_id: uuid.UUID
    last_seen_zone: str = Field(..., min_length=2, max_length=120)
    last_seen_at: datetime | None = None
    clothing_desc: str | None = Field(default=None, max_length=1000)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)


class FamilyFoundCandidateSummary(BaseModel):
    found_report_id: uuid.UUID
    report_ref: str
    found_zone: str
    found_at: datetime
    helpdesk_name: str
    approx_age: int | None = None
    clothing_summary: str | None = None
    score: float
    evidence_coverage: float
    matched_fields: list[str]
    conflicting_fields: list[str]
    explanation: dict


class FamilyMissingReportWithClaimIn(BaseModel):
    member_id: uuid.UUID
    last_seen_zone: str = Field(..., min_length=2, max_length=120)
    last_seen_at: datetime | None = None
    clothing_desc: str | None = Field(default=None, max_length=1000)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=1500)
    selected_found_report_id: uuid.UUID | None = None
    claim_notes: str | None = Field(default=None, max_length=500)
    client_request_id: str | None = Field(default=None, max_length=128)


class MatchClaimCreateIn(BaseModel):
    missing_report_id: uuid.UUID
    found_report_id: uuid.UUID
    claim_notes: str | None = Field(default=None, max_length=500)


class MatchClaimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    match_candidate_id: uuid.UUID | None = None
    missing_report_id: uuid.UUID
    found_report_id: uuid.UUID
    claim_notes: str | None = None
    status: ClaimStatus
    review_reason: str | None = None
    created_at: datetime


class StaffMatchCandidateOut(BaseModel):
    id: uuid.UUID
    missing_report_id: uuid.UUID
    missing_report_ref: str
    missing_subject_name: str | None = None
    missing_zone: str
    missing_status: ReportStatus
    found_report_id: uuid.UUID
    found_report_ref: str
    found_observed_name: str | None = None
    found_zone: str
    found_status: ReportStatus
    found_identity_status: IdentityStatus
    found_custody_status: CustodyStatus
    score: float
    evidence_coverage: float
    matched_fields: list[str]
    conflicting_fields: list[str]
    explanation: dict
    status: CandidateStatus
    claims: list[MatchClaimOut] = Field(default_factory=list)


class StaffRegistrationSearchIn(BaseModel):
    event_id: uuid.UUID | None = None
    query_name: str | None = Field(default=None, max_length=200)
    approx_age: int | None = Field(default=None, ge=0, le=120)
    gender: str | None = Field(default=None, max_length=32)
    language: str | None = Field(default=None, max_length=8)
    clothing_desc: str | None = Field(default=None, max_length=500)
    identifying_desc: str | None = Field(default=None, max_length=500)
    top_k: int = Field(default=10, ge=1, le=25)


class StaffRegistrationCandidateOut(BaseModel):
    member_id: uuid.UUID
    family_id: uuid.UUID
    family_ref: str
    full_name: str
    approx_age: int | None = None
    gender: str | None = None
    preferred_lang: str
    event_clothing: str | None = None
    active_tag_ref: str | None = None
    score: float
    evidence_coverage: float
    matched_fields: list[str]
    conflicting_fields: list[str]
    explanation: dict


class AiMatchRequestIn(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    approx_age: int | None = Field(default=None, ge=0, le=120)
    gender: str | None = Field(default=None, max_length=32)
    zone: str | None = Field(default=None, max_length=120)
    image_base64: str | None = Field(default=None, max_length=6_000_000)
    image_mime_type: str | None = Field(default="image/jpeg", max_length=64)
    top_k: int = Field(default=10, ge=1, le=25)


class AiMatchCandidateOut(BaseModel):
    missing_report_id: uuid.UUID
    report_ref: str
    subject_name: str | None = None
    approx_age: int | None = None
    gender: str | None = None
    preferred_lang: str
    clothing_desc: str | None = None
    identifying_desc: str | None = None
    last_seen_zone: str
    last_found_zone: str | None = None
    status: ReportStatus
    qr_tag_ref: str | None = None
    reg_id: str | None = None
    guardian_name: str | None = None
    guardian_phone: str | None = None
    score: int
    confidence: str
    reason: str
    matched_signals: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)


class AiMatchResponseOut(BaseModel):
    model_used: str
    extracted_summary: str
    total_active_reports: int
    matches: list[AiMatchCandidateOut] = Field(default_factory=list)


class PublicAiSearchIn(BaseModel):
    approx_age: int | None = Field(default=None, ge=0, le=120)
    clothing_desc: str | None = Field(default=None, max_length=500)
    found_zone: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)


class PublicFaceScanIn(BaseModel):
    image_base64: str = Field(..., min_length=16, max_length=6_000_000)
    image_mime_type: str | None = Field(default="image/jpeg", max_length=64)
    found_zone: str | None = Field(default=None, max_length=120)
    approx_age: int | None = Field(default=None, ge=0, le=120)
    top_k: int = Field(default=5, ge=1, le=10)


class PublicAiCandidateOut(BaseModel):
    missing_report_id: uuid.UUID | None = None
    public_disclosure_id: uuid.UUID | None = None
    member_id: uuid.UUID | None = None
    report_ref: str
    public_alias: str
    approx_age_range: str | None = None
    last_seen_zone: str
    clothing_summary: str | None = None
    has_active_missing_report: bool = True
    embedding_similarity: int | None = None
    score: int
    reason: str


class PublicAiSearchResponseOut(BaseModel):
    model_used: str
    extracted_summary: str
    candidates: list[PublicAiCandidateOut] = Field(default_factory=list)
    neutral_guidance: str
