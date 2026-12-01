"""web_search_hits + org web_search_enabled + check web_search_status

Revision ID: 018
Revises: 017
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "018"
down_revision = "017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column(
            "web_search_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "checks",
        sa.Column("web_search_status", sa.String(40), nullable=True),
    )
    op.add_column(
        "checks",
        sa.Column("web_search_note", sa.String(500), nullable=True),
    )
    op.add_column(
        "web_search_logs",
        sa.Column("status", sa.String(40), nullable=True),
    )
    op.add_column(
        "web_search_logs",
        sa.Column("note", sa.String(500), nullable=True),
    )

    op.create_table(
        "web_search_hits",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("check_id", UUID(as_uuid=True), sa.ForeignKey("checks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("query_text", sa.String(500), nullable=False),
        sa.Column("url", sa.String(2000), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("match_excerpt", sa.String(500), nullable=False, server_default=""),
        sa.Column("score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("source_title", sa.String(500), nullable=True),
    )
    op.create_index("ix_web_search_hits_check_id", "web_search_hits", ["check_id"])
    op.create_index("ix_web_search_hits_fetched_at", "web_search_hits", ["fetched_at"])


def downgrade() -> None:
    op.drop_index("ix_web_search_hits_fetched_at", "web_search_hits")
    op.drop_index("ix_web_search_hits_check_id", "web_search_hits")
    op.drop_table("web_search_hits")
    op.drop_column("web_search_logs", "note")
    op.drop_column("web_search_logs", "status")
    op.drop_column("checks", "web_search_note")
    op.drop_column("checks", "web_search_status")
    op.drop_column("organizations", "web_search_enabled")
