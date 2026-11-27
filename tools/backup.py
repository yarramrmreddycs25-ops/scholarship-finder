"""Verified online SQLite backups; never imports application modules."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid
import os

ROOT = Path(__file__).resolve().parents[1]


def backup_database(path, directory=None):
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    configured = directory or os.getenv("SCHOLARSHIP_BACKUP_DIR")
    if configured is None and os.getenv("APP_ENV") == "test":
        # Disposable test databases must not accumulate snapshots in the user's
        # persistent project backup tree. Their parent is the test temp folder.
        configured = path.parent / ".test-database-backups"
    dest = Path(configured or ROOT / "private_backups" / "migrations") / (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid.uuid4().hex[:8]
    )
    dest.mkdir(mode=0o700, parents=True)
    target = dest / path.name
    with (
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as source,
        sqlite3.connect(target) as backup,
    ):
        source.execute("BEGIN")
        source.backup(backup)
        assert backup.execute("PRAGMA integrity_check").fetchall() == [("ok",)], (
            "Backup integrity failed"
        )
        assert list(source.iterdump()) == list(backup.iterdump()), (
            "Backup content verification failed"
        )
        counts = {
            name: backup.execute(
                'SELECT COUNT(*) FROM "' + name.replace('"', '""') + '"'
            ).fetchone()[0]
            for (name,) in backup.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    target.chmod(0o600)
    manifest = {
        "source": str(path),
        "backup": str(target),
        "integrity_check": "ok",
        "table_counts": counts,
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return target
