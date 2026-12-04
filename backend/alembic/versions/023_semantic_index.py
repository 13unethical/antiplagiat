"""Semantic (Qdrant) indexing status per corpus doc + reindex jobs

Revision ID: 023 (перенумеровано с 021: коллизия с 021_perf_shingle_index)
Revises: 022
Create Date: 2026-12-02

Раньше покрытие семантики было невидимым: index_corpus_doc молча возвращал
False, статуса в БД не было, переиндексировать/возобновить было нечего.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "023"
down_revision = "022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "corpus_documents",
        sa.Column("semantic_status", sa.String(20), nullable=False, server_default="pending"),
    )
    op.add_column(
        "corpus_documents",
        sa.Column("semantic_chunks", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("corpus_documents", sa.Column("semantic_hash", sa.String(64), nullable=True))
    op.add_column("corpus_documents", sa.Column("semantic_error", sa.Text(), nullable=True))
    op.add_column(
        "corpus_documents",
        sa.Column("semantic_indexed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_corpus_documents_semantic_status", "corpus_documents", ["semantic_status"]
    )

    op.create_table(
        "semantic_index_jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        # running | done | failed
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        sa.Column("total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("indexed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("empty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("semantic_index_jobs")
    op.drop_index("ix_corpus_documents_semantic_status", "corpus_documents")
    op.drop_column("corpus_documents", "semantic_indexed_at")
    op.drop_column("corpus_documents", "semantic_error")
    op.drop_column("corpus_documents", "semantic_hash")
    op.drop_column("corpus_documents", "semantic_chunks")
    op.drop_column("corpus_documents", "semantic_status")
