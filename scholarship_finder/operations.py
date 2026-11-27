"""Privacy-minimized operational diagnostics; never log bodies, query strings or identities."""
import json
import logging
import os
import time
import uuid
from flask import g, jsonify, request
from sqlalchemy import text
from werkzeug.exceptions import HTTPException
from .database import Session
from .routes.blueprint import bp


@bp.get('/health/live')
def liveness():
    return jsonify({'status': 'alive'})


@bp.get('/health/ready')
def readiness():
    try:
        with Session() as db:
            db.execute(text('SELECT 1'))
            migrated = db.execute(text('SELECT version_num FROM alembic_version')).scalar() == '0014_detach_deleted_application_history'
        ready = migrated
    except Exception:
        ready = False
    return jsonify({'status': 'ready' if ready else 'not_ready'}), 200 if ready else 503


@bp.get('/api/admin/diagnostics')
def diagnostics():
    return jsonify({'database_backend': 'sqlite', 'schema': '0014_detach_deleted_application_history',
                    'deployment_scope': 'single host, local persistent disk; PostgreSQL not yet supported'})


class JsonFormatter(logging.Formatter):
    def format(self, record):
        # Third-party exception messages can contain document data/URLs: never serialize them.
        fields = getattr(record, 'safe_fields', {})
        return json.dumps({'level': record.levelname, 'event': fields.get('event', 'library_event'),
                           **fields}, separators=(',', ':'))


def install(app):
    if os.getenv('DATABASE_URL'):
        raise RuntimeError('DATABASE_URL/PostgreSQL is not supported by SQLite review/audit migrations; use SCHOLARSHIP_DB_PATH on local persistent disk')
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(os.getenv('LOG_LEVEL', 'INFO'))
    logging.getLogger('werkzeug').disabled = True
    log = logging.getLogger('scholarpath.http')

    @app.before_request
    def start_request():
        g.request_id = uuid.uuid4().hex
        g.started = time.monotonic()

    @app.after_request
    def record_response(response):
        response.headers['X-Request-ID'] = getattr(g, 'request_id', uuid.uuid4().hex)
        log.info('request', extra={'safe_fields': {'event': 'http_request', 'request_id': response.headers['X-Request-ID'],
                 'route': request.url_rule.rule if request.url_rule else 'unmatched', 'method': request.method,
                 'status': response.status_code, 'duration_ms': round((time.monotonic() - getattr(g, 'started', time.monotonic())) * 1000, 2)}})
        return response

    @app.errorhandler(Exception)
    def api_error(exc):
        if isinstance(exc, HTTPException):
            if request.path.startswith('/api/'):
                return jsonify({'error': exc.name, 'code': 'http_' + str(exc.code)}), exc.code
            return exc
        from sqlalchemy.exc import OperationalError
        if isinstance(exc, OperationalError):
            return jsonify({'error': 'Database temporarily unavailable; retry shortly.', 'code': 'database_unavailable'}), 503, {'Retry-After': '5'}
        log.error('request_failed', extra={'safe_fields': {'event': 'request_failed', 'exception_type': type(exc).__name__,
                  'request_id': getattr(g, 'request_id', '')}})
        return jsonify({'error': 'Request failed; use the request ID for local diagnostics.', 'code': 'internal_error'}), 500
