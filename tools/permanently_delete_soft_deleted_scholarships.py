"""Versioned, backed-up purge of scholarships marked deleted_at.

Dry-run is the default. Apply requires the expected target count and digest from
that exact preview. Related student applications are retained with a detached
scholarship FK and the prior ID; saved rows and notifications block the purge.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.backup import backup_database

VERSION = "purge-soft-deleted-scholarships-v1"
DEFAULT_DB = ROOT / "scholarships.sqlite3"
DEFAULT_JSON = ROOT / "scholarships.json"
PURGE_TABLES = {
    "scholarship_changes",
    "catalogue_audit_entries",
    "catalogue_management_audit",
    "official_links",
    "official_link_audit",
}
BLOCKING_TABLES = {"saved", "notifications"}
EXPECTED_TABLE_CHANGES = {
    "scholarships",
    "applications",
    "scholarship_changes",
    "catalogue_audit_entries",
    "catalogue_management_audit",
    "official_links",
    "official_link_audit",
    "collection_identities",
}


def _json_default(value):
    if isinstance(value, bytes):
        return {"bytes_sha256": hashlib.sha256(value).hexdigest()}
    return str(value)


def _row_hash(row):
    encoded = json.dumps(dict(row), sort_keys=True, separators=(",", ":"), default=_json_default)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _connect(path, *, writable=False):
    resolved = Path(path).resolve()
    mode = "rw" if writable else "ro"
    db = sqlite3.connect(resolved.as_uri() + f"?mode={mode}", uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    if not writable:
        db.execute("PRAGMA query_only=ON")
    return db


def _target_rows(db):
    columns = {row[1] for row in db.execute('PRAGMA table_info("scholarships")')}
    if "deleted_at" not in columns:
        raise RuntimeError("Database has no deleted_at field; migrate to 0013_scholarship_soft_delete first")
    return [dict(row) for row in db.execute(
        "SELECT * FROM scholarships WHERE deleted_at IS NOT NULL ORDER BY id"
    )]


def _matching_json_rows(json_path, targets):
    path = Path(json_path)
    if not path.exists():
        return {"path": str(path.resolve()), "exists": False, "row_count": 0, "matched_indexes": [], "original_sha256": None}
    raw = path.read_bytes()
    records = json.loads(raw.decode("utf-8"))
    if not isinstance(records, list):
        raise ValueError("Managed scholarship JSON must contain a top-level array")
    by_id = {row["id"]: row for row in targets}
    by_identity = {
        (str(row.get("name") or "").strip().casefold(), str(row.get("provider") or "").strip().casefold()): row
        for row in targets
    }
    matched = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        identity = (str(record.get("name") or "").strip().casefold(), str(record.get("provider") or "").strip().casefold())
        exact_id = by_id.get(record.get("id"))
        target = exact_id if exact_id and identity == (
            str(exact_id.get("name") or "").strip().casefold(),
            str(exact_id.get("provider") or "").strip().casefold(),
        ) else by_identity.get(identity)
        if target:
            matched.append({"index": index, "id": target["id"], "name": target["name"], "provider": target["provider"]})
    return {
        "path": str(path.resolve()),
        "exists": True,
        "row_count": len(records),
        "matched_indexes": matched,
        "original_sha256": hashlib.sha256(raw).hexdigest(),
    }


def _table_names(db):
    return [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]


def _dependent_counts(db, ids):
    if not ids:
        return {}
    result = {}
    for table in _table_names(db):
        foreign_keys = db.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
        fk = next((row for row in foreign_keys if row[2] == "scholarships" and row[4] == "id"), None)
        # catalogue_management_audit intentionally has no FK, but is keyed by scholarship_id.
        colnames = {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}
        col = fk[3] if fk else ("scholarship_id" if table == "catalogue_management_audit" and "scholarship_id" in colnames else None)
        if not col or table == "scholarships":
            continue
        placeholders = ",".join("?" for _ in ids)
        result[table] = db.execute(
            f'SELECT COUNT(*) FROM "{table}" WHERE "{col}" IN ({placeholders})', ids
        ).fetchone()[0]
    return result


def _counts(db):
    return {table: db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] for table in _table_names(db)}


def _plan_from_connection(db, json_path):
    targets = _target_rows(db)
    ids = [row["id"] for row in targets]
    records = [{"id": row["id"], "name": row["name"], "provider": row["provider"],
                "record_status": row["record_status"], "row_sha256": _row_hash(row)} for row in targets]
    dependent = _dependent_counts(db, ids)
    blocker_counts = {table: dependent.get(table, 0) for table in BLOCKING_TABLES if dependent.get(table, 0)}
    canonical = json.dumps(records, sort_keys=True, separators=(",", ":"))
    return {
        "version": VERSION,
        "database": str(Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve()),
        "target_count": len(records),
        "target_ids": ids,
        "targets": records,
        "target_digest": hashlib.sha256(canonical.encode()).hexdigest(),
        "dependents": dependent,
        "blocking_dependents": blocker_counts,
        "json_source": _matching_json_rows(json_path, targets),
        "table_counts_before": _counts(db),
    }


def preview(database=DEFAULT_DB, json_path=DEFAULT_JSON):
    with _connect(database) as db:
        return _plan_from_connection(db, json_path)


def _write_json_without_targets(path, match_info):
    path = Path(path)
    if not match_info["exists"] or not match_info["matched_indexes"]:
        return None
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != match_info["original_sha256"]:
        raise RuntimeError("Scholarship JSON changed since preview; refresh the plan")
    records = json.loads(raw.decode("utf-8"))
    remove_indexes = {entry["index"] for entry in match_info["matched_indexes"]}
    retained = [record for index, record in enumerate(records) if index not in remove_indexes]
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(retained, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        return Path(temp_name)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def apply_purge(database, json_path, *, expected_count, expected_digest, backup_root=None):
    database = Path(database).resolve()
    json_path = Path(json_path).resolve()
    with _connect(database, writable=True) as db:
        db.execute("BEGIN IMMEDIATE")
        original_json = json_path.read_bytes() if json_path.exists() else None
        changed_json_path = None
        try:
            plan = _plan_from_connection(db, json_path)
            if plan["target_count"] != expected_count or plan["target_digest"] != expected_digest:
                raise RuntimeError("Target set changed since preview; refusing stale permanent-delete plan")
            if plan["blocking_dependents"]:
                raise RuntimeError("Protected saved/notification records reference the target set: " + json.dumps(plan["blocking_dependents"]))
            if not plan["target_count"]:
                db.rollback()
                return {"version": VERSION, "deleted": 0, "already_empty": True, "target_digest": plan["target_digest"], "backup": None}
            ids = plan["target_ids"]
            placeholders = ",".join("?" for _ in ids)
            # Build and verify a full online backup before modifying either source.
            root = Path(backup_root) if backup_root else ROOT / "private_backups" / "permanent-scholarship-delete"
            backup_file = backup_database(database, root)
            backup_dir = backup_file.parent
            if original_json is not None:
                json_backup = backup_dir / json_path.name
                shutil.copy2(json_path, json_backup)
                json_backup.chmod(0o600)
            target_manifest = backup_dir / "purge-targets.json"
            target_manifest.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
            target_manifest.chmod(0o600)
            temp_json = _write_json_without_targets(json_path, plan["json_source"])
            if temp_json:
                temp_json.replace(json_path)
                changed_json_path = json_path

            before_counts = plan["table_counts_before"]
            unchanged_scholarships = {
                row["id"]: row["row_sha256"] for row in plan["targets"]
            }
            other_rows = {
                row["id"]: _row_hash(row)
                for row in db.execute("SELECT * FROM scholarships ORDER BY id")
                if row["id"] not in set(ids)
            }
            app_rows_before = [dict(row) for row in db.execute("SELECT * FROM applications ORDER BY id")]

            # Preserve application rows and statuses while detaching FK references.
            app_changes = db.execute(
                f"UPDATE applications SET deleted_scholarship_id=scholarship_id, scholarship_id=NULL WHERE scholarship_id IN ({placeholders})",
                ids,
            ).rowcount
            for table in ("scholarship_changes", "catalogue_audit_entries", "official_links", "official_link_audit", "collection_identities"):
                if table in before_counts:
                    db.execute(f'DELETE FROM "{table}" WHERE scholarship_id IN ({placeholders})', ids)
            if "catalogue_management_audit" in before_counts:
                db.execute(f'DELETE FROM catalogue_management_audit WHERE scholarship_id IN ({placeholders})', ids)
            deleted = db.execute(f"DELETE FROM scholarships WHERE id IN ({placeholders}) AND deleted_at IS NOT NULL", ids).rowcount
            if deleted != expected_count:
                raise RuntimeError(f"Deleted {deleted} rows; expected {expected_count}; transaction rolled back")

            remaining = db.execute(f"SELECT COUNT(*) FROM scholarships WHERE id IN ({placeholders})", ids).fetchone()[0]
            if remaining:
                raise RuntimeError("Target scholarships remain after deletion")
            after_other_rows = {row["id"]: _row_hash(row) for row in db.execute("SELECT * FROM scholarships ORDER BY id")}
            if after_other_rows != other_rows:
                raise RuntimeError("A non-target scholarship changed during purge")
            apps_after = [dict(row) for row in db.execute("SELECT * FROM applications ORDER BY id")]
            if len(apps_after) != len(app_rows_before):
                raise RuntimeError("Application row count changed during purge")
            for before, after in zip(app_rows_before, apps_after):
                if before["scholarship_id"] in ids:
                    if after["scholarship_id"] is not None or after["deleted_scholarship_id"] != before["scholarship_id"]:
                        raise RuntimeError("Application history was not detached safely")
                    for key in before:
                        if key not in ("scholarship_id", "deleted_scholarship_id") and before[key] != after[key]:
                            raise RuntimeError("A non-reference application field changed")
                elif before != after:
                    raise RuntimeError("An unrelated application changed")
            current_counts = _counts(db)
            unexpected = {
                table: (before_counts.get(table), current_counts.get(table))
                for table in before_counts
                if table not in EXPECTED_TABLE_CHANGES and before_counts[table] != current_counts.get(table)
            }
            if unexpected:
                raise RuntimeError("Unexpected table count changes: " + json.dumps(unexpected))
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("SQLite integrity check failed")
            foreign = db.execute("PRAGMA foreign_key_check").fetchall()
            if foreign:
                raise RuntimeError("SQLite foreign-key check failed: " + repr(foreign[:5]))
            db.commit()
            return {
                "version": VERSION,
                "deleted": deleted,
                "application_rows_preserved_and_detached": app_changes,
                "json_rows_removed": len(plan["json_source"]["matched_indexes"]),
                "target_digest": plan["target_digest"],
                "backup": str(backup_file),
                "backup_json": str(backup_dir / json_path.name) if original_json is not None else None,
                "target_manifest": str(target_manifest),
                "integrity": "ok",
                "foreign_key_issues": 0,
                "table_counts_after": current_counts,
            }
        except BaseException:
            db.rollback()
            if changed_json_path and original_json is not None:
                fd, restore_name = tempfile.mkstemp(prefix=f".{json_path.name}.restore.", dir=json_path.parent)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(original_json)
                    stream.flush()
                    os.fsync(stream.fileno())
                Path(restore_name).replace(json_path)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--json", type=Path, default=DEFAULT_JSON)
    parser.add_argument("--backup-root", type=Path)
    parser.add_argument("--apply", action="store_true", help="Permanently delete only after reviewing the dry-run digest")
    parser.add_argument("--expected-count", type=int)
    parser.add_argument("--expected-digest")
    args = parser.parse_args()
    if not args.apply:
        print(json.dumps(preview(args.db, args.json), indent=2, ensure_ascii=False))
        return
    if args.expected_count is None or not args.expected_digest:
        parser.error("--apply requires --expected-count and --expected-digest from a fresh dry run")
    result = apply_purge(args.db, args.json, expected_count=args.expected_count,
                         expected_digest=args.expected_digest, backup_root=args.backup_root)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
