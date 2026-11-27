from __future__ import annotations
from ..config import STATUSES
from datetime import date
from datetime import datetime
from flask import jsonify
import os
from flask import request
from sqlalchemy import select
from datetime import timezone
from ..models import (
    Application,
    Notification,
    Profile,
    ReminderSetting,
    Saved,
    Scholarship,
)
from ..database import Session
from ..eligibility import clean_profile
from ..records import as_dict
from ..profiles import (
    current_profile,
    default_reminder_days,
    generate_deadline_notifications,
    get_profile_id,
)
from .blueprint import bp
from ..access import catalogue_visible
from ..catalogue_policy import catalogue_stats


@bp.get("/api/dashboard")
def dashboard():
    """Authenticated home counters derived from the same verified catalogue."""
    pid = get_profile_id()
    with Session() as db:
        rows = db.scalars(select(Scholarship)).all()
        stats = catalogue_stats(rows)
        stats["saved"] = len(db.scalars(select(Saved).where(Saved.profile_id == pid)).all())
        stats["admin_review"] = {
            "stored_total": sum(row.deleted_at is None for row in rows),
            "deleted_retained_for_audit": sum(row.deleted_at is not None for row in rows),
        }
        return jsonify(stats)


def private_catalogue_item(db,scholarship_id):
    row=db.get(Scholarship,scholarship_id)
    if row and catalogue_visible(row):return {**as_dict(row),'available':True}
    # Keep the owner's association/history without publishing withdrawn/demo content.
    return {'id':scholarship_id,'available':False,'name':'Scholarship unavailable for public viewing',
            'availability_reason':'This saved/tracked record is no longer independently verified for publication. Your private history is retained.'}


@bp.post("/api/profile")
def save_profile():
    try:
        data = clean_profile(request.get_json(force=True))
    except (ValueError, TypeError) as e:
        return jsonify({"error": str(e)}), 400
    pid = get_profile_id()
    with Session() as db:
        row = db.get(Profile, pid) or Profile(id=pid)
        row.data = data
        row.updated_at = datetime.now(timezone.utc)
        db.add(row)
        db.commit()
    return jsonify({"profile": data, "profile_id": pid})


@bp.get("/api/profile")
def read_profile():
    with Session() as db:
        return jsonify(current_profile(db, get_profile_id()))


@bp.route("/api/saved", methods=["GET", "POST", "DELETE"])
def saved():
    pid = get_profile_id()
    with Session() as db:
        db.get(Profile, pid) or db.add(Profile(id=pid, data={}))
        if request.method == "POST":
            sid = request.get_json(force=True).get("scholarship_id")
            scholarship = db.get(Scholarship, sid) if sid else None
            if not scholarship or not catalogue_visible(scholarship):
                return jsonify({"error": "Scholarship not found"}), 404
            existing = db.scalar(
                select(Saved).where(
                    Saved.profile_id == pid, Saved.scholarship_id == sid
                )
            )
            is_new_save = False
            if not existing:
                db.add(Saved(profile_id=pid, scholarship_id=sid))
                is_new_save = True
            db.commit()

            if is_new_save:
                from ..notification_engine import send_saved_scholarship_notification
                send_saved_scholarship_notification(db, pid, sid)
        if request.method == "DELETE":
            sid = request.args.get("scholarship_id", type=int)
            row = db.scalar(
                select(Saved).where(
                    Saved.profile_id == pid, Saved.scholarship_id == sid
                )
            )
            if row:
                db.delete(row)
                db.commit()
        ids = [
            x.scholarship_id
            for x in db.scalars(select(Saved).where(Saved.profile_id == pid)).all()
        ]
        return jsonify(
            [private_catalogue_item(db,i) for i in ids]
        )


@bp.route("/api/applications", methods=["GET", "POST"])
def applications():
    pid = get_profile_id()
    with Session() as db:
        db.get(Profile, pid) or db.add(Profile(id=pid, data={}))
        if request.method == "POST":
            body = request.get_json(force=True)
            sid = body.get("scholarship_id")
            st = body.get("status")
            notes = body.get("notes")
            next_action = body.get("next_action")
            if st not in STATUSES:
                return jsonify({"error": "Invalid status"}), 400
            if not db.get(Scholarship, sid) or not catalogue_visible(db.get(Scholarship, sid)):
                return jsonify({"error": "Scholarship not found"}), 404
            row = db.scalar(
                select(Application).where(
                    Application.profile_id == pid, Application.scholarship_id == sid
                )
            )
            prev_status = row.status if row else "Interested"
            is_new = row is None
            if not row:
                row = Application(profile_id=pid, scholarship_id=sid)
            row.status = st
            row.updated_at = datetime.now(timezone.utc)
            db.add(row)
            db.flush()

            from ..models import ApplicationTrackingDetail
            detail = db.scalar(
                select(ApplicationTrackingDetail).where(ApplicationTrackingDetail.application_id == row.id)
            ) or ApplicationTrackingDetail(application_id=row.id)
            if notes is not None:
                detail.notes = str(notes).strip() if notes else None
            if next_action is not None:
                detail.next_action = str(next_action).strip() if next_action else None
            if st.lower() in ("submitted", "application submitted") and not detail.submission_date:
                detail.submission_date = datetime.now(timezone.utc)
            db.add(detail)
            db.commit()

            if not is_new and prev_status != st:
                try:
                    from ..notification_engine import send_application_status_notification
                    send_application_status_notification(
                        db=db,
                        profile_id=pid,
                        scholarship_id=sid,
                        previous_status=prev_status,
                        new_status=st,
                        remarks=detail.notes,
                        next_action=detail.next_action,
                    )
                except Exception as exc:
                    log.warning("Could not dispatch status change email: %s", exc)
        result = []
        from ..models import ApplicationTrackingDetail
        app_rows = db.scalars(select(Application).where(Application.profile_id == pid)).all()
        app_ids = [a.id for a in app_rows]
        details_map = {
            d.application_id: d
            for d in db.scalars(
                select(ApplicationTrackingDetail).where(ApplicationTrackingDetail.application_id.in_(app_ids))
            ).all()
        } if app_ids else {}

        for a in app_rows:
            item = private_catalogue_item(db, a.scholarship_id or a.deleted_scholarship_id)
            d = details_map.get(a.id)
            item.update(
                status=a.status,
                updated_at=a.updated_at.isoformat() if a.updated_at else None,
                scholarship_deleted=a.scholarship_id is None and a.deleted_scholarship_id is not None,
                notes=d.notes if d else None,
                next_action=d.next_action if d else None,
                submission_date=d.submission_date.isoformat() if d and d.submission_date else None,
            )
            result.append(item)
        return jsonify(result)


@bp.get("/api/notifications")
def notifications():
    pid = get_profile_id()
    with Session() as db:
        generate_deadline_notifications(
            db, pid, date.today(), int(os.getenv("REMINDER_DAYS", "7"))
        )
        db.commit()
        return jsonify(
            [
                {
                    "id": n.id,
                    "scholarship_id": n.scholarship_id,
                    "message": n.message,
                    "created_at": n.created_at.isoformat(),
                }
                for n in db.scalars(
                    select(Notification)
                    .where(Notification.profile_id == pid)
                    .order_by(Notification.created_at.desc())
                ).all()
            ]
        )


@bp.route("/api/reminder-settings", methods=["GET", "POST"])
def reminder_settings():
    pid = get_profile_id()
    with Session() as db:
        row = db.get(ReminderSetting, pid)
        if request.method == "POST":
            body = request.get_json(force=True) or {}
            days = body.get("reminder_days")
            enabled = body.get("in_app_enabled", True)
            if (
                not isinstance(days, list)
                or not days
                or len(days) > 8
                or any(
                    not isinstance(x, int) or isinstance(x, bool) or x < 0 or x > 60
                    for x in days
                )
            ):
                return jsonify(
                    {
                        "error": "reminder_days must contain 1–8 whole numbers from 0 to 60"
                    }
                ), 400
            if not isinstance(enabled, bool):
                return jsonify({"error": "in_app_enabled must be boolean"}), 400
            row = row or ReminderSetting(profile_id=pid)
            row.reminder_days = sorted(set(days), reverse=True)
            row.in_app_enabled = enabled
            db.add(row)
            db.commit()
        from ..email_service import is_mail_enabled
        from ..notification_engine import get_or_create_preferences, get_recipient_email
        pref = get_or_create_preferences(db, pid)
        if not row:
            row = ReminderSetting(
                profile_id=pid,
                reminder_days=default_reminder_days(),
                in_app_enabled=True,
            )
        mail_on = is_mail_enabled()
        return jsonify(
            {
                "reminder_days": row.reminder_days,
                "in_app_enabled": row.in_app_enabled,
                "email": {
                    "available": mail_on,
                    "reason": "Email delivery active via configured provider." if mail_on else "Email delivery requires configured SMTP credentials.",
                },
            }
        )


@bp.route("/api/notification-settings", methods=["GET", "POST"])
def notification_settings():
    pid = get_profile_id()
    with Session() as db:
        from ..notification_engine import get_or_create_preferences, get_recipient_email
        from ..email_service import is_mail_enabled
        pref = get_or_create_preferences(db, pid)
        if request.method == "POST":
            body = request.get_json(force=True) or {}
            if "email_enabled" in body:
                pref.email_enabled = bool(body["email_enabled"])
            if "saved_scholarships_enabled" in body:
                pref.saved_scholarships_enabled = bool(body["saved_scholarships_enabled"])
            if "deadline_reminders_enabled" in body:
                pref.deadline_reminders_enabled = bool(body["deadline_reminders_enabled"])
            if "status_updates_enabled" in body:
                pref.status_updates_enabled = bool(body["status_updates_enabled"])
            if "new_matches_enabled" in body:
                pref.new_matches_enabled = bool(body["new_matches_enabled"])
            if "preferred_email" in body:
                raw_email = str(body["preferred_email"] or "").strip()
                if raw_email and "@" not in raw_email:
                    return jsonify({"error": "Invalid preferred email format"}), 400
                pref.preferred_email = raw_email or None
            if "reminder_days" in body:
                days = body["reminder_days"]
                if (
                    not isinstance(days, list)
                    or not days
                    or len(days) > 8
                    or any(
                        not isinstance(x, int) or isinstance(x, bool) or x < 0 or x > 60
                        for x in days
                    )
                ):
                    return jsonify({"error": "reminder_days must contain 1–8 whole numbers from 0 to 60"}), 400
                pref.reminder_days = sorted(set(days), reverse=True)
                row = db.get(ReminderSetting, pid) or ReminderSetting(profile_id=pid)
                row.reminder_days = pref.reminder_days
                db.add(row)
            pref.updated_at = datetime.now(timezone.utc)
            db.add(pref)
            db.commit()

        active_email = get_recipient_email(db, pid)
        return jsonify(
            {
                "email_enabled": pref.email_enabled,
                "saved_scholarships_enabled": getattr(pref, "saved_scholarships_enabled", True),
                "deadline_reminders_enabled": pref.deadline_reminders_enabled,
                "status_updates_enabled": pref.status_updates_enabled,
                "new_matches_enabled": pref.new_matches_enabled,
                "reminder_days": pref.reminder_days,
                "preferred_email": pref.preferred_email,
                "registered_login_email": active_email,
                "active_recipient_email": active_email,
                "email_delivery_available": is_mail_enabled(),
            }
        )


@bp.get("/api/unsubscribe")
@bp.get("/unsubscribe")
def unsubscribe():
    token = request.args.get("token", "")
    from ..email_service import verify_unsubscribe_token
    from ..notification_engine import get_or_create_preferences
    payload = verify_unsubscribe_token(token)
    if not payload:
        return "<p>Invalid or expired unsubscribe link. Please log in to manage your preferences.</p>", 400
    pid, category = payload
    with Session() as db:
        pref = get_or_create_preferences(db, pid)
        if category == "saved_scholarships":
            pref.saved_scholarships_enabled = False
        elif category == "deadline_reminders":
            pref.deadline_reminders_enabled = False
        elif category == "status_updates":
            pref.status_updates_enabled = False
        elif category == "new_matches":
            pref.new_matches_enabled = False
        else:
            pref.email_enabled = False
        pref.updated_at = datetime.now(timezone.utc)
        db.add(pref)
        db.commit()
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Unsubscribe Confirmation | ScholarPath</title><link rel='stylesheet' href='/style.css'></head><body style='padding:50px 20px;text-align:center;font-family:sans-serif;'><main style='max-width:540px;margin:0 auto;background:#fff;padding:30px;border-radius:12px;border:1px solid #dbe5dc;'><h1 style='color:#134e40;font-size:24px;'>Notification Preferences Updated</h1><p style='color:#3a4e42;'>You have successfully unsubscribed from <strong>{category.replace('_', ' ')}</strong> emails.</p><p><a href='/#tracking' class='button button-outline'>Return to ScholarPath</a></p></main></body></html>"""
