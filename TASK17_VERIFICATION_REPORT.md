# Task 17 verification report — 26 October 2026

**Task 17 is incomplete. Zero real scholarships were published.** The manual curation workflow has been repaired and real candidate information recorded, but current individual guidelines, eligibility completeness and suitable official destinations could not be fully verified. No demo, fixture or uncertain scholarship was promoted to fill the catalogue.

## Actual database result

| Measure | Before this change | After |
|---|---:|---:|
| Stored records | 27 | 28 |
| Verified public scholarships | 0 | 0 |
| Incomplete / awaiting review | 8 | 9 |
| Rejected invalid/navigation records | 16 | 16 |
| Demos | 3 | 3 |
| Enabled automated sources | 0 | 0 |

The supplied 20-record summary was outdated: seven additional manual imports already existed when the verified checkpoint was taken. Those imports were preserved. Their rights-confirmation flag conflicts with a note explicitly saying reuse authorization was not verified. They remain unpublished and require a truthful, evidence-backed rights review. No assumption was made about who submitted them.

The read-only audit reports 26 records failing its basic completeness validator. That includes incomplete and demo/rejected records; it does not mean 26 independently established fake scholarships. Sixteen records have the explicit rejected status.

All 27 previous IDs remain. Twenty-six rows are byte-for-byte unchanged. ID 4 was corrected using separately reviewed Ministry material; its original complete row/JSON is retained in change history and the backup. ID 28 is a new unpublished candidate. No production record, profile, application, scrape run or job was deleted. All other production tables were verified unchanged, except the appended scholarship change/catalogue audit history. Database integrity is `ok`, foreign-key checks are empty, and Alembic remains `0009_jobs`.

## Real material reviewed, not published

Both candidates cite the [Ministry scholarship bureau page](https://www.dohe-education.gov.in/department/our-bureaus/details/scholarships-education-loan-MDO2AjMtQWa) and its [first-party reuse policy](https://www.dohe-education.gov.in/policies/copyright-policy). Field evidence is explicitly labelled as an AI-assisted reviewer summary, not a fabricated verbatim quotation or completed independent approval. No prohibited source content was newly copied into these candidate descriptions.

| Record | Evidence and changes | Official links / unresolved blockers |
|---|---|---|
| ID 4 — PM-USP CSSS | Corrected the polluted whole-page description/provider; recorded published education, income and award information. The academic condition is a Class XII percentile, not a percentage-marks threshold. No CGPA conversion was invented. | [Published individual guideline PDF](https://dohe-education.gov.in/static/uploads/2026/08/7266aabe37a5fca8f21139a57e7d8003.pdf) returned access denied in the browser. The Ministry-published `http://www.scholarships.gov.in/` returned `ERR_EMPTY_RESPONSE`. Current deadline remains null; the HTML's old cycle and a renewal date must not become a fresh-application deadline. |
| ID 28 — PM-USP Jammu & Kashmir and Ladakh | Added the named scheme, provider, territory/education information and award structure as a candidate. The source's differing income-boundary wording is recorded; the numeric income limit remains unknown pending clarification. | [Published individual guideline PDF](https://dohe-education.gov.in/static/uploads/2026/08/899a643610378ecebc8ef655bc476156.pdf) was not successfully accessible through the research tools; another linked Ministry guideline explicitly returned access denied in the browser. [NSP student portal](https://scholarships.gov.in/Students) loaded manually and is a general application portal, not a scholarship-specific details page. No complete destination approval was granted. Deadline and documents remain unresolved. |

The Ministry HTML was readable earlier during manual research; a subsequent browser visit returned access denied. No denial was bypassed. The content and links therefore remain review material, not confirmed public actions. There are **no published-record evidence rows or verified application actions to list**, because no record passed the full review in this task. A reachable portal alone does not establish current scheme availability or eligibility.

All seven configured sources remain blocked and their retired adapters were not reactivated. See [the seven-source policy/API/feed report](docs/TASK17_SOURCE_POLICY.md). No current permitted public catalogue API was established. Buddy4Study advertises a partner content offering, but no agreement or access was supplied. No successful live scrape is claimed.

## Tested behavior

| Feature | Result | Evidence | Required next step |
|---|---|---|---|
| Administrator manual import | Working in isolated tests | Browser import reaches review queue; API tests check rights declaration, safe URLs, conflict preservation and canonical-details deduplication. | Supply genuinely licensed, current official material; a declaration does not itself prove rights. |
| Explicit content correction | Working in isolated tests | Role/CSRF/stale-hash checks; verified backup; retained old JSON; typed unknown values; invalidated publication/link confirmations; browser reload persisted correction. | Administrator must independently review corrected real candidates. |
| Approval/rejection and link review | Existing software tests pass | Catalogue/link/security suites execute; import/correction never approves. | Complete real evidence and destination review before any publication. |
| Actual public explorer and search/filter endpoints | Working empty state; data objective blocked | Gunicorn and Playwright used a disposable copy of the actual 28-record database. Explorer/facets/stats returned no verified opportunities and hid IDs 4/28. | Verify and publish real records before useful nonempty results can be tested. |
| Profile entry | Working in disposable-copy checks | Synthetic account authenticated; profile saved and reloaded; anonymous profile access denied. No production account/profile changed. | No change needed for this tested path. |
| Real-candidate eligibility rules | Four read-only checks passed | CSSS unresolved percentile → `needs_verification`; income above recorded cap → `ineligible`; J&K/Ladakh wrong state → `ineligible`; ambiguous income equality → `needs_verification`. | Resolve current official rules. These checks do not approve the candidate or establish real student eligibility. |
| Recommendations | API/software tests pass; real populated ranking blocked | Actual-copy endpoint returned safely with zero public opportunities. Synthetic browser journeys validate ranking separation. | Test useful ranking against a real published collection. |
| Scholarship details / official application actions | Real journey blocked | Pending records correctly return 404 publicly. Portal reachability checked manually; guideline/current destination blockers above. Synthetic details/link browser tests pass. | Obtain accessible individual official guidelines and complete current link evidence. |
| GPA future opportunities | Endpoint/software mathematics tests pass; real opportunity journey blocked | Actual-copy advisor returned safely. No numeric CGPA/percentage scholarship threshold was invented from a percentile or an unpublished condition. | Obtain real, compatible published academic thresholds; do not manufacture cards. |
| OCR and private access | Existing software browser journey passed | Isolated synthetic upload/confirmation and ownership tests executed in the suites. | Task 17 establishes no new real-document accuracy benchmark. |
| ML | Fallback; no real training claimed | No production outcome artifact/metadata found; software training tests use isolated synthetic data. No real labels or production artifacts were added. | Actual lawful human-reviewed datasets and held-out activation gates remain necessary. |

## Exact tests and results

Commands ran from `/Users/pradeep/Documents/Scholarship` with the existing virtual environment. Tests/startup checks used disposable databases; `tools/audit.py` alone audited production read-only.

```sh
.venv/bin/python -m pip check
.venv/bin/python -m ruff check .
.venv/bin/python -m pytest -q --ignore=e2e
.venv/bin/python -m pytest test_manual_catalogue.py -q
.venv/bin/python -m pytest e2e -q
.venv/bin/python -m unittest tests -q
.venv/bin/python tools/audit.py --db scholarships.sqlite3
.venv/bin/python private_data/task17/validate_copy.py
```

| Check | Measured result |
|---|---|
| Dependency consistency | `No broken requirements found` |
| Ruff | Passed |
| Final non-browser pytest run | **544 passed, 2 failed**, 1 SciPy/scikit-learn deprecation warning; 64.02 seconds |
| New manual-curation/migration tests, final targeted run | **10 passed**, 3.24 seconds; included in non-browser total, not additional independent tests |
| Final Playwright run | **7 passed**, 31.21 seconds; six existing journeys plus the new import/correction/reload journey |
| Legacy unittest run | **30 passed**, 9.918 seconds; these overlap pytest coverage, do not add them to unique totals |
| Migration rehearsal | Dry-run/apply/refuse repetition/rollback passed; 27 old rows restored exactly, new candidate archived, zero deletes |
| Actual-catalogue copy validation | Seven public routes served; private/admin role checks, profile save/reload, recommendation/advisor responses, four candidate rule checks, Gunicorn startup and browser empty-state screenshot passed |

The two remaining pytest failures are:

- `test_source_extraction.py::test_migration_copy_preserves_data_and_refuses_to_drop_populated_identity_history`
- `test_source_policy.py::test_quarantine_dry_run_and_migration_preserve_original_data`

Both expect an older migration's refusal message, but copied production data now has durable job history. Revision `0009_jobs` correctly refuses the downgrade first: `Refusing to discard durable job history; preserve a verified backup and use a reviewed retention/archive procedure first`. Both failures reproduced against the **pre-change source/database checkpoint** using those exact two node IDs with `python -m pytest ... -q` (2 failed, 1.23 seconds). No jobs/tests were deleted and the protection was not weakened. The tests need isolated migration fixtures that reach the intended older guard while separately preserving/testing the job-history guard.

Earlier validation caught and corrected an outdated 20-record rehearsal assertion, a new test fixture sorting ahead of the legacy demo on the first paginated page, and a browser test's premature unscoped Inspect click. The review queue also now ignores stale asynchronous refresh responses. The final browser run passes. The checkpoint test reconstruction initially lacked a fixture JSON; copying the unchanged fixture directory resolved that reconstruction error before reproducing the two actual failures.

No startup error occurred in the disposable Gunicorn smoke test. No production server was restarted. All test servers were stopped. A separate durable worker ran for the seven fixture browser journeys; the actual-data copy smoke did not run queued production-derived jobs. Browser fixtures establish software behavior only, not real scholarships, source permission or model accuracy.

Private raw evidence: `private_data/task17/logs/`, `after-audit.json`, `retention-check.json`, `live-validation.json`, `copy-validation.log`, `startup.log`, and `rehearsal-result-final.json`.

## Backup, rollback and files

Verified pre-change online backup and source checkpoint:

`private_backups/task17/20261026T054344Z-856ebce5/`

Production apply backup:

`private_backups/migrations/20261026T055108Z-29dfc0fc/scholarships.sqlite3`

Each backup has a manifest containing integrity, full table counts and SHA-256; online backup verification compared complete SQLite dumps. Production audit run: `ae2c48a80bdd415791954d5137f164f4`. Private migration input and receipt: `private_data/task17/candidates-v1.json`, `private_data/task17/production-receipt.json`. See [the exact migration and rollback commands](docs/TASK17_MANUAL_CURATION.md). Rollback is documented and rehearsed, not executed against production.

Files changed/added for this task:

- `scholarship_finder/catalogue_edit.py`
- `scholarship_finder/routes/admin_review.py`
- `scholarship_finder/routes/scholarships.py`
- `admin_review.html`, `admin_review.js`
- `tools/manual_candidates_v1.py`
- `test_manual_catalogue.py`, `e2e/test_journeys.py`
- `docs/TASK17_SOURCE_POLICY.md`, `docs/TASK17_MANUAL_CURATION.md`
- `TASK17_VERIFICATION_REPORT.md`
- Private database/backup/evidence files listed above; all excluded from Git.

The existing staged/untracked work was preserved. No branch reset, broad staging or commit occurred. Source/configuration secrets, accounts, private records and backups were not added to Git.

Screenshots: [actual catalogue copy, zero public results](reports/task17-real-catalogue-empty.png); [synthetic browser import/correction evidence](reports/task17-admin-manual-review.png). The latter contains an explicit synthetic-test banner and must not be mistaken for real publication evidence.

## What remains before Task 17 can succeed

Obtain accessible, current individual provider guidelines under confirmed reuse permission; resolve income boundaries, current dates, academic conditions and required documents; verify suitable official destinations; then have the administrator complete the independent review. Resolve the seven prior imports' contradictory rights declarations. Finally publish a small real collection and repeat student journeys against those actual public records. Until that happens the website still cannot serve its main scholarship-discovery purpose, despite the passing software/browser paths.
