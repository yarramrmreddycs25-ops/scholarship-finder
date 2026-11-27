"""Read-only planning and locked, backed-up, reversible status changes.

Uses raw SQLite deliberately: legacy JSON, scholarship details and typed projection
must remain byte-for-byte unchanged during cleanup and reversion.
"""

from collections import Counter
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

from .catalogue_policy import (
    VERSION,
    classification,
    blocker,
    payload,
    valid_evidence_url,
    catalogue_stats,
    verification_subject_hash,
)
from .eligibility import record_validation
from tools.backup import backup_database

STATE_FIELDS = (
    "record_status",
    "active",
    "last_verified",
    "status_changed_at",
    "verification_evidence",
)


def row_hash(row):
    row = dict(row)
    row.setdefault("verification_evidence", None)
    return hashlib.sha256(
        json.dumps(row, sort_keys=True, default=str).encode()
    ).hexdigest()


def state(row):
    return {key: row.get(key) for key in STATE_FIELDS}


def read_rows(db):
    return [dict(row) for row in db.execute("SELECT * FROM scholarships ORDER BY id")]


def connect(path, writable=False):
    db = sqlite3.connect(
        Path(path).resolve().as_uri() + ("?mode=rw" if writable else "?mode=ro"),
        uri=True,
        timeout=10,
    )
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    if not writable:
        db.execute("PRAGMA query_only=ON")
    return db


def make_plan(rows):
    entries = []
    after = Counter()
    before = Counter()
    for row in rows:
        result = (
            {"status": row["record_status"], "code": "deleted_record_preserved",
             "reason": "Deleted tombstone is immutable in cleanup; restore it only through an explicit recovery procedure."}
            if row.get("deleted_at") is not None else classification(row)
        )
        before[row["record_status"]] += 1
        after[result["status"]] += 1
        entries.append(
            {
                "id": row["id"],
                "name": row["name"],
                "source_url": row.get("source_url"),
                "before_status": row["record_status"],
                "proposed_status": result["status"],
                "code": result["code"],
                "reason": result["reason"],
                "before_hash": row_hash(row),
            }
        )
    return {
        "policy_version": VERSION,
        "record_count": len(rows),
        "before_counts": dict(before),
        "proposed_counts": dict(after),
        "entries": entries,
        "scope": "Offline classification only. No record is newly verified; no scholarship details are changed or fetched.",
    }


def dry_run(path):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        rows = read_rows(db)
        return {**make_plan(rows), "public_catalogue": catalogue_stats(rows)}


@contextmanager
def locked(path):
    db = connect(path, writable=True)
    try:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        if version not in ("0004_catalogue", "0005_sources", "0006_extraction", "0007_links", "0008_documents", "0009_jobs", "0010_discovery", "0011_source_http", "0012_active_catalogue", "0013_scholarship_soft_delete", "0014_detach_deleted_application_history"):
            raise ValueError(
                "Upgrade the database to 0004_catalogue before applying decisions"
            )
        backup = backup_database(path)
        yield db, str(backup)
        if (
            db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or db.execute("PRAGMA foreign_key_check").fetchall()
        ):
            raise RuntimeError(
                "Integrity/foreign-key check failed; transaction rolled back"
            )
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def start_run(db, operation, actor, backup, reverts=None):
    run_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat(sep=" ")
    db.execute(
        "INSERT INTO catalogue_audit_runs (id,operation,actor,created_at,policy_version,backup_path,reverts_run_id) VALUES (?,?,?,?,?,?,?)",
        (run_id, operation, actor, now, VERSION, backup, reverts),
    )
    return run_id, now


def save_decision(db, run_id, row, target_state, reason):
    before = state(row)
    if before != target_state:
        db.execute(
            "UPDATE scholarships SET record_status=?,active=?,last_verified=?,status_changed_at=?,verification_evidence=? WHERE id=?",
            tuple(target_state[key] for key in STATE_FIELDS) + (row["id"],),
        )
    updated = dict(
        db.execute("SELECT * FROM scholarships WHERE id=?", (row["id"],)).fetchone()
    )
    db.execute(
        "INSERT INTO catalogue_audit_entries (run_id,scholarship_id,reason,before_state,after_state,before_hash,after_hash) VALUES (?,?,?,?,?,?,?)",
        (
            run_id,
            row["id"],
            reason,
            json.dumps(before),
            json.dumps(state(updated)),
            row_hash(row),
            row_hash(updated),
        ),
    )
    return {
        "id": row["id"],
        "name": row["name"],
        "before_status": before["record_status"],
        "after_status": updated["record_status"],
        "changed": before != state(updated),
        "reason": reason,
    }


def apply_plan(path, plan, actor="cli:local-operator"):
    with locked(path) as (db, backup):
        rows = read_rows(db)
        current = make_plan(rows)
        if (
            plan.get("policy_version") != VERSION
            or plan.get("entries") != current["entries"]
            or plan.get("record_count") != len(rows)
        ):
            raise ValueError(
                "Dry-run plan is stale, altered or from another database/policy; run dry-run again"
            )
        run_id, now = start_run(db, "cleanup", actor, backup)
        decisions = []
        for row, entry in zip(rows, current["entries"]):
            target = entry["proposed_status"]
            new = state(row)
            if target != row["record_status"] or (target != "verified" and row.get("active")) or (
                target != "verified"
                and (row.get("last_verified") or row.get("verification_evidence"))
            ):
                new.update(
                    record_status=target,
                    active=bool(row.get("active")) if target == "verified" else False,
                    last_verified=row.get("last_verified")
                    if target == "verified"
                    else None,
                    verification_evidence=row.get("verification_evidence")
                    if target == "verified"
                    else None,
                    status_changed_at=now,
                )
            decisions.append(
                save_decision(
                    db, run_id, row, new, entry["code"] + ": " + entry["reason"]
                )
            )
        if db.execute("SELECT COUNT(*) FROM scholarships").fetchone()[0] != len(rows):
            raise RuntimeError("Scholarship count changed; rolling back")
        return {
            "run_id": run_id,
            "operation": "cleanup",
            "backup": backup,
            "changed_count": sum(d["changed"] for d in decisions),
            "record_count": len(rows),
            "decisions": decisions,
            "after_counts": make_plan(read_rows(db))["before_counts"],
        }


def revert_run(path, run_id, actor="cli:local-operator"):
    with locked(path) as (db, backup):
        run = db.execute(
            "SELECT * FROM catalogue_audit_runs WHERE id=?", (run_id,)
        ).fetchone()
        if not run:
            raise ValueError("Audit run not found")
        entries = db.execute(
            "SELECT * FROM catalogue_audit_entries WHERE run_id=? ORDER BY id",
            (run_id,),
        ).fetchall()
        rows = []
        for entry in entries:
            row = db.execute(
                "SELECT * FROM scholarships WHERE id=?", (entry["scholarship_id"],)
            ).fetchone()
            if not row or row_hash(dict(row)) != entry["after_hash"]:
                raise ValueError(
                    "A record changed after that run; atomic reversion refused to avoid overwriting later work"
                )
            rows.append(dict(row))
        new_id, now = start_run(db, "revert", actor, backup, reverts=run_id)
        changes = [
            save_decision(
                db,
                new_id,
                row,
                {**state(row), **json.loads(entry["before_state"])},
                f"Revert audit run {run_id}",
            )
            for row, entry in zip(rows, entries)
        ]
        return {
            "run_id": new_id,
            "reverts_run_id": run_id,
            "backup": backup,
            "decisions": changes,
        }


def review_record(path, scholarship_id, action, actor_id, body):
    """Only called by an authenticated admin route; proof records that review."""
    if action not in ("approve", "reject", "restore", "demo", "candidate", "archived"):
        raise ValueError("Invalid review action")
    with locked(path) as (db, backup):
        found = db.execute(
            "SELECT * FROM scholarships WHERE id=?", (scholarship_id,)
        ).fetchone()
        if not found:
            raise LookupError("Scholarship not found")
        row = dict(found)
        if row.get("deleted_at") is not None:
            raise RuntimeError("Deleted scholarships are audit-only and cannot be approved, rejected, or restored through review")
        if body.get("expected_hash") and body["expected_hash"] != row_hash(row):
            raise RuntimeError(
                "Record changed since inspection; refresh before reviewing"
            )
        if action == "reject" and not (body.get("reason") or body.get("review_note")):
            raise ValueError("A specific rejection reason is required")
        note = (
            body.get("review_note")
            or body.get("reason")
            or f"Administrator requested {action} through the review API"
        )
        if not isinstance(note, str) or len(note.strip()) < 10 or len(note) > 4000:
            raise ValueError("Provide a review reason of 10–4000 characters")
        negative = blocker(row)
        if action == "approve":
            if negative:
                raise RuntimeError(
                    "Demo, navigation, advertising or generic listing records cannot be approved; restore only returns an item to review"
                )
            fields = {
                **payload(row),
                **{
                    key: row[key]
                    for key in ("name", "provider", "description", "source_url")
                },
            }
            for key in ("award_amount", "award_amount_value"):
                if row.get(key) not in (None, "", 0, 0.0):
                    fields[key] = row[key]
            try:
                valid = record_validation(fields, check_urls=False)["valid"]
            except (ValueError, TypeError, OverflowError):
                valid = False
            data = payload(row)
            conflicts = data.get("field_conflicts") or data.get("manual_import_conflicts")
            valid = valid and not conflicts
            if not valid:
                raise RuntimeError(
                    "Scholarship name, official source, and documented award/benefit are required; questionable source or benefit requires review"
                )
            if (
                body.get("source_checked") is not True
                or body.get("reuse_rights_confirmed") is not True
                or body.get("education_eligibility_checked") is not True
                or len(note.strip()) < 20
                or not valid_evidence_url(body.get("evidence_url"))
            ):
                raise ValueError(
                    "Approval requires source and reuse-rights confirmation, review of known eligibility/unknowns, a source URL and a review note of at least 20 characters"
                )
        if (
            negative
            and negative[0] == "demo"
            and action in ("restore", "candidate", "approve")
        ):
            raise RuntimeError(
                "Sample/demo/test records cannot be restored as real scholarship candidates"
            )
        run_id, now = start_run(db, "review", "admin:" + actor_id, backup)
        target = {
            "approve": "verified",
            "reject": "rejected",
            "restore": "needs_review",
            "demo": "demo",
            "candidate": "candidate",
            "archived": "archived",
        }[action]
        target_active = action == "approve"
        proof = None
        if action == "approve":
            proof = json.dumps(
                {
                    "reviewer_id": actor_id,
                    "subject_hash": verification_subject_hash(row),
                    "source_checked": True,
                    "reuse_rights_confirmed": True,
                    "note": note.strip(),
                    "evidence_url": body["evidence_url"],
                    "checked_at": now,
                    "verified_fields": ["name", "scholarship_identity", "award_or_benefit", "source", "known_eligibility"],
                }
            )
        result = save_decision(
            db,
            run_id,
            row,
            {
                "record_status": target,
                "active": target_active,
                "last_verified": now if target == "verified" else None,
                "status_changed_at": now,
                "verification_evidence": proof,
            },
            note.strip(),
        )
        return {"run_id": run_id, **result, "backup": backup}
