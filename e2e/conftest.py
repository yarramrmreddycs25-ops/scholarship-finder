"""Isolated live Gunicorn server, never the production database."""
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
import urllib.error
import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='session')
def live_app(tmp_path_factory):
    (ROOT/'reports').mkdir(exist_ok=True)
    area = tmp_path_factory.mktemp('e2e')
    report = area / 'workspace.txt'
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port = sock.getsockname()[1]
    base = 'http://127.0.0.1:' + str(port)
    env = {**os.environ, 'E2E_PORT':str(port), 'E2E_GUNICORN':'1',
           'E2E_WORKSPACE_REPORT':str(report), 'APP_ENV':'development', 'SECRET_KEY':secrets.token_urlsafe(64)}
    env.pop('DATABASE_URL',None)
    log = (area/'server.log').open('w')
    server = subprocess.Popen([sys.executable,'tools/browser_fixture_task13.py'], cwd=ROOT, env=env, stdout=log, stderr=log)
    workspace = None
    last_error = None
    try:
        for _ in range(200):
            if server.poll() is not None:
                log_tail = (area/'server.log').read_text()[-3000:]
                pytest.fail(f"Isolated server failed with exit code {server.returncode}:\n{log_tail}")
            try:
                if urlopen(base+'/health/live',timeout=1).status==200:break
            except Exception as exc:
                last_error = exc
                time.sleep(.1)
        else:
            log_tail = (area/'server.log').read_text()[-3000:]
            err_details = (
                f"Isolated server startup timeout waiting for {base}/health/live. "
                f"Subprocess active: {server.poll() is None}, Last connection error: {type(last_error).__name__}: {last_error}."
            )
            if isinstance(last_error, urllib.error.URLError) and getattr(last_error, "reason", None) and "Operation not permitted" in str(last_error.reason):
                pytest.fail(
                    f"{err_details}\n"
                    "ENVIRONMENT LIMITATION: The current execution sandbox blocks local loopback network sockets "
                    "(Operation not permitted). To run browser journey tests with live Gunicorn, run with network/port-binding enabled: "
                    "pytest e2e/"
                )
            pytest.fail(f"{err_details}\nServer log tail:\n{log_tail}")
        workspace = Path(report.read_text().strip()).resolve()
        assert workspace.name.startswith('scholarpath-ui-test-') and workspace != ROOT
        yield {'base':base,'credentials':json.loads((workspace/'credentials.json').read_text()),'workspace':workspace}
    finally:
        for proc in (server,):
            if proc:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
        log.close()
        if workspace and workspace.name.startswith('scholarpath-ui-test-'):shutil.rmtree(workspace,ignore_errors=True)


@pytest.fixture(scope='session')
def browser():
    with sync_playwright() as p:
        browser=p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    context=browser.new_context(viewport={'width':1440,'height':1000})
    page=context.new_page()
    page.set_default_timeout(15000)
    yield page
    context.close()
