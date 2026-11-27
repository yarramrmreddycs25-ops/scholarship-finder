"""Backed-up direct administrator CRUD over the existing scholarship table."""

from contextlib import contextmanager
from datetime import date, datetime, timezone
import csv
import hashlib
import io
import json
import re
from urllib.parse import urlsplit

from sqlalchemy import select, text

from .catalogue_policy import blocker, valid_evidence_url, verification_subject_hash
from .config import BASE, DB_PATH
from .database import Session
from .eligibility import record_validation
from .models import CatalogueManagementAudit, Scholarship, ScholarshipChange
from .official_links import safe_url, specific_url
from .records import as_dict
from tools.backup import backup_database


TEXT_FIELDS = {
    "name": 300,
    "provider": 300,
    "description": 5000,
    "award_amount": 500,
    "award_currency": 20,
    "scholarship_type": 120,
    "eligibility_requirements": 5000,
    "academic_year": 80,
    "source_url": 2000,
    "details_url": 2000,
    "application_url": 2000,
}
LIST_FIELDS = {
    "education_levels": "study_levels",
    "eligible_courses": "eligible_courses",
    "eligible_years": "eligible_years",
    "eligible_states": "eligible_states",
    "eligible_categories": "eligible_categories",
    "required_documents": "required_documents",
}
NUMBER_FIELDS = {
    "award_amount_value": (0, None),
    "minimum_percentage": (0, 100),
    "minimum_cgpa": (0, None),
    "cgpa_scale": (0.000001, None),
    "maximum_income": (0, None),
}
DATE_FIELDS = ("opening_date", "deadline")
FIELD_KEYS = set(TEXT_FIELDS) | set(LIST_FIELDS) | set(NUMBER_FIELDS) | set(DATE_FIELDS)


class CatalogueInputError(ValueError):
    pass


def _parts(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        value = [part.strip() for part in value.split(";")]
    if not isinstance(value, (list, tuple)) or any(not isinstance(x, (str, int)) for x in value):
        raise CatalogueInputError("Eligibility lists must be text values separated by semicolons")
    cleaned = list(dict.fromkeys(str(x).strip() for x in value if str(x).strip()))
    return cleaned or None


def normalize_input(body):
    if not isinstance(body, dict):
        raise CatalogueInputError("Scholarship data must be an object")
    raw = body.get("data") if isinstance(body.get("data"), dict) else {}
    source = {**body, **raw}
    aliases = {
        "name": ("name", "scholarship_name", "title"),
        "provider": ("provider", "organization", "institution"),
        "award_amount": ("award_amount", "amount", "scholarship_amount", "benefit", "benefits", "award_description"),
        "award_currency": ("award_currency", "currency"),
        "source_url": ("source_url", "official_url", "website"),
        "details_url": ("details_url", "scholarship_details_url"),
        "application_url": ("application_url",),
        "eligibility_requirements": ("eligibility_requirements", "eligibility"),
    }
    conflicts = []
    for canonical, keys in aliases.items():
        seen = []
        for container_name, container in (("root", body), ("data", raw)):
            for alias in keys:
                value = container.get(alias)
                if value not in (None, "", []):
                    seen.append((container_name, alias, value))
        values = {str(value).strip().casefold() for _, _, value in seen}
        if len(values) > 1:
            conflicts.append({"field": canonical, "values": [{"location": f"{loc}.{key}", "value": str(value)[:500]} for loc,key,value in seen]})
        elif seen:
            source[canonical] = seen[0][2]
    result = {}
    for key, limit in TEXT_FIELDS.items():
        value = source.get(key)
        if value in (None, ""):
            result[key] = None if key not in ("name", "provider", "description") else ""
            continue
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise CatalogueInputError(f"{key} must be text")
        value = str(value).strip()
        if len(value) > limit:
            raise CatalogueInputError(f"{key} exceeds {limit} characters")
        result[key] = value
    result["field_conflicts"] = conflicts
    for key, alias in LIST_FIELDS.items():
        result[key] = _parts(source.get(key, source.get(alias)))
    for key, (minimum, maximum) in NUMBER_FIELDS.items():
        value = source.get(key)
        if value in (None, ""):
            result[key] = None
            continue
        if isinstance(value, bool):
            raise CatalogueInputError(f"{key} must be a number")
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise CatalogueInputError(f"{key} must be a number") from exc
        if not (minimum <= number and (maximum is None or number <= maximum)):
            raise CatalogueInputError(f"{key} is outside its supported range")
        result[key] = number
    for key in DATE_FIELDS:
        value = source.get(key)
        if value in (None, ""):
            result[key] = None
        else:
            try:
                result[key] = date.fromisoformat(str(value)).isoformat()
            except (TypeError, ValueError) as exc:
                raise CatalogueInputError(f"{key} must use YYYY-MM-DD format") from exc
    if result["minimum_cgpa"] is not None:
        if result["cgpa_scale"] is None:
            raise CatalogueInputError("cgpa_scale is required when a minimum CGPA is entered")
        if result["minimum_cgpa"] > result["cgpa_scale"]:
            raise CatalogueInputError("minimum_cgpa cannot exceed cgpa_scale")
    for key in ("source_url", "details_url", "application_url"):
        url = result[key]
        if url and not safe_url(url):
            raise CatalogueInputError(f"{key} must be a safe public HTTP(S) URL")
    if result["opening_date"] and result["deadline"] and result["opening_date"] > result["deadline"]:
        raise CatalogueInputError("opening_date cannot be after deadline")
    return result


def validation_errors(data, active):
    errors = []
    if len(data["name"].strip()) < 4 or data["name"].strip().casefold() in ("home", "about", "contact", "apply now", "scholarship"):
        errors.append("A meaningful scholarship name is required")
    if not data["source_url"]:
        errors.append("Official source URL is required")
    if data.get("field_conflicts"):
        errors.append("Conflicting source fields need administrator review")
    # Retain the common structural validator while allowing an unpublished
    # application URL to remain explicitly unknown.
    checked = {
        "name": data["name"], "provider": data["provider"], "description": data["description"],
        "source_url": data["source_url"], "application_url": data["application_url"],
        "deadline": data["deadline"], "amount_value": data["award_amount_value"],
        "amount": data["award_amount"], "benefit": data["award_amount"], "minimum_percentage": data["minimum_percentage"],
        "minimum_cgpa": data["minimum_cgpa"], "maximum_income": data["maximum_income"],
        "eligible_courses": data["eligible_courses"], "eligible_states": data["eligible_states"],
        "eligible_categories": data["eligible_categories"], "required_documents": data["required_documents"],
    }
    result = record_validation(checked, check_urls=False)
    if active and result["missing_fields"]:
        errors.append("Required evidence missing: " + ", ".join(result["missing_fields"]))
    if result["suspicious_fields"]:
        errors.append("Suspicious values: " + ", ".join(result["suspicious_fields"]))
    return errors


def _is_active(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.casefold() in ("true", "1", "yes", "active"):
        return True
    if isinstance(value, str) and value.casefold() in ("false", "0", "no", "inactive", ""):
        return False
    if value in (0, 1):
        return bool(value)
    raise CatalogueInputError("active must be true or false")


def _verify_evidence(body, data, actor_id):
    if body.get("source_checked") is not True or body.get("reuse_rights_confirmed") is not True:
        raise CatalogueInputError("Activation requires administrator confirmation of official source facts and applicable reuse rights")
    if body.get("education_eligibility_checked") is not True:
        raise CatalogueInputError("Activation requires confirmation that known eligibility details were checked and missing criteria remain unknown")
    evidence_url = str(body.get("evidence_url") or data["details_url"] or data["source_url"] or "")
    note = str(body.get("verification_note") or "").strip()
    if not valid_evidence_url(evidence_url):
        raise CatalogueInputError("A safe official evidence URL is required to activate a scholarship")
    if len(note) < 20:
        raise CatalogueInputError("A verification note of at least 20 characters is required to activate a scholarship")
    return {
        "reviewer_id": actor_id,
        "source_checked": True,
        "reuse_rights_confirmed": True,
        "note": note[:4000],
        "evidence_url": evidence_url,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "verified_fields": ["name", "scholarship_identity", "award_or_benefit", "source", "known_eligibility"],
    }


@contextmanager
def write_transaction():
    """Take an online backup before one locked write and verify SQLite after it."""
    db = Session()
    backup = None
    try:
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        backup_root = (BASE / "private_backups" / "task21" / "operations") if DB_PATH.parent == BASE else (DB_PATH.parent / ".db-operation-backups")
        backup = backup_database(DB_PATH, backup_root)
        yield db, backup
        db.flush()
        conn = db.connection().exec_driver_sql
        if conn("PRAGMA integrity_check").scalar() != "ok":
            raise RuntimeError("SQLite integrity check failed; transaction rolled back")
        if conn("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("SQLite foreign-key check failed; transaction rolled back")
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def _state(row):
    if row is None:
        return None
    return {
        "id": row.id, "name": row.name, "provider": row.provider,
        "description": row.description, "source_url": row.source_url,
        "details_url": row.details_url, "application_url": row.application_url,
        "record_status": row.record_status, "active": bool(row.active),
        "deleted_at": row.deleted_at.isoformat() if row.deleted_at else None,
        "last_verified": row.last_verified.isoformat() if row.last_verified else None,
        "data": row.data if isinstance(row.data, dict) else {},
    }


def _key(value):
    return re.sub(r"\W", "", str(value or "").casefold())


def _find_duplicate(db, data, exclude_id=None):
    details = data.get("details_url")
    from .security import normalize_source_url
    wanted_url = normalize_source_url(details) if details else None
    for row in db.scalars(select(Scholarship).order_by(Scholarship.id)):
        if exclude_id is not None and row.id == exclude_id:
            continue
        if _key(row.name) == _key(data["name"]) and _key(row.provider) == _key(data["provider"]):
            return row
        # One guideline PDF can document several distinct named schemes/tracks.
        # Its URL alone is not a unique scholarship identifier.
        if wanted_url and not urlsplit(wanted_url).path.casefold().endswith('.pdf') and row.details_url and normalize_source_url(row.details_url) == wanted_url:
            return row
    return None


def activation_reasons(row, rows=None):
    """Return concrete publication blockers without treating unknown optional fields as failures."""
    item = as_dict(row)
    try:
        data = normalize_input({**(item.get("normalized_fields") or {}), **(item.get("data") or {}),
                                "name": row.name, "provider": row.provider, "description": row.description,
                                "source_url": row.source_url, "details_url": row.details_url,
                                "application_url": row.application_url})
        reasons = validation_errors(data, active=True)
    except CatalogueInputError as exc:
        # Existing malformed/demo rows must remain inspectable in the queue.
        # Keep strict write validation and explain the repair instead of failing
        # the entire read-only management listing.
        reasons = ['Stored fields require correction: ' + str(exc)]
    negative = blocker(row)
    if negative:
        reasons.append(negative[2])
    from .catalogue_policy import independently_reviewed
    if row.record_status != "verified":
        reasons.append(f"Record status is {row.record_status}; an administrator must verify it after review.")
    if not row.last_verified or not independently_reviewed(row):
        reasons.append("Current independent source, reuse-rights and known-eligibility review is missing or stale.")
    if row.deadline and row.deadline < date.today():
        reasons.append("Application status is closed because the recorded deadline passed; verification may remain current.")
    if rows:
        duplicate = next((other for other in rows if other.id != row.id and
                          (_key(other.name) == _key(row.name) and _key(other.provider) == _key(row.provider) or
                           row.details_url and other.details_url and not urlsplit(row.details_url).path.casefold().endswith('.pdf') and _key(other.details_url) == _key(row.details_url))), None)
        if duplicate:
            reasons.append(f"Possible duplicate of record {duplicate.id}; resolve the duplicate review first.")
    if row.record_status != 'verified':
        reasons.extend((row.data if isinstance(row.data, dict) else {}).get('review_reasons') or [])
    return list(dict.fromkeys(reasons))


def _payload(data):
    result = {key: data.get(key) for key in FIELD_KEYS}
    result["field_conflicts"] = data.get("field_conflicts") or []
    result["scholarship_type"] = data.get("scholarship_type")
    result["eligibility_requirements"] = data.get("eligibility_requirements")
    result["academic_year"] = data.get("academic_year")
    result["source_type"] = "admin_database"
    result["missing_information"] = {
        key: "not_published" for key in (
            "award_amount", "award_amount_value", "education_levels", "eligible_courses",
            "eligible_years", "eligible_states", "eligible_categories", "minimum_percentage",
            "minimum_cgpa", "cgpa_scale", "maximum_income", "required_documents",
            "opening_date", "deadline", "application_url",
        ) if data.get(key) in (None, "", [])
    }
    return result


def _audit(db, row, actor_id, operation, before, backup):
    db.add(CatalogueManagementAudit(
        scholarship_id=row.id, actor_id=actor_id, operation=operation,
        before_state=before, after_state=_state(row), backup_path=str(backup),
    ))


def _change_log(db, row, before, after):
    for key in sorted(set(before or {}) | set(after or {})):
        if (before or {}).get(key) != (after or {}).get(key):
            db.add(ScholarshipChange(
                scholarship_id=row.id, field=key, before_value=(before or {}).get(key),
                after_value=(after or {}).get(key), source_url=after.get("source_url") if after else None,
            ))


def save_one(db, backup, body, actor_id, *, scholarship_id=None, allow_duplicate=False):
    data = normalize_input(body)
    active = _is_active(body.get("active", False))
    if data.get("field_conflicts") and active:
        active = False
    errors = validation_errors(data, active)
    if active:
        negative = blocker({"name": data["name"], "source_url": data["source_url"],
                            "source_type": "admin_database", "record_status": "needs_review",
                            "data": _payload(data)})
        if negative:
            errors.append(negative[2])
        # Fail early before writing. Evidence is stored against the final row
        # hash immediately below; the details endpoint is never used as an apply URL.
        if body.get("source_checked") is not True or body.get("reuse_rights_confirmed") is not True:
            errors.append("Active records require source and reuse-rights confirmation")
        if body.get("education_eligibility_checked") is not True:
            errors.append("Active records require confirmation of published education eligibility")
        if len(str(body.get("verification_note") or "").strip()) < 20:
            errors.append("Active records require a verification note of at least 20 characters")
        evidence_url = body.get("evidence_url") or data["details_url"] or data["source_url"]
        if not valid_evidence_url(str(evidence_url or "")):
            errors.append("Active records require a safe evidence URL")
    if errors:
        raise CatalogueInputError("; ".join(dict.fromkeys(errors)))
    duplicate = _find_duplicate(db, data, exclude_id=scholarship_id)
    if duplicate and not allow_duplicate:
        raise CatalogueInputError(f"Duplicate scholarship exists as record {duplicate.id}")
    row = db.get(Scholarship, scholarship_id) if scholarship_id is not None else None
    if scholarship_id is not None and row is None:
        raise LookupError("Scholarship not found")
    if row is not None and row.deleted_at is not None:
        raise CatalogueInputError("Deleted scholarships cannot be edited or reactivated")
    before = _state(row) if row else None
    prior_data = row.data if row and isinstance(row.data, dict) else {}
    if row and not isinstance(row.data, dict):
        raise CatalogueInputError("Malformed legacy JSON must be repaired through the protected correction workflow")
    packed = _payload(data)
    if isinstance(body.get("manual_material_review"), dict):
        packed["manual_material_review"] = body["manual_material_review"]
    row_data = {**prior_data, **packed}
    if row is None:
        row = Scholarship(
            name=data["name"], provider=data["provider"], description=data["description"],
            source_url=data["source_url"], data=row_data, source_type="admin_database",
            retrieved_at=datetime.now(timezone.utc), active=active,
        )
        db.add(row)
        db.flush()
    else:
        row.name, row.provider, row.description = data["name"], data["provider"], data["description"]
        row.source_url, row.data, row.source_type = data["source_url"], row_data, "admin_database"
        row.retrieved_at = datetime.now(timezone.utc)
        row.active = active
    from .catalogue_policy import normalize_status
    raw_status = (
        body.get("record_status")
        or body.get("verification_status")
        or body.get("status")
        or (body.get("data") if isinstance(body.get("data"), dict) else {}).get("record_status")
        or (body.get("data") if isinstance(body.get("data"), dict) else {}).get("verification_status")
        or (body.get("data") if isinstance(body.get("data"), dict) else {}).get("status")
    )
    intended_status = normalize_status(raw_status)

    if intended_status == "rejected":
        row.record_status = "rejected"
        row.active = False
        row.last_verified = None
        row.verification_evidence = None
    elif intended_status == "verified" or active:
        is_verified = False
        evidence_url = body.get("evidence_url") or data["details_url"] or data["source_url"]
        evidence = body.get("verification_evidence") or (body.get("data") if isinstance(body.get("data"), dict) else {}).get("verification_evidence")
        proof = None
        if isinstance(evidence, dict) and (
            evidence.get("source_checked") is True
            and evidence.get("reuse_rights_confirmed") is True
            and bool(evidence.get("reviewer_id"))
            and isinstance(evidence.get("note"), str)
            and len(evidence["note"].strip()) >= 20
            and valid_evidence_url(evidence.get("evidence_url"))
        ):
            proof = dict(evidence)
            is_verified = True
        elif (
            body.get("source_checked") is True
            and body.get("reuse_rights_confirmed") is True
            and body.get("education_eligibility_checked") is True
            and len(str(body.get("verification_note") or "").strip()) >= 20
            and valid_evidence_url(str(evidence_url or ""))
        ):
            proof = _verify_evidence(body, data, actor_id)
            is_verified = True

        negative = blocker({"name": data["name"], "source_url": data["source_url"],
                            "source_type": "admin_database", "record_status": "needs_review",
                            "data": _payload(data)})
        errs = validation_errors(data, active=True)

        if is_verified and proof and not negative and not errs:
            row.record_status = "verified"
            row.last_verified = datetime.now(timezone.utc)
            row.active = active
            db.flush()
            proof["subject_hash"] = verification_subject_hash(row)
            row.verification_evidence = proof
        else:
            row.record_status = "needs_review"
            row.verification_evidence = None
            row.last_verified = None
            row.active = False
    elif intended_status in ("candidate", "demo", "archived"):
        row.record_status = intended_status
        row.active = False
        row.verification_evidence = None
        row.last_verified = None
    else:
        row.last_verified = datetime.now(timezone.utc) if active else None
        row.record_status = "verified" if active else "needs_review"
        row.verification_evidence = None
    row.status_changed_at = datetime.now(timezone.utc)
    db.flush()
    after = _state(row)
    _change_log(db, row, before, after)
    _audit(db, row, actor_id, "create" if before is None else "update", before, backup)
    return row


def list_scholarships(query="", active=None, status=None):
    with Session() as db:
        stmt = select(Scholarship)
        rows = db.scalars(stmt.order_by(Scholarship.name, Scholarship.id)).all()
        needle = str(query or "").strip().casefold()
        matching_rows = [row for row in rows if not needle or needle in " ".join((row.name, row.provider, row.description)).casefold()]
        if status:
            from .catalogue_policy import canonical_status_targets
            targets = canonical_status_targets([status] if isinstance(status, str) else status)
            if targets:
                matching_rows = [row for row in matching_rows if row.record_status in targets]
        if active is not None:
            matching_rows = [row for row in matching_rows if bool(row.active) is bool(active)]
        result = [as_dict(row) for row in matching_rows]
        for row, item in zip(matching_rows, result):
            item["activation_reasons"] = activation_reasons(row, rows)
        return result


def bulk_rows(body, csv_text=None):
    if csv_text is not None:
        try:
            rows = list(csv.DictReader(io.StringIO(csv_text)))
            for row in rows:
                for key in ("active", "source_checked", "reuse_rights_confirmed", "education_eligibility_checked"):
                    if row.get(key) is not None:
                        row[key] = _is_active(row[key])
            return rows
        except csv.Error as exc:
            raise CatalogueInputError("CSV could not be read") from exc
    rows = next((body[key] for key in ("records", "scholarships", "candidates") if isinstance(body, dict) and isinstance(body.get(key), list)), body if isinstance(body, list) else None)
    if not isinstance(rows, list) or len(rows) > 1000:
        raise CatalogueInputError("Provide up to 1,000 JSON scholarship records or a CSV file")
    return rows


def bulk_import(rows, actor_id):
    results = {"imported": 0, "duplicates": 0, "rejected": 0, "errors": [], "items": []}
    with write_transaction() as (db, backup):
        for index, body in enumerate(rows, start=1):
            try:
                row_body = dict(body)
                if "active" not in row_body:
                    row_body["active"] = False
                row = save_one(db, backup, row_body, actor_id)
            except (CatalogueInputError, LookupError) as exc:
                code = "duplicate" if str(exc).startswith("Duplicate scholarship exists") else "invalid"
                results["duplicates" if code == "duplicate" else "rejected"] += 1
                results["errors"].append({"row": index, "code": code, "error": str(exc)})
                continue
            results["imported"] += 1
            results["items"].append({"row": index, "id": row.id, "active": row.active})
    results["backup"] = str(backup)
    return results


def set_active(scholarship_id, active, actor_id):
    with write_transaction() as (db, backup):
        row = db.get(Scholarship, scholarship_id)
        if row is None:
            raise LookupError("Scholarship not found")
        if row.deleted_at is not None:
            raise CatalogueInputError("Deleted scholarships cannot be activated or deactivated")
        before = _state(row)
        if active:
            from .catalogue_policy import independently_reviewed
            negative = blocker(row)
            if negative:
                raise CatalogueInputError(negative[2])
            if row.record_status != "verified" or not row.last_verified or not row.verification_evidence:
                raise CatalogueInputError("Only a currently verified administrator-managed record can be activated")
            if not independently_reviewed(row):
                raise CatalogueInputError("Current source verification evidence is missing or stale")
            data = normalize_input({**(row.data or {}), "name": row.name, "provider": row.provider,
                                   "description": row.description, "source_url": row.source_url,
                                   "details_url": row.details_url, "application_url": row.application_url})
            errors = validation_errors(data, active=True)
            duplicate = _find_duplicate(db, data, exclude_id=row.id)
            if duplicate:
                errors.append(f"Possible duplicate of record {duplicate.id}; resolve it before activation")
            if errors:
                raise CatalogueInputError("Cannot activate: " + "; ".join(errors))
        row.active = bool(active)
        row.retrieved_at = datetime.now(timezone.utc)
        after = _state(row)
        _change_log(db, row, before, after)
        _audit(db, row, actor_id, "activate" if active else "deactivate", before, backup)
        db.flush()
        return as_dict(row), str(backup)


def permanently_delete_scholarship(scholarship_id, actor_id):
    with write_transaction() as (db, backup):
        row = db.get(Scholarship, scholarship_id)
        if row is None:
            raise LookupError("Scholarship not found")
        # Non-reversible reference hash for minimal audit trail
        fp = str(getattr(row, "fingerprint", "") or "")
        ref_hash = hashlib.sha256(fp.encode("utf-8")).hexdigest()[:16] if fp else None

        # 1. Clean up student notifications and saved links referencing this scholarship
        db.execute(text("DELETE FROM saved WHERE scholarship_id=:sid"), {"sid": scholarship_id})
        db.execute(text("DELETE FROM notifications WHERE scholarship_id=:sid"), {"sid": scholarship_id})
        try:
            db.execute(text("UPDATE email_notifications SET scholarship_id=NULL WHERE scholarship_id=:sid"), {"sid": scholarship_id})
        except Exception:
            pass

        # 2. Detach student application history so the student's personal submission is retained
        db.execute(text("UPDATE applications SET deleted_scholarship_id=scholarship_id, scholarship_id=NULL WHERE scholarship_id=:sid"), {"sid": scholarship_id})

        # 3. Clean up scholarship-specific operational and link tables
        for table in (
            "scholarship_changes",
            "catalogue_audit_entries",
            "official_links",
            "official_link_audit",
            "collection_identities",
        ):
            db.execute(text(f"DELETE FROM {table} WHERE scholarship_id=:sid"), {"sid": scholarship_id})

        # 4. Remove prior detailed audit entries that hold scholarship contents
        db.execute(text("DELETE FROM catalogue_management_audit WHERE scholarship_id=:sid"), {"sid": scholarship_id})

        # 5. Record minimal deletion audit event (no full content, no sensitive student info)
        now = datetime.now(timezone.utc)
        minimal_ref = json.dumps({"deleted_scholarship_id": scholarship_id, "reference_hash": ref_hash})
        db.execute(
            text(
                "INSERT INTO catalogue_management_audit (scholarship_id, actor_id, operation, before_state, after_state, backup_path, created_at) "
                "VALUES (:sid, :actor, 'permanent_delete', :before, NULL, :backup, :now)"
            ),
            {
                "sid": scholarship_id,
                "actor": str(actor_id or "system"),
                "before": minimal_ref,
                "backup": str(backup),
                "now": now,
            },
        )

        # 6. Permanently delete the scholarship row from SQLite
        db.delete(row)
        db.flush()
        if db.get(Scholarship, scholarship_id) is not None:
            raise RuntimeError("Scholarship row remains after permanent deletion")
        return {"id": scholarship_id, "deleted": True, "permanent": True}, str(backup)

