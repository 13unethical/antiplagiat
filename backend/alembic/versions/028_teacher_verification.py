"""Teacher verification fields, teacher invites, otp target (phone or email)

Revision ID: 028
Revises: 027
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "028"
down_revision = "027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("verification_status", sa.String(20), nullable=False, server_default="none"))
    op.add_column("users", sa.Column("verification_method", sa.String(20), nullable=True))
    op.add_column("users", sa.Column("verification_email", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("verification_doc_path", sa.String(1000), nullable=True))
    op.add_column("users", sa.Column("verification_note", sa.String(1000), nullable=True))
    op.add_column("users", sa.Column("verification_submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("invited_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True))

    op.drop_index("ix_otp_codes_phone", table_name="otp_codes")
    op.alter_column("otp_codes", "phone", new_column_name="target", type_=sa.String(255), existing_type=sa.String(20))
    op.create_index("ix_otp_codes_target", "otp_codes", ["target"])

    op.create_table(
        "teacher_invites",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("inviter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("used_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_teacher_invites_inviter_id", "teacher_invites", ["inviter_id"])


def downgrade() -> None:
    op.drop_table("teacher_invites")
    op.drop_index("ix_otp_codes_target", table_name="otp_codes")
    op.alter_column("otp_codes", "target", new_column_name="phone", type_=sa.String(20), existing_type=sa.String(255))
    op.create_index("ix_otp_codes_phone", "otp_codes", ["phone"])
    for c in ("invited_by", "verified_at", "verification_submitted_at", "verification_note",
              "verification_doc_path", "verification_email", "verification_method", "verification_status"):
        op.drop_column("users", c)
