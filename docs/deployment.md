# Local deployment and database operations

## Requirements and startup

Install the project requirements and use a private SQLite database path. Example local Gunicorn startup:

```sh
export SCHOLARSHIP_DB_PATH="$PWD/scholarships.sqlite3"
export SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(64))')"
.venv/bin/gunicorn --bind 127.0.0.1:5001 --workers 2 --threads 4 wsgi:app
```

For a persistent deployment, configure the signing key through a secret manager/environment, enable HTTPS and secure cookies, and place SQLite plus its backups on private durable local storage. Do not use multiple hosts, NFS, or PostgreSQL: audit, locking and backup operations are SQLite-specific. The container starts only the web app; there is no collection or OCR worker.

Create an administrator interactively with .venv/bin/python -m flask --app app create-admin.

## Migration and rollback

Stop all application processes before migration. The migration tooling takes a verified SQLite online backup before an upgrade. Use an explicitly selected backup if rollback is needed; never overwrite a live database with a raw file copy. This feature cleanup does not alter the database schema or delete source/document history. Check PRAGMA integrity_check, PRAGMA foreign_key_check, row counts and Alembic version after migration/rollback. Test changes on a disposable copy first.

```sh
.venv/bin/python tools/db.py upgrade head
.venv/bin/python tools/audit.py
```

Health endpoints are /health/live and /health/ready. Logs contain request IDs and route templates, not request bodies or student profile values. External official-link checks and scholarship fetching are not performed by the application.
