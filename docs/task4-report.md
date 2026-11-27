# Task 4 — Scholarship catalogue cleanup

Completed 2026-10-24. Work stopped after Task 4. No scholarship was automatically verified, no external website was fetched, and no record was deleted.

## Before and after

| Stored status | Before | After |
| --- | ---: | ---: |
| demo | 3 | 3 |
| verified | 1 | 0 |
| needs_review | 16 | 1 |
| rejected | 0 | 16 |
| Total retained | 20 | 20 |

The legacy public policy exposed one record. The new policy exposes **zero**: the NSP/CSSS announcement (ID 4) had a legacy verification timestamp but its field evidence still required review. It has not been independently verified. Its previous timestamp is retained in the audit log and backup. Demos 1–3 were already labeled correctly. Eight navigation/site-information records, one regulatory page and seven generic listings were rejected. No distinct advertisement was found among these 20 records; advertisement exclusion is covered by tests.

All scholarship details and original JSON are unchanged. Only lifecycle status, current verification timestamp, status-change timestamp and verification proof are eligible for cleanup updates. Existing related tables match the pre-cleanup backup exactly. SQLite integrity is OK; no foreign-key violations. Audit run `22737d64a3b243e182bd431db16d18c7` records all 20 decisions, including the three unchanged demos.

## Exact decisions

| ID | Scholarship/page | Before | After | Reason |
| --- | --- | --- | --- | --- |
| 1 | Demo Merit Support Scholarship | demo | demo | sample_or_test_record |
| 2 | Demo Rural Women STEM Grant | demo | demo | sample_or_test_record |
| 3 | Demo First Graduate College Aid | demo | demo | sample_or_test_record |
| 4 | PM-USP – Central Sector Scheme Of Scholarship For College And University Students (CSSS) (Merit Based Scheme) | verified | needs_review | independent_review_required |
| 5 | View More | needs_review | rejected | navigation_or_site_information |
| 6 | View More | needs_review | rejected | navigation_or_site_information |
| 7 | About Us | needs_review | rejected | navigation_or_site_information |
| 8 | Contact Us | needs_review | rejected | navigation_or_site_information |
| 9 | Screen Reader | needs_review | rejected | navigation_or_site_information |
| 10 | Accessibility Statement | needs_review | rejected | navigation_or_site_information |
| 11 | Frequently Asked Questions | needs_review | rejected | navigation_or_site_information |
| 12 | Disclaimer | needs_review | rejected | navigation_or_site_information |
| 13 | Regulation Processing of proposals for grant of approval | needs_review | rejected | unrelated_regulatory_page |
| 14 | Scholarships and Grants Scholarship and Grant Scheme | needs_review | rejected | generic_scheme_listing |
| 15 | Schemes | needs_review | rejected | generic_scheme_listing |
| 16 | Overview An Overview of various schemes | needs_review | rejected | generic_scheme_listing |
| 17 | Faculty Development Schemes Information about various Faculty related schemes | needs_review | rejected | generic_scheme_listing |
| 18 | Students Development Schemes Explore various schemes related to student development | needs_review | rejected | generic_scheme_listing |
| 19 | Institutional Development Schemes Explore various institutional development schemes | needs_review | rejected | generic_scheme_listing |
| 20 | General Schemes Schemes to promote co-ordinated development in India | needs_review | rejected | generic_scheme_listing |

Full local evidence: [before audit](../reports/task4-before-audit.json), [reviewed dry run](../reports/task4-dry-run.json), [applied decisions](../reports/task4-apply.json), [after audit](../reports/task4-after-audit.json), [preservation checks](../reports/task4-preservation.json), [disposable-copy apply/revert rehearsal](../reports/task4-rehearsal.json). Reports and backups are local/private.

## Review workflow and publication

Sign in as administrator and open `/admin/review`. Search/filter all statuses, inspect source URLs, missing fields, raw evidence and audit history. Approval requires an explicit independent-source confirmation, source evidence URL and meaningful review note. The server records the reviewer, time and a hash of the source-backed record. Changing that data invalidates publication until reviewed again. Approval does not invent missing eligibility or award information. Known demos/navigation/advertisements/generic listings cannot be approved as scholarships. Restore returns rejected/archived records to `needs_review`; it never republishes them. Demo labels remain protected.

Public search, facets, recommendations, totals and 30-day deadline counters use one publication predicate, including when the caller is an administrator. An admin-only queue supplies pending/rejected records separately. Review operations require an admin session, valid CSRF and the inspected row hash; concurrent changes return 409. The legacy review/status API paths delegate to the same backed-up, audited operations. Old one-click verification was replaced with the review page.

No administrator account was created or credential changed. If needed, create one locally with `.venv/bin/python -m flask --app app create-admin` (hidden password prompt), then sign in at `/auth`.

## Safety and rollback

Pre-task code/config checkpoint: `/Users/pradeep/Documents/Scholarship/private_backups/task4-20261024T155506Z/`.
Verified pre-task database: `/Users/pradeep/Documents/Scholarship/private_backups/task4-20261024T155506Z/database/20261024T155506Z-8ef845e3/scholarships.sqlite3`.
Pre-schema-migration database: `/Users/pradeep/Documents/Scholarship/private_backups/migrations/20261024T161252Z-7bd7f8d3/scholarships.sqlite3`.
Verified immediate pre-cleanup database: `/Users/pradeep/Documents/Scholarship/private_backups/migrations/20261024T161252Z-76afe9ea/scholarships.sqlite3`.
Each database backup has a sibling verification manifest. Secrets/configuration remain private and excluded from Git.

Run from `/Users/pradeep/Documents/Scholarship`. Dry-run is read-only and imports no Flask application:

```sh
.venv/bin/python tools/clean_catalogue.py --db /absolute/path.sqlite3 dry-run > reports/proposed-cleanup.json
.venv/bin/python tools/clean_catalogue.py --db /absolute/path.sqlite3 apply --plan reports/proposed-cleanup.json
```

Apply rechecks every original row and rejects a stale/tampered plan. Every write transaction takes a verified online backup first. The current post-cleanup dry run proposes zero further status changes.

To reverse this cleanup, stop the server/scheduler first and run:

```sh
.venv/bin/python tools/clean_catalogue.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 revert --run-id 22737d64a3b243e182bd431db16d18c7
.venv/bin/python tools/audit.py
.venv/bin/python app.py
```

Reversion adds another audit run, restores the exact prior lifecycle values, and refuses the entire transaction if any affected record has changed since the target run. It never overwrites later edits or removes audit history. A restored legacy `verified` label without valid independent evidence still cannot publish under the current policy. Migration `0004_catalogue` adds proof and audit tables; downgrade refuses populated proof/audit history. Do not delete history to force a downgrade. Full code/schema rollback requires preserving current data first and restoring a compatible verified backup as described in the migration guide.

## Validation

- `python -m pytest -q`: **119 passed** (19.86 s), including all existing tests and security/migration coverage. Tests use disposable databases and real authenticated CSRF-protected clients.
- `python -m unittest tests.py`: **30 passed** (see local output).
- Read-only/local denied-request HTTP smoke: **27 expected responses**, including successful startup, empty public catalogue, protected admin page/assets/APIs and CSRF rejection.
- Ruff, `git diff --check`, JavaScript syntax checks and `pip check`: passed.
- Actual database copy migration/apply/revert rehearsal: 20 records and all original scholarship values restored exactly. Upgrade/downgrade protections are tested with disposable copies.
- Acceptance coverage includes demo/navigation/ad exclusion, no title-only verification, authorized rejected/pending visibility, public/admin catalogue consistency, dashboard/facet/deadline agreement, explicit approval evidence, stale-review protection and reversible audit history.

Outputs: [pytest](../reports/task4-final-tests.txt), [legacy unittest](../reports/task4-unittest.txt), [HTTP smoke](../reports/task4-http-smoke.json).

## Changed files for Task 4

New: `scholarship_finder/catalogue_policy.py`, `scholarship_finder/catalogue_audit.py`, `scholarship_finder/routes/admin_review.py`, `migrations/versions/0004_catalogue_audit.py`, `tools/clean_catalogue.py`, `admin_review.html`, `admin_review.js`, `test_catalogue_cleanup.py`, this report.

Updated: models/database revision; route registration/access/catalogue/source dashboard handlers; record serialization; root HTML/JavaScript/CSS; audit/smoke tools; existing security/migration/legacy test fixtures and helpers; README, migration/authentication documentation and AGENTS.md. Existing tests were retained; private review fixtures now use the dedicated admin queue and explicit synthetic verification evidence only in temporary databases.

## Remaining limitations

There are no independently verified public scholarships yet. Nineteen structurally incomplete/invalid records remain preserved for audit, not publicly advertised. Missing award/eligibility information remains unknown. Actual source verification and new data collection are future work. No model was trained; no trained artifact exists. The app is running on localhost with the existing development server.

## Exact final execution commands

```sh
kill -TERM 8956
.venv/bin/python tools/db.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 upgrade head
.venv/bin/python tools/clean_catalogue.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 apply --plan reports/task4-dry-run.json > reports/task4-apply.json
.venv/bin/python app.py
.venv/bin/python tools/audit.py > reports/task4-after-audit.json
.venv/bin/python tools/clean_catalogue.py dry-run > reports/task4-after-plan.json
.venv/bin/python -m pytest -q > reports/task4-final-tests.txt
.venv/bin/python -m unittest tests.py > reports/task4-unittest.txt 2>&1
.venv/bin/python tools/smoke.py > reports/task4-http-smoke.json
.venv/bin/python -m ruff check .
.venv/bin/python -m pip check
git diff --check
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check script.js
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check admin_review.js
```

Additional Python verification compared every retained scholarship field except the four audited lifecycle/proof fields against the immediate pre-cleanup backup, compared all other existing tables exactly, checked backup SHA-256 against its manifest, and checked integrity/foreign keys. These results are recorded in the linked preservation report.
