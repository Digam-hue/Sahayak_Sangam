from datetime import datetime
import enum
import uuid

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CandidateStatus(str, enum.Enum):
    SUGGESTED = "SUGGESTED"
    CLAIMED = "CLAIMED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class ClaimStatus(str, enum.Enum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class MatchCandidate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "match_candidates"
    __table_args__ = (
        Index(
            "uq_match_candidate_pair",
            "missing_report_id",
            "found_report_id",
            unique=True,
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    missing_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("missing_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    found_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("found_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    evidence_coverage: Mapped[float] = mapped_column(Float, nullable=False)
    matched_fields: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    conflicting_fields: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    explanation: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[CandidateStatus] = mapped_column(
        Enum(CandidateStatus, name="candidate_status_enum"),
        default=CandidateStatus.SUGGESTED,
        nullable=False,
        index=True,
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)


class MatchClaim(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "match_claims"

    match_candidate_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("match_candidates.id", ondelete="SET NULL"), nullable=True
    )
    missing_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("missing_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    found_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("found_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claimed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    claim_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ClaimStatus] = mapped_column(
        Enum(ClaimStatus, name="claim_status_enum"),
        default=ClaimStatus.PENDING,
        nullable=False,
        index=True,
    )
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    review_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
