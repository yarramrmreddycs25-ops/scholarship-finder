"""Frozen v1 projection shared by revision 0002 and ORM writes. Do not change in place.

Future normalization changes require a new version and a data migration.
No network access, eligibility inference, currency conversion or URL fallback.
"""

from datetime import date, datetime
import json
import math
from urllib.parse import urlsplit

STATUSES = ("demo", "candidate", "needs_review", "verified", "rejected", "archived")
TEXT_FIELDS = {"award_amount": "amount", "award_currency": "currency"}
LIST_FIELDS = {
    "education_levels": "study_levels",
    "eligible_courses": "eligible_courses",
    "eligible_years": "year_of_study",
    "eligible_states": "eligible_states",
    "eligible_categories": "eligible_categories",
    "required_documents": "required_documents",
}
NUMBER_FIELDS = {
    "award_amount_value": "amount_value",
    "minimum_percentage": "minimum_percentage",
    "minimum_cgpa": "minimum_cgpa",
    "cgpa_scale": "cgpa_scale",
    "maximum_income": "maximum_income",
}
DATE_FIELDS = ("opening_date", "deadline")
URL_FIELDS = ("details_url", "application_url")
PROJECTED_FIELDS = (
    tuple(TEXT_FIELDS)
    + tuple(LIST_FIELDS)
    + tuple(NUMBER_FIELDS)
    + DATE_FIELDS
    + URL_FIELDS
)


def is_missing(value):
    return value is None or value == "" or value == [] or value == {}


def number(value, key):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    if not math.isfinite(result) or result < 0:
        return None
    if key == "minimum_percentage" and result > 100:
        return None
    if key == "cgpa_scale" and result <= 0:
        return None
    return result


def normalize(row):
    """Return typed values plus evidence/missing reasons; never modify legacy input."""
    raw = row.get("data")
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        data = None
    malformed = not isinstance(data, dict)
    data = data if isinstance(data, dict) else {}
    reasons = {}
    values = {}
    evidence = {}
    provenance = data.get("field_provenance")
    provenance = provenance if isinstance(provenance, dict) else {}
    aliases = {
        **TEXT_FIELDS,
        **LIST_FIELDS,
        **NUMBER_FIELDS,
        "opening_date": "opening_date",
        "deadline": "deadline",
        "details_url": "details_url"
        if "details_url" in data
        else "scholarship_details_url",
        "application_url": "application_url",
    }
    aliases = {field: field if field in data else key for field, key in aliases.items()}
    for field, key in aliases.items():
        raw_value = data.get(key)
        value = None
        if not is_missing(raw_value):
            if (
                field in TEXT_FIELDS
                and isinstance(raw_value, (str, int, float))
                and not isinstance(raw_value, bool)
            ):
                value = str(raw_value).strip() or None
            elif field in LIST_FIELDS:
                items = raw_value if isinstance(raw_value, list) else [raw_value]
                if all(
                    isinstance(v, (str, int)) and not isinstance(v, bool) for v in items
                ):
                    value = (
                        list(
                            dict.fromkeys(
                                str(v).strip() for v in items if str(v).strip()
                            )
                        )
                        or None
                    )
            elif field in NUMBER_FIELDS:
                value = number(raw_value, field)
            elif field in DATE_FIELDS and isinstance(raw_value, str):
                try:
                    # Non-ISO legacy dates stay unknown; do not guess day/month order.
                    value = (
                        date.fromisoformat(raw_value) if len(raw_value) == 10 else None
                    )
                except ValueError:
                    pass
            elif field in URL_FIELDS and isinstance(raw_value, str):
                try:
                    parsed = urlsplit(raw_value)
                    if (
                        parsed.scheme in ("http", "https")
                        and parsed.hostname
                        and not parsed.username
                        and not parsed.password
                    ):
                        value = raw_value
                except ValueError:
                    pass
        values[field] = value
        if value is None:
            reasons[field] = (
                "malformed_legacy_data"
                if malformed
                else "not_recorded_in_legacy_data"
                if is_missing(raw_value)
                else "invalid_or_ambiguous_legacy_value"
            )
        evidence[field] = {
            "legacy_key": key,
            "source_url": row.get("source_url"),
            "source_evidence": provenance.get(key),
            "evidence_status": "recorded_source_evidence"
            if provenance.get(key)
            else "source_evidence_not_recorded",
        }
    if (
        values["minimum_cgpa"] is not None
        and values["cgpa_scale"] is not None
        and values["minimum_cgpa"] > values["cgpa_scale"]
    ):
        values["minimum_cgpa"] = None
        reasons["minimum_cgpa"] = "exceeds_recorded_grading_scale"
    # Missing scales remain missing even when the previous validator assumed /10.
    for key in (
        "name",
        "provider",
        "description",
        "source_url",
        "retrieved_at",
        "last_verified",
    ):
        value = row.get(key)
        if is_missing(value) or (
            key == "provider"
            and str(value).strip().casefold()
            in ("unknown", "needs review", "provider unavailable")
        ):
            reasons[key] = "not_recorded_in_legacy_data"
        evidence[key] = {
            "legacy_key": key,
            "source_url": row.get("source_url"),
            "source_evidence": provenance.get(key),
            "evidence_status": "recorded_source_evidence"
            if provenance.get(key)
            else "source_evidence_not_recorded",
        }
    existing_status = data.get("record_status")
    source_type = str(row.get("source_type") or "").casefold()
    if source_type in ("demo", "fixture", "test"):
        status = "demo"
    elif existing_status in ("rejected", "archived"):
        status = existing_status
    elif row.get("last_verified"):
        status = "verified"
    else:
        # Presence is not official verification; candidate means ready for review.
        required = ("name", "provider", "description", "source_url")
        status = (
            "candidate"
            if not malformed
            and all(k not in reasons for k in required)
            and values["application_url"]
            else "needs_review"
        )
    return {
        **values,
        "record_status": status,
        "field_evidence": evidence,
        "missing_information": reasons,
    }


def serialize_projection(row):
    """Convert SQLite string dates to ORM-independent JSON-compatible values."""
    return {
        key: value.isoformat() if isinstance(value, (date, datetime)) else value
        for key, value in row.items()
    }
