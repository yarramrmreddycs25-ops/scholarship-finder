# Task 14 — final repair and validation report

Validation completed 26 October 2026, continuing the existing Flask project and preserving Tasks 1–13. **The local software journeys pass. This is not a claim of a fully validated public production deployment or real scholarship/ML availability.** Docker execution, hosted CI, HTTPS deployment and genuine live-source verification remain explicitly unverified or blocked as described below.

## Measured results

| Check | Actual result |
|---|---|
| Full pytest suite, including browser journeys | **512 passed, 0 failed**, one existing SciPy optimizer deprecation warning |
| Standalone Playwright run after fixture-banner integration | **5 passed, 0 failed** |
| Legacy unittest suite | **30 passed, 0 failed** |
| Clean source-copy unit/integration/migration run, without private database or seed | **505 passed, 2 skipped, 0 failed**; skips specifically require the absent local database, with synthetic equivalents still tested |
| Ruff / all frontend JavaScript syntax / Git whitespace checks | Passed |
| Dependency consistency (`pip check`) | No broken requirements |
| 0009 upgrade → downgrade to 0008 → upgrade on disposable production copy | Passed; all preexisting values retained |
| Backed-up production migration | `0008_documents` → **`0009_jobs`**; existing schema objects and rows preserved |
| Database integrity / foreign keys | `ok` / no violations |
| Production scholarship records / independently verified public records | **20 retained / 0 public verified** |
| Production record statuses | 3 demo, 16 rejected, 1 needs_review |
| Production sources | **7 disabled**, all `blocked_policy`; no live fetching attempted |
| OCR synthetic benchmark | 14/14 classifications, 66/66 expected fields, zero false-positive fields, 116/116 correct abstentions; local Tesseract 5.5.2 |
| Real content-classifier labels / activation | 0 reviewed samples; no activated classifier or valid real evaluation |
| Real relevance model | Insufficient real reviewed data; no production ML metrics/activation; deterministic ranker active |
| Docker build/runtime / remote CI | Not executed here: no Docker executable/engine; workflow supplied but not run on GitHub |

Evidence: [full tests](../reports/task14-tests.txt), [browser tests](../reports/task14-e2e-tests.txt), [legacy tests](../reports/task14-legacy-tests.txt), [clean source tests](../reports/task14-clean-source-tests.txt), [OCR benchmark](../reports/task14-ocr-benchmark.json), [actual classifier inventory](../reports/task14-classifier-status.json), [actual ranking inventory and separately labelled synthetic examples](../reports/task14-ranking-report.json), [read-only database audit](../reports/task14-audit.json).

The OCR percentages describe only the explicit synthetic benchmark, not real student documents or a trained model. No scholarship details, human labels, training success or real-world accuracy were invented. Existing poor/absent model states continue to use deterministic safeguards.

## Repairs and integration

The main deployment failures were process-local scrape job state and synchronous OCR/link work. The default path now queues those operations in a versioned database table and a separate persistent worker. Requests return 202/status URLs; existing frontend flows poll and display real success/failure. The legacy synchronous mode is explicit for isolated compatibility tests and rejected in production. Legacy PDF GET cannot mutate/enqueue a job; a CSRF-protected POST is required in durable mode.

The queue provides owner/role authorization, current authorization checks in the worker, atomic claims, admission limits, leases, crash/expiry failure states, process-group timeouts, sanitized errors, durable result references and private temporary-file cleanup. A stopped worker makes readiness fail. Startup requires explicit migrations in production. Scrape interruption reports partial-work uncertainty instead of pretending zero records or silently retrying side effects. Source permission is checked again at execution; source errors never generate fallback opportunities.

Link checking releases the SQLite snapshot before network I/O, preserving stale-review protections while avoiding a long-lived read transaction. Uploaded documents are processed in bounded child processes with private job-specific scratch directories. The parent can kill descendants on timeout and remove scratch files. Raw upload filenames/text/credentials never enter job metadata or logs. Cleanup resumes after a stopped worker restarts; this operational retention dependency is disclosed rather than promising deletion while no process runs.

Health endpoints, aggregate admin diagnostics, request IDs and structured privacy-minimized logs were added. API errors are JSON, and transient database failures receive retryable 503 responses. Logs omit student fields, document text, body/query/header values and exception messages. Response/security/CSRF/ownership guards remain intact.

Deployment additions include non-root Docker packaging with an explicit source-only build context, persistent data/backup paths, Gunicorn, worker/migration Compose services, safe environment instructions, startup/backup/rollback procedures and CI jobs for lint, syntax, unit/integration/migration tests, Playwright, OCR measurement and a disposable Docker smoke run. PostgreSQL is rejected explicitly because the existing audit/review/backup paths are SQLite-specific; it is not represented as a working configuration.

Clean-checkout failures were also repaired: tests now use explicit synthetic legacy seeds and migration fixtures rather than requiring the owner's private seed/database. No tests were removed. One redaction assertion was scoped to actual OCR fields/evidence because random opaque UUIDs can coincidentally contain the four digits used by that test; all redaction/storage assertions remain. Production cookie tests now select the required durable configuration. Alembic type/index checks and source/catalogue migration allowlists include the new revision.

## Critical browser journeys actually exercised

The browser harness starts the real production WSGI app under **Gunicorn with two web processes/four threads**, adds only a conspicuous synthetic-fixture HTML banner, and starts the separate durable worker. It uses a new temporary SQLite database and random disposable credentials; all processes, documents and accounts are removed after the run. Real auth, CSRF, owner queries, service functions and worker processing execute; application APIs are not mocked. External `.example` destinations alone are intercepted to avoid contacting providers.

1. Public explorer excludes demos/advertisements and pending records; search changes real result counts and handles empty results.
2. A student registers, saves a manual profile, reloads it, logs out/in and sees the saved values.
3. The student uploads a synthetic digital marksheet through the real file control, receives worker-backed extraction, selects/acknowledges/confirms percentage, and observes 82.5 saved while unselected CGPA remains 7.5.
4. Recommendations show 1 eligible, 1 needs-verification and 2 ineligible fixture opportunities. GPA planning returns the +0.5 threshold gap and exact required future GPA 8.5 for 60 completed/60 remaining credits. The separate deterministic rule suite covers failure/unknown boundaries.
5. Saving a scholarship persists; details save/reload application status, and tracking shows the actual recorded deadline.
6. Official details and application actions open two different provider-published fixture URLs in new tabs. Intercepted popups verify the destinations without implying live permission or real verification.
7. An administrator reviews and approves a fully specified **synthetic** candidate using explicit evidence/acknowledgement; incomplete data remains blocked by the real review safeguard. This tests the workflow, not the truth of any real candidate.
8. Anonymous private/admin requests and student admin access fail; invalid CSRF fails. Another authenticated account, including an administrator, cannot read a student's document result.
9. All ten workspace views fit at measured widths **320, 390, 768 and 1440** without document-level horizontal overflow; mobile menu and Escape behavior work.

Additional operation tests exercise queue persistence across processes, nonblocking submission, authorization revocation, private file modes/deletion, queue capacity, invalid/oversized documents, crash/timeout states, stale lease refusal, source permission failure, readiness, sanitized logs, retryable errors, explicit production migrations and refusal to discard populated job history.

Screenshots, all clearly labelled software fixtures:

- [Scholarship details and distinct external actions](../reports/task14-details.png)
- [OCR confirmation](../reports/task14-ocr.png)
- [Recommendation groups](../reports/task14-recommendations.png)
- [GPA and future opportunities](../reports/task14-advisor.png)
- [Administrator candidate review](../reports/task14-admin-review.png)
- [320px mobile](../reports/task14-responsive-320.png), [390px mobile](../reports/task14-responsive-390.png), [768px tablet](../reports/task14-responsive-768.png), [1440px desktop](../reports/task14-responsive-1440.png)

## Database protection

Initial verified online backup:

`/Users/pradeep/Documents/Scholarship/private_backups/task14/20261025T184611Z-53e2c521/scholarships.sqlite3`

SHA-256: `5b7cb6f7fbf86cec9151958cf007a470280ba70ede289aaf2612bd41ead95aca`.

The production migration also made a verified backup immediately before applying. The rehearsal/protection tool made another at:

`/Users/pradeep/Documents/Scholarship/private_backups/task14-migration/20261025T185510Z-de045515/scholarships.sqlite3`.

Final read-only comparison with the initial backup confirms every preexisting schema object and every preexisting table value remains unchanged except the intended Alembic version value. Only the new table/index were added; the production job table has zero rows. All 20 scholarship records, 44 scrape runs, one legacy profile and existing application/audit/source histories are retained. No production data was deleted and no production user, document or test scholarship was created.

[Migration rehearsal/application evidence](../reports/task14-migration-applied.txt), [final preservation comparison](../reports/task14-data-preservation.json). Downgrade to 0008 is tested on an empty queue and refuses to discard populated history. See [migration and rollback instructions](deployment.md#migration-backup-and-rollback).

## Source restrictions and exact remaining blockers

NSP, Buddy4Study, Vidyasaarathi, AICTE, UGC, Reliance Foundation and myScheme all remain disabled under the prior registry review. Five have unknown/prohibited permission outcomes and two require permission; the audit records the exact registry statuses. myScheme has no written authorization. No authorized live source exists for a separate live extraction/link test, so no such success is claimed and no restrictions were bypassed. The one real needs-review record was not promoted based on a title or the synthetic workflow test. Real provider-link accuracy and genuine candidate verification need appropriate official material plus independent authorized review.

Other unresolved deployment boundaries:

- Docker is absent on this host. Image build, container runtime, volume ownership behavior and the Docker CI smoke job must pass on a Docker-enabled runner before release.
- GitHub CI is configured but was not remotely executed. The existing mixed staged/unstaged project was preserved; no source/private data was newly staged, committed or pushed.
- Real HTTPS reverse-proxy/TLS configuration, external secrets, SMTP delivery and hosted deployment were not provisioned. Production Secure cookies and secret requirements are tested locally; that is not a real TLS deployment test.
- PostgreSQL and multi-host deployment remain unsupported until SQLite-specific services/migrations/backups are ported and tested. The current supported option is local persistent SQLite on one host.
- The actual verified public catalogue is empty; all live source fetching is blocked. No real ML evaluation exists because reviewed data is insufficient. These states are shown honestly in the working UI.
- One non-failing installed optimizer deprecation warning remains; no known test failure remains.

## Changed files for Task 14

Added: `scholarship_finder/durable_jobs.py`, `worker.py`, `operations.py`; `migrations/versions/0009_durable_jobs.py`; `wsgi.py`, `gunicorn.conf.py`, `Dockerfile`, `.dockerignore`, `compose.yaml`; `requirements-production.txt`, `requirements-e2e.txt`; `.github/workflows/ci.yml`; `e2e/conftest.py`, `e2e/server.py`, `e2e/test_journeys.py`; `test_operations.py`; `tools/validate_job_migration.py`; `docs/deployment.md` and this report.

Updated: `scholarship_finder/models.py`, `database.py`, `factory.py`, `bootstrap.py`, `jobs.py`, `ocr.py`, `access.py`, `catalogue_audit.py`, `link_check.py`, `routes/sources.py`, `routes/details.py`; `document_review.js`, `admin_review.js`, `index.html`; `tests.py`, `test_auth_security.py`, `test_migrations.py`, `test_source_policy.py`, `test_source_extraction.py`, `test_official_links.py`, `security_test_support.py`; `tools/backup.py`, `tools/source_policy.py`, `tools/browser_fixture_task13.py`; `.env.example`, `.gitignore`, `README.md`, `AGENTS.md`, `migrations/README.md`. Earlier tasks' changes were preserved.

## Reproduction commands actually executed

```sh
.venv/bin/python -m pip install playwright gunicorn
.venv/bin/python -m playwright install chromium
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q e2e
.venv/bin/python -m pytest -q test_operations.py
.venv/bin/python -m pytest -q test_auth_security.py test_source_policy.py test_migrations.py test_operations.py
.venv/bin/python -m unittest tests
.venv/bin/python -m ruff check .
git diff --check
git status --short
git diff --cached --name-only
.venv/bin/python tools/validate_job_migration.py
.venv/bin/python tools/validate_job_migration.py --apply
.venv/bin/python tools/audit.py
.venv/bin/python tools/ocr_benchmark.py
.venv/bin/python tools/ranking_report.py
.venv/bin/python tools/content_classifier.py status
```

JavaScript was checked using the bundled Node executable with `--check` for every root JavaScript file. Initial backup used `tools.backup.backup_database`; final preservation checks used SQLite read-only transactions, comparing all original rows/schema objects and validating integrity/FKs. The clean-source check copied only source and synthetic fixtures into a disposable directory (no private DB/seed/models), then ran `python -m pytest -q --ignore=e2e`; two local-copy-only tests skipped. Test outputs are retained locally under `reports/task14-*` and ignored by Git. Test servers/workers are stopped; the user's production database was never used for destructive or browser tests.
