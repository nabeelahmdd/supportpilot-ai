"""Split an extracted revision using native LangChain text splitters."""

from dataclasses import dataclass
from typing import Literal

from langchain_core.documents import Document
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from supportpilot_ai.modules.ingestion.schemas import Revision


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    chunk_size: int = 512
    chunk_overlap: int = 50
    document_format: Literal["text", "markdown"] = "text"

    def __post_init__(self) -> None:
        if self.chunk_size <= 0 or not 0 <= self.chunk_overlap < self.chunk_size:
            raise ValueError("Require 0 <= chunk_overlap < chunk_size")
        if self.document_format not in ("text", "markdown"):
            raise ValueError("Unsupported document format")


def split_revision(revision: Revision, *, config: ChunkingConfig) -> list[Document]:
    """Return ordered chunks with trusted revision and section metadata."""
    if config.document_format == "markdown":
        sections = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "section"),
                ("##", "subsection"),
                ("###", "topic"),
            ],
            strip_headers=False,
        ).split_text(revision.text)
    else:
        sections = [Document(page_content=revision.text)]

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.chunk_size,
        chunk_overlap=config.chunk_overlap,
        length_function=len,
    )
    chunks = splitter.split_documents(sections)
    for index, chunk in enumerate(chunks):
        chunk.metadata.update(
            tenant_id=revision.tenant_id,
            source_id=revision.source_id,
            document_id=revision.document_id,
            revision_id=revision.revision_id,
            version=revision.version,
            page=revision.page,
            chunk_index=index,
            splitter_version="1",
            document_format=config.document_format,
            chunk_size=config.chunk_size,
            chunk_overlap=config.chunk_overlap,
        )
    return chunks
