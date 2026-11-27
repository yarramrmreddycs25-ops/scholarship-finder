"""SQLite migrations run in an explicit transaction, after a verified online backup."""

import os
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL

from scholarship_finder.models import Base
from tools.backup import backup_database
from migrations.legacy_schema import Base as LegacyBase

ROOT = Path(__file__).resolve().parents[1]
config = context.config
path = (
    Path(
        config.attributes.get("db_path")
        or os.environ.get("SCHOLARSHIP_DB_PATH")
        or ROOT / "scholarships.sqlite3"
    )
    .expanduser()
    .resolve()
)

if context.is_offline_mode():
    raise RuntimeError(
        "Data-preserving migrations require an online SQLite connection and backup; --sql is unsupported"
    )

engine = create_engine(URL.create("sqlite", database=str(path)))
try:
    with engine.connect() as connection:
        # pysqlite otherwise permits nontransactional DDL. Stop the app before
        # migration; BEGIN IMMEDIATE also excludes concurrent SQLite writers.
        with connection.begin():
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            # Lock writers before taking the backup, so it is the exact state
            # this transaction migrates rather than an earlier racing snapshot.
            if path.exists() and path.stat().st_size:
                backup = backup_database(path)
                config.attributes["last_backup"] = str(backup)
                print(f"Verified migration backup: {backup}")
            original_tables = set(inspect(connection).get_table_names()) - {
                "alembic_version",
                "scholarship_v2_rollback",
            }
            counts = {
                table: connection.exec_driver_sql(
                    'SELECT COUNT(*) FROM "' + table.replace('"', '""') + '"'
                ).scalar()
                for table in original_tables
            }
            legacy_snapshot = {}
            for table in LegacyBase.metadata.sorted_tables:
                if table.name not in original_tables:
                    continue
                present = {
                    column["name"]
                    for column in inspect(connection).get_columns(table.name)
                }
                columns = [
                    column.name for column in table.columns if column.name in present
                ]
                quoted = ",".join('"' + column + '"' for column in columns)
                query = f'SELECT {quoted} FROM "{table.name}" ORDER BY 1'
                legacy_snapshot[table.name] = (
                    query,
                    connection.exec_driver_sql(query).fetchall(),
                )
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                render_as_batch=True,
                compare_type=True,
                transactional_ddl=True,
            )
            with context.begin_transaction():
                context.run_migrations()
            for table, count in counts.items():
                if (
                    table not in inspect(connection).get_table_names() and count != 0
                ) or (
                    table in inspect(connection).get_table_names()
                    and connection.exec_driver_sql(
                        'SELECT COUNT(*) FROM "' + table.replace('"', '""') + '"'
                    ).scalar()
                    != count
                ):
                    raise RuntimeError(
                        f"Migration changed legacy row count in {table}; rolling back"
                    )
            for table, (query, original_rows) in legacy_snapshot.items():
                if connection.exec_driver_sql(query).fetchall() != original_rows:
                    raise RuntimeError(
                        f"Migration changed legacy values in {table}; rolling back"
                    )
            if connection.exec_driver_sql("PRAGMA integrity_check").fetchall() != [
                ("ok",)
            ]:
                raise RuntimeError("Migration integrity check failed; rolling back")
            if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("Foreign-key violations detected; rolling back")
finally:
    engine.dispose()
