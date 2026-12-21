"""Demo checks: status for the homepage queue

Revision ID: 032
Revises: 031
Create Date: 2026-12-21
"""
from alembic import op
import sqlalchemy as sa

revision = "032"
down_revision = "031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("demo_checks", sa.Column("status", sa.String(20), nullable=False, server_default="done"))
    op.add_column("demo_checks", sa.Column("error", sa.String(80), nullable=True))
    op.add_column("demo_checks", sa.Column("total_words", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("demo_checks", sa.Column("truncated", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("demo_checks", "truncated")
    op.drop_column("demo_checks", "total_words")
    op.drop_column("demo_checks", "error")
    op.drop_column("demo_checks", "status")
