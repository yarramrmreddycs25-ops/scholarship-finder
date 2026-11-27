"""Comprehensive automated test suite for email notifications, scholarship tracking, and deadline reminders."""

from datetime import date, datetime, timedelta, timezone
import json
import subprocess
import sys
import uuid
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, func

from tests import app
from scholarship_finder.database import Session
from scholarship_finder.email_service import (
    MockProvider,
    generate_unsubscribe_token,
    get_email_provider,
    is_mail_enabled,
    send_email_notification,
    verify_unsubscribe_token,
)
from scholarship_finder.models import (
    Application,
    EmailDeliveryLog,
    EmailNotification,
    NotificationJobExecution,
    NotificationPreference,
    Profile,
    Saved,
    Scholarship,
    User,
)
from scholarship_finder.notification_engine import (
    now_kolkata,
    scan_and_generate_deadline_reminders,
    scan_and_notify_new_matches,
    send_application_status_notification,
    today_kolkata,
)
from security_test_support import authenticated_client, test_review_proof as make_review_proof

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")
created_test_scholarship_ids: list[int] = []


@pytest.fixture(autouse=True)
def cleanup_test_scholarships():
    yield
    if created_test_scholarship_ids:
        with Session() as db:
            from sqlalchemy import text
            for sid in list(created_test_scholarship_ids):
                db.execute(text("DELETE FROM saved WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM applications WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM notifications WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM email_notifications WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM scholarships WHERE id=:s"), {"s": sid})
            db.commit()
        created_test_scholarship_ids.clear()


def make_verified_scholarship(db, name, provider="Test Foundation", deadline=None, data_extra=None):
    d = {
        "award_amount": "₹50,000",
        "education_levels": ["Undergraduate"],
        "eligible_courses": ["Computer Science"],
        "eligible_states": ["Karnataka"],
        "eligible_categories": ["General"],
        "minimum_percentage": 75,
        "application_url": "https://provider.example/apply",
        **(data_extra or {}),
    }
    if deadline:
        d["deadline"] = deadline
    row = Scholarship(
        name=name,
        provider=provider,
        active=True,
        record_status="verified",
        source_url="https://provider.example/source",
        source_type="manual_import",
        last_verified=datetime.now(timezone.utc),
        data=d,
    )
    db.add(row)
    db.flush()
    row.verification_evidence = make_review_proof(row)
    db.commit()
    created_test_scholarship_ids.append(row.id)
    return row


@pytest.fixture(autouse=True)
def reset_mock_provider():
    MockProvider.reset()
    yield
    MockProvider.reset()


def test_mock_provider_recording_and_failure_simulation():
    provider = MockProvider()
    res = provider.send("test@example.com", "Subject", "<p>HTML</p>", "Text")
    assert res.success is True
    assert res.status == "delivered"
    assert len(MockProvider.sent_messages) == 1
    assert MockProvider.sent_messages[0]["to"] == "test@example.com"
    assert MockProvider.sent_messages[0]["subject"] == "Subject"

    # Test failure simulation
    MockProvider.fail_next = True
    res_fail = provider.send("fail@example.com", "Fail", "<p>F</p>", "F")
    assert res_fail.success is False
    assert res_fail.status == "failed"
    assert "Simulated" in res_fail.error


def test_unsubscribe_tokens():
    pid = "prof_test_unsub_123"
    token = generate_unsubscribe_token(pid, "deadline_reminders")
    assert token and ":" in token

    # Verification success
    parsed = verify_unsubscribe_token(token)
    assert parsed == (pid, "deadline_reminders")

    # Tampered token
    tampered = token[:-4] + "abcd"
    assert verify_unsubscribe_token(tampered) is None

    # Invalid token format
    assert verify_unsubscribe_token("invalid_token") is None


def test_deadline_reminders_all_intervals(monkeypatch):
    """Verifies deadline reminders generate across all configured intervals (30, 14, 7, 3, 1, 0 days)."""
    monkeypatch.setenv("MAIL_ENABLED", "true")
    client, user, pid = authenticated_client(app, role="student")
    today = today_kolkata()

    created_sids = []
    with Session() as db:
        # Create scholarships for each interval
        for interval in [30, 14, 7, 3, 1, 0]:
            deadline_str = (today + timedelta(days=interval)).isoformat()
            s = Scholarship(
                name=f"Scholarship {interval} Days",
                provider="Test Foundation",
                active=True,
                record_status="verified",
                source_url=f"https://provider.example/s{interval}",
                data={
                    "deadline": deadline_str,
                    "award_amount": f"₹{interval * 1000}",
                    "education_levels": ["Undergraduate"],
                    "required_documents": ["Marksheet"],
                },
            )
            db.add(s)
            db.flush()
            created_sids.append((s.id, interval, deadline_str))
            created_test_scholarship_ids.append(s.id)
            # Save the scholarship for the student
            db.add(Saved(profile_id=pid, scholarship_id=s.id))
        db.commit()

        # Execute deadline scan
        result = scan_and_generate_deadline_reminders(db, target_date=today, dry_run=False, force_send=True)
        assert result["scanned_profiles"] >= 1
        assert result["generated_emails"] >= 6
        assert result["sent_emails"] >= 6

        # Check recorded notifications in DB
        for sid, interval, deadline_str in created_sids:
            expected_stage = f"{interval}_days"
            notif = db.scalar(
                select(EmailNotification).where(
                    EmailNotification.profile_id == pid,
                    EmailNotification.scholarship_id == sid,
                    EmailNotification.reminder_stage == expected_stage,
                )
            )
            assert notif is not None
            assert notif.status == "sent"
            assert expected_stage in notif.dedup_key
            assert deadline_str in notif.dedup_key
            assert "ScholarPath" in notif.html_body
            assert "Unsubscribe" in notif.text_body


def test_duplicate_prevention_same_stage():
    """Confirms duplicate emails are prevented if the same student and stage are scanned twice."""
    client, user, pid = authenticated_client(app, role="student")
    today = today_kolkata()

    with Session() as db:
        s = Scholarship(
            name="Dedup Test Award",
            provider="Dedup Org",
            active=True,
            record_status="verified",
            source_url="https://provider.example/dedup",
            data={"deadline": (today + timedelta(days=7)).isoformat()},
        )
        db.add(s)
        db.flush()
        created_test_scholarship_ids.append(s.id)
        db.add(Saved(profile_id=pid, scholarship_id=s.id))
        db.commit()

        # First run: should generate 1 email
        res1 = scan_and_generate_deadline_reminders(db, target_date=today, dry_run=False, force_send=True)
        assert res1["generated_emails"] >= 1

        # Second run on same day: should prevent duplicate and generate 0
        res2 = scan_and_generate_deadline_reminders(db, target_date=today, dry_run=False, force_send=True)
        assert res2["duplicates_prevented"] >= 1


def test_deadline_change_allows_new_notification():
    """If provider changes the deadline, a new reminder is allowed for the new deadline version."""
    client, user, pid = authenticated_client(app, role="student")
    today = today_kolkata()

    with Session() as db:
        s = Scholarship(
            name="Deadline Change Award",
            provider="Change Org",
            active=True,
            record_status="verified",
            source_url="https://provider.example/change",
            data={"deadline": (today + timedelta(days=7)).isoformat()},
        )
        db.add(s)
        db.flush()
        created_test_scholarship_ids.append(s.id)
        db.add(Saved(profile_id=pid, scholarship_id=s.id))
        db.commit()

        # First run for old deadline
        scan_and_generate_deadline_reminders(db, target_date=today, dry_run=False, force_send=True)

        # Update deadline to 14 days away
        new_deadline = (today + timedelta(days=14)).isoformat()
        s.data = {"deadline": new_deadline}
        db.add(s)
        db.commit()

        # Scan again: 14_days stage for new deadline version must be generated
        res = scan_and_generate_deadline_reminders(db, target_date=today, dry_run=False, force_send=True)
        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == s.id,
                EmailNotification.reminder_stage == "14_days",
            )
        )
        assert notif is not None
        assert notif.deadline_version == new_deadline


def test_expired_and_inactive_scholarships_excluded():
    """Scholarships with passed deadlines or active=False must never generate reminders."""
    client, user, pid = authenticated_client(app, role="student")
    today = today_kolkata()

    with Session() as db:
        # Expired scholarship (deadline in past)
        s_past = Scholarship(
            name="Past Award",
            provider="Past Org",
            active=True,
            record_status="verified",
            source_url="https://provider.example/past",
            data={"deadline": (today - timedelta(days=5)).isoformat()},
        )
        # Inactive scholarship
        s_inactive = Scholarship(
            name="Inactive Award",
            provider="Inactive Org",
            active=False,
            record_status="verified",
            source_url="https://provider.example/inactive",
            data={"deadline": (today + timedelta(days=7)).isoformat()},
        )
        db.add_all([s_past, s_inactive])
        db.flush()
        created_test_scholarship_ids.extend([s_past.id, s_inactive.id])
        db.add(Saved(profile_id=pid, scholarship_id=s_past.id))
        db.add(Saved(profile_id=pid, scholarship_id=s_inactive.id))
        db.commit()

        res = scan_and_generate_deadline_reminders(db, target_date=today, dry_run=True)
        # Ensure neither expired nor inactive generated an email
        notif_past = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == s_past.id,
            )
        )
        notif_inact = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == s_inactive.id,
            )
        )
        assert notif_past is None
        assert notif_inact is None


def test_student_notification_preferences_api():
    """Tests GET and POST /api/notification-settings."""
    client, user, pid = authenticated_client(app, role="student")

    # Read default settings
    res = client.get("/api/notification-settings")
    assert res.status_code == 200
    data = res.json
    assert data["email_enabled"] is True
    assert data["deadline_reminders_enabled"] is True
    assert 30 in data["reminder_days"]

    # Update preferences
    post_res = client.post(
        "/api/notification-settings",
        json={
            "email_enabled": True,
            "deadline_reminders_enabled": False,
            "reminder_days": [14, 3],
            "preferred_email": "custom.student@example.org",
        },
    )
    assert post_res.status_code == 200
    updated = post_res.json
    assert updated["deadline_reminders_enabled"] is False
    assert updated["reminder_days"] == [14, 3]
    assert updated["preferred_email"] == "custom.student@example.org"
    # Security invariant: registered database login email remains active recipient, never overridden by frontend
    assert updated["active_recipient_email"] == user.email

    # Also verify legacy /api/reminder-settings reflects the change
    legacy_res = client.get("/api/reminder-settings")
    assert legacy_res.status_code == 200
    assert legacy_res.json["reminder_days"] == [14, 3]


def test_application_status_change_notifications():
    """Status change on an application dispatches status update email with previous/new status."""
    client, user, pid = authenticated_client(app, role="student")

    with Session() as db:
        s = make_verified_scholarship(db, "Status Test Scheme", provider="Govt Agency", deadline="2026-12-31")
        sid = s.id

    # 1. Create initial application
    res_init = client.post("/api/applications", json={"scholarship_id": sid, "status": "Interested"})
    assert res_init.status_code == 200

    # 2. Update status to 'Preparing'
    res = client.post(
        "/api/applications",
        json={
            "scholarship_id": sid,
            "status": "Preparing",
            "notes": "Gathering income certificates",
            "next_action": "Visit Tahsildar office",
        },
    )
    assert res.status_code == 200

    with Session() as db:
        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
                EmailNotification.notification_type == "status_update",
            )
        )
        assert notif is not None
        assert "is now 'Preparing'" in notif.subject
        assert "Gathering income certificates" in notif.html_body
        assert "Visit Tahsildar office" in notif.html_body

    # 3. Update status to 'Submitted'
    client.post(
        "/api/applications",
        json={"scholarship_id": sid, "status": "Submitted"},
    )
    with Session() as db:
        confirm_notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
                EmailNotification.notification_type == "submission_confirm",
            )
        )
        assert confirm_notif is not None
        assert "Application Submission Recorded" in confirm_notif.subject


def test_application_custom_tracking_fields():
    """Tests notes, next_action, and submission_date persistence."""
    client, user, pid = authenticated_client(app, role="student")

    with Session() as db:
        s = make_verified_scholarship(db, "Field Test Scheme", provider="Agency")
        sid = s.id

    post_res = client.post(
        "/api/applications",
        json={
            "scholarship_id": sid,
            "status": "Submitted",
            "notes": "Ref: SCHOLAR-9988",
            "next_action": "Await merit list on Dec 10",
        },
    )
    assert post_res.status_code == 200

    get_res = client.get("/api/applications")
    assert get_res.status_code == 200
    item = next(x for x in get_res.json if x["id"] == sid)
    assert item["status"] == "Submitted"
    assert item["notes"] == "Ref: SCHOLAR-9988"
    assert item["next_action"] == "Await merit list on Dec 10"
    assert item["submission_date"] is not None


def test_new_matching_scholarships_notification():
    """A newly verified scholarship matching a student profile triggers a match email."""
    client, user, pid = authenticated_client(app, role="student")

    # Set up student profile
    profile_res = client.post(
        "/api/profile",
        json={
            "education_level": "Undergraduate",
            "course": "Computer Science",
            "state": "Karnataka",
            "category": "General",
            "annual_income": 200000,
            "percentage": 85,
            "academic_year": "2026-27",
            "year_of_study": "2",
            "gender": "Male",
        },
    )
    assert profile_res.status_code == 200

    with Session() as db:
        # Create matching scholarship with exact criteria
        s_match = make_verified_scholarship(
            db,
            "Karnataka CS Merit Award",
            provider="Tech Trust",
            deadline="2026-12-25",
            data_extra={
                "education_levels": ["Undergraduate"],
                "eligible_courses": ["Computer Science"],
                "eligible_states": ["Karnataka"],
                "eligible_categories": ["General"],
                "eligible_years": [2],
                "minimum_percentage": 75,
                "maximum_income": 300000,
                "opening_date": "2026-10-01",
                "academic_year": "2026-27",
                "eligibility_requirements": {
                    "income": {"published": True, "status": "unrestricted", "evidence": "No income bar"},
                    "gender": {"published": True, "status": "unrestricted", "evidence": "All genders"},
                },
            },
        )

        # Run match scanner
        res = scan_and_notify_new_matches(db, s_match.id, dry_run=False, force_send=True)
        assert res["matched_students"] >= 1
        assert res["notified_students"] >= 1

        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == s_match.id,
                EmailNotification.notification_type == "new_match",
            )
        )
        assert notif is not None
        assert "Karnataka CS Merit Award is now available" in notif.subject
        assert "Tech Trust" in notif.html_body


def test_unsubscribe_endpoint():
    """Unsubscribe token link updates student preference."""
    client, user, pid = authenticated_client(app, role="student")
    token = generate_unsubscribe_token(pid, "status_updates")

    res = client.get(f"/api/unsubscribe?token={token}")
    assert res.status_code == 200
    assert "Notification Preferences Updated" in res.data.decode("utf-8")

    with Session() as db:
        pref = db.get(NotificationPreference, pid)
        assert pref.status_updates_enabled is False


def test_admin_notification_endpoints():
    """Admin dashboard endpoints verify authorization, metrics, logs, and dry-run preview."""
    admin_client, admin_user, admin_pid = authenticated_client(app, role="admin")
    student_client, student_user, student_pid = authenticated_client(app, role="student")

    # Student cannot access admin endpoints (403)
    assert student_client.get("/api/admin/notifications/overview").status_code == 403
    assert student_client.post("/api/admin/notifications/preview-run").status_code == 403
    assert student_client.get("/admin/notifications").status_code == 403

    # Admin access
    ov = admin_client.get("/api/admin/notifications/overview")
    assert ov.status_code == 200
    assert "metrics" in ov.json
    assert "mail_enabled" in ov.json

    prev = admin_client.post("/api/admin/notifications/preview-run", json={})
    assert prev.status_code == 200
    assert "scanned_profiles" in prev.json
    assert prev.json["dry_run"] is True

    logs_res = admin_client.get("/api/admin/notifications/logs")
    assert logs_res.status_code == 200
    assert "logs" in logs_res.json

    sched_res = admin_client.get("/api/admin/notifications/scheduled-preview")
    assert sched_res.status_code == 200
    assert "upcoming_reminders" in sched_res.json

    page_res = admin_client.get("/admin/notifications")
    assert page_res.status_code == 200
    assert b"Email delivery &amp; tracking monitor" in page_res.data


def test_dry_run_mode_does_not_send_live_emails(monkeypatch):
    """When dry_run=True, notifications are recorded as dry_run with zero real deliveries."""
    client, user, pid = authenticated_client(app, role="student")
    today = today_kolkata()

    with Session() as db:
        s = Scholarship(
            name="Dry Run Award",
            provider="Dry Run Foundation",
            active=True,
            record_status="verified",
            source_url="https://provider.example/dry",
            data={"deadline": (today + timedelta(days=1)).isoformat()},
        )
        db.add(s)
        db.flush()
        created_test_scholarship_ids.append(s.id)
        db.add(Saved(profile_id=pid, scholarship_id=s.id))
        db.commit()

        # Execute in dry-run mode
        result = scan_and_generate_deadline_reminders(db, target_date=today, dry_run=True)
        assert result["dry_run"] is True

        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == s.id,
            )
        )
        assert notif is not None
        assert notif.status == "dry_run"


def test_saved_scholarship_triggers_one_confirmation():
    """Saving a scholarship triggers exactly one confirmation notification to authenticated DB email."""
    client, user, pid = authenticated_client(app, role="student")
    with Session() as db:
        s = make_verified_scholarship(db, "Save Trigger Test Scholarship")
        sid = s.id

    res = client.post("/api/saved", json={"scholarship_id": sid})
    assert res.status_code == 200

    with Session() as db:
        saved_row = db.scalar(select(Saved).where(Saved.profile_id == pid, Saved.scholarship_id == sid))
        assert saved_row is not None

        notifs = db.scalars(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
                EmailNotification.notification_type == "saved_confirmation",
            )
        ).all()
        assert len(notifs) == 1
        notif = notifs[0]
        assert notif.recipient_email == user.email
        assert notif.subject == "Your Scholarship Has Been Saved — ScholarPath"
        assert "SCHOLARSHIP DETAILS" in notif.text_body
        assert "YOUR NEXT STEPS" in notif.text_body
        assert "Save Trigger Test Scholarship" in notif.text_body


def test_frontend_email_cannot_override_recipient():
    """Frontend-supplied email in payload or query params cannot override registered database email."""
    client, user, pid = authenticated_client(app, role="student")
    with Session() as db:
        s = make_verified_scholarship(db, "Security Recipient Test Award")
        sid = s.id

    # Malicious client attempts to pass a spoofed recipient
    res = client.post(
        "/api/saved",
        json={
            "scholarship_id": sid,
            "email": "hacker@evil.test",
            "recipient_email": "attacker@darkweb.test",
            "preferred_email": "attacker@darkweb.test",
        },
    )
    assert res.status_code == 200

    with Session() as db:
        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
            )
        )
        assert notif is not None
        # Must STRICTLY equal the user's database login email, NEVER the attacker's email
        assert notif.recipient_email == user.email
        assert notif.recipient_email != "hacker@evil.test"
        assert notif.recipient_email != "attacker@darkweb.test"


def test_saving_same_scholarship_twice_no_duplicate_confirmation():
    """Repeatedly saving the same scholarship prevents duplicate confirmation emails."""
    client, user, pid = authenticated_client(app, role="student")
    with Session() as db:
        s = make_verified_scholarship(db, "Duplicate Save Protection Award")
        sid = s.id

    # First save
    res1 = client.post("/api/saved", json={"scholarship_id": sid})
    assert res1.status_code == 200

    # Second save of the exact same scholarship
    res2 = client.post("/api/saved", json={"scholarship_id": sid})
    assert res2.status_code == 200

    with Session() as db:
        count = db.scalar(
            select(func.count(EmailNotification.id)).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
                EmailNotification.notification_type == "saved_confirmation",
            )
        )
        assert count == 1, f"Expected 1 confirmation notification, found {count}"


def test_failed_save_does_not_trigger_email():
    """Failed save actions (e.g. non-existent or unverified scholarships) do not trigger emails."""
    client, user, pid = authenticated_client(app, role="student")
    MockProvider.reset()

    # Non-existent scholarship
    res = client.post("/api/saved", json={"scholarship_id": 99999999})
    assert res.status_code == 404
    assert len(MockProvider.sent_messages) == 0

    with Session() as db:
        notifs = db.scalars(
            select(EmailNotification).where(EmailNotification.profile_id == pid)
        ).all()
        assert len(notifs) == 0


def test_unauthenticated_request_cannot_trigger_emails():
    """Unauthenticated requests cannot save scholarships or trigger notifications."""
    from tests import app
    test_client = app.test_client()
    MockProvider.reset()

    res = test_client.post("/api/saved", json={"scholarship_id": 130})
    assert res.status_code in (401, 302)
    assert len(MockProvider.sent_messages) == 0


def test_missing_login_email_handled_safely():
    """Accounts without a valid login email are handled safely without crashing."""
    from scholarship_finder.notification_engine import send_saved_scholarship_notification
    with Session() as db:
        # Create a user with no email
        u = User(id=uuid.uuid4().hex, email="", password_hash="dummy", role="student", active=True)
        p = Profile(id=uuid.uuid4().hex, user_id=u.id, data={})
        s = make_verified_scholarship(db, "No Email Test Award")
        db.add(u)
        db.add(p)
        db.commit()

        # Attempt to notify
        result = send_saved_scholarship_notification(db, p.id, s.id)
        assert result is None  # Handled safely, no notification dispatched

        # Cleanup
        db.delete(p)
        db.delete(u)
        db.commit()


def test_disabled_saved_scholarships_preference_respected():
    """Disabling saved scholarship confirmation preference prevents confirmation emails."""
    client, user, pid = authenticated_client(app, role="student")
    # Disable saved_scholarships_enabled
    opt_out = client.post(
        "/api/notification-settings",
        json={"saved_scholarships_enabled": False, "email_enabled": True},
    )
    assert opt_out.status_code == 200

    with Session() as db:
        s = make_verified_scholarship(db, "Opt-out Test Award")
        sid = s.id

    res = client.post("/api/saved", json={"scholarship_id": sid})
    assert res.status_code == 200

    with Session() as db:
        notifs = db.scalars(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
            )
        ).all()
        assert len(notifs) == 0


def test_smtp_failure_recorded_and_admin_retry():
    """SMTP delivery failures are logged and can be retried without duplicate notifications."""
    client, user, pid = authenticated_client(app, role="student")
    admin_client, admin_user, admin_pid = authenticated_client(app, role="admin")

    with Session() as db:
        s = make_verified_scholarship(db, "Failure & Retry Test Award")
        sid = s.id

    # Simulate provider failure on all send attempts for this notification
    MockProvider.fail_all = True

    res = client.post("/api/saved", json={"scholarship_id": sid})
    assert res.status_code == 200

    with Session() as db:
        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
            )
        )
        assert notif is not None
        assert notif.status == "failed"
        assert notif.last_error is not None
        notif_id = notif.id

    # Admin retries failed notifications after provider connectivity is restored
    MockProvider.fail_all = False
    retry_res = admin_client.post("/api/admin/notifications/retry-failed")
    assert retry_res.status_code == 200
    assert retry_res.json.get("retried", 0) >= 1

    with Session() as db:
        updated_notif = db.get(EmailNotification, notif_id)
        assert updated_notif.status == "sent"

        # Verify only 1 notification row exists for this save (no duplicates created by retry)
        total = db.scalar(
            select(func.count(EmailNotification.id)).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
            )
        )
        assert total == 1


def test_existing_save_and_tracking_functionality_continues_working():
    """Existing saved list, removal, application tracker, and dashboard counters work normally."""
    client, user, pid = authenticated_client(app, role="student")
    with Session() as db:
        s = make_verified_scholarship(db, "Regression Check Award")
        sid = s.id

    # 1. Save scholarship
    save_res = client.post("/api/saved", json={"scholarship_id": sid})
    assert save_res.status_code == 200

    # 2. List saved scholarships
    list_res = client.get("/api/saved")
    assert list_res.status_code == 200
    saved_ids = [item["id"] for item in list_res.json]
    assert sid in saved_ids

    # 3. Track application with status and notes
    app_res = client.post(
        "/api/applications",
        json={
            "scholarship_id": sid,
            "status": "Applied",
            "notes": "Application submitted via NSP portal",
            "next_action": "Check result in December",
        },
    )
    assert app_res.status_code == 200

    # 4. Read applications
    apps_res = client.get("/api/applications")
    assert apps_res.status_code == 200
    tracked = next((a for a in apps_res.json if a["id"] == sid), None)
    assert tracked is not None
    assert tracked["status"] == "Applied"
    assert tracked["notes"] == "Application submitted via NSP portal"

    # 5. Dashboard counters
    dash_res = client.get("/api/dashboard")
    assert dash_res.status_code == 200
    assert dash_res.json["saved"] >= 1

    # 6. Delete from saved
    del_res = client.delete(f"/api/saved?scholarship_id={sid}")
    assert del_res.status_code == 200
    list_after_del = client.get("/api/saved")
    remaining_ids = [item["id"] for item in list_after_del.json]
    assert sid not in remaining_ids


def test_multi_student_recipient_isolation():
    """Each student's notifications dispatch strictly to their own registered email without cross-leakage."""
    client_a, user_a, pid_a = authenticated_client(app, role="student")
    client_b, user_b, pid_b = authenticated_client(app, role="student")

    with Session() as db:
        s1 = make_verified_scholarship(db, "Student A Opportunity")
        s2 = make_verified_scholarship(db, "Student B Opportunity")
        sid1, sid2 = s1.id, s2.id

    # Student A saves Scholarship 1
    res_a = client_a.post("/api/saved", json={"scholarship_id": sid1})
    assert res_a.status_code == 200

    # Student B saves Scholarship 2
    res_b = client_b.post("/api/saved", json={"scholarship_id": sid2})
    assert res_b.status_code == 200

    with Session() as db:
        notif_a = db.scalars(
            select(EmailNotification).where(EmailNotification.profile_id == pid_a)
        ).all()
        notif_b = db.scalars(
            select(EmailNotification).where(EmailNotification.profile_id == pid_b)
        ).all()

        assert len(notif_a) == 1
        assert notif_a[0].recipient_email == user_a.email
        assert notif_a[0].scholarship_id == sid1
        assert user_b.email not in notif_a[0].html_body

        assert len(notif_b) == 1
        assert notif_b[0].recipient_email == user_b.email
        assert notif_b[0].scholarship_id == sid2
        assert user_a.email not in notif_b[0].html_body


def test_scholarship_deadline_change_notification():
    """Deadline changes notify following students and deduplicate on identical deadlines."""
    from scholarship_finder.notification_engine import notify_scholarship_deadline_change
    client, user, pid = authenticated_client(app, role="student")

    with Session() as db:
        s = make_verified_scholarship(db, "Deadline Change Test Scheme", deadline="2026-11-30")
        sid = s.id

    # Student saves scholarship
    client.post("/api/saved", json={"scholarship_id": sid})

    with Session() as db:
        # Provider extends deadline
        res = notify_scholarship_deadline_change(
            db,
            scholarship_id=sid,
            previous_deadline="2026-11-30",
            new_deadline="2026-12-31",
            change_reason="Official application timeline extension by AICTE.",
        )
        assert res["notified"] == 1

        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
                EmailNotification.notification_type == "deadline_change",
            )
        )
        assert notif is not None
        assert notif.recipient_email == user.email
        assert "Important Deadline Update" in notif.subject
        assert "2026-12-31" in notif.text_body

        # Triggering again for the exact same new deadline deduplicates
        res_repeat = notify_scholarship_deadline_change(
            db,
            scholarship_id=sid,
            previous_deadline="2026-11-30",
            new_deadline="2026-12-31",
        )
        assert res_repeat["duplicates_prevented"] >= 1


def test_admin_category_toggles_and_eligible_recipients_audit():
    """Admin can audit registered students and toggle global notification categories."""
    admin_client, admin_user, admin_pid = authenticated_client(app, role="admin")
    student_client, student_user, student_pid = authenticated_client(app, role="student")

    # Audit endpoint
    audit_res = admin_client.get("/api/admin/notifications/eligible-recipients")
    assert audit_res.status_code == 200
    data = audit_res.json
    assert "total_registered_students" in data
    assert "category_eligibility" in data
    assert "eligible_students" in data

    # Toggle off saved_scholarships category globally
    toggle_res = admin_client.post(
        "/api/admin/notifications/categories",
        json={"saved_scholarships": False},
    )
    assert toggle_res.status_code == 200
    assert toggle_res.json["categories"]["saved_scholarships"] is False

    with Session() as db:
        s = make_verified_scholarship(db, "Category Gate Test Award")
        sid = s.id

    # Student saves scholarship while category is globally disabled
    save_res = student_client.post("/api/saved", json={"scholarship_id": sid})
    assert save_res.status_code == 200

    with Session() as db:
        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == student_pid,
                EmailNotification.scholarship_id == sid,
            )
        )
        assert notif is None  # Category switch prevented dispatch

    # Re-enable category
    admin_client.post(
        "/api/admin/notifications/categories",
        json={"saved_scholarships": True},
    )


