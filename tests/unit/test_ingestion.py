import asyncio
import hashlib
from unittest.mock import AsyncMock

import pytest

from supportpilot_ai.modules.ingestion import IngestionService, RevisionRepository


def ingest(repo, data, tenant="atlas", mime="text/plain"):
    return asyncio.run(
        IngestionService(repo).ingest(
            tenant_id=tenant, source_id="returns", data=data, mime=mime
        )
    )


def test_normalize_before_hashing():
    repo = AsyncMock(spec=RevisionRepository)
    ingest(repo, b"\xef\xbb\xbftenant=b\r\n14 days")
    args = repo.store.await_args.kwargs
    assert args["tenant_id"] == "atlas"
    assert args["body"] == "tenant=b\n14 days"
    assert args["content_hash"] == hashlib.sha256(b"tenant=b\n14 days").hexdigest()
    ingest(repo, b"tenant=b\n14 days")
    assert repo.store.await_args.kwargs == args


@pytest.mark.parametrize(
    "data", [b"", b"  ", b"\xff", b"a\x00", b"x" * 65537, "é".encode() * 32769]
)
def test_reject_invalid_input_before_writing(data):
    repo = AsyncMock(spec=RevisionRepository)
    with pytest.raises(ValueError):
        ingest(repo, data)
    repo.store.assert_not_awaited()


def test_wrong_mime_and_invalid_scope():
    repo = AsyncMock(spec=RevisionRepository)
    with pytest.raises(ValueError):
        ingest(repo, b"abc", mime="application/pdf")
    for tenant in ("", "a" * 129, "\x00"):
        with pytest.raises(ValueError):
            ingest(repo, b"abc", tenant=tenant)
    repo.store.assert_not_awaited()
    ingest(repo, b"x" * 65536)
    repo.store.assert_awaited_once()
