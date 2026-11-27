# Task 1 baseline report

Date: 2026-10-24. Existing application logic and legacy tests were not edited.

## Inventory

Runtime: `app.py`; frontend: `index.html`, `script.js`, `style.css`; existing tests: `tests.py`; fixtures: `fixtures/nsp_students.html`, `fixtures/scholarship_fixture.pdf`; dependencies: `requirements.txt`; seed: ignored `scholarships.json`; header-only `training_template.csv`; legacy ZIP inspected by archive listing. Configuration: `.env.example`; no `.env` present. SQLite and two older backups were discovered.

SQLAlchemy models: Base, Scholarship, ScholarshipChange, Profile, Saved, Application, ReminderSetting, Notification, ScrapeRun, Source, ModelMetadata.

Routes (statically extracted, without importing application):

- `GET /api/scholarships/<int:scholarship_id>/history` → `scholarship_history`
- `PATCH /api/scholarships/<int:scholarship_id>/review` → `review_scholarship`
- `GET /` → `index`
- `GET /style.css` → `style`
- `GET /script.js` → `script`
- `GET /api/status` → `status`
- `GET /api/sources` → `source_status`
- `GET /api/dashboard` → `dashboard`
- `POST /api/sources` → `add_source`
- `PATCH /api/sources/<int:source_id>` → `update_source`
- `DELETE /api/sources/<int:source_id>` → `remove_source`
- `GET /api/model/metrics` → `model_metrics`
- `POST /api/model/train` → `train_endpoint`
- `GET /api/scholarships` → `scholarships`
- `GET /api/scholarships/facets` → `scholarship_facets`
- `POST /api/profile` → `save_profile`
- `GET /api/profile` → `read_profile`
- `POST /api/recommend` → `recommend`
- `GET /api/recommendations/needy` → `needy_recommendations`
- `ROUTE /api/saved` → `saved` (methods=['GET', 'POST', 'DELETE'])
- `ROUTE /api/applications` → `applications` (methods=['GET', 'POST'])
- `GET /api/notifications` → `notifications`
- `ROUTE /api/reminder-settings` → `reminder_settings` (methods=['GET', 'POST'])
- `POST /api/collect` → `collect`
- `POST /api/scrape` → `start_scrape_job`
- `GET /api/scrape-jobs/<job_id>` → `scrape_job_status`
- `POST /api/import` → `manual_import`
- `GET /api/collect/pdf` → `collect_pdf`
- `POST /api/documents/extract` → `document_extract`
- `ERRORHANDLER 413` → `too_large`

## Verified safety checkpoint

Branch: `codex/task1-safe-baseline`. Commit blocked by missing Git author identity; no identity was invented or configured. Source/config checkpoint is the private backup below.

Backup: `/Users/pradeep/Documents/Scholarship/private_backups/20261024T141110Z/`

SQLite backup created with the online backup API from a read-only source connection, not a raw copy of a potentially live database. `manifest.json` contains SHA-256 hashes and counts. Integrity result: `ok`; foreign-key violations: 0. Original application source and configuration are also backed up. Directory is ignored and restricted to the local user.

## Findings left unchanged

- Public `/api/scholarships` returns demo records. The legacy test explicitly expects this; future demo exclusion needs updated expectations while preserving coverage.
- 19/20 records fail the current structural validator (including 3 demos); 16/17 scraped records fail. No record was removed or corrected.
- Import creates tables, conditionally alters `scrape_runs`, seeds demo/source data and starts background jobs. Existing migration behavior has no versioned rollback protection.
- Source success counts are historical labels, not proof of current valid scholarship records. No live scraping was performed.
- No model artifact, metadata file or database model metadata exists. No real model quality can be reported.
- Local prototype lacks authentication/CSRF protection. `.env` is not loaded, and an explicitly empty database path resolves to the project directory.
- Multiple study-level/type selections have an additional first-value filter; source inspection indicates intended OR behavior can be narrowed incorrectly. Deferred.
- OCR endpoint performs a second extraction pass after the redacting/range-checking helper; this can overwrite validated values. Deferred.
- HTTP redirect code rechecks robots rules for cross-site redirects but not every same-site redirect destination. Deferred; no prohibited site was fetched.
- No browser interaction test or JavaScript syntax check yet: Node.js unavailable. Tesseract executable unavailable; Poppler `pdftoppm` is present.
- Private seed JSON stays outside Git. A fresh checkout lacks the seed-dependent legacy test input; see README.

## Commands and results

Operational commands executed (from the project directory; initial backup was an inline Python script using `sqlite3.Connection.backup`, `shutil.copy2`, SHA-256 and integrity/count verification):

```sh
python3 -m unittest tests.py
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install ruff==0.14.2 pdf2image==1.17.0
python3 -m pytest -q
python3 tools/audit.py > reports/audit.json
python3 -m pytest -q > reports/pytest.txt 2>&1
git switch -c codex/task1-safe-baseline
git add .gitignore .env.example app.py tests.py README.md requirements.txt index.html script.js style.css fixtures training_template.csv
git commit -m 'Checkpoint existing scholarship finder before baseline tooling'
```

Initial Git write failed under sandbox; escalation created the branch and staged original public files; commit failed because identity is absent. Initial package installation failed under network sandbox and was retried with escalation. Existing unittest: 30 passed. Full pytest and lint results are recorded below.

Inspection commands: `pwd`, `rg --files` with generated/private file exclusions, `git status --short --branch`, `find .. -name AGENTS.md -print`, `ls -la`, `unzip -l Scholarship_Finder_Updated.zip`, `cat`/`sed`/`head`/`tail` of discovered source/configuration/tests, `rg -n` for routes/models/tests/frontend calls, `python3 -m pip --version`, `python3 -m pip freeze`, `python3 -m pytest --version`, `which ruff node`, `command -v tesseract`, `command -v pdftoppm`. Tool output contains the exact inspection invocations.


## Final verification

- `python3 -m unittest tests.py`: 30 passed (5.210 seconds).
- `python3 -m pytest -q > reports/pytest.txt 2>&1`: 32 passed (4.69 seconds).
- `.venv/bin/python -m pytest -q`: 32 passed; rerun after installing PDF/lint dependencies.
- `.venv/bin/python -m pip check`: no broken requirements.
- `.venv/bin/python -m ruff check .`: fails on two parser diagnostics at existing `app.py:976` and `app.py:977` (`match` assignments after semicolons). CPython 3.14 compiles/runs this code. This is a Ruff 0.14.2 parser compatibility limitation, left visible, not an established application syntax failure.
- `.venv/bin/python -m ruff check --select F .`: same parser diagnostics plus four pre-existing unused imports in `tests.py` (timedelta, Application, STATUSES, ReminderSetting).
- `.venv/bin/python -m ruff check tools test_baseline.py`: passed.
- `.venv/bin/python -m compileall -q app.py tests.py tools test_baseline.py`: passed.
- Backup SHA-256 manifest rechecked; live and backup SQLite `iterdump()` content compared equal; original application/frontend/tests/dependencies/example configuration match pre-work hashes. No production data deleted or modified.
- Startup check runs the actual import in a fresh subprocess using a temporary database, shuts down the scheduler, and confirms HTTP 200 with Flask's client for `/`, both assets, status, scholarship listing and dashboard. A real TCP server/browser session was not tested.
- Clean network installation of the entire lock was not performed; exact versions reflect the installed baseline, plus pinned missing pdf2image. The local environment inherits system packages.

## Files changed or added

- `.gitignore`: private-data, backup, archive, cache and report exclusions.
- `AGENTS.md`: permanent development and data-safety rules.
- `pyproject.toml`: pytest discovery and initial correctness lint rules.
- `requirements-dev.txt`, `requirements-lock.txt`: pinned baseline installation.
- `tools/audit.py`: read-only offline audit, no application import.
- `test_baseline.py`: isolated startup and audit safety tests.
- `README.md`: reproducible setup, checks, startup and operational limitations.
- `reports/task1-baseline.md`: this inventory, findings, commands and results.
- Ignored local outputs: `reports/audit.json`, `reports/pytest.txt`, `.venv/`, verified `private_backups/20261024T141110Z/`.

Task 1 ends here. Scraping, OCR, AI, eligibility, schema and frontend behavior remain unchanged.
