"""Leads: telegram + counts (teachers, students, works per month)

Revision ID: 030
Revises: 029
Create Date: 2026-12-14
"""
from alembic import op
import sqlalchemy as sa

revision = "030"
down_revision = "029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leads", sa.Column("telegram", sa.String(100), nullable=False, server_default=""))
    op.add_column("leads", sa.Column("teachers_count", sa.Integer(), nullable=True))
    op.add_column("leads", sa.Column("students_count", sa.Integer(), nullable=True))
    op.add_column("leads", sa.Column("works_per_month", sa.Integer(), nullable=True))


def downgrade() -> None:
    for c in ("works_per_month", "students_count", "teachers_count", "telegram"):
        op.drop_column("leads", c)
