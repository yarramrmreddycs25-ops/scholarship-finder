"""Offline, read-only inventory. Does not import the side-effectful Flask module."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
import sys

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def audit(path):
    from scholarship_finder.eligibility import record_validation
    from scholarship_finder.catalogue_policy import classification, catalogue_stats

    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        db.row_factory = sqlite3.Row
        tables = [
            r[0]
            for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        ]
        counts = {
            t: db.execute(
                'SELECT count(*) FROM "' + t.replace('"', '""') + '"'
            ).fetchone()[0]
            for t in tables
        }
        issues = []
        types = Counter()
        lifecycle = Counter()
        raw_rows = [dict(row) for row in db.execute("SELECT * FROM scholarships")]
        active_catalogue = Counter(
            "active" if row.get("active", 0) in (True, 1) else "inactive"
            for row in raw_rows
        )
        for row in raw_rows:
            row = dict(row)
            types[row.get("source_type") or "unknown"] += 1
            lifecycle[row.get("record_status") or "legacy_unmigrated"] += 1
            try:
                data = json.loads(row.get("data") or "{}")
                if not isinstance(data, dict):
                    raise ValueError("data must be an object")
                validation_fields = {
                        **data,
                        **{
                            k: row[k]
                            for k in ("name", "provider", "description", "source_url")
                        },
                        **{k: row[k] for k in ("award_amount", "award_amount_value") if row.get(k) not in (None, "", 0, 0.0)},
                    }
                validation_fields.update({k: row[k] for k in ("award_amount", "award_amount_value") if row.get(k) not in (None, "", 0, 0.0)})
                result = record_validation(validation_fields, check_urls=False)
                if not result["valid"]:
                    issues.append({"id": row["id"], **result})
            except (ValueError, TypeError, OverflowError):
                issues.append(
                    {
                        "id": row["id"],
                        "error": "malformed record data or numeric eligibility",
                    }
                )
        source_columns = {r[1] for r in db.execute('PRAGMA table_info(sources)')}
        policy_columns = [name for name in ('policy_status','automation_method','adapter_name','health_status','last_error','last_success') if name in source_columns]
        sources = [
            dict(r)
            for r in db.execute(
                "SELECT id, enabled, status, source_type" + ''.join(', ' + name for name in policy_columns) + " FROM sources ORDER BY id"
            )
        ]
        runs = dict(Counter(r[0] for r in db.execute("SELECT status FROM scrape_runs")))
        integrity = [r[0] for r in db.execute("PRAGMA integrity_check")]
        foreign_key_issues = len(db.execute("PRAGMA foreign_key_check").fetchall())
    return {
        "database": str(path.resolve()),
        "read_only": True,
        "integrity_check": integrity,
        "foreign_key_issues": foreign_key_issues,
        "table_counts": counts,
        "scholarships_by_source_type": dict(types),
        "scholarships_by_status": dict(lifecycle),
        "scholarships_by_active_state": dict(active_catalogue),
        "demo_test_fixture_count": sum(
            v for k, v in types.items() if k.casefold() in ("demo", "test", "fixture")
        ),
        "sources": sources,
        "scrape_runs_by_status": runs,
        "catalogue": catalogue_stats(raw_rows),
        "classification_counts": dict(
            Counter(classification(row)["status"] for row in raw_rows)
        ),
        "invalid_record_count": len(issues),
        "invalid_records": issues,
        "validation_scope": "Existing structural validator only; no DNS, fetching, official verification or eligibility confirmation.",
        "models": {
            "artifact_present": (ROOT / "eligibility_model.joblib").is_file(),
            "metadata_present": (ROOT / "model_metadata.json").is_file(),
            "database_metadata_rows": counts.get("model_metadata", 0),
            "notice": "Artifacts are never deserialized; presence does not prove a trained usable model or genuine results.",
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(
            os.environ.get("SCHOLARSHIP_DB_PATH") or ROOT / "scholarships.sqlite3"
        ),
    )
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.db), indent=2))
    except (sqlite3.Error, OSError, StopIteration) as exc:
        parser.exit(1, f"Audit failed without modifying database: {exc}\n")
