"""Internal details are public only for the same verified catalogue as search."""
from flask import jsonify, render_template, request, send_from_directory
from flask_login import current_user
from ..config import BASE, DB_PATH, STATUSES
from ..database import Session
from ..models import Scholarship
from ..records import as_dict
from ..access import catalogue_visible
from ..catalogue_policy import valid_evidence_url
from ..catalogue_audit import connect
from ..link_review import review_links, rows, links_hash
from contextlib import closing
from .blueprint import bp


def public_item(scholarship_id):
    with Session() as db:
        row=db.get(Scholarship,scholarship_id)
        if not row or not catalogue_visible(row):
            return None
        item = as_dict(row)
        from ..deadline_filter import enrich_deadline_status
        return enrich_deadline_status(item)


@bp.get('/api/scholarships/<int:scholarship_id>')
def scholarship_detail(scholarship_id):
    item=public_item(scholarship_id)
    return jsonify(item) if item else (jsonify({'error':'Verified scholarship unavailable'}),404)


@bp.get('/scholarships/<int:scholarship_id>')
@bp.get('/scholarship/<int:scholarship_id>')
def scholarship_details_page(scholarship_id):
    item=public_item(scholarship_id)
    if not item:return render_template('scholarship_detail.html',item=None,fields=[],evidence=[]),404
    normalized=item['normalized_fields']
    labels=[('Award','award_amount'),('Currency','award_currency'),('Education level','education_levels'),('Course','eligible_courses'),('Year','eligible_years'),('Category','eligible_categories'),('State','eligible_states'),('Minimum percentage','minimum_percentage'),('Minimum CGPA','minimum_cgpa'),('CGPA scale','cgpa_scale'),('Family income ceiling','maximum_income'),('Required documents','required_documents'),('Opening date','opening_date'),('Deadline','deadline'),('Education requirements','eligibility_requirements'),('Other published requirements','other_eligibility_conditions')]
    unknown=normalized.get('missing_information') or {}
    unknown_labels={
        'award_amount':'Not specified', 'deadline':'Deadline not specified',
        'opening_date':'Opening date not specified', 'maximum_income':'Not specified — check official requirements',
        'minimum_percentage':'Minimum marks not specified', 'minimum_cgpa':'Minimum CGPA not specified',
        'eligible_states':'State eligibility not specified', 'eligible_categories':'Category eligibility not specified',
        'required_documents':'Document list not specified', 'eligible_courses':'Course eligibility not specified',
        'eligible_years':'Academic year not specified', 'education_levels':'Education level not specified',
        'cgpa_scale':'CGPA grading scale not specified', 'award_currency':'Currency not specified',
    }
    fields=[]
    for label,key in labels:
        value=normalized.get(key,item.get(key))
        fields.append((label,', '.join(map(str,value)) if isinstance(value,list) else str(value) if value is not None else unknown_labels.get(key,'Not specified by provider') + (' ('+unknown.get(key,'not_published').replace('_',' ')+')' if unknown.get(key) not in (None,'not_published') else '')))
    proof=[]
    for field,entries in (item.get('field_provenance') or {}).items():
        for entry in entries if isinstance(entries,list) else [entries]:
            if isinstance(entry,dict) and valid_evidence_url(entry.get('url')):
                proof.append({'field':field,'url':entry['url'],'quote':str(entry.get('evidence') or ''),'page':entry.get('page')})
    return render_template('scholarship_detail.html',item=item,fields=fields,evidence=proof,statuses=STATUSES)


@bp.patch('/api/admin/scholarships/<int:scholarship_id>/links')
def admin_link_review(scholarship_id):
    try:
        result=review_links(DB_PATH,scholarship_id,current_user.id,request.get_json(silent=True))
    except LookupError as exc:return jsonify({'error':str(exc)}),404
    except ValueError as exc:return jsonify({'error':str(exc)}),400
    except RuntimeError as exc:return jsonify({'error':str(exc)}),409
    return jsonify(result)


@bp.post('/api/admin/scholarships/<int:scholarship_id>/links/recheck')
def admin_link_recheck(scholarship_id):
    from ..link_check import audit_links
    return jsonify(audit_links(DB_PATH,apply=True,check_live=False,scholarship_id=scholarship_id))


@bp.get('/api/admin/scholarships/<int:scholarship_id>/links/history')
def admin_link_history(scholarship_id):
    import json
    with closing(connect(DB_PATH)) as db:
        history=db.execute('SELECT actor,operation,created_at,before_state,after_state FROM official_link_audit WHERE scholarship_id=? ORDER BY id DESC',(scholarship_id,)).fetchall()
        return jsonify({'entries':[{**dict(row),'before_state':json.loads(row['before_state']),'after_state':json.loads(row['after_state'])} for row in history]})


@bp.get('/scholarship-details.js')
def scholarship_details_script():
    return send_from_directory(BASE,'scholarship_details.js')
