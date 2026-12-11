"""Reunification cases, verification records, case notes/events/assignments, and audit logs

Revision ID: 0006_cases_verification_audit
Revises: 0005_matching_candidates_claims
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006_cases_verification_audit"
down_revision: Union[str, None] = "0005_matching_candidates_claims"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "reunification_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_ref", sa.String(length=32), nullable=False),
        sa.Column("missing_report_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("found_report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("origin_helpdesk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("current_helpdesk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assigned_officer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum("VERIFICATION_PENDING", "APPROVED", "REUNITED", "CLOSED", "CANCELLED", name="case_status_enum"),
            nullable=False,
        ),
        sa.Column("is_escalated", sa.Boolean(), nullable=False),
        sa.Column("escalation_reason", sa.String(length=500), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assigned_officer_id"], ["users.id"], name=op.f("fk_reunification_cases_assigned_officer_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["current_helpdesk_id"], ["helpdesks.id"], name=op.f("fk_reunification_cases_current_helpdesk_id_helpdesks"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_reunification_cases_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["found_report_id"], ["found_reports.id"], name=op.f("fk_reunification_cases_found_report_id_found_reports"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["member_id"], ["members.id"], name=op.f("fk_reunification_cases_member_id_members"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["missing_report_id"], ["missing_reports.id"], name=op.f("fk_reunification_cases_missing_report_id_missing_reports"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["origin_helpdesk_id"], ["helpdesks.id"], name=op.f("fk_reunification_cases_origin_helpdesk_id_helpdesks"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reunification_cases")),
    )
    op.create_index(op.f("ix_reunification_cases_assigned_officer_id"), "reunification_cases", ["assigned_officer_id"], unique=False)
    op.create_index(op.f("ix_reunification_cases_case_ref"), "reunification_cases", ["case_ref"], unique=True)
    op.create_index(op.f("ix_reunification_cases_current_helpdesk_id"), "reunification_cases", ["current_helpdesk_id"], unique=False)
    op.create_index(op.f("ix_reunification_cases_event_id"), "reunification_cases", ["event_id"], unique=False)
    op.create_index(op.f("ix_reunification_cases_found_report_id"), "reunification_cases", ["found_report_id"], unique=False)
    op.create_index(op.f("ix_reunification_cases_is_escalated"), "reunification_cases", ["is_escalated"], unique=False)
    op.create_index(op.f("ix_reunification_cases_missing_report_id"), "reunification_cases", ["missing_report_id"], unique=False)
    op.create_index(op.f("ix_reunification_cases_status"), "reunification_cases", ["status"], unique=False)
    op.create_index(
        "uq_active_case_missing_report",
        "reunification_cases",
        ["missing_report_id"],
        unique=True,
        postgresql_where=sa.text("missing_report_id IS NOT NULL AND status != 'CANCELLED'"),
    )
    op.create_index(
        "uq_active_case_found_report",
        "reunification_cases",
        ["found_report_id"],
        unique=True,
        postgresql_where=sa.text("status != 'CANCELLED'"),
    )

    op.create_table(
        "verification_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("verifying_officer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("helpdesk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("verification_method", sa.String(length=120), nullable=False),
        sa.Column("evidence_summary", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Enum("APPROVED", "REJECTED", "MORE_INFO", name="verification_outcome_enum"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("handover_recipient_name", sa.String(length=200), nullable=True),
        sa.Column("handover_recipient_rel", sa.String(length=64), nullable=True),
        sa.Column("handover_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["reunification_cases.id"], name=op.f("fk_verification_records_case_id_reunification_cases"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["helpdesk_id"], ["helpdesks.id"], name=op.f("fk_verification_records_helpdesk_id_helpdesks"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verifying_officer_id"], ["users.id"], name=op.f("fk_verification_records_verifying_officer_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verification_records")),
    )
    op.create_index(op.f("ix_verification_records_case_id"), "verification_records", ["case_id"], unique=False)

    op.create_table(
        "case_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("helpdesk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note_text", sa.Text(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["author_user_id"], ["users.id"], name=op.f("fk_case_notes_author_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["case_id"], ["reunification_cases.id"], name=op.f("fk_case_notes_case_id_reunification_cases"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["helpdesk_id"], ["helpdesks.id"], name=op.f("fk_case_notes_helpdesk_id_helpdesks"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_notes")),
    )
    op.create_index(op.f("ix_case_notes_case_id"), "case_notes", ["case_id"], unique=False)

    op.create_table(
        "case_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("from_state", sa.String(length=64), nullable=True),
        sa.Column("to_state", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name=op.f("fk_case_events_actor_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["case_id"], ["reunification_cases.id"], name=op.f("fk_case_events_case_id_reunification_cases"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_events")),
    )
    op.create_index(op.f("ix_case_events_case_id"), "case_events", ["case_id"], unique=False)

    op.create_table(
        "case_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_helpdesk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("to_helpdesk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assigned_officer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assigned_by_user_id"], ["users.id"], name=op.f("fk_case_assignments_assigned_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["assigned_officer_id"], ["users.id"], name=op.f("fk_case_assignments_assigned_officer_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["reunification_cases.id"], name=op.f("fk_case_assignments_case_id_reunification_cases"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["from_helpdesk_id"], ["helpdesks.id"], name=op.f("fk_case_assignments_from_helpdesk_id_helpdesks"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["to_helpdesk_id"], ["helpdesks.id"], name=op.f("fk_case_assignments_to_helpdesk_id_helpdesks"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_assignments")),
    )
    op.create_index(op.f("ix_case_assignments_case_id"), "case_assignments", ["case_id"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(length=64), nullable=False),
        sa.Column("helpdesk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("ip_hash", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name=op.f("fk_audit_logs_actor_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["helpdesk_id"], ["helpdesks.id"], name=op.f("fk_audit_logs_helpdesk_id_helpdesks"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(op.f("ix_audit_logs_action"), "audit_logs", ["action"], unique=False)
    op.create_index(op.f("ix_audit_logs_actor_user_id"), "audit_logs", ["actor_user_id"], unique=False)
    op.create_index(op.f("ix_audit_logs_created_at"), "audit_logs", ["created_at"], unique=False)
    op.create_index(op.f("ix_audit_logs_entity_id"), "audit_logs", ["entity_id"], unique=False)
    op.create_index(op.f("ix_audit_logs_entity_type"), "audit_logs", ["entity_type"], unique=False)
    op.create_index(op.f("ix_audit_logs_helpdesk_id"), "audit_logs", ["helpdesk_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_audit_logs_helpdesk_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_entity_type"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_entity_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_created_at"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_actor_user_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_action"), table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index(op.f("ix_case_assignments_case_id"), table_name="case_assignments")
    op.drop_table("case_assignments")
    op.drop_index(op.f("ix_case_events_case_id"), table_name="case_events")
    op.drop_table("case_events")
    op.drop_index(op.f("ix_case_notes_case_id"), table_name="case_notes")
    op.drop_table("case_notes")
    op.drop_index(op.f("ix_verification_records_case_id"), table_name="verification_records")
    op.drop_table("verification_records")
    op.drop_index("uq_active_case_found_report", table_name="reunification_cases")
    op.drop_index("uq_active_case_missing_report", table_name="reunification_cases")
    op.drop_index(op.f("ix_reunification_cases_status"), table_name="reunification_cases")
    op.drop_index(op.f("ix_reunification_cases_missing_report_id"), table_name="reunification_cases")
    op.drop_index(op.f("ix_reunification_cases_is_escalated"), table_name="reunification_cases")
    op.drop_index(op.f("ix_reunification_cases_found_report_id"), table_name="reunification_cases")
    op.drop_index(op.f("ix_reunification_cases_event_id"), table_name="reunification_cases")
    op.drop_index(op.f("ix_reunification_cases_current_helpdesk_id"), table_name="reunification_cases")
    op.drop_index(op.f("ix_reunification_cases_case_ref"), table_name="reunification_cases")
    op.drop_index(op.f("ix_reunification_cases_assigned_officer_id"), table_name="reunification_cases")
    op.drop_table("reunification_cases")
    op.execute("DROP TYPE IF EXISTS verification_outcome_enum")
    op.execute("DROP TYPE IF EXISTS case_status_enum")
