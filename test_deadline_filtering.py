"""
Automated tests for ScholarPath deadline filtering and expiry management.

Covers all 15 required test cases:
 1.  Scholarship deadline yesterday → EXPIRED, excluded
 2.  Scholarship deadline today     → TODAY, visible
 3.  Scholarship deadline tomorrow  → CLOSING_SOON, visible
 4.  Scholarship deadline next month → OPEN, visible
 5.  Missing deadline (NULL)        → UNKNOWN, visible (not fabricated)
 6.  Invalid deadline format        → UNKNOWN, visible
 7.  Provider explicitly closes a scholarship → excluded
 8.  Provider officially reopens a scholarship → visible again
 9.  Expired scholarship excluded from personalized recommendations
10.  Expired scholarship excluded from search results
11.  Expired scholarship excluded from API responses
12.  Existing applications remain accessible after expiry marking
13.  Historical application records not deleted
14.  Timezone boundary handling (Asia/Kolkata IST)
15.  Scheduler execution and duplicate-run protection

All tests use the pytest-isolated in-memory SQLite database (from conftest.py).
No live emails are sent; no production database is touched.
"""

from __future__ import annotations

import os
import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text

# ---------------------------------------------------------------------------
# App and session — same pattern as the existing test suite
# ---------------------------------------------------------------------------
from tests import app                               # re-uses the isolated test db
from scholarship_finder.database import Session
from scholarship_finder.models import (
    Application, NotificationPreference, Profile, Saved, Scholarship, User,
)
from security_test_support import authenticated_client, test_review_proof as make_review_proof

from scholarship_finder.deadline_filter import (
    classify_deadline, is_deadline_eligible, is_scholarship_open,
    parse_deadline, enrich_deadline_status, today_ist,
    mark_expired_scholarships_inactive, active_deadline_filter,
    DEADLINE_EXPIRED, DEADLINE_TODAY, DEADLINE_CLOSING_SOON,
    DEADLINE_OPEN, DEADLINE_UNKNOWN,
)

# ---------------------------------------------------------------------------
# Dynamic "today" in IST for robust deadline testing
# ---------------------------------------------------------------------------
FIXED_TODAY = today_ist()


def dl(offset: int) -> str:
    """Return YYYY-MM-DD deadline string relative to FIXED_TODAY."""
    return (FIXED_TODAY + timedelta(days=offset)).isoformat()


# ---------------------------------------------------------------------------
# Scholarship fixture helpers
# ---------------------------------------------------------------------------

_created_sids: list[int] = []


@pytest.fixture(autouse=True)
def cleanup_test_scholarships_deadline():
    """Remove any test scholarships created by this module after each test."""
    yield
    if _created_sids:
        with Session() as db:
            for sid in list(_created_sids):
                db.execute(text("DELETE FROM saved WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM applications WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM email_notifications WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM scholarships WHERE id=:s"), {"s": sid})
            db.commit()
        _created_sids.clear()


def _make_scholarship(deadline_offset=None, deadline_str=None, active=True,
                      provider_closed=False, discontinued=False, **kwargs) -> Scholarship:
    """Insert a minimal scholarship into the isolated test DB and return the row."""
    sid = kwargs.pop("id", None)
    if sid is None:
        # Use a high ID range to avoid collisions with seed data
        sid = 90000 + len(_created_sids) + 1
    deadline = None
    if deadline_offset is not None:
        deadline = dl(deadline_offset)
    elif deadline_str is not None:
        deadline = deadline_str

    data = {
        "award_description": "₹10,000 (software test only)",
        "source_url": "https://example.gov.in/deadline-test",
        "eligibility_requirements": "Open to all — synthetic test record",
    }
    if discontinued:
        data["discontinued"] = True
    if provider_closed:
        data["provider_closed"] = True
    if deadline:
        data["deadline"] = deadline

    row = Scholarship(
        id=sid,
        name=kwargs.pop("name", f"Deadline Test Scholarship #{sid}"),
        provider=kwargs.pop("provider", "Synthetic Test Provider"),
        description="Synthetic test only — do not display to real users.",
        data=data,
        source_url="https://example.gov.in/deadline-test",
        source_type="manual_import",
        award_amount="₹10,000",
        award_amount_value=10000.0,
        award_currency="INR",
        deadline=deadline,
        record_status="verified",
        active=active,
        retrieved_at=datetime.now(timezone.utc),
        last_verified=datetime.now(timezone.utc),
        verification_evidence={
            "independently_reviewed": True,
            "review_method": "test_seed",
        },
    )
    with Session() as db:
        existing = db.get(Scholarship, sid)
        if existing:
            db.delete(existing)
            db.commit()
        db.add(row)
        db.commit()
    _created_sids.append(sid)
    return row


# ===========================================================================
# Tests 1–6: classify_deadline (pure unit tests — no DB needed)
# ===========================================================================

class TestClassifyDeadline:
    """Tests 1–6: deadline state classification."""

    def test_01_deadline_yesterday_is_expired(self):
        """Test 1: Deadline yesterday → EXPIRED."""
        assert classify_deadline(dl(-1), today=FIXED_TODAY) == DEADLINE_EXPIRED

    def test_02_deadline_today_is_today(self):
        """Test 2: Deadline today → TODAY (visible until end of IST day)."""
        assert classify_deadline(dl(0), today=FIXED_TODAY) == DEADLINE_TODAY

    def test_03_deadline_tomorrow_is_closing_soon(self):
        """Test 3: Deadline tomorrow → CLOSING_SOON (within 7 days)."""
        assert classify_deadline(dl(1), today=FIXED_TODAY) == DEADLINE_CLOSING_SOON

    def test_04_deadline_next_month_is_open(self):
        """Test 4: Deadline next month → OPEN."""
        assert classify_deadline(dl(30), today=FIXED_TODAY) == DEADLINE_OPEN

    def test_05_missing_deadline_is_unknown(self):
        """Test 5: Missing deadline → UNKNOWN (never fabricated)."""
        for bad in (None, "", "rolling", "ongoing", "open", "none"):
            result = classify_deadline(bad, today=FIXED_TODAY)
            assert result == DEADLINE_UNKNOWN, f"Expected UNKNOWN for {bad!r}, got {result}"

    def test_06_invalid_format_is_unknown(self):
        """Test 6: Invalid deadline format → UNKNOWN."""
        for bad in ("not-a-date", "32/13/2026", "ABCD", "2026-99-99"):
            result = classify_deadline(bad, today=FIXED_TODAY)
            assert result == DEADLINE_UNKNOWN, f"Expected UNKNOWN for {bad!r}, got {result}"

    def test_closing_soon_boundary_exactly_7_days(self):
        assert classify_deadline(dl(7), today=FIXED_TODAY) == DEADLINE_CLOSING_SOON

    def test_open_starts_at_8_days(self):
        assert classify_deadline(dl(8), today=FIXED_TODAY) == DEADLINE_OPEN

    def test_dd_mm_yyyy_format_parsed(self):
        """Indian DD-MM-YYYY format: 25-11-2026 is yesterday → EXPIRED."""
        assert classify_deadline("25-11-2026", today=FIXED_TODAY) == DEADLINE_EXPIRED

    def test_slash_dd_mm_yyyy_format_parsed(self):
        """DD/MM/YYYY format → parsed correctly."""
        assert classify_deadline("27/11/2026", today=FIXED_TODAY) == DEADLINE_CLOSING_SOON


# ===========================================================================
# Tests 7–8: provider-explicit closure and reopening
# ===========================================================================

class TestProviderClosureAndReopening:
    """Tests 7–8: provider closure overrides deadline date."""

    def test_07_provider_discontinues_future_deadline_scholarship(self):
        """Test 7: discontinued=True → excluded even though deadline is in future."""
        item = {"deadline": dl(30), "discontinued": True}
        assert not is_scholarship_open(item, today=FIXED_TODAY)

    def test_07b_discontinued_in_data_payload(self):
        """discontinued in nested data dict is respected."""
        item = {"deadline": dl(30), "data": {"discontinued": True}}
        assert not is_scholarship_open(item, today=FIXED_TODAY)

    def test_07c_provider_closed_top_level(self):
        """provider_closed=True at top level is respected."""
        item = {"deadline": dl(30), "provider_closed": True}
        assert not is_scholarship_open(item, today=FIXED_TODAY)

    def test_08_provider_reopens_scholarship(self):
        """Test 8: removed closure flag and future deadline → open."""
        item = {"deadline": dl(30), "discontinued": False, "provider_closed": False}
        assert is_scholarship_open(item, today=FIXED_TODAY)

    def test_08b_no_flags_future_deadline_is_open(self):
        item = {"deadline": dl(14)}
        assert is_scholarship_open(item, today=FIXED_TODAY)

    def test_expired_deadline_excludes_even_without_flag(self):
        item = {"deadline": dl(-10)}
        assert not is_scholarship_open(item, today=FIXED_TODAY)


# ===========================================================================
# Tests 9–11: endpoint integration via Flask test client
# ===========================================================================

@pytest.fixture
def filter_client():
    """Authenticated test client + a known expired + open scholarship in test DB."""
    client, user, pid = authenticated_client(app)
    with Session() as db:
        def row(name, deadline, active):
            data = {
                "application_url": "https://example.org/apply",
                "minimum_percentage": 70,
                "education_levels": ["Undergraduate"],
                "benefit": "Synthetic software test assistance; not a real award.",
            }
            if deadline:
                data["deadline"] = deadline
            r = Scholarship(
                name=name,
                provider="Filter Test Provider",
                description="Temporary software test only",
                source_type="manual_import",
                source_url="https://example.org/software-test",
                active=active,
                deadline=deadline,
                last_verified=datetime.now(timezone.utc),
                data=data,
            )
            r.verification_evidence = make_review_proof(r)
            return r

        s_exp = row("FILTERTEST EXPIRED Scholarship", dl(-1), active=False)
        s_open = row("FILTERTEST OPEN Scholarship", dl(30), active=True)
        s_today = row("FILTERTEST TODAY Scholarship", dl(0), active=True)
        s_unk = row("FILTERTEST UNKNOWN Deadline Scholarship", None, active=True)

        db.add_all([s_exp, s_open, s_today, s_unk])
        db.commit()

        sid_exp = s_exp.id
        sid_open = s_open.id
        sid_today = s_today.id
        sid_unk = s_unk.id
        _created_sids.extend([sid_exp, sid_open, sid_today, sid_unk])
    return client, sid_exp, sid_open, sid_today, sid_unk


def test_09_expired_excluded_from_recommendations(filter_client):
    """Test 9: Expired scholarship does not appear in /api/recommend."""
    client, sid_exp, sid_open, sid_today, sid_unk = filter_client
    resp = client.post("/api/recommend", json={})
    assert resp.status_code == 200, f"Unexpected status: {resp.status_code}"
    data = resp.get_json()
    all_ids = set()
    for group in ("eligible_opportunities", "needs_verification", "ineligible"):
        for item in data.get(group, []):
            all_ids.add(item.get("id"))
    assert sid_exp not in all_ids, f"Expired scholarship {sid_exp} appeared in recommendations!"


def test_10_expired_excluded_from_search(filter_client):
    """Test 10: Expired scholarship does not appear in /api/scholarships."""
    client, sid_exp, _, _, _ = filter_client
    resp = client.get("/api/scholarships?q=FILTERTEST&per_page=50")
    assert resp.status_code == 200
    data = resp.get_json()
    ids = {item.get("id") for item in data.get("items", [])}
    assert sid_exp not in ids, f"Expired scholarship {sid_exp} appeared in search results!"


def test_11_expired_excluded_from_api_detail(filter_client):
    """Test 11: GET /api/scholarships/:id returns 404 for expired/inactive scholarship."""
    client, sid_exp, _, _, _ = filter_client
    resp = client.get(f"/api/scholarships/{sid_exp}")
    assert resp.status_code == 404, (
        f"Expected 404 for expired scholarship {sid_exp}, got {resp.status_code}: {resp.data}"
    )


def test_open_scholarship_visible_in_search(filter_client):
    """Open scholarship (future deadline) is visible in search results."""
    client, _, sid_open, _, _ = filter_client
    resp = client.get("/api/scholarships?q=FILTERTEST&per_page=50")
    ids = {item.get("id") for item in resp.get_json().get("items", [])}
    assert sid_open in ids, f"Open scholarship {sid_open} missing from search: {ids}"


def test_today_deadline_visible_in_search(filter_client):
    """Scholarship closing today is still visible."""
    client, _, _, sid_today, _ = filter_client
    resp = client.get("/api/scholarships?q=FILTERTEST&per_page=50")
    ids = {item.get("id") for item in resp.get_json().get("items", [])}
    assert sid_today in ids, f"Today-deadline scholarship {sid_today} missing: {ids}"


def test_unknown_deadline_visible_in_search(filter_client):
    """Scholarship with unknown deadline is visible (UNKNOWN, not EXPIRED)."""
    client, _, _, _, sid_unk = filter_client
    resp = client.get("/api/scholarships?q=FILTERTEST&per_page=50")
    ids = {item.get("id") for item in resp.get_json().get("items", [])}
    assert sid_unk in ids, f"Unknown-deadline scholarship {sid_unk} missing: {ids}"


def test_deadline_status_labels_in_search_response(filter_client):
    """Every item in /api/scholarships response has a canonical deadline_status label."""
    client, _, _, _, _ = filter_client
    resp = client.get("/api/scholarships?q=FILTERTEST&per_page=50")
    valid_states = {DEADLINE_EXPIRED, DEADLINE_TODAY, DEADLINE_CLOSING_SOON, DEADLINE_OPEN, DEADLINE_UNKNOWN}
    for item in resp.get_json().get("items", []):
        assert "deadline_status" in item, f"Missing deadline_status on item id={item.get('id')}"
        assert item["deadline_status"] in valid_states, (
            f"Unexpected deadline_status={item['deadline_status']!r} on id={item.get('id')}"
        )


def test_unknown_not_labelled_as_open(filter_client):
    """UNKNOWN deadline is never mislabelled as OPEN in API response."""
    client, _, _, _, sid_unk = filter_client
    resp = client.get("/api/scholarships?q=FILTERTEST&per_page=50")
    for item in resp.get_json().get("items", []):
        if item.get("id") == sid_unk:
            assert item["deadline_status"] != DEADLINE_OPEN, (
                f"UNKNOWN deadline mislabelled as OPEN for id={sid_unk}"
            )
            assert item["deadline_status"] == DEADLINE_UNKNOWN
            break


# ===========================================================================
# Tests 12–13: Application history preservation
# ===========================================================================

def test_12_application_accessible_after_expiry_marking():
    """Test 12: Student application records survive scholarship expiry marking."""
    sid = 91010
    _created_sids.append(sid)
    with Session() as db:
        # Insert expired scholarship + application
        existing = db.get(Scholarship, sid)
        if existing:
            db.delete(existing); db.commit()
        s = Scholarship(
            id=sid, name="Historical Test Scholarship", provider="Test",
            description="For application history test.",
            data={"award_description": "₹5,000", "deadline": dl(-30)},
            source_url="https://example.gov.in/historical",
            source_type="manual_import",
            award_amount="₹5,000", award_amount_value=5000.0, award_currency="INR",
            deadline=dl(-30), record_status="verified", active=True,
            retrieved_at=datetime.now(timezone.utc),
            last_verified=datetime.now(timezone.utc),
            verification_evidence={"independently_reviewed": True, "review_method": "test"},
        )
        db.add(s); db.flush()
        # Create a student + application
        uid = "hist-test-uid-99"; pid = "hist-test-pid-99"
        if not db.get(User, uid):
            from werkzeug.security import generate_password_hash
            db.add(User(id=uid, email="hist99@example.test",
                        password_hash=generate_password_hash("TestPass1!"),
                        role="student", active=True))
            db.add(Profile(id=pid, user_id=uid, data={}))
            db.add(NotificationPreference(
                profile_id=pid, email_enabled=False, saved_scholarships_enabled=False,
                deadline_reminders_enabled=False, status_updates_enabled=False,
                new_matches_enabled=False,
            ))
        # Avoid duplicate application
        existing_app = db.scalars(
            select(Application).where(Application.profile_id == pid, Application.scholarship_id == sid)
        ).first()
        if not existing_app:
            db.add(Application(
                profile_id=pid, scholarship_id=sid, status="Shortlisted",
                updated_at=datetime.now(timezone.utc),
            ))
        db.commit()

        # Run expiry marking (live, not dry-run)
        result = mark_expired_scholarships_inactive(db, dry_run=False, actor_id="test:12")
        assert result["marked_inactive"] >= 1, "No scholarships were marked inactive"

        # Application must still exist
        application = db.scalars(
            select(Application).where(
                Application.profile_id == pid, Application.scholarship_id == sid,
            )
        ).first()
        assert application is not None, "Application was deleted when scholarship expired!"
        assert application.status == "Shortlisted", f"Status changed to {application.status}"

        # Scholarship record must still exist
        row = db.get(Scholarship, sid)
        assert row is not None, "Scholarship record was permanently deleted!"
        assert row.active is False, "Scholarship should be inactive"


def test_13_scholarship_records_not_permanently_deleted():
    """Test 13: mark_expired_scholarships_inactive never permanently deletes records."""
    sid = 91011
    _created_sids.append(sid)
    with Session() as db:
        existing = db.get(Scholarship, sid)
        if existing:
            db.delete(existing); db.commit()
        s = Scholarship(
            id=sid, name="Preservation Test Scholarship", provider="Preservation Test",
            description="Must never be permanently deleted.",
            data={"award_description": "₹1,000", "deadline": dl(-100)},
            source_url="https://example.gov.in/preserve",
            source_type="manual_import",
            award_amount="₹1,000", award_amount_value=1000.0, award_currency="INR",
            deadline=dl(-100), record_status="verified", active=True,
            retrieved_at=datetime.now(timezone.utc),
            last_verified=datetime.now(timezone.utc),
            verification_evidence={"independently_reviewed": True, "review_method": "test"},
        )
        db.add(s); db.commit()

        mark_expired_scholarships_inactive(db, dry_run=False, actor_id="test:13")

        post = db.get(Scholarship, sid)
        assert post is not None, "Scholarship was permanently deleted by mark_expired_inactive!"
        assert post.active is False, "Should be inactive after expiry"
        assert post.name == "Preservation Test Scholarship", "Name changed unexpectedly"
        assert post.provider == "Preservation Test", "Provider changed unexpectedly"
        # Original deadline preserved
        assert dl(-100) in str(post.deadline), f"Deadline changed: {post.deadline}"
        # Data payload has expiry marker
        assert post.data.get("deadline_expired") is True, "Missing deadline_expired marker in data"


# ===========================================================================
# Test 14: Timezone boundary handling
# ===========================================================================

class TestTimezoneBoundary:
    """Test 14: Asia/Kolkata timezone correctness."""

    def test_14a_today_ist_returns_kolkata_date(self):
        """today_ist() matches the Asia/Kolkata date."""
        from zoneinfo import ZoneInfo
        expected = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        assert today_ist() == expected

    def test_14b_utc_midnight_uses_ist_date(self):
        """Classification uses the IST date, not UTC date."""
        # Deadline 2026-11-25 (yesterday in IST 2026-11-26) → EXPIRED
        assert classify_deadline("2026-11-25", today=date(2026, 11, 26)) == DEADLINE_EXPIRED

    def test_14c_today_deadline_not_expired(self):
        """Deadline on IST today is still open (TODAY)."""
        assert classify_deadline("2026-11-26", today=date(2026, 11, 26)) == DEADLINE_TODAY

    def test_14d_enrich_adds_correct_label(self):
        item = {"deadline": "2026-11-25"}
        enrich_deadline_status(item, today=date(2026, 11, 26))
        assert item["deadline_status"] == DEADLINE_EXPIRED

    def test_14e_unknown_never_labelled_open(self):
        item = {"deadline": None}
        enrich_deadline_status(item, today=FIXED_TODAY)
        assert item["deadline_status"] == DEADLINE_UNKNOWN
        assert item["deadline_status"] != DEADLINE_OPEN


# ===========================================================================
# Test 15: Scheduler and duplicate-run protection
# ===========================================================================

class TestSchedulerAndDuplicateProtection:
    """Test 15: Scheduler configuration and concurrent-run protection."""

    def test_15a_dry_run_does_not_modify_db(self):
        """Dry-run returns candidate list without changing active flag."""
        sid = 91020
        _created_sids.append(sid)
        with Session() as db:
            existing = db.get(Scholarship, sid)
            if existing:
                db.delete(existing); db.commit()
            db.add(Scholarship(
                id=sid, name="Dry Run Test Scholarship", provider="Dry Run Test",
                description="For dry-run test.",
                data={"award_description": "₹2,000", "deadline": dl(-5)},
                source_url="https://example.gov.in/dryrun",
                source_type="manual_import",
                award_amount="₹2,000", award_amount_value=2000.0, award_currency="INR",
                deadline=dl(-5), record_status="verified", active=True,
                retrieved_at=datetime.now(timezone.utc),
                last_verified=datetime.now(timezone.utc),
                verification_evidence={"independently_reviewed": True, "review_method": "test"},
            ))
            db.commit()

            result = mark_expired_scholarships_inactive(db, dry_run=True, actor_id="test:15a")
            assert result["dry_run"] is True
            assert result["marked_inactive"] == 0

            row = db.get(Scholarship, sid)
            assert row.active is True, "Dry-run must not change active flag"

    def test_15b_duplicate_lock_prevention(self):
        """Concurrent expiry jobs are blocked by exclusive file lock."""
        import sys
        if sys.platform == "win32":
            pytest.skip("fcntl file locking is only available on Unix")
        import fcntl
        from scholarship_finder.expiry import LOCK_FILE, check_and_purge_expired_scholarships

        LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
        lock_fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        try:
            result = check_and_purge_expired_scholarships(dry_run=True, actor_id="test:15b_lock")
            assert result.get("status") == "skipped", (
                f"Expected 'skipped' when lock held, got: {result}"
            )
            assert result.get("reason") == "concurrent_worker_active"
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)

    def test_15c_scheduler_registered_in_jobs(self):
        """The expiry job and Asia/Kolkata timezone are configured in jobs.py."""
        import inspect
        import scholarship_finder.jobs as jobs_module

        source = inspect.getsource(jobs_module.start_scheduler)
        assert "scheduled_expiry_check" in source
        assert "automated_scholarship_expiry" in source
        assert "Asia/Kolkata" in source

    def test_15d_scheduled_expiry_check_callable_in_app_context(self):
        """scheduled_expiry_check runs without crashing inside a Flask app context."""
        from scholarship_finder.expiry import scheduled_expiry_check
        with app.app_context():
            try:
                scheduled_expiry_check()
            except Exception as exc:
                pytest.fail(f"scheduled_expiry_check raised: {exc}")


# ===========================================================================
# SQL filter correctness
# ===========================================================================

def test_sql_filter_excludes_past_deadlines():
    """active_deadline_filter SQL clause returns no rows with deadline < today."""
    with Session() as db:
        stmt = select(Scholarship)
        filtered = active_deadline_filter(stmt, Scholarship, today=FIXED_TODAY)
        rows = db.scalars(filtered).all()
        for row in rows:
            if row.deadline:
                try:
                    d = date.fromisoformat(str(row.deadline)[:10])
                    assert d >= FIXED_TODAY, (
                        f"SQL filter leaked expired: id={row.id} deadline={row.deadline}"
                    )
                except ValueError:
                    pass  # Unparseable deadline → UNKNOWN (kept by in-process guard)


def test_sql_filter_keeps_null_deadline_rows():
    """NULL-deadline rows pass active_deadline_filter (they are UNKNOWN, not EXPIRED)."""
    with Session() as db:
        stmt = select(Scholarship).where(Scholarship.deadline.is_(None))
        pre = db.scalars(stmt).all()
        filtered = active_deadline_filter(stmt, Scholarship, today=FIXED_TODAY)
        post = db.scalars(filtered).all()
        # Every NULL-deadline row in pre must still appear in post
        pre_ids = {r.id for r in pre}
        post_ids = {r.id for r in post}
        dropped = pre_ids - post_ids
        assert not dropped, f"SQL filter incorrectly removed NULL-deadline rows: {dropped}"


# ===========================================================================
# is_deadline_eligible unit tests
# ===========================================================================

@pytest.mark.parametrize("offset,expected", [
    (-5, False),   # expired
    (-1, False),   # yesterday
    (0,  True),    # today
    (1,  True),    # tomorrow
    (30, True),    # future
])
def test_is_deadline_eligible(offset, expected):
    result = is_deadline_eligible(dl(offset), today=FIXED_TODAY)
    assert result == expected, f"offset={offset}: expected {expected}, got {result}"


@pytest.mark.parametrize("bad", [None, "", "rolling", "ongoing"])
def test_unknown_deadline_is_eligible(bad):
    """UNKNOWN deadline is treated as potentially open (not expired)."""
    assert is_deadline_eligible(bad, today=FIXED_TODAY) is True, (
        f"UNKNOWN deadline {bad!r} should be eligible (not forced to EXPIRED)"
    )
