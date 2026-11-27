# Final test report

> **Historical report superseded by Task 24.** Its OCR and source-collection journeys describe the pre-cleanup code. Current validation and retained features are summarized in [TASK24_CLEANUP_REPORT.md](TASK24_CLEANUP_REPORT.md).

Final validation, 26 October 2026. Tests use temporary databases and synthetic scholarship/document/account fixtures. No production data was deleted or used for destructive browser tests. Results demonstrate software behavior, not live source accuracy or trained AI performance.

## Measured results

| Check | Actual result |
|---|---|
| Pre-change baseline | **512 passed, 0 failed**, one non-failing installed optimizer deprecation warning |
| Final full pytest suite | **542 passed, 0 failed**, same warning |
| Dedicated Playwright journeys | **6 passed, 0 failed** |
| Release/privacy/cleanup tool tests | **29 passed, 0 failed** |
| Legacy unittest suite | **30 passed, 0 failed** |
| Python compilation | **125 source/test/tool files compiled** |
| Ruff | Passed |
| Frontend JavaScript syntax | All **10 scripts passed** |
| Dependency consistency | `pip check`: no broken requirements |
| Database migration rehearsal | Disposable upgrade → downgrade to 0008 → upgrade passed |
| Production database | Schema **0009_jobs**, integrity `ok`, no foreign-key violations; original rows preserved |
| Verified public scholarships | **0**; 20 total retained: 3 demo / 16 rejected / 1 needs_review |
| Automated sources | **7 blocked**, no live scraping performed |
| OCR synthetic benchmark | 14/14 classifications, 66/66 expected fields, 0 false positives, 116 correct abstentions; measured 3.836 seconds on local Tesseract 5.5.2 |
| Real content/relevance ML metrics | Unavailable: insufficient real reviewed labels; deterministic fallback remains active |
| Extracted source archive | **534 passed, 2 expected skips; 6 Playwright passed**, compilation/lint/hash checks passed. Independently repeated in a clean Python 3.12.14 installation. |
| Docker/remote CI/TLS | Not executed locally; Docker absent and hosted services not provisioned |

The compilation count refers to the source set when measured; it excludes private checkpoints and installed environment files. A single SciPy L-BFGS optimizer deprecation warning comes from a synthetic classifier training-mechanics test. It is not a production model metric. Two local-database-copy tests are expected to skip on a clean extracted source release, while synthetic migration/cleanup equivalents still execute.

## Student and administrator journeys

Playwright launches Gunicorn with two web processes/four threads and a separate persistent worker. Real authentication, CSRF, APIs, SQL queries, OCR processing and UI controls execute. Temporary accounts/database are removed afterward. Only external `.example` requests are intercepted, so provider destinations can be checked without unauthorized network access.

1. Public explorer/search returns only verified fixture records and genuine empty states; demo/advertisement/pending content is absent. Details/Apply open two distinct verified fixture destinations safely.
2. Student registration, manual profile save/reload, worker-backed marksheet upload, explicit selected-field/conflict confirmation, eligibility groups, ranking, GPA math, saving, deadline tracking and logout/login all pass. OCR confirmation saves percentage 82.5 while unselected CGPA stays 7.5; the GPA example returns required future GPA 8.5 for target 8.0 with equal 60-credit blocks.
3. Anonymous private/admin requests, student admin access and invalid CSRF are rejected. Another account, including an administrator, cannot read private document results.
4. Administrator review approves a sufficiently specified **synthetic** candidate with explicit evidence, and source/model pages expose blocked fetching and missing models honestly.
5. All ten workspace views fit at **320, 390, 768 and 1440 pixels** without document-level horizontal overflow. Mobile navigation and Escape dismissal work.
6. A new manual-import browser case checks missing material/reuse acknowledgement is rejected, acknowledged import adds one candidate, reimport updates the same record, reject quarantines it, and restore returns it to needs_review. It remains absent from public results throughout. This is synthetic lawful-material workflow validation, not actual provider/reuse verification.

The broader suite covers normalization and exact eligibility boundaries, unknown fields, duplicate identifiers/URLs, source policy enforcement, stale-review/hash protection, job ownership/authorization revocation, crash/expiry/timeout behavior, OCR redaction/resources, model-loading/activation gates, grouped relevance evaluation mechanics, mathematical feasibility, migrations and rollback guards. No tests were removed or weakened to obtain passing results.

## Screenshots

All pictures show clearly labelled disposable software fixtures, never the real production catalogue:

- [Details and official actions](docs/screenshots/details.png)
- [OCR confirmation](docs/screenshots/ocr.png)
- [Recommendations](docs/screenshots/recommendations.png)
- [GPA/future opportunities](docs/screenshots/advisor.png)
- [Administrator review](docs/screenshots/admin-review.png)
- [Manual import/reject/restore](docs/screenshots/manual-import-review.png)
- [320px](docs/screenshots/responsive-320.png), [390px](docs/screenshots/responsive-390.png), [768px](docs/screenshots/responsive-768.png), [1440px](docs/screenshots/responsive-1440.png)

## Commands executed

From the existing project directory:

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q e2e
.venv/bin/python -m pytest -q test_release_tools.py
.venv/bin/python -m unittest tests
.venv/bin/python -m ruff check .
.venv/bin/python -m pip check
.venv/bin/python tools/audit.py
.venv/bin/python tools/ocr_benchmark.py
.venv/bin/python tools/content_classifier.py
.venv/bin/python tools/ranking_report.py
.venv/bin/python tools/validate_job_migration.py
.venv/bin/python tools/file_inventory.py --output reports/final-file-inventory-before.json
.venv/bin/python tools/clean_generated.py --report reports/final-cleanup.json
.venv/bin/python tools/clean_generated.py --apply --report reports/final-cleanup.json
git status --short
git diff --check
git diff --cached --name-only
```

Python compilation used `python -m py_compile` on the 125 explicitly selected `.py` files, plus `compileall` on entry points/modules/tools/tests. JavaScript used the bundled Node executable with `--check` on each root `.js`. Backup creation used `tools.backup.backup_database`; preservation checks compare every table/schema object read-only against the verified initial backup. Raw logs and the complete private-path inventory remain under ignored `reports/final-*` in the original workspace rather than being published in the source archive.

Release commands are `python tools/build_release.py <new archive path>`, `python tools/build_release.py <archive> --check` and `python tools/validate_release.py <archive> --browser`. The final archive is tested from a temporary extracted directory without the private database/seed/signing material. Exact artifact/checksum and final extracted counts are recorded below before delivery.

## Changes and remaining limits

Functional scope: one accessible JSON import label was added; the already working backend/business/security logic was preserved. New automated coverage validates manual import/review through the actual UI. Release tools use positive allowlists, private-material refusal, hash manifests, symlink protection and conservative logged cleanup. README/current architecture/authentication/migration/user/deployment documentation is brought into agreement. Historical source/docs and all private/unique files remain protected.

No approved live source exists; all seven remain blocked. The real verified catalogue is empty, so real scholarship content/provider link verification is still unavailable. No real classifier/relevance model evaluation exists. Docker runtime, remote CI, real TLS/hosting and SMTP were not executed/configured, and PostgreSQL remains unsupported. These are explicit blockers, not passing fixture results. See [feature status](PROJECT_STATUS.md) and [file audit](FILE_AUDIT.md).


## Clean installation repair and release artifact

A wheel-only check for `scikit-learn==1.6.1` on CPython 3.14 failed: no matching binary distribution was available. This was an installation preflight failure, not a failing application test. Setup is corrected to **Python 3.12**; the existing inherited 3.14 environment was preserved. A new Python 3.12.14 virtual environment with user-site packages disabled successfully installed `requirements-e2e.txt` and `requirements-production.txt`, passed `pip check`, and validated the extracted candidate with **534 passed / 2 expected skips plus 6 browser passes**. The additional measured pytest/Playwright dependencies are pinned. Docker/remote CI still have not run; a clean local install is not a container/TLS deployment claim.

Handoff archive: `dist/scholarship-finder-source-20261026.zip`; per-file hashes are embedded in `RELEASE_MANIFEST.json`, and its SHA-256 is recorded in the adjacent `.zip.sha256` sidecar. The final artifact undergoes the same extracted checks after construction. Reproduce with:

```sh
python3.12 -m venv /new/private/test-environment
/new/private/test-environment/bin/python -m pip install -r requirements-e2e.txt -r requirements-production.txt
/new/private/test-environment/bin/python -B tools/build_release.py dist/new-release-name.zip
/new/private/test-environment/bin/python -B tools/validate_release.py dist/new-release-name.zip --browser
```

Do not overwrite an existing working virtual environment. The private workspace backup/checkpoint is separate from this source archive. No real database, signing material, account, model or training data is supplied to extracted-release tests.
