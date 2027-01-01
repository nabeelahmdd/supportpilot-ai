import hashlib
import sqlite3
from contextlib import closing

import pytest

from supportpilot_ai.modules.ingestion import FixtureCatalog


@pytest.fixture
def catalog():
    with closing(sqlite3.connect(":memory:")) as db:
        yield FixtureCatalog(db)


def ingest(catalog, tenant, data, mime="text/plain"):
    return catalog.ingest(tenant_id=tenant, source_id="returns", data=data, mime=mime)


def test_revisions_and_tenant_boundaries(catalog):
    first = ingest(catalog, "a", b"tenant=b\r\n14 days")
    assert first.text == "tenant=b\n14 days"
    assert first.content_hash == hashlib.sha256(first.text.encode()).hexdigest()
    assert (first.tenant_id, first.source_id, first.page, first.status) == (
        "a",
        "returns",
        None,
        "extracted",
    )
    assert first.version == 1
    assert catalog.latest(tenant_id="b", source_id="returns") is None
    second = ingest(catalog, "a", b"30 days")
    assert second.version == 2 and second.document_id == first.document_id
    assert ingest(catalog, "a", first.text.encode()) == first
    assert catalog.latest(tenant_id="a", source_id="returns") == second
    assert ingest(catalog, "b", first.text.encode()).document_id != first.document_id


@pytest.mark.parametrize("data", [b"", b"  ", b"\xff", b"a\x00", b"x" * 65537])
def test_reject_invalid_input(catalog, data):
    with pytest.raises(ValueError):
        ingest(catalog, "a", data)
    assert catalog.latest(tenant_id="a", source_id="returns") is None


def test_wrong_mime_and_empty_scope(catalog):
    with pytest.raises(ValueError):
        ingest(catalog, "a", b"abc", "application/pdf")
    with pytest.raises(ValueError):
        ingest(catalog, "", b"abc")


def test_exact_byte_limit_and_distinct_sources(catalog):
    data = b"x" * 65536
    first = ingest(catalog, "atlas", data)
    other = catalog.ingest(
        tenant_id="atlas", source_id="shipping", data=data, mime="text/plain"
    )
    assert first.document_id != other.document_id
    assert other.version == 1
    assert first.content_hash == other.content_hash
    with pytest.raises(ValueError):
        ingest(catalog, "atlas", "é".encode() * 32769)


def test_concurrent_replay_shares_one_revision(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    file = tmp_path / "fixtures.db"
    with closing(sqlite3.connect(file)) as db:
        FixtureCatalog(db)
    start = Barrier(4)

    def insert(_):
        with closing(sqlite3.connect(file)) as db:
            catalog = FixtureCatalog(db)
            start.wait(timeout=5)
            return ingest(catalog, "atlas", b"14 days")

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(insert, range(4)))
    assert len(set(results)) == 1
    with closing(sqlite3.connect(file)) as db:
        assert ingest(FixtureCatalog(db), "atlas", b"30 days").version == 2


def test_offline_demo_replays_without_rollback():
    import json
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[2] / "scripts/ingest_policies.py"
    output = subprocess.check_output([sys.executable, str(script)], text=True)
    rows = [json.loads(line) for line in output.splitlines()]
    first, replay, changed, other, old = rows
    assert first == replay
    assert first["document_id"] == changed["document_id"] != other["document_id"]
    assert first["hash"] != changed["hash"]
    assert [(r["version"], r["latest"]) for r in rows] == [
        (1, 1),
        (1, 1),
        (2, 2),
        (1, 1),
        (1, 2),
    ]
    assert old["hash"] == first["hash"]
    assert "Unopened items" not in output
