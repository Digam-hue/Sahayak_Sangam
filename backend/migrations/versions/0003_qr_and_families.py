"""Families, members, emergency contacts, consents, and QR inventory

Revision ID: 0003_qr_and_families
Revises: 0002_auth_rbac_helpdesks
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_qr_and_families"
down_revision: Union[str, None] = "0002_auth_rbac_helpdesks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "families",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("family_ref", sa.String(length=32), nullable=False),
        sa.Column("primary_phone_e164", sa.String(length=20), nullable=False),
        sa.Column("preferred_lang", sa.String(length=8), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assisted_by_staff_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assisted_by_staff_id"], ["users.id"], name=op.f("fk_families_assisted_by_staff_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_families_created_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_families_event_id_events"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_families")),
    )
    op.create_index(op.f("ix_families_event_id"), "families", ["event_id"], unique=False)
    op.create_index(op.f("ix_families_family_ref"), "families", ["family_ref"], unique=True)
    op.create_index(op.f("ix_families_primary_phone_e164"), "families", ["primary_phone_e164"], unique=False)

    op.create_table(
        "family_guardians",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("guardian_role", sa.Enum("PRIMARY", "CO_GUARDIAN", name="guardian_role_enum"), nullable=False),
        sa.Column("relationship_label", sa.String(length=64), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("can_manage", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_family_guardians_family_id_families"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_family_guardians_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_family_guardians")),
    )
    op.create_index(op.f("ix_family_guardians_family_id"), "family_guardians", ["family_id"], unique=False)
    op.create_index(op.f("ix_family_guardians_user_id"), "family_guardians", ["user_id"], unique=False)
    op.create_index("uq_family_guardian_user", "family_guardians", ["family_id", "user_id"], unique=True)

    op.create_table(
        "emergency_contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("phone_e164", sa.String(length=20), nullable=False),
        sa.Column("relationship_label", sa.String(length=64), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_emergency_contacts_family_id_families"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_emergency_contacts")),
    )
    op.create_index(op.f("ix_emergency_contacts_family_id"), "emergency_contacts", ["family_id"], unique=False)

    op.create_table(
        "members",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("approx_age", sa.Integer(), nullable=True),
        sa.Column("age_band", sa.String(length=32), nullable=True),
        sa.Column("gender", sa.String(length=32), nullable=True),
        sa.Column("preferred_lang", sa.String(length=8), nullable=False),
        sa.Column("relationship_to_guardian", sa.String(length=64), nullable=False),
        sa.Column("identifying_desc", sa.Text(), nullable=True),
        sa.Column("event_clothing", sa.Text(), nullable=True),
        sa.Column("medical_alert_flag", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_members_family_id_families"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_members")),
    )
    op.create_index(op.f("ix_members_family_id"), "members", ["family_id"], unique=False)
    op.create_index(op.f("ix_members_full_name"), "members", ["full_name"], unique=False)

    op.create_table(
        "consent_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("accepted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("consent_type", sa.Enum("REGISTRATION", "ASSISTED", "PUBLIC_DISCLOSURE", name="consent_type_enum"), nullable=False),
        sa.Column("consent_version", sa.String(length=32), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], name=op.f("fk_consent_records_accepted_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_consent_records_family_id_families"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_id"], ["members.id"], name=op.f("fk_consent_records_member_id_members"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consent_records")),
    )
    op.create_index(op.f("ix_consent_records_family_id"), "consent_records", ["family_id"], unique=False)

    op.create_table(
        "qr_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_code", sa.String(length=64), nullable=False),
        sa.Column("tag_count", sa.Integer(), nullable=False),
        sa.Column("pack_size", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_qr_batches_created_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_qr_batches_event_id_events"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qr_batches")),
    )
    op.create_index(op.f("ix_qr_batches_batch_code"), "qr_batches", ["batch_code"], unique=True)
    op.create_index(op.f("ix_qr_batches_event_id"), "qr_batches", ["event_id"], unique=False)

    op.create_table(
        "qr_packs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pack_code", sa.String(length=64), nullable=False),
        sa.Column("activation_code_hash", sa.String(length=128), nullable=False),
        sa.Column("issued_by_operator_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("pack_status", sa.Enum("AVAILABLE", "ISSUED", "EXHAUSTED", "REVOKED", name="pack_status_enum"), nullable=False),
        sa.Column("max_claims", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["qr_batches.id"], name=op.f("fk_qr_packs_batch_id_qr_batches"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_qr_packs_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["issued_by_operator_id"], ["users.id"], name=op.f("fk_qr_packs_issued_by_operator_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qr_packs")),
    )
    op.create_index(op.f("ix_qr_packs_batch_id"), "qr_packs", ["batch_id"], unique=False)
    op.create_index(op.f("ix_qr_packs_event_id"), "qr_packs", ["event_id"], unique=False)
    op.create_index(op.f("ix_qr_packs_pack_code"), "qr_packs", ["pack_code"], unique=True)

    op.create_table(
        "qr_tags",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pack_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("printable_ref", sa.String(length=64), nullable=False),
        sa.Column("status", sa.Enum("UNASSIGNED", "ASSIGNED", "REVOKED", "LOST", name="tag_status_enum"), nullable=False),
        sa.Column("active_member_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["active_member_id"], ["members.id"], name=op.f("fk_qr_tags_active_member_id_members"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["batch_id"], ["qr_batches.id"], name=op.f("fk_qr_tags_batch_id_qr_batches"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_qr_tags_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pack_id"], ["qr_packs.id"], name=op.f("fk_qr_tags_pack_id_qr_packs"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qr_tags")),
    )
    op.create_index(op.f("ix_qr_tags_batch_id"), "qr_tags", ["batch_id"], unique=False)
    op.create_index(op.f("ix_qr_tags_event_id"), "qr_tags", ["event_id"], unique=False)
    op.create_index(op.f("ix_qr_tags_pack_id"), "qr_tags", ["pack_id"], unique=False)
    op.create_index(op.f("ix_qr_tags_printable_ref"), "qr_tags", ["printable_ref"], unique=False)
    op.create_index(op.f("ix_qr_tags_status"), "qr_tags", ["status"], unique=False)
    op.create_index(op.f("ix_qr_tags_token_hash"), "qr_tags", ["token_hash"], unique=True)
    op.create_index("uq_qr_tag_event_printable_ref", "qr_tags", ["event_id", "printable_ref"], unique=True)
    op.create_index(
        "uq_qr_tag_active_member",
        "qr_tags",
        ["active_member_id"],
        unique=True,
        postgresql_where=sa.text("active_member_id IS NOT NULL"),
    )

    op.create_table(
        "tag_assignment_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("qr_tag_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assigned_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["assigned_by_user_id"], ["users.id"], name=op.f("fk_tag_assignment_history_assigned_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["family_id"], ["families.id"], name=op.f("fk_tag_assignment_history_family_id_families"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["member_id"], ["members.id"], name=op.f("fk_tag_assignment_history_member_id_members"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["qr_tag_id"], ["qr_tags.id"], name=op.f("fk_tag_assignment_history_qr_tag_id_qr_tags"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tag_assignment_history")),
    )
    op.create_index(op.f("ix_tag_assignment_history_family_id"), "tag_assignment_history", ["family_id"], unique=False)
    op.create_index(op.f("ix_tag_assignment_history_member_id"), "tag_assignment_history", ["member_id"], unique=False)
    op.create_index(op.f("ix_tag_assignment_history_qr_tag_id"), "tag_assignment_history", ["qr_tag_id"], unique=False)
    op.create_index(
        "uq_active_tag_history",
        "tag_assignment_history",
        ["qr_tag_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "uq_active_member_history",
        "tag_assignment_history",
        ["member_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    op.drop_index("uq_active_member_history", table_name="tag_assignment_history")
    op.drop_index("uq_active_tag_history", table_name="tag_assignment_history")
    op.drop_index(op.f("ix_tag_assignment_history_qr_tag_id"), table_name="tag_assignment_history")
    op.drop_index(op.f("ix_tag_assignment_history_member_id"), table_name="tag_assignment_history")
    op.drop_index(op.f("ix_tag_assignment_history_family_id"), table_name="tag_assignment_history")
    op.drop_table("tag_assignment_history")
    op.drop_index("uq_qr_tag_active_member", table_name="qr_tags")
    op.drop_index("uq_qr_tag_event_printable_ref", table_name="qr_tags")
    op.drop_index(op.f("ix_qr_tags_token_hash"), table_name="qr_tags")
    op.drop_index(op.f("ix_qr_tags_status"), table_name="qr_tags")
    op.drop_index(op.f("ix_qr_tags_printable_ref"), table_name="qr_tags")
    op.drop_index(op.f("ix_qr_tags_pack_id"), table_name="qr_tags")
    op.drop_index(op.f("ix_qr_tags_event_id"), table_name="qr_tags")
    op.drop_index(op.f("ix_qr_tags_batch_id"), table_name="qr_tags")
    op.drop_table("qr_tags")
    op.drop_index(op.f("ix_qr_packs_pack_code"), table_name="qr_packs")
    op.drop_index(op.f("ix_qr_packs_event_id"), table_name="qr_packs")
    op.drop_index(op.f("ix_qr_packs_batch_id"), table_name="qr_packs")
    op.drop_table("qr_packs")
    op.drop_index(op.f("ix_qr_batches_event_id"), table_name="qr_batches")
    op.drop_index(op.f("ix_qr_batches_batch_code"), table_name="qr_batches")
    op.drop_table("qr_batches")
    op.drop_index(op.f("ix_consent_records_family_id"), table_name="consent_records")
    op.drop_table("consent_records")
    op.drop_index(op.f("ix_members_full_name"), table_name="members")
    op.drop_index(op.f("ix_members_family_id"), table_name="members")
    op.drop_table("members")
    op.drop_index(op.f("ix_emergency_contacts_family_id"), table_name="emergency_contacts")
    op.drop_table("emergency_contacts")
    op.drop_index("uq_family_guardian_user", table_name="family_guardians")
    op.drop_index(op.f("ix_family_guardians_user_id"), table_name="family_guardians")
    op.drop_index(op.f("ix_family_guardians_family_id"), table_name="family_guardians")
    op.drop_table("family_guardians")
    op.drop_index(op.f("ix_families_primary_phone_e164"), table_name="families")
    op.drop_index(op.f("ix_families_family_ref"), table_name="families")
    op.drop_index(op.f("ix_families_event_id"), table_name="families")
    op.drop_table("families")
    op.execute("DROP TYPE IF EXISTS tag_status_enum")
    op.execute("DROP TYPE IF EXISTS pack_status_enum")
    op.execute("DROP TYPE IF EXISTS consent_type_enum")
    op.execute("DROP TYPE IF EXISTS guardian_role_enum")
