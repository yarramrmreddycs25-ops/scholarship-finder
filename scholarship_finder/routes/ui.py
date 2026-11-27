"""Static UI assets and honest administrator-only model status aggregation."""
from flask import jsonify,send_from_directory
from ..config import BASE
from .blueprint import bp


@bp.get('/ui.js')
def ui_script():return send_from_directory(BASE,'ui.js')


@bp.get('/page-nav.js')
def page_nav_script():return send_from_directory(BASE,'page_nav.js')


def relevance_summary():
    from ..relevance_learning import status
    try:
        result=status();return {key:result[key] for key in ('available','message')}
    except Exception:return {'available':False,'message':'Relevance status could not be read; deterministic ranking remains the fallback.'}


@bp.get('/api/admin/model-status')
def admin_model_status():
    from ..content_classifier.model import status as content_status
    from ..relevance_learning import status as relevance_status
    from ..recommendations import model_status as legacy_status
    result={}
    for name,reader in [('content_classifier',content_status),('relevance_ranker',relevance_status),('legacy_outcome_predictor',legacy_status)]:
        try:result[name]=reader()
        except Exception as exc:result[name]={'available':False,'active':False,'error':f'Status temporarily unavailable: {type(exc).__name__}','message':'Component status could not be read; fallback mechanisms remain active.'}
    return jsonify(result)
