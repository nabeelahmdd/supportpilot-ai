"""Run-local fixture catalog. Identity comes from the trusted source manifest."""

import hashlib
import json
from sqlite3 import Connection

from supportpilot_ai.modules.ingestion.loaders import load_text
from supportpilot_ai.modules.ingestion.schemas import Revision


class FixtureCatalog:
    def __init__(self, db: Connection):
        self.db = db
        db.execute("""CREATE TABLE IF NOT EXISTS revisions (
            tenant TEXT NOT NULL, source TEXT NOT NULL, document TEXT NOT NULL,
            version INTEGER NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL,
            PRIMARY KEY (tenant,source,version), UNIQUE(tenant,source,digest)
        )""")

    def ingest(
        self, *, tenant_id: str, source_id: str, data: bytes, mime: str
    ) -> Revision:
        if not tenant_id.strip() or not source_id.strip():
            raise ValueError("Tenant and source are required")
        doc = load_text(data, source_id=source_id, mime=mime)
        identity = json.dumps([tenant_id, source_id]).encode()
        document_id = hashlib.sha256(identity).hexdigest()
        digest = hashlib.sha256(doc.page_content.encode()).hexdigest()
        with self.db:
            self.db.execute(
                """INSERT INTO revisions
                SELECT ?, ?, ?, COALESCE(MAX(version),0)+1, ?, ?
                FROM revisions WHERE tenant=? AND source=?
                ON CONFLICT(tenant,source,digest) DO NOTHING""",
                (
                    tenant_id,
                    source_id,
                    document_id,
                    digest,
                    doc.page_content,
                    tenant_id,
                    source_id,
                ),
            )
            row = self.db.execute(
                """SELECT tenant,source,document,version,digest,body FROM revisions
                WHERE tenant=? AND source=? AND digest=?""",
                (tenant_id, source_id, digest),
            ).fetchone()
        return Revision(*row)

    def latest(self, *, tenant_id: str, source_id: str) -> Revision | None:
        row = self.db.execute(
            """SELECT tenant,source,document,version,digest,body FROM revisions
            WHERE tenant=? AND source=? ORDER BY version DESC LIMIT 1""",
            (tenant_id, source_id),
        ).fetchone()
        return Revision(*row) if row else None
