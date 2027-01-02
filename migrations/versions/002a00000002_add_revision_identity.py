"""Give each revision a PostgreSQL identity for downstream references."""

import sqlalchemy as sa
from alembic import op

revision = "002a00000002"
down_revision = "002a00000001"
branch_labels = None
depends_on = None

TABLE = "document_revisions"
PK = "document_revisions_pkey"
SCOPE = "uq_document_version"


def upgrade() -> None:
    # PostgreSQL assigns identity values to existing rows as well as new inserts.
    op.add_column(
        TABLE, sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False)
    )
    op.create_unique_constraint(SCOPE, TABLE, ["document_id", "version"])
    op.drop_constraint(PK, TABLE, type_="primary")
    op.create_primary_key(PK, TABLE, ["id"])


def downgrade() -> None:
    op.drop_constraint(PK, TABLE, type_="primary")
    op.create_primary_key(PK, TABLE, ["document_id", "version"])
    op.drop_constraint(SCOPE, TABLE, type_="unique")
    op.drop_column(TABLE, "id")
