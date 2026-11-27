# Task 21 — Database conversion and verification report

## Result

The existing Flask/SQLite application now has an administrator-managed catalogue interface over the existing scholarship table. The database migration was rehearsed and then applied to the existing database with web processes stopped and a verified SQLite online backup in place. Existing student/account and historical records were retained. No scholarship records were created, deleted, or promoted during this work.

The database-backed management workflow is implemented and tested, but Task 21 is **not fully complete**: legacy source/discovery modules, APIs and historical source dashboards remain for compatibility/audit; collection is disabled at runtime rather than physically deleted. The real public catalogue is still empty. These are explicit limitations; no test fixtures were added to production.

## Database and backup evidence

- Production schema: `0012_active_catalogue` (head).
- Pre-migration verified online backup: `private_backups/task21/pre-migration/20261026T120604Z-ac23c738/scholarships.sqlite3` (mode `0600`, integrity `ok`, 0 FK issues).
- Original pre-edit verified database backup: `private_backups/task21/pre-change/db/20261026T114356Z-52560805/scholarships.sqlite3`.
- Pre-edit project/config archive: `private_backups/task21/pre-change/project-files.tar.gz` (private mode; excludes DB, secrets, `.git`, environment, private data and backups).
- Migration runner also made its own backup immediately before DDL: `private_backups/migrations/20261026T120622Z-ece093d1/scholarships.sqlite3`.
- Post-migration read-only audit: SQLite integrity `ok`; foreign-key issues `0`.

| Table/data | Before | After |
|---|---:|---:|
| Users | 2 | 2 |
| Profiles | 3 | 3 |
| Scholarships | 29 | 29 |
| Saved | 0 | 0 |
| Applications | 2 | 2 |
| Notifications | 0 | 0 |
| Sources | 113 | 113 |
| Scrape runs | 52 | 52 |
| Catalogue audit entries | 22 | 22 |
| Source-policy audit entries | 120 | 120 |
| Durable jobs | 10 | 10 |
| Catalogue-management audit entries | 0 | 0 |

The migration adds an `active` flag defaulting false for legacy rows and an append-only catalogue-management audit table. All 29 existing scholarship records remain inactive. Existing statuses remain 3 demos, 16 rejected and 10 needing review. Structural audit reports 27 legacy records with missing or invalid fields. Public verified/active catalogue count remains **0**.

## Implemented

- Admin-only `/admin/scholarships` and `/api/admin/managed-scholarships` endpoints for list/search, add, edit, activate/deactivate, soft-delete and JSON/CSV import.
- Backend type/range/date/URL validation, duplicate detection, explicit `not_published` metadata for absent optional values, row-level bulk errors, SQLite online backup before each write, row change history and append-only management audit.
- Soft deletion/deactivation preserves saved/application references.
- New entries do not automatically bypass the project’s independent-verification publication policy. Official link actions remain subject to separate current official-link evidence.
- Database-driven public catalogue checks require both active state and the existing verified-publication policy.
- Source fetch and scheduling paths remain fail-closed outside isolated adapter tests, irrespective of `SCHOLARSHIP_COLLECTION_ENABLED`. The admin sidebar no longer links to source-collection screens. Durable worker remains for OCR, reminders, retention and link-review maintenance.
- Existing student-facing routes and the recommendation engine remain connected to the same scholarship table; no replacement ranker was introduced.

### Task 21 file changes

Added: `admin_scholarships.html`, `admin_scholarships.js`, `migrations/versions/0012_active_catalogue.py`, `scholarship_finder/managed_catalogue.py`, `scholarship_finder/routes/managed_scholarships.py`, `test_managed_scholarships.py`, and this report.

Modified: `.env.example`, `README.md`, `catalogue_audit.py`, `catalogue_policy.py`, `conftest.py`, `docs/architecture.md`, `docs/deployment.md`, `docs/discovery-and-collection.md`, `e2e/test_journeys.py`, `index.html`, `migrations/README.md`, `operations.py`, `scholarship_finder/access.py`, `scholarship_finder/database.py`, `scholarship_finder/models.py`, `scholarship_finder/operations.py`, `scholarship_finder/records.py`, `scholarship_finder/routes/__init__.py`, `scholarship_finder/routes/web.py`, `scholarship_finder/source_policy.py`, `script.js`, `security_test_support.py`, `test_discovery_collection.py`, `test_migrations.py`, `test_official_links.py`, `tests.py`, `tools/audit.py`, `tools/source_policy.py`, and `ui.js`.

Removed: **none**. The repository already had extensive staged/uncommitted prior-task state before Task 21; no reset, commit, or broad staging operation was performed.

## Runtime and test evidence

The old Gunicorn server was gracefully stopped for migration. The existing database was then served locally by `app.py` on `127.0.0.1:5001` alongside the durable worker, using the project database and collection disabled.

Live HTTP checks:

| Request | Result |
|---|---|
| `GET /health/live` | `200`, alive |
| `GET /health/ready` | `200`, ready |
| `GET /api/scholarships` | `200`, `total=0`, empty items |
| Anonymous `GET /admin/scholarships` | `401`, login required |
| Anonymous `GET /admin/scholarships.js` | `401`, login required |
| `GET /` | `200`, HTML served |

Commands executed:

```sh
.venv/bin/python -m unittest tests -q
.venv/bin/python -m pytest -q test_migrations.py test_managed_scholarships.py
.venv/bin/python tools/db.py --db "$PWD/scholarships.sqlite3" upgrade head
.venv/bin/python tools/db.py --db "$PWD/scholarships.sqlite3" current
.venv/bin/python tools/audit.py --db "$PWD/scholarships.sqlite3"
.venv/bin/python -m ruff check .
.venv/bin/python -m pytest -q --tb=short
```

Results recorded during this run: legacy unittest **30 passed**; focused migration/CRUD pytest **22 passed**; full pytest **586 passed, 0 failed, 1 SciPy deprecation warning in 85.48 seconds**; Ruff **passed**. Full pytest includes the Playwright browser coverage using disposable databases and synthetic fixtures; synthetic records are never written to the production catalogue. The browser evidence validates software behavior, not a real scholarship workflow.

## AI/model and catalogue status

- Public real scholarships: **0**.
- Existing rows: **29** (3 demo, 16 rejected, 10 needs review), all inactive.
- Newly added real records: **0**.
- Trained content/ranking artifacts: absent; model metadata rows: `0`. Recommendation ML therefore remains on deterministic fallback. No trained performance result is claimed.
- Historical sources: `113`; collection history: `52` runs. Normal automated collection is disabled. No scraping was performed or claimed in this conversion.
- The single previously exercised Chevening API result remains an expired/incomplete candidate and is not promoted.

## Remaining limitations

1. **Physical removal is incomplete.** Source discovery, policy, adapter, compatibility API and historical admin code are still present. Their schema/history and module dependencies were inspected and preserved; normal runtime collection is fail-closed and the main admin sidebar no longer exposes collection controls. Completing physical deletion needs a separately reviewed dependency/test/API compatibility pass; this report does not claim those capabilities are removed from the repository.
2. **Catalogue remains empty.** A real administrator must enter genuine details and evidence. The administrator form does not independently check facts or destination redirects, and source/reuse attestation alone does not bypass independent publication checks. With no current catalogue items, realistic student recommendation/save/track flows cannot be demonstrated against a genuine opportunity.
3. **Official actions are not available for new records until their separate published-link evidence is current.** The UI does not substitute homepages.
4. **No cleanup was performed.** Existing private backups, databases, model/data paths, virtual environment and Git history were preserved. Disk space recovered: **0 bytes**. Previously measured project size was approximately 4.8 GB, dominated by approximately 4.5 GB of private backups.
5. **Legacy unittest emitted SQLite `ResourceWarning`s** for unclosed connections despite all 30 assertions passing; this is existing test cleanup debt.

## Run locally

After setting the same absolute database path for both processes and applying migrations while both are stopped:

```sh
export SCHOLARSHIP_DB_PATH="$PWD/scholarships.sqlite3"
export SCHOLARSHIP_COLLECTION_ENABLED=0
export APP_ENV=development
.venv/bin/python tools/db.py upgrade head
```

Terminal 1:

```sh
.venv/bin/python -m scholarship_finder.worker
```

Terminal 2:

```sh
HOST=127.0.0.1 PORT=5001 .venv/bin/python app.py
```

Create an administrator interactively if the database has none: `.venv/bin/python -m flask --app app create-admin`. Manage catalogue entries at `http://127.0.0.1:5001/admin/scholarships`. Port 5000 is occupied by macOS Control Center on the verified development machine.
