"""Adopt the legacy schema without replacing records, or create an empty schema."""

from alembic import op
from sqlalchemy import Column, JSON, inspect, text
from migrations.legacy_schema import Base

revision = "0001_legacy"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = set(inspect(bind).get_table_names()) - {"alembic_version"}
    if not tables:
        Base.metadata.create_all(bind)
        return
    # Do not stamp an arbitrary/incomplete database as this project's baseline.
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            raise RuntimeError(
                f"Legacy database missing table {table.name}; restore/repair a disposable copy first"
            )
        actual = {c["name"] for c in inspect(bind).get_columns(table.name)}
        missing = set(table.c.keys()) - actual
        if missing == {"result"} and table.name == "scrape_runs":
            op.add_column("scrape_runs", Column("result", JSON(), nullable=True))
        elif missing:
            raise RuntimeError(
                f"Legacy database {table.name} missing columns: {sorted(missing)}"
            )


def downgrade():
    # Refuse to delete legacy production data when downgrading past the baseline.
    bind = op.get_bind()
    for table in Base.metadata.sorted_tables:
        if bind.execute(text(f'SELECT COUNT(*) FROM "{table.name}"')).scalar():
            raise RuntimeError(
                "Refusing to drop populated legacy tables; downgrade to 0001_legacy or restore backup"
            )
    Base.metadata.drop_all(bind)
