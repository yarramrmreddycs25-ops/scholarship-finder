"""Safe repeatable importer for reviewed scholarship JSON; dry-run is the default.

Application imports remain needs_review/inactive. This tool never verifies or
publishes records. Import only official material whose reuse rights were reviewed.
"""

import argparse
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def rows_from(document):
    if isinstance(document, list):
        return document
    if isinstance(document, dict):
        for key in ("records", "scholarships", "candidates"):
            if isinstance(document.get(key), list):
                return document[key]
    raise ValueError("JSON must be a list or an object containing records, scholarships, or candidates")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--db", type=Path, help="SQLite path (defaults to SCHOLARSHIP_DB_PATH/project database)")
    parser.add_argument("--apply", action="store_true", help="Import as pending, inactive candidates after backup")
    parser.add_argument("--official-material-url", help="Admin-reviewed official material URL (required with --apply)")
    parser.add_argument("--rights-confirmed", action="store_true", help="Confirm official material reuse rights were reviewed")
    parser.add_argument("--rights-note", help="Review note, at least 20 characters")
    parser.add_argument("--rights-evidence-url", help="Optional source URL documenting reuse terms")
    args = parser.parse_args(argv)
    if args.db:
        os.environ["SCHOLARSHIP_DB_PATH"] = str(args.db.resolve())
    all_rows = []
    source_files = []
    try:
        for path in args.files:
            document = json.loads(path.read_text(encoding="utf-8-sig"))
            found = rows_from(document)
            all_rows.extend(found)
            source_files.append(str(path.resolve()))
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        parser.error(f"Unable to read input JSON: {exc}")

    from scholarship_finder.managed_catalogue import CatalogueInputError, normalize_input
    from scholarship_finder.eligibility import record_validation
    normalized_rows, entries = [], []
    for index, raw in enumerate(all_rows, 1):
        if not isinstance(raw, dict):
            entries.append({"row": index, "status": "needs_review", "reason": "Record must be a JSON object"})
            continue
        try:
            data = normalize_input(raw)
            normalized_rows.append(data)
            check = record_validation({
                "name": data["name"], "source_url": data["source_url"],
                "award_amount": data["award_amount"], "amount_value": data["award_amount_value"],
                "benefit": data["award_amount"],
            }, check_urls=False)
            reason = []
            if check["missing_fields"]:
                reason.extend(check["missing_fields"])
            if check["suspicious_fields"]:
                reason.extend(check["suspicious_fields"])
            if data.get("field_conflicts"):
                reason.append("Conflicting JSON field aliases")
            entries.append({"row": index, "name": data["name"], "source_url": data["source_url"],
                            "award_or_benefit_documented": "award_or_benefit" not in check["missing_fields"],
                            "status": "eligible_for_administrator_review" if not reason else "needs_review",
                            "reason": reason or ["Minimum data present; independent source/reuse review and approval still required"]})
        except CatalogueInputError as exc:
            entries.append({"row": index, "name": raw.get("name") or raw.get("scholarship_name") or raw.get("title"),
                            "status": "needs_review", "reason": [str(exc)]})

    print(json.dumps({"dry_run": not args.apply, "files": source_files, "record_count": len(all_rows),
                      "eligible_for_administrator_review": sum(e["status"] == "eligible_for_administrator_review" for e in entries),
                      "needs_review": sum(e["status"] == "needs_review" for e in entries),
                      "entries": entries}, indent=2, ensure_ascii=False))
    if not args.apply:
        return 0
    if not args.rights_confirmed or not args.official_material_url or len((args.rights_note or "").strip()) < 20:
        parser.error("--apply requires --official-material-url, --rights-confirmed, and --rights-note of at least 20 characters")
    material_host = urlsplit(args.official_material_url).hostname
    if not material_host:
        parser.error("--official-material-url must be a valid HTTP(S) URL")
    for raw in all_rows:
        if not isinstance(raw, dict):
            continue
        try:
            data = normalize_input(raw)
        except CatalogueInputError:
            continue
        host = urlsplit(data.get("source_url") or "").hostname
        if not host or host.casefold() != material_host.casefold():
            parser.error("Each imported record source must match the reviewed official material host; review files separately otherwise")
    from scholarship_finder.managed_catalogue import bulk_import
    pending = []
    for raw in all_rows:
        if not isinstance(raw, dict):
            continue
        record = {**raw, "active": False}
        record["manual_material_review"] = {"official_url": args.official_material_url,
            "rights_confirmed": True, "rights_evidence_url": args.rights_evidence_url,
            "note": args.rights_note.strip(), "reviewer_id": "cli:manual-material-import"}
        pending.append(record)
    result = bulk_import(pending, "cli:manual-material-import")
    print(json.dumps({"apply_result": result, "notice": "Every imported record remains inactive and needs_review pending human verification."}, indent=2))
    return 0 if result["rejected"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
