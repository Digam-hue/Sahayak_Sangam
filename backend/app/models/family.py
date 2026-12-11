from datetime import datetime
import enum
import uuid

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class GuardianRole(str, enum.Enum):
    PRIMARY = "PRIMARY"
    CO_GUARDIAN = "CO_GUARDIAN"


class ConsentType(str, enum.Enum):
    REGISTRATION = "REGISTRATION"
    ASSISTED = "ASSISTED"
    PUBLIC_DISCLOSURE = "PUBLIC_DISCLOSURE"


class Family(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "families"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    family_ref: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    primary_phone_e164: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    preferred_lang: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    assisted_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    guardians: Mapped[list["FamilyGuardian"]] = relationship(
        back_populates="family", cascade="all, delete-orphan"
    )
    emergency_contacts: Mapped[list["EmergencyContact"]] = relationship(
        back_populates="family", cascade="all, delete-orphan"
    )
    members: Mapped[list["Member"]] = relationship(
        back_populates="family", cascade="all, delete-orphan"
    )


class FamilyGuardian(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "family_guardians"
    __table_args__ = (
        Index("uq_family_guardian_user", "family_id", "user_id", unique=True),
    )

    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("families.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    guardian_role: Mapped[GuardianRole] = mapped_column(
        Enum(GuardianRole, name="guardian_role_enum"), default=GuardianRole.PRIMARY, nullable=False
    )
    relationship_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_manage: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    family: Mapped["Family"] = relationship(back_populates="guardians")


class EmergencyContact(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "emergency_contacts"

    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("families.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone_e164: Mapped[str] = mapped_column(String(20), nullable=False)
    relationship_label: Mapped[str] = mapped_column(String(64), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    family: Mapped["Family"] = relationship(back_populates="emergency_contacts")


class Member(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "members"

    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("families.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    approx_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    age_band: Mapped[str | None] = mapped_column(String(32), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(32), nullable=True)
    preferred_lang: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    relationship_to_guardian: Mapped[str] = mapped_column(String(64), nullable=False)
    identifying_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    event_clothing: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_base64: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    medical_alert_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    family: Mapped["Family"] = relationship(back_populates="members")


class ConsentRecord(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "consent_records"

    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("families.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id", ondelete="SET NULL"), nullable=True
    )
    accepted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    consent_type: Mapped[ConsentType] = mapped_column(
        Enum(ConsentType, name="consent_type_enum"), nullable=False
    )
    consent_version: Mapped[str] = mapped_column(String(32), default="v1.0", nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="WEB", nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
