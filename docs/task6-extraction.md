# Task 6 — Source-specific scholarship extraction

Completed 2026-10-24, limited to fixture validation as explicitly requested after the registry review. All seven real sources remain blocked. **No live scholarship was fetched, accepted or independently verified.** This report distinguishes software fixture results from actual source results.

## Real extraction report

The read-only registry inspection found zero sources with current approved automation permission. No fetching or permission review was attempted. Existing unknown/prohibited/permission-required decisions from Task 5 were preserved.

| Source | Policy | Live result |
| --- | --- | --- |
| NSP | unknown | Blocked; not fetched |
| Buddy4Study | unknown | Blocked; not fetched |
| Vidyasaarathi | permission_required | Blocked; not fetched |
| myScheme | prohibited without written authorization | Blocked; not fetched |
| AICTE | unknown | Blocked; not fetched |
| UGC | unknown | Blocked; not fetched |
| Reliance Foundation | permission_required | Blocked; not fetched |

| Scope | Listings found | Accepted candidates | Rejected | Incomplete candidates | Blocked |
| --- | ---: | ---: | ---: | ---: | ---: |
| Real live sources | 0 | 0 | 0 | 0 | 7 sources |
| Offline HTML acceptance fixture | 1 | 1 | 3 unrelated links | 0 | 0 |
| Repeated end-to-end fixture run | 1 | 1 existing candidate, 0 inserts | 3 unrelated links | 0 | 0 |

The fixture represents one identifiable scholarship **within synthetic test material**, not a real funding opportunity. It is labeled as software test material in the HTML and report, uses reserved `.example` domains and is never imported into the user's database. The repeated run has one duplicate skipped and leaves exactly one candidate. Tests also cover incomplete/ambiguous data, blocked/unmatched PDFs and rejected detail pages; those separate cases do not inflate the successful fixture counts.

Machine-readable evidence: [read-only extraction report](../reports/task6-extraction.json). Its `live` section contains zero extraction counts and the seven blocked-source reasons; its separate `offline_fixture` section includes the actual parsed fixture values and URL/quote provenance. `tools/extraction_report.py` imports no Flask application, opens SQLite read-only/query-only and makes no network requests.

## Collection changes

The production collection path no longer feeds whole-page text, link titles or arbitrary JSON-LD into a generic scholarship regex. It requires `reviewed_html_v2`, instantiated with a **source-specific, reviewed markup contract** stored in that source's existing policy evidence. The old `generic_html_v1` and `nsp_students_v1` adapters cannot authorize collection. No replacement layout was invented for a real portal. A source needs actual inspected markup, tests and renewed permission review before it can be enabled.

A contract defines the exact listing container, individual card selector, details-link selector, published identifier attributes, scholarship details container, field selectors, optional next-page/empty-state selectors and explicitly associated guideline links. Whole-page roots are rejected. The contract is part of the permission scope hash: changing its selectors invalidates approval, just like changing source URL/domains/adapter. A versioned JSON field in the existing protected administrator review form records the definition. The reference contract at [fixtures/extraction/contract.json](../fixtures/extraction/contract.json) belongs only to the offline fixture; it is not an NSP/Buddy4Study/etc. parser definition.

The pipeline:

1. Rechecks the Task 5 permission and domain gates.
2. Finds only individual listing cards with a published source identifier and one details link.
3. Rejects navigation, generic categories, legal/site pages and obvious ads. Header/menu/footer/sidebar/ad/script content is excluded from field extraction. Unrelated news links outside the reviewed listing-card contract are not followed.
4. Follows the scholarship-specific detail URL and requires its published identifier to match the listing. Missing or changed detail markup does not fall back to listing or whole-page text.
5. Extracts only dedicated fields inside that scholarship's detail container.
6. Follows only guideline links associated with that detail record and permitted by the same registry/robots/domain checks.
7. Stores an accepted candidate pending review, with no `last_verified` value or independent-verification proof.

Limits are three listing pages, twenty detail pages and two guideline PDFs per detail. Pagination, details, PDFs and redirects retain the Task 5 access/robots/rate/timeout/retry controls. Access or rate-limit barriers halt further detail/guideline fetching rather than triggering fallback content. A malformed detail can be reported separately while other independent permitted details are processed. Empty parser matches are not reported as a genuine zero-result catalogue; a reviewed empty-state selector is required.

The legacy exported text helpers remain available for existing offline compatibility/NLP tests. They are not invoked by collection, and a mocked/old whole-page extraction payload is explicitly rejected by the collection service. Scraping, OCR and recommendations do not acquire a new keyword fallback.

## Fields, evidence and unknowns

Supported fields: name, provider, description, amount/currency, education level, course, year, category, state, minimum marks, minimum CGPA, grading scale, annual family-income ceiling, opening date, deadline, required documents, listing/source URL, details URL and published application URL.

No application URL is guessed from the listing/details URL. No provider, currency, CGPA scale, education level, amount or eligibility criterion is inferred from a portal name, title, navigation text or missing field. Amount text is preserved; a numeric amount is populated only for one unambiguous published amount. Ranges remain textual. Income in a different or unspecified currency is flagged for review, without conversion. Ambiguous dates and compound academic thresholds remain unknown. Missing eligibility never becomes a confirmed match.

Each extracted field retains its actual document URL, quoted value, selector/attribute (or PDF label and page), document SHA-256, retrieval timestamp and parser version. Listing and details URLs have evidence from the actual listing link. Same-origin published canonical links can identify URL aliases; cross-domain/ambiguous canonical declarations are retained as warnings rather than followed blindly. Details and PDF evidence use the final fetched URL after permitted redirects.

Missing/uncertain values use:

| Reason | Meaning |
| --- | --- |
| not_published | The inspected detail material did not publish a value for the reviewed field |
| extraction_failed | Published markup/value could not be parsed, or an associated guideline could not be inspected |
| not_applicable | The source explicitly says “Not applicable”/“N/A” |
| needs_review | Ambiguous date/value, compound criterion, conflicting official statements or unresolved currency/amount semantics |

The new `normalization_v2.py` applies only to records tagged `source-detail-v2`, preserving these reasons and field evidence in typed database projections. Historical `normalization_v1.py` and existing database records remain unchanged.

Guideline PDF support is conservative text extraction, not OCR. A PDF must have a published scholarship identifier matching its detail record before any fields are merged. Recognized dedicated labels supply values, with page-specific proof. Unmatched, encrypted, image-only, invalid or oversized PDFs produce explicit failures, never fabricated text. Conflicting HTML/PDF statements preserve both quotes and leave the field unknown for review.

## Duplicate and refresh protection

Revision `0006_extraction` adds `collection_identities`, with unique constraints on source namespace + published identifier and source namespace + canonical details URL. A SQLite `BEGIN IMMEDIATE` transaction serializes candidate identity lookup/insert/update, including concurrent runs.

Source identifiers and canonical URL aliases can find an existing candidate. URL reuse for a different identifier, conflicting identifier/URL matches, changed providers and multiple matching legacy rows require manual review. No broad punctuation-stripping or cross-provider/source name merge occurs. Different award cycles with different identifiers/URLs remain distinct even when names match. Legacy adoption requires the same canonical detail URL and exact normalized name/provider; existing demo/test/fixture rows are never adopted as real candidates.

Updates preserve unrelated legacy JSON and write field-change history. When a published value disappears, the current projection becomes unknown while the prior value remains in history. Existing saved/tracked subscriber notification behavior is retained for substantive field changes. Rejected/archived/demo lifecycle decisions are not automatically restored. New candidates and changed active candidates require independent review; extraction never verifies a scholarship.

Run reports now separate found listings, accepted candidates, pending review, structural validation, unrelated/rejected links, incomplete candidates, blocked documents, per-item errors and inserted/updated/skipped identities. “Accepted” means retained for review, not public or eligible.

## Tests and acceptance evidence

Final results: **184 pytest tests passed in 22.75 seconds**, **30 original unittest tests passed in 7.072 seconds**, and **27 temporary-database HTTP checks passed**. Ruff, JavaScript syntax and `git diff --check` passed. The unittest run emitted a non-failing resource warning; it is retained in the output rather than hidden. The original tests were retained; their pagination/collection fixtures now use explicit source markup contracts. New candidate-storage tests use separate temporary databases so their identity histories cannot alter other suites' pagination results.

Coverage includes:

- Exactly one candidate from one scholarship and three navigation links; the three links are not fetched.
- Correct published amount, dates, levels, courses, years, categories, states, marks, CGPA/scale, income, documents and official-link fields.
- URL/excerpt/hash evidence and no footer/advertisement field contamination.
- Repeated and concurrent ingestion with exactly one stored identity.
- Distinct sources/cycles and identity-conflict refusal.
- Missing application/provider fields without invented fallbacks; ambiguous dates/ranges/compound thresholds and all four missing reasons.
- Matched PDF guidelines, page provenance, conflicting evidence, blocked/invalid/unmatched PDFs.
- Changed source contracts invalidating permission; no whole-page parser roots or legacy adapter approval.
- End-to-end authorized fixture collection with run counts, pending status and duplicate-skipped counts on rerun.
- Field-history/notification retention and unknown refreshes.
- Migration preservation, upgrade/downgrade/upgrade on disposable fixtures and refusal to drop populated identity history.
- Existing authentication, CSRF, ownership, source-policy, public-catalogue and legacy functionality tests.

Live-source accuracy against actual content is **not verified** because no source has approved automation permission and the user explicitly instructed that all seven remain blocked. The fixture assertions are not represented as real source validation.

Evidence: [pytest](../reports/task6-tests.txt), [original unittest suite](../reports/task6-unittest.txt), [temporary-database startup/HTTP checks](../reports/task6-http-smoke.json).

## Database protection, execution and rollback

Verified pre-task checkpoint:

`/Users/pradeep/Documents/Scholarship/private_backups/task6-20261024T163158Z/`

Verified pre-task database:

`/Users/pradeep/Documents/Scholarship/private_backups/task6-20261024T163158Z/database/20261024T163158Z-1628dcac/scholarships.sqlite3`

Verified immediate pre-migration database:

`/Users/pradeep/Documents/Scholarship/private_backups/migrations/20261024T164539Z-0ac83ffc/scholarships.sqlite3`

The migration adds the empty identity table and advances the schema version only. Every existing table's full values match the pre-task backup: **20 scholarships, 44 scrape runs, seven disabled sources, accounts/private data and both prior audit histories**. Integrity is OK with no foreign-key violations. No production identity/candidate was inserted. See [preservation report](../reports/task6-preservation.json) and [read-only final audit](../reports/task6-after-audit.json).

Commands executed from `/Users/pradeep/Documents/Scholarship`:

```sh
.venv/bin/python -m pytest -q > reports/task6-tests.txt
kill -TERM 10770
.venv/bin/python tools/db.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 upgrade head
.venv/bin/python tools/audit.py > reports/task6-after-audit.json
.venv/bin/python tools/extraction_report.py > reports/task6-extraction.json
.venv/bin/python app.py
.venv/bin/python -m unittest tests.py > reports/task6-unittest.txt 2>&1
.venv/bin/python -m ruff check .
git diff --check
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check script.js
```

Additional Python checks verified backup SHA-256/manifests, compared every existing table row exactly, and checked integrity/foreign keys. HTTP smoke ran against a separate short-lived server on port 5106 with a temporary `SCHOLARSHIP_DB_PATH` and signing-secret file, then terminated that test server. The actual local application was restarted on port 5000 with all seven sources still disabled.

To roll back only the empty identity schema, stop the application/scheduler first and run:

```sh
.venv/bin/python tools/db.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 downgrade 0005_sources
```

This takes a verified backup. It refuses if identity rows exist, so no identity history can silently disappear. Older application code compatible with schema 0005 must be restored from the private code checkpoint before restarting; alternatively re-upgrade to head and use the current code. Preserve current database/configuration before any full backup restoration, verify its manifest and use SQLite's online backup API. Do not delete identity/audit rows to force a downgrade or re-enable a source as part of rollback.

## Changed files and remaining limits

New: `scholarship_finder/parsers/{__init__,schema,values,html,pdf}.py`, `collection.py`, `candidate_storage.py`, `normalization_v2.py`, `migrations/versions/0006_collection_identity.py`, `fixtures/extraction/{contract.json,listing.html,detail.html}`, `test_source_extraction.py`, `tools/extraction_report.py`, this report.

Updated: `scholarship_finder/scraping.py`, `source_policy.py`, `models.py`, `database.py`, `catalogue_audit.py`; `tools/source_policy.py`; `index.html`, `script.js`; `security_test_support.py`, `tests.py`, `test_source_policy.py`, `test_migrations.py`; README, AGENTS.md and migration documentation.

All real portal parser layouts and live accuracy remain unverified. No source-specific contract should be copied from the fixture to a real portal. Actual authorized source markup and guidelines must be inspected and tested before any real adapter is enabled. Scanned PDFs require later OCR/manual review. No production data was scraped, imported, reclassified or deleted, and no model was trained. Work stops after Task 6.
