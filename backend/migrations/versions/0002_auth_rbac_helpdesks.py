"""Auth, sessions, OTP challenges, helpdesks, and staff assignments

Revision ID: 0002_auth_rbac_helpdesks
Revises: 0001_initial_foundation
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_auth_rbac_helpdesks"
down_revision: Union[str, None] = "0001_initial_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_type", sa.Enum("STAFF", "GUARDIAN", name="user_type_enum"), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone_e164", sa.String(length=20), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column(
            "role",
            sa.Enum(
                "PUBLIC",
                "GUARDIAN",
                "REG_OPERATOR",
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
                name="user_role_enum",
            ),
            nullable=False,
        ),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("preferred_lang", sa.String(length=8), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    op.create_index(op.f("ix_users_phone_e164"), "users", ["phone_e164"], unique=True)
    op.create_index(op.f("ix_users_role"), "users", ["role"], unique=False)

    op.create_table(
        "sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_jti", sa.String(length=128), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
        sa.Column("device_id", sa.String(length=128), nullable=True),
        sa.Column("ip_addr", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_sessions_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
    )
    op.create_index(op.f("ix_sessions_token_jti"), "sessions", ["token_jti"], unique=True)
    op.create_index(op.f("ix_sessions_user_id"), "sessions", ["user_id"], unique=False)

    op.create_table(
        "otp_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("phone_e164", sa.String(length=20), nullable=False),
        sa.Column("purpose", sa.Enum("LOGIN", "CO_GUARDIAN", name="otp_purpose_enum"), nullable=False),
        sa.Column("otp_hash", sa.String(length=128), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_otp_challenges")),
    )
    op.create_index(op.f("ix_otp_challenges_phone_e164"), "otp_challenges", ["phone_e164"], unique=False)

    op.create_table(
        "helpdesks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("zone", sa.String(length=120), nullable=False),
        sa.Column("location_desc", sa.String(length=500), nullable=False),
        sa.Column("public_contact", sa.String(length=64), nullable=True),
        sa.Column("operating_status", sa.Enum("OPEN", "BUSY", "CLOSED", name="helpdesk_status_enum"), nullable=False),
        sa.Column("is_public_listed", sa.Boolean(), nullable=False),
        sa.Column("manager_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_helpdesks_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["manager_user_id"], ["users.id"], name=op.f("fk_helpdesks_manager_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_helpdesks")),
    )
    op.create_index(op.f("ix_helpdesks_code"), "helpdesks", ["code"], unique=True)
    op.create_index(op.f("ix_helpdesks_event_id"), "helpdesks", ["event_id"], unique=False)
    op.create_index(op.f("ix_helpdesks_zone"), "helpdesks", ["zone"], unique=False)

    op.create_table(
        "staff_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("helpdesk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "assigned_role",
            postgresql.ENUM(
                "PUBLIC",
                "GUARDIAN",
                "REG_OPERATOR",
                "VOLUNTEER",
                "HELPDESK_MANAGER",
                "OFFICER",
                "SUPER_ADMIN",
                name="user_role_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_staff_assignments_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["helpdesk_id"], ["helpdesks.id"], name=op.f("fk_staff_assignments_helpdesk_id_helpdesks"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_staff_assignments_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_assignments")),
    )
    op.create_index(op.f("ix_staff_assignments_event_id"), "staff_assignments", ["event_id"], unique=False)
    op.create_index(op.f("ix_staff_assignments_helpdesk_id"), "staff_assignments", ["helpdesk_id"], unique=False)
    op.create_index(op.f("ix_staff_assignments_user_id"), "staff_assignments", ["user_id"], unique=False)
    op.create_index(
        "uq_active_staff_desk",
        "staff_assignments",
        ["user_id", "helpdesk_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    op.drop_index("uq_active_staff_desk", table_name="staff_assignments")
    op.drop_index(op.f("ix_staff_assignments_user_id"), table_name="staff_assignments")
    op.drop_index(op.f("ix_staff_assignments_helpdesk_id"), table_name="staff_assignments")
    op.drop_index(op.f("ix_staff_assignments_event_id"), table_name="staff_assignments")
    op.drop_table("staff_assignments")
    op.drop_index(op.f("ix_helpdesks_zone"), table_name="helpdesks")
    op.drop_index(op.f("ix_helpdesks_event_id"), table_name="helpdesks")
    op.drop_index(op.f("ix_helpdesks_code"), table_name="helpdesks")
    op.drop_table("helpdesks")
    op.drop_index(op.f("ix_otp_challenges_phone_e164"), table_name="otp_challenges")
    op.drop_table("otp_challenges")
    op.drop_index(op.f("ix_sessions_user_id"), table_name="sessions")
    op.drop_index(op.f("ix_sessions_token_jti"), table_name="sessions")
    op.drop_table("sessions")
    op.drop_index(op.f("ix_users_role"), table_name="users")
    op.drop_index(op.f("ix_users_phone_e164"), table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
    op.execute("DROP TYPE IF EXISTS helpdesk_status_enum")
    op.execute("DROP TYPE IF EXISTS otp_purpose_enum")
    op.execute("DROP TYPE IF EXISTS user_role_enum")
    op.execute("DROP TYPE IF EXISTS user_type_enum")
