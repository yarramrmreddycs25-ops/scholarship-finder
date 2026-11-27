"""Optional reminder and offline link-review expiry scheduler."""

from apscheduler.schedulers.background import BackgroundScheduler
from .profiles import scheduled_deadline_notifications


def start_scheduler(app):
    if "scheduler" in app.extensions:
        return app.extensions["scheduler"]
    scheduler = BackgroundScheduler(daemon=True)
    scheduler.add_job(
        scheduled_deadline_notifications,
        "interval",
        hours=24,
        id="deadline_notifications",
    )
    from .link_check import scheduled_link_review
    scheduler.add_job(scheduled_link_review,'interval',hours=1,id='official_link_review_expiry')
    from .expiry import scheduled_expiry_check
    from apscheduler.triggers.cron import CronTrigger
    scheduler.add_job(
        scheduled_expiry_check,
        CronTrigger(hour=2, minute=0, timezone="Asia/Kolkata"),
        id="automated_scholarship_expiry",
        replace_existing=True,
    )
    from .notification_engine import scan_and_generate_deadline_reminders
    from .database import Session
    def daily_email_job():
        with Session() as db:
            scan_and_generate_deadline_reminders(db=db, dry_run=False)

    scheduler.add_job(
        daily_email_job,
        CronTrigger(hour=9, minute=0, timezone="Asia/Kolkata"),
        id="daily_email_reminders",
        replace_existing=True,
    )
    scheduler.start()
    app.extensions["scheduler"] = scheduler
    return scheduler
