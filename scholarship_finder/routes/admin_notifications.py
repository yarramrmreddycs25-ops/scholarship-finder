"""Admin monitoring endpoints and controls for the automated email notification system."""

from __future__ import annotations
from datetime import datetime, timezone, timedelta
import os
from typing import Any
from zoneinfo import ZoneInfo

from flask import abort, jsonify, request, send_from_directory
from flask_login import current_user
from sqlalchemy import func, select, desc, or_

from ..config import BASE
from ..database import Session
from ..email_service import get_email_provider, is_mail_enabled, send_email_notification
from ..models import (
    Application,
    EmailDeliveryLog,
    EmailNotification,
    NotificationAdminAudit,
    NotificationJobExecution,
    NotificationPreference,
    Profile,
    Saved,
    Scholarship,
    User,
)
from ..notification_engine import (
    audit_registered_students,
    get_global_notification_settings,
    scan_and_generate_deadline_reminders,
    today_kolkata,
)
from ..records import as_dict
from .blueprint import bp

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def require_admin():
    """Enforces strict administrator authentication and authorization."""
    if not current_user.is_authenticated:
        abort(401)
    if getattr(current_user, "role", None) != "admin":
        abort(403)


def log_admin_action(db: Any, action: str, details: dict[str, Any]):
    """Records an administrator notification action into the persistent audit trail."""
    try:
        actor_id = getattr(current_user, "id", "anonymous_admin")
        ip = request.remote_addr or "127.0.0.1"
        audit = NotificationAdminAudit(
            actor_id=actor_id,
            action=action,
            details=details,
            ip_address=ip,
        )
        db.add(audit)
        db.commit()
    except Exception:
        pass


def mask_email(email: str | None) -> str:
    """Masks email address for privacy in admin logs (e.g. j***@example.com)."""
    if not email or "@" not in email:
        return "hidden@domain.local"
    user_part, domain = email.split("@", 1)
    if len(user_part) <= 2:
        masked_user = user_part[0] + "***"
    else:
        masked_user = user_part[0] + "***" + user_part[-1]
    return f"{masked_user}@{domain}"


@bp.get("/admin/notifications")
def admin_notifications_page():
    require_admin()
    return send_from_directory(BASE, "admin_notifications.html")


@bp.get("/admin/notifications.js")
def admin_notifications_script():
    require_admin()
    return send_from_directory(BASE, "admin_notifications.js")


@bp.get("/api/admin/notifications/overview")
def admin_notification_overview():
    """Provides high-level delivery metrics, scheduler history, and provider health."""
    require_admin()
    with Session() as db:
        # Aggregated delivery counts
        sent_count = db.scalar(
            select(func.count(EmailNotification.id)).where(EmailNotification.status == "sent")
        ) or 0
        failed_count = db.scalar(
            select(func.count(EmailNotification.id)).where(EmailNotification.status == "failed")
        ) or 0
        pending_count = db.scalar(
            select(func.count(EmailNotification.id)).where(EmailNotification.status == "pending")
        ) or 0
        processing_count = db.scalar(
            select(func.count(EmailNotification.id)).where(EmailNotification.status == "processing")
        ) or 0
        retry_scheduled_count = db.scalar(
            select(func.count(EmailNotification.id)).where(EmailNotification.status == "retry_scheduled")
        ) or 0
        dry_run_count = db.scalar(
            select(func.count(EmailNotification.id)).where(EmailNotification.status == "dry_run")
        ) or 0
        saved_confirmations_count = db.scalar(
            select(func.count(EmailNotification.id)).where(EmailNotification.notification_type == "saved_confirmation")
        ) or 0

        # Duplicate notifications prevented
        prevented = db.scalar(
            select(func.sum(NotificationJobExecution.duplicates_prevented))
        ) or 0

        # Registered user audit
        audit = audit_registered_students(db)

        # Last job execution
        last_job = db.scalar(
            select(NotificationJobExecution).order_by(desc(NotificationJobExecution.created_at)).limit(1)
        )
        last_job_dict = None
        if last_job:
            last_job_dict = {
                "id": last_job.id,
                "job_type": last_job.job_type,
                "mode": last_job.mode,
                "scanned_profiles": last_job.scanned_profiles,
                "generated_emails": last_job.generated_emails,
                "sent_emails": last_job.sent_emails,
                "failed_emails": last_job.failed_emails,
                "duplicates_prevented": last_job.duplicates_prevented,
                "duration_seconds": last_job.duration_seconds,
                "created_at": last_job.created_at.isoformat() if last_job.created_at else None,
            }

        # Upcoming deadlines count in next 30 days
        today = today_kolkata()
        limit_date = today + timedelta(days=30)
        active_scholarships = db.scalars(
            select(Scholarship).where(Scholarship.active == 1, Scholarship.deleted_at.is_(None))
        ).all()
        upcoming_count = 0
        from ..eligibility import parse_date
        for s in active_scholarships:
            d = parse_date((s.data or {}).get("deadline"))
            if d and today <= d <= limit_date:
                upcoming_count += 1

        # Check email provider connectivity (sanitizing secrets)
        provider = get_email_provider()
        conn_status = provider.check_connection()
        # Ensure password is never exposed
        clean_conn = {k: v for k, v in conn_status.items() if "password" not in k.lower()}

        return jsonify({
            "metrics": {
                "total_registered_users": audit.get("total_registered_users", 0),
                "total_registered_students": audit.get("total_registered_students", 0),
                "users_with_valid_emails": audit.get("users_with_valid_emails", 0),
                "users_with_verified_emails": audit.get("users_with_verified_emails", 0),
                "users_enabled_notifications": audit.get("users_enabled_notifications", 0),
                "users_opted_out": audit.get("users_opted_out", 0),
                "sent": sent_count,
                "smtp_accepted": sent_count,
                "failed": failed_count,
                "pending": pending_count,
                "processing": processing_count,
                "retry_scheduled": retry_scheduled_count,
                "dry_run": dry_run_count,
                "saved_confirmations": saved_confirmations_count,
                "total_recorded": sent_count + failed_count + pending_count + processing_count + retry_scheduled_count + dry_run_count,
                "duplicates_prevented": int(prevented),
                "upcoming_deadlines_30d": upcoming_count,
            },
            "mail_enabled": is_mail_enabled(),
            "categories": get_global_notification_settings(),
            "provider_status": clean_conn,
            "last_job": last_job_dict,
        })


@bp.post("/api/admin/notifications/toggle")
def admin_notification_toggle():
    """Toggles live email sending mode (MAIL_ENABLED) at runtime."""
    require_admin()
    body = request.get_json(force=True) or {}
    enabled = body.get("enabled")
    if not isinstance(enabled, bool):
        return jsonify({"error": "enabled must be boolean"}), 400

    os.environ["MAIL_ENABLED"] = "true" if enabled else "false"
    with Session() as db:
        log_admin_action(db, "toggle_live_sending", {"mail_enabled": enabled})

    return jsonify({
        "mail_enabled": is_mail_enabled(),
        "message": f"Email sending {'enabled' if enabled else 'disabled'}. Dry-run protections active when disabled.",
    })


@bp.post("/api/admin/notifications/diagnostic")
def admin_notification_diagnostic():
    """Executes safe SMTP connection diagnostic without exposing credentials."""
    require_admin()
    provider = get_email_provider()
    status = provider.check_connection()
    clean_status = {k: v for k, v in status.items() if "password" not in k.lower()}

    with Session() as db:
        log_admin_action(db, "run_diagnostic", {"available": clean_status.get("available")})

    return jsonify({
        "diagnostic": clean_status,
        "mail_enabled": is_mail_enabled(),
        "host": clean_status.get("host"),
        "port": clean_status.get("port"),
        "message": clean_status.get("message"),
        "smtp_acceptance_note": "SMTP acceptance confirms handoff to mail transfer agent. Final inbox receipt depends on recipient provider security policies.",
    })


@bp.post("/api/admin/notifications/send-admin-test")
def admin_notification_send_test():
    """Sends a real test email strictly to the authenticated administrator's registered DB email."""
    require_admin()
    admin_email = getattr(current_user, "email", None)
    if not admin_email or "@" not in admin_email:
        return jsonify({"error": "Administrator account has no registered email in database"}), 400

    with Session() as db:
        user = db.get(User, current_user.id)
        if not user or user.email != admin_email:
            return jsonify({"error": "User authentication verification failed"}), 403

        # Sample verified scholarship
        scholarship = db.scalars(
            select(Scholarship).where(Scholarship.active == 1, Scholarship.record_status == "verified")
        ).first()
        s_name = scholarship.name if scholarship else "ScholarPath Verified Opportunity"
        s_prov = scholarship.provider if scholarship else "Department of Higher Education"

        from ..email_templates import render_saved_scholarship_confirmation
        base_url = (os.getenv("APP_BASE_URL") or "http://127.0.0.1:5001").rstrip("/")
        s_dict = as_dict(scholarship) if scholarship else {"name": s_name, "provider": s_prov, "award_amount": "₹50,000"}

        subject, html_body, text_body = render_saved_scholarship_confirmation(
            student_name="Administrator Test",
            scholarship=s_dict,
            unsubscribe_url=f"{base_url}/unsubscribe?token=admin_test",
            tracking_url=f"{base_url}/#tracking",
            details_url=f"{base_url}/scholarships/{scholarship.id if scholarship else 1}",
            official_url="https://scholarships.gov.in",
            saved_url=f"{base_url}/#saved",
        )

        test_dedup = f"admin_test:{current_user.id}:{int(datetime.now(timezone.utc).timestamp())}"
        email_notif = EmailNotification(
            profile_id=current_user.id,
            scholarship_id=scholarship.id if scholarship else None,
            recipient_email=admin_email,
            notification_type="admin_test",
            dedup_key=test_dedup,
            subject=f"[ADMIN TEST] {subject}",
            html_body=html_body,
            text_body=text_body,
            status="pending",
            metadata_={"test_by": current_user.id, "sent_at": datetime.now(timezone.utc).isoformat()},
        )
        db.add(email_notif)
        db.commit()

        # Send test email
        res = send_email_notification(email_notif, db, force_live=True)
        log_admin_action(db, "send_admin_test_email", {
            "recipient": mask_email(admin_email),
            "success": res.success,
            "provider": res.provider,
            "error": res.error,
        })

        return jsonify({
            "success": res.success,
            "provider": res.provider,
            "recipient": mask_email(admin_email),
            "message_id": res.message_id,
            "status": email_notif.status,
            "error": res.error,
            "note": "SMTP acceptance confirms handoff. Final delivery depends on mailbox provider.",
        })


@bp.get("/api/admin/notifications/pending-jobs")
def admin_notification_pending_jobs():
    """Lists queued, processing, and retry-scheduled jobs."""
    require_admin()
    with Session() as db:
        jobs = db.scalars(
            select(EmailNotification)
            .where(EmailNotification.status.in_(("pending", "processing", "retry_scheduled")))
            .order_by(EmailNotification.created_at.asc())
            .limit(50)
        ).all()

        results = []
        for j in jobs:
            results.append({
                "id": j.id,
                "type": j.notification_type,
                "status": j.status,
                "recipient": mask_email(j.recipient_email),
                "attempts": j.attempts,
                "next_retry_at": j.next_retry_at.isoformat() if j.next_retry_at else None,
                "locked_at": j.locked_at.isoformat() if j.locked_at else None,
                "created_at": j.created_at.isoformat() if j.created_at else None,
                "last_error": j.last_error,
            })
        return jsonify({"jobs": results, "total": len(results)})


@bp.post("/api/admin/notifications/preview-run")
def admin_notification_preview_run():
    """Executes a safe dry-run preview of pending deadline reminders without sending emails."""
    require_admin()
    with Session() as db:
        result = scan_and_generate_deadline_reminders(db, dry_run=True, force_send=False)
        log_admin_action(db, "preview_deadline_run", {"scanned": result.get("scanned_profiles")})
        return jsonify(result)


@bp.post("/api/admin/notifications/retry-failed")
def admin_notification_retry_failed():
    """Retries eligible failed notifications (attempts < 5)."""
    require_admin()
    with Session() as db:
        failed_records = db.scalars(
            select(EmailNotification).where(
                EmailNotification.status == "failed",
                EmailNotification.attempts < 5
            ).limit(25)
        ).all()

        retried = 0
        succeeded = 0
        newly_failed = 0

        for notif in failed_records:
            retried += 1
            res = send_email_notification(notif, db, force_live=False)
            if res.success:
                succeeded += 1
            else:
                newly_failed += 1

        log_admin_action(db, "retry_failed_notifications", {
            "retried": retried,
            "succeeded": succeeded,
            "failed": newly_failed,
        })

        return jsonify({
            "retried": retried,
            "succeeded": succeeded,
            "failed": newly_failed,
            "message": f"Retried {retried} failed notifications ({succeeded} succeeded, {newly_failed} failed).",
        })


@bp.get("/api/admin/notifications/logs")
def admin_notification_logs():
    """Returns recent delivery logs with privacy-protected recipient masking."""
    require_admin()
    limit = min(request.args.get("limit", 50, type=int), 100)
    with Session() as db:
        logs = db.scalars(
            select(EmailDeliveryLog).order_by(desc(EmailDeliveryLog.created_at)).limit(limit)
        ).all()

        results = []
        for l in logs:
            results.append({
                "id": l.id,
                "notification_id": l.notification_id,
                "recipient": mask_email(l.recipient_email),
                "provider": l.provider,
                "status": l.status,
                "message_id": l.message_id,
                "response_summary": l.response_summary,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            })

        return jsonify({"logs": results, "total": len(results)})


@bp.get("/api/admin/notifications/audits")
def admin_notification_audits():
    """Returns recent administrative notification actions from the audit log."""
    require_admin()
    limit = min(request.args.get("limit", 50, type=int), 100)
    with Session() as db:
        audits = db.scalars(
            select(NotificationAdminAudit).order_by(desc(NotificationAdminAudit.created_at)).limit(limit)
        ).all()
        results = [
            {
                "id": a.id,
                "actor_id": a.actor_id,
                "action": a.action,
                "details": a.details,
                "ip_address": a.ip_address,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in audits
        ]
        return jsonify({"audits": results, "total": len(results)})


@bp.get("/api/admin/notifications/scheduled-preview")
def admin_scheduled_preview():
    """Inspects upcoming scholarship reminders across all students in the next 30 days."""
    require_admin()
    today = today_kolkata()
    from ..eligibility import parse_date
    with Session() as db:
        scholarships = db.scalars(
            select(Scholarship).where(Scholarship.active == 1, Scholarship.deleted_at.is_(None))
        ).all()

        preview_items = []
        for s in scholarships:
            d = parse_date((s.data or {}).get("deadline"))
            if not d or d < today:
                continue
            days_left = (d - today).days
            if days_left > 30:
                continue

            # Count students tracking or saving this scholarship
            saved_count = db.scalar(
                select(func.count(Saved.id)).where(Saved.scholarship_id == s.id)
            ) or 0
            tracking_count = db.scalar(
                select(func.count(Application.id)).where(
                    Application.scholarship_id == s.id,
                    Application.status.notin_(("Rejected", "Withdrawn", "Awarded", "Selected")),
                )
            ) or 0

            # Eligible stages matching standard intervals
            matching_stage = None
            if days_left in (30, 14, 7, 3, 1, 0):
                matching_stage = f"{days_left}_days"

            preview_items.append({
                "id": s.id,
                "name": s.name,
                "provider": s.provider,
                "deadline": d.isoformat(),
                "days_remaining": days_left,
                "active_stage": matching_stage,
                "saved_by_students": saved_count,
                "tracked_applications": tracking_count,
            })

        preview_items.sort(key=lambda x: x["days_remaining"])
        return jsonify({"upcoming_reminders": preview_items, "today": today.isoformat()})


@bp.get("/api/admin/notifications/eligible-recipients")
def admin_eligible_recipients():
    """Provides a detailed audit and preview of student recipient eligibility across notification categories."""
    require_admin()
    with Session() as db:
        audit = audit_registered_students(db)
        # Protect student privacy by masking emails in admin response
        for item in audit.get("eligible_students", []):
            item["masked_email"] = mask_email(item.get("email"))
            del item["email"]
        for item in audit.get("excluded_students", []):
            item["masked_email"] = mask_email(item.get("email"))
            del item["email"]
        return jsonify(audit)


@bp.route("/api/admin/notifications/categories", methods=["GET", "POST"])
def admin_notification_categories():
    """Reads or updates master administrator notification category switches."""
    require_admin()
    from ..notification_engine import get_global_notification_settings, update_global_notification_settings
    if request.method == "POST":
        body = request.get_json(force=True) or {}
        settings = update_global_notification_settings(body)
        with Session() as db:
            log_admin_action(db, "update_category_settings", settings)
        return jsonify({"categories": settings, "message": "Global notification category switches updated."})
    return jsonify({"categories": get_global_notification_settings()})
