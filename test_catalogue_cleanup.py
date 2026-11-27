"""Conservative cleanup, reversible audit and the shared publication policy."""

from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

import pytest
from sqlalchemy import select

from tests import app
from security_test_support import (
    authenticated_client,
    confirmation,
    test_review_proof as review_proof,
)
from scholarship_finder.catalogue_audit import dry_run, apply_plan, revert_run
from scholarship_finder.catalogue_policy import (
    classification,
    public_record,
    catalogue_stats,
)
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship
from tools.db import migrate

ROOT = Path(__file__).resolve().parent


@pytest.fixture
def cleanup_db(tmp_path):
    path = tmp_path / "cleanup.sqlite3"
    migrate(path, "upgrade")
    records = [
        (1, "Demo Merit Scholarship", "demo", "verified"),
        (2, "About Us", "manual_import", "verified"),
        (3, "Sponsored Advertisement", "manual_import", "needs_review"),
        (
            4,
            "General Schemes Schemes to promote development",
            "manual_import",
            "needs_review",
        ),
        (5, "Community Education Award 2026", "manual_import", "verified"),
        (6, "An uncertain opportunity", "manual_import", "candidate"),
        (7, "Previously rejected education award", "manual_import", "rejected"),
        (8, "Damaged legacy scholarship record", "manual_import", "needs_review"),
    ]
    with sqlite3.connect(path) as db:
        for sid, name, source_type, status in records:
            data = (
                json.dumps(
                    {
                        "application_url": "https://example.org/apply",
                        "minimum_percentage": 70,
                        "education_levels": ["Undergraduate"],
                        "extra_legacy_key": {"retain": True},
                    }
                )
                if sid != 8
                else "{bad json"
            )
            db.execute(
                "INSERT INTO scholarships (id,name,provider,description,data,source_url,source_type,record_status,last_verified,fingerprint) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    sid,
                    name,
                    "Recorded provider",
                    "Temporary software test only",
                    data,
                    "https://example.org/about"
                    if sid == 2
                    else "https://example.org/source",
                    source_type,
                    status,
                    "2026-10-23 12:00:00" if status == "verified" else None,
                    "",
                ),
            )
    return path


def snapshots(path):
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT * FROM scholarships ORDER BY id")]


def test_dry_run_is_read_only_and_never_promotes_titles(cleanup_db):
    digest = hashlib.sha256(cleanup_db.read_bytes()).hexdigest()
    plan = dry_run(cleanup_db)
    assert hashlib.sha256(cleanup_db.read_bytes()).hexdigest() == digest
    assert plan["proposed_counts"] == {"demo": 1, "rejected": 4, "needs_review": 3}
    assert not any(e["proposed_status"] == "verified" for e in plan["entries"])
    assert plan["public_catalogue"]["scholarships_total"] == 0


def test_apply_keeps_all_records_and_raw_data_and_reverts_exactly(cleanup_db):
    original = snapshots(cleanup_db)
    result = apply_plan(cleanup_db, dry_run(cleanup_db))
    assert Path(result["backup"]).is_file()
    changed = snapshots(cleanup_db)
    assert len(changed) == len(original) == 8
    for before, after in zip(original, changed):
        assert {
            k: v
            for k, v in before.items()
            if k
            not in (
                "record_status",
                "last_verified",
                "status_changed_at",
                "verification_evidence",
            )
        } == {
            k: v
            for k, v in after.items()
            if k
            not in (
                "record_status",
                "last_verified",
                "status_changed_at",
                "verification_evidence",
            )
        }
    assert [r["record_status"] for r in changed] == [
        "demo",
        "rejected",
        "rejected",
        "rejected",
        "needs_review",
        "needs_review",
        "rejected",
        "needs_review",
    ]
    undo = revert_run(cleanup_db, result["run_id"])
    assert snapshots(cleanup_db) == original
    assert undo["reverts_run_id"] == result["run_id"]
    with sqlite3.connect(cleanup_db) as db:
        assert (
            db.execute("SELECT COUNT(*) FROM catalogue_audit_runs").fetchone()[0] == 2
        )
        assert (
            db.execute("SELECT COUNT(*) FROM catalogue_audit_entries").fetchone()[0]
            == 16
        )
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_stale_or_altered_plan_refused_atomically(cleanup_db):
    plan = dry_run(cleanup_db)
    plan["entries"][0]["proposed_status"] = "verified"
    original = snapshots(cleanup_db)
    with pytest.raises(ValueError, match="stale, altered"):
        apply_plan(cleanup_db, plan)
    assert snapshots(cleanup_db) == original
    plan = dry_run(cleanup_db)
    with sqlite3.connect(cleanup_db) as db:
        db.execute("UPDATE scholarships SET description='Later edit' WHERE id=5")
    with pytest.raises(ValueError):
        apply_plan(cleanup_db, plan)


def test_reversion_does_not_overwrite_later_edits(cleanup_db):
    result = apply_plan(cleanup_db, dry_run(cleanup_db))
    with sqlite3.connect(cleanup_db) as db:
        db.execute("UPDATE scholarships SET description='Later work' WHERE id=5")
    before = snapshots(cleanup_db)
    with pytest.raises(ValueError, match="changed after"):
        revert_run(cleanup_db, result["run_id"])
    assert snapshots(cleanup_db) == before
    with sqlite3.connect(cleanup_db) as db:
        assert (
            db.execute("SELECT COUNT(*) FROM catalogue_audit_runs").fetchone()[0] == 1
        )


def test_cleanup_is_idempotent_and_preserves_explicit_rejection(cleanup_db):
    apply_plan(cleanup_db, dry_run(cleanup_db))
    before = snapshots(cleanup_db)
    result = apply_plan(cleanup_db, dry_run(cleanup_db))
    assert result["changed_count"] == 0 and snapshots(cleanup_db) == before


@pytest.mark.parametrize(
    "name,url,status",
    [
        ("View More", "https://example.org/about", "rejected"),
        ("Frequently Asked Questions", "https://example.org/faqs", "rejected"),
        (
            "Scholarships and Grants Scholarship and Grant Scheme",
            "https://example.org/bureaus/scholarships-and-grants",
            "rejected",
        ),
        (
            "Regulation Processing of proposals for grant of approval",
            "https://example.org/bureaus/approval",
            "rejected",
        ),
        (
            "Faculty Development Schemes Information about various Faculty related schemes",
            "https://example.org/schemes/staff-development-schemes",
            "rejected",
        ),
        (
            "Named Education Scholarship",
            "https://example.org/schemes/named-scholarship",
            "needs_review",
        ),
        ("Sample College Scholarship", "https://example.org/award", "demo"),
        ("Uncertain record", "http://[", "needs_review"),
    ],
)
def test_high_confidence_negatives_and_uncertainty(name, url, status):
    assert (
        classification(
            {
                "name": name,
                "source_url": url,
                "data": "{}",
                "record_status": "candidate",
            }
        )["status"]
        == status
    )


def test_legacy_timestamp_and_forged_navigation_never_publish():
    row = {
        "name": "Named Education Scholarship",
        "provider": "Recorded provider",
        "description": "Recorded details",
        "source_url": "https://example.org/award",
        "source_type": "manual_import",
        "data": {"education_levels": ["Undergraduate"], "benefit": "Published tuition assistance"},
        "record_status": "verified",
        "last_verified": "2026-10-23",
    }
    assert not public_record(row)
    row["verification_evidence"] = review_proof(row)
    assert public_record(row)
    row.update(name="Contact Us", source_url="https://example.org/contact")
    row["verification_evidence"] = review_proof(row)
    assert not public_record(row)


@pytest.fixture
def admin():
    return authenticated_client(app)[0]


def make_record(name="Community Education Award", status="needs_review"):
    with Session() as db:
        row = Scholarship(
            name=name + " " + uuid.uuid4().hex
            if name == "Community Education Award"
            else name,
            provider="Recorded provider",
            description="Temporary software test record",
            source_type="manual_import",
            source_url="https://example.org/award",
            record_status=status,
            data={
                "application_url": "https://example.org/apply",
                "minimum_percentage": 70,
                "education_levels": ["Undergraduate"],
                "deadline": (date.today() + timedelta(days=3)).isoformat(),
                "eligible_states": ["ReviewOnlyState"],
                "benefit": "Synthetic software fixture benefit; not a real award.",
            },
        )
        db.add(row)
        db.commit()
        return row.id


def decision(admin, sid, action, **extra):
    item = admin.get(f"/api/admin/scholarships/{sid}").json
    return admin.patch(
        f"/api/admin/scholarships/{sid}/review",
        json={
            "action": action,
            "expected_hash": item["expected_hash"],
            "review_note": "Administrator inspected this isolated software test record.",
            **extra,
        },
    )


def test_admin_review_page_and_queue_access_and_rejected_visibility(admin):
    sid = make_record(status="rejected")
    assert admin.get("/admin/review").status_code == 200
    assert admin.get("/admin/review.js").status_code == 200
    page = admin.get("/admin/review").get_data(as_text=True)
    assert all(label in page for label in ('Under Review', 'Verified', 'Rejected'))
    assert sid in [
        i["id"]
        for i in admin.get("/api/admin/scholarships?status=rejected").json["items"]
    ]
    student, _, _ = authenticated_client(app, "student")
    for path in [
        "/admin/review",
        "/admin/review.js",
        "/api/admin/scholarships",
        "/api/admin/scholarships/" + str(sid),
        "/api/admin/catalogue-audit",
        "/api/admin/scholarships/review-counts",
    ]:
        assert app.test_client().get(path).status_code == 401
        assert student.get(path).status_code == 403
    assert (
        student.patch(f"/api/admin/scholarships/{sid}/review", json={}).status_code
        == 403
    )


def test_review_sections_count_candidate_with_review_and_keep_statuses_separate(admin):
    pending = make_record(status="needs_review")
    candidate = make_record(status="candidate")
    verified = make_record(status="verified")
    rejected = make_record(status="rejected")
    counts = admin.get('/api/admin/scholarships/review-counts').json
    assert counts['needs_review'] >= 2
    assert counts['verified'] >= 1 and counts['rejected'] >= 1
    pending_rows = admin.get('/api/admin/scholarships?status=needs_review').json['items']
    assert {pending, candidate} <= {row['id'] for row in pending_rows}
    for status, expected in [('verified',verified),('rejected',rejected)]:
        rows=admin.get('/api/admin/scholarships?status='+status).json['items']
        assert expected in {row['id'] for row in rows}
        assert pending not in {row['id'] for row in rows}


def test_rejection_requires_a_specific_reason(admin):
    sid=make_record(status='needs_review')
    item=admin.get(f'/api/admin/scholarships/{sid}').json
    response=admin.patch(f'/api/admin/scholarships/{sid}/review',json={
        'action':'reject','expected_hash':item['expected_hash']
    })
    assert response.status_code==400
    assert 'reason' in response.json['error'].lower()


def test_approval_requires_independent_evidence_restore_never_republishes(admin):
    sid = make_record()
    assert (
        admin.patch(
            f"/api/scholarships/{sid}/review", json={"verified": True}
        ).status_code
        == 400
    )
    assert decision(admin, sid, "approve").status_code == 400
    response = decision(admin, sid, "approve", **confirmation())
    assert response.status_code == 200 and response.json["record_status"] == "verified"
    public = app.test_client()
    assert sid in [
        i["id"] for i in public.get("/api/scholarships?per_page=50").json["items"]
    ]
    assert decision(admin, sid, "reject").json["record_status"] == "rejected"
    assert decision(admin, sid, "restore").json["record_status"] == "needs_review"
    assert sid not in [
        i["id"] for i in public.get("/api/scholarships?per_page=50").json["items"]
    ]
    detail = admin.get(f"/api/admin/scholarships/{sid}").json
    assert len(detail["audit_history"]) == 3
    assert {r["operation"] for r in detail["audit_history"]} == {"review"}
    assert detail["verification_evidence"] is None


def test_approval_blocks_demos_navigation_and_stale_inspection(admin):
    sid = make_record(name="About Us")
    assert decision(admin, sid, "approve", **confirmation()).status_code == 409
    demo = make_record(name="Sample Scholarship")
    assert decision(admin, demo, "approve", **confirmation()).status_code == 409
    assert decision(admin, demo, "restore").status_code == 409
    sid = make_record()
    old = admin.get(f"/api/admin/scholarships/{sid}").json["expected_hash"]
    assert decision(admin, sid, "reject").status_code == 200
    assert (
        admin.patch(
            f"/api/admin/scholarships/{sid}/review",
            json={
                "action": "restore",
                "expected_hash": old,
                "review_note": "Old inspected record should not override later work.",
            },
        ).status_code
        == 409
    )
    assert (
        admin.patch(
            f"/api/admin/scholarships/{sid}/review",
            headers={"X-CSRFToken": "bad"},
            json={"action": "restore", "expected_hash": old},
        ).status_code
        == 400
    )


def test_all_public_counters_facets_and_admin_dashboard_match_catalogue(admin):
    pending = make_record()
    approved = make_record()
    assert decision(admin, approved, "approve", **confirmation()).status_code == 200
    with Session() as db:
        row = db.get(Scholarship, approved)
        # Approval must not fill in unknown monetary/eligibility information.
        assert (
            row.maximum_income is None
            and row.cgpa_scale is None
            and row.award_amount is None
        )
    public = app.test_client()
    listing = public.get("/api/scholarships?per_page=50").json
    stats = public.get("/api/catalogue/stats").json
    dash = admin.get("/api/dashboard").json
    assert stats["scholarships_total"] == listing["total"] == dash["scholarships_total"]
    assert stats["upcoming_deadlines"] == dash["upcoming_deadlines"]
    assert dash["scholarships_demo"] == 0
    assert dash["admin_review"]["stored_total"] > dash["scholarships_total"]
    assert pending not in [i["id"] for i in listing["items"]]
    assert admin.get("/api/scholarships").json["total"] == listing["total"]
    assert (
        admin.get("/api/scholarships/facets").json
        == public.get("/api/scholarships/facets").json
    )
    assert sid_set(admin.get("/api/admin/scholarships?status=needs_review").json) >= {
        pending
    }
    # Changing a source-backed field invalidates the old approval evidence.
    with Session() as db:
        row = db.get(Scholarship, approved)
        row.data = {**row.data, "minimum_percentage": 95}
        db.commit()
    assert approved not in [
        i["id"] for i in public.get("/api/scholarships?per_page=50").json["items"]
    ]


def sid_set(result):
    return {r["id"] for r in result["items"]}


def test_audit_schema_downgrade_refuses_to_destroy_history(cleanup_db):
    apply_plan(cleanup_db, dry_run(cleanup_db))
    before = snapshots(cleanup_db)
    with pytest.raises(RuntimeError, match="Refusing to discard catalogue"):
        migrate(cleanup_db, "downgrade", "0003_auth")
    assert snapshots(cleanup_db) == before


def test_existing_database_copy_cleanup_and_reversion(tmp_path):
    source = ROOT / "scholarships.sqlite3"
    if not source.exists():
        pytest.skip("No local database; synthetic cleanup tests cover safety")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    copy = tmp_path / "existing-copy.sqlite3"
    with (
        sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src,
        sqlite3.connect(copy) as dest,
    ):
        src.backup(dest)
    migrate(copy, "upgrade")
    original = snapshots(copy)
    result = apply_plan(copy, dry_run(copy))
    assert len(snapshots(copy)) == len(original)
    assert dry_run(copy)["public_catalogue"]["scholarships_total"] == sum(
        public_record(row) for row in snapshots(copy)
    )
    revert_run(copy, result["run_id"])
    assert snapshots(copy) == original
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest


def test_explicit_demo_designation_is_preserved_and_malformed_proof_is_safe():
    row = {
        "name": "Recorded opportunity",
        "source_type": "manual_import",
        "record_status": "demo",
        "data": {},
    }
    assert classification(row)["status"] == "demo"
    row.update(
        record_status="verified",
        last_verified="2026-10-23",
        verification_evidence={"verified_fields": [{}]},
    )
    assert not public_record(row)
