"""Replay approved synthetic policy revisions against PostgreSQL."""

import asyncio
import json
from pathlib import Path

from supportpilot_ai.infrastructure import build_engine
from supportpilot_ai.modules.ingestion import (
    MAX_BYTES,
    IngestionService,
    RevisionRepository,
)

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures/policies"
# Tenant and source are assigned here. File contents cannot select a tenant.
MANIFEST = (
    ("atlas", "returns", "atlas-v1.txt"),
    ("atlas", "returns", "atlas-v1.txt"),
    ("atlas", "returns", "atlas-v2.txt"),
    ("birch", "returns", "birch-v1.txt"),
    ("atlas", "returns", "atlas-v1.txt"),
)


async def main() -> None:
    engine = build_engine()
    try:
        repository = RevisionRepository(engine)
        service = IngestionService(repository)
        for tenant, source, filename in MANIFEST:
            with (FIXTURES / filename).open("rb") as file:
                data = file.read(MAX_BYTES + 1)
            revision = await service.ingest(
                tenant_id=tenant, source_id=source, data=data, mime="text/plain"
            )
            latest = await repository.latest(tenant_id=tenant, source_id=source)
            if latest is None:
                raise RuntimeError("Missing revision after ingestion")
            print(
                json.dumps(
                    {
                        "fixture": filename,
                        "tenant": tenant,
                        "source": source,
                        "document_id": revision.document_id[:12],
                        "hash": revision.content_hash[:12],
                        "revision_id": revision.revision_id,
                        "version": revision.version,
                        "latest": latest.version,
                    }
                )
            )

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
