from datetime import datetime
import enum
import uuid

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class UserRole(str, enum.Enum):
    PUBLIC = "PUBLIC"
    GUARDIAN = "GUARDIAN"
    REG_OPERATOR = "REG_OPERATOR"
    VOLUNTEER = "VOLUNTEER"
    HELPDESK_MANAGER = "HELPDESK_MANAGER"
    OFFICER = "OFFICER"
    SUPER_ADMIN = "SUPER_ADMIN"


class UserType(str, enum.Enum):
    STAFF = "STAFF"
    GUARDIAN = "GUARDIAN"


class HelpdeskStatus(str, enum.Enum):
    OPEN = "OPEN"
    BUSY = "BUSY"
    CLOSED = "CLOSED"


class OtpPurpose(str, enum.Enum):
    LOGIN = "LOGIN"
    CO_GUARDIAN = "CO_GUARDIAN"


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"

    user_type: Mapped[UserType] = mapped_column(
        Enum(UserType, name="user_type_enum"), nullable=False
    )
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    phone_e164: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role_enum"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    preferred_lang: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sessions: Mapped[list["SessionRecord"]] = relationship(back_populates="user")
    staff_assignments: Mapped[list["StaffAssignment"]] = relationship(
        back_populates="user", foreign_keys="StaffAssignment.user_id"
    )


class SessionRecord(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_jti: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    device_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ip_addr: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped["User"] = relationship(back_populates="sessions")


class OtpChallenge(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "otp_challenges"

    phone_e164: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    purpose: Mapped[OtpPurpose] = mapped_column(
        Enum(OtpPurpose, name="otp_purpose_enum"), default=OtpPurpose.LOGIN, nullable=False
    )
    otp_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Helpdesk(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "helpdesks"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    zone: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    location_desc: Mapped[str] = mapped_column(String(500), nullable=False)
    public_contact: Mapped[str | None] = mapped_column(String(64), nullable=True)
    operating_status: Mapped[HelpdeskStatus] = mapped_column(
        Enum(HelpdeskStatus, name="helpdesk_status_enum"),
        default=HelpdeskStatus.OPEN,
        nullable=False,
    )
    is_public_listed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    manager_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class StaffAssignment(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "staff_assignments"
    __table_args__ = (
        Index(
            "uq_active_staff_desk",
            "user_id",
            "helpdesk_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    helpdesk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("helpdesks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role_enum", create_type=False), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped["User"] = relationship(back_populates="staff_assignments", foreign_keys=[user_id])
    helpdesk: Mapped["Helpdesk"] = relationship()
