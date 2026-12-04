"""Web search deferred to night queue when Brave daily quota is exhausted.

Revision ID: 022 (перенумеровано с 021: коллизия с 021_perf_shingle_index)
Revises: 021
"""
from alembic import op
import sqlalchemy as sa

revision = "022"
down_revision = "021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("checks", sa.Column("web_deferred_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("checks", sa.Column("web_completed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_checks_web_deferred", "checks", ["web_search_status", "web_deferred_at"])


def downgrade() -> None:
    op.drop_index("ix_checks_web_deferred", table_name="checks")
    op.drop_column("checks", "web_completed_at")
    op.drop_column("checks", "web_deferred_at")
