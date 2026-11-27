# Task 2 delivery — backend architecture and database repair

Completed on 2026-10-24 in the existing project. Task 2 ends here.

## Outcome

The backend is split into a Flask composition root, domain-specific route modules, models, database binding, security, scraping, offline extraction, OCR, eligibility, model recommendations, profile/reminder helpers and explicit background-job startup. `app.py`, existing endpoint paths and legacy response fields remain available. The frontend was not rebuilt or edited.

The live database was upgraded to `0002_normalized` after rehearsal on a disposable copy. All original values in all ten legacy tables—including raw scholarship JSON—match the pre-refactor backup. No production record was deleted, rewritten or replaced. Additive fields, field-level provenance/missing reasons and a constrained six-value lifecycle are now stored.

The server was restarted and is running at `http://127.0.0.1:5000`. Scheduled jobs retain the existing intervals and are started explicitly by the server entry point. No live collection, real OCR document processing or genuine model training was performed during this task.

## Deliverables

- [Architecture diagram, module map, normalized schema and API contracts](architecture.md)
- [Migration and rollback instructions](../migrations/README.md)
- [Alembic configuration](../alembic.ini) and protected [migration environment](../migrations/env.py)
- [Revision 0001: legacy baseline adoption](../migrations/versions/0001_legacy_baseline.py)
- [Revision 0002: normalized scholarship fields](../migrations/versions/0002_normalized_scholarships.py)
- [Migration and normalization tests](../test_migrations.py)

## Safety checkpoints

Pre-refactor code/configuration/database checkpoint:

`/Users/pradeep/Documents/Scholarship/private_backups/task2-20261024T142013Z/`

Locked, verified online backup immediately before the live migration:

`/Users/pradeep/Documents/Scholarship/private_backups/migrations/20261024T143405Z-245de807/scholarships.sqlite3`

Each has a SHA-256 manifest. Both manifests were reverified after migration and HTTP checks. The online backup was checked for integrity and compared to its source. Backups, local reports, private JSON, credentials, databases, training files and artifacts remain excluded from Git. The existing branch is `codex/task1-safe-baseline`; there is still no commit because Git author identity is not configured. No identity was invented or changed.

## Live migration evidence

| Check | Result |
| --- | --- |
| Revision | `0002_normalized` |
| Scholarships | 20 preserved |
| Profiles | 1 preserved |
| Applications | 2 preserved |
| Sources | 7 preserved |
| Scrape runs | 44 preserved |
| Saved, notifications, model metadata, scholarship changes, reminder settings | All remain at 0 |
| Original legacy values and JSON | Exact match with pre-refactor backup |
| SQLite integrity | `ok` |
| Foreign-key violations | 0 |
| Lifecycle after migration | 3 demo, 16 needs_review, 1 verified |

The single verified lifecycle value preserves a pre-existing `last_verified` timestamp; it is not a new provider verification. The audit still reports 19 structurally invalid records and no trained model artifact. Invalid records remain stored for review; no missing award, requirement, date, grading scale or URL was invented.

## Test evidence

Final pytest command:

```sh
.venv/bin/python -m pytest -q
```

Result: **43 passed in 5.92 seconds**, including all 30 existing tests. Separate legacy runner: **30 passed in 3.244 seconds** with `.venv/bin/python -m unittest tests.py`.

Coverage includes:

- Actual database online copy: upgrade → downgrade to `0001_legacy` → upgrade, comparing all original table values after every step; the live file remains untouched by the test.
- Synthetic legacy fixture: preserve raw JSON/extra keys, separate URLs, nullable dates, unknown grading scale, recorded field evidence and existing verification timestamps.
- Older missing scrape-result column: explicit adoption preserves scrape rows.
- Failed schema adoption: transaction rolls back without partial DDL or data loss.
- Downgrade past a populated baseline: refused and rolled back.
- Lifecycle/evidence rollback archive: explicit archived status and timestamp survive the round trip.
- SQL lifecycle check constraint: unsupported values rejected.
- ORM writes: typed projection updates with legacy data; manual import updates persist both the JSON and canonical values across new sessions.
- Unknown/ambiguous/invalid values: remain unknown and carry reasons.
- Imports: services/models create neither a database nor scheduler threads.
- Existing unversioned database: application refuses an implicit upgrade.
- Canonical imports and lifecycle API: demo promotion blocked, reviewer updates persisted, archived opportunities excluded, imported verification claims do not grant verification.
- Alembic schema comparison: no pending model/schema drift after migration.
- Isolated startup: existing pages/assets and key APIs return HTTP 200.

Additional checks:

```sh
.venv/bin/python -m ruff check .
.venv/bin/python -m pip check
.venv/bin/python -m compileall -q app.py scholarship_finder migrations tools test_migrations.py
git diff --check
.venv/bin/python tools/smoke.py
```

Configured lint, dependency checks, compilation and whitespace checks pass. The read-only HTTP smoke check against the final running server returned 200 for all 11 checked routes: `/`, `/style.css`, `/script.js`, `/api/status`, `/api/scholarships`, `/api/scholarships/facets`, `/api/dashboard`, `/api/sources`, `/api/profile`, `/api/saved`, `/api/applications`. It also checked for canonical fields in scholarship responses without logging response data.

Local ignored evidence files: `reports/task2-final-tests.txt`, `reports/task2-unittest.txt`, `reports/task2-http-smoke.json`, `reports/task2-live-migration.json`, `reports/task2-audit-before.json`, `reports/task2-audit-after.json`.

## Commands used for migration and operation

```sh
.venv/bin/python -m pip install 'alembic>=1.16,<2'
.venv/bin/python -m alembic --version
.venv/bin/python -m pytest -q
.venv/bin/python tools/audit.py > reports/task2-audit-before.json
lsof scholarships.sqlite3
ps -p 5603 -o pid,ppid,command
kill -TERM 5603
.venv/bin/python tools/db.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 upgrade head
.venv/bin/python app.py
.venv/bin/python tools/audit.py > reports/task2-audit-after.json
.venv/bin/python tools/smoke.py > reports/task2-http-smoke.json
```

The existing Flask process was identified before stopping it. A second Flask-only restart (`kill -TERM 7370`, then `.venv/bin/python app.py`) loaded the final tested JSON synchronization fix. The unrelated macOS Control Center process was left alone. Network/package installation, process inspection/stops and local server binding/HTTP requests required sandbox escalation; they succeeded. Disposable migrations were invoked by the test helper through the same protected Alembic environment. Inline verification scripts compared backup hashes and every original table value without printing personal records.

## Files changed

- `app.py`: compatible facade and server entry point.
- `scholarship_finder/`: new backend package and domain modules (see architecture map).
- `alembic.ini`, `migrations/`: explicit schema history, verified backups, transactions and rollback archive.
- `tools/audit.py`: normal import of side-effect-free validation, plus lifecycle counts.
- `tools/backup.py`, `tools/db.py`, `tools/smoke.py`: operational helpers.
- `tests.py`: only two mock-context lines now target the moved scraping dependencies; no tests or assertions removed.
- `test_baseline.py`: startup now asserts no import-started scheduler.
- `test_migrations.py`: eleven migration/normalization/architecture/API tests.
- `requirements.txt`, `requirements-lock.txt`: Alembic and its pinned Mako dependency.
- `README.md`, `docs/`, `migrations/README.md`: current startup, architecture, evidence and rollback instructions.
- Live SQLite: additive migration only; private and ignored.

## Remaining limitations

- The pre-existing public demo listing conflicts with the permanent rule; the original test expects it. No new demo was added to the live database. Public demo exclusion remains a separately scoped task under `AGENTS.md`.
- Existing invalid/incomplete scraped records were preserved, not corrected by guessing. Historical scrape-success labels do not prove present-day record quality.
- The scraper/extractor, OCR algorithms and model pipeline were moved, not redesigned. Existing same-site redirect robots coverage, the OCR second extraction pass and legacy eligibility grading-scale assumptions remain known issues.
- Projected columns are maintained for ORM writes through replacement legacy JSON values. Raw SQL/bulk writes or in-place JSON mutations bypass that compatibility boundary; use a separately tested migration for external data changes.
- Malformed legacy JSON is preserved and readable as unknown. Review/status edits and manual-import merges refuse to silently replace malformed data; collector behavior on arbitrary damaged legacy payloads is not a general repair tool.
- List fields are canonical JSON arrays, not separate relational eligibility lookup tables. A later lookup-table change would need another migration.
- The prototype still lacks authentication/CSRF protection. No public deployment was performed.
- No Node.js syntax check or real Tesseract OCR check was possible; the frontend is unchanged. Python fixture-based OCR tests pass.
- The private legacy seed is still needed by the original seed-import test on a fresh source-only checkout. Existing local tests pass with the preserved seed; no private seed was added to Git.
- The environment inherits Task 1 system packages; a wholly clean install of the entire lock was not repeated. Exact current versions are pinned, and `pip check` passes.

Task 2 is complete. No subsequent task was started.
