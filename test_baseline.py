"""Baseline checks execute startup only against a disposable database."""
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from tools.audit import audit

ROOT = Path(__file__).resolve().parent


def test_startup_in_isolated_process(tmp_path):
    env = {**os.environ, "SCHOLARSHIP_DB_PATH": str(tmp_path / "startup.sqlite3"), "SCHOLARSHIP_SOURCES": ""}
    code = """
from app import app
client = app.test_client()
for path in ('/', '/style.css', '/script.js', '/api/status', '/api/scholarships'):
    response = client.get(path)
    assert response.status_code == 200, (path, response.status_code)
assert client.get('/api/dashboard').status_code == 401
assert client.get('/api/profile').status_code == 401
assert 'scheduler' not in app.extensions
"""
    subprocess.run([sys.executable, "-c", code], env=env, cwd=ROOT, check=True, timeout=30)


def test_audit_read_only_and_missing_database(tmp_path):
    path = tmp_path / "audit.sqlite3"
    with sqlite3.connect(path) as db:
        db.executescript('''
        CREATE TABLE scholarships (id INTEGER, name TEXT, provider TEXT, description TEXT, source_url TEXT, source_type TEXT, data TEXT);
        CREATE TABLE sources (id INTEGER, enabled INTEGER, status TEXT, source_type TEXT);
        CREATE TABLE scrape_runs (status TEXT);
        INSERT INTO scholarships VALUES (1, 'Demo scholarship', 'Unknown', '', NULL, 'demo', '{}');
        INSERT INTO scholarships VALUES (2, 'Malformed record', 'Unknown', '', NULL, 'test', 'bad json');
        ''')
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    report = audit(path)
    assert report['demo_test_fixture_count'] == 2
    assert report['invalid_record_count'] == 2
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    missing = tmp_path / 'missing.sqlite3'
    result = subprocess.run([sys.executable, 'tools/audit.py', '--db', str(missing)], cwd=ROOT, capture_output=True)
    assert result.returncode == 1
    assert not missing.exists()
