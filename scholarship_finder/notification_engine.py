"""Core scheduling, deadline evaluation, deduplication, and notification dispatch engine."""

from __future__ import annotations
from datetime import date, datetime, timezone
import json
import logging
import os
import re
import time
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select, and_, or_

from .access import catalogue_visible
from .config import BASE, DB_PATH
from .database import Session
from .eligibility import parse_date
from .eligibility_rules import evaluate
from .email_service import (
    dispatch_queued_notifications_async,
    generate_unsubscribe_token,
    get_app_base_url,
    is_mail_enabled,
    process_notification_queue,
    send_email_notification,
)
from .email_templates import (
    render_deadline_change,
    render_deadline_reminder,
    render_new_match,
    render_registration_confirmation,
    render_saved_scholarship_confirmation,
    render_security_alert,
    render_status_update,
    render_submission_confirm,
)
from .models import (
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
from .records import as_dict

log = logging.getLogger("scholarpath.notifications")
KOLKATA_TZ = ZoneInfo("Asia/Kolkata")

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
TEST_DOMAINS = (".test", ".example", "example.com", ".invalid", ".local")
GLOBAL_SETTINGS_PATH = BASE / "instance" / "notification_global_settings.json"


def is_valid_recipient_email(email: str | None) -> bool:
    """Validates email format and excludes unverified synthetic test domains in production."""
    if not email:
        return False
    clean = email.strip().lower()
    if not EMAIL_REGEX.match(clean):
        return False
    if not os.getenv("PYTEST_CURRENT_TEST") and any(clean.endswith(d) for d in TEST_DOMAINS):
        return False
    return True


def get_global_notification_settings() -> dict[str, bool]:
    """Retrieves administrator master notification category toggles."""
    settings = {
        "global_mail_enabled": is_mail_enabled(),
        "saved_scholarships": True,
        "deadline_reminders": True,
        "status_updates": True,
        "new_matches": True,
        "deadline_changes": True,
    }
    if GLOBAL_SETTINGS_PATH.exists():
        try:
            with open(GLOBAL_SETTINGS_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
                for k in ("saved_scholarships", "deadline_reminders", "status_updates", "new_matches", "deadline_changes"):
                    if k in saved:
                        settings[k] = bool(saved[k])
        except Exception:
            pass
    settings["global_mail_enabled"] = is_mail_enabled()
    return settings


def update_global_notification_settings(updates: dict[str, Any]) -> dict[str, bool]:
    """Updates administrator master notification category toggles."""
    current = get_global_notification_settings()
    GLOBAL_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    for k in ("saved_scholarships", "deadline_reminders", "status_updates", "new_matches", "deadline_changes"):
        if k in updates:
            current[k] = bool(updates[k])
    with open(GLOBAL_SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(current, f, indent=2)
    return current


def now_kolkata() -> datetime:
    return datetime.now(KOLKATA_TZ)


def today_kolkata() -> date:
    return now_kolkata().date()


def get_or_create_preferences(db: Session, profile_id: str) -> NotificationPreference:
    """Fetches or initializes the student's notification settings."""
    pref = db.get(NotificationPreference, profile_id)
    if not pref:
        pref = NotificationPreference(
            profile_id=profile_id,
            email_enabled=True,
            saved_scholarships_enabled=True,
            deadline_reminders_enabled=True,
            status_updates_enabled=True,
            new_matches_enabled=True,
            reminder_days=[30, 14, 7, 3, 1, 0],
            preferred_email=None,
        )
        db.add(pref)
        db.commit()
    return pref


def get_recipient_email(db: Session, profile_id: str) -> str | None:
    """
    Returns the authenticated user's registered login email address from the database.
    Never accepts arbitrary or untrusted frontend-supplied overrides.
    """
    profile = db.get(Profile, profile_id)
    if profile and profile.user_id:
        user = db.get(User, profile.user_id)
        if user and user.email and str(user.email).strip():
            return str(user.email).strip()
    return None


def get_student_name(db: Session, profile_id: str) -> str:
    """Retrieves student display name from profile data or fallback."""
    profile = db.get(Profile, profile_id)
    if profile and isinstance(profile.data, dict):
        name = profile.data.get("full_name") or profile.data.get("name")
        if name and str(name).strip():
            return str(name).strip()
    if profile and profile.user_id:
        user = db.get(User, profile.user_id)
        if user and user.email:
            return user.email.split("@")[0].replace(".", " ").title()
    return "Student"


def scan_and_generate_deadline_reminders(
    db: Session,
    target_date: date | None = None,
    dry_run: bool = False,
    force_send: bool = False,
) -> dict[str, Any]:
    """
    Main deadline reminder evaluation job.
    Scans tracked and saved scholarships for all students, verifies active catalogue state,
    evaluates remaining days in Asia/Kolkata, prevents duplicate notifications per stage/version,
    and dispatches or logs reminders.
    """
    start_time = time.time()
    today = target_date or today_kolkata()
    base_url = get_app_base_url()

    scanned_profiles = 0
    generated_emails = 0
    sent_emails = 0
    failed_emails = 0
    duplicates_prevented = 0
    details_summary: list[dict[str, Any]] = []

    # Iterate over all students with registered accounts
    profiles = db.scalars(select(Profile).where(Profile.user_id.is_not(None))).all()

    for prof in profiles:
        scanned_profiles += 1
        pref = get_or_create_preferences(db, prof.id)
        if not pref.email_enabled or not pref.deadline_reminders_enabled:
            continue

        recipient_email = get_recipient_email(db, prof.id)
        if not recipient_email or "@" not in recipient_email:
            continue

        student_name = get_student_name(db, prof.id)

        # Collect followed scholarship IDs: saved + tracked applications
        saved_sids = {
            r.scholarship_id
            for r in db.scalars(select(Saved).where(Saved.profile_id == prof.id)).all()
        }

        tracked_apps = {
            r.scholarship_id: r
            for r in db.scalars(
                select(Application).where(
                    Application.profile_id == prof.id,
                    Application.scholarship_id.is_not(None),
                    Application.status.notin_(("Rejected", "Withdrawn", "Awarded", "Selected")),
                )
            ).all()
        }

        all_followed_sids = saved_sids | set(tracked_apps.keys())

        for sid in all_followed_sids:
            scholarship = db.get(Scholarship, sid)
            if not scholarship:
                continue

            # Must be active, verified, not soft-deleted
            if not scholarship.active or scholarship.record_status != "verified" or scholarship.deleted_at is not None:
                continue

            s_dict = as_dict(scholarship)
            raw_deadline = (s_dict.get("deadline") or (scholarship.data or {}).get("deadline"))
            deadline_date = parse_date(raw_deadline)
            if not deadline_date:
                continue

            remaining_days = (deadline_date - today).days

            # Ignore passed deadlines
            if remaining_days < 0:
                continue

            # Check if remaining_days matches student's configured intervals
            allowed_days = pref.reminder_days or [30, 14, 7, 3, 1, 0]
            if remaining_days not in allowed_days:
                continue

            reminder_stage = f"{remaining_days}_days"
            deadline_version = deadline_date.isoformat()
            dedup_key = f"reminder:{prof.id}:{sid}:{reminder_stage}:{deadline_version}"

            # Check duplicate prevention
            existing = db.scalar(
                select(EmailNotification).where(EmailNotification.dedup_key == dedup_key)
            )
            if existing:
                duplicates_prevented += 1
                continue

            # Prepare links
            unsub_token = generate_unsubscribe_token(prof.id, "deadline_reminders")
            unsubscribe_url = f"{base_url}/unsubscribe?token={unsub_token}"
            tracking_url = f"{base_url}/#tracking"

            app_row = tracked_apps.get(sid)
            app_dict = {"status": app_row.status if app_row else "Saved / Shortlisted"}

            subject, html_body, text_body = render_deadline_reminder(
                student_name=student_name,
                scholarship=s_dict,
                remaining_days=remaining_days,
                reminder_stage=reminder_stage,
                application=app_dict,
                unsubscribe_url=unsubscribe_url,
                tracking_url=tracking_url,
            )

            email_notif = EmailNotification(
                profile_id=prof.id,
                scholarship_id=sid,
                recipient_email=recipient_email,
                notification_type="deadline_reminder",
                reminder_stage=reminder_stage,
                deadline_version=deadline_version,
                dedup_key=dedup_key,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                status="pending" if not dry_run else "dry_run",
                metadata_={
                    "remaining_days": remaining_days,
                    "target_date": today.isoformat(),
                    "scholarship_name": scholarship.name,
                },
            )
            db.add(email_notif)
            db.flush()
            generated_emails += 1

            if dry_run:
                details_summary.append({
                    "action": "preview",
                    "recipient": recipient_email,
                    "scholarship": scholarship.name,
                    "stage": reminder_stage,
                    "remaining_days": remaining_days,
                })
            else:
                res = send_email_notification(email_notif, db, force_live=force_send)
                if res.success:
                    sent_emails += 1
                else:
                    failed_emails += 1
                details_summary.append({
                    "action": "sent" if res.success else "failed",
                    "recipient": recipient_email,
                    "scholarship": scholarship.name,
                    "status": email_notif.status,
                    "error": email_notif.last_error,
                })

    duration = round(time.time() - start_time, 3)

    # Record job execution
    job_exec = NotificationJobExecution(
        job_type="deadline_reminders",
        mode="dry_run" if dry_run else "live",
        scanned_profiles=scanned_profiles,
        generated_emails=generated_emails,
        sent_emails=sent_emails,
        failed_emails=failed_emails,
        duplicates_prevented=duplicates_prevented,
        details={"summary": details_summary[:50], "target_date": today.isoformat()},
        duration_seconds=duration,
    )
    db.add(job_exec)
    db.commit()

    return {
        "job_id": job_exec.id,
        "scanned_profiles": scanned_profiles,
        "generated_emails": generated_emails,
        "sent_emails": sent_emails,
        "failed_emails": failed_emails,
        "duplicates_prevented": duplicates_prevented,
        "duration_seconds": duration,
        "dry_run": dry_run,
        "target_date": today.isoformat(),
        "details": details_summary,
    }


def send_application_status_notification(
    db: Session,
    profile_id: str,
    scholarship_id: int,
    previous_status: str,
    new_status: str,
    remarks: str | None = None,
    next_action: str | None = None,
    force_send: bool = False,
    sync: bool = False,
) -> EmailNotification | None:
    """Dispatches an email when an authorized application tracking status change occurs."""
    if previous_status == new_status:
        return None

    pref = get_or_create_preferences(db, profile_id)
    if not pref.email_enabled or not pref.status_updates_enabled:
        return None

    recipient_email = get_recipient_email(db, profile_id)
    if not recipient_email or "@" not in recipient_email:
        return None

    scholarship = db.get(Scholarship, scholarship_id)
    if not scholarship:
        return None

    student_name = get_student_name(db, profile_id)
    s_dict = as_dict(scholarship)

    base_url = get_app_base_url()
    unsub_token = generate_unsubscribe_token(profile_id, "status_updates")
    unsubscribe_url = f"{base_url}/unsubscribe?token={unsub_token}"
    tracking_url = f"{base_url}/#tracking"

    # Handle submitted status confirmation
    if new_status.lower() in ("submitted", "application submitted"):
        subject, html_body, text_body = render_submission_confirm(
            student_name=student_name,
            scholarship=s_dict,
            submission_date=now_kolkata().strftime("%d %B %Y, %I:%M %p"),
            next_action=next_action or "Retain your application acknowledgment receipt and number.",
            unsubscribe_url=unsubscribe_url,
            tracking_url=tracking_url,
        )
        notif_type = "submission_confirm"
    else:
        subject, html_body, text_body = render_status_update(
            student_name=student_name,
            scholarship=s_dict,
            previous_status=previous_status,
            new_status=new_status,
            remarks=remarks,
            next_action=next_action,
            unsubscribe_url=unsubscribe_url,
            tracking_url=tracking_url,
        )
        notif_type = "status_update"

    # Deduplication key within 5-minute window
    window = int(time.time() // 300)
    dedup_key = f"status:{profile_id}:{scholarship_id}:{new_status}:{window}"

    existing = db.scalar(
        select(EmailNotification).where(EmailNotification.dedup_key == dedup_key)
    )
    if existing:
        return existing

    email_notif = EmailNotification(
        profile_id=profile_id,
        scholarship_id=scholarship_id,
        recipient_email=recipient_email,
        notification_type=notif_type,
        reminder_stage=None,
        deadline_version=None,
        dedup_key=dedup_key,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        status="pending",
        metadata_={
            "previous_status": previous_status,
            "new_status": new_status,
            "remarks": remarks,
            "next_action": next_action,
        },
    )
    db.add(email_notif)
    db.commit()

    if sync or os.getenv("PYTEST_CURRENT_TEST"):
        send_email_notification(email_notif, db, force_live=force_send)
    else:
        dispatch_queued_notifications_async(force_live=force_send)
    return email_notif


def audit_registered_students(db: Session) -> dict[str, Any]:
    """Audits all registered student accounts and calculates category-specific eligibility."""
    students = db.scalars(select(User).where(User.role == "student")).all()
    global_settings = get_global_notification_settings()

    eligible_students = []
    excluded_students = []

    categories = {
        "saved_scholarships": 0,
        "deadline_reminders": 0,
        "status_updates": 0,
        "new_matches": 0,
        "deadline_changes": 0,
    }

    for u in students:
        prof = db.scalar(select(Profile).where(Profile.user_id == u.id))
        email = (u.email or "").strip()
        is_active = bool(u.active)
        is_valid = is_valid_recipient_email(email)

        if not prof:
            excluded_students.append({
                "user_id": u.id,
                "email": email,
                "reason": "Missing student profile record",
            })
            continue

        if not is_active:
            excluded_students.append({
                "user_id": u.id,
                "email": email,
                "reason": "Account is marked inactive",
            })
            continue

        if not is_valid:
            excluded_students.append({
                "user_id": u.id,
                "email": email,
                "reason": "Invalid email format or synthetic test domain",
            })
            continue

        pref = get_or_create_preferences(db, prof.id)

        if pref.email_enabled:
            if getattr(pref, "saved_scholarships_enabled", True) and global_settings.get("saved_scholarships", True):
                categories["saved_scholarships"] += 1
            if pref.deadline_reminders_enabled and global_settings.get("deadline_reminders", True):
                categories["deadline_reminders"] += 1
            if pref.status_updates_enabled and global_settings.get("status_updates", True):
                categories["status_updates"] += 1
            if pref.new_matches_enabled and global_settings.get("new_matches", True):
                categories["new_matches"] += 1
            if pref.deadline_reminders_enabled and global_settings.get("deadline_changes", True):
                categories["deadline_changes"] += 1

        eligible_students.append({
            "user_id": u.id,
            "profile_id": prof.id,
            "email": email,
            "email_enabled": pref.email_enabled,
            "saved_scholarships_enabled": getattr(pref, "saved_scholarships_enabled", True),
            "deadline_reminders_enabled": pref.deadline_reminders_enabled,
            "status_updates_enabled": pref.status_updates_enabled,
            "new_matches_enabled": pref.new_matches_enabled,
        })

    all_users = db.scalars(select(User)).all()
    valid_count = sum(1 for u in all_users if is_valid_recipient_email(u.email))
    active_valid_count = sum(1 for u in all_users if u.active and is_valid_recipient_email(u.email))
    enabled_count = sum(1 for s in eligible_students if s["email_enabled"])
    opted_out_count = sum(1 for s in eligible_students if not s["email_enabled"])

    return {
        "total_registered_users": len(all_users),
        "total_registered_students": len(students),
        "users_with_valid_emails": valid_count,
        "users_with_verified_emails": active_valid_count,
        "users_enabled_notifications": enabled_count,
        "users_opted_out": opted_out_count,
        "eligible_students_count": len(eligible_students),
        "excluded_students_count": len(excluded_students),
        "global_mail_enabled": is_mail_enabled(),
        "global_category_settings": global_settings,
        "category_eligibility": categories,
        "eligible_students": eligible_students,
        "excluded_students": excluded_students,
    }


def notify_scholarship_deadline_change(
    db: Session,
    scholarship_id: int,
    previous_deadline: str | None,
    new_deadline: str | None,
    change_reason: str | None = None,
    force_send: bool = False,
) -> dict[str, Any]:
    """
    Notifies students following a scholarship when its application deadline is updated or extended.
    """
    global_settings = get_global_notification_settings()
    if not global_settings.get("deadline_changes", True):
        return {"notified": 0, "reason": "deadline_changes category disabled globally"}

    scholarship = db.get(Scholarship, scholarship_id)
    if not scholarship or not scholarship.active or scholarship.record_status != "verified" or scholarship.deleted_at is not None:
        return {"error": "Scholarship not active or verified", "notified": 0}

    saved_pids = set(db.scalars(select(Saved.profile_id).where(Saved.scholarship_id == scholarship_id)).all())
    tracked_pids = set(
        db.scalars(
            select(Application.profile_id).where(
                Application.scholarship_id == scholarship_id,
                Application.status.notin_(("Rejected", "Withdrawn")),
            )
        ).all()
    )
    all_pids = saved_pids | tracked_pids
    if not all_pids:
        return {"scholarship_id": scholarship_id, "notified": 0, "message": "No students following this scholarship"}

    s_dict = as_dict(scholarship)
    base_url = get_app_base_url()
    today = today_kolkata()
    new_d_parsed = parse_date(new_deadline)
    remaining_days = (new_d_parsed - today).days if new_d_parsed else None

    notified = 0
    dups = 0

    for pid in all_pids:
        pref = get_or_create_preferences(db, pid)
        if not pref.email_enabled or not pref.deadline_reminders_enabled:
            continue

        recipient_email = get_recipient_email(db, pid)
        if not is_valid_recipient_email(recipient_email):
            continue

        dedup_key = f"deadline_change:{pid}:{scholarship_id}:{new_deadline}"
        existing = db.scalar(select(EmailNotification).where(EmailNotification.dedup_key == dedup_key))
        if existing:
            dups += 1
            continue

        student_name = get_student_name(db, pid)
        unsub_token = generate_unsubscribe_token(pid, "deadline_reminders")
        unsubscribe_url = f"{base_url}/unsubscribe?token={unsub_token}"
        tracking_url = f"{base_url}/#tracking"

        subject, html_body, text_body = render_deadline_change(
            student_name=student_name,
            scholarship=s_dict,
            previous_deadline=previous_deadline,
            new_deadline=new_deadline,
            remaining_days=remaining_days,
            change_reason=change_reason,
            unsubscribe_url=unsubscribe_url,
            tracking_url=tracking_url,
            official_url=s_dict.get("application_url") or s_dict.get("source_url") or "",
        )

        email_notif = EmailNotification(
            profile_id=pid,
            scholarship_id=scholarship_id,
            recipient_email=recipient_email,
            notification_type="deadline_change",
            dedup_key=dedup_key,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            status="pending",
            metadata_={
                "previous_deadline": previous_deadline,
                "new_deadline": new_deadline,
                "reason": change_reason,
            },
        )
        db.add(email_notif)
        db.commit()

        send_email_notification(email_notif, db, force_live=force_send)
        notified += 1

    return {
        "scholarship_id": scholarship_id,
        "notified": notified,
        "duplicates_prevented": dups,
    }


def scan_and_notify_new_matches(
    db: Session,
    scholarship_id: int,
    dry_run: bool = False,
    force_send: bool = False,
    sync: bool = False,
) -> dict[str, Any]:
    """
    Checks if a newly verified, active scholarship matches students opted into match alerts.
    Only notifies if eligibility status is confirmed 'eligible' (never 'needs_verification').
    """
    scholarship = db.get(Scholarship, scholarship_id)
    if not scholarship or not scholarship.active or scholarship.record_status != "verified" or scholarship.deleted_at is not None:
        return {"error": "Scholarship is not active, verified, or published", "notified": 0}

    s_dict = as_dict(scholarship)
    raw_deadline = (s_dict.get("deadline") or (scholarship.data or {}).get("deadline"))
    d_parsed = parse_date(raw_deadline)
    if d_parsed and d_parsed < today_kolkata():
        return {"error": "Scholarship is expired", "notified": 0, "notified_students": 0, "matched_students": 0, "duplicates_prevented": 0}
    base_url = get_app_base_url()
    profiles = db.scalars(select(Profile).where(Profile.user_id.is_not(None))).all()

    matched_count = 0
    notified_count = 0
    duplicates_prevented = 0

    for prof in profiles:
        pref = get_or_create_preferences(db, prof.id)
        if not pref.email_enabled or not pref.new_matches_enabled:
            continue

        recipient_email = get_recipient_email(db, prof.id)
        if not recipient_email or "@" not in recipient_email:
            continue

        # Evaluate eligibility against student's verified profile data
        eval_result = evaluate(prof.data, s_dict)
        if eval_result.get("status") != "eligible":
            # Strict safety: never notify on needs_verification or ineligible
            continue

        matched_count += 1
        dedup_key = f"new_match:{prof.id}:{scholarship_id}"
        existing = db.scalar(
            select(EmailNotification).where(EmailNotification.dedup_key == dedup_key)
        )
        if existing:
            duplicates_prevented += 1
            continue

        student_name = get_student_name(db, prof.id)
        match_reasons = eval_result.get("passed", [])[:4]

        unsub_token = generate_unsubscribe_token(prof.id, "new_matches")
        unsubscribe_url = f"{base_url}/unsubscribe?token={unsub_token}"
        tracking_url = f"{base_url}/#explore"

        subject, html_body, text_body = render_new_match(
            student_name=student_name,
            scholarship=s_dict,
            match_reasons=match_reasons,
            unsubscribe_url=unsubscribe_url,
            tracking_url=tracking_url,
        )

        email_notif = EmailNotification(
            profile_id=prof.id,
            scholarship_id=scholarship_id,
            recipient_email=recipient_email,
            notification_type="new_match",
            dedup_key=dedup_key,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            status="pending" if not dry_run else "dry_run",
            metadata_={"match_reasons": match_reasons},
        )
        db.add(email_notif)
        db.flush()
        notified_count += 1

        if not dry_run:
            if sync or os.getenv("PYTEST_CURRENT_TEST"):
                send_email_notification(email_notif, db, force_live=force_send)
            else:
                dispatch_queued_notifications_async(force_live=force_send)

    db.commit()
    return {
        "scholarship_id": scholarship_id,
        "matched_students": matched_count,
        "notified_students": notified_count,
        "duplicates_prevented": duplicates_prevented,
        "dry_run": dry_run,
    }


def send_saved_scholarship_notification(
    db: Session,
    profile_id: str,
    scholarship_id: int,
    force_send: bool = False,
    sync: bool = False,
) -> EmailNotification | None:
    """
    Sends an automated confirmation email when a student saves a scholarship.
    Recipient MUST be the authenticated user's registered login email from the database.
    """
    global_settings = get_global_notification_settings()
    if not global_settings.get("saved_scholarships", True):
        return None

    pref = get_or_create_preferences(db, profile_id)
    if not pref.email_enabled or not getattr(pref, "saved_scholarships_enabled", True):
        return None

    recipient_email = get_recipient_email(db, profile_id)
    if not is_valid_recipient_email(recipient_email):
        return None

    scholarship = db.get(Scholarship, scholarship_id)
    if not scholarship or not catalogue_visible(scholarship):
        return None

    # Deduplication: one confirmation email per student per scholarship save
    dedup_key = f"saved:{profile_id}:{scholarship_id}"
    existing = db.scalar(
        select(EmailNotification).where(EmailNotification.dedup_key == dedup_key)
    )
    if existing:
        return existing

    student_name = get_student_name(db, profile_id)
    s_dict = as_dict(scholarship)
    base_url = get_app_base_url()

    unsub_token = generate_unsubscribe_token(profile_id, "saved_scholarships")
    unsubscribe_url = f"{base_url}/unsubscribe?token={unsub_token}"
    tracking_url = f"{base_url}/#tracking"
    details_url = f"{base_url}/scholarships/{scholarship_id}"
    official_url = s_dict.get("application_url") or s_dict.get("source_url") or ""
    saved_url = f"{base_url}/#saved"

    subject, html_body, text_body = render_saved_scholarship_confirmation(
        student_name=student_name,
        scholarship=s_dict,
        unsubscribe_url=unsubscribe_url,
        tracking_url=tracking_url,
        details_url=details_url,
        official_url=official_url,
        saved_url=saved_url,
    )

    email_notif = EmailNotification(
        profile_id=profile_id,
        scholarship_id=scholarship_id,
        recipient_email=recipient_email,
        notification_type="saved_confirmation",
        dedup_key=dedup_key,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        status="pending",
        metadata_={
            "scholarship_name": scholarship.name,
            "provider": scholarship.provider,
            "action": "saved_scholarship",
            "saved_at": now_kolkata().isoformat(),
        },
    )
    db.add(email_notif)
    db.commit()

    if sync or os.getenv("PYTEST_CURRENT_TEST"):
        send_email_notification(email_notif, db, force_live=force_send)
    else:
        dispatch_queued_notifications_async(force_live=force_send)
    return email_notif


def send_registration_confirmation_notification(
    db: Session,
    user_id: str,
    force_send: bool = False,
    sync: bool = False,
) -> EmailNotification | None:
    """
    Sends an automated registration confirmation email to a newly registered user.
    Uses the user's login email stored in the database.
    Never exposes passwords or authentication secrets.
    """
    user = db.get(User, user_id)
    if not user or not user.email:
        return None

    recipient_email = str(user.email).strip()
    if not is_valid_recipient_email(recipient_email):
        return None

    profile = db.scalar(select(Profile).where(Profile.user_id == user_id))
    profile_id = profile.id if profile else user_id

    # Deduplication key: one confirmation per user registration
    dedup_key = f"registration:{user_id}"
    existing = db.scalar(
        select(EmailNotification).where(EmailNotification.dedup_key == dedup_key)
    )
    if existing:
        return existing

    student_name = get_student_name(db, profile_id)
    base_url = get_app_base_url()
    login_url = f"{base_url}/auth"
    unsub_token = generate_unsubscribe_token(profile_id, "all")
    preferences_url = f"{base_url}/unsubscribe?token={unsub_token}"
    explore_url = f"{base_url}/#explore"

    subject, html_body, text_body = render_registration_confirmation(
        student_name=student_name,
        registered_email=recipient_email,
        login_url=login_url,
        preferences_url=preferences_url,
        explore_url=explore_url,
    )

    email_notif = EmailNotification(
        profile_id=profile_id,
        scholarship_id=None,
        recipient_email=recipient_email,
        notification_type="registration_confirm",
        dedup_key=dedup_key,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        status="pending",
        metadata_={
            "action": "account_registration",
            "registered_at": now_kolkata().isoformat(),
        },
    )
    db.add(email_notif)
    db.commit()

    if sync or os.getenv("PYTEST_CURRENT_TEST"):
        send_email_notification(email_notif, db, force_live=force_send)
    else:
        dispatch_queued_notifications_async(force_live=force_send)
    return email_notif


def send_security_alert_notification(
    db: Session,
    user_id: str,
    alert_type: str,
    details: dict[str, Any],
    force_send: bool = False,
    sync: bool = False,
) -> EmailNotification | None:
    """Sends an account security alert email to the registered user."""
    user = db.get(User, user_id)
    if not user or not user.email:
        return None

    recipient_email = str(user.email).strip()
    if not is_valid_recipient_email(recipient_email):
        return None

    profile = db.scalar(select(Profile).where(Profile.user_id == user_id))
    profile_id = profile.id if profile else user_id

    # 5-minute dedup window
    window = int(time.time() // 300)
    dedup_key = f"security:{user_id}:{alert_type}:{window}"
    existing = db.scalar(
        select(EmailNotification).where(EmailNotification.dedup_key == dedup_key)
    )
    if existing:
        return existing

    student_name = get_student_name(db, profile_id)
    base_url = get_app_base_url()
    help_url = f"{base_url}/auth"

    subject, html_body, text_body = render_security_alert(
        student_name=student_name,
        alert_type=alert_type,
        details=details,
        help_url=help_url,
    )

    email_notif = EmailNotification(
        profile_id=profile_id,
        scholarship_id=None,
        recipient_email=recipient_email,
        notification_type="security_alert",
        dedup_key=dedup_key,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        status="pending",
        metadata_={"alert_type": alert_type, "details": details},
    )
    db.add(email_notif)
    db.commit()

    if sync or os.getenv("PYTEST_CURRENT_TEST"):
        send_email_notification(email_notif, db, force_live=force_send)
    else:
        dispatch_queued_notifications_async(force_live=force_send)
    return email_notif


