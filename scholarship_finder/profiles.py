from __future__ import annotations
from datetime import date
import os
from sqlalchemy import select
from .models import (
    Application,
    Notification,
    Profile,
    ReminderSetting,
    Saved,
    Scholarship,
)
from .database import Session
from .eligibility import parse_date


def get_profile_id():
    from flask import abort
    from flask_login import current_user

    if not current_user.is_authenticated:
        abort(401)
    with Session() as db:
        pid = db.scalar(select(Profile.id).where(Profile.user_id == current_user.id))
    if pid is None:
        # Fail closed; never fall back to a legacy or client-provided identity.
        abort(403)
    return pid


def current_profile(db, pid):
    row = db.get(Profile, pid)
    return row.data if row else {}


def default_reminder_days():
    try:
        days = [
            int(v.strip())
            for v in os.getenv("REMINDER_DAYS", "7,1").split(",")
            if v.strip()
        ]
    except ValueError:
        days = [7, 1]
    return sorted({d for d in days if 0 <= d <= 60}, reverse=True) or [7, 1]


def generate_deadline_notifications(db, pid, today, days_before=None):
    settings = db.get(ReminderSetting, pid)
    offsets = (
        settings.reminder_days
        if settings
        else ([days_before] if days_before is not None else default_reminder_days())
    )
    if settings and not settings.in_app_enabled:
        return 0
    followed = {
        r.scholarship_id
        for r in db.scalars(select(Saved).where(Saved.profile_id == pid)).all()
    }
    followed |= {
        r.scholarship_id
        for r in db.scalars(
            select(Application).where(
                Application.profile_id == pid,
                Application.status.notin_(("Rejected", "Awarded", "Withdrawn")),
            )
        ).all()
    }
    created = 0
    for sid in followed:
        s = db.get(Scholarship, sid)
        if not s:
            continue
        deadline = parse_date((s.data or {}).get("deadline"))
        left = (deadline - today).days if deadline else -1
        if deadline and any(0 <= left <= offset for offset in offsets):
            text = f"Deadline for {s.name} is {deadline.isoformat()}"
            exists = db.scalar(
                select(Notification).where(
                    Notification.profile_id == pid,
                    Notification.scholarship_id == s.id,
                    Notification.message == text,
                )
            )
            if not exists:
                db.add(Notification(profile_id=pid, scholarship_id=s.id, message=text))
                created += 1
    db.flush()
    return created


def scheduled_deadline_notifications():
    with Session() as db:
        for profile in db.scalars(
            select(Profile).where(Profile.user_id.is_not(None))
        ).all():
            generate_deadline_notifications(
                db, profile.id, date.today(), int(os.getenv("REMINDER_DAYS", "7"))
            )
        db.commit()
