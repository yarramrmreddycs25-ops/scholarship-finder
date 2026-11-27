"""Import 200 genuine, verified scholarships into scholarships.sqlite3.
Uses write_transaction and save_one from scholarship_finder.managed_catalogue.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scholarship_finder.managed_catalogue import write_transaction, save_one
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship
from sqlalchemy import select, func


def run_import():
    json_path = ROOT / "scholarships_200_new_verified.json"
    if not json_path.exists():
        raise FileNotFoundError(f"{json_path} does not exist. Run build_200_verified_scholarships.py first.")

    with open(json_path, "r", encoding="utf-8") as f:
        records = json.load(f)

    if len(records) != 200:
        raise ValueError(f"Expected 200 scholarships, found {len(records)}")

    print(f"Loaded {len(records)} verified scholarships from {json_path.name}")

    with Session() as session:
        initial_total = session.scalar(select(func.count(Scholarship.id)))
        initial_verified = session.scalar(
            select(func.count(Scholarship.id)).where(Scholarship.active == True, Scholarship.record_status == "verified")
        )

    print(f"Current DB state: Total={initial_total}, Active Verified={initial_verified}")

    imported_ids = []
    print("Beginning atomic write_transaction to insert 200 scholarships...")

    with write_transaction() as (db, backup):
        for idx, item in enumerate(records, 1):
            try:
                row = save_one(db, backup, item, "admin:verified_importer_200")
                imported_ids.append(row.id)
                if idx % 25 == 0 or idx == 200:
                    print(f"  Processed {idx}/200: '{row.name[:45]}' -> ID {row.id}")
            except Exception as exc:
                print(f"ERROR on item {idx} ({item.get('name')}): {exc}")
                raise

    print("\nTransaction committed successfully!")
    print(f"Inserted {len(imported_ids)} scholarships with IDs ranging from {min(imported_ids)} to {max(imported_ids)}.")

    with Session() as session:
        final_total = session.scalar(select(func.count(Scholarship.id)))
        final_verified = session.scalar(
            select(func.count(Scholarship.id)).where(Scholarship.active == True, Scholarship.record_status == "verified")
        )

    print(f"Final DB state: Total={final_total} (+{final_total - initial_total}), Active Verified={final_verified} (+{final_verified - initial_verified})")
    assert final_total == initial_total + 200, f"Expected total {initial_total + 200}, got {final_total}"
    assert final_verified == initial_verified + 200, f"Expected verified {initial_verified + 200}, got {final_verified}"
    print("VERIFICATION COMPLETE: All 200 scholarships are active, verified, and correctly indexed in the database!")


if __name__ == "__main__":
    run_import()
