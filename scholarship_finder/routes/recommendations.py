from __future__ import annotations
from pathlib import Path
from ..config import BASE
from datetime import datetime
import json
from flask import jsonify
from flask import request
from sqlalchemy import select
from datetime import timezone
from ..models import Profile, Scholarship
from ..database import Session
from ..eligibility import clean_profile, criteria_comparison, deadline_status
from ..eligibility_rules import filter_check, period_label
from ..records import as_dict
from ..recommendations import model_status, predict, train_model
from ..profiles import current_profile, get_profile_id
from .blueprint import bp
from ..access import catalogue_visible, model_summary, is_admin
from ..deadline_filter import active_deadline_filter, enrich_deadline_status, today_ist
import logging

logger = logging.getLogger("scholarpath.recommendations")


def catalogue_items(db, today=None):
    """Return all publicly visible, non-expired verified scholarships.

    Defence-in-depth filtering applied at two levels:
    1. SQL WHERE clause excludes known-expired deadlines (deadline < today) at
       the database level — fast and cannot be bypassed by in-process logic.
    2. ``catalogue_visible()`` enforces the full publication-policy checklist
       (independent review, minimum evidence, not discontinued, etc.).
    3. ``is_scholarship_open()`` provides a final in-process guard using the
       centralized deadline_filter module.

    Scholarships with unknown/missing deadlines (UNKNOWN) are retained because
    their application window may still be open; they are labelled accordingly.
    """
    from ..deadline_filter import is_scholarship_open
    _today = today or today_ist()
    stmt = select(Scholarship).where(
        Scholarship.deleted_at.is_(None),
        Scholarship.active.is_(True),
        Scholarship.record_status == "verified",
        Scholarship.last_verified.is_not(None),
    )
    # Level 1: SQL-level deadline filter — excludes scholarships whose
    # deadline is set AND has provably passed (EXPIRED). NULL deadline rows
    # (UNKNOWN) are retained to avoid silently hiding open scholarships.
    stmt = active_deadline_filter(stmt, Scholarship, today=_today)
    items = []
    for row in db.scalars(stmt).all():
        if not catalogue_visible(row):
            continue
        item = as_dict(row)
        # Level 3: in-process guard for provider-explicit closures and any
        # deadline values stored in the JSON data payload (not the column).
        if not is_scholarship_open(item, today=_today):
            logger.debug(
                "catalogue_items: excluding expired/closed scholarship id=%s name=%r deadline=%r",
                item.get("id"), item.get("name"), item.get("deadline"),
            )
            continue
        # Enrich with canonical deadline_status label for frontend rendering.
        enrich_deadline_status(item, today=_today)
        items.append(item)
    return items


@bp.route("/api/recommend",methods=['GET','POST'])
def recommend():
    from ..ranking import recommend as ranked_results
    profile=None
    if request.method=='POST':
        try:profile=clean_profile(request.get_json(force=True))
        except (ValueError,TypeError) as exc:return jsonify({'error':str(exc)}),400
    pid=get_profile_id()
    with Session() as db:
        row=db.get(Profile,pid)
        if row is None:return jsonify({'error':'Authenticated profile unavailable'}),403
        if profile is None:profile=row.data or {}
        items=catalogue_items(db)
        result=ranked_results(profile,items)
        if request.method=='POST':
            row.data=profile;row.updated_at=datetime.now(timezone.utc);db.commit()
    keys=('course','state','category','percentage','annual_income','education_level','academic_year','year_of_study')
    result['profile_completeness']=round(100*sum(profile.get(key) not in (None,'') for key in keys)/len(keys))
    logger.info(
        "Recommendation executed: pid=%s, eligible=%d, needs_verification=%d, ineligible=%d",
        pid,
        len(result.get('eligible_opportunities', [])),
        len(result.get('needs_verification', [])),
        len(result.get('ineligible', [])),
    )
    if not is_admin():
        result.pop('diagnostics', None)
    return jsonify(result)


@bp.route("/api/admin/recommendations/diagnostics", methods=['GET', 'POST'])
def recommendation_diagnostics():
    if not is_admin():
        return jsonify({"error": "Administrator access required", "code": "admin_required"}), 403
    from ..ranking import recommend as ranked_results
    profile = None
    if request.method == 'POST':
        try:
            profile = clean_profile(request.get_json(force=True))
        except (ValueError, TypeError) as exc:
            return jsonify({'error': str(exc)}), 400
    pid = get_profile_id()
    with Session() as db:
        row = db.get(Profile, pid)
        if profile is None and row is not None:
            profile = row.data or {}
        items = catalogue_items(db)
        result = ranked_results(profile or {}, items)
    return jsonify({
        'profile': profile,
        'diagnostics': result.get('diagnostics', []),
        'counts': result.get('counts', {}),
        'as_of_date': result.get('as_of_date'),
    })


@bp.get("/api/recommendations/needy")
def needy_recommendations():
    from ..ranking import recommend as ranked_results
    with Session() as db:
        profile=current_profile(db,get_profile_id())
        income=profile.get('annual_income')
        if income in (None,''):return jsonify({'error':'Add annual family income to compare published income limits.'}),409
        # This specialized view remains limited to known passing income ceilings.
        items=[item for item in catalogue_items(db) if item.get('maximum_income') is not None and filter_check(item,'maximum_income',income)['met'] is True]
        result=ranked_results(profile,items)
    return jsonify(result)


@bp.get("/api/model/metrics")
def model_metrics():
    path = BASE / "model_metadata.json"
    return (
        jsonify(json.loads(path.read_text()))
        if path.exists()
        else (
            jsonify(
                {
                    "available": False,
                    "message": "Model not trained; metrics do not exist.",
                }
            ),
            404,
        )
    )


@bp.post("/api/model/train")
def train_endpoint():
    import os
    env_path = os.getenv("TRAINING_DATA_PATH")
    if env_path:
        path = Path(env_path)
    elif os.getenv("APP_ENV") == "test":
        path = BASE / "missing_training_dataset.csv"
    else:
        path = BASE / "training.csv"
    if not path.exists():
        return jsonify(
            {"error": "training.csv is missing; see README for the required schema"}
        ), 409
    try:
        return jsonify(train_model(path))
    except Exception as e:
        return jsonify({"error": str(e)}), 422


@bp.get('/api/scholarships/<int:scholarship_id>/eligibility')
def eligibility_result(scholarship_id):
    with Session() as db:
        row=db.get(Scholarship,scholarship_id)
        if not row or not catalogue_visible(row):
            return jsonify({'error':'Verified scholarship unavailable'}),404
        profile=current_profile(db,get_profile_id())
        return jsonify(criteria_comparison(profile,as_dict(row)))
