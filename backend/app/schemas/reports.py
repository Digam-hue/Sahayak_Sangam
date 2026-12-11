from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.report import (
    CustodyStatus,
    IdentityStatus,
    ReportPriority,
    ReportStatus,
    TipTriageStatus,
)


class FamilyMissingReportCreateIn(BaseModel):
    member_id: uuid.UUID
    last_seen_zone: str = Field(..., min_length=2, max_length=120)
    last_seen_at: datetime | None = None
    clothing_desc: str | None = Field(default=None, max_length=1000)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=1500)
    priority: ReportPriority = ReportPriority.HIGH
    client_request_id: str | None = Field(default=None, max_length=128)


class FamilyMissingReportUpdateIn(BaseModel):
    last_seen_zone: str | None = Field(default=None, min_length=2, max_length=120)
    last_seen_at: datetime | None = None
    clothing_desc: str | None = Field(default=None, max_length=1000)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=1500)


class StaffMissingReportCreateIn(BaseModel):
    event_id: uuid.UUID
    member_id: uuid.UUID | None = None
    origin_helpdesk_id: uuid.UUID | None = None
    assigned_helpdesk_id: uuid.UUID | None = None
    subject_name: str | None = Field(default=None, max_length=200)
    approx_age: int | None = Field(default=None, ge=0, le=120)
    gender: str | None = Field(default=None, max_length=32)
    preferred_lang: str = Field(default="en", pattern="^(en|te|hi)$")
    last_seen_zone: str = Field(..., min_length=2, max_length=120)
    last_seen_at: datetime | None = None
    clothing_desc: str | None = Field(default=None, max_length=1000)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=1500)
    priority: ReportPriority = ReportPriority.HIGH
    client_request_id: str | None = Field(default=None, max_length=128)


class MissingReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    report_ref: str
    member_id: uuid.UUID | None = None
    family_id: uuid.UUID | None = None
    origin_helpdesk_id: uuid.UUID | None = None
    assigned_helpdesk_id: uuid.UUID | None = None
    subject_name: str | None = None
    approx_age: int | None = None
    gender: str | None = None
    preferred_lang: str
    last_seen_zone: str
    last_seen_at: datetime
    last_found_zone: str | None = None
    last_found_lat: float | None = None
    last_found_lng: float | None = None
    last_found_at: datetime | None = None
    clothing_desc: str | None = None
    identifying_desc: str | None = None
    notes: str | None = None
    status: ReportStatus
    is_escalated: bool
    priority: ReportPriority
    version: int
    has_active_disclosure: bool = False
    reg_id: str | None = None
    qr_tag_ref: str | None = None
    guardian_name: str | None = None
    guardian_phone: str | None = None
    emergency_contacts: list[dict[str, str]] = Field(default_factory=list)
    linked_case_id: uuid.UUID | None = None
    linked_case_ref: str | None = None
    linked_case_status: str | None = None
    created_at: datetime
    updated_at: datetime


class FoundReportCreateIn(BaseModel):
    event_id: uuid.UUID
    receiving_helpdesk_id: uuid.UUID
    qr_token_or_ref: str | None = Field(default=None, max_length=256)
    observed_name: str | None = Field(default=None, max_length=200)
    approx_age: int | None = Field(default=None, ge=0, le=120)
    gender: str | None = Field(default=None, max_length=32)
    spoken_lang: str = Field(default="en", pattern="^(en|te|hi)$")
    found_zone: str = Field(..., min_length=2, max_length=120)
    found_at: datetime | None = None
    clothing_desc: str | None = Field(default=None, max_length=1000)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    custody_status: CustodyStatus = CustodyStatus.AT_HELPDESK
    notes: str | None = Field(default=None, max_length=1500)
    client_request_id: str | None = Field(default=None, max_length=128)


class FoundReportUpdateIn(BaseModel):
    observed_name: str | None = Field(default=None, max_length=200)
    approx_age: int | None = Field(default=None, ge=0, le=120)
    clothing_desc: str | None = Field(default=None, max_length=1000)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    custody_status: CustodyStatus | None = None
    notes: str | None = Field(default=None, max_length=1500)
    expected_version: int | None = None


class FoundReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    report_ref: str
    receiving_helpdesk_id: uuid.UUID
    current_helpdesk_id: uuid.UUID
    confirmed_member_id: uuid.UUID | None = None
    scanned_qr_tag_id: uuid.UUID | None = None
    identity_status: IdentityStatus
    observed_name: str | None = None
    approx_age: int | None = None
    gender: str | None = None
    spoken_lang: str
    found_zone: str
    found_at: datetime
    clothing_desc: str | None = None
    identifying_desc: str | None = None
    custody_status: CustodyStatus
    notes: str | None = None
    status: ReportStatus
    is_escalated: bool
    version: int
    created_at: datetime
    updated_at: datetime


class PublicDisclosureCreateIn(BaseModel):
    display_name_approved: bool = False
    redacted_summary: str | None = Field(default=None, max_length=500)
    approx_age_range: str | None = Field(default=None, max_length=32)


class PublicDisclosureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    missing_report_id: uuid.UUID
    public_alias: str
    display_name_approved: bool
    redacted_summary: str
    last_seen_zone: str
    approx_age_range: str | None = None
    is_active: bool
    approved_at: datetime


class PublicFoundTipCreateIn(BaseModel):
    event_id: uuid.UUID | None = None
    qr_token: str | None = Field(default=None, max_length=256)
    public_disclosure_id: uuid.UUID | None = None
    missing_report_id: uuid.UUID | None = None
    observed_zone: str = Field(..., min_length=2, max_length=120)
    observed_at: datetime | None = None
    description: str = Field(..., min_length=5, max_length=1500)
    finder_contact_optional: str | None = Field(default=None, max_length=120)
    safe_location_note: str | None = Field(default=None, max_length=255)


class PublicFoundTipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    tip_ref: str
    observed_zone: str
    observed_at: datetime
    description: str
    safe_location_note: str | None = None
    triage_status: TipTriageStatus
    converted_found_report_id: uuid.UUID | None = None
    created_at: datetime


class StaffTipTriageIn(BaseModel):
    action: str = Field(..., pattern="^(REVIEWED|DISMISSED|CONVERT)$")
    helpdesk_id: uuid.UUID | None = None
    custody_status: CustodyStatus = CustodyStatus.AT_HELPDESK
    notes: str | None = Field(default=None, max_length=1000)


class StaffMissingLocationUpdateIn(BaseModel):
    helpdesk_id: uuid.UUID | None = None
    location_label: str | None = Field(default=None, max_length=255)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    notes: str | None = Field(default=None, max_length=1000)


class StaffMissingCaseCloseIn(BaseModel):
    verification_mode: Literal["PARENT_QR", "PARENT_DETAILS"] = "PARENT_DETAILS"
    parent_qr_token: str | None = Field(default=None, max_length=256)
    parent_name: str | None = Field(default=None, max_length=200)
    parent_phone: str | None = Field(default=None, max_length=32)
    recipient_name: str | None = Field(default=None, max_length=200)
    recipient_rel: str = Field(default="Parent / Guardian", min_length=2, max_length=64)
    helpdesk_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=1500)
