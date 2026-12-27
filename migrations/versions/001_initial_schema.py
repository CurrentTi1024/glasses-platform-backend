"""Approved Glasses PostgreSQL v0.2 eight-table baseline."""
from pathlib import Path
from alembic import op
import sqlparse

revision="001"
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    script=(Path(__file__).resolve().parents[1]/"001_init.sql").read_text(encoding="utf-8")
    # The canonical SQL intentionally has its own transaction wrapper for psql.
    # Alembic owns the transaction and version record; do not nest BEGIN/COMMIT.
    for statement in sqlparse.split(script):
        uncommented=sqlparse.format(statement,strip_comments=True).strip().rstrip(";").strip()
        if uncommented.upper() not in ("","BEGIN","COMMIT"):
            op.execute(statement)

def downgrade():
    raise RuntimeError("Destructive baseline downgrade is intentionally unsupported; restore from a verified backup.")
