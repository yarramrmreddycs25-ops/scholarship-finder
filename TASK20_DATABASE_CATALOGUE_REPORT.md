# Task 20 — Database-driven catalogue transition

**Date:** 26 October 2026  
**Project:** `/Users/pradeep/Documents/Scholarship`

## Result

Scholarship search and recommendations continue to read the existing SQLite catalogue. I disabled automatic scholarship collection and schedule execution by default, retained the adapters/source registry/history for audit, and kept the existing administrator manual import and verification workflow. No production scholarship, user, profile, saved-item or application-history row was added, deleted or altered.

The population target is **not met**: there are still **zero verified public scholarships**. I researched three Indian scholarship programme sources but imported none: current reuse permission was not established for all required content, and the pages/materials reviewed did not collectively establish current complete fields and individually verified official application destinations. Keeping the catalogue empty is preferable to publishing incomplete or unauthorized copies.

## Before-change backup and database inventory

Before source changes, I took a SQLite online backup and a private project-file archive:

- Database: `private_backups/task20/pre-change/scholarships.sqlite3` (mode `0600`)
- Pre-change environment template: `private_backups/task20/pre-change/.env.example` (mode `0600`)
- Project files: `private_backups/task20/pre-change/project-files.tar.gz` (mode `0600`; excludes `.git`, virtualenv, databases, private data/backups, uploads, secrets and model/data artifacts)
- The backup integrity check was `ok`; foreign-key issues were `0`.
- Backup counts: 29 scholarship rows, 113 sources, 2 user accounts, 3 profiles and 2 application-history rows.

I made no application-driven scholarship/account/profile/application changes and no database/schema migration. While the pre-existing worker was still running, it completed historical scheduled run 52 against the approved GOV.UK source; the run deduplicated to record 29 and inserted or updated zero scholarship rows. The existing `ScrapeRun` and source health metadata were retained, and run 52 is present in the backup. Final read-only audit reports SQLite integrity `ok`, zero foreign-key issues and the same retained catalogue counts.

## Catalogue and research counts

| Measure | Result |
|---|---:|
| Indian scholarship programmes researched from official material | 3 |
| Genuine Indian records imported in this task | 0 |
| Complete records independently verified in this task | 0 |
| Public verified scholarships | **0** |
| Existing records awaiting review | 10 |
| Existing rejected records | 16 |
| Existing demos excluded from public results | 3 |
| Existing structurally invalid records reported by read-only audit | 27 |
| Historical duplicate-skip events in all scrape logs | 27 across 14 runs; four recent Chevening runs each deduplicated to record 29 |

The three programme sources examined were:

1. PM-USP Central Sector Scheme of Scholarship for College and University Students. The [National Scholarship Portal's AY 2026–27 page](https://scholarships.gov.in/Students) identifies renewal closing dates, but does not itself establish reuse rights for copying scheme details into this product or provide a complete fresh-application record with all required fields. I did not find sufficient current evidence to publish it.
2. DEPwD Post-Matric Scholarship for Students with Disabilities. The official [scheme page](https://depwd.gov.in/en/scholarship-post-matric/) lists student groups, thresholds and award components. DEPwD's [copyright policy](https://depwd.gov.in/en/copyright-policy/) says website contents may not be reproduced without due permission. The page also does not supply an individually verified current application destination and all required publication fields. No copy was imported.
3. Ministry of Tribal Affairs Post-Matric Scholarship for ST students. The official [scholarship page](https://tribal.nic.in/Scholarship.aspx) describes the scheme, income limit and maintenance range. The current year/application period and relevant content reuse permission were not established to the standard required for publication. No copy was imported.

The [Government Open Data License—India](https://data.gov.in/Godl) licenses the datasets/resources specifically published through the OGD portal, subject to its terms and attribution. The scholarship-related OGD resources I found were beneficiary/fund statistics or scheme-name listings, not current individual opportunity records with eligibility, deadlines and official application links. They were not converted into scholarship records.

The existing Chevening record is a genuine non-Indian opportunity, not a new Indian catalogue item. The latest historical live run found it again and deduplicated to record 29: one discovered, zero structurally validated, one incomplete, one duplicate skipped and zero inserted. Across the historical log, 27 duplicate-skip events appear in 14 runs; these are repeat detections, not 27 distinct current opportunities. Its application URL is missing, detailed eligibility fields are unpublished, the record lacks independent verification evidence, and its 6 October 2026 deadline has passed. It remains unpublished in `needs_review`.

## Collection changes

The existing source-specific scraping code remains in the repository, but the application now defaults to database-only scholarship discovery:

- `SCHOLARSHIP_COLLECTION_ENABLED` defaults to `0` and is shown as disabled in `.env.example`.
- Admin scrape, manual source collect and PDF collection endpoints return `409 collection_disabled` in normal operation.
- Direct registered-source scrape/extraction checks fail closed while disabled.
- Durable admission refuses scrape/PDF jobs while disabled; stale queued jobs cannot execute collection work.
- The worker no longer queues historical source schedules. The inline scheduler no longer registers scholarship collection.
- The schedule endpoint refuses a new schedule and still permits an administrator to clear a retained schedule.
- The Sources & Collection page explains that stored records and reviewed manual entry are the current path; it retains source permission, health, history and review information.
- Existing manual import, candidate review, link evidence and approval paths remain available. Manual imports remain pending until independent verification and administrator approval.

One old daily schedule remains stored on GOV.UK source 112 for historical audit, but the worker ignores it. No schema change or database migration was necessary. Future restoration requires a deliberate opt-in and a fresh permission/parser/link review; an opt-in alone cannot approve a source or scholarship.

## Recommendation and model status

The existing recommendation endpoint's catalogue loader queries stored scholarship rows and filters them using the same independent-publication predicate as the public explorer. The deterministic eligibility/ranking path remains available; its application behavior is covered by existing API and ranking tests. With zero published database records, real catalogue recommendations are naturally empty.

No trained ML artifact, metadata file or model metadata row is present in the production audit. Recommendation ordering therefore uses the existing deterministic fallback. No training or model replacement was performed, and no model performance claim is made.

## Tests and runtime evidence

Commands run using the project's existing virtual environment; pytest selects a temporary `SCHOLARSHIP_DB_PATH` before project modules load:

```text
.venv/bin/python -m ruff check .                       All checks passed
.venv/bin/python -m pytest -q --tb=short               578 passed, 1 SciPy deprecation warning
.venv/bin/python -m unittest tests -q                  30 passed
.venv/bin/python -m pytest -q e2e --tb=short            9 passed
.venv/bin/python -m pytest -q test_discovery_collection.py test_source_policy.py test_operations.py --tb=short
                                                       77 passed
.venv/bin/python tools/audit.py --db "$PWD/scholarships.sqlite3"
  integrity=['ok']; foreign-key issues=0; scholarships=29;
  status counts: needs_review=10, rejected=16, demo=3;
  verified/public catalogue=0; sources=113; active jobs=0;
  source schedules stored=1 but inactive; models unavailable;
  invalid structural records=27.
```

The new disabled-mode test verifies `/api/scrape`, `/api/collect`, PDF extraction, schedule creation, direct source fetch, worker due-source queue and scheduled collection refuse work without creating jobs, scrape-run rows or scholarship rows. Existing browser tests verify the student-facing routes and authentication behavior against isolated synthetic records; they do not prove the existence of genuine published records or live official application links.

The previous local web process was no longer listening when this task ended. The pre-change worker completed run 52 as described above; it was stopped and replaced by the updated worker with `SCHOLARSHIP_COLLECTION_ENABLED=0`. Port 5000 is owned by macOS Control Center, so I did not bind the app there or claim a live production UI check. The browser suite launched its own test app on disposable data. No production accounts were used or changed.

## Files changed

- Collection gating and no-schedule behavior: `scholarship_finder/source_policy.py`, `durable_jobs.py`, `discovery.py`, `jobs.py`, `worker.py`, `scraping.py`, `routes/sources.py`, `routes/discovery.py`.
- Operator UI/configuration: `source_discovery.html`, `source_discovery.js`, `.env.example`.
- Test isolation/coverage: `conftest.py`, `tests.py`, `test_discovery_collection.py`.
- Current operating documentation: `README.md`, `docs/deployment.md`, `docs/discovery-and-collection.md`.
- This report.

No existing test was removed. No database/schema change was made by this implementation; the pre-existing worker's historical run write is recorded above.

## Startup commands

Run the worker and web app in separate terminals from the project directory. Explicitly keep collection disabled:

```sh
export SCHOLARSHIP_COLLECTION_ENABLED=0
.venv/bin/python tools/db.py upgrade head
.venv/bin/python -m scholarship_finder.worker
```

In a second terminal:

```sh
export SCHOLARSHIP_COLLECTION_ENABLED=0
HOST=127.0.0.1 PORT=5001 .venv/bin/python app.py
```

The current default is database-first and does not require external source access for scholarship browsing or recommendations.
