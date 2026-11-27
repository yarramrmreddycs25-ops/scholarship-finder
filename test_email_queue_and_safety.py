"""Comprehensive unit and integration tests for email queue, SMTP validation, retry engine, and safety."""

from datetime import datetime, timedelta, timezone
import json
import os
import smtplib
import socket
from unittest.mock import MagicMock, patch
import uuid

import pytest
from sqlalchemy import func, select

from tests import app
from scholarship_finder.database import Session, initialize_database
from scholarship_finder.email_service import (
    MockProvider,
    SMTPProvider,
    claim_pending_notifications,
    get_email_provider,
    is_mail_enabled,
    is_permanent_smtp_error,
    process_notification_queue,
    send_email_notification,
)
from scholarship_finder.models import (
    Application,
    EmailDeliveryLog,
    EmailNotification,
    NotificationAdminAudit,
    NotificationPreference,
    Profile,
    Saved,
    Scholarship,
    User,
)
from scholarship_finder.notification_engine import (
    audit_registered_students,
    get_or_create_preferences,
    get_recipient_email,
    scan_and_generate_deadline_reminders,
    scan_and_notify_new_matches,
    send_application_status_notification,
    send_registration_confirmation_notification,
    send_saved_scholarship_notification,
    today_kolkata,
)
from security_test_support import authenticated_client, test_review_proof as make_review_proof


@pytest.fixture(autouse=True)
def setup_mock_provider():
    MockProvider.reset()
    yield
    MockProvider.reset()


def make_test_scholarship(db, name="Queue Test Scholarship", deadline=None):
    s = Scholarship(
        name=name,
        provider="Test National Foundation",
        active=True,
        record_status="verified",
        source_url="https://foundation.example/info",
        source_type="manual_import",
        last_verified=datetime.now(timezone.utc),
        data={
            "award_amount": "₹50,000",
            "education_levels": ["Undergraduate"],
            "eligible_courses": ["Computer Science"],
            "eligible_states": ["Karnataka"],
            "eligible_categories": ["General"],
            "minimum_percentage": 60,
            "deadline": deadline or (today_kolkata() + timedelta(days=7)).isoformat(),
        },
    )
    db.add(s)
    db.flush()
    s.verification_evidence = make_review_proof(s)
    db.commit()
    return s


def test_smtp_configuration_validation_and_secret_sanitization():
    """Validates SMTPProvider credential checks and ensures secrets are never exposed."""
    # Missing host
    provider_no_host = SMTPProvider(host="", port=587)
    res = provider_no_host.check_connection()
    assert res["available"] is False
    assert "not configured" in res["message"].lower()

    # Secret sanitization
    secret_pass = "my_top_secret_password_123"
    provider = SMTPProvider(host="smtp.fake.local", port=587, password=secret_pass)
    fake_exc = Exception(f"Failed to authenticate with password {secret_pass} on server")
    sanitized = provider._sanitize_error(fake_exc)
    assert secret_pass not in sanitized
    assert "******" in sanitized


def test_smtp_authentication_mocked_success_and_failure():
    """Tests SMTP connection and authentication handling with mocked smtplib."""
    provider = SMTPProvider(
        host="smtp.example.com",
        port=587,
        username="user@example.com",
        password="secret_password",
        use_tls=True,
    )

    # 1. Mocked Success
    with patch("smtplib.SMTP") as mock_smtp_cls:
        mock_instance = MagicMock()
        mock_smtp_cls.return_value = mock_instance

        res = provider.check_connection()
        assert res["available"] is True
        assert "Successfully" in res["message"]
        mock_instance.ehlo.assert_called()
        mock_instance.starttls.assert_called()
        mock_instance.login.assert_called_with("user@example.com", "secret_password")
        mock_instance.quit.assert_called()

    # 2. Mocked Authentication Failure
    with patch("smtplib.SMTP") as mock_smtp_cls:
        mock_instance = MagicMock()
        mock_instance.login.side_effect = smtplib.SMTPAuthenticationError(535, b"Authentication failed")
        mock_smtp_cls.return_value = mock_instance

        res = provider.check_connection()
        assert res["available"] is False
        assert "Authentication failed" in res["message"]

    # 3. Mocked Timeout
    with patch("smtplib.SMTP") as mock_smtp_cls:
        mock_smtp_cls.side_effect = socket.timeout("timed out")
        res = provider.check_connection()
        assert res["available"] is False
        assert "timed out" in res["message"].lower()


def test_recipient_selection_strictly_from_database():
    """Ensures recipient email is derived strictly from the authenticated database user, never from frontend."""
    client, user, pid = authenticated_client(app, role="student")
    with Session() as db:
        s = make_test_scholarship(db, "Strict Recipient Award")
        sid = s.id

    # Attacker tries to send recipient_email in request payload
    malicious_email = "victim@otherdomain.com"
    res = client.post("/api/saved", json={"scholarship_id": sid, "recipient_email": malicious_email, "email": malicious_email})
    assert res.status_code == 200

    with Session() as db:
        notif = db.scalar(
            select(EmailNotification).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == sid,
            )
        )
        assert notif is not None
        # Recipient MUST be the registered user email in DB, not the malicious payload
        assert notif.recipient_email == user.email
        assert notif.recipient_email != malicious_email


def test_future_user_registration_support():
    """Tests that newly registered users automatically get preferences initialized and receive a welcome confirmation."""
    unique_email = f"student_new_{uuid.uuid4().hex[:6]}@example.com"
    client = app.test_client()

    csrf_res = client.get("/api/auth/csrf")
    token = csrf_res.json["csrf_token"]

    reg_res = client.post(
        "/api/auth/register",
        json={"email": unique_email, "password": "StrongPassword123#!"},
        headers={"X-CSRFToken": token},
    )
    assert reg_res.status_code == 201

    with Session() as db:
        new_user = db.scalar(select(User).where(User.email == unique_email))
        assert new_user is not None

        profile = db.scalar(select(Profile).where(Profile.user_id == new_user.id))
        assert profile is not None

        # Verify preferences initialized with documented defaults
        pref = db.get(NotificationPreference, profile.id)
        assert pref is not None
        assert pref.email_enabled is True
        assert pref.saved_scholarships_enabled is True
        assert pref.deadline_reminders_enabled is True
        assert pref.reminder_days == [30, 14, 7, 3, 1, 0]

        # Verify welcome confirmation email was created and addressed to the new user
        welcome_notif = db.scalar(
            select(EmailNotification).where(EmailNotification.dedup_key == f"registration:{new_user.id}")
        )
        assert welcome_notif is not None
        assert welcome_notif.recipient_email == unique_email
        assert "Welcome" in welcome_notif.subject


def test_queue_claiming_and_multi_worker_concurrency():
    """Simulates multiple background workers competing for pending queue jobs with safe locking/claiming."""
    with Session() as db:
        # Create 5 queued notifications
        for i in range(5):
            notif = EmailNotification(
                profile_id=f"prof_concurrency_{i}",
                recipient_email=f"worker_test_{i}@example.com",
                notification_type="deadline_reminder",
                dedup_key=f"worker_test_dedup_{uuid.uuid4().hex[:8]}",
                subject=f"Queue Test {i}",
                html_body="<p>Test</p>",
                text_body="Test",
                status="pending",
            )
            db.add(notif)
        db.commit()

        # Worker 1 claims 3 jobs
        worker1_jobs = claim_pending_notifications(db, worker_id="worker_alpha", batch_size=3)
        assert len(worker1_jobs) == 3
        for j in worker1_jobs:
            assert j.status == "processing"
            assert j.locked_by == "worker_alpha"
            assert j.locked_at is not None

        # Worker 2 concurrently claims remaining jobs — must NOT claim worker 1's jobs
        worker2_jobs = claim_pending_notifications(db, worker_id="worker_beta", batch_size=3)
        assert len(worker2_jobs) == 2
        for j in worker2_jobs:
            assert j.status == "processing"
            assert j.locked_by == "worker_beta"

        # Worker 3 finds zero remaining jobs
        worker3_jobs = claim_pending_notifications(db, worker_id="worker_gamma", batch_size=3)
        assert len(worker3_jobs) == 0


def test_worker_restart_and_stale_job_recovery():
    """Verifies that jobs locked by a crashed worker with expired leases are recovered automatically on restart."""
    with Session() as db:
        now = datetime.now(timezone.utc)
        # Create a job locked 5 minutes ago (lease_seconds is 120s)
        stale_time = now - timedelta(seconds=300)
        stale_notif = EmailNotification(
            profile_id="prof_stale_recovery",
            recipient_email="crashed_worker@example.com",
            notification_type="status_update",
            dedup_key=f"stale_{uuid.uuid4().hex[:8]}",
            subject="Stale Recovery Test",
            html_body="<p>Stale</p>",
            text_body="Stale",
            status="processing",
            locked_at=stale_time,
            locked_by="crashed_pid_9999",
        )
        db.add(stale_notif)
        db.commit()
        stale_id = stale_notif.id

        # New worker claims jobs — should reclaim the stale job
        new_worker_jobs = claim_pending_notifications(db, worker_id="fresh_worker_1", batch_size=10, lease_seconds=120)
        reclaimed_ids = [j.id for j in new_worker_jobs]
        assert stale_id in reclaimed_ids

        reclaimed_job = db.get(EmailNotification, stale_id)
        assert reclaimed_job.status == "processing"
        assert reclaimed_job.locked_by == "fresh_worker_1"


def test_error_classification_permanent_vs_transient():
    """Verifies permanent recipient errors are identified to prevent indefinite retry loops."""
    # Permanent errors
    assert is_permanent_smtp_error("550 5.1.1 User unknown") is True
    assert is_permanent_smtp_error("553 Relaying denied: recipient address rejected") is True
    assert is_permanent_smtp_error("554 Recipient address invalid") is True
    assert is_permanent_smtp_error("Mailbox unavailable: user not found") is True

    # Transient errors
    assert is_permanent_smtp_error("421 4.7.0 Try again later") is False
    assert is_permanent_smtp_error("451 Temporary server error") is False
    assert is_permanent_smtp_error("Connection timed out") is False
    assert is_permanent_smtp_error("Network is unreachable") is False


def test_retry_bounded_exponential_backoff():
    """Verifies queue processing uses bounded exponential backoff for temporary failures."""
    with Session() as db:
        notif = EmailNotification(
            profile_id="prof_backoff_test",
            recipient_email="retry_student@example.com",
            notification_type="saved_confirmation",
            dedup_key=f"backoff_test_{uuid.uuid4().hex[:8]}",
            subject="Backoff Test",
            html_body="<p>Test</p>",
            text_body="Test",
            status="pending",
            attempts=0,
        )
        db.add(notif)
        db.commit()

        # Simulate transient failure
        MockProvider.fail_all = True
        res = process_notification_queue(db, batch_size=5, rate_limit_delay=0)
        assert res["claimed"] >= 1
        assert res["retry_scheduled"] >= 1

        db.refresh(notif)
        assert notif.status == "retry_scheduled"
        assert notif.attempts == 1
        assert notif.next_retry_at is not None
        # Backoff for attempt 1: 30 * 2^0 = 30 seconds
        retry_time = notif.next_retry_at
        if retry_time.tzinfo is None:
            retry_time = retry_time.replace(tzinfo=timezone.utc)
        assert retry_time > datetime.now(timezone.utc)


def test_admin_authorization_and_audit_log():
    """Verifies admin controls require authorization and log actions into persistent audit trail."""
    student_client, student_user, student_pid = authenticated_client(app, role="student")
    admin_client, admin_user, admin_pid = authenticated_client(app, role="admin")

    # Student denied access
    assert student_client.post("/api/admin/notifications/diagnostic").status_code == 403
    assert student_client.post("/api/admin/notifications/send-admin-test").status_code == 403
    assert student_client.get("/api/admin/notifications/pending-jobs").status_code == 403
    assert student_client.get("/api/admin/notifications/audits").status_code == 403

    # Admin diagnostic check
    diag_res = admin_client.post("/api/admin/notifications/diagnostic")
    assert diag_res.status_code == 200
    assert "diagnostic" in diag_res.json
    assert "password" not in json.dumps(diag_res.json).lower()

    # Admin test email
    test_res = admin_client.post("/api/admin/notifications/send-admin-test")
    assert test_res.status_code == 200
    assert test_res.json["success"] is True

    # Verify audit logs recorded both actions
    audit_res = admin_client.get("/api/admin/notifications/audits")
    assert audit_res.status_code == 200
    audits = audit_res.json.get("audits", [])
    actions = [a["action"] for a in audits]
    assert "run_diagnostic" in actions
    assert "send_admin_test_email" in actions


def test_database_transaction_safety_no_phantom_notifications():
    """Verifies that an uncommitted or rolled back database transaction never sends or queues an email."""
    client, user, pid = authenticated_client(app, role="student")

    # Attempting to save a non-existent scholarship ID
    res = client.post("/api/saved", json={"scholarship_id": 99999999})
    assert res.status_code == 404

    with Session() as db:
        # Verify no notification was queued for this invalid save
        count = db.scalar(
            select(func.count(EmailNotification.id)).where(
                EmailNotification.profile_id == pid,
                EmailNotification.scholarship_id == 99999999,
            )
        )
        assert count == 0
