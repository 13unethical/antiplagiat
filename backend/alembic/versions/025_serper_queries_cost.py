"""Add serper_queries to check_costs (separate from Brave billing)

Revision ID: 025
Revises: 024
Create Date: 2026-12-04
"""
from alembic import op
import sqlalchemy as sa

revision = "025"
down_revision = "024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "check_costs",
        sa.Column("serper_queries", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("check_costs", "serper_queries")
