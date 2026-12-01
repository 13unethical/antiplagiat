import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, BigInteger
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database import Base


class CorpusDocument(Base):
    """Документ корпуса. Текст в Postgres, шинглы в corpus_shingles, эмбеддинги в Qdrant."""

    __tablename__ = "corpus_documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    language: Mapped[str] = mapped_column(String(50), nullable=False, default="ru")
    # wiki | web | seed | repository | archive
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, default="web")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # legacy column (OpenSearch removed); kept for old rows
    opensearch_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True
    )
    year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    group_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    student_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    work_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    archive_batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("archive_batches.id", ondelete="SET NULL"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CorpusShingle(Base):
    """Инвертированный индекс 5-словных шинглов (стабильный blake2b → int64)."""

    __tablename__ = "corpus_shingles"

    shingle_hash: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    doc_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("corpus_documents.id", ondelete="CASCADE"), primary_key=True
    )
