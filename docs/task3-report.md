# Task 3 delivery — student authentication and administrator security

Completed 2026-10-24 on the existing project. Only authentication, authorization and related privacy/security were implemented. Task 3 stops here.

## Result

Student registration/login/logout use Flask-Login, Werkzeug salted scrypt password hashes, revocable server-side session proofs and CSRF protection. Roles are enforced on the server. Profile IDs are selected by authenticated account ownership, never by headers, query parameters or body IDs. Administrator APIs are protected, while the verified, non-demo catalogue remains public.

The working frontend now includes `/auth`, account controls and CSRF-aware JSON/multipart requests. It hides private/admin tools for inappropriate roles and clears stale private page state after sign-out/expired sessions. Server authorization remains effective if browser controls are manually unhidden.

The application is running at `http://127.0.0.1:5000`. The live database is at **`0003_auth`**. All original values in all ten pre-existing tables, including scholarship JSON and the legacy profile/application data, match the locked pre-migration backup. No production record was deleted or reassigned. No production administrator, student account or uploaded result was created by this work.

Read the [authentication workflow, endpoint policy, admin command and configuration guide](authentication.md).

## Acceptance evidence

| Requirement | Passing evidence |
| --- | --- |
| Anonymous users cannot read private profiles | Private profile/dashboard/saved/tracking/reminder/recommendation/document endpoints return 401 |
| Student A cannot access Student B | Header/query/body ID forgery affects only the authenticated account; profile, saves, tracking, notifications, settings and recommendation writes are isolated |
| Private document ownership | Results are stored with the authenticated user; another student or administrator receives 404 for someone else's result; list/delete operations are also scoped |
| Students cannot call admin APIs | Fourteen admin operation/method combinations return 403 to authenticated students |
| Anonymous admin requests rejected | The same admin requests return 401 before any scrape, import, review or model operation executes |
| Passwords are hashed | Registration stores a salted `scrypt:` hash, verifies with Werkzeug, and never returns the password/hash in JSON |
| CSRF works | Registration/login, private writes, admin training, logout and multipart upload reject absent/invalid/other-session tokens; tests leave CSRF enabled |
| Session protection | Logout revokes replayed cookies; expired proofs, disabled users and tampered cookies are rejected |
| Legacy safety | Ownership is NULL after migration; new registration gets an empty new profile; populated auth downgrade is refused |
| Public catalogue | Anonymous verified catalogue/facets return 200; candidates and demos are excluded; admins retain an authorized review view |

## Test results

```sh
.venv/bin/python -m pytest -q
```

**98 passed in 18.80 seconds.** This includes all 30 preserved legacy tests, 13 migration tests, 2 baseline checks and 53 parameterized authentication/security checks. The original feature assertions were retained; test setup now uses a real authenticated administrator and real CSRF tokens. The legacy demo-import test still verifies preservation in the admin view and additionally checks exclusion from public results.

Separate legacy execution:

```sh
.venv/bin/python -m unittest tests.py
```

**30 passed.** The run also uses actual login/CSRF rather than disabling security.

Additional passing checks:

```sh
.venv/bin/python -m ruff check .
.venv/bin/python -m pip check
.venv/bin/python -m compileall -q app.py scholarship_finder migrations tools test_auth_security.py security_test_support.py
git diff --check
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check script.js
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check auth.js
.venv/bin/python tools/smoke.py
```

The bundled Node executable was discovered and used; a system `node` command is not required for those checks. The live smoke script passed **22 checks**: ten public GETs return 200, eight private/admin GETs return 401, two authentication POSTs without CSRF return 400, and two anonymous admin POSTs return 401. It checks headers, no-store API responses and catalogue visibility without logging personal response data, creating accounts or performing an authorized mutation.

Other tests cover production Secure-cookie settings, missing production signing-secret rejection, upload size limits, in-memory multipart streams, masking identifiers before both extraction passes, expiration/purge of private derived fields, generic login failure messages, rate limiting, hidden-password administrator creation and no pending model/schema drift.

Local, ignored evidence files:

- `reports/task3-final-tests.txt`
- `reports/task3-unittest.txt`
- `reports/task3-http-smoke.json`
- `reports/task3-migration.json`
- `reports/task3-audit.json`

## Migration and backups

The Task 3 code/configuration checkpoint and verified database backup are under:

`/Users/pradeep/Documents/Scholarship/private_backups/task3-20261024T152531Z/`

The locked online backup immediately before the live schema upgrade is:

`/Users/pradeep/Documents/Scholarship/private_backups/migrations/20261024T153712Z-0ff4478a/scholarships.sqlite3`

Checkpoint SHA-256 hashes and the live-migration backup manifest were reverified after deployment. The migration used the existing protected Alembic environment: writer lock, verified online backup, explicit transaction, original-value/count comparisons, integrity and foreign-key checks. Upgrade/downgrade/upgrade tests ran only against disposable copies. Revision 0003 refuses to drop populated account/session/document tables.

Live post-migration state:

| Item | Result |
| --- | --- |
| Scholarship records | 20 preserved |
| Sources / scrape runs | 7 / 44 preserved |
| Legacy profiles / applications | 1 / 2 preserved |
| Unclaimed legacy profiles | 1; `user_id` remains NULL |
| Production users / document results | 0 / 0 |
| SQLite integrity / FK violations | `ok` / 0 |
| Database / signing-file permissions | 600 / 600 |
| Signing-secret directory | 700 |

The signing key is newly generated in ignored `instance/session-secret`; its contents were not printed. Databases, keys, backups and private evidence stay outside Git. The repository still has no initial commit because Git author identity remains unconfigured; no identity was invented or changed.

The existing Flask server was stopped for migration and restarted with the secured code. A final Flask-only restart loaded identifier masking and in-memory upload handling. No unrelated system process was stopped. The operational migration command was:

```sh
.venv/bin/python tools/db.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 upgrade head
.venv/bin/python app.py
```

Use [migration/rollback instructions](../migrations/README.md) and [the authentication migration notes](authentication.md#legacy-data-and-migration). Preserve current account/document data before a rollback; keep the old unauthenticated application inaccessible if restoring pre-auth code.

## Changed files

| Files | Change |
| --- | --- |
| `scholarship_finder/auth.py` | Account creation, password hashing, Flask-Login, revocable sessions, CSRF, rate counters, private signing key, admin/cleanup commands |
| `scholarship_finder/access.py` | Central role checks, public/private policy, catalogue visibility, model summary, security/cache headers |
| `scholarship_finder/models.py` | User/session/rate-counter/document models and nullable profile ownership |
| `migrations/versions/0003_student_auth.py` | Additive auth/ownership migration and protected downgrade |
| `migrations/env.py` | Permit deliberate removal of empty auth tables during tested downgrade while retaining row/value preservation guards |
| `scholarship_finder/database.py`, `factory.py` | Revision check, private database permissions, auth/CSRF initialization, bounded in-memory request class |
| `scholarship_finder/profiles.py` | Account-derived profile ID; scheduled reminders skip unclaimed legacy profiles |
| `scholarship_finder/routes/authentication.py` | Registration/login/logout/session/CSRF endpoints and auth page/assets |
| `scholarship_finder/routes/documents.py` | Owner-filtered private result list/read/delete |
| `scholarship_finder/routes/__init__.py` | Register new endpoint modules |
| `scholarship_finder/routes/profiles.py` | Restrict saves/tracking to visible scholarships |
| `scholarship_finder/routes/scholarships.py` | Verified public catalogue/facets, admin review visibility |
| `scholarship_finder/routes/recommendations.py`, `sources.py`, `web.py` | Role-appropriate visibility and non-admin model summaries |
| `scholarship_finder/ocr.py` | Account-owned derived results; mask identifiers before both existing extraction passes |
| `scholarship_finder/uploads.py`, `document_storage.py`, `jobs.py` | No raw-upload disk spool; owner-result expiration and hourly cleanup |
| `auth.html`, `auth.js`, `index.html`, `script.js`, `style.css` | Sign-in/registration/logout UI, role visibility, CSRF-aware requests and cache-state handling |
| `requirements.txt`, `requirements-lock.txt` | Declare/pin Flask-Login 0.6.3, Flask-WTF 1.3.0 and WTForms 3.2.2 |
| `security_test_support.py`, `test_auth_security.py` | Real authenticated test clients and security regression checks |
| `tests.py`, `test_baseline.py`, `test_migrations.py` | Preserve feature tests under new auth policy; migration/legacy safety checks |
| `tools/smoke.py` | Test public access, private/admin rejection, headers and missing-CSRF rejection |
| `.env.example`, `.gitignore`, `AGENTS.md` | Security settings without secrets; signing-key exclusion; permanent ownership/CSRF rules |
| `README.md`, `docs/authentication.md`, `docs/task3-report.md`, historical architecture/migration notes | Current workflow, evidence, deployment and rollback guidance |

## Scope and limits

- Scraping logic, scholarship extraction rules, eligibility scoring and model training algorithms were not redesigned. The only OCR behavior adjustment masks identifiers before both existing passes, as required for privacy when storing private results.
- Raw uploads are never saved by the app; derived academic fields can still be sensitive. They are protected by ownership, non-cacheable responses, expiry, file permissions and backup privacy. SQLite data/backups are not application-encrypted, and complete PII detection or secure erasure is not claimed.
- No real certificate was processed and no model performance was fabricated. OCR security tests use synthetic fixtures/mocks in disposable databases.
- This task does not add email verification, automated password recovery, MFA, public deployment or administrator access to arbitrary student records. Production requires HTTPS and a separately configured signing key; local loopback remains usable over HTTP.
- A full browser click-through was not performed. Both JavaScript files pass syntax checks, and the HTTP/auth workflows are exercised through real Flask sessions and live endpoint checks.
- The existing private demo seed remains a dependency of the legacy import test on a source-only checkout. It was not added to Git and is no longer shown publicly.

Stopped after Task 3.
