"""Administrator-only queue, source-evidence inspection and audited decisions."""

import json
from contextlib import closing
from datetime import datetime, timezone
from flask import jsonify, request, send_from_directory
from flask_login import current_user

from ..catalogue_audit import connect, row_hash, review_record, dry_run
from ..catalogue_policy import classification, catalogue_stats, independently_reviewed
from ..config import BASE, DB_PATH
from ..database import Session
from ..eligibility import record_validation
from ..models import Scholarship
from ..official_links import actions as official_link_actions
from ..records import as_dict
from .blueprint import bp


def perform_review(scholarship_id, action, body):
    try:
        result = review_record(DB_PATH, scholarship_id, action, current_user.id, body)
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409
    with Session() as db:
        row = db.get(Scholarship, scholarship_id)
        return jsonify({**as_dict(row), "audit_run_id": result["run_id"]})


@bp.get("/admin/review")
def admin_review_page():
    return send_from_directory(BASE, "admin_review.html")


@bp.get("/admin/review.js")
def admin_review_script():
    return send_from_directory(BASE, "admin_review.js")


@bp.get("/api/admin/scholarships")
def admin_scholarships():
    from .scholarships import scholarships

    return scholarships(include_review=True)


@bp.get("/api/admin/scholarships/facets")
def admin_scholarship_facets():
    from .scholarships import scholarship_facets

    return scholarship_facets(include_review=True)


@bp.get("/api/admin/scholarships/<int:scholarship_id>")
def admin_scholarship_detail(scholarship_id):
    from sqlalchemy import text

    with Session() as db:
        db.connection().exec_driver_sql("BEGIN")
        row = db.get(Scholarship, scholarship_id)
        if not row:
            return jsonify({"error": "Scholarship not found"}), 404
        item = as_dict(row)
        raw = (
            db.execute(
                text("SELECT * FROM scholarships WHERE id=:id"), {"id": scholarship_id}
            )
            .mappings()
            .one()
        )
        entries = (
            db.execute(
                text(
                    "SELECT e.*,r.actor,r.operation,r.created_at FROM catalogue_audit_entries e JOIN catalogue_audit_runs r ON e.run_id=r.id WHERE e.scholarship_id=:id ORDER BY e.id DESC"
                ),
                {"id": scholarship_id},
            )
            .mappings()
            .all()
        )
        history = [
            {
                **dict(e),
                "before_state": json.loads(e["before_state"]),
                "after_state": json.loads(e["after_state"]),
            }
            for e in entries
        ]
        from ..link_review import rows as link_rows, links_hash
        with closing(connect(DB_PATH)) as links_db:
            link_reviews=link_rows(links_db,scholarship_id)
        validation = record_validation(item, check_urls=False)
        blockers = []
        if validation['missing_fields']:
            blockers.append('Required record fields missing: ' + ', '.join(validation['missing_fields']))
        if validation['suspicious_fields']:
            blockers.append('Record fields need correction: ' + ', '.join(validation['suspicious_fields']))
        if row.record_status != 'verified':
            blockers.append(f'Record status is {row.record_status}; independent administrator approval is required.')
        if not row.last_verified or not independently_reviewed(row):
            blockers.append('Current independent source verification evidence is missing or stale.')
        unknown_fields = item.get('missing_information') or item.get('normalized_fields', {}).get('missing_information') or {}
        informational_unknowns = [f'{field}: {str(reason).replace("_", " ")}.' for field, reason in sorted(unknown_fields.items())]
        link_actions = official_link_actions(item, link_reviews)
        if item.get('deadline'):
            from ..eligibility import parse_date
            deadline = parse_date(item['deadline'])
            if deadline and deadline < datetime.now(timezone.utc).date():
                informational_unknowns.append(f"Application status: closed (deadline passed {deadline.isoformat()}); verification can remain current.")
        return jsonify(
            {
                **item,
                'content': {key: getattr(row, key) for key in ('name', 'provider', 'description', 'source_url', 'data')},
                'content_history': [dict(entry) for entry in db.execute(text('SELECT * FROM scholarship_changes WHERE scholarship_id=:id ORDER BY id DESC'), {'id': scholarship_id}).mappings().all()],
                'link_reviews':link_reviews,
                'publication_blockers': list(dict.fromkeys(blockers)),
                'unknown_information': informational_unknowns,
                'structural_validation': validation,
                'official_link_actions': link_actions,
                'expected_links_hash':links_hash(link_reviews),
                "expected_hash": row_hash(dict(raw)),
                "classification": classification(dict(raw)),
                "audit_history": history,
            }
        )


@bp.patch("/api/admin/scholarships/<int:scholarship_id>/review")
def admin_scholarship_decision(scholarship_id):
    body = request.get_json(silent=True)
    if (
        not isinstance(body, dict)
        or not isinstance(body.get("expected_hash"), str)
        or len(body["expected_hash"]) != 64
    ):
        return jsonify(
            {"error": "Inspect the record first and provide its expected_hash"}
        ), 400
    return perform_review(scholarship_id, body.get("action"), body)


@bp.get("/api/admin/catalogue-audit")
def admin_catalogue_audit():
    return jsonify(dry_run(DB_PATH))


@bp.get("/api/admin/scholarships/review-counts")
def admin_scholarship_review_counts():
    from sqlalchemy import func, select
    with Session() as db:
        grouped = dict(db.execute(
            select(Scholarship.record_status, func.count(Scholarship.id)).group_by(Scholarship.record_status)
        ).all())
    return jsonify({
        "needs_review": grouped.get("needs_review", 0) + grouped.get("candidate", 0),
        "verified": grouped.get("verified", 0),
        "rejected": grouped.get("rejected", 0),
    })


@bp.patch('/api/admin/scholarships/<int:scholarship_id>/content')
def admin_correct_content(scholarship_id):
    from ..catalogue_edit import correct_content
    try:
        result = correct_content(DB_PATH, scholarship_id, 'admin:' + current_user.id,
                                 request.get_json(silent=True))
    except LookupError as exc:
        return jsonify({'error': str(exc)}), 404
    except (ValueError, TypeError) as exc:
        return jsonify({'error': str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({'error': str(exc)}), 409
    return jsonify(result)


@bp.get("/api/catalogue/stats")
def catalogue_statistics():
    with Session() as db:
        from sqlalchemy import select

        return jsonify(catalogue_stats(db.scalars(select(Scholarship)).all()))
