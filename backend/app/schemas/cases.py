from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.case import CaseStatus, VerificationOutcome


class MatchReviewIn(BaseModel):
    decision: str = Field(..., pattern="^(ACCEPT|REJECT)$")
    reason: str | None = Field(default=None, max_length=500)
    helpdesk_id: uuid.UUID | None = None


class CaseCreateFromFoundIn(BaseModel):
    found_report_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=1000)


class CaseVerifyIn(BaseModel):
    verification_method: str = Field(..., min_length=3, max_length=120)
    evidence_summary: str = Field(..., min_length=5, max_length=1500)
    outcome: VerificationOutcome
    helpdesk_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=1500)


class CaseHandoverIn(BaseModel):
    handover_recipient_name: str = Field(..., min_length=2, max_length=200)
    handover_recipient_rel: str = Field(..., min_length=2, max_length=64)
    notes: str | None = Field(default=None, max_length=1500)
    close_case: bool = True


class CaseUnlinkIn(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class CaseEscalateIn(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class CaseAssignIn(BaseModel):
    to_helpdesk_id: uuid.UUID
    assigned_officer_id: uuid.UUID | None = None
    reason: str | None = Field(default=None, max_length=500)


class CaseNoteCreateIn(BaseModel):
    note_text: str = Field(..., min_length=2, max_length=2000)
    is_internal: bool = True


class VerificationRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    verifying_officer_id: uuid.UUID
    helpdesk_id: uuid.UUID
    verification_method: str
    evidence_summary: str
    outcome: VerificationOutcome
    notes: str | None = None
    verified_at: datetime
    handover_recipient_name: str | None = None
    handover_recipient_rel: str | None = None
    handover_at: datetime | None = None


class CaseNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    author_user_id: uuid.UUID
    helpdesk_id: uuid.UUID | None = None
    note_text: str
    is_internal: bool
    created_at: datetime


class CaseEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    actor_user_id: uuid.UUID
    event_type: str
    from_state: str | None = None
    to_state: str | None = None
    reason: str | None = None
    event_metadata: dict[str, Any]
    created_at: datetime


class ReunificationCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_id: uuid.UUID
    case_ref: str
    missing_report_id: uuid.UUID | None = None
    found_report_id: uuid.UUID
    member_id: uuid.UUID | None = None
    origin_helpdesk_id: uuid.UUID
    current_helpdesk_id: uuid.UUID
    assigned_officer_id: uuid.UUID | None = None
    status: CaseStatus
    is_escalated: bool
    escalation_reason: str | None = None
    version: int
    closed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    missing_report_ref: str | None = None
    found_report_ref: str | None = None
    subject_name: str | None = None
    reg_id: str | None = None
    qr_tag_ref: str | None = None
    guardian_name: str | None = None
    guardian_phone: str | None = None
    last_seen_zone: str | None = None
    last_found_zone: str | None = None
    last_found_lat: float | None = None
    last_found_lng: float | None = None
    last_found_at: datetime | None = None
    current_helpdesk_name: str | None = None
    current_helpdesk_zone: str | None = None


class ReunificationCaseDetailOut(ReunificationCaseOut):
    found_report_ref: str
    verifications: list[VerificationRecordOut] = Field(default_factory=list)
    notes: list[CaseNoteOut] = Field(default_factory=list)
    events: list[CaseEventOut] = Field(default_factory=list)


class FamilyCaseSummaryOut(BaseModel):
    id: uuid.UUID
    case_ref: str
    missing_report_id: uuid.UUID
    status: CaseStatus
    is_escalated: bool
    current_helpdesk_name: str
    current_helpdesk_zone: str
    updated_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_role: str
    helpdesk_id: uuid.UUID | None = None
    action: str
    entity_type: str
    entity_id: str
    audit_metadata: dict[str, Any]
    created_at: datetime
