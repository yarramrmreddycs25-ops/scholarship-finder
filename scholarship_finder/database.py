"""Database binding; schema changes belong to explicit Alembic revisions."""

import os
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from .config import BASE, DB_PATH
from . import models  # Registers mappings and normalized-field synchronization.

engine = create_engine(
    URL.create("sqlite", database=str(DB_PATH)),
    connect_args={"check_same_thread": False},
)
Session = sessionmaker(engine, expire_on_commit=False)


def ensure_notification_schema(connection):
    from .models import NotificationBase
    NotificationBase.metadata.create_all(engine)
    try:
        pref_cols = [r[1] for r in connection.execute(text("PRAGMA table_info(notification_preferences)")).fetchall()]
        if pref_cols and "saved_scholarships_enabled" not in pref_cols:
            connection.execute(text("ALTER TABLE notification_preferences ADD COLUMN saved_scholarships_enabled BOOLEAN DEFAULT 1"))

        notif_cols = [r[1] for r in connection.execute(text("PRAGMA table_info(email_notifications)")).fetchall()]
        if notif_cols:
            if "next_retry_at" not in notif_cols:
                connection.execute(text("ALTER TABLE email_notifications ADD COLUMN next_retry_at DATETIME"))
            if "locked_at" not in notif_cols:
                connection.execute(text("ALTER TABLE email_notifications ADD COLUMN locked_at DATETIME"))
            if "locked_by" not in notif_cols:
                connection.execute(text("ALTER TABLE email_notifications ADD COLUMN locked_by VARCHAR(64)"))
    except Exception:
        pass
    connection.commit()


def initialize_database():
    if os.getenv('APP_ENV') == 'production' and not DB_PATH.exists():
        raise RuntimeError('Production requires an explicitly migrated database; run python tools/db.py upgrade head before startup')
    if DB_PATH.exists():
        DB_PATH.chmod(0o600)
    with engine.connect() as connection:
        tables = inspect(connection).get_table_names()
        if tables:
            version = (
                connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar()
                if "alembic_version" in tables
                else None
            )
            if version != "0014_detach_deleted_application_history":
                raise RuntimeError(
                    'Database migration required. Stop the app and run: .venv/bin/python tools/db.py --db "'
                    + str(DB_PATH)
                    + '" upgrade head'
                )
            ensure_notification_schema(connection)
            return
    if os.getenv("APP_ENV") == "production":
        raise RuntimeError("Production database is empty; run explicit migrations before startup")
    config = Config(str(BASE / "alembic.ini"))
    config.attributes["db_path"] = str(DB_PATH)
    command.upgrade(config, "head")
    with engine.connect() as connection:
        ensure_notification_schema(connection)
    DB_PATH.chmod(0o600)
