# Task 7 — Scholarship details and official destinations

Completed 2026-10-25. Work stops after Task 7. Existing scholarship data was preserved; no source was enabled and no real destination was represented as verified without evidence.

## Production link verification report

The read-only audit inspected all 20 retained scholarship records and both destination fields:

| Result | Count |
| --- | ---: |
| Scholarship records inspected | 20 |
| Details/application destination slots inspected | 40 |
| Missing destinations | 23 |
| Stored destinations without independent link verification | 17 |
| Verified official destinations | 0 |
| External network checks performed | 0 |
| Automatically replaced URLs | 0 |
| Records deleted or automatically verified | 0 |

All 20 `details_url` values were missing. Seventeen records had legacy application destinations; these remain preserved as recorded values, with no confirmed action available. The legacy NSP Students URL is not assumed to be a scholarship-specific details page or a verified application destination. No provider homepage was substituted for a missing URL.

There are no actual verified URLs eligible for manual live testing: the public catalogue remains empty and all seven Task 5 sources remain blocked. The user's instruction to retain those blocks remains in force. Browser validation used clearly labeled synthetic records in a disposable database, never real source permission or scholarship verification.

Evidence: [before audit](../reports/task7-before-links.json), [final link report](../reports/task7-link-report.json), [data preservation](../reports/task7-preservation.json), [final database audit](../reports/task7-after-audit.json).

## Distinct URL behavior

The existing columns remain separate:

- `source_url`: discovery provenance, displayed as a recorded source rather than an application fallback.
- `details_url`: published scholarship-specific details/guidelines URL.
- `application_url`: published application destination, including a general official portal only when explicitly identified as such.

JSON serialization now exposes canonical `details_url` and `application_url` directly from their distinct database fields. `official_links` provides independently reviewed action availability and reasons; `internal_details_url` points to `/scholarships/<id>`. No missing URL is replaced by another URL field.

Cards open the internal details page. Its **View Official Scholarship** action uses a verified details destination. **Apply Now** uses a verified scholarship-specific application destination. A verified general application portal is labeled **Apply via Official Portal**, with an explanation that the user must select the scholarship there. Missing or unverified destinations display a clear unavailable message, without a clickable confirmed-official action.

Signed-in users retain the application-status tracking control on the new page, with the existing owner-scoped API and a real CSRF token. Anonymous readers see a sign-in link.

The internal page displays provider, description, published award, education level, course/year, category/state, marks, CGPA/scale, family-income ceiling, documents, opening date/deadline, scholarship verification date, and available field-evidence citations. Missing criteria remain unknown and the page does not confirm a student's eligibility. Evidence citations are labeled as provenance and do not imply every cited destination has passed independent official-link review.

Both `/scholarships/<id>` and `GET /api/scholarships/<id>` use the same verified-public-catalogue predicate as search. Pending/demo/rejected/archived records return 404 on these public routes, including for logged-in administrators. The protected review queue remains available to administrators.

External actions and evidence citations use a new tab, `rel="noopener noreferrer external"` and `referrerpolicy="no-referrer"`. Public details/API responses prevent caching. Jinja escapes source/provider/description/evidence text.

## Independent destination review

An administrator uses the existing review page's official-link form. Destination approval is separate from scholarship approval. It requires:

- Exact authorized provider hosts, with provider-domain evidence.
- Provider publication evidence and a quote identifying the stored destination.
- Explicit confirmation of the published link, availability, scholarship identity (or general portal), and complete checked redirect chain.
- A meaningful note, authenticated reviewer and server-generated checked/expiry timestamps.

A reviewed destination's proof is bound to the scholarship identity and all three URL fields. Changes invalidate the proof. Reviews expire after 14 days. Homepage/generic routes—including common index/default/localized-home variants—cannot be approved as scholarship-specific details. General portal approval is supported only for `application_url`, with its distinct label.

Invalid protocols, credentials, localhost/private/reserved literal addresses, nonstandard ports and unrelated destination/redirect hosts are rejected. Redirects must remain within the administrator-reviewed exact provider domains, finish on HTTPS and never downgrade HTTPS to HTTP. Provider authorization is an explicit human evidence review; it is not inferred from a title, public accessibility or a source URL. No real provider-domain approval was created in this task.

Administrator endpoints (normal session/role and CSRF controls retained):

```text
PATCH /api/admin/scholarships/<id>/links
POST  /api/admin/scholarships/<id>/links/recheck
GET   /api/admin/scholarships/<id>/links/history
```

Review requires both the inspected scholarship hash and inspected link-review hash, preventing stale overwrites. Explicit URL corrections preserve discovery provenance and unrelated data, record field history, and return the scholarship to review. Link decisions take a verified backup and retain before/after evidence in `official_link_audit`. There is no default administrator or hard-coded password.

## Broken and outdated links

A read-only offline audit checks proof validity/expiry without fetching. An apply audit returns expired, changed or invalid destination evidence to `needs_review`, clears current scholarship verification and records the decision in both link and catalogue audit history. Actions disappear immediately when proof is invalid, even before an apply audit. The scheduler runs offline expiry checks hourly.

Live rechecks are explicit and still require current Task 5 source permission. The network layer checks reviewed provider scope before each redirect request; it retains public-address, robots, rate-limit, size, timeout and retry protections. A 404/410, changed redirect, unrelated/generic destination, missing scholarship identity or failed availability check returns the link/scholarship to review. Permitted guideline PDFs are checked using extracted PDF text instead of treating binary transport text as scholarship content. Rechecks never grant verification.

Unknown/prohibited source permission prevents any request. That block is reported separately; it does not itself claim that a manually reviewed destination is broken. Live checks may persist source rate-limit cooldowns, so only the default offline audit is strictly read-only. The `--apply` flag controls scholarship/link invalidation.

```sh
.venv/bin/python tools/audit_links.py > reports/link-audit.json
.venv/bin/python tools/audit_links.py --apply
# Only for already reviewed links with current source automation permission:
.venv/bin/python tools/audit_links.py --check-live --apply
```

No live-check command was run against the production database in Task 7.

## Browser evidence and tests

Manual browser inspection on a disposable database verified these visible states:

| Temporary record | Browser observation |
| --- | --- |
| 1001 | View Official Scholarship → `https://provider.example/awards/1001`; Apply Now → `https://apply.example/awards/1001` |
| 1002 | View Official Scholarship → named award page; Apply via Official Portal → `https://apply.example/`, with a general-portal explanation |
| 1003 | Both official destinations unavailable; no fallback action or homepage link |

No `.example` external destination was visited. These are UI test targets only. The helper refuses to use the production database and labels the pages as offline software tests. A fixture-only response-banner error on static HTML was found during smoke testing, fixed in the helper, and the smoke checks then passed.

Screenshots:

- [Separate specific details and application actions](../reports/task7-specific-links.png)
- [Accurately labeled official portal](../reports/task7-official-portal.png)
- [Missing-link unavailable states](../reports/task7-missing-links.png)

![Offline fixture: distinct details and general application portal](../reports/task7-official-portal.png)

Final results: **214 pytest tests passed in 23.75 seconds**, **30 legacy unittest tests passed in 6.510 seconds**, and **27 temporary-server HTTP smoke checks passed**. Ruff, JavaScript syntax and `git diff --check` passed. Final automated results are recorded in [pytest output](../reports/task7-final-tests.txt), [original unittest output](../reports/task7-unittest.txt) and [temporary-server HTTP smoke](../reports/task7-http-smoke.json). Existing tests remain. Link tests cover distinct fields, absent/unverified links, unsafe/generic URLs, safe redirects, accurate portal labels, expiration/changed/broken links, blocked-source checks, PDF text, admin authorization/CSRF, stale decisions, retained audit backups, private-record protection and migration preservation. Synthetic test proof is never a real source verification.

## Migration, backups and preservation

Revision `0007_links` adds `official_links` and `official_link_audit`. It does not populate or rewrite scholarship URLs. All existing production table rows match the verified pre-migration backup exactly: **20 scholarships, 44 scrape runs, seven disabled sources, private records, prior audit histories and identity table**. Both new production tables are empty. Integrity is OK with no foreign-key violations.

Private checkpoints:

- Initial Task 7 checkpoint: `/Users/pradeep/Documents/Scholarship/private_backups/task7-20261024T165617Z/`.
- Completion checkpoint: `/Users/pradeep/Documents/Scholarship/private_backups/task7-final-20261025T032322Z/`.
- Verified completion database backup: `/Users/pradeep/Documents/Scholarship/private_backups/task7-final-20261025T032322Z/database/20261025T032322Z-225a9ae9/scholarships.sqlite3`.
- Verified immediate migration backup: `/Users/pradeep/Documents/Scholarship/private_backups/migrations/20261025T032411Z-322ed0da/scholarships.sqlite3`.

Backups, configuration secrets, private databases, audit reports and screenshots remain excluded from Git. Backup SHA-256 was checked against its manifest, every pre-existing table's rows were compared exactly, and SQLite integrity/foreign keys were checked. No production account, URL correction or link approval was created.

Execution from `/Users/pradeep/Documents/Scholarship`:

```sh
.venv/bin/python -m pytest -q > reports/task7-final-tests.txt
.venv/bin/python tools/db.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 upgrade head
.venv/bin/python tools/audit_links.py > reports/task7-link-report.json
.venv/bin/python tools/audit.py > reports/task7-after-audit.json
.venv/bin/python app.py
.venv/bin/python -m unittest tests.py > reports/task7-unittest.txt 2>&1
.venv/bin/python tools/browser_fixture_task7.py --db /private/tmp/scholarship-task7-browser-final-20261025.sqlite3 --port 5107
.venv/bin/python tools/smoke.py --base http://127.0.0.1:5107 > reports/task7-http-smoke.json
.venv/bin/python -m ruff check .
git diff --check
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check script.js
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check admin_review.js
```

For schema rollback, stop the application and scheduler first. Preserve current data and run:

```sh
.venv/bin/python tools/db.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 downgrade 0006_extraction
```

The command backs up first and refuses to discard populated link-review/audit history. Restore compatible Task 6 code before restarting against revision 0006, or re-upgrade before using current code. For a full restoration, retain a new current-state backup, verify the saved manifest and use SQLite's backup API. Never delete audit records to force downgrade.

## Changed files and limitations

New: `scholarship_finder/official_links.py`, `link_review.py`, `link_check.py`, `routes/details.py`, `templates/scholarship_detail.html`, `migrations/versions/0007_official_links.py`, `tools/audit_links.py`, `tools/browser_fixture_task7.py`, `scholarship_details.js`, `test_official_links.py`, this report.

Updated: models/database revision, record serialization, security redirect guard, route registration/access policy, admin-review response/UI, catalogue-audit schema compatibility, scheduled jobs, scholarship card/details actions and styling, migration test revision expectations, source-policy CLI compatibility, README, migrations guide and AGENTS.md.

Remaining limitation: there are zero independently verified real destinations, and no permitted live source for manual validation. Real provider evidence and permissible availability/redirect checks must be completed by an administrator before any official action can appear. The public catalogue is still empty. Legacy unittest output contains non-failing SQLite resource warnings; they remain visible in the test log. No scraping, OCR, model training or unrelated business behavior was changed. Work stops after Task 7.
