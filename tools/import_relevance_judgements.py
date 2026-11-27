"""Secure admin CLI tool for importing and validating human relevance judgements.

This tool enforces the strict provenance and consent requirements from AGENTS.md:
- Only real, consented student profile snapshots (anonymized, no PII/names/emails).
- Explicit human review provenance (reviewer ID, review note >= 30 chars, consent note >= 30 chars).
- Must evaluate to deterministically 'eligible' against an independently verified catalogue scholarship.
- Relevance grade must be an integer from 0 to 3.
- Stable pseudonymous profile group tokens (12-64 chars) to prevent data leakage.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Add project root to sys.path
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_PROJECT_ROOT))

from scholarship_finder.database import Session  # noqa: E402
from scholarship_finder.models import Scholarship  # noqa: E402
from scholarship_finder.records import as_dict  # noqa: E402
from scholarship_finder.access import catalogue_visible  # noqa: E402
import scholarship_finder.relevance_learning as learning  # noqa: E402


def validate_and_import(
    file_path: Path | str,
    actor: str,
    dry_run: bool = False,
) -> dict:
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Input file not found: {file_path}")

    # Read items from JSON array or JSONL
    content = file_path.read_text(encoding="utf-8").strip()
    if not content:
        raise ValueError("Input file is empty")

    items = []
    if content.startswith("["):
        items = json.loads(content)
    else:
        for line_no, line in enumerate(content.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Line {line_no}: invalid JSON: {exc}")

    if not items:
        raise ValueError("No items found in input file")

    results = {
        "total": len(items),
        "imported": 0,
        "failed": 0,
        "dry_run": dry_run,
        "errors": [],
    }

    with Session() as db:
        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                results["failed"] += 1
                results["errors"].append({"index": idx, "error": "Item is not a JSON object"})
                continue

            sid = item.get("scholarship_id")
            if not isinstance(sid, int) or isinstance(sid, bool):
                results["failed"] += 1
                results["errors"].append({"index": idx, "error": "Missing or invalid scholarship_id"})
                continue

            row = db.get(Scholarship, sid)
            if not row or not catalogue_visible(row):
                results["failed"] += 1
                results["errors"].append({
                    "index": idx,
                    "scholarship_id": sid,
                    "error": "Scholarship is not a verified, catalogue-visible opportunity",
                })
                continue

            scholarship = as_dict(row)

            # In dry-run mode, we test validation by calling a copy of add_judgement logic
            # without writing to disk.
            if dry_run:
                try:
                    # Validate basic schema prerequisites
                    grade = item.get("relevance")
                    if isinstance(grade, bool) or not isinstance(grade, int) or grade not in range(4):
                        raise ValueError("Relevance must be an integer from 0 to 3")
                    for k in ("human_reviewed", "real_data_confirmed", "consent_confirmed"):
                        if item.get(k) is not True:
                            raise ValueError(f"{k} must be True")
                    results["imported"] += 1
                except Exception as exc:
                    results["failed"] += 1
                    results["errors"].append({"index": idx, "error": str(exc)})
            else:
                try:
                    learning.add_judgement(item, scholarship, actor)
                    results["imported"] += 1
                except Exception as exc:
                    results["failed"] += 1
                    results["errors"].append({"index": idx, "error": str(exc)})

    return results


def check_status() -> dict:
    return learning.status()


def trigger_training(actor: str) -> dict:
    return learning.train(actor)


def trigger_activation(active: bool, actor: str) -> dict:
    return learning.activate(active, actor)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", help="Path to JSON or JSONL file containing human relevance judgements")
    parser.add_argument("--actor", default="cli-reviewer", help="Reviewer identity / actor ID")
    parser.add_argument("--dry-run", action="store_true", help="Validate items without committing to store")
    parser.add_argument("--check-status", action="store_true", help="Check current ranker status and dataset sufficiency")
    parser.add_argument("--train", action="store_true", help="Trigger model training and held-out evaluation")
    parser.add_argument("--activate", action="store_true", help="Activate model if all gates pass")
    parser.add_argument("--disable", action="store_true", help="Deactivate model")

    args = parser.parse_args()

    if args.check_status:
        st = check_status()
        print(json.dumps(st, indent=2))
        return

    if args.train:
        print(f"Triggering training with actor: {args.actor} …")
        report = trigger_training(args.actor)
        print(json.dumps(report, indent=2))
        return

    if args.activate:
        print(f"Attempting activation with actor: {args.actor} …")
        try:
            res = trigger_activation(True, args.actor)
            print("Activation succeeded:")
            print(json.dumps(res, indent=2))
        except Exception as exc:
            print(f"Activation rejected by gates: {exc}")
        return

    if args.disable:
        print(f"Disabling ranker with actor: {args.actor} …")
        res = trigger_activation(False, args.actor)
        print(json.dumps(res, indent=2))
        return

    if args.input:
        print(f"Processing judgements from {args.input} (dry-run={args.dry_run}) …")
        res = validate_and_import(args.input, args.actor, dry_run=args.dry_run)
        print(json.dumps(res, indent=2))
        return

    parser.print_help()


if __name__ == "__main__":
    main()
