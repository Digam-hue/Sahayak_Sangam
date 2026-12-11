from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.family import GuardianRole
from app.models.qr import PackStatus, TagStatus


class QrBatchCreateIn(BaseModel):
    event_id: uuid.UUID
    batch_code: str = Field(..., min_length=2, max_length=64)
    pack_count: int = Field(..., ge=1, le=200)
    pack_size: int = Field(default=4, ge=1, le=12)
    base_url: str = Field(default="http://localhost:5173")


class GeneratedTagOut(BaseModel):
    id: uuid.UUID
    printable_ref: str
    raw_token: str
    qr_url: str
    status: TagStatus


class GeneratedPackOut(BaseModel):
    id: uuid.UUID
    pack_code: str
    activation_code: str
    max_claims: int
    pack_status: PackStatus
    tags: list[GeneratedTagOut]


class QrBatchGeneratedOut(BaseModel):
    id: uuid.UUID
    event_id: uuid.UUID
    batch_code: str
    tag_count: int
    pack_size: int
    created_at: datetime
    packs: list[GeneratedPackOut]


class QrBatchSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    batch_code: str
    tag_count: int
    pack_size: int
    created_at: datetime


class QrTagSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    printable_ref: str
    status: TagStatus
    active_member_id: uuid.UUID | None = None


class QrPackSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pack_code: str
    pack_status: PackStatus
    max_claims: int
    issued_by_operator_id: uuid.UUID | None = None
    tags: list[QrTagSummaryOut] = Field(default_factory=list)


class MemberCreatePayload(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=200)
    approx_age: int | None = Field(default=None, ge=0, le=120)
    age_band: str | None = Field(default=None, max_length=32)
    gender: str | None = Field(default=None, max_length=32)
    preferred_lang: str = Field(default="en", pattern="^(en|te|hi)$")
    relationship_to_guardian: str = Field(..., min_length=1, max_length=64)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    event_clothing: str | None = Field(default=None, max_length=500)
    photo_base64: str | None = Field(default=None, max_length=6_000_000)
    medical_alert_flag: bool = False


class MemberUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    approx_age: int | None = Field(default=None, ge=0, le=120)
    age_band: str | None = Field(default=None, max_length=32)
    gender: str | None = Field(default=None, max_length=32)
    preferred_lang: str | None = Field(default=None, pattern="^(en|te|hi)$")
    relationship_to_guardian: str | None = Field(default=None, min_length=1, max_length=64)
    identifying_desc: str | None = Field(default=None, max_length=1000)
    event_clothing: str | None = Field(default=None, max_length=500)
    photo_base64: str | None = Field(default=None, max_length=6_000_000)
    medical_alert_flag: bool | None = None


class EmergencyContactIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    phone: str = Field(..., min_length=8, max_length=20)
    relationship_label: str = Field(..., min_length=1, max_length=64)
    priority: int = Field(default=1, ge=1, le=5)
    notes: str | None = Field(default=None, max_length=255)


class EmergencyContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    phone_e164: str
    relationship_label: str
    priority: int
    notes: str | None = None


class TagClaimIn(BaseModel):
    token: str | None = Field(default=None, max_length=256)
    printable_ref: str | None = Field(default=None, max_length=64)
    activation_code: str | None = Field(default=None, max_length=64)
    family_id: uuid.UUID | None = None
    event_id: uuid.UUID | None = None
    preferred_lang: str = Field(default="en", pattern="^(en|te|hi)$")
    consent_accepted: bool
    member: MemberCreatePayload
    emergency_contact: EmergencyContactIn | None = None


class AssistedRegistrationIn(BaseModel):
    guardian_phone: str = Field(..., min_length=8, max_length=20)
    guardian_name: str = Field(..., min_length=1, max_length=200)
    preferred_lang: str = Field(default="en", pattern="^(en|te|hi)$")
    token: str | None = Field(default=None, max_length=256)
    printable_ref: str | None = Field(default=None, max_length=64)
    family_id: uuid.UUID | None = None
    consent_accepted: bool
    member: MemberCreatePayload
    emergency_contact: EmergencyContactIn | None = None


class TagReplaceIn(BaseModel):
    member_id: uuid.UUID
    new_token: str | None = Field(default=None, max_length=256)
    new_printable_ref: str | None = Field(default=None, max_length=64)
    activation_code: str | None = Field(default=None, max_length=64)
    reason: str = Field(default="Damaged or lost wristband", max_length=255)


class TagReportLostIn(BaseModel):
    tag_id: uuid.UUID | None = None
    member_id: uuid.UUID | None = None
    reason: str = Field(default="Reported lost by guardian/staff", max_length=255)


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    family_id: uuid.UUID
    full_name: str
    approx_age: int | None = None
    age_band: str | None = None
    gender: str | None = None
    preferred_lang: str
    relationship_to_guardian: str
    identifying_desc: str | None = None
    event_clothing: str | None = None
    has_photo: bool = False
    photo_base64: str | None = None
    medical_alert_flag: bool
    version: int
    active_tag_id: uuid.UUID | None = None
    active_tag_ref: str | None = None
    active_tag_status: TagStatus | None = None


class FamilyGuardianOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    phone_e164: str | None = None
    guardian_role: GuardianRole
    relationship_label: str | None = None
    is_verified: bool
    can_manage: bool


class FamilyOut(BaseModel):
    id: uuid.UUID
    event_id: uuid.UUID
    family_ref: str
    primary_phone_e164: str
    preferred_lang: str
    version: int
    members: list[MemberOut]
    emergency_contacts: list[EmergencyContactOut]
    guardians: list[FamilyGuardianOut]


class FamilyUpdateIn(BaseModel):
    preferred_lang: str | None = Field(default=None, pattern="^(en|te|hi)$")


class CoGuardianAddIn(BaseModel):
    phone: str = Field(..., min_length=8, max_length=20)
    full_name: str = Field(..., min_length=1, max_length=200)
    relationship_label: str = Field(..., min_length=1, max_length=64)
    can_manage: bool = True


class TagClaimOut(BaseModel):
    family: FamilyOut
    member: MemberOut
    tag_ref: str
    pack_code: str


class PublicTagScanOut(BaseModel):
    viewer_scope: Literal["UNAVAILABLE", "UNASSIGNED", "PUBLIC", "OWN_FAMILY", "STAFF"]
    tag_status: TagStatus | None = None
    printable_ref: str | None = None
    pack_code: str | None = None
    reg_id: str | None = None
    pilgrim_status: Literal["MISSED", "SAFE"] | None = None
    pilgrim_name: str | None = None
    guardian_name: str | None = None
    guardian_phone: str | None = None
    guidance_message: str
    approved_missing_summary: dict | None = None
    active_missing_report: dict | None = None
    member: MemberOut | None = None
    family_ref: str | None = None
    emergency_contacts: list[EmergencyContactOut] = Field(default_factory=list)


class MissedPilgrimDetailsOut(BaseModel):
    printable_ref: str
    reg_id: str
    report_ref: str
    status: str
    full_name: str
    approx_age: int | None = None
    preferred_lang: str
    clothing_desc: str | None = None
    identifying_desc: str | None = None
    last_seen_zone: str
    last_seen_at: datetime
    notes: str | None = None
    last_found_zone: str | None = None
    last_found_lat: float | None = None
    last_found_lng: float | None = None
    last_found_at: datetime | None = None
    guardian_name: str | None = None
    guardian_phone: str | None = None
    emergency_contacts: list[EmergencyContactOut] = Field(default_factory=list)


class TagScanLocationIn(BaseModel):
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    location_label: str | None = Field(default=None, max_length=255)
    scanner_note: str | None = Field(default=None, max_length=500)


class TagScanLocationOut(BaseModel):
    report_ref: str
    status: str
    last_found_zone: str
    last_found_lat: float | None = None
    last_found_lng: float | None = None
    last_found_at: datetime


class TagReportMissingIn(BaseModel):
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    location_label: str | None = Field(default=None, max_length=255)
    clothing_desc: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=1500)
