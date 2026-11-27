"""Migration safety and normalized-data behavior on disposable databases only."""

from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from migrations.legacy_schema import Base as LegacyBase
from scholarship_finder.models import Scholarship
from scholarship_finder.normalization_v1 import normalize
from tools.db import migrate

ROOT = Path(__file__).resolve().parent
LEGACY_COLUMNS = (
    "id",
    "name",
    "provider",
    "description",
    "data",
    "source_url",
    "source_type",
    "retrieved_at",
    "last_verified",
    "fingerprint",
)


def rows(path):
    with sqlite3.connect(path) as db:
        return db.execute(
            "SELECT " + ",".join(LEGACY_COLUMNS) + " FROM scholarships ORDER BY id"
        ).fetchall()


def all_legacy_rows(path):
    with sqlite3.connect(path) as db:
        result = {}
        for table in LegacyBase.metadata.sorted_tables:
            cols = ",".join('"' + c.name + '"' for c in table.columns)
            result[table.name] = db.execute(
                f'SELECT {cols} FROM "{table.name}" ORDER BY 1'
            ).fetchall()
        return result


@pytest.fixture
def legacy_db(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    engine = create_engine(f"sqlite:///{path}")
    LegacyBase.metadata.create_all(engine)
    engine.dispose()
    with sqlite3.connect(path) as db:
        # Synthetic parser fixtures, never public results or training outcomes.
        records = [
            (
                1,
                "Legacy demo scholarship",
                "Test provider",
                "Fixture only",
                json.dumps(
                    {"minimum_cgpa": 7.5, "extra_legacy_key": {"preserve": True}}
                ),
                None,
                "demo",
                None,
                None,
                "",
            ),
            (
                2,
                "Recorded scholarship fixture",
                "Test provider",
                "Fixture only",
                json.dumps(
                    {
                        "amount": "Published award text",
                        "amount_value": 5000,
                        "study_levels": ["Undergraduate"],
                        "year_of_study": 2,
                        "eligible_courses": ["Science"],
                        "eligible_states": ["Test state"],
                        "eligible_categories": ["Test category"],
                        "minimum_percentage": 75,
                        "minimum_cgpa": 3.2,
                        "cgpa_scale": 4,
                        "maximum_income": 100000,
                        "required_documents": ["Marksheet"],
                        "opening_date": "2026-10-01",
                        "deadline": "2026-10-31",
                        "application_url": "https://example.org/apply",
                        "details_url": "https://example.org/details",
                        "field_provenance": {
                            "deadline": {
                                "evidence": "Fixture states 2026-10-31",
                                "url": "https://example.org/source",
                            }
                        },
                    }
                ),
                "https://example.org/source",
                "manual_import",
                "2026-10-01 00:00:00",
                None,
                "",
            ),
            (
                3,
                "Malformed scholarship fixture",
                "Unknown",
                "",
                "{bad json",
                None,
                "manual_import",
                None,
                None,
                "",
            ),
            (
                4,
                "Verified legacy fixture",
                "Test provider",
                "Fixture only",
                "{}",
                "https://example.org/source",
                "manual_import",
                None,
                "2026-10-01 00:00:00",
                "",
            ),
        ]
        db.executemany(
            "INSERT INTO scholarships ("
            + ",".join(LEGACY_COLUMNS)
            + ") VALUES ("
            + ",".join("?" for _ in LEGACY_COLUMNS)
            + ")",
            records,
        )
    return path


def test_legacy_roundtrip_preserves_all_data_and_unknowns(legacy_db):
    before = all_legacy_rows(legacy_db)
    backup = migrate(legacy_db, "upgrade")
    assert backup and Path(backup).is_file()
    assert all_legacy_rows(legacy_db) == before
    engine = create_engine(f"sqlite:///{legacy_db}")
    with Session(engine) as db:
        demo = db.get(Scholarship, 1)
        assert demo.record_status == "demo"
        assert demo.minimum_cgpa == 7.5 and demo.cgpa_scale is None
        assert demo.details_url is None and demo.application_url is None
        assert demo.missing_information["cgpa_scale"] == "not_recorded_in_legacy_data"
        row = db.get(Scholarship, 2)
        assert row.record_status == "candidate"
        assert row.opening_date == date(2026, 10, 1)
        assert row.deadline == date(2026, 10, 31)
        assert row.cgpa_scale == 4 and row.minimum_cgpa == 3.2
        assert row.eligible_years == ["2"]
        assert row.source_url != row.details_url != row.application_url
        assert (
            row.field_evidence["deadline"]["source_evidence"]["evidence"]
            == "Fixture states 2026-10-31"
        )
        assert (
            db.get(Scholarship, 3).missing_information["deadline"]
            == "malformed_legacy_data"
        )
        assert db.get(Scholarship, 4).record_status == "verified"
    engine.dispose()
    migrate(legacy_db, "downgrade", "0001_legacy")
    assert all_legacy_rows(legacy_db) == before
    migrate(legacy_db, "upgrade")
    assert all_legacy_rows(legacy_db) == before
    with sqlite3.connect(legacy_db) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert (
            db.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            == "0014_detach_deleted_application_history"
        )


def test_actual_database_copy_roundtrip(tmp_path):
    """Read the user's DB only to make an online backup into pytest's temp dir."""
    source = ROOT / "scholarships.sqlite3"
    if not source.exists():
        pytest.skip(
            "No local database; synthetic legacy migration coverage remains active"
        )
    before_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    path = tmp_path / "production-copy.sqlite3"
    with (
        sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src,
        sqlite3.connect(path) as dest,
    ):
        src.backup(dest)
    before = all_legacy_rows(path)
    migrate(path, "upgrade")
    assert all_legacy_rows(path) == before
    with sqlite3.connect(path) as db:
        protected = any(
            db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in (
                "users",
                "auth_sessions",
                "document_results",
                "catalogue_audit_runs",
            )
        )
    if protected:
        with pytest.raises(RuntimeError, match="Refusing to"):
            migrate(path, "downgrade", "0001_legacy")
        assert all_legacy_rows(path) == before
        assert hashlib.sha256(source.read_bytes()).hexdigest() == before_hash
        return
    migrate(path, "downgrade", "0001_legacy")
    assert all_legacy_rows(path) == before
    migrate(path, "upgrade")
    assert all_legacy_rows(path) == before
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before_hash


def test_new_orm_writes_sync_and_lifecycle_survives_roundtrip(legacy_db):
    migrate(legacy_db, "upgrade")
    engine = create_engine(f"sqlite:///{legacy_db}")
    with Session(engine) as db:
        row = db.get(Scholarship, 2)
        row.data = {**row.data, "minimum_percentage": 80}
        row.record_status = "archived"
        row.status_changed_at = datetime(2026, 10, 24, tzinfo=timezone.utc)
        db.commit()
        assert row.minimum_percentage == 80
        row.description = "Updated fixture"
        db.commit()
        assert row.record_status == "archived"
    engine.dispose()
    before = rows(legacy_db)
    migrate(legacy_db, "downgrade", "0001_legacy")
    migrate(legacy_db, "upgrade")
    assert rows(legacy_db) == before
    with sqlite3.connect(legacy_db) as db:
        status, changed = db.execute(
            "SELECT record_status, status_changed_at FROM scholarships WHERE id=2"
        ).fetchone()
        assert status == "archived" and changed.startswith("2026-10-24")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE scholarships SET record_status='invented' WHERE id=2")


def test_downgrade_base_refuses_to_remove_records(legacy_db):
    migrate(legacy_db, "upgrade")
    before = all_legacy_rows(legacy_db)
    with pytest.raises(RuntimeError, match="Refusing to drop populated"):
        migrate(legacy_db, "downgrade", "base")
    assert all_legacy_rows(legacy_db) == before
    with sqlite3.connect(legacy_db) as db:
        assert (
            db.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            == "0014_detach_deleted_application_history"
        )


def test_unknown_and_invalid_values_are_never_invented():
    result = normalize(
        {
            "data": {
                "minimum_cgpa": 5,
                "cgpa_scale": 4,
                "deadline": "10/11/2026",
                "maximum_income": "NaN",
                "eligible_states": [],
            },
            "source_url": "https://example.org/source",
        }
    )
    assert result["minimum_cgpa"] is None
    assert result["deadline"] is None
    assert result["maximum_income"] is None
    assert result["eligible_states"] is None
    assert result["details_url"] is None and result["application_url"] is None
    assert (
        result["missing_information"]["deadline"] == "invalid_or_ambiguous_legacy_value"
    )
    assert (
        result["field_evidence"]["deadline"]["evidence_status"]
        == "source_evidence_not_recorded"
    )


def test_service_imports_have_no_database_or_scheduler_side_effects(tmp_path):
    path = tmp_path / "must-not-exist.sqlite3"
    env = {**os.environ, "SCHOLARSHIP_DB_PATH": str(path)}
    code = """
import scholarship_finder.models
import scholarship_finder.security
import scholarship_finder.eligibility
import scholarship_finder.recommendations
import scholarship_finder.routes
import scholarship_finder.managed_catalogue
import threading
assert not any('APScheduler' in t.name for t in threading.enumerate())
"""
    subprocess.run(
        [sys.executable, "-c", code], env=env, cwd=ROOT, check=True, timeout=30
    )
    assert not path.exists()


def test_older_scrape_schema_adoption_is_explicit_and_preserves_rows(legacy_db):
    with sqlite3.connect(legacy_db) as db:
        db.execute("ALTER TABLE scrape_runs DROP COLUMN result")
        db.execute(
            "INSERT INTO scrape_runs (id, url, status, message, created_at) VALUES (1, 'https://example.org', 'no_records', 'Fixture only', '2026-10-01')"
        )
    original = rows(legacy_db)
    migrate(legacy_db, "upgrade")
    assert rows(legacy_db) == original
    with sqlite3.connect(legacy_db) as db:
        assert db.execute("SELECT id, result FROM scrape_runs").fetchone() == (1, None)


def test_failed_adoption_rolls_back_without_partial_schema_or_data_loss(legacy_db):
    with sqlite3.connect(legacy_db) as db:
        db.execute("ALTER TABLE scholarships DROP COLUMN fingerprint")
        original = list(db.iterdump())
    with pytest.raises(RuntimeError, match="missing columns"):
        migrate(legacy_db, "upgrade")
    with sqlite3.connect(legacy_db) as db:
        assert list(db.iterdump()) == original


def test_normalized_import_and_lifecycle_api_on_disposable_database(tmp_path):
    env = {
        **os.environ,
        "SCHOLARSHIP_DB_PATH": str(tmp_path / "api.sqlite3"),
        "SCHOLARSHIP_SOURCES": "",
    }
    code = """
from app import app, Session, Scholarship
from sqlalchemy import select
from security_test_support import authenticated_client
client, user, pid = authenticated_client(app)
assert client.patch('/api/scholarships/999999/status', json={'status': 'unknown'}).status_code == 400
assert client.patch('/api/scholarships/999999/status', json={'status': 'archived'}).status_code == 404
with Session() as db:
    row = Scholarship(name='Synthetic lifecycle fixture', provider='Fixture provider', description='Temporary software test', source_type='test', data={'minimum_cgpa': 7})
    db.add(row); db.commit(); sid = row.id
assert client.patch(f'/api/scholarships/{sid}/status', json={'status': 'verified'}).status_code == 409
assert client.patch(f'/api/scholarships/{sid}/status', json={'status': 'archived'}).status_code == 200
assert sid not in [i['id'] for i in client.get('/api/scholarships?per_page=50').json['items']]
assert sid not in [i['id'] for i in client.post('/api/recommend', json={}).json['recommendations']]
response = client.post('/api/import', json={'reviewed_material': __import__('security_test_support').material_review(), 'records': [{'name': 'Temporary canonical import award', 'provider': 'Fixture provider', 'description': 'Temporary software test', 'source_url': 'https://example.org/source', 'education_levels': ['Undergraduate'], 'eligible_years': ['2'], 'award_amount': 'Source award text', 'award_amount_value': 1000, 'application_url': 'https://example.org/apply', 'minimum_percentage': 70, 'verification_status': 'verified'}]})
assert response.status_code == 200
with Session() as db:
    row = db.scalar(select(Scholarship).where(Scholarship.name == 'Temporary canonical import award'))
    assert row.education_levels == ['Undergraduate'] and row.eligible_years == ['2']
    assert row.award_amount_value == 1000 and row.record_status == 'candidate'
    assert row.details_url is None and row.cgpa_scale is None
    sid = row.id
    from scholarship_finder.records import as_dict
    assert as_dict(row)['verification_status'] == 'unverified'
response = client.post('/api/import', json={'reviewed_material': __import__('security_test_support').material_review(), 'records': [{'name': 'Temporary canonical import award', 'provider': 'Fixture provider', 'source_url': 'https://example.org/source', 'details_url': 'https://example.org/details', 'cgpa_scale': 4}]})
assert response.status_code == 200 and response.json['updated'] == 1
with Session() as db:
    row = db.get(Scholarship, sid)
    assert row.data['details_url'] == row.details_url == 'https://example.org/details'
    assert row.data['cgpa_scale'] == row.cgpa_scale == 4
assert client.patch(f'/api/scholarships/{sid}/status', json={'status': 'verified', **__import__('security_test_support').confirmation()}).status_code == 200
assert client.patch(f'/api/scholarships/{sid}/status', json={'status': 'needs_review'}).status_code == 200
"""
    subprocess.run(
        [sys.executable, "-c", code], env=env, cwd=ROOT, check=True, timeout=30
    )


def test_app_refuses_implicit_upgrade_of_existing_database(legacy_db):
    original = all_legacy_rows(legacy_db)
    env = {**os.environ, "SCHOLARSHIP_DB_PATH": str(legacy_db)}
    result = subprocess.run(
        [sys.executable, "-c", "import app"],
        env=env,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0 and "Database migration required" in result.stderr
    assert all_legacy_rows(legacy_db) == original
    with sqlite3.connect(legacy_db) as db:
        assert "record_status" not in [
            row[1] for row in db.execute("PRAGMA table_info(scholarships)")
        ]


def test_no_model_schema_drift_after_migrations(legacy_db):
    from alembic import command
    from alembic.config import Config

    migrate(legacy_db, "upgrade")
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["db_path"] = str(legacy_db)
    command.check(config)


def test_auth_migration_keeps_legacy_ownership_unknown_and_roundtrips(legacy_db):
    before = all_legacy_rows(legacy_db)
    migrate(legacy_db, "upgrade")
    assert all_legacy_rows(legacy_db) == before
    with sqlite3.connect(legacy_db) as db:
        assert (
            db.execute(
                "SELECT COUNT(*) FROM profiles WHERE user_id IS NOT NULL"
            ).fetchone()[0]
            == 0
        )
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    migrate(legacy_db, "downgrade", "0002_normalized")
    assert all_legacy_rows(legacy_db) == before
    migrate(legacy_db, "upgrade")
    assert all_legacy_rows(legacy_db) == before


def test_auth_downgrade_refuses_to_destroy_accounts(legacy_db):
    migrate(legacy_db, "upgrade")
    with sqlite3.connect(legacy_db) as db:
        db.execute(
            "INSERT INTO users (id,email,password_hash,role,active,created_at) VALUES ('fixture-id','fixture@example.test','fixture-not-a-real-password-hash','student',1,'2026-10-24')"
        )
        db.execute(
            "INSERT INTO profiles (id,user_id,data,updated_at) VALUES ('owned-fixture','fixture-id','{}','2026-10-24')"
        )
        before = list(db.iterdump())
    with pytest.raises(RuntimeError, match="Refusing to drop account"):
        migrate(legacy_db, "downgrade", "0002_normalized")
    with sqlite3.connect(legacy_db) as db:
        assert list(db.iterdump()) == before


def test_document_migration_refuses_loss_of_retained_review_evidence(legacy_db):
    migrate(legacy_db, "upgrade")
    with sqlite3.connect(legacy_db) as db:
        db.execute("INSERT INTO users (id,email,password_hash,role,active,created_at) VALUES ('ocr-fixture','ocr@example.test','synthetic-not-a-password','student',1,'2026-10-25')")
        db.execute("INSERT INTO document_results (id,user_id,extracted_fields,analysis,method,created_at,expires_at) VALUES ('result-fixture','ocr-fixture','{}','{\"version\":\"fixture\"}','pdf_text','2026-10-25','2026-10-26')")
        before=list(db.iterdump())
    with pytest.raises(RuntimeError,match='Refusing to discard retained document'):
        migrate(legacy_db,'downgrade','0007_links')
    with sqlite3.connect(legacy_db) as db:
        assert list(db.iterdump())==before


def test_durable_job_history_has_backup_and_refuses_destructive_downgrade(legacy_db):
    from scholarship_finder.models import User, BackgroundJob
    migrate(legacy_db,'upgrade')
    engine=create_engine(f'sqlite:///{legacy_db}')
    with Session(engine) as db:
        db.add(User(id='a'*32,email='migration-software@example.test',password_hash='unusable synthetic test hash',role='student',active=True))
        db.flush()
        db.add(BackgroundJob(id='b'*32,kind='links',owner_id='a'*32,status='complete',payload={},result={'network_checks':0},created_at=datetime.now(timezone.utc)))
        db.commit()
    with pytest.raises(RuntimeError,match='Refusing to discard durable job history'):
        migrate(legacy_db,'downgrade','0008_documents')
    with sqlite3.connect(legacy_db) as db:
        assert db.execute('select count(*) from background_jobs').fetchone()[0]==1
        assert db.execute('select version_num from alembic_version').fetchone()[0]=='0014_detach_deleted_application_history'
        assert db.execute('pragma foreign_key_check').fetchall()==[]
    engine.dispose()


def test_source_http_migration_preserves_interval_cache_and_host_rate(legacy_db):
    import pytest
    migrate(legacy_db,'upgrade')
    with sqlite3.connect(legacy_db) as db:
        version=db.execute('select version_num from alembic_version').fetchone()[0]
        assert version=='0014_detach_deleted_application_history'
        initial_scholarship_count=db.execute('select count(*) from scholarships').fetchone()[0]
        db.execute("insert into sources(name,url,source_type,enabled,status,last_message) values('Cache fixture','https://cache.example/feed','rss',0,'paused','')")
        sid=db.execute('select id from sources where url=?',('https://cache.example/feed',)).fetchone()[0]
        assert db.execute('select request_interval_seconds from sources where id=?',(sid,)).fetchone()[0]==5
        db.execute("insert into source_http_cache(source_id,url,scope_hash,etag,last_modified,content_type,body,body_sha256,checked_at) values(?,?,?,?,?,?,?,?,?)",
                   (sid,'https://cache.example/feed','a'*64,'"v1"',None,'application/rss+xml',b'<rss/>','b'*64,'2026-10-26 00:00:00'))
        db.execute("insert into source_host_rate(hostname,next_allowed_at,minimum_interval_seconds,updated_at) values('cache.example',1,30,'2026-10-26 00:00:00')")
        db.commit()
    with pytest.raises(RuntimeError,match='source HTTP cache/rate state'):
        migrate(legacy_db,'downgrade','0010_discovery')
    with sqlite3.connect(legacy_db) as db:
        assert db.execute('select count(*) from source_http_cache').fetchone()[0]==1
        db.execute('delete from source_http_cache');db.execute('delete from source_host_rate');db.commit()
    migrate(legacy_db,'downgrade','0010_discovery')
    migrate(legacy_db,'upgrade')
    with sqlite3.connect(legacy_db) as db:
        assert db.execute('select version_num from alembic_version').fetchone()[0]=='0014_detach_deleted_application_history'
        assert db.execute('select count(*) from scholarships').fetchone()[0]==initial_scholarship_count
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok'


def test_active_catalogue_migration_preserves_rows_and_guards_lossy_downgrade(legacy_db):
    migrate(legacy_db, "upgrade")
    with sqlite3.connect(legacy_db) as db:
        assert db.execute("select version_num from alembic_version").fetchone()[0] == "0014_detach_deleted_application_history"
        assert db.execute("select count(*) from scholarships where active=1").fetchone()[0] == 0
        assert db.execute("select count(*) from catalogue_management_audit").fetchone()[0] == 0
        before = db.execute("select id,name,record_status from scholarships order by id").fetchall()
        db.execute("update scholarships set active=1 where id=2")
        db.commit()
    with pytest.raises(RuntimeError, match="active catalogue flags"):
        migrate(legacy_db, "downgrade", "0011_source_http")
    with sqlite3.connect(legacy_db) as db:
        db.execute("update scholarships set active=0 where id=2")
        db.execute("insert into catalogue_management_audit (scholarship_id,actor_id,operation,backup_path,created_at) values(2,'admin','deactivate','private-backup','2026-10-26 00:00:00')")
        db.commit()
    with pytest.raises(RuntimeError, match="catalogue management history"):
        migrate(legacy_db, "downgrade", "0011_source_http")
    with sqlite3.connect(legacy_db) as db:
        after = db.execute("select id,name,record_status from scholarships order by id").fetchall()
        assert after == before
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert db.execute("pragma foreign_key_check").fetchall() == []


def test_soft_delete_migration_adds_nullable_tombstone_and_refuses_lossy_downgrade(legacy_db):
    before = rows(legacy_db)
    migrate(legacy_db, "upgrade")
    with sqlite3.connect(legacy_db) as db:
        assert db.execute("select version_num from alembic_version").fetchone()[0] == "0014_detach_deleted_application_history"
        assert db.execute("select count(*) from scholarships").fetchone()[0] == len(before)
        assert db.execute("select count(*) from scholarships where deleted_at is not null").fetchone()[0] == 0
        db.execute("update scholarships set deleted_at='2026-10-28 00:00:00' where id=2")
        db.commit()
    with pytest.raises(RuntimeError, match="Refusing to erase scholarship deletion tombstones"):
        migrate(legacy_db, "downgrade", "0012_active_catalogue")
    with sqlite3.connect(legacy_db) as db:
        assert db.execute("select version_num from alembic_version").fetchone()[0] == "0014_detach_deleted_application_history"
        assert db.execute("select count(*) from scholarships where deleted_at is not null").fetchone()[0] == 1
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert db.execute("pragma foreign_key_check").fetchall() == []
