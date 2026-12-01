"""Add checks.flagged_percent (share of text with bypass flags)

Revision ID: 020
Revises: 019
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa

revision = "020"
down_revision = "019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("checks", sa.Column("flagged_percent", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("checks", "flagged_percent")
