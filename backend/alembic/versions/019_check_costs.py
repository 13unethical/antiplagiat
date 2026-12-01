"""check_costs table for per-check Brave/DocMaxxing cost tracking

Revision ID: 019
Revises: 018
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "019"
down_revision = "018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "check_costs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("check_id", UUID(as_uuid=True), sa.ForeignKey("checks.id"), nullable=False),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("brave_queries", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("brave_cache_hits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("docmaxxing_windows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("parse_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ai_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("search_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_check_costs_check_id", "check_costs", ["check_id"], unique=True)
    op.create_index("ix_check_costs_org_id", "check_costs", ["org_id"])
    op.create_index("ix_check_costs_created_at", "check_costs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_check_costs_created_at", "check_costs")
    op.drop_index("ix_check_costs_org_id", "check_costs")
    op.drop_index("ix_check_costs_check_id", "check_costs")
    op.drop_table("check_costs")
