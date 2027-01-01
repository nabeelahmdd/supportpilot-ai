"""PostgreSQL mappings for source identity and immutable extracted revisions."""

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from supportpilot_ai.infrastructure import Base


class SourceDocument(Base):
    __tablename__ = "source_documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "source_id", name="uq_document_scope"),
    )

    document_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(128))
    source_id: Mapped[str] = mapped_column(String(256))


class DocumentRevision(Base):
    __tablename__ = "document_revisions"
    __table_args__ = (
        UniqueConstraint("document_id", "content_hash", name="uq_revision_content"),
        CheckConstraint("version > 0", name="ck_revision_version"),
    )
    document_id: Mapped[str] = mapped_column(
        ForeignKey("source_documents.document_id"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    body: Mapped[str] = mapped_column(Text)
