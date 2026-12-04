"""Perf: drop redundant shingle_hash index (PK (shingle_hash, doc_id) already serves it)

Revision ID: 021
Revises: 020
Create Date: 2026-12-02
"""
from alembic import op

revision = "021"
down_revision = "020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # PK corpus_shingles_pkey (shingle_hash, doc_id) — тот же btree-префикс,
    # что и ix_corpus_shingles_hash: второй индекс только тормозит ingest.
    # Для отбора кандидатов нужен префикс shingle_hash (PK), для удаления
    # по документу — ix_corpus_shingles_doc (остаётся).
    op.drop_index("ix_corpus_shingles_hash", table_name="corpus_shingles")
    op.execute("ANALYZE corpus_shingles")


def downgrade() -> None:
    op.create_index("ix_corpus_shingles_hash", "corpus_shingles", ["shingle_hash"])
