"""Missing reports, found reports, public disclosures, and public found tips

Revision ID: 0004_reports_tips_disclosures
Revises: 0003_qr_and_families
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_reports_tips_disclosures"
down_revision: Union[str, None] = "0003_qr_and_families"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "missing_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("report_ref", sa.String(length=32), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reported_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("origin_helpdesk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_helpdesk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("subject_name", sa.String(length=200), nullable=True),
        sa.Column("approx_age", sa.Integer(), nullable=True),
        sa.Column("gender", sa.String(length=32), nullable=True),
        sa.Column("preferred_lang", sa.String(length=8), nullable=False),
        sa.Column("last_seen_zone", sa.String(length=120), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("clothing_desc", sa.Text(), nullable=True),
        sa.Column("identifying_desc", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "OPEN",
                "SEARCHING",
                "POTENTIAL_MATCH",
                "LINKED",
                "VERIFICATION_PENDING",
                "REUNITED",
                "CLOSED",
                name="report_status_enum",
            ),
            nullable=False,
        ),
        sa.Column("is_escalated", sa.Boolean(), nullable=False),
        sa.Column(
            "priority",
            sa.Enum("NORMAL", "HIGH", "URGENT", name="report_priority_enum"),
            nullable=False,
        ),
        sa.Column("client_request_id", sa.String(length=128), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assigned_helpdesk_id"], ["helpdesks.id"], name=op.f("fk_missing_reports_assigned_helpdesk_id_helpdesks"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_missing_reports_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_missing_reports_family_id_families"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["member_id"], ["members.id"], name=op.f("fk_missing_reports_member_id_members"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["origin_helpdesk_id"], ["helpdesks.id"], name=op.f("fk_missing_reports_origin_helpdesk_id_helpdesks"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reported_by_user_id"], ["users.id"], name=op.f("fk_missing_reports_reported_by_user_id_users"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_missing_reports")),
        sa.UniqueConstraint("client_request_id", name=op.f("uq_missing_reports_client_request_id")),
    )
    op.create_index(op.f("ix_missing_reports_assigned_helpdesk_id"), "missing_reports", ["assigned_helpdesk_id"], unique=False)
    op.create_index(op.f("ix_missing_reports_event_id"), "missing_reports", ["event_id"], unique=False)
    op.create_index(op.f("ix_missing_reports_family_id"), "missing_reports", ["family_id"], unique=False)
    op.create_index(op.f("ix_missing_reports_last_seen_zone"), "missing_reports", ["last_seen_zone"], unique=False)
    op.create_index(op.f("ix_missing_reports_member_id"), "missing_reports", ["member_id"], unique=False)
    op.create_index(op.f("ix_missing_reports_report_ref"), "missing_reports", ["report_ref"], unique=True)
    op.create_index(op.f("ix_missing_reports_status"), "missing_reports", ["status"], unique=False)
    op.create_index(
        "uq_active_missing_report_member",
        "missing_reports",
        ["member_id"],
        unique=True,
        postgresql_where=sa.text("member_id IS NOT NULL AND status NOT IN ('REUNITED', 'CLOSED')"),
    )

    op.create_table(
        "found_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("report_ref", sa.String(length=32), nullable=False),
        sa.Column("receiving_helpdesk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("current_helpdesk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("confirmed_member_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scanned_qr_tag_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "identity_status",
            sa.Enum("UNKNOWN", "PARTIAL", "LINKED", "VERIFIED", name="identity_status_enum"),
            nullable=False,
        ),
        sa.Column("observed_name", sa.String(length=200), nullable=True),
        sa.Column("approx_age", sa.Integer(), nullable=True),
        sa.Column("gender", sa.String(length=32), nullable=True),
        sa.Column("spoken_lang", sa.String(length=8), nullable=False),
        sa.Column("found_zone", sa.String(length=120), nullable=False),
        sa.Column("found_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("clothing_desc", sa.Text(), nullable=True),
        sa.Column("identifying_desc", sa.Text(), nullable=True),
        sa.Column(
            "custody_status",
            sa.Enum("AT_HELPDESK", "MEDICAL_CARE", "POLICE_CUSTODY", "RELEASED", name="custody_status_enum"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "OPEN",
                "SEARCHING",
                "POTENTIAL_MATCH",
                "LINKED",
                "VERIFICATION_PENDING",
                "REUNITED",
                "CLOSED",
                name="report_status_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("is_escalated", sa.Boolean(), nullable=False),
        sa.Column("client_request_id", sa.String(length=128), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["confirmed_member_id"], ["members.id"], name=op.f("fk_found_reports_confirmed_member_id_members"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_found_reports_created_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["current_helpdesk_id"], ["helpdesks.id"], name=op.f("fk_found_reports_current_helpdesk_id_helpdesks"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_found_reports_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["receiving_helpdesk_id"], ["helpdesks.id"], name=op.f("fk_found_reports_receiving_helpdesk_id_helpdesks"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["scanned_qr_tag_id"], ["qr_tags.id"], name=op.f("fk_found_reports_scanned_qr_tag_id_qr_tags"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_found_reports")),
        sa.UniqueConstraint("client_request_id", name=op.f("uq_found_reports_client_request_id")),
    )
    op.create_index(op.f("ix_found_reports_confirmed_member_id"), "found_reports", ["confirmed_member_id"], unique=False)
    op.create_index(op.f("ix_found_reports_current_helpdesk_id"), "found_reports", ["current_helpdesk_id"], unique=False)
    op.create_index(op.f("ix_found_reports_event_id"), "found_reports", ["event_id"], unique=False)
    op.create_index(op.f("ix_found_reports_found_zone"), "found_reports", ["found_zone"], unique=False)
    op.create_index(op.f("ix_found_reports_receiving_helpdesk_id"), "found_reports", ["receiving_helpdesk_id"], unique=False)
    op.create_index(op.f("ix_found_reports_report_ref"), "found_reports", ["report_ref"], unique=True)
    op.create_index(op.f("ix_found_reports_status"), "found_reports", ["status"], unique=False)

    op.create_table(
        "public_disclosures",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("missing_report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("public_alias", sa.String(length=64), nullable=False),
        sa.Column("display_name_approved", sa.Boolean(), nullable=False),
        sa.Column("redacted_summary", sa.Text(), nullable=False),
        sa.Column("last_seen_zone", sa.String(length=120), nullable=False),
        sa.Column("approx_age_range", sa.String(length=32), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], name=op.f("fk_public_disclosures_approved_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["missing_report_id"], ["missing_reports.id"], name=op.f("fk_public_disclosures_missing_report_id_missing_reports"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_public_disclosures")),
        sa.UniqueConstraint("missing_report_id", name=op.f("uq_public_disclosures_missing_report_id")),
    )
    op.create_index(op.f("ix_public_disclosures_is_active"), "public_disclosures", ["is_active"], unique=False)

    op.create_table(
        "public_found_tips",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("qr_tag_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("public_disclosure_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("tip_ref", sa.String(length=32), nullable=False),
        sa.Column("observed_zone", sa.String(length=120), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("finder_contact_optional", sa.String(length=120), nullable=True),
        sa.Column("safe_location_note", sa.String(length=255), nullable=True),
        sa.Column(
            "triage_status",
            sa.Enum("NEW", "REVIEWED", "CONVERTED", "DISMISSED", name="tip_triage_status_enum"),
            nullable=False,
        ),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("converted_found_report_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ip_hash", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["converted_found_report_id"], ["found_reports.id"], name=op.f("fk_public_found_tips_converted_found_report_id_found_reports"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_public_found_tips_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["public_disclosure_id"], ["public_disclosures.id"], name=op.f("fk_public_found_tips_public_disclosure_id_public_disclosures"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["qr_tag_id"], ["qr_tags.id"], name=op.f("fk_public_found_tips_qr_tag_id_qr_tags"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], name=op.f("fk_public_found_tips_reviewed_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_public_found_tips")),
    )
    op.create_index(op.f("ix_public_found_tips_event_id"), "public_found_tips", ["event_id"], unique=False)
    op.create_index(op.f("ix_public_found_tips_tip_ref"), "public_found_tips", ["tip_ref"], unique=True)
    op.create_index(op.f("ix_public_found_tips_triage_status"), "public_found_tips", ["triage_status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_public_found_tips_triage_status"), table_name="public_found_tips")
    op.drop_index(op.f("ix_public_found_tips_tip_ref"), table_name="public_found_tips")
    op.drop_index(op.f("ix_public_found_tips_event_id"), table_name="public_found_tips")
    op.drop_table("public_found_tips")
    op.drop_index(op.f("ix_public_disclosures_is_active"), table_name="public_disclosures")
    op.drop_table("public_disclosures")
    op.drop_index(op.f("ix_found_reports_status"), table_name="found_reports")
    op.drop_index(op.f("ix_found_reports_report_ref"), table_name="found_reports")
    op.drop_index(op.f("ix_found_reports_receiving_helpdesk_id"), table_name="found_reports")
    op.drop_index(op.f("ix_found_reports_found_zone"), table_name="found_reports")
    op.drop_index(op.f("ix_found_reports_event_id"), table_name="found_reports")
    op.drop_index(op.f("ix_found_reports_current_helpdesk_id"), table_name="found_reports")
    op.drop_index(op.f("ix_found_reports_confirmed_member_id"), table_name="found_reports")
    op.drop_table("found_reports")
    op.drop_index("uq_active_missing_report_member", table_name="missing_reports")
    op.drop_index(op.f("ix_missing_reports_status"), table_name="missing_reports")
    op.drop_index(op.f("ix_missing_reports_report_ref"), table_name="missing_reports")
    op.drop_index(op.f("ix_missing_reports_member_id"), table_name="missing_reports")
    op.drop_index(op.f("ix_missing_reports_last_seen_zone"), table_name="missing_reports")
    op.drop_index(op.f("ix_missing_reports_family_id"), table_name="missing_reports")
    op.drop_index(op.f("ix_missing_reports_event_id"), table_name="missing_reports")
    op.drop_index(op.f("ix_missing_reports_assigned_helpdesk_id"), table_name="missing_reports")
    op.drop_table("missing_reports")
    op.execute("DROP TYPE IF EXISTS tip_triage_status_enum")
    op.execute("DROP TYPE IF EXISTS custody_status_enum")
    op.execute("DROP TYPE IF EXISTS identity_status_enum")
    op.execute("DROP TYPE IF EXISTS report_priority_enum")
    op.execute("DROP TYPE IF EXISTS report_status_enum")
