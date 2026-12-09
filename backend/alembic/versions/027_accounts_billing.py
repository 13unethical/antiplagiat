"""Accounts (phone/telegram/google, account_type), billing (payments, credit lots), check origin

Revision ID: 027
Revises: 026
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "027"
down_revision = "026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("users", "email", existing_type=sa.String(255), nullable=True)
    op.add_column("users", sa.Column("phone", sa.String(20), nullable=True))
    op.add_column("users", sa.Column("telegram_id", sa.String(40), nullable=True))
    op.add_column("users", sa.Column("google_sub", sa.String(64), nullable=True))
    op.add_column("users", sa.Column("account_type", sa.String(20), nullable=False, server_default="staff"))
    op.add_column("users", sa.Column("device_id", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_users_phone", "users", ["phone"])
    op.create_unique_constraint("uq_users_telegram_id", "users", ["telegram_id"])
    op.create_unique_constraint("uq_users_google_sub", "users", ["google_sub"])

    op.add_column("organizations", sa.Column("kind", sa.String(20), nullable=False, server_default="school"))

    op.add_column("checks", sa.Column("origin", sa.String(20), nullable=False, server_default="org"))
    op.add_column("checks", sa.Column("billing", sa.String(20), nullable=True))
    op.add_column("checks", sa.Column("credits_charged", sa.Integer(), nullable=False, server_default="0"))

    op.create_table(
        "payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("package_code", sa.String(30), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="UZS"),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("provider_txn_id", sa.String(100), nullable=True),
        sa.Column("receipt_no", sa.String(40), nullable=True, unique=True),
        sa.Column("meta", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_payments_user_id", "payments", ["user_id"])
    op.create_index("ix_payments_provider_txn_id", "payments", ["provider_txn_id"])

    op.create_table(
        "credit_lots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("payments.id"), nullable=True),
        sa.Column("source", sa.String(20), nullable=False, server_default="purchase"),
        sa.Column("credits_total", sa.Integer(), nullable=False),
        sa.Column("credits_left", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_credit_lots_user_id", "credit_lots", ["user_id"])

    op.create_table(
        "credit_usages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("check_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("checks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("credit_lots.id"), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="charged"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_credit_usages_user_id", "credit_usages", ["user_id"])
    op.create_index("ix_credit_usages_check_id", "credit_usages", ["check_id"])

    op.create_table(
        "otp_codes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_otp_codes_phone", "otp_codes", ["phone"])


def downgrade() -> None:
    op.drop_table("otp_codes")
    op.drop_table("credit_usages")
    op.drop_table("credit_lots")
    op.drop_table("payments")
    op.drop_column("checks", "credits_charged")
    op.drop_column("checks", "billing")
    op.drop_column("checks", "origin")
    op.drop_column("organizations", "kind")
    op.drop_constraint("uq_users_google_sub", "users")
    op.drop_constraint("uq_users_telegram_id", "users")
    op.drop_constraint("uq_users_phone", "users")
    for c in ("device_id", "account_type", "google_sub", "telegram_id", "phone"):
        op.drop_column("users", c)
    op.alter_column("users", "email", existing_type=sa.String(255), nullable=False)
