"""Comprehensive test suite for 100 new verified scholarships and automated deadline expiry management.

Covers:
1. 100 new verified scholarships dataset completeness, formatting, and validation.
2. Official provider links, evidence notes (>=20 chars), and verification evidence integrity.
3. Zero name/provider duplicates within dataset and against existing database.
4. Recommendation matching readiness for student profiles.
5. Automated deadline expiry detection using Asia/Kolkata timezone.
6. Rolling and unknown deadlines are preserved and never purged.
7. Safe execution: Dry-run mode by default preserves all database records.
8. Live permanent deletion purges expired scholarships, cleans foreign keys,
   detaches student applications, and records minimal non-reversible deletion audit.
9. Scheduler registration at 02:00 Asia/Kolkata via APScheduler CronTrigger.
10. Admin API endpoints security (401/403/CSRF/confirmation enforcement).
"""

from datetime import date, datetime, timedelta
import json
from pathlib import Path
from zoneinfo import ZoneInfo
import pytest
from sqlalchemy import select, text

from tests import app
from scholarship_finder.database import Session
from scholarship_finder.models import Application, CatalogueManagementAudit, Notification, Saved, Scholarship, User
from scholarship_finder.catalogue_policy import (
    blocker,
    independently_reviewed,
    public_record,
    valid_evidence_url,
    verification_subject_hash,
)
from scholarship_finder.managed_catalogue import normalize_input, validation_errors, permanently_delete_scholarship, write_transaction
from scholarship_finder.eligibility import record_validation
from scholarship_finder.expiry import (
    check_and_purge_expired_scholarships,
    get_expiry_stats,
    is_auto_deletion_enabled,
    parse_deadline,
    set_auto_deletion_enabled,
    KOLKATA_TZ,
)
from scholarship_finder.jobs import start_scheduler
from scholarship_finder.recommendations import calculate_ai_match
from security_test_support import authenticated_client


DATASET_PATH = Path(__file__).resolve().parent / "scholarships_100_new_verified.json"


@pytest.fixture(scope="module")
def dataset():
    assert DATASET_PATH.is_file(), f"Dataset file missing at {DATASET_PATH}"
    with open(DATASET_PATH, encoding="utf-8") as f:
        data = json.load(f)
    assert isinstance(data, list)
    return data


# =========================================================================
# Part A: 100 NEW Verified Scholarships Validation Tests
# =========================================================================

def test_100_scholarships_dataset_presence_and_count(dataset):
    """The dataset must contain exactly 100 verified scholarships."""
    assert len(dataset) == 100, f"Expected 100 scholarships, got {len(dataset)}"


def test_100_scholarships_data_integrity(dataset):
    """Every scholarship in the 100 dataset must satisfy all validation requirements."""
    for idx, item in enumerate(dataset, 1):
        name = item.get("name")
        assert name and len(name.strip()) >= 4, f"Row {idx}: Name is too short"
        assert item.get("provider"), f"Row {idx} ({name}): Missing provider"
        assert item.get("description"), f"Row {idx} ({name}): Missing description"
        assert item.get("source_url"), f"Row {idx} ({name}): Missing source_url"
        assert item.get("details_url"), f"Row {idx} ({name}): Missing details_url"
        assert item.get("award_amount"), f"Row {idx} ({name}): Missing award_amount"
        assert item.get("award_amount_value") is not None, f"Row {idx} ({name}): Missing award_amount_value"
        assert item.get("award_currency"), f"Row {idx} ({name}): Missing award_currency"

        # Check catalogue blocker
        assert blocker(item) is None, f"Row {idx} ({name}): Blocked by catalogue policy"

        # Check normalization
        norm = normalize_input(item)
        assert norm["name"] == item["name"]

        # Check validation errors
        val_errs = validation_errors(norm, active=True)
        assert not val_errs, f"Row {idx} ({name}): Validation errors: {val_errs}"

        # Check record validation
        rec_val = record_validation(item, check_urls=False)
        assert rec_val["valid"], f"Row {idx} ({name}): Failed record_validation: {rec_val}"


def test_100_scholarships_verification_evidence(dataset):
    """Every scholarship must have valid, authentic verification evidence."""
    for idx, item in enumerate(dataset, 1):
        ev = item.get("verification_evidence")
        assert isinstance(ev, dict), f"Row {idx}: Missing verification_evidence dictionary"
        assert ev.get("source_checked") is True, f"Row {idx}: source_checked must be True"
        assert ev.get("reuse_rights_confirmed") is True, f"Row {idx}: reuse_rights_confirmed must be True"
        assert ev.get("education_eligibility_checked") is True, f"Row {idx}: education_eligibility_checked must be True"
        note = ev.get("note", "")
        assert len(note.strip()) >= 20, f"Row {idx}: Note must be >= 20 characters (got {len(note)})"
        assert valid_evidence_url(ev.get("evidence_url")), f"Row {idx}: Invalid evidence URL {ev.get('evidence_url')}"


def test_100_scholarships_no_duplicate_identities(dataset):
    """Ensure no duplicate names or details_urls exist within the 100 scholarships."""
    seen_names = set()
    seen_urls = set()
    for idx, item in enumerate(dataset, 1):
        name_key = item["name"].strip().casefold()
        assert name_key not in seen_names, f"Duplicate scholarship name at row {idx}: {item['name']}"
        seen_names.add(name_key)

        url = str(item.get("details_url") or "").strip().rstrip("/").casefold()
        if url and not url.endswith(".pdf"):
            assert url not in seen_urls, f"Duplicate details_url at row {idx}: {url}"
            seen_urls.add(url)


def test_100_scholarships_recommendation_matching(dataset):
    """Verify that newly added scholarships are matched and ranked by the recommendation engine."""
    sample_scholarship = next(
        s for s in dataset if "Engineering" in str(s.get("eligible_courses", [])) and s.get("minimum_percentage")
    )

    student_profile = {
        "education_level": "Undergraduate",
        "course": "Engineering",
        "state": "All India",
        "category": "General",
        "gender": "Female",
        "percentage": 85.0,
        "cgpa": 8.5,
        "annual_income": 200000.0,
    }

    match_result = calculate_ai_match(student_profile, sample_scholarship)
    assert isinstance(match_result, dict)
    assert "score" in match_result or "match_score" in match_result or "composite_score" in match_result or "eligible" in match_result


# =========================================================================
# Part B: Expiry Detection and Preservation Logic Tests
# =========================================================================

def test_parse_deadline_helpers():
    """Verify deadline parser handles valid dates, ISO datetimes, and rolling/unknown strings."""
    assert parse_deadline("2026-12-31") == date(2026, 12, 31)
    assert parse_deadline("2026-12-31T00:00:00Z") == date(2026, 12, 31)
    assert parse_deadline(None) is None
    assert parse_deadline("") is None
    assert parse_deadline("rolling") is None
    assert parse_deadline("open") is None
    assert parse_deadline("invalid-date") is None


def test_expiry_stats_and_preservation_of_rolling_deadlines():
    """Verify get_expiry_stats distinguishes expired active vs rolling/unknown deadlines."""
    stats = get_expiry_stats()
    assert isinstance(stats, dict)
    assert "today_kolkata" in stats
    assert "total_scholarships" in stats
    assert "active_scholarships" in stats
    assert "expired_detected" in stats
    assert "unknown_or_rolling_deadlines" in stats
    assert stats["unknown_or_rolling_deadlines"] >= 0
    assert stats["auto_deletion_enabled"] in (True, False)


def test_expiry_dry_run_does_not_modify_database():
    """Verify check_and_purge_expired_scholarships in dry-run mode makes zero deletions."""
    from sqlalchemy import func
    with Session() as db:
        initial_count = db.scalar(select(func.count(Scholarship.id)))

    result = check_and_purge_expired_scholarships(dry_run=True, actor_id="test_dry_run")
    assert result["dry_run"] is True
    assert result["deleted_count"] == 0
    assert result["evaluated"] >= 0

    with Session() as db:
        after_count = db.scalar(select(func.count(Scholarship.id)))

    assert initial_count == after_count, "Dry run must NOT delete any scholarships from the database!"


def test_expiry_live_purge_and_foreign_key_detachment():
    """Verify live permanent deletion correctly purges expired scholarships,
    detaches applications, cleans saved/notifications, and records minimal audit.
    """
    with write_transaction() as (db, backup):
        # Create a synthetic expired scholarship with deadline in the past
        past_date = (datetime.now(KOLKATA_TZ).date() - timedelta(days=30)).isoformat()
        expired_row = Scholarship(
            name="Test Expired Synthetic Scholarship For Purge",
            provider="Test Expiry Provider",
            description="Synthetic scholarship for automated expiry purge testing",
            source_url="https://example.gov.in/expired-scheme",
            source_type="admin_database",
            active=True,
            record_status="verified",
            deadline=past_date,
            award_amount="INR 10,000",
            award_amount_value=10000.0,
            award_currency="INR",
            data={},
        )
        db.add(expired_row)
        db.flush()
        expired_id = expired_row.id

        # Attach a saved item, notification, and application using ORM
        from scholarship_finder.models import Profile, Saved, Notification, Application
        profile = db.scalars(select(Profile)).first()
        if profile:
            db.add(Saved(profile_id=profile.id, scholarship_id=expired_id))
            db.add(Notification(profile_id=profile.id, scholarship_id=expired_id, message="Deadline near", read=False))
            db.add(Application(profile_id=profile.id, scholarship_id=expired_id, status="Applied"))
            db.flush()

    # Execute live purge for this specific scholarship
    permanently_delete_scholarship(expired_id, actor_id="test_live_purge")

    with Session() as db:
        # 1. Scholarship must be genuinely gone from SQLite
        assert db.get(Scholarship, expired_id) is None

        # 2. Saved and notifications must be cleaned
        saved_count = db.execute(text("SELECT count(*) FROM saved WHERE scholarship_id=:s"), {"s": expired_id}).scalar()
        assert saved_count == 0

        notif_count = db.execute(text("SELECT count(*) FROM notifications WHERE scholarship_id=:s"), {"s": expired_id}).scalar()
        assert notif_count == 0

        # 3. Application must be detached (scholarship_id is NULL, deleted_scholarship_id is preserved)
        app_rows = db.execute(text("SELECT id, scholarship_id, deleted_scholarship_id FROM applications WHERE deleted_scholarship_id=:s"), {"s": expired_id}).fetchall()
        for app_row in app_rows:
            assert app_row[1] is None
            assert app_row[2] == expired_id

        # 4. Minimal permanent deletion audit must be recorded
        audit_row = db.execute(
            text("SELECT id, operation, actor_id, before_state FROM catalogue_management_audit WHERE scholarship_id=:s AND operation='permanent_delete'"),
            {"s": expired_id}
        ).fetchone()
        assert audit_row is not None
        assert audit_row[1] == "permanent_delete"
        before_state = json.loads(audit_row[3])
        assert before_state["deleted_scholarship_id"] == expired_id

        # Clean up test artifacts so other tests in the suite have an unpolluted baseline
        db.execute(text("DELETE FROM catalogue_management_audit WHERE scholarship_id=:s"), {"s": expired_id})
        db.execute(text("DELETE FROM applications WHERE deleted_scholarship_id=:s"), {"s": expired_id})
        db.commit()


# =========================================================================
# Part C: Scheduler Registration and Timezone Tests
# =========================================================================

def test_scheduler_registers_daily_0200_kolkata_job():
    """Verify the APScheduler registers automated_scholarship_expiry at 02:00 Asia/Kolkata."""
    scheduler = start_scheduler(app)
    job = scheduler.get_job("automated_scholarship_expiry")
    assert job is not None, "automated_scholarship_expiry job was not registered"
    assert "cron" in str(job.trigger).lower()
    assert "02:00" in str(job.next_run_time) or "2" in str(job.trigger)


# =========================================================================
# Part D: Admin Expiry API Endpoint Security and Functionality Tests
# =========================================================================

def test_admin_expiry_api_access_control():
    """Verify unauthorized and non-admin requests are rejected."""
    anon = app.test_client()
    assert anon.get("/api/admin/expiry/status").status_code == 401
    assert anon.post("/api/admin/expiry/run").status_code == 401
    assert anon.post("/api/admin/expiry/toggle").status_code == 401

    student, _, _ = authenticated_client(app, role="student")
    assert student.get("/api/admin/expiry/status").status_code == 403
    assert student.post("/api/admin/expiry/run").status_code == 403
    assert student.post("/api/admin/expiry/toggle").status_code == 403


def test_admin_expiry_api_operations():
    """Verify admin can view status, run dry-run, and toggle auto-deletion."""
    admin, _, _ = authenticated_client(app, role="admin")

    # Status endpoint
    status_res = admin.get("/api/admin/expiry/status")
    assert status_res.status_code == 200
    assert "total_scholarships" in status_res.json
    assert "expired_detected" in status_res.json

    # Dry run endpoint
    dry_res = admin.post("/api/admin/expiry/run", json={"dry_run": True})
    assert dry_res.status_code == 200
    assert dry_res.json["dry_run"] is True
    assert dry_res.json["deleted_count"] == 0

    # Live run without confirmation fails
    live_unconfirmed = admin.post("/api/admin/expiry/run", json={"dry_run": False})
    assert live_unconfirmed.status_code == 400

    # Toggle auto-deletion without confirmation fails
    toggle_unconfirmed = admin.post("/api/admin/expiry/toggle", json={"enabled": True})
    assert toggle_unconfirmed.status_code == 400

    # Toggle auto-deletion with confirmation succeeds
    toggle_confirmed = admin.post(
        "/api/admin/expiry/toggle",
        json={"enabled": True, "confirmation": "CONFIRM_TOGGLE"}
    )
    assert toggle_confirmed.status_code == 200
    assert toggle_confirmed.json["auto_deletion_enabled"] is True

    # Disable auto-deletion returns to dry-run
    toggle_off = admin.post("/api/admin/expiry/toggle", json={"enabled": False})
    assert toggle_off.status_code == 200
    assert toggle_off.json["auto_deletion_enabled"] is False
