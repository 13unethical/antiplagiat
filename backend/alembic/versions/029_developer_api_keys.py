"""Developer API keys: api_keys.user_id + free test checks

Revision ID: 029
Revises: 028
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "029"
down_revision = "028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("api_keys", sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("api_keys", sa.Column("free_checks_left", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("api_keys", "free_checks_left")
    op.drop_column("api_keys", "user_id")
