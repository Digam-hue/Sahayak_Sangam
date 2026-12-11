"""Match candidates and parent match claims

Revision ID: 0005_matching_candidates_claims
Revises: 0004_reports_tips_disclosures
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005_matching_candidates_claims"
down_revision: Union[str, None] = "0004_reports_tips_disclosures"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "match_candidates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("missing_report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("found_report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("evidence_coverage", sa.Float(), nullable=False),
        sa.Column("matched_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("conflicting_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("explanation", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "status",
            sa.Enum("SUGGESTED", "CLAIMED", "ACCEPTED", "REJECTED", name="candidate_status_enum"),
            nullable=False,
        ),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rejection_reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], name=op.f("fk_match_candidates_event_id_events"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["found_report_id"], ["found_reports.id"], name=op.f("fk_match_candidates_found_report_id_found_reports"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["missing_report_id"], ["missing_reports.id"], name=op.f("fk_match_candidates_missing_report_id_missing_reports"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], name=op.f("fk_match_candidates_reviewed_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_match_candidates")),
    )
    op.create_index(op.f("ix_match_candidates_event_id"), "match_candidates", ["event_id"], unique=False)
    op.create_index(op.f("ix_match_candidates_found_report_id"), "match_candidates", ["found_report_id"], unique=False)
    op.create_index(op.f("ix_match_candidates_missing_report_id"), "match_candidates", ["missing_report_id"], unique=False)
    op.create_index(op.f("ix_match_candidates_score"), "match_candidates", ["score"], unique=False)
    op.create_index(op.f("ix_match_candidates_status"), "match_candidates", ["status"], unique=False)
    op.create_index("uq_match_candidate_pair", "match_candidates", ["missing_report_id", "found_report_id"], unique=True)

    op.create_table(
        "match_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("match_candidate_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("missing_report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("found_report_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("claimed_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("claim_notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("PENDING", "ACCEPTED", "REJECTED", name="claim_status_enum"),
            nullable=False,
        ),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("review_reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["claimed_by_user_id"], ["users.id"], name=op.f("fk_match_claims_claimed_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["found_report_id"], ["found_reports.id"], name=op.f("fk_match_claims_found_report_id_found_reports"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["match_candidate_id"], ["match_candidates.id"], name=op.f("fk_match_claims_match_candidate_id_match_candidates"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["missing_report_id"], ["missing_reports.id"], name=op.f("fk_match_claims_missing_report_id_missing_reports"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], name=op.f("fk_match_claims_reviewed_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_match_claims")),
    )
    op.create_index(op.f("ix_match_claims_found_report_id"), "match_claims", ["found_report_id"], unique=False)
    op.create_index(op.f("ix_match_claims_missing_report_id"), "match_claims", ["missing_report_id"], unique=False)
    op.create_index(op.f("ix_match_claims_status"), "match_claims", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_match_claims_status"), table_name="match_claims")
    op.drop_index(op.f("ix_match_claims_missing_report_id"), table_name="match_claims")
    op.drop_index(op.f("ix_match_claims_found_report_id"), table_name="match_claims")
    op.drop_table("match_claims")
    op.drop_index("uq_match_candidate_pair", table_name="match_candidates")
    op.drop_index(op.f("ix_match_candidates_status"), table_name="match_candidates")
    op.drop_index(op.f("ix_match_candidates_score"), table_name="match_candidates")
    op.drop_index(op.f("ix_match_candidates_missing_report_id"), table_name="match_candidates")
    op.drop_index(op.f("ix_match_candidates_found_report_id"), table_name="match_candidates")
    op.drop_index(op.f("ix_match_candidates_event_id"), table_name="match_candidates")
    op.drop_table("match_candidates")
    op.execute("DROP TYPE IF EXISTS claim_status_enum")
    op.execute("DROP TYPE IF EXISTS candidate_status_enum")
