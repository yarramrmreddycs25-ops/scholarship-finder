"""Admin-only consented relevance labels; never auto-labels student behaviour/outcomes."""
from flask import jsonify,request,send_from_directory
from flask_login import current_user
from ..config import BASE
from ..database import Session
from ..models import Scholarship
from ..records import as_dict
from ..access import catalogue_visible
from .. import relevance_learning as learning
from .blueprint import bp
from .content_lab import error_response


@bp.get('/admin/ranking-lab')
def ranking_lab_page():return send_from_directory(BASE,'ranking_lab.html')


@bp.get('/admin/ranking-lab.js')
def ranking_lab_script():return send_from_directory(BASE,'ranking_lab.js')


@bp.get('/api/admin/ranking-lab')
def ranking_lab_state():return error_response(lambda:{**learning.dataset(),'model':learning.status()})


@bp.post('/api/admin/ranking-lab/judgements')
def ranking_lab_judgement():
    body=request.get_json(silent=True)
    if not isinstance(body,dict) or not isinstance(body.get('scholarship_id'),int) or isinstance(body.get('scholarship_id'),bool):return jsonify({'error':'A verified scholarship_id and judgement object are required'}),400
    with Session() as db:
        row=db.get(Scholarship,body['scholarship_id'])
        if not row or not catalogue_visible(row):return jsonify({'error':'Public independently verified scholarship required; do not fabricate catalogue entries to label'}),404
        scholarship=as_dict(row)
    return error_response(lambda:learning.add_judgement(body,scholarship,current_user.id))


@bp.post('/api/admin/ranking-lab/batch-import')
def ranking_lab_batch_import():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get('items'), list):
        return jsonify({'error': 'JSON object with "items" list required'}), 400
    items = payload['items']
    if not items or len(items) > 500:
        return jsonify({'error': 'Provide between 1 and 500 items per batch'}), 400
    imported = 0
    errors = []
    with Session() as db:
        for idx, item in enumerate(items):
            if not isinstance(item, dict) or not isinstance(item.get('scholarship_id'), int) or isinstance(item.get('scholarship_id'), bool):
                errors.append({'index': idx, 'error': 'Missing or invalid scholarship_id'})
                continue
            row = db.get(Scholarship, item['scholarship_id'])
            if not row or not catalogue_visible(row):
                errors.append({'index': idx, 'scholarship_id': item['scholarship_id'], 'error': 'Verified catalogue opportunity required'})
                continue
            try:
                learning.add_judgement(item, as_dict(row), current_user.id)
                imported += 1
            except Exception as exc:
                errors.append({'index': idx, 'error': str(exc)})
    return jsonify({
        'total': len(items),
        'imported': imported,
        'rejected': len(errors),
        'errors': errors[:20],
    })


@bp.post('/api/admin/ranking-lab/train')
def ranking_lab_train():return error_response(lambda:learning.train(current_user.id))


@bp.post('/api/admin/ranking-lab/activation')
def ranking_lab_activation():
    body=request.get_json(silent=True)
    if not isinstance(body,dict) or not isinstance(body.get('active'),bool):return jsonify({'error':'Explicit active boolean required'}),400
    return error_response(lambda:learning.activate(body['active'],current_user.id))
