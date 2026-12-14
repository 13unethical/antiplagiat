"""API: денежный баланс разработчика, услуги проверки, ИНН в заявке

Revision ID: 031
Revises: 030
Create Date: 2026-12-15
"""
from alembic import op
import sqlalchemy as sa

revision = "031"
down_revision = "030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("api_balance_sum", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column("leads", sa.Column("inn", sa.String(14), nullable=False, server_default=""))
    op.add_column("checks", sa.Column("api_services", sa.String(100), nullable=True))
    op.add_column("checks", sa.Column("api_cost_sum", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("checks", "api_cost_sum")
    op.drop_column("checks", "api_services")
    op.drop_column("leads", "inn")
    op.drop_column("users", "api_balance_sum")
