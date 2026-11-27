"""Centralized scholarship deadline validation and filtering.

Single source of truth for deadline eligibility across all endpoints.
All deadline comparisons use Asia/Kolkata timezone per project policy.

Deadline states:
  OPEN         — deadline is today or in the future (application window active)
  CLOSING_SOON — deadline is today or within 7 days
  EXPIRED      — deadline has passed; must not appear in active recommendations
  UNKNOWN      — deadline is missing or unparseable; never fabricate a deadline

Usage:
    from .deadline_filter import classify_deadline, is_deadline_eligible, today_ist

Filtering in SQL:
    Use ``active_deadline_filter(stmt)`` to add a WHERE clause that excludes
    known-expired scholarships at the database level.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from zoneinfo import ZoneInfo

KOLKATA_TZ = ZoneInfo("Asia/Kolkata")
CLOSING_SOON_DAYS = 7

log = logging.getLogger("scholarpath.deadline_filter")


# ---------------------------------------------------------------------------
# Timezone-aware "today" helper
# ---------------------------------------------------------------------------

def today_ist() -> date:
    """Return today's date in Asia/Kolkata timezone (IST, UTC+5:30)."""
    from datetime import datetime
    return datetime.now(KOLKATA_TZ).date()


# ---------------------------------------------------------------------------
# Deadline parsing
# ---------------------------------------------------------------------------

def parse_deadline(value: Any) -> date | None:
    """
    Parse a deadline value into a ``date`` object.

    Returns None if value is missing, unparseable, or a rolling/open marker.
    Never fabricates or invents a date.
    """
    if value is None:
        return None
    if isinstance(value, date):
        return value
    val_str = str(value).strip()
    if not val_str or val_str.lower() in ("", "none", "null", "open", "rolling", "ongoing", "unknown"):
        return None
    # Strip time component if present (e.g. ISO datetime)
    if "T" in val_str:
        val_str = val_str.split("T")[0]
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            from datetime import datetime
            return datetime.strptime(val_str[:10], fmt).date()
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------------------
# Canonical deadline classification
# ---------------------------------------------------------------------------

DEADLINE_EXPIRED      = "EXPIRED"
DEADLINE_CLOSING_SOON = "CLOSING SOON"  # Within CLOSING_SOON_DAYS days (includes today)
DEADLINE_OPEN         = "OPEN"
DEADLINE_UNKNOWN      = "DEADLINE UNKNOWN"
DEADLINE_TODAY        = "CLOSING SOON"  # Alias: today's deadline is closing soon


def classify_deadline(value: Any, today: date | None = None) -> str:
    """
    Classify a scholarship deadline value.

    Rules (per project specification):
    1. deadline < today  → EXPIRED (application closed)
    2. deadline == today → CLOSING SOON (visible until end of IST day)
    3. 0 <= deadline - today <= CLOSING_SOON_DAYS → CLOSING SOON
    4. deadline > today + CLOSING_SOON_DAYS → OPEN
    5. missing/unknown  → DEADLINE UNKNOWN (never invented or represented as OPEN)

    Args:
        value: Raw deadline value (string, date, or None).
        today: Override today's date (defaults to Asia/Kolkata now). Used in tests.

    Returns:
        One of: EXPIRED, CLOSING SOON, OPEN, DEADLINE UNKNOWN.
    """
    if today is None:
        today = today_ist()
    d = parse_deadline(value)
    if d is None:
        return DEADLINE_UNKNOWN
    days_remaining = (d - today).days
    if days_remaining < 0:
        return DEADLINE_EXPIRED
    if days_remaining <= CLOSING_SOON_DAYS:
        return DEADLINE_CLOSING_SOON
    return DEADLINE_OPEN


def is_deadline_eligible(value: Any, today: date | None = None) -> bool:
    """
    Return True if a scholarship should appear in active recommendations.

    Rules:
    - EXPIRED → False (must be excluded)
    - TODAY, CLOSING_SOON, OPEN → True (visible)
    - UNKNOWN → True (deadline not stated; keep visible, clearly labelled)

    An UNKNOWN deadline is never treated as EXPIRED; it is surfaced with an
    "DEADLINE UNKNOWN" label so the student can verify with the provider.

    Args:
        value: Raw deadline value.
        today: Override today's date (Asia/Kolkata by default).
    """
    state = classify_deadline(value, today=today)
    return state != DEADLINE_EXPIRED


def is_scholarship_open(item: dict, today: date | None = None) -> bool:
    """
    Full eligibility check for a scholarship dict (as returned by as_dict).

    Returns False if:
    - deadline has passed (EXPIRED)
    - provider has explicitly marked it as discontinued/closed
    """
    if today is None:
        today = today_ist()
    # Provider-explicit closure takes precedence over deadline date
    if item.get("discontinued") or item.get("provider_closed"):
        return False
    # Check data payload for discontinued flag
    data = item.get("data") or {}
    if isinstance(data, dict) and (data.get("discontinued") or data.get("provider_closed")):
        return False
    deadline = item.get("deadline") or (data.get("deadline") if isinstance(data, dict) else None)
    return is_deadline_eligible(deadline, today=today)


# ---------------------------------------------------------------------------
# SQL-level query filter helper
# ---------------------------------------------------------------------------

def active_deadline_filter(stmt: Any, Scholarship: Any, today: date | None = None) -> Any:
    """
    Add a WHERE clause to a SQLAlchemy SELECT that excludes scholarships whose
    deadline has provably passed.

    Keeps:
    - Scholarships with deadline >= today (OPEN, TODAY, CLOSING_SOON)
    - Scholarships with NULL/missing deadline (UNKNOWN — might still be open)

    Excludes:
    - Scholarships with a parseable deadline < today (EXPIRED)

    This is the primary defence-in-depth layer. The ``active=False`` status
    update (applied by the daily expiry job) is a secondary safety layer.

    Args:
        stmt: SQLAlchemy select statement.
        Scholarship: The Scholarship ORM model class.
        today: Override today's date string (YYYY-MM-DD).
    """
    from sqlalchemy import or_
    today_str = (today or today_ist()).isoformat()
    return stmt.where(
        or_(
            Scholarship.deadline.is_(None),
            Scholarship.deadline == "",
            Scholarship.deadline >= today_str,
        )
    )


# ---------------------------------------------------------------------------
# Bulk DB-level expiry marker (safe; sets active=False, does NOT delete)
# ---------------------------------------------------------------------------

def mark_expired_scholarships_inactive(
    db: Any,
    today: date | None = None,
    dry_run: bool = True,
    actor_id: str = "system",
) -> dict:
    """
    Find active scholarships whose deadlines have passed and mark them inactive.

    This is a **safe, reversible** operation: it sets ``active=False`` and
    records a ``deadline_expired`` flag in ``data``. It does NOT delete any
    record or application history.

    If ``dry_run=True`` (default), returns the list of candidates without
    making any database changes.

    Returns:
        dict with keys: evaluated, expired_count, marked_inactive, dry_run, items
    """
    from sqlalchemy import select
    from .models import Scholarship

    today = today or today_ist()
    today_str = today.isoformat()

    rows = db.scalars(
        select(Scholarship).where(
            Scholarship.active.is_(True),
            Scholarship.deleted_at.is_(None),
            Scholarship.deadline.is_not(None),
            Scholarship.deadline != "",
            Scholarship.deadline < today_str,
        )
    ).all()

    candidates = [
        {
            "id": row.id,
            "name": row.name,
            "provider": row.provider,
            "deadline": str(row.deadline) if row.deadline else None,
            "record_status": row.record_status,
        }
        for row in rows
    ]

    marked = 0
    if not dry_run:
        for row in rows:
            try:
                # Preserve data payload; add expiry marker without overwriting provider info
                data = dict(row.data or {})
                data["deadline_expired"] = True
                data["deadline_expired_marked_by"] = actor_id
                data["deadline_expired_marked_at"] = today_str
                row.data = data
                row.active = False
                marked += 1
            except Exception as exc:
                log.error("Failed to mark scholarship #%d inactive: %s", row.id, exc)
        try:
            db.commit()
            log.info(
                "Deadline expiry: marked %d/%d scholarships inactive (actor=%s, today=%s)",
                marked, len(candidates), actor_id, today_str,
            )
        except Exception as exc:
            db.rollback()
            log.error("Failed to commit expiry batch: %s", exc)
            raise

    return {
        "evaluated": len(rows),
        "expired_count": len(candidates),
        "marked_inactive": marked,
        "dry_run": dry_run,
        "today_ist": today_str,
        "items": candidates,
    }


# ---------------------------------------------------------------------------
# Convenience: enrich a scholarship dict with deadline_status label
# ---------------------------------------------------------------------------

def enrich_deadline_status(item: dict, today: date | None = None) -> dict:
    """
    Add a ``deadline_status`` key to a scholarship dict using canonical labels.

    Labels: OPEN, CLOSING_SOON, TODAY, EXPIRED, UNKNOWN
    Frontend must show these labels faithfully; never represent UNKNOWN as OPEN.
    """
    if today is None:
        today = today_ist()
    deadline = item.get("deadline")
    item["deadline_status"] = classify_deadline(deadline, today=today)
    return item
