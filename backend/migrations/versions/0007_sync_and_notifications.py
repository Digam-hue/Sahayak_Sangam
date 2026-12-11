"""Sync operations and durable notifications

Revision ID: 0007_sync_and_notifications
Revises: 0006_cases_verification_audit
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0007_sync_and_notifications"
down_revision: Union[str, None] = "0006_cases_verification_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sync_operations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_uuid", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("device_id", sa.String(length=128), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("helpdesk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_type", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("base_version", sa.Integer(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sync_state", sa.Enum("APPLIED", "CONFLICT", "REJECTED", name="sync_state_enum"), nullable=False),
        sa.Column("server_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("conflict_reason", sa.String(length=500), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["helpdesk_id"], ["helpdesks.id"], name=op.f("fk_sync_operations_helpdesk_id_helpdesks"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_sync_operations_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sync_operations")),
    )
    op.create_index(op.f("ix_sync_operations_helpdesk_id"), "sync_operations", ["helpdesk_id"], unique=False)
    op.create_index(op.f("ix_sync_operations_operation_id"), "sync_operations", ["operation_id"], unique=True)
    op.create_index(op.f("ix_sync_operations_sync_state"), "sync_operations", ["sync_state"], unique=False)
    op.create_index(op.f("ix_sync_operations_user_id"), "sync_operations", ["user_id"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("priority", sa.Enum("LOW", "NORMAL", "HIGH", "CRITICAL", name="notification_priority_enum"), nullable=False),
        sa.Column("title_key", sa.String(length=120), nullable=False),
        sa.Column("body_params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("case_ref", sa.String(length=32), nullable=True),
        sa.Column("entity_type", sa.String(length=64), nullable=True),
        sa.Column("entity_id", sa.String(length=128), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("channel", sa.Enum("IN_APP", "SMS", "EMAIL", name="notification_channel_enum"), nullable=False),
        sa.Column("delivery_status", sa.Enum("PENDING", "SENT", "FAILED", "MOCK_DELIVERED", name="delivery_status_enum"), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_notifications_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_notifications_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(op.f("ix_notifications_category"), "notifications", ["category"], unique=False)
    op.create_index(op.f("ix_notifications_created_at"), "notifications", ["created_at"], unique=False)
    op.create_index(op.f("ix_notifications_is_read"), "notifications", ["is_read"], unique=False)
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_notifications_user_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_is_read"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_created_at"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_category"), table_name="notifications")
    op.drop_table("notifications")
    op.drop_index(op.f("ix_sync_operations_user_id"), table_name="sync_operations")
    op.drop_index(op.f("ix_sync_operations_sync_state"), table_name="sync_operations")
    op.drop_index(op.f("ix_sync_operations_operation_id"), table_name="sync_operations")
    op.drop_index(op.f("ix_sync_operations_helpdesk_id"), table_name="sync_operations")
    op.drop_table("sync_operations")
    op.execute("DROP TYPE IF EXISTS delivery_status_enum")
    op.execute("DROP TYPE IF EXISTS notification_channel_enum")
    op.execute("DROP TYPE IF EXISTS notification_priority_enum")
    op.execute("DROP TYPE IF EXISTS sync_state_enum")
