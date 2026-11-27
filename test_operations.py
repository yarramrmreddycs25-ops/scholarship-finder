"""Health, diagnostics and privacy-safe error handling on disposable test data."""
import json
import os
import subprocess
import sys
import pytest
from sqlalchemy.exc import OperationalError
from tests import app
from scholarship_finder.config import BASE
from security_test_support import authenticated_client


def test_health_diagnostics_and_database_readiness():
    client=app.test_client()
    assert client.get('/health/live').json=={'status':'alive'}
    assert client.get('/health/ready').status_code==200
    assert client.get('/api/admin/diagnostics').status_code==401
    admin=authenticated_client(app,role='admin')[0]
    result=admin.get('/api/admin/diagnostics').json
    assert result['schema']=='0014_detach_deleted_application_history'
    assert result['database_backend']=='sqlite'
    assert not {'profiles','users','emails','uploads','paths'}&result.keys()


def test_structured_logging_excludes_sensitive_messages():
    import logging
    from scholarship_finder.operations import JsonFormatter
    record=logging.LogRecord('source',logging.ERROR,'private-path',0,'Student secret %s',('sensitive@example.test',),None)
    record.safe_fields={'event':'request_failed','exception_type':'ValueError','request_id':'opaque'}
    result=JsonFormatter().format(record)
    assert 'Student secret' not in result and 'sensitive@example.test' not in result and 'private-path' not in result
    assert json.loads(result)['event']=='request_failed'


def test_json_api_error_and_request_id():
    response=app.test_client().get('/api/does-not-exist?email=sensitive@example.test')
    assert response.status_code==404 and response.is_json and 'X-Request-ID' in response.headers
    assert 'sensitive@example.test' not in response.get_data(as_text=True)


def test_transient_database_failure_returns_retryable_json():
    handler=app.error_handler_spec[None][None][Exception]
    with app.test_request_context('/api/example'):
        response,status,headers=handler(OperationalError('private query',{'name':'private student'},Exception('locked')))
        assert status==503 and headers['Retry-After']=='5'
        assert 'private' not in json.dumps(response.json)


@pytest.mark.parametrize('existing',[False,True])
def test_production_refuses_implicit_schema_creation(tmp_path,existing):
    import secrets
    path=tmp_path/'production-startup.sqlite3'
    if existing:path.touch()
    env={**os.environ,'SCHOLARSHIP_DB_PATH':str(path),'APP_ENV':'production','SECRET_KEY':secrets.token_urlsafe(64)}
    env.pop('DATABASE_URL',None)
    code='''
from pathlib import Path
import os
from scholarship_finder.factory import create_app
try:create_app()
except RuntimeError as exc:
 assert 'migrat' in str(exc),str(exc)
else:raise AssertionError('Production silently initialized a schema')
'''
    result=subprocess.run([sys.executable,'-c',code],env=env,cwd=BASE,capture_output=True,timeout=30)
    assert result.returncode==0,result.stderr.decode()
    assert path.exists()==existing
    if existing:assert path.stat().st_size==0
