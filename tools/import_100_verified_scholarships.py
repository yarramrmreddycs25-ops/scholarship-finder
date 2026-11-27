"""Import 100 verified scholarships directly into the active SQLite catalogue.

Uses save_one within write_transaction to enforce full validation,
catalogue policy rules, subject hash verification, and change auditing.
"""

import json
import os
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scholarship_finder.managed_catalogue import save_one, write_transaction
from scholarship_finder.models import Scholarship


def main():
    json_path = ROOT / "scholarships_100_new_verified.json"
    if not json_path.is_file():
        raise FileNotFoundError(f"{json_path} not found.")

    with open(json_path, encoding="utf-8") as f:
        records = json.load(f)

    print(f"Loaded {len(records)} verified scholarships from {json_path.name}.")
    if len(records) != 100:
        raise ValueError(f"Expected 100 records, got {len(records)}.")

    imported_ids = []
    actor = "admin:verified_importer"

    with write_transaction() as (db, backup):
        print(f"Beginning import transaction with verified backup at {backup}...")
        for idx, item in enumerate(records, 1):
            row = save_one(db, backup, item, actor)
            imported_ids.append(row.id)
            if idx % 20 == 0 or idx == len(records):
                print(f" - [{idx}/{len(records)}] Imported #{row.id}: {row.name} ({row.record_status}, active={row.active})")

    print("\nTransaction committed successfully!")
    print(f"Imported {len(imported_ids)} scholarships with ID range: #{min(imported_ids)} - #{max(imported_ids)}")

    # Check database counts
    db_path = Path(os.environ.get("SCHOLARSHIP_DB_PATH") or ROOT / "scholarships.sqlite3")
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("PRAGMA integrity_check")
    integrity = cur.fetchone()[0]
    print(f"Database PRAGMA integrity_check: {integrity}")

    cur.execute("SELECT count(*), record_status, active FROM scholarships GROUP BY record_status, active")
    counts = cur.fetchall()
    print("Database Scholarship Status Breakdown:")
    for c in counts:
        print(f" - Status '{c[1]}' (active={c[2]}): {c[0]} records")

    cur.execute("SELECT count(*) FROM scholarships")
    total = cur.fetchone()[0]
    print(f"Total scholarships in database: {total}")
    conn.close()


if __name__ == "__main__":
    main()
