"""Assign source identity independently of the uploaded text."""

import hashlib
import json

from supportpilot_ai.modules.ingestion.loaders import load_text
from supportpilot_ai.modules.ingestion.repositories import RevisionRepository
from supportpilot_ai.modules.ingestion.schemas import Revision


class IngestionService:
    def __init__(self, repository: RevisionRepository) -> None:
        self.repository = repository

    async def ingest(
        self, *, tenant_id: str, source_id: str, data: bytes, mime: str
    ) -> Revision:
        for identifier, limit in ((tenant_id, 128), (source_id, 256)):
            if (
                not identifier.strip()
                or len(identifier) > limit
                or "\x00" in identifier
            ):
                raise ValueError("Invalid tenant or source identifier")
        doc = load_text(data, source_id=source_id, mime=mime)
        identity = json.dumps([tenant_id, source_id]).encode()
        return await self.repository.store(
            tenant_id=tenant_id,
            source_id=source_id,
            document_id=hashlib.sha256(identity).hexdigest(),
            content_hash=hashlib.sha256(doc.page_content.encode()).hexdigest(),
            body=doc.page_content,
        )
