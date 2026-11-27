# Current Scholarship Finder status

> **Superseded by Task 24 cleanup.** This 26 October audit describes the pre-cleanup application, including OCR and collection capabilities that have since been removed. Use [TASK24_CLEANUP_REPORT.md](TASK24_CLEANUP_REPORT.md) for current routes, dependencies and test results.

Audit date: 26 October 2026. **The tested application workflows run successfully, but the current project is not yet a usable source of independently verified real scholarship opportunities.** Its public catalogue is empty, all real sources are policy-blocked, their configured adapters are retired, and trained ML is unavailable. No implementation, dependencies, source permissions or production data were changed during this audit.

## Feature assessment

“Working” below means the stated behavior was exercised in this audit. Synthetic tests establish software behavior only; they do not establish genuine scholarship accuracy, live scraping success or real model quality.

| Feature | Working / Partially Working / Broken / Not Tested | Evidence | Required Fix |
|---|---|---|---|
| Dependency environment | Partially Working | 48 pinned requirement entries checked; `pip check` passes, but two development pins differ from installed versions | When changes are authorized, align `iniconfig`/`pluggy` or recreate the documented Python 3.12 environment; no packages were changed here |
| Local application startup | Working | Actual `app.py` started successfully against both an empty disposable database and a verified disposable copy of the current database | Start the separate worker as documented; no startup-code fix found |
| Worker and health checks | Working | `/health/live` succeeds; readiness returns expected 503 before worker and 200 after worker; subprocess/job tests pass | Keep the worker running; production supervision remains a deployment responsibility |
| Frontend pages, assets and navigation | Working | Two HTTP sweeps of 19 page/asset/health routes across three roles; six Chromium journeys; 320/390/768/1440-pixel checks pass | No tested navigation/layout fix identified; real-device/other-browser coverage is not claimed |
| Backend API connections and authorization | Working | Two sweeps of 35 GET API routes across three roles, plus unit/integration/browser mutations; no unexpected 5xx or auth mismatch | Live fetch/model-success branches still need suitable authorized sources/data; GET probes alone are not exhaustive semantic validation of every method |
| Registration, login and logout | Working | Browser registers a temporary student, logs out/in and checks persistence; security tests pass | No functional fix identified on tested flow |
| Production account setup | Partially Working | Real database has zero users; one unclaimed legacy profile remains protected | Create an administrator using the hidden-password CLI when authorized; no default credentials exist and none were created here |
| Manual profile editing/save/reload | Working | Real UI and API tests save/reload owned fields and preserve explicit unknown/false values | No tested fix identified |
| Private data isolation and CSRF | Working | Anonymous access, student admin access, cross-account document access and invalid CSRF requests are rejected | Preserve existing protections; no vulnerability found in tested cases |
| Public catalogue/search/filter policy | Working | Current-database copy returns `items: []`; fixture tests exclude demos, advertisements and pending records and verify filters | Preserve the publication policy; empty results are correct for the actual data |
| Genuine verified catalogue content | Partially Working | 20 stored records: 3 demo, 16 rejected and 1 needs_review; **zero independently verified public records** | Independently verify appropriate real material; do not promote the remaining candidate based only on its name |
| Internal scholarship details | Working | Verified fixture details render in browser; current unverified record correctly returns public 404 while admin inspection works | Add independently reviewed real records before claiming real public detail coverage |
| Official details/application action wiring | Working | Browser checks two different fixture destinations and opens intercepted `.example` popups; URL/scheme/domain/expiry tests pass | Preserve separate URL fields and verified-link gating |
| Actual provider details/application link accuracy | Not Tested | Zero stored official-link review rows and zero verified public scholarships; no external provider was fetched | Obtain permitted official evidence and independently verify each destination/redirect; do not substitute homepages |
| Deterministic eligibility and filters | Working | Rule matrix, boundary/unknown/normalization tests, API cases and browser groups pass | No tested rule fix identified; missing real scholarship criteria remain unknown |
| OCR upload, extraction and confirmation | Working | Separate-worker browser upload; selected percentage saves as 82.5 while unselected CGPA stays 7.5; ownership/privacy tests pass | No tested software fix identified; keep local OCR utilities and worker available |
| OCR accuracy on real student documents | Not Tested | Only synthetic documents were used; no real private certificate/marksheet was submitted | Use representative consented/redacted evaluation documents before claiming real-world reliability |
| Recommendations | Partially Working | Deterministic eligible/needs-verification/ineligible groups and ranking pass; actual catalogue offers no real candidates | Populate verified content; retain the working deterministic baseline until genuine ML evaluation supports activation |
| Genuine content classifier ML | Partially Working | 0 real human-reviewed samples; no active model/artifact or real evaluation; deterministic safeguard/loading/gate tests pass | Collect lawful human-reviewed labels and meet sufficiency and held-out precision gates; do not invent labels/metrics |
| Relevance-ranking ML | Partially Working | Actual status reports ML unavailable and deterministic ranking active; no validated real NDCG@5/Precision@5 | Collect sufficient consented human relevance judgements and evaluate using grouped held-out data |
| Legacy outcome model | Partially Working | No model artifact, metadata file or database model metadata; `/api/model/metrics` returns expected 404 | Supply genuine reviewed outcomes and validated training if this model is required; absence is not trained AI |
| GPA/future-opportunity advisor | Working | Exact arithmetic/counterfactual suite and browser return +0.5 gap and future GPA 8.5 for 60/60 credits | No tested mathematical fix identified; official thresholds/actual scales remain mandatory |
| Saved scholarships and deadline/application tracking | Working | Browser saves a fixture award and persists/reloads application status/deadline; owner-scoped APIs pass | Verified real content is required for useful real opportunities |
| In-app reminder preferences | Working | Existing preference/status tests pass | Production delivery timing was not observed for a full scheduled interval |
| SMTP email delivery | Not Tested | No configured SMTP delivery was exercised | Configure/test an authorized email service separately |
| Admin source policy/health/history UI | Working | Real browser and API tests show permission errors and disabled fetching; current registry/history audited read-only | Keep unknown/prohibited sources disabled; historical success labels do not establish genuine extraction |
| Live scraping of the seven real sources | Not Tested | All seven are disabled with `blocked_policy`; no network scraping attempted | Establish current separate terms/robots/scope permission first; myScheme requires written authorization |
| Configured real-source adapter wiring | Broken | Offline `parser_for()` rejects **all seven configured adapter IDs** with “No reviewed detail-page parser is installed for this source; legacy keyword adapters are retired” | After permission is established, implement/configure reviewed source-specific `reviewed_html_v2` contracts; simply enabling the old adapter cannot work |
| Reviewed parser/extraction engine | Working | Fixture extraction, missing-value, identifier/provenance and duplicate-prevention tests pass | Live accuracy of each real source-specific contract is still untested |
| Manual import, review and duplicate prevention | Working | Sixth browser case rejects missing material/reuse acknowledgement, imports once, updates duplicate, rejects and restores to needs_review without public exposure | Real use still requires an administrator's lawful-material and independent verification review |
| Admin candidate approval/rejection and missing information | Working | Browser approval of a fully specified synthetic candidate plus reject/restore flow; stale-review/audit tests pass | Do not treat synthetic approval as evidence of a genuine real scholarship review |
| SQLite integrity and current schema | Working | `0009_jobs`; SQLite integrity `ok`; zero FK issues; all original schema/rows unchanged after audit | No database repair identified; preserve backups and explicit migration safeguards |
| Docker, hosted CI, real HTTPS deployment | Not Tested | Docker executable unavailable; no remote CI or deployed TLS service exercised | Run those checks in a supported deployment environment before claiming production validation |
| PostgreSQL/multi-host deployment | Not Tested | Current implementation intentionally supports SQLite and rejects unsupported database URLs; no PostgreSQL instance tested | Port/test SQLite-specific review/audit/backup paths before using PostgreSQL |

## Exact current test results

| Command/check | Result in this audit |
|---|---|
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q` | **542 passed, 0 failed, 0 skipped**, 1 warning; 63.44 seconds |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q e2e` | **6 passed, 0 failed**, 23.09 seconds; included in the full suite as well, not six extra unique cases |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest tests` | **30 passed, 0 failed**, 6.804 seconds; overlaps legacy cases collected by pytest |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m ruff check --no-cache .` | Passed |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pip check` | No broken requirements found; this does not detect project pin drift by itself |
| Recursive pinned-requirement/installed-version comparison | 48 entries inspected; **2 mismatches**, listed below |
| Built-in `compile(source, filename, 'exec')` over selected Python sources | **125 files passed**, no bytecode writes |
| Bundled Node `--check` on every root `.js` file | **10 passed** |
| Startup + GET sweeps, empty disposable DB | **57 frontend/asset/health and 105 API responses**, no startup errors, no unexpected 5xx/auth mismatch |
| Startup + GET sweeps, verified disposable copy of current DB | Same **57 + 105** responses, no startup errors, no unexpected 5xx/auth mismatch; public catalogue empty as expected |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/ocr_benchmark.py` | **14/14 classifications, 66/66 expected exact fields, 0 false positives, 116 correct abstentions**, 4.127 seconds; synthetic only |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/audit.py` | Read-only current database audit passed |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/content_classifier.py` | Actual classifier inventory: insufficient data, inactive, no metrics/artifact |
| `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/ranking_report.py` | Actual relevance model unavailable; deterministic fallback active; any separately labelled synthetic examples are not real metrics |

Current interpreter is **Python 3.14.0**, using the existing `.venv`. Fresh installation was not performed or retested in this audit; the project documents Python 3.12 for new installs. Runtime dependencies resolve and the current suites pass, but the installed development environment differs from declarations:

- `iniconfig==2.3.1` required; **2.3.0 installed**.
- `pluggy==1.7.0` required; **1.6.0 installed**.

The single pytest warning is the installed SciPy L-BFGS `disp`/`iprint` deprecation emitted by the **synthetic training-mechanics** test. It is not an application exception or a production training result. No packages were upgraded or downgraded.

## Startup and API observations

The audit started the real local entry point and a separate durable worker twice. Disposable schemas were explicitly migrated with:

```sh
.venv/bin/python tools/db.py --db <temporary SQLite path> upgrade head
```

The second database was made with SQLite's online backup API from the actual database, compared using `iterdump`, and integrity-checked before startup. Environment values selected that disposable DB, an empty optional seed, durable jobs, development mode and a randomly generated in-memory signing secret. No secret was placed in command arguments or this report.

Actual copied-database startup command/port:

```sh
HOST=127.0.0.1 PORT=54442 .venv/bin/python app.py
.venv/bin/python -m scholarship_finder.worker
```

`SCHOLARSHIP_DB_PATH` and the other test-only environment values were set for **both** processes. Readiness was deliberately **503 before worker startup**, then **200**. There were **no startup exceptions**. Test servers/workers were stopped afterward; no production service is being represented as left running.

The sweep enumerated **80 registered route entries**, including **19 GET frontend/asset/health routes and 35 GET API routes**. Each GET route was requested as anonymous, student and administrator. Dynamic paths used known or deliberately absent test IDs. POST/PATCH/DELETE behavior was exercised through the existing integration/security/browser tests, not through indiscriminate production mutations. Real live-fetch and trained-model successful inference branches could not be exercised.

Expected non-200 responses are not hidden as failures:

- 401/403 for private/admin access without the necessary role.
- 404 for missing job/document IDs, unavailable model metrics and public access to an unverified scholarship.
- 405 for legacy PDF collection GET in durable mode; enqueueing requires a CSRF-protected POST.
- The pre-worker readiness 503 was the intended negative control.

The exact sweep harnesses were run as `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python /tmp/scholarship_current_smoke.py` and `/tmp/scholarship_current_copy_smoke.py`. Their complete route/status matrices are retained under `reports/current-startup-smoke.json` and `reports/current-existing-db-smoke.json` rather than presented as universal endpoint-success claims.

## Database content and official links

The current real database contains:

- **20 scholarship records**: **3 demo**, **16 rejected**, **1 needs_review**.
- **0 independently verified public scholarships**; **1 potentially relevant but unverified** CSSS/PM-USP record. Its name alone does not establish genuineness or current eligibility.
- **19 structurally invalid records** under the existing validator; this overlaps the demo/rejected groups and is not an additional 19 rows. Structural validity of the remaining item is not independent source verification.
- **0 official-link review rows**, **0 users**, one unclaimed legacy profile and **44 retained scrape runs**.
- Existing scrape history labels: 33 `success`, 7 `no_records`, 4 `no_valid_records`. These historical labels do not prove scholarship-specific accuracy; rejected navigation/generic records are still retained for audit.

The unverified CSSS/PM-USP record has **no stored scholarship-specific details URL** and its application URL is the general `https://scholarships.gov.in/Students` portal, without independent destination review. It is not exposed as a confirmed official public action. Rejected records retain irrelevant navigation/generic destinations but remain excluded publicly. No real destination was fetched during this audit.

The verified-link wiring was tested with explicitly synthetic provider/detail/application URLs and intercepted browser popups. Unsafe schemes, domains, missing URLs, expired/changed evidence and homepage substitution are covered by the passing link tests. This establishes code behavior only, not the current accuracy of any real provider link.

## Blocked sources versus non-ready adapters

The following are **stored registry assessments**, not newly fetched official-policy conclusions. All sources are currently disabled and `blocked_policy`.

| Source | Registry policy | Configured adapter | Current independently tested obstacle |
|---|---|---|---|
| NSP announcements | unknown | `nsp_students_v1` | Permission unverified; adapter ID rejected offline |
| Buddy4Study | unknown | `generic_html_v1` | Permission unverified; adapter ID rejected offline |
| Vidyasaarathi | permission_required | `generic_html_v1` | Applicable automation permission missing; adapter ID rejected offline |
| myScheme | prohibited | `generic_html_v1` | No written authorization; adapter ID rejected offline |
| AICTE | unknown | `generic_html_v1` | Permission unverified; adapter ID rejected offline |
| UGC | unknown | `generic_html_v1` | Permission unverified; adapter ID rejected offline |
| Reliance | permission_required | `generic_html_v1` | Applicable automation/reuse permission missing; adapter ID rejected offline |

Two separate problems exist:

1. **Policy blocking:** fetching must stay disabled. No CAPTCHA, login, terms, robots or rate-limit barrier was bypassed. A blocked source is not evidence that a live parser is faulty or that zero scholarships exist.
2. **Adapter readiness:** offline invocation of the current `parser_for()` rejects the actual seven configured IDs. Only `reviewed_html_v2` with a valid reviewed source-specific markup contract is accepted. The reviewed engine passes fixture tests, but merely granting permission/enabling these legacy adapter rows would still not make collection run. Source-specific reviewed contracts must be implemented/configured and then tested against permitted real content.

## AI and OCR reality

The legacy outcome model artifact/metadata is absent and database model metadata count is zero. The actual content-classifier status has **0 samples and 0 human-reviewed samples**, inactive state, `insufficient_data`, no artifact and no measured real metrics. The actual relevance-learning status reports no valid activated model and deterministic ranking active. No real classifier precision/recall/F1/confusion matrix or relevance NDCG@5/Precision@5 is available. No model was trained as part of this audit.

The deterministic fallback, eligibility engine and GPA arithmetic were actually tested and pass. Synthetic model-training mechanics exercised by unit tests are not deployed trained AI. The OCR benchmark uses local Tesseract 5.5.2 and 14 synthetic documents, including scanned/digital cases; its perfect scores must not be presented as real-world accuracy or confidence calibration.

## Remaining problems and required work

1. Align the two development dependency pins when environment changes are authorized.
2. Obtain reviewed official material and independently verify real scholarships. The current real public catalogue/recommendations are empty.
3. Keep the seven sources blocked until policy requirements are satisfied; replace their retired adapter configuration with supported reviewed source-specific contracts before lawful live validation.
4. Independently review actual scholarship-specific details/application destinations. Zero real official destinations were verified here.
5. Collect sufficient lawful/consented human labels and run real held-out ML evaluation if trained AI is required. Retain deterministic fallbacks until then.
6. Provision a real administrator when authorized; no production user was created for this check.
7. Validate SMTP, Docker, hosted CI, real TLS deployment, other browsers/devices and any PostgreSQL port separately. They are not certified by these local tests.
8. The non-failing optimizer deprecation remains. No application crash, failing test or unexpected API 5xx was observed in the tested flows.

## Evidence and preservation

Detailed evidence files are local/ignored: `reports/current-project-tests.txt`, `current-browser-tests.txt`, `current-legacy-tests.txt`, `current-lint.txt`, `current-dependencies.json`, `current-syntax.json`, `current-database-audit.json`, `current-db-inspection.json`, `current-parser-readiness.json`, `current-ocr-benchmark.json`, `current-classifier-status.json`, `current-ranking-report.json`, both startup matrices/logs, and `current-preservation.json`.

Browser screenshots were regenerated by the existing tests under `reports/task14-*.png` and `reports/final-manual-import-review.png`; they contain disposable fixtures, not real student records. The existing source release/archive and implementation were not rebuilt or redesigned.

Before/after comparison confirms all existing source/configuration files unchanged, the complete production schema and every database row unchanged, and the staged Git patch unchanged. Only this requested report and generated test/audit evidence were produced. No production migrations, cleanup, package synchronization, source enabling, model training or production account changes were performed.
