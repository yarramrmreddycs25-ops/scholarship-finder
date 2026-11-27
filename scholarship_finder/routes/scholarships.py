from __future__ import annotations
from datetime import datetime
import json
from flask import jsonify
import re
from flask import request
from sqlalchemy import select
from datetime import timezone
from urllib.parse import urlparse
from ..models import Scholarship, ScholarshipChange
from ..database import Session
from ..eligibility import deadline_status, parse_date, record_validation
from ..eligibility_rules import filter_check, period_check, period_label, normalize
from ..records import as_dict
from .blueprint import bp
from ..access import catalogue_visible
from ..deadline_filter import (
    active_deadline_filter, classify_deadline, enrich_deadline_status,
    today_ist, DEADLINE_EXPIRED,
)


@bp.get("/api/scholarships/<int:scholarship_id>/history")
def scholarship_history(scholarship_id):
    with Session() as db:
        if not db.get(Scholarship, scholarship_id):
            return jsonify({"error": "Scholarship not found"}), 404
        rows = db.scalars(
            select(ScholarshipChange)
            .where(ScholarshipChange.scholarship_id == scholarship_id)
            .order_by(ScholarshipChange.changed_at.desc())
        ).all()
        return jsonify(
            [
                {
                    "field": r.field,
                    "before": r.before_value,
                    "after": r.after_value,
                    "source_url": r.source_url,
                    "changed_at": r.changed_at.isoformat(),
                }
                for r in rows
            ]
        )


@bp.patch("/api/scholarships/<int:scholarship_id>/review")
def review_scholarship(scholarship_id):
    from .admin_review import perform_review

    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("verified"), bool):
        return jsonify({"error": "verified must be boolean"}), 400
    return perform_review(
        scholarship_id, "approve" if body["verified"] else "restore", body
    )


@bp.get("/api/scholarships")
def scholarships(include_review=False):
    query = request.args.get("q", "").strip().casefold()
    course = request.args.get("course", "").strip().casefold()
    state = request.args.getlist("state")
    state += request.args.getlist("states")
    category = request.args.getlist("category")
    category += request.args.getlist("categories")
    state = [v.strip().casefold() for v in state if v.strip()]
    category = [v.strip().casefold() for v in category if v.strip()]
    level = request.args.get("study_level", "").strip().casefold()
    kind = request.args.get("type", "").strip().casefold()
    marks = request.args.get("min_marks", type=float)
    income = request.args.get("income", type=float)
    deadline = request.args.get("deadline", "").strip().casefold()
    from ..eligibility_rules import number
    for param,limit in (('min_marks',100),('income',None)):
        if request.args.get(param) not in (None,''):
            parsed=number(request.args[param],money=param=='income')
            if parsed is None or limit is not None and parsed>limit:
                return jsonify({'error':param+' must be a valid nonnegative number'+(' no greater than 100' if limit else '')}),400
            if param=='min_marks':marks=float(parsed)
            else:income=float(parsed)

    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(50, max(1, request.args.get("per_page", 12, type=int)))
    genders = [
        v.strip().casefold() for v in request.args.getlist("gender") if v.strip()
    ]
    levels = [
        v.strip().casefold() for v in request.args.getlist("study_level") if v.strip()
    ]
    kinds = [v.strip().casefold() for v in request.args.getlist("type") if v.strip()]
    international = request.args.get("international", "").casefold()
    government = request.args.get("government", "").casefold()
    quick = request.args.get("quick", "").casefold()
    _today = today_ist()
    with Session() as db:
        include_deleted = include_review and request.args.get("include_deleted") == "1"
        stmt = select(Scholarship)
        if not include_review:
            stmt = stmt.where(
                Scholarship.deleted_at.is_(None),
                Scholarship.active.is_(True),
                Scholarship.record_status == "verified",
                Scholarship.last_verified.is_not(None),
            )
            # SQL-level deadline filter: exclude scholarships with a known past
            # deadline. Scholarships with NULL deadline (UNKNOWN) are retained
            # and surfaced with an UNKNOWN label.
            stmt = active_deadline_filter(stmt, Scholarship, today=_today)
        elif not include_deleted:
            stmt = stmt.where(Scholarship.deleted_at.is_(None))

        status_params = (
            request.args.getlist("status")
            + request.args.getlist("verification_status")
            + request.args.getlist("record_status")
        )
        if include_review and status_params:
            from ..catalogue_policy import canonical_status_targets
            targets = canonical_status_targets(status_params)
            if targets:
                stmt = stmt.where(Scholarship.record_status.in_(targets))
        if include_review and request.args.get("active") in ("0", "1"):
            active_value = request.args.get("active") == "1"
            stmt = stmt.where(Scholarship.active.is_(active_value))

        rows = [
            as_dict(x)
            for x in db.scalars(stmt.order_by(Scholarship.name)).all()
            if (include_review and (include_deleted or x.deleted_at is None)) or catalogue_visible(x)
        ]
    searchable_fields = (
        "name",
        "provider",
        "description",
        "eligible_states",
        "gender",
        "eligible_categories",
        "eligible_courses",
        "study_levels",
        "scholarship_type",
        "scholarship_types",
        "eligibility",
        "eligible_for",
        "provider_type",
    )

    def has(item,key,selected):
        axes={'eligible_courses':'course','eligible_states':'state','eligible_categories':'category','study_levels':'education_level','gender':'gender'}
        return filter_check(item,axes[key],selected)['met'] is True

    def is_government(item):
        return str(item.get("provider_type", "")).casefold() in (
            "government",
            "public",
            "government-administered",
        ) or bool(
            re.search(
                r"\b(government|govt\.?|ministry|department of)\b",
                str(item.get("provider", "")),
                re.I,
            )
        )

    filtered = []
    for x in rows:
        if not include_review and x.get("record_status") in ("rejected", "archived"):
            continue
        status = period_label(x)
        # Use centralized deadline classification for consistent labels.
        dl_state = classify_deadline(x.get("deadline"), today=_today)
        x["deadline_status"] = dl_state
        # Exclude known-expired scholarships from public search results.
        # In-process guard handles deadlines stored in JSON payload or cases
        # missed by the SQL filter.
        if not include_review and dl_state == DEADLINE_EXPIRED:
            continue
        if (
            query
            and query
            not in " ".join(
                json.dumps(x.get(k, ""), ensure_ascii=False) for k in searchable_fields
            ).casefold()
        ):
            continue
        if course and not has(x,'eligible_courses',course):
            continue
        if state and not any(has(x, "eligible_states", v) for v in state):
            continue
        if category and not any(has(x, "eligible_categories", v) for v in category):
            continue
        if levels and not any(has(x, "study_levels", v) for v in levels):
            continue
        if kinds and not {normalize(v) for v in kinds}.intersection(normalize(v) for v in (x.get('scholarship_types') or [x.get('scholarship_type','')])):
            continue
        if genders and not any(has(x,'gender',v) for v in genders):
            continue
        if international in ("true", "1", "yes") and x.get("international") is not True:
            continue
        if government in ("true", "1", "yes") and not is_government(x):
            continue
        if quick == 'live' and not include_review and not x.get('official_links', {}).get('application_url', {}).get('available'):
            continue
        if quick == "live" and (
            not x.get("application_url")
            or status not in ("Open", "Deadline approaching")
        ):
            continue
        if quick == "results" and not (x.get("result_url") or x.get("result_status")):
            continue
        if (
            quick == "needy"
            and x.get("maximum_income") is None
            and "need"
            not in " ".join(
                map(str, x.get("scholarship_types") or [x.get("scholarship_type", "")])
            ).casefold()
        ):
            continue
        if marks is not None and filter_check(x,'minimum_percentage',marks)['met'] is not True:
            continue
        if income is not None and filter_check(x,'maximum_income',income)['met'] is not True:
            continue
        window=period_check(x)
        x['application_period']=window
        if deadline in ('open','upcoming') and window['period_status']!='open':
            continue
        if deadline=='closed' and window['period_status']!='closed':
            continue
        if quick=='live' and window['period_status']!='open':
            continue
        filtered.append(x)
    sort = request.args.get("sort", "")
    if sort == "oldest":
        filtered.sort(key=lambda x: x.get("retrieved_at") or "")
    elif sort == "name":
        filtered.sort(key=lambda x: (x.get("name") or "").casefold())
    elif sort == "deadline":
        filtered.sort(key=lambda x: (not bool(x.get("deadline")), x.get("deadline") or ""))
    elif sort == "newest":
        filtered.sort(key=lambda x: x.get("retrieved_at") or "", reverse=True)
    total = len(filtered)
    start = (page - 1) * per_page
    return jsonify(
        {
            "items": filtered[start : start + per_page],
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": (total + per_page - 1) // per_page,
        }
    )


@bp.get("/api/scholarships/facets")
def scholarship_facets(include_review=False):
    with Session() as db:
        include_deleted = include_review and request.args.get("include_deleted") == "1"
        rows = [
            as_dict(x)
            for x in db.scalars(select(Scholarship)).all()
            if (include_review and (include_deleted or x.deleted_at is None)) or catalogue_visible(x)
        ]

    def values(key):
        found = set()
        for row in rows:
            # Imported records use canonical education_levels; legacy clients
            # still consume the study_levels facet/response contract.
            val = (row.get("education_levels") or row.get(key) or []) if key == "study_levels" else row.get(key) or []
            if not isinstance(val, list):
                val = [val]
            found.update(
                str(x).strip()
                for x in val
                if str(x).strip() and str(x).casefold() != "all"
            )
        return sorted(found, key=str.casefold)

    def gender_values():
        from ..eligibility_rules import extract_gender_requirement, options
        found = set()
        for row in rows:
            req = extract_gender_requirement(row)
            if req:
                for item in options(req):
                    if item.casefold() == 'female':
                        found.add('Female')
                    elif item.casefold() == 'male':
                        found.add('Male')
                    elif item.casefold() in ('all', 'all genders', 'open to all'):
                        found.add('All Genders')
        return sorted(found or {'All Genders', 'Female', 'Male'}, key=str.casefold)

    return jsonify(
        {
            "categories": values("eligible_categories"),
            "states": values("eligible_states"),
            "study_levels": values("study_levels"),
            "types": values("scholarship_types") or values("scholarship_type"),
            "genders": gender_values(),
            "government_available": any(
                str(r.get("provider_type", "")).casefold()
                in ("government", "public", "government-administered")
                or re.search(
                    r"\b(government|govt\.?|ministry|department of)\b",
                    str(r.get("provider", "")),
                    re.I,
                )
                for r in rows
            ),
            "international_available": any(
                r.get("international") is True for r in rows
            ),
        }
    )


@bp.post("/api/import")
@bp.post("/api/scholarships/import")
def manual_import():
    """Authorized user-supplied JSON import of manually reviewed catalogue material."""
    body = request.get_json(force=True)
    records = next((body[key] for key in ("records", "scholarships", "candidates") if isinstance(body, dict) and isinstance(body.get(key), list)), body if isinstance(body, list) else None)
    if not isinstance(records, list) or len(records) > 100:
        return jsonify(
            {"error": "Provide a JSON array of at most 100 scholarship records"}
        ), 400
    material = body.get('reviewed_material') if isinstance(body, dict) else None
    from flask_login import current_user
    from ..catalogue_policy import valid_evidence_url
    if not isinstance(material, dict) or material.get('official_material') is not True or material.get('rights_confirmed') is not True or len(str(material.get('note') or '').strip()) < 20:
        return jsonify({'error': 'Administrator review of official material and reuse rights is required, with a note of at least 20 characters'}), 400
    official_url = str(material.get('official_url') or '')
    try:
        host = urlparse(official_url).hostname
        if not valid_evidence_url(official_url) or not host:
            raise ValueError('Invalid official material URL')
    except ValueError:
        return jsonify({'error': 'Provide a safe HTTP(S) official material URL without credentials or nonstandard ports'}), 400
    rights_url = str(material.get('rights_evidence_url') or '')
    if rights_url and not valid_evidence_url(rights_url):
        return jsonify({'error': 'Reuse-rights evidence URL must be a safe public HTTP(S) destination'}), 400
    review = {'official_url': official_url, 'official_material': True, 'rights_confirmed': True,
              'rights_evidence_url': rights_url or None, 'note': str(material['note'])[:4000],
              'reviewer_id': current_user.id, 'reviewed_at': datetime.now(timezone.utc).isoformat()}
    imported = updated = rejected = 0
    errors = []
    from ..managed_catalogue import write_transaction
    from ..models import CatalogueManagementAudit
    with write_transaction() as (db, backup):
        for i, item in enumerate(records):
            if not isinstance(item, dict):
                rejected += 1
                errors.append({"index": i, "error": "record must be an object"})
                continue
            from ..managed_catalogue import normalize_input, CatalogueInputError
            try:
                normalized_fields = normalize_input(item)
            except CatalogueInputError as exc:
                rejected += 1
                errors.append({"index": i, "error": str(exc)})
                continue
            name = normalized_fields.get("name", "").strip()
            if not name:
                rejected += 1
                errors.append({"index": i, "error": "name is required"})
                continue
            url = normalized_fields.get("source_url")
            if url and urlparse(str(url)).scheme not in ("http", "https"):
                rejected += 1
                errors.append(
                    {"index": i, "error": "source URL must use HTTP or HTTPS"}
                )
                continue
            from ..official_links import safe_url, specific_url
            if any(normalized_fields.get(field) and not safe_url(normalized_fields[field])
                   for field in ('source_url', 'details_url', 'application_url')):
                rejected += 1
                errors.append({'index': i, 'error': 'URLs must be safe public HTTP(S) destinations without credentials, fragments or private hosts'})
                continue
            structured = item.get('data') if isinstance(item.get('data'), dict) else {}
            data = {
                **{k: v for k, v in item.items()
                   if k not in ("id", "active", "record_status", "verification_status", "verification_evidence", "last_verified", "source_type", "retrieved_at", "data")},
                **{k:v for k,v in structured.items() if k not in ("id", "active", "record_status", "verification_status", "verification_evidence", "last_verified", "source_type", "retrieved_at")},
            }
            data.update({key: value for key, value in normalized_fields.items()
                         if key not in ("name", "provider", "description", "source_url", "field_conflicts")
                         and value not in (None, "", [])})
            record_host = urlparse(str(url)).hostname if url else None
            if not url or not record_host or record_host.casefold() != host.casefold():
                rejected += 1
                errors.append({'index': i, 'error': 'Record source URL must be on the reviewed official material domain'})
                continue
            data['manual_material_review'] = {**review, 'backup_path': str(backup)}
            if normalized_fields.get("field_conflicts"):
                data["field_conflicts"] = normalized_fields["field_conflicts"]
                data["review_reasons"] = ["Conflicting JSON field aliases require administrator review."]
            data["source_url"] = url
            data["source_type"] = "manual_import"
            data["retrieved_at"] = datetime.now(timezone.utc).isoformat()
            from ..content_classifier.model import safeguard
            data=safeguard(data)
            if data['content_classification']['decision']=='reject':data['record_status']='rejected'
            from ..catalogue_policy import normalize_status, blocker, verification_subject_hash, valid_evidence_url
            raw_status = (
                item.get("record_status")
                or item.get("verification_status")
                or item.get("status")
                or data.get("record_status")
                or structured.get("record_status")
                or structured.get("verification_status")
                or structured.get("status")
            )
            intended_status = normalize_status(raw_status)
            if data.get('content_classification', {}).get('decision') == 'reject':
                intended_status = 'rejected'

            name = name[:300]
            provider = str(normalized_fields.get("provider") or "").strip()[:300]
            normalized = lambda v: re.sub(r"\W", "", str(v or "").lower())
            from ..security import normalize_source_url
            def same_details(existing):
                details = normalized_fields.get('details_url')
                # A shared discovery page or general application portal is not identity.
                return bool(details and not urlparse(details).path.casefold().endswith('.pdf') and specific_url(details)
                            and existing.details_url
                            and normalize_source_url(details) == normalize_source_url(existing.details_url)
                            and normalized(existing.provider) == normalized(provider))
            matches = [
                s for s in db.scalars(select(Scholarship)).all()
                if (url and s.source_url == url and normalized(s.name) == normalized(name))
                or (normalized(s.name) == normalized(name) and normalized(s.provider) == normalized(provider))
                or same_details(s)
            ]
            row = next((s for s in matches if s.deleted_at is None), matches[0] if matches else None)

            required_candidate_fields = ("name", "provider", "description", "source_url")
            is_candidate = (
                all(normalized_fields.get(k) for k in required_candidate_fields)
                and normalized_fields.get("application_url")
                and not (data.get("field_conflicts") or normalized_fields.get("field_conflicts"))
            )
            default_review_status = "candidate" if is_candidate else "needs_review"

            target_status = default_review_status
            target_active = False
            target_evidence = None
            target_last_verified = None

            if intended_status == "rejected":
                target_status = "rejected"
            elif intended_status in ("demo", "archived"):
                target_status = intended_status
            elif intended_status == "candidate":
                target_status = "candidate"
            elif intended_status == "needs_review":
                target_status = "needs_review"
            elif intended_status == "verified":
                test_row = {"name": name, "source_url": url, "source_type": "manual_import", "data": data}
                negative = blocker(test_row)
                fields_for_validation = {
                    **data,
                    "name": name,
                    "provider": provider,
                    "description": str(item.get("description", "")),
                    "source_url": url,
                    "award_amount": data.get("award_amount"),
                    "award_amount_value": data.get("award_amount_value"),
                    "award_currency": data.get("award_currency"),
                }
                from ..eligibility import record_validation
                try:
                    val_result = record_validation(fields_for_validation, check_urls=False)
                    valid_record = val_result.get("valid", False)
                except (ValueError, TypeError, OverflowError):
                    valid_record = False
                has_conflicts = bool(data.get("field_conflicts") or normalized_fields.get("field_conflicts"))

                proof = None
                if not negative and valid_record and not has_conflicts:
                    existing_evidence = item.get("verification_evidence") or structured.get("verification_evidence")
                    if isinstance(existing_evidence, dict) and (
                        existing_evidence.get("source_checked") is True
                        and existing_evidence.get("reuse_rights_confirmed") is True
                        and bool(existing_evidence.get("reviewer_id"))
                        and isinstance(existing_evidence.get("note"), str)
                        and len(existing_evidence["note"].strip()) >= 20
                        and valid_evidence_url(existing_evidence.get("evidence_url"))
                    ):
                        proof = dict(existing_evidence)
                    elif (
                        item.get("source_checked") is True
                        and (item.get("reuse_rights_confirmed") is True or material.get("rights_confirmed") is True)
                        and item.get("education_eligibility_checked") is True
                        and len(str(item.get("verification_note") or material.get("note") or "").strip()) >= 20
                        and valid_evidence_url(item.get("evidence_url") or material.get("official_url") or url)
                    ):
                        note = str(item.get("verification_note") or material.get("note") or "").strip()
                        evidence_url = item.get("evidence_url") or material.get("official_url") or url
                        proof = {
                            "reviewer_id": current_user.id,
                            "source_checked": True,
                            "reuse_rights_confirmed": True,
                            "education_eligibility_checked": True,
                            "note": note,
                            "evidence_url": evidence_url,
                            "checked_at": datetime.now(timezone.utc).isoformat(),
                            "verified_fields": ["name", "scholarship_identity", "award_or_benefit", "source", "known_eligibility"],
                        }

                if proof:
                    target_status = "verified"
                    target_active = bool(item.get("active", True))
                    target_evidence = proof
                    target_last_verified = datetime.now(timezone.utc)
                else:
                    target_status = default_review_status
            if row:
                if row.deleted_at is not None:
                    rejected += 1
                    errors.append({"index": i, "error": "Matching scholarship was previously deleted; import cannot revive it"})
                    continue
                if row.data is not None and not isinstance(row.data, dict):
                    rejected += 1
                    errors.append(
                        {
                            "index": i,
                            "error": "Malformed legacy JSON requires explicit repair; original is preserved",
                        }
                    )
                    continue
                # Replace the JSON value, including its nested conflict list,
                # so SQLAlchemy persists the legacy value and typed projection together.
                current = dict(row.data or {})
                before_state = {"name": row.name, "provider": row.provider, "description": row.description,
                                "source_url": row.source_url, "data": current, "record_status": row.record_status,
                                "active": bool(row.active), "last_verified": row.last_verified.isoformat() if row.last_verified else None}
                conflicts = list(current.get("manual_import_conflicts") or [])
                current["manual_import_conflicts"] = conflicts
                changed = False
                for key, value in data.items():
                    if key in ("retrieved_at", "manual_material_review", "content_classification"):
                        continue
                    if value is not None and current.get(key) not in (None, "", value):
                        conflict = {"field": key, "existing": current.get(key), "imported": value, "source_url": url}
                        if conflict not in conflicts:
                            conflicts.append(conflict)
                            changed = True
                    elif value is not None and current.get(key) in (None, ""):
                        current[key] = value
                        changed = True
                if conflicts:
                    current["manual_import_conflicts"] = conflicts
                    current["review_reasons"] = list(dict.fromkeys([*(current.get("review_reasons") or []), "Conflicting imported values require administrator review."]))
                    row.record_status = "needs_review"
                    row.active = False
                    row.last_verified = None
                    row.verification_evidence = None
                if normalized_fields.get("field_conflicts"):
                    if current.get("field_conflicts") != normalized_fields["field_conflicts"]:
                        current["field_conflicts"] = normalized_fields["field_conflicts"]
                        changed = True
                    row.record_status = "needs_review"
                    row.active = False
                    row.last_verified = None
                    row.verification_evidence = None
                if changed or (intended_status and intended_status != row.record_status):
                    if not (conflicts or normalized_fields.get("field_conflicts")):
                        row.record_status = target_status
                        row.active = target_active
                        row.last_verified = target_last_verified
                    row.data = current
                    row.retrieved_at = datetime.now(timezone.utc)
                    db.flush()
                    if target_evidence and not (conflicts or normalized_fields.get("field_conflicts")):
                        target_evidence["subject_hash"] = verification_subject_hash(row)
                        row.verification_evidence = target_evidence
                    updated += 1
                    db.add(CatalogueManagementAudit(scholarship_id=row.id, actor_id=current_user.id,
                        operation="import_update", before_state=before_state,
                        after_state={"name": row.name, "provider": row.provider, "description": row.description,
                                     "source_url": row.source_url, "data": current, "record_status": row.record_status,
                                     "active": bool(row.active), "last_verified": row.last_verified.isoformat() if row.last_verified else None}, backup_path=str(backup)))
            else:
                row = Scholarship(
                    name=name,
                    provider=provider,
                    description=str(item.get("description", ""))[:5000],
                    data=data,
                    source_url=url,
                    source_type="manual_import",
                    retrieved_at=datetime.now(timezone.utc),
                    active=target_active,
                    record_status=target_status,
                    last_verified=target_last_verified,
                )
                db.add(row)
                db.flush()
                if target_evidence:
                    target_evidence["subject_hash"] = verification_subject_hash(row)
                    row.verification_evidence = target_evidence
                db.add(CatalogueManagementAudit(scholarship_id=row.id, actor_id=current_user.id,
                    operation="import_create", before_state=None,
                    after_state={"name": row.name, "provider": row.provider, "description": row.description,
                                 "source_url": row.source_url, "data": data, "record_status": row.record_status,
                                 "active": bool(row.active), "last_verified": row.last_verified.isoformat() if row.last_verified else None}, backup_path=str(backup)))
                imported += 1
    return jsonify(
        {
            "imported": imported,
            "updated": updated,
            "rejected": rejected,
            "errors": errors,
        }
    )


@bp.patch("/api/scholarships/<int:scholarship_id>/status")
def update_scholarship_status(scholarship_id):
    from .admin_review import perform_review
    from ..catalogue_policy import normalize_status

    body = request.get_json(silent=True)
    actions = {
        "verified": "approve",
        "rejected": "reject",
        "needs_review": "restore",
        "demo": "demo",
        "candidate": "candidate",
        "archived": "archived",
    }
    raw_status = body.get("status") if isinstance(body, dict) else None
    status = normalize_status(raw_status)
    if (
        not isinstance(body, dict)
        or not status
        or status not in actions
    ):
        return jsonify(
            {
                "error": "status must be demo, candidate, needs_review, verified, rejected or archived"
            }
        ), 400
    return perform_review(scholarship_id, actions[status], body)
