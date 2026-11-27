"""Permanent scholarship deletion safety tests against disposable databases."""

import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

from tools.permanently_delete_soft_deleted_scholarships import apply_purge, preview
from tools.db import migrate

ROOT = Path(__file__).resolve().parent


def _create_fixture(tmp_path):
    source = ROOT / "scholarships.sqlite3"
    if not source.exists():
        raise RuntimeError("Local database fixture is required for disposable-copy test")
    db_path = tmp_path / "purge-test.sqlite3"
    with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src, sqlite3.connect(db_path) as dst:
        src.backup(dst)
    migrate(db_path, "upgrade")
    json_path = tmp_path / "scholarships.json"
    json_path.write_text(json.dumps([
        {"id": 990001, "name": "Target fixture A", "provider": "Fixture"},
        {"id": 990002, "name": "Target fixture B", "provider": "Fixture"},
        {"id": 990003, "name": "Unrelated fixture", "provider": "Other"},
    ]))
    with sqlite3.connect(db_path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("UPDATE scholarships SET deleted_at=NULL")
        db.executemany(
            "INSERT INTO scholarships (id,name,provider,description,data,source_url,source_type,record_status,active,deleted_at,fingerprint) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            [
                (990001, "Target fixture A", "Fixture", "Deleted synthetic fixture", "{}", "https://example.org/a", "manual_import", "rejected", 0, "2026-10-01", ""),
                (990002, "Target fixture B", "Fixture", "Deleted synthetic fixture", "{}", "https://example.org/b", "manual_import", "archived", 0, "2026-10-01", ""),
                (990003, "Unrelated fixture", "Other", "Valid unrelated fixture", "{}", "https://example.org/other", "manual_import", "needs_review", 0, None, ""),
            ],
        )
        profile_id = db.execute("SELECT id FROM profiles LIMIT 1").fetchone()[0]
        users_before = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        profiles_before = db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
        db.execute("INSERT INTO applications(profile_id,scholarship_id,status,updated_at) VALUES(?,990001,'Started','2026-10-01')", (profile_id,))
        db.execute("INSERT INTO saved(profile_id,scholarship_id) VALUES(?,990003)", (profile_id,))
        db.execute("INSERT INTO scholarship_changes(scholarship_id,field,changed_at) VALUES(990001,'name','2026-10-01')")
        run_id = db.execute("SELECT id FROM catalogue_audit_runs LIMIT 1").fetchone()[0]
        db.execute("INSERT INTO catalogue_audit_entries(run_id,scholarship_id,reason,before_state,after_state,before_hash,after_hash) VALUES(?,990001,'target fixture','{}','{}','a','b')", (run_id,))
        db.execute("INSERT INTO catalogue_audit_entries(run_id,scholarship_id,reason,before_state,after_state,before_hash,after_hash) VALUES(?,990003,'unrelated fixture','{}','{}','c','d')", (run_id,))
        db.execute("INSERT INTO catalogue_management_audit(scholarship_id,actor_id,operation,backup_path,created_at) VALUES(990001,'admin','delete','fixture','2026-10-01')")
        db.commit()
    return db_path, json_path, users_before, profiles_before


def test_permanent_purge_preserves_users_and_unrelated_data_and_is_idempotent(tmp_path):
    with sqlite3.connect(ROOT / "scholarships.sqlite3") as sdb:
        expected_audit_runs = sdb.execute("SELECT COUNT(*) FROM catalogue_audit_runs").fetchone()[0]
    db_path, json_path, users_before, profiles_before = _create_fixture(tmp_path)
    plan = preview(db_path, json_path)
    assert plan["target_ids"] == [990001, 990002]
    assert len(plan["json_source"]["matched_indexes"]) == 2
    backup_root = tmp_path / "backups"
    first = apply_purge(db_path, json_path, expected_count=2, expected_digest=plan["target_digest"], backup_root=backup_root)
    assert first["deleted"] == 2
    assert first["json_rows_removed"] == 2
    assert first["application_rows_preserved_and_detached"] == 1
    assert Path(first["backup"]).is_file() and Path(first["backup_json"]).is_file()
    with sqlite3.connect(db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM scholarships WHERE id IN(990001,990002)").fetchone()[0] == 0
        assert db.execute("SELECT name,record_status FROM scholarships WHERE id=990003").fetchone() == ("Unrelated fixture", "needs_review")
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == users_before
        assert db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] == profiles_before
        assert db.execute("SELECT profile_id,scholarship_id,deleted_scholarship_id,status FROM applications WHERE deleted_scholarship_id=990001").fetchone()[1:] == (None, 990001, "Started")
        assert db.execute("SELECT COUNT(*) FROM saved WHERE scholarship_id=990003").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM catalogue_audit_entries WHERE scholarship_id=990001").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM catalogue_audit_entries WHERE scholarship_id=990003").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM catalogue_audit_runs").fetchone()[0] == expected_audit_runs
        assert db.execute("SELECT COUNT(*) FROM catalogue_management_audit WHERE scholarship_id=990001").fetchone()[0] == 0
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    assert json.loads(json_path.read_text()) == [{"id": 990003, "name": "Unrelated fixture", "provider": "Other"}]
    second_plan = preview(db_path, json_path)
    assert second_plan["target_count"] == 0
    second = apply_purge(db_path, json_path, expected_count=0, expected_digest=second_plan["target_digest"], backup_root=backup_root)
    assert second["already_empty"] is True and second["deleted"] == 0


def test_stale_plan_is_refused_without_mutation(tmp_path):
    db_path, json_path, _, _ = _create_fixture(tmp_path)
    plan = preview(db_path, json_path)
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE scholarships SET description='changed after preview' WHERE id=990001")
        db.commit()
    try:
        apply_purge(db_path, json_path, expected_count=plan["target_count"], expected_digest=plan["target_digest"], backup_root=tmp_path / "backups")
    except RuntimeError as exc:
        assert "changed since preview" in str(exc)
    else:
        raise AssertionError("stale deletion plan unexpectedly applied")
    with sqlite3.connect(db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM scholarships WHERE id IN(990001,990002)").fetchone()[0] == 2
    assert len(json.loads(json_path.read_text())) == 3


def test_deleted_json_seed_records_cannot_be_reimported(tmp_path):
    db_path, json_path, _, _ = _create_fixture(tmp_path)
    plan = preview(db_path, json_path)
    apply_purge(db_path, json_path, expected_count=plan["target_count"], expected_digest=plan["target_digest"], backup_root=tmp_path / "backups")
    seed_path = tmp_path / "empty-seed.json"
    seed_path.write_text(json.dumps(json.loads(json_path.read_text())))
    env = {**__import__("os").environ, "SCHOLARSHIP_DB_PATH": str(db_path), "SCHOLARSHIP_SEED_PATH": str(seed_path), "APP_ENV": "test", "SCHOLARSHIP_BACKUP_DIR": str(tmp_path / "migration-backups")}
    subprocess.run([sys.executable, "-c", "from app import app, Session, Scholarship; from sqlalchemy import select; from scholarship_finder.bootstrap import import_demo_records; import_demo_records(); db=Session(); assert db.scalar(select(Scholarship.id).where(Scholarship.id.in_([990001,990002]))) is None; db.close()"], cwd=ROOT, env=env, check=True, timeout=30)
