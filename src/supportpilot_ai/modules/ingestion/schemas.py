from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class Revision:
    tenant_id: str
    source_id: str
    document_id: str
    version: int
    content_hash: str
    text: str
    page: int | None = None
    status: Literal["extracted"] = "extracted"
