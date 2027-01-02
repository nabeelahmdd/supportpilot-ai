"""PostgreSQL persistence. Each import owns a short READ COMMITTED transaction."""

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from supportpilot_ai.modules.ingestion.models import DocumentRevision, SourceDocument
from supportpilot_ai.modules.ingestion.schemas import Revision


def _revision(doc: SourceDocument, row: DocumentRevision) -> Revision:
    return Revision(
        tenant_id=doc.tenant_id,
        source_id=doc.source_id,
        document_id=doc.document_id,
        revision_id=row.id,
        version=row.version,
        content_hash=row.content_hash,
        text=row.body,
    )


class RevisionRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self.sessions = async_sessionmaker(engine)

    async def store(
        self,
        *,
        tenant_id: str,
        source_id: str,
        document_id: str,
        content_hash: str,
        body: str,
    ) -> Revision:
        async with self.sessions.begin() as session:
            # Establish a row to lock even when workers race on the first upload.
            await session.execute(
                insert(SourceDocument)
                .values(
                    document_id=document_id, tenant_id=tenant_id, source_id=source_id
                )
                .on_conflict_do_nothing(constraint="uq_document_scope")
            )
            doc = (
                await session.scalars(
                    select(SourceDocument)
                    .where(
                        SourceDocument.tenant_id == tenant_id,
                        SourceDocument.source_id == source_id,
                    )
                    .with_for_update()
                )
            ).one()

            # Check for replays after acquiring the lock, before allocating a version.
            existing = await session.scalar(
                select(DocumentRevision).where(
                    DocumentRevision.document_id == doc.document_id,
                    DocumentRevision.content_hash == content_hash,
                )
            )
            if existing is not None:
                return _revision(doc, existing)

            latest = await session.scalar(
                select(func.max(DocumentRevision.version)).where(
                    DocumentRevision.document_id == doc.document_id
                )
            )
            row = DocumentRevision(
                document_id=doc.document_id,
                version=(latest or 0) + 1,
                content_hash=content_hash,
                body=body,
            )
            session.add(row)
            await session.flush()
            return _revision(doc, row)

    async def latest(self, *, tenant_id: str, source_id: str) -> Revision | None:
        async with self.sessions() as session:
            result = await session.execute(
                select(SourceDocument, DocumentRevision)
                .join(DocumentRevision)
                .where(
                    SourceDocument.tenant_id == tenant_id,
                    SourceDocument.source_id == source_id,
                )
                .order_by(DocumentRevision.version.desc())
                .limit(1)
            )
            pair = result.one_or_none()
            return _revision(pair[0], pair[1]) if pair else None
