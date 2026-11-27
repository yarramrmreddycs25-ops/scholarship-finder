"""Offline scholarship audit. Default/dry-run never writes; apply/revert are backed up."""

import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scholarship_finder.catalogue_audit import dry_run, apply_plan, revert_run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.getenv("SCHOLARSHIP_DB_PATH") or ROOT / "scholarships.sqlite3"),
    )
    parser.add_argument(
        "mode", choices=["dry-run", "apply", "revert"], nargs="?", default="dry-run"
    )
    parser.add_argument(
        "--plan",
        type=Path,
        help="Previously inspected dry-run JSON (required for apply)",
    )
    parser.add_argument("--run-id", help="Audit run to reverse (required for revert)")
    args = parser.parse_args()
    try:
        if args.mode == "dry-run":
            result = dry_run(args.db)
        elif args.mode == "apply":
            if not args.plan:
                parser.error("apply requires --plan from a reviewed dry-run")
            result = apply_plan(args.db, json.loads(args.plan.read_text()))
        else:
            if not args.run_id:
                parser.error("revert requires --run-id")
            result = revert_run(args.db, args.run_id)
        print(json.dumps(result, indent=2))
    except (ValueError, RuntimeError, LookupError, OSError) as exc:
        parser.exit(1, f"No partial changes committed: {exc}\n")


if __name__ == "__main__":
    main()
