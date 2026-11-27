"""Automated Scholarship Deadline Expiry Management Service.

Evaluates scholarships daily at 02:00 Asia/Kolkata.
Expired active scholarships are permanently deleted via safe transactional deletion,
detaching student application history, cleaning saved/notification records,
and preserving minimal non-reversible deletion audit records.
Dry-run mode is enabled by default to prevent accidental data loss.
Live auto-deletion requires explicit administrator authorization.
"""

from datetime import date, datetime, timezone
import json
import logging
import os
from pathlib import Path
from zoneinfo import ZoneInfo
from sqlalchemy import func, select, text
try:
    import fcntl
except ImportError:
    fcntl = None

from .config import BASE
from .database import Session
from .managed_catalogue import permanently_delete_scholarship
from .models import CatalogueManagementAudit, Scholarship
from .records import as_dict

logger = logging.getLogger("scholarship_finder.expiry")

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")
SETTINGS_FILE = BASE / "expiry_settings.json"
LAST_RUN_FILE = BASE / "last_expiry_run.json"
LOCK_FILE = BASE / "scholarships-jobs" / "expiry_worker.lock"

_LAST_RUN = None


def get_last_run():
    """Retrieve the summary of the last expiry run from memory or persistent storage."""
    global _LAST_RUN
    if _LAST_RUN is not None:
        return _LAST_RUN
    if LAST_RUN_FILE.is_file():
        try:
            return json.loads(LAST_RUN_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def is_auto_deletion_enabled():
    """Check whether live automatic deletion of expired scholarships is enabled.
    Defaults to False (dry-run mode) for safety.
    """
    if SETTINGS_FILE.is_file():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            return bool(data.get("auto_deletion_enabled", False))
        except Exception:
            pass
    return False


def set_auto_deletion_enabled(enabled, actor_id="admin"):
    """Enable or disable live automatic deletion with an audit entry."""
    payload = {
        "auto_deletion_enabled": bool(enabled),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": str(actor_id),
    }
    SETTINGS_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info("Auto-deletion setting updated: enabled=%s by actor=%s", enabled, actor_id)
    return payload


def parse_deadline(value):
    """Safely parse a deadline string into a date object, or None if rolling/unknown."""
    if not value:
        return None
    val_str = str(value).strip()
    if not val_str or val_str.lower() in ("none", "null", "open", "rolling", "ongoing"):
        return None
    # If full ISO datetime string
    if "T" in val_str:
        val_str = val_str.split("T")[0]
    try:
        return date.fromisoformat(val_str)
    except (ValueError, TypeError):
        return None


def get_expiry_stats():
    """Retrieve comprehensive statistics on catalogue status and deadline expiry."""
    today_kolkata = datetime.now(KOLKATA_TZ).date()

    with Session() as db:
        rows = db.scalars(select(Scholarship)).all()
        total_count = len(rows)
        active_count = sum(1 for r in rows if r.active)
        verified_active = sum(1 for r in rows if r.active and r.record_status == "verified")
        needs_review_count = sum(1 for r in rows if r.record_status == "needs_review")
        rejected_count = sum(1 for r in rows if r.record_status == "rejected")

        expired_detected = 0
        unknown_or_rolling = 0

        for r in rows:
            if not r.active:
                continue
            d = parse_deadline(r.deadline)
            if d is None:
                unknown_or_rolling += 1
            elif d < today_kolkata:
                expired_detected += 1

        # Query minimal permanent deletion audit count
        perm_deleted_count = db.scalar(
            select(func.count(CatalogueManagementAudit.id)).where(
                CatalogueManagementAudit.operation == "permanent_delete"
            )
        ) or 0

    from flask import current_app
    scheduler_info = {
        "registered": False,
        "cron": "0 2 * * *",
        "timezone": "Asia/Kolkata",
        "next_run": None,
    }
    try:
        scheduler = current_app.extensions.get("scheduler") if current_app else None
        if scheduler:
            job = scheduler.get_job("automated_scholarship_expiry")
            if job:
                scheduler_info["registered"] = True
                if job.next_run_time:
                    scheduler_info["next_run"] = job.next_run_time.isoformat()
    except Exception:
        pass

    return {
        "today_kolkata": today_kolkata.isoformat(),
        "total_scholarships": total_count,
        "active_scholarships": active_count,
        "verified_active": verified_active,
        "needs_review": needs_review_count,
        "rejected": rejected_count,
        "expired_detected": expired_detected,
        "unknown_or_rolling_deadlines": unknown_or_rolling,
        "permanently_deleted_count": perm_deleted_count,
        "auto_deletion_enabled": is_auto_deletion_enabled(),
        "scheduler": scheduler_info,
        "last_run": get_last_run(),
    }


def check_and_purge_expired_scholarships(dry_run=True, actor_id="automated_expiry_service"):
    """Evaluate active scholarships against today's date in Asia/Kolkata.

    If dry_run=True: returns list of expired scholarships without modifying database.
    If dry_run=False: permanently deletes expired scholarships using permanently_delete_scholarship.
    Concurrency safe: acquires exclusive process lock so only one worker purges at a time.
    """
    global _LAST_RUN
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    lock_fd = None
    if fcntl:
        try:
            lock_fd = os.open(LOCK_FILE, os.O_CREAT | os.O_RDWR, 0o600)
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, OSError):
            logger.warning("Another expiry worker is currently executing. Skipping duplicate run.")
            if lock_fd is not None:
                try: os.close(lock_fd)
                except Exception: pass
            return {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "status": "skipped",
                "reason": "concurrent_worker_active",
                "evaluated": 0,
                "expired_count": 0,
                "deleted_count": 0,
                "items": [],
            }

    try:
        today_kolkata = datetime.now(KOLKATA_TZ).date()
        evaluated = 0
        expired_candidates = []

        with Session() as db:
            # Only evaluate active scholarships
            active_rows = db.scalars(select(Scholarship).where(Scholarship.active == True)).all()
            evaluated = len(active_rows)

            for row in active_rows:
                d = parse_deadline(row.deadline)
                # Never purge scholarships with rolling or unknown deadlines
                if d is None:
                    continue
                if d < today_kolkata:
                    days_expired = (today_kolkata - d).days
                    expired_candidates.append({
                        "id": row.id,
                        "name": row.name,
                        "provider": row.provider,
                        "deadline": d.isoformat(),
                        "days_expired": days_expired,
                    })

        result_items = []
        deleted_count = 0

        if dry_run:
            logger.info(
                "Expiry dry-run: evaluated %d active scholarships, found %d expired (no changes made).",
                evaluated,
                len(expired_candidates),
            )
            result_items = expired_candidates
        else:
            logger.info(
                "Expiry LIVE run initiated: evaluated %d active scholarships, purging %d expired.",
                evaluated,
                len(expired_candidates),
            )
            for item in expired_candidates:
                sid = item["id"]
                try:
                    res, backup = permanently_delete_scholarship(sid, actor_id=actor_id)
                    item["deleted"] = True
                    item["backup"] = backup
                    result_items.append(item)
                    deleted_count += 1
                except Exception as exc:
                    logger.error("Failed to delete expired scholarship #%d: %s", sid, exc)
                    item["deleted"] = False
                    item["error"] = str(exc)
                    result_items.append(item)

        run_summary = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "today_kolkata": today_kolkata.isoformat(),
            "dry_run": dry_run,
            "actor_id": str(actor_id),
            "evaluated": evaluated,
            "expired_count": len(expired_candidates),
            "deleted_count": deleted_count,
            "items": result_items,
        }
        _LAST_RUN = run_summary
        try:
            LAST_RUN_FILE.write_text(json.dumps(run_summary, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.warning("Could not persist last_expiry_run.json: %s", exc)
        return run_summary
    finally:
        if fcntl and lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
                os.close(lock_fd)
            except Exception:
                pass


def scheduled_expiry_check():
    """Job executed daily at 02:00 Asia/Kolkata by the background scheduler.

    Two-stage approach (safe, no permanent deletion by default):
    1. ALWAYS run ``mark_expired_scholarships_inactive`` — sets active=False for
       scholarships whose deadlines have passed. This is safe and reversible.
       It runs every day regardless of the auto_deletion_enabled setting so that
       the recommendation engine never serves expired scholarships.
    2. OPTIONALLY run ``check_and_purge_expired_scholarships`` for permanent
       deletion, only when auto_deletion_enabled=True (opt-in by administrator).
    """
    from .deadline_filter import mark_expired_scholarships_inactive
    actor = "scheduler:automated_daily_expiry"
    logger.info(
        "Scheduled daily expiry check running at 02:00 Asia/Kolkata"
    )
    # Stage 1: Always mark expired scholarships inactive (safe, reversible).
    try:
        with Session() as db:
            result = mark_expired_scholarships_inactive(
                db, dry_run=False, actor_id=actor
            )
        logger.info(
            "Stage 1 — mark_expired_inactive completed: evaluated=%d, expired=%d, marked_inactive=%d",
            result["evaluated"],
            result["expired_count"],
            result["marked_inactive"],
        )
    except Exception as exc:
        logger.error("Stage 1 — mark_expired_inactive failed: %s", exc, exc_info=True)

    # Stage 2: Optional permanent deletion (only when administrator enabled it).
    enabled = is_auto_deletion_enabled()
    if enabled:
        dry_run = False
        logger.info("Stage 2 — permanent deletion enabled; purging expired records.")
        try:
            summary = check_and_purge_expired_scholarships(dry_run=False, actor_id=actor)
            logger.info(
                "Stage 2 — purge completed: evaluated=%d, expired=%d, deleted=%d",
                summary["evaluated"],
                summary["expired_count"],
                summary["deleted_count"],
            )
        except Exception as exc:
            logger.error("Stage 2 — purge failed: %s", exc, exc_info=True)
    else:
        logger.info(
            "Stage 2 — permanent deletion disabled (auto_deletion_enabled=False). "
            "Scholarships are marked inactive but records are preserved."
        )
