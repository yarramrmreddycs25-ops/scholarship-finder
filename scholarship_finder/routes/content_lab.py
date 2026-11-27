"""Administrator-only excerpt annotation and evaluated content-model management."""
from flask import jsonify,request,send_from_directory
from flask_login import current_user
from ..config import BASE
from ..content_classifier import store,model
from .blueprint import bp


def error_response(call):
    try:return jsonify(call())
    except LookupError as exc:return jsonify({'error':str(exc)}),404
    except RuntimeError as exc:return jsonify({'error':str(exc)}),409
    except (ValueError,TypeError) as exc:return jsonify({'error':str(exc)}),400


@bp.get('/admin/content-lab')
def content_lab_page():return send_from_directory(BASE,'content_lab.html')


@bp.get('/admin/content-lab.js')
def content_lab_script():return send_from_directory(BASE,'content_lab.js')


@bp.get('/api/admin/content-lab')
def content_lab_state():return error_response(lambda:{**store.snapshot(),'model':model.status()})


@bp.post('/api/admin/content-lab/samples')
def content_lab_sample():return error_response(lambda:store.add_sample(request.get_json(silent=True),current_user.id))


@bp.post('/api/admin/content-lab/samples/<string:sample_id>/label')
def content_lab_label(sample_id):return error_response(lambda:store.label_sample(sample_id,request.get_json(silent=True),current_user.id))


@bp.post('/api/admin/content-lab/train')
def content_lab_train():return error_response(lambda:model.train(current_user.id))


@bp.post('/api/admin/content-lab/activation')
def content_lab_activation():
    body=request.get_json(silent=True)
    if not isinstance(body,dict) or not isinstance(body.get('active'),bool):return jsonify({'error':'Explicit active boolean required'}),400
    return error_response(lambda:model.set_activation(body['active'],current_user.id))
