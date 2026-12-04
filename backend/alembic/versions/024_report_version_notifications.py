"""Report versioning (night web search bumps v1 -> v2) + in-app notifications

Revision ID: 024
Revises: 023
Create Date: 2026-12-02

Ночной веб-поиск дописывает готовый отчёт: версия растёт, фиксируются
дата и причина обновления, преподаватель получает уведомление в интерфейсе.
Старый PDF по ссылке подлинности (?v=N) показывает «есть более новая версия».
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "024"
down_revision = "023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "checks",
        sa.Column("report_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "checks",
        sa.Column("report_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "checks",
        sa.Column("report_update_note", sa.String(500), nullable=True),
    )

    op.create_table(
        "notifications",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("check_id", UUID(as_uuid=True), sa.ForeignKey("checks.id"), nullable=True),
        # report_updated | ...
        sa.Column("kind", sa.String(50), nullable=False, server_default="report_updated"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
    )
    op.create_index("ix_notifications_user_unread", "notifications", ["user_id", "is_read"])


def downgrade() -> None:
    op.drop_index("ix_notifications_user_unread", table_name="notifications")
    op.drop_table("notifications")
    op.drop_column("checks", "report_update_note")
    op.drop_column("checks", "report_updated_at")
    op.drop_column("checks", "report_version")
