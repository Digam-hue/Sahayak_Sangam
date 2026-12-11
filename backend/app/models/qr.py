from datetime import datetime
import enum
import uuid

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PackStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    ISSUED = "ISSUED"
    EXHAUSTED = "EXHAUSTED"
    REVOKED = "REVOKED"


class TagStatus(str, enum.Enum):
    UNASSIGNED = "UNASSIGNED"
    ASSIGNED = "ASSIGNED"
    REVOKED = "REVOKED"
    LOST = "LOST"


class QrBatch(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "qr_batches"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    tag_count: Mapped[int] = mapped_column(Integer, nullable=False)
    pack_size: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    packs: Mapped[list["QrPack"]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class QrPack(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "qr_packs"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qr_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pack_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    activation_code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    issued_by_operator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    pack_status: Mapped[PackStatus] = mapped_column(
        Enum(PackStatus, name="pack_status_enum"), default=PackStatus.AVAILABLE, nullable=False
    )
    max_claims: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    batch: Mapped["QrBatch"] = relationship(back_populates="packs")
    tags: Mapped[list["QrTag"]] = relationship(back_populates="pack", cascade="all, delete-orphan")


class QrTag(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "qr_tags"
    __table_args__ = (
        Index("uq_qr_tag_event_printable_ref", "event_id", "printable_ref", unique=True),
        Index(
            "uq_qr_tag_active_member",
            "active_member_id",
            unique=True,
            postgresql_where=text("active_member_id IS NOT NULL"),
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qr_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pack_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qr_packs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    printable_ref: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[TagStatus] = mapped_column(
        Enum(TagStatus, name="tag_status_enum"), default=TagStatus.UNASSIGNED, nullable=False, index=True
    )
    active_member_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    pack: Mapped["QrPack"] = relationship(back_populates="tags")


class TagAssignmentHistory(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "tag_assignment_history"
    __table_args__ = (
        Index(
            "uq_active_tag_history",
            "qr_tag_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
        Index(
            "uq_active_member_history",
            "member_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
    )

    qr_tag_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("qr_tags.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True
    )
    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("families.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoke_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
