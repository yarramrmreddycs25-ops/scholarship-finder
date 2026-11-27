from __future__ import annotations
from datetime import datetime
from datetime import timezone
from .models import Scholarship, NORMALIZED_FIELDS
from .eligibility import record_validation


def as_dict(row: Scholarship) -> dict:
    data = row.data if isinstance(row.data, dict) else {}
    retrieved = row.retrieved_at
    if retrieved and retrieved.tzinfo is None:
        retrieved = retrieved.replace(tzinfo=timezone.utc)
    stale = bool(retrieved and (datetime.now(timezone.utc) - retrieved).days > 90)
    verification = (
        row.source_type
        if row.source_type in ("demo", "fixture", "test")
        else "verified"
        if row.record_status == "verified" and row.last_verified
        else "unverified"
    )
    item = {
        **data,
        "id": row.id,
        "name": row.name,
        "provider": row.provider,
        "description": row.description,
        "source_url": row.source_url,
        "award_amount": row.award_amount or data.get("award_amount"),
        "award_amount_value": row.award_amount_value if row.award_amount_value is not None else data.get("award_amount_value"),
        "award_currency": row.award_currency or data.get("award_currency"),
        "details_url": row.details_url,
        "application_url": row.application_url,
        "source_type": row.source_type,
        "retrieved_at": row.retrieved_at.isoformat() if row.retrieved_at else None,
        "last_verified": row.last_verified.isoformat() if row.last_verified else None,
        "verification_status": verification,
        "outdated": stale,
    }
    try:
        validation = record_validation(item, check_urls=False)
    except (ValueError, TypeError, OverflowError):
        validation = {
            "valid": False,
            "missing_fields": [],
            "suspicious_fields": ["malformed_eligibility_value"],
        }
    item["validation_status"] = "valid" if validation["valid"] else "needs_review"
    item["missing_fields"] = list(
        dict.fromkeys((item.get("missing_fields") or []) + validation["missing_fields"])
    )
    item["validation_flags"] = validation["suspicious_fields"]
    item["record_status"] = row.record_status
    item["active"] = bool(row.active)
    item["verification_evidence"] = row.verification_evidence
    item["status_changed_at"] = (
        row.status_changed_at.isoformat() if row.status_changed_at else None
    )
    item["deleted_at"] = row.deleted_at.isoformat() if row.deleted_at else None
    item["normalized_fields"] = {
        key: (
            getattr(row, key).isoformat()
            if key in ("opening_date", "deadline") and hasattr(getattr(row, key), "isoformat")
            else getattr(row, key)
        )
        for key in NORMALIZED_FIELDS
    }
    # Additive canonical view leaves every legacy response field available.
    item["normalized_fields"].update(
        name=row.name,
        provider=row.provider,
        description=row.description,
        source_url=row.source_url,
        verification_status=row.record_status,
        retrieved_at=item["retrieved_at"],
        last_verified=item["last_verified"],
    )
    from .official_links import actions
    item['official_links'] = actions(row)
    item['internal_details_url'] = f'/scholarships/{row.id}'
    from .catalogue_policy import independently_reviewed, valid_evidence_url
    import hashlib
    import json
    source_review = data.get('source_review') or {}
    if not isinstance(source_review,dict):source_review = {}
    identity_hash = hashlib.sha256(json.dumps([row.name,row.provider,row.source_url,row.details_url],ensure_ascii=False).encode()).hexdigest()
    source_confirmed = independently_reviewed(row) or (
        isinstance(source_review,dict) and source_review.get('identity_confirmed') is True
        and source_review.get('identity_subject_hash') == identity_hash
        and valid_evidence_url(source_review.get('evidence_url')) and bool(source_review.get('checked_at'))
    )
    item['source_verification'] = {'status':'verified' if source_confirmed else 'needs_review',
                                   'checked_at':source_review.get('checked_at') or item['last_verified']}
    required = ('education_levels','eligible_courses','eligible_years','eligible_states','eligible_categories',
                'maximum_income','opening_date','deadline')
    unknown = [key for key in required if getattr(row,key) in (None,'',[])]
    if row.minimum_percentage is None and row.minimum_cgpa is None:unknown.append('academic_threshold')
    item['eligibility_information'] = {'status':'not_fully_specified' if unknown else 'recorded',
                                     'unknown_fields':unknown,
                                     'message':'Eligibility not fully specified' if unknown else 'Published eligibility recorded; individual student checks still apply'}
    from .eligibility_rules import period_check
    period_status = period_check(item).get("period_status", "unknown")
    item["application_status"] = {"open": "open", "not_yet_open": "upcoming", "closed": "closed"}.get(period_status, "unknown")
    return item
