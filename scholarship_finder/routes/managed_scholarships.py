"""Simple admin CRUD for scholarships stored in the existing SQLite catalogue."""

from flask import abort, jsonify, request, send_from_directory
from flask_login import current_user
from sqlalchemy import select

from ..config import BASE
from ..database import Session
from ..managed_catalogue import (
    CatalogueInputError,
    bulk_import,
    bulk_rows,
    list_scholarships,
    save_one,
    set_active,
    permanently_delete_scholarship,
    write_transaction,
)
from ..models import CatalogueManagementAudit, Scholarship
from ..records import as_dict
from .blueprint import bp


@bp.get("/admin/scholarships")
def managed_scholarships_page():
    if not current_user.is_authenticated:
        abort(401)
    if current_user.role != "admin":
        abort(403)
    return send_from_directory(BASE, "admin_scholarships.html")


@bp.get("/admin/scholarships.js")
def managed_scholarships_script():
    if not current_user.is_authenticated:
        abort(401)
    if current_user.role != "admin":
        abort(403)
    return send_from_directory(BASE, "admin_scholarships.js")


@bp.get("/api/admin/managed-scholarships")
def managed_scholarships_list():
    active = request.args.get("active")
    if active in ("1", "true"):
        active = True
    elif active in ("0", "false"):
        active = False
    else:
        active = None
    status = request.args.get("status") or request.args.get("verification_status") or request.args.get("record_status")
    from ..catalogue_policy import management_stats
    with Session() as db:
        counts = management_stats(db.scalars(select(Scholarship)).all())
    return jsonify({"items": list_scholarships(request.args.get("q", ""), active, status=status), "counts": counts})


@bp.get("/api/admin/managed-scholarships/<int:scholarship_id>")
def managed_scholarship_detail(scholarship_id):
    with Session() as db:
        row = db.get(Scholarship, scholarship_id)
        if not row:
            return jsonify({"error": "Scholarship not found"}), 404
        history = db.scalars(
            select(CatalogueManagementAudit)
            .where(CatalogueManagementAudit.scholarship_id == scholarship_id)
            .where(CatalogueManagementAudit.operation != "permanent_delete")
            .order_by(CatalogueManagementAudit.created_at.desc())
        ).all()
        return jsonify({
            "item": as_dict(row),
            "history": [{
                "operation": event.operation,
                "actor_id": event.actor_id,
                "before": event.before_state,
                "after": event.after_state,
                "created_at": event.created_at.isoformat(),
                "backup_path": event.backup_path,
            } for event in history],
        })


@bp.post("/api/admin/managed-scholarships")
def managed_scholarship_create():
    body = request.get_json(silent=True)
    try:
        with write_transaction() as (db, backup):
            row = save_one(db, backup, body, current_user.id)
            result = {"item": as_dict(row), "backup": str(backup)}
    except CatalogueInputError as exc:
        status = 409 if str(exc).startswith("Duplicate scholarship exists") else 400
        return jsonify({"error": str(exc)}), status
    return jsonify(result), 201


@bp.put("/api/admin/managed-scholarships/<int:scholarship_id>")
@bp.patch("/api/admin/managed-scholarships/<int:scholarship_id>")
def managed_scholarship_update(scholarship_id):
    body = request.get_json(silent=True)
    try:
        with write_transaction() as (db, backup):
            row = save_one(db, backup, body, current_user.id, scholarship_id=scholarship_id)
            result = {"item": as_dict(row), "backup": str(backup)}
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except CatalogueInputError as exc:
        status = 409 if str(exc).startswith("Duplicate scholarship exists") else 400
        return jsonify({"error": str(exc)}), status
    return jsonify(result)


@bp.patch("/api/admin/managed-scholarships/<int:scholarship_id>/active")
def managed_scholarship_active(scholarship_id):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("active"), bool):
        return jsonify({"error": "active must be boolean"}), 400
    try:
        item, backup = set_active(scholarship_id, body["active"], current_user.id)
        if body["active"]:
            try:
                from ..notification_engine import scan_and_notify_new_matches
                from ..database import Session
                with Session() as db:
                    scan_and_notify_new_matches(db, scholarship_id)
            except Exception as exc:
                pass
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except CatalogueInputError as exc:
        return jsonify({"error": str(exc)}), 409
    return jsonify({"item": item, "backup": backup})


@bp.delete("/api/admin/managed-scholarships/<int:scholarship_id>")
def managed_scholarship_delete(scholarship_id):
    try:
        item, backup = permanently_delete_scholarship(scholarship_id, current_user.id)
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except CatalogueInputError as exc:
        return jsonify({"error": str(exc)}), 409
    return jsonify({"id": item["id"], "deleted": True, "permanent": True, "backup": backup})


@bp.post("/api/admin/managed-scholarships/import")
def managed_scholarships_import():
    try:
        if request.files:
            upload = request.files.get("file")
            if not upload or not upload.filename:
                raise CatalogueInputError("Choose a JSON or CSV file")
            if upload.content_length and upload.content_length > 2 * 1024 * 1024:
                raise CatalogueInputError("Import files must be no larger than 2 MB")
            raw = upload.stream.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise CatalogueInputError("Import files must be no larger than 2 MB")
            try:
                content = raw.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise CatalogueInputError("Import file must use UTF-8 encoding") from exc
            if upload.filename.casefold().endswith(".csv"):
                rows = bulk_rows({}, csv_text=content)
            elif upload.filename.casefold().endswith(".json"):
                import json
                rows = bulk_rows(json.loads(content))
            else:
                raise CatalogueInputError("Use a .json or .csv file")
        else:
            rows = bulk_rows(request.get_json(silent=True))
        return jsonify(bulk_import(rows, current_user.id))
    except (CatalogueInputError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400


@bp.get("/api/admin/expiry/status")
def admin_expiry_status():
    if not current_user.is_authenticated:
        abort(401)
    if current_user.role != "admin":
        abort(403)
    from ..expiry import get_expiry_stats
    return jsonify(get_expiry_stats())


@bp.post("/api/admin/expiry/run")
def admin_expiry_run():
    if not current_user.is_authenticated:
        abort(401)
    if current_user.role != "admin":
        abort(403)
    body = request.get_json(silent=True) or {}
    dry_run = bool(body.get("dry_run", True))
    if not dry_run and not body.get("confirmed"):
        return jsonify({"error": "Live permanent deletion requires explicit confirmation."}), 400
    from ..expiry import check_and_purge_expired_scholarships
    result = check_and_purge_expired_scholarships(dry_run=dry_run, actor_id=current_user.id)
    return jsonify(result)


@bp.post("/api/admin/expiry/toggle")
def admin_expiry_toggle():
    if not current_user.is_authenticated:
        abort(401)
    if current_user.role != "admin":
        abort(403)
    body = request.get_json(silent=True) or {}
    enabled = bool(body.get("enabled", False))
    confirmation = str(body.get("confirmation", "")).strip()
    if enabled and confirmation != "CONFIRM_TOGGLE":
        return jsonify({"error": "Enabling automatic live deletion requires confirmation 'CONFIRM_TOGGLE'."}), 400
    from ..expiry import set_auto_deletion_enabled
    result = set_auto_deletion_enabled(enabled, actor_id=current_user.id)
    return jsonify(result)

