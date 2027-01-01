"""Replay approved synthetic policy revisions without network access."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from supportpilot_ai.modules.ingestion import MAX_BYTES, FixtureCatalog

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures/policies"
# Tenant and source are assigned here. File contents cannot select a tenant.
MANIFEST = (
    ("atlas", "returns", "atlas-v1.txt"),
    ("atlas", "returns", "atlas-v1.txt"),
    ("atlas", "returns", "atlas-v2.txt"),
    ("birch", "returns", "birch-v1.txt"),
    ("atlas", "returns", "atlas-v1.txt"),
)


def main() -> None:
    with closing(sqlite3.connect(":memory:")) as db:
        catalog = FixtureCatalog(db)
        for tenant, source, filename in MANIFEST:
            with (FIXTURES / filename).open("rb") as file:
                data = file.read(MAX_BYTES + 1)
            revision = catalog.ingest(
                tenant_id=tenant, source_id=source, data=data, mime="text/plain"
            )
            latest = catalog.latest(tenant_id=tenant, source_id=source)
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
                        "version": revision.version,
                        "latest": latest.version,
                    }
                )
            )


if __name__ == "__main__":
    main()
