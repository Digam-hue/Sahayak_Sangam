from datetime import datetime
import enum
import uuid

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ReportStatus(str, enum.Enum):
    OPEN = "OPEN"
    SEARCHING = "SEARCHING"
    POTENTIAL_MATCH = "POTENTIAL_MATCH"
    LINKED = "LINKED"
    VERIFICATION_PENDING = "VERIFICATION_PENDING"
    REUNITED = "REUNITED"
    CLOSED = "CLOSED"


class IdentityStatus(str, enum.Enum):
    UNKNOWN = "UNKNOWN"
    PARTIAL = "PARTIAL"
    LINKED = "LINKED"
    VERIFIED = "VERIFIED"


class CustodyStatus(str, enum.Enum):
    AT_HELPDESK = "AT_HELPDESK"
    MEDICAL_CARE = "MEDICAL_CARE"
    POLICE_CUSTODY = "POLICE_CUSTODY"
    RELEASED = "RELEASED"


class ReportPriority(str, enum.Enum):
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


class TipTriageStatus(str, enum.Enum):
    NEW = "NEW"
    REVIEWED = "REVIEWED"
    CONVERTED = "CONVERTED"
    DISMISSED = "DISMISSED"


class MissingReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "missing_reports"
    __table_args__ = (
        Index(
            "uq_active_missing_report_member",
            "member_id",
            unique=True,
            postgresql_where=text(
                "member_id IS NOT NULL AND status NOT IN ('REUNITED', 'CLOSED')"
            ),
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_ref: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id", ondelete="SET NULL"), nullable=True, index=True
    )
    family_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("families.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reported_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    origin_helpdesk_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("helpdesks.id", ondelete="SET NULL"), nullable=True
    )
    assigned_helpdesk_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("helpdesks.id", ondelete="SET NULL"), nullable=True, index=True
    )

    subject_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    approx_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(32), nullable=True)
    preferred_lang: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    last_seen_zone: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_found_zone: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_found_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_found_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_found_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clothing_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    identifying_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[ReportStatus] = mapped_column(
        Enum(ReportStatus, name="report_status_enum"),
        default=ReportStatus.OPEN,
        nullable=False,
        index=True,
    )
    is_escalated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    priority: Mapped[ReportPriority] = mapped_column(
        Enum(ReportPriority, name="report_priority_enum"),
        default=ReportPriority.HIGH,
        nullable=False,
    )
    client_request_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class FoundReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "found_reports"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_ref: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    receiving_helpdesk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("helpdesks.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    current_helpdesk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("helpdesks.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    confirmed_member_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id", ondelete="SET NULL"), nullable=True, index=True
    )
    scanned_qr_tag_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qr_tags.id", ondelete="SET NULL"), nullable=True
    )

    identity_status: Mapped[IdentityStatus] = mapped_column(
        Enum(IdentityStatus, name="identity_status_enum"),
        default=IdentityStatus.UNKNOWN,
        nullable=False,
    )
    observed_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    approx_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(32), nullable=True)
    spoken_lang: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    found_zone: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    found_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    clothing_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    identifying_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    custody_status: Mapped[CustodyStatus] = mapped_column(
        Enum(CustodyStatus, name="custody_status_enum"),
        default=CustodyStatus.AT_HELPDESK,
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[ReportStatus] = mapped_column(
        Enum(ReportStatus, name="report_status_enum", create_type=False),
        default=ReportStatus.OPEN,
        nullable=False,
        index=True,
    )
    is_escalated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    client_request_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class PublicDisclosure(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "public_disclosures"

    missing_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("missing_reports.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    approved_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    public_alias: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    redacted_summary: Mapped[str] = mapped_column(Text, nullable=False)
    last_seen_zone: Mapped[str] = mapped_column(String(120), nullable=False)
    approx_age_range: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PublicFoundTip(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "public_found_tips"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    qr_tag_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qr_tags.id", ondelete="SET NULL"), nullable=True
    )
    public_disclosure_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("public_disclosures.id", ondelete="SET NULL"), nullable=True
    )
    missing_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("missing_reports.id", ondelete="SET NULL"), nullable=True
    )
    tip_ref: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    observed_zone: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    finder_contact_optional: Mapped[str | None] = mapped_column(String(120), nullable=True)
    safe_location_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    triage_status: Mapped[TipTriageStatus] = mapped_column(
        Enum(TipTriageStatus, name="tip_triage_status_enum"),
        default=TipTriageStatus.NEW,
        nullable=False,
        index=True,
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    converted_found_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("found_reports.id", ondelete="SET NULL"), nullable=True
    )
    ip_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
