# AI-Based Scholarship Finder

This is the existing Flask, SQLite, HTML, CSS and JavaScript application. It keeps student/admin accounts, profiles, the database-backed scholarship catalogue, saved opportunities, application tracking, reminders, eligibility and recommendations, academic advising, and administrator catalogue management.

Automated web collection and student document OCR have been removed. Scholarship facts are entered or bulk-imported by an administrator for review. Existing source, scrape and document tables and migration history remain in SQLite as retained historical data; no records are dropped by this cleanup. The public catalogue continues to expose only independently verified records.

## Local setup

Use the existing .venv when available. For a fresh CPython 3.12 environment:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-e2e.txt -r requirements-production.txt
.venv/bin/python -m pip check
.venv/bin/python -m playwright install chromium
```

Migrate an existing database only after taking a verified backup and stopping the application:

```sh
.venv/bin/python tools/db.py upgrade head
```

Run the website locally with Gunicorn:

```sh
export SCHOLARSHIP_DB_PATH="$PWD/scholarships.sqlite3"
export HOST=127.0.0.1
export PORT=5001
.venv/bin/gunicorn --bind "$HOST:$PORT" --workers 2 --threads 4 wsgi:app
```

Open http://127.0.0.1:5001. For first-time setup, create an administrator with .venv/bin/python -m flask --app app create-admin; the command prompts for credentials without placing the password in shell history. Production requires a private random SECRET_KEY, HTTPS, explicit migrations, and private persistent local disk. SQLite remains single-host; PostgreSQL and shared network storage are unsupported.

## Catalogue and retained features

Administrators can add, edit, activate, deactivate and bulk-import scholarship records at /admin/scholarships; review unpublished candidates at /admin/review; and manage official-link evidence and model status. Imports and changes are backed up and audited. Missing information stays unknown. Recommendations use deterministic eligibility and ranking fallbacks when no validated model is available.

The student interface provides the verified explorer, profile, saved items, tracking/reminders, recommendation groups and GPA advisor. There is no OCR upload flow or source-fetching dashboard/API.

## Checks

```sh
.venv/bin/python -m pytest -q --ignore=e2e
.venv/bin/python -m unittest tests
.venv/bin/python -m ruff check .
for file in *.js; do node --check "$file"; done
.venv/bin/python -m pytest -q e2e
.venv/bin/python tools/audit.py
```

Automated tests use disposable databases. tools/audit.py reads the current project database without importing the Flask app. See docs/deployment.md, docs/architecture.md, and TASK24_CLEANUP_REPORT.md.
