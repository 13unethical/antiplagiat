"""Archive batches + Postgres shingle index (replaces in-memory / OpenSearch).

Revision ID: 017
Revises: 016
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, BIGINT

revision = "017"
down_revision = "016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── corpus_documents: org archive metadata ───────────────────────────────
    op.add_column(
        "corpus_documents",
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
    )
    op.add_column("corpus_documents", sa.Column("year", sa.Integer(), nullable=True))
    op.add_column("corpus_documents", sa.Column("group_name", sa.String(255), nullable=True))
    op.add_column("corpus_documents", sa.Column("student_name", sa.String(255), nullable=True))
    op.add_column("corpus_documents", sa.Column("work_type", sa.String(100), nullable=True))
    op.add_column(
        "corpus_documents",
        sa.Column("archive_batch_id", UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_corpus_documents_org_id", "corpus_documents", ["org_id"])

    # content_hash: was globally unique — split web (org_id IS NULL) vs archive per-org
    op.drop_constraint("corpus_documents_content_hash_key", "corpus_documents", type_="unique")
    op.create_index(
        "uq_corpus_hash_global",
        "corpus_documents",
        ["content_hash"],
        unique=True,
        postgresql_where=sa.text("org_id IS NULL"),
    )
    op.create_index(
        "uq_corpus_org_hash",
        "corpus_documents",
        ["org_id", "content_hash"],
        unique=True,
        postgresql_where=sa.text("org_id IS NOT NULL"),
    )

    # ── inverted shingle index in Postgres ───────────────────────────────────
    # Choice vs OpenSearch: same DB as corpus text/org metadata, transactional
    # ingest, one less JVM service; 100k+ docs via btree on shingle_hash + GROUP BY.
    op.create_table(
        "corpus_shingles",
        sa.Column("shingle_hash", BIGINT, nullable=False),
        sa.Column(
            "doc_id",
            UUID(as_uuid=True),
            sa.ForeignKey("corpus_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("shingle_hash", "doc_id"),
    )
    op.create_index("ix_corpus_shingles_hash", "corpus_shingles", ["shingle_hash"])
    op.create_index("ix_corpus_shingles_doc", "corpus_shingles", ["doc_id"])

    # ── archive upload batches ───────────────────────────────────────────────
    op.create_table(
        "archive_batches",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("uploaded_by", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("zip_path", sa.String(1000), nullable=False),
        sa.Column("csv_path", sa.String(1000), nullable=True),
        sa.Column("original_zip_name", sa.String(500), nullable=False, server_default=""),
        sa.Column("total_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_duplicates", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors", JSONB, nullable=False, server_default="[]"),
        sa.Column("error_message", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_archive_batches_org_id", "archive_batches", ["org_id"])
    op.create_foreign_key(
        "fk_corpus_archive_batch",
        "corpus_documents",
        "archive_batches",
        ["archive_batch_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_corpus_archive_batch", "corpus_documents", type_="foreignkey")
    op.drop_table("archive_batches")
    op.drop_index("ix_corpus_shingles_doc", "corpus_shingles")
    op.drop_index("ix_corpus_shingles_hash", "corpus_shingles")
    op.drop_table("corpus_shingles")
    op.drop_index("uq_corpus_org_hash", "corpus_documents")
    op.drop_index("uq_corpus_hash_global", "corpus_documents")
    op.create_unique_constraint("corpus_documents_content_hash_key", "corpus_documents", ["content_hash"])
    op.drop_index("ix_corpus_documents_org_id", "corpus_documents")
    op.drop_column("corpus_documents", "archive_batch_id")
    op.drop_column("corpus_documents", "work_type")
    op.drop_column("corpus_documents", "student_name")
    op.drop_column("corpus_documents", "group_name")
    op.drop_column("corpus_documents", "year")
    op.drop_column("corpus_documents", "org_id")
