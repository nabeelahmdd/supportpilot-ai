import asyncio
import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, inspect, select
from sqlalchemy.ext.asyncio import create_async_engine

from supportpilot_ai.modules.ingestion import (
    DocumentRevision,
    IngestionService,
    RevisionRepository,
    SourceDocument,
)


@pytest.fixture
def run_postgres():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a migrated PostgreSQL test database")

    async def run(scenario):
        engine = create_async_engine(url)
        a, b = uuid4().hex, uuid4().hex
        repo = RevisionRepository(engine)
        service = IngestionService(repo)

        async def ingest(data, tenant=a, source="returns"):
            return await service.ingest(
                tenant_id=tenant, source_id=source, data=data, mime="text/plain"
            )

        try:
            await scenario(repo, ingest, a, b)
        finally:
            try:
                async with engine.begin() as conn:
                    scope = SourceDocument.tenant_id.in_([a, b])
                    ids = select(SourceDocument.document_id).where(scope)
                    await conn.execute(
                        delete(DocumentRevision).where(
                            DocumentRevision.document_id.in_(ids)
                        )
                    )
                    await conn.execute(delete(SourceDocument).where(scope))
            finally:
                await engine.dispose()

    return lambda scenario: asyncio.run(asyncio.wait_for(run(scenario), timeout=20))


def test_replay_and_isolation(run_postgres):
    async def scenario(repo, ingest, a, b):
        first = await ingest(b"tenant=b\r\n14 days")
        assert first.text == "tenant=b\n14 days"
        assert (first.tenant_id, first.source_id, first.page, first.status) == (
            a,
            "returns",
            None,
            "extracted",
        )
        assert await repo.latest(tenant_id=b, source_id="returns") is None
        changed = await ingest(b"30 days")
        assert changed.document_id == first.document_id
        assert changed.version == 2
        assert await ingest(first.text.encode()) == first
        assert await repo.latest(tenant_id=a, source_id="returns") == changed
        other = await ingest(first.text.encode(), tenant=b)
        shipping = await ingest(first.text.encode(), source="shipping")
        assert len({first.document_id, other.document_id, shipping.document_id}) == 3
        assert first.content_hash == shipping.content_hash == other.content_hash
        assert await repo.latest(tenant_id=b, source_id="returns") == other

    run_postgres(scenario)


def test_concurrent_first_and_changed_uploads(run_postgres):
    async def scenario(repo, ingest, a, b):
        same = await asyncio.gather(*(ingest(b"original") for _ in range(6)))
        assert len(set(same)) == 1 and same[0].version == 1
        changed = await asyncio.gather(*(ingest(str(i).encode()) for i in range(6)))
        assert sorted(r.version for r in changed) == list(range(2, 8))
        latest = await repo.latest(tenant_id=a, source_id="returns")
        assert latest.version == 7

    run_postgres(scenario)


def test_revision_keys(run_postgres):
    async def scenario(repo, ingest, a, b):
        original = await ingest(b"original")
        updated = await ingest(b"updated")
        replay = await ingest(b"original")
        assert replay.revision_id == original.revision_id

        async with repo.sessions() as session:
            conn = await session.connection()
            table = DocumentRevision.__tablename__
            pk = await conn.run_sync(lambda c: inspect(c).get_pk_constraint(table))
            assert pk["constrained_columns"] == ["id"]
            constraints = await conn.run_sync(
                lambda c: inspect(c).get_unique_constraints(table)
            )
            assert ["document_id", "version"] in [
                u["column_names"] for u in constraints
            ]
            ids = (
                await session.scalars(
                    select(DocumentRevision.id).where(
                        DocumentRevision.document_id == original.document_id
                    )
                )
            ).all()
            assert len(ids) == len(set(ids)) == 2
            assert set(ids) == {original.revision_id, updated.revision_id}
            assert all(isinstance(key, int) for key in ids)

    run_postgres(scenario)
