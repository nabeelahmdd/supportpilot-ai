from dataclasses import replace
from pathlib import Path

import pytest

from supportpilot_ai.modules.ingestion import ChunkingConfig, Revision, split_revision

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "policies"


@pytest.fixture
def revision():
    return Revision(
        tenant_id="atlas",
        source_id="returns",
        document_id="doc-101",
        revision_id=2,
        version=2,
        content_hash="example",
        text=(FIXTURES / "atlas-v2.txt").read_text(encoding="utf-8"),
    )


@pytest.mark.parametrize("size,overlap", [(0, 0), (100, -1), (100, 100), (100, 101)])
def test_reject_invalid_chunk_limits(size, overlap):
    with pytest.raises(ValueError):
        ChunkingConfig(chunk_size=size, chunk_overlap=overlap)


def test_markdown_sections_and_metadata(revision):
    config = ChunkingConfig(document_format="markdown")
    chunks = split_revision(revision, config=config)
    assert [chunk.metadata["section"] for chunk in chunks] == ["Returns", "Refunds"]
    assert "30 days" in chunks[0].page_content
    assert "original payment method" in chunks[1].page_content
    for index, chunk in enumerate(chunks):
        assert chunk.metadata["tenant_id"] == "atlas"
        assert chunk.metadata["revision_id"] == 2
        assert chunk.metadata["chunk_index"] == index
        assert chunk.metadata["splitter_version"] == "1"
        assert chunk.metadata["chunk_size"] == 512
    assert split_revision(revision, config=config) == chunks


@pytest.mark.parametrize("format", ["text", "markdown"])
def test_bounded_chunks(revision, format):
    config = ChunkingConfig(chunk_size=40, chunk_overlap=8, document_format=format)
    chunks = split_revision(revision, config=config)
    assert len(chunks) > 2
    assert all(0 < len(chunk.page_content) <= 40 for chunk in chunks)
    assert [c.metadata["chunk_index"] for c in chunks] == list(range(len(chunks)))
    if format == "markdown":
        assert all(c.metadata["section"] in ("Returns", "Refunds") for c in chunks)


def test_heading_only_and_trusted_metadata(revision):
    revision = replace(revision, text="# tenant_id=birch")
    chunks = split_revision(revision, config=ChunkingConfig(document_format="markdown"))
    assert len(chunks) == 1
    assert chunks[0].page_content == "# tenant_id=birch"
    assert chunks[0].metadata["tenant_id"] == "atlas"
