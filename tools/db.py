"""Explicit database migration command. Backups are mandatory in Alembic env.py."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
VENV_SITE = ROOT / ".venv" / "lib" / "python3.14" / "site-packages"
if VENV_SITE.is_dir() and str(VENV_SITE) not in sys.path:
    sys.path.append(str(VENV_SITE))

from alembic import command
from alembic.config import Config


def migrate(path, action, revision="head"):
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["db_path"] = str(Path(path).resolve())
    if action == "upgrade":
        command.upgrade(config, revision)
    elif action == "downgrade":
        command.downgrade(config, revision)
    else:
        command.current(config)
    return config.attributes.get("last_backup")


if __name__ == "__main__":
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(
            os.environ.get("SCHOLARSHIP_DB_PATH") or ROOT / "scholarships.sqlite3"
        ),
    )
    parser.add_argument("action", choices=["upgrade", "downgrade", "current"])
    parser.add_argument("revision", nargs="?")
    args = parser.parse_args()
    if args.action == "downgrade" and not args.revision:
        parser.error("downgrade requires an explicit revision (normally 0001_legacy)")
    migrate(args.db, args.action, args.revision or "head")
