# Task 24 — Cleanup and retained-feature verification

Run date: 26 October 2026. Work was performed in the existing Scholarship Finder checkout. No schema migration was run, and no production database rows, users, profiles, applications, scholarship records, model artifacts, or persistent backups were deleted.

## Storage

| Measure | Result |
|---|---:|
| Project size at start | 5.7G (`du -sh .`) |
| Project size after cleanup | **310M** (`du -sh /Users/pradeep/Documents/Scholarship`; `du -sk`: 317,292 KiB) |
| Storage recovered | Approximately **5.4 GiB** from the starting 5.7G folder |
| Preserved environment | `.venv` retained; 179M after cleanup |
| Preserved data | SQLite database, `private_data`, persistent backups, source-policy evidence, model/data artifacts and Git history retained |

The largest initial directory was `private_backups/migrations` at approximately 5.5G. Manifest inspection showed 10,171 snapshots whose database source paths were temporary pytest/test directories or synthetic temporary database files. Those generated test-only backup folders (20,342 files; 5,795,396,500 bytes) were removed. The remaining migration backups and persistent user/database backups were retained; `private_backups` is now 97M and `private_backups/migrations` is 39M. The old `final-file-inventory-before/after.json` generated reports and OCR-only Task 9 reports/screenshots were also removed. A final safe cache cleanup removed 135 generated cache/metadata files totaling 2,183,289 bytes.

## Functionality removed

OCR/document extraction and automated website collection are removed from the active product: no OCR upload/results API, OCR frontend view/script, source-management or collection API, discovery workflow, scraper/parser adapters, fetching transport, worker, or OCR/collection scheduler remains. The optional scheduler only handles existing deadline notifications and offline link-review expiry. Stored source, scrape, document-result and job tables, ORM mappings and historical migrations remain to preserve the existing database schema and relationships; they are not active product routes or background work.

Scholarship management, JSON/CSV bulk import, public verified catalogue, student/admin authentication, profiles, saved items, application tracking, reminders, recommendations, eligibility, and GPA advising remain. A retained `/api/dashboard` implementation reports verified catalogue totals and owner-scoped saved counts used by the existing frontend.

## Removed files and folders

Runtime OCR/collection code removed:

- `scholarship_finder/ocr.py`, `scholarship_finder/documents/`, `document_storage.py`, `uploads.py`, `routes/documents.py`
- `routes/sources.py`, `scraping.py`, `collection.py`, `discovery.py`, `candidate_storage.py`, `parsers/`, `source_policy.py`, `source_policy_evidence.py`, `extraction.py`, `discovery_registry.py`, `source_registry.py`
- `durable_jobs.py`, `worker.py`
- `document_review.js`, `tools/ocr_benchmark.py`, `tools/browser_fixture_task9.py`, `tools/extraction_report.py`, `tools/discovery_registry.py`, `tools/source_policy.py`
- OCR/extraction-only fixtures, `docs/task9-ocr.md`, obsolete worker instructions in `docs/discovery-and-collection.md` (the file now explains the retirement), OCR screenshot(s), and `reports/task9-*`
- OCR-only test modules `test_document_ocr.py`, `test_source_extraction.py`; collection-only modules `test_source_policy.py`, `test_discovery_collection.py`; OCR/collection-specific test cases from retained test files

`scholarship_finder/record_schema.py` now holds only the normalized catalogue vocabulary previously imported from the source parser package. Existing document migration/data-preservation tests remain because they protect retained user database history.

## Dependencies and configuration

Removed from runtime requirement files: Requests, BeautifulSoup, pypdf, Pillow, pytesseract and pdf2image. BeautifulSoup remains development-only because retained HTML/UI tests use it; Playwright remains E2E-only because the browser suite uses it. APScheduler remains for deadline reminders. `Dockerfile`, Compose, CI, `.env.example`, README and deployment/architecture instructions no longer install or start OCR or collection workers.

`pip uninstall` successfully removed pdf2image from the project environment. Requests, pypdf, Pillow and pytesseract resolve from the machine-wide Python installation, outside `.venv`; pip refused to uninstall those external packages. They are no longer declared or imported by the project and are not stored in this project environment.

## Verification

Commands executed:

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m unittest tests
.venv/bin/python -m ruff check .
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q e2e
.venv/bin/python tools/audit.py
```

Results:

- Full pytest including browser journeys: **432 passed, 0 failed**, one non-failing scikit-learn/SciPy optimizer deprecation warning.
- E2E Playwright/Gunicorn run: **8 passed, 0 failed**. It started the app on a temporary SQLite database and exercised student registration/login, profile save/reload, eligibility groups, recommendations, GPA advising, saved opportunities, application tracking, admin login/review, bulk import, verified link actions, responsive navigation, and removed-route checks. No external provider was contacted.
- Legacy unittest suite: **17 passed, 0 failed**. Two Python `ResourceWarning`s for test SQLite connections were printed; they did not fail the run.
- Ruff: **All checks passed**.
- `pip check`: **No broken requirements found**.
- JavaScript syntax command was attempted, but Node.js is not installed (`zsh: command not found: node`). The browser suite did execute and pass the retained UI flows.
- Production database audit was performed read-only. SQLite integrity: `ok`; foreign-key issues: `0`; Alembic head: `0012_active_catalogue`; scholarship rows: `29`; users: `2`; profiles: `3`; source-history rows: `113`; scrape-history rows: `52`; public verified catalogue: `0`. No database changes were made. All 29 records remain stored: 3 demo, 16 rejected, 10 needs review; none active or publicly published.
- One retained source-registry row has a legacy `enabled=1` value; 112 are disabled. There is no active route, adapter, scheduler or worker that can fetch it. That historical flag and its audit/provenance were intentionally left unchanged with the database.

The browser suite ran through its test fixture's Gunicorn startup and health wait. It left no application or worker running against the production database. Existing student and administrator sign-in journeys were exercised with temporary test accounts; no credentials or personal data were read from production.

## Startup

From the project directory:

```sh
export SCHOLARSHIP_DB_PATH="$PWD/scholarships.sqlite3"
export HOST=127.0.0.1
export PORT=5001
.venv/bin/gunicorn --bind "$HOST:$PORT" --workers 2 --threads 4 wsgi:app
```

Open `http://127.0.0.1:5001`. The database needs to be at the existing migration head before startup. No worker command is required. To create an administrator, run `.venv/bin/python -m flask --app app create-admin` and answer the interactive prompts.

## Remaining limitations

- The public catalogue still contains zero verified scholarships, so the explorer is correctly empty until an administrator adds and verifies genuine records.
- Node.js is unavailable in this machine environment; use a Node-enabled environment to run `node --check` across JavaScript files. Playwright browser tests pass here.
- The installed machine-wide Python still exposes removed libraries through system site packages, although project requirements and code no longer depend on them.
- Historical reports, source-policy evidence, database tables/mappings and migration revisions remain by design. They preserve prior evidence/data and are not active OCR or collection features.
- No Docker image build was run during this cleanup.
