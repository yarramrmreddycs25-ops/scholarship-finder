"""Offline conservative classification and one publication policy for every reader.

Titles can identify obvious non-records, never verify a scholarship. No fetching.
"""

import copy
from datetime import date, timedelta
import hashlib
import ipaddress
import json
import re
from urllib.parse import urlsplit

VERSION = "catalogue-cleanup-v1"
NAVIGATION = {
    "about",
    "about us",
    "contact",
    "contact us",
    "view more",
    "read more",
    "screen reader",
    "accessibility statement",
    "frequently asked questions",
    "faq",
    "faqs",
    "disclaimer",
    "privacy policy",
    "terms and conditions",
    "home",
    "login",
    "sign in",
    "register",
    "site map",
}
NAV_PATHS = {
    "about",
    "about-us",
    "contact",
    "contact-us",
    "faqs",
    "faq",
    "screen-reader",
    "accessibility-statement",
    "disclaimer",
    "privacy-policy",
    "terms-and-conditions",
}
GENERIC_TITLES = {
    "schemes",
    "overview",
    "scholarships",
    "scholarships and grants",
    "scholarships and grants scholarship and grant scheme",
}
GENERIC_PATTERN = re.compile(
    r"^(overview\s+an overview\b|(?:faculty|students?|institutional) development schemes\s+(?:information about various|explore various)\b|general schemes\s+schemes to promote\b)",
    re.I,
)


def get(row, key, default=None):
    return (
        row.get(key, default) if isinstance(row, dict) else getattr(row, key, default)
    )


def payload(row):
    value = get(row, "data")
    try:
        value = json.loads(value) if isinstance(value, str) else value
    except (ValueError, TypeError):
        return {}
    return copy.deepcopy(value) if isinstance(value, dict) else {}


def normalized_title(row):
    return re.sub(r"\s+", " ", str(get(row, "name") or "")).strip(" .:-").casefold()


def blocker(row):
    """Only high-confidence negative classifications; ambiguous names stay pending."""
    data = payload(row)
    title = normalized_title(row)
    source_type = str(get(row, "source_type") or "").casefold()
    if (
        source_type in ("demo", "fixture", "test")
        or get(row, "record_status") == "demo"
        or data.get("is_demo") is True
        or data.get("demo") is True
        or re.search(r"\b(demo|sample|synthetic|fixture)\b", title)
    ):
        return (
            "demo",
            "sample_or_test_record",
            "Explicit sample/demo/test designation; never a public opportunity.",
        )
    try:
        path = urlsplit(str(get(row, "source_url") or "")).path.rstrip("/").casefold()
    except ValueError:
        path = ""
    last = path.rsplit("/", 1)[-1]
    if title in NAVIGATION or last in NAV_PATHS:
        return (
            "rejected",
            "navigation_or_site_information",
            "Navigation, accessibility, contact or site-information page rather than a scholarship record.",
        )
    if title in (
        "advertisement",
        "advertisements",
        "advertise with us",
        "sponsored advertisement",
    ) or re.match(r"^(buy now|discount coupon|limited time sale)\b", title):
        return (
            "rejected",
            "advertisement",
            "Obvious advertisement or sales promotion rather than a scholarship.",
        )
    if title in GENERIC_TITLES or GENERIC_PATTERN.search(title):
        return (
            "rejected",
            "generic_scheme_listing",
            "Generic scheme/category overview, not an individually identifiable scholarship.",
        )
    if title.startswith("regulation processing of proposals for grant of approval") or (
        last == "approval" and title.startswith("regulation")
    ):
        return (
            "rejected",
            "unrelated_regulatory_page",
            "Institutional regulatory approval information, not student scholarship funding.",
        )
    return None


def valid_evidence_url(value):
    if not isinstance(value, str) or len(value) > 2000:
        return False
    try:
        url = urlsplit(value)
        host = (url.hostname or "").rstrip(".").casefold()
        if (
            url.scheme not in ("http", "https")
            or not host
            or url.username
            or url.password
            or url.port not in (None, 80, 443)
        ):
            return False
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return "." in host and not any(c.isspace() for c in host)
    except ValueError:
        return False


def verification_subject_hash(row):
    subject = {
        key: get(row, key)
        for key in ("name", "provider", "description", "source_url", "source_type")
    }
    subject["data"] = payload(row)
    subject["award_amount"] = get(row, "award_amount")
    subject["award_amount_value"] = get(row, "award_amount_value")
    subject["award_currency"] = get(row, "award_currency")
    return hashlib.sha256(
        json.dumps(subject, sort_keys=True, default=str).encode()
    ).hexdigest()


def independently_reviewed(row):
    evidence = get(row, "verification_evidence")
    try:
        evidence = json.loads(evidence) if isinstance(evidence, str) else evidence
    except (ValueError, TypeError):
        return False
    if not isinstance(evidence, dict):
        return False
    recorded = payload(row)
    return (
        evidence.get("source_checked") is True
        and evidence.get("reuse_rights_confirmed") is True
        and bool(evidence.get("reviewer_id"))
        and isinstance(evidence.get("note"), str)
        and len(evidence["note"].strip()) >= 20
        and valid_evidence_url(evidence.get("evidence_url"))
        and isinstance(evidence.get("verified_fields"), list)
        and all(isinstance(value, str) for value in evidence["verified_fields"])
        and (
            {"name", "scholarship_identity", "award_or_benefit", "source", "known_eligibility"}.issubset(evidence["verified_fields"])
            or {"name", "provider", "scholarship_identity", "education_eligibility"}.issubset(evidence["verified_fields"])
        )
        and bool(evidence.get("checked_at"))
        and evidence.get("subject_hash") == verification_subject_hash(row)
    )


def classification(row):
    negative = blocker(row)
    if negative:
        return {"status": negative[0], "code": negative[1], "reason": negative[2]}
    current = get(row, "record_status")
    if current in ("rejected", "archived"):
        return {
            "status": current,
            "code": "preserved_terminal_review",
            "reason": "Preserve an explicit rejected/archived decision; restoration requires an administrator.",
        }
    if (
        current == "verified"
        and get(row, "last_verified")
        and independently_reviewed(row)
    ):
        return {
            "status": "verified",
            "code": "preserved_independent_review",
            "reason": "Preserve an existing documented independent source review; no automatic promotion.",
        }
    return {
        "status": "needs_review",
        "code": "independent_review_required",
        "reason": "Potential scholarship or uncertain record. A title, scrape, or legacy timestamp is not independent verification.",
    }


def public_record(row):
    """Return True only if a scholarship is publicly visible and its deadline has not passed.

    Defence-in-depth: expired scholarships are excluded here even if the SQL
    query missed them (e.g. deadline stored only in the JSON data payload).
    Provider-explicit closures (discontinued=True) are also rejected.
    Scholarships with unknown/missing deadlines are kept and labelled UNKNOWN.
    """
    # A stored timestamp alone is intentionally insufficient, including for admins.
    if get(row, "deleted_at") is not None:
        return False
    from .eligibility import record_validation
    from .deadline_filter import classify_deadline, today_ist, DEADLINE_EXPIRED
    fields = copy.deepcopy(payload(row))
    for key in ("award_amount", "award_amount_value", "award_currency"):
        stored = get(row, key)
        if stored not in (None, "", []):
            fields[key] = stored
    fields.update(name=get(row, "name"), source_url=get(row, "source_url"))
    try:
        minimum_ok = record_validation(fields, check_urls=False)["valid"]
    except (TypeError, ValueError, OverflowError):
        minimum_ok = False
    # Deadline check: use column value first, then JSON payload fallback.
    raw_deadline = get(row, "deadline") or payload(row).get("deadline")
    deadline_state = classify_deadline(raw_deadline, today=today_ist())
    if deadline_state == DEADLINE_EXPIRED:
        return False
    return (
        get(row, "active", True) in (True, 1)
        and
        get(row, "record_status") == "verified"
        and bool(get(row, "last_verified"))
        and not blocker(row)
        and minimum_ok
        and independently_reviewed(row)
        and not payload(row).get('discontinued', False)
    )


def expired_record(row, today=None):
    raw = get(row, 'deadline') or payload(row).get('deadline')
    try:
        end = raw if isinstance(raw, date) else date.fromisoformat(str(raw))
        return end < (today or date.today())
    except (TypeError, ValueError):
        return False


def management_stats(rows):
    """Global administrator totals; inactive and expired counts can overlap statuses."""
    rows = list(rows)
    deleted = sum(get(row, 'deleted_at') is not None for row in rows)
    rows = [row for row in rows if get(row, 'deleted_at') is None]
    return {
        'total': len(rows),
        'deleted': deleted,
        'verified_active': sum(public_record(row) for row in rows),
        'needs_review': sum(get(row, 'record_status') in ('candidate', 'needs_review') for row in rows),
        'rejected': sum(get(row, 'record_status') == 'rejected' for row in rows),
        'demo': sum(get(row, 'record_status') == 'demo' for row in rows),
        'expired': sum(expired_record(row) for row in rows),
        'inactive_or_expired': sum(bool(not get(row, 'active', False) or expired_record(row) or payload(row).get('discontinued', False)) for row in rows),
    }


def catalogue_stats(rows, today=None):
    today = today or date.today()
    rows = [row for row in rows if public_record(row)]
    upcoming = 0
    for row in rows:
        raw = get(row, "deadline") or payload(row).get("deadline")
        try:
            deadline = raw if isinstance(raw, date) else date.fromisoformat(str(raw))
        except (ValueError, TypeError):
            continue
        if today <= deadline <= today + timedelta(days=30):
            upcoming += 1
    return {
        "scholarships_total": len(rows),
        "scholarships_verified": len(rows),
        "scholarships_reviewed": len(rows),
        "scholarships_demo": 0,
        "upcoming_deadlines": upcoming,
    }


def normalize_status(val):
    """Normalize status inputs handling casing, whitespace, and legacy aliases."""
    if not val or not isinstance(val, (str, bytes)):
        return None
    s = str(val).strip().casefold().replace(" ", "_").replace("-", "_")
    if s in ("verified",):
        return "verified"
    if s in ("needs_review", "review", "under_review", "pending", "unverified"):
        return "needs_review"
    if s in ("rejected",):
        return "rejected"
    if s in ("candidate",):
        return "candidate"
    if s in ("demo",):
        return "demo"
    if s in ("archived",):
        return "archived"
    return None


def canonical_status_targets(raw_statuses):
    """Translate requested statuses/aliases into matching canonical database record_status values."""
    if not raw_statuses:
        return set()
    if isinstance(raw_statuses, (str, bytes)):
        raw_statuses = [raw_statuses]
    targets = set()
    for s in raw_statuses:
        norm = normalize_status(s)
        if norm == "needs_review":
            targets.update(["needs_review", "candidate"])
        elif norm:
            targets.add(norm)
    return targets
