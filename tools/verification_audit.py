"""Read-only verification audit for the existing catalogue and optional JSON files."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def read_json_records(path):
    document = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(document, list):
        return document
    if isinstance(document, dict):
        for key in ("records", "scholarships", "candidates"):
            if isinstance(document.get(key), list):
                return document[key]
    raise ValueError("Expected a records array or records/scholarships/candidates object")


def audit(path, json_files=()):
    from scholarship_finder.catalogue_policy import blocker, independently_reviewed, public_record, valid_evidence_url
    from scholarship_finder.eligibility import record_validation
    from scholarship_finder.managed_catalogue import CatalogueInputError, normalize_input
    from scholarship_finder.eligibility_rules import period_check

    with sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        rows = [dict(row) for row in db.execute("SELECT * FROM scholarships ORDER BY id")]
        integrity = [row[0] for row in db.execute("PRAGMA integrity_check")]
        fk_issues = len(db.execute("PRAGMA foreign_key_check").fetchall())
    existing = []
    for row in rows:
        try:
            data = json.loads(row.get("data") or "{}")
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, TypeError):
            data = {}
        fields = {**data, **{key: row.get(key) for key in ("name", "provider", "description", "source_url")}}
        for key in ("award_amount", "award_amount_value"):
            if row.get(key) not in (None, "", 0, 0.0):
                fields[key] = row[key]
        validation = record_validation(fields, check_urls=False)
        negative = blocker(row)
        status = row.get("record_status") or "needs_review"
        if negative and negative[0] == "demo":
            recommendation, reason = "demo_quarantined", negative[2]
        elif status == "rejected":
            recommendation, reason = "rejected", "Existing administrator rejection retained; no automatic restoration."
        elif public_record(row):
            recommendation, reason = "eligible_and_published", "Minimum data and current independent review are present."
        else:
            recommendation = "needs_review"
            if validation["missing_fields"]:
                reason = "Missing required evidence: " + ", ".join(validation["missing_fields"])
            elif validation["suspicious_fields"]:
                reason = "Suspicious information: " + ", ".join(validation["suspicious_fields"])
            elif data.get("field_conflicts") or data.get("manual_import_conflicts"):
                reason = "Conflicting imported fields require administrator review."
            elif not independently_reviewed(row):
                reason = "Minimum fields are present; independent source, reuse-rights and administrator review evidence is missing or stale."
            else:
                reason = "Publication is inactive or blocked by current catalogue policy."
        try:
            period = period_check({**data, **row}).get("period_status", "unknown")
        except (ValueError, TypeError):
            period = "unknown"
        existing.append({"id": row.get("id"), "name": row.get("name"), "verification_status": status,
                         "active": bool(row.get("active")), "published": public_record(row),
                         "application_status": {"open": "open", "not_yet_open": "upcoming", "closed": "closed"}.get(period, "unknown"),
                         "source_url": row.get("source_url"), "source_url_syntax_valid": valid_evidence_url(row.get("source_url")),
                         "source_credibility_independently_confirmed": independently_reviewed(row),
                         "award_or_benefit_documented": "award_or_benefit" not in validation["missing_fields"],
                         "missing_fields": validation["missing_fields"], "suspicious_fields": validation["suspicious_fields"],
                         "conflicts": data.get("field_conflicts") or data.get("manual_import_conflicts") or [],
                         "recommendation": recommendation, "reason": reason})
    supplied = []
    missing_files = []
    for file in json_files:
        file = Path(file)
        if not file.is_file():
            missing_files.append(str(file))
            continue
        for index, raw in enumerate(read_json_records(file), 1):
            if not isinstance(raw, dict):
                supplied.append({"file": str(file), "row": index, "name": None, "recommendation": "needs_review", "reason": "Record must be a JSON object."})
                continue
            try:
                data = normalize_input(raw)
                check = record_validation({"name": data["name"], "source_url": data["source_url"],
                                           "award_amount": data["award_amount"], "amount_value": data["award_amount_value"]}, check_urls=False)
                reason = []
                if check["missing_fields"]: reason.extend(check["missing_fields"])
                if check["suspicious_fields"]: reason.extend(check["suspicious_fields"])
                if data.get("field_conflicts"): reason.append("conflicting aliases")
                supplied.append({"file": str(file), "row": index, "name": data["name"], "source_url": data["source_url"],
                                 "award_or_benefit_documented": "award_or_benefit" not in check["missing_fields"],
                                 "recommendation": "eligible_for_human_review" if not reason else "needs_review",
                                 "reason": reason or ["Minimum data present; official-source credibility, reuse rights and independent administrator approval still require human review."]})
            except CatalogueInputError as exc:
                supplied.append({"file": str(file), "row": index, "name": raw.get("name") or raw.get("scholarship_name") or raw.get("title"),
                                 "recommendation": "needs_review", "reason": [str(exc)]})
    counts = Counter(item["recommendation"] for item in existing)
    input_counts = Counter(item["recommendation"] for item in supplied)
    return {"database": str(Path(path).resolve()), "read_only": True, "integrity_check": integrity,
            "foreign_key_issues": fk_issues, "existing_counts": {"total": len(existing), **dict(counts)},
            "input_files": [str(Path(file).resolve()) for file in json_files], "missing_input_files": missing_files,
            "input_counts": dict(input_counts), "existing_records": existing, "input_records": supplied,
            "limitations": ["URL syntax is checked offline; official ownership and live reachability are not inferred.",
                            "No pending record is auto-verified or published.",
                            "Demo records are kept quarantined; rejected decisions are preserved."]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(os.environ.get("SCHOLARSHIP_DB_PATH") or ROOT / "scholarships.sqlite3"))
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = audit(args.db, args.files)
    rendered = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
