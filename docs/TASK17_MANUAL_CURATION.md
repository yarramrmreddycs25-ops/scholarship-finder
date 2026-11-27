# Manual curation and candidate data migration

Use the existing administrator account and `/admin/review`. The page now has an official-material import form and an explicit content correction form. No new administrator, password or account ownership assignment was created by Task 17.

1. Review the provider's reuse permission and individual official scheme material. Record the source, exact URL, permission basis and date in the review note. A checked box is a declaration, not proof that a licence exists.
2. Import a JSON array. Use the canonical field names listed in the form. Set unavailable values to `null`; include `missing_information` reasons (`not_published`, `extraction_failed`, `not_applicable`, `needs_review`) and per-field `field_provenance`. Set `extraction_schema` to `source-detail-v2` to preserve these explicit reasons in the typed projection. Never convert percentiles into percentage marks.
3. Inspect the candidate. Reimports preserve conflicting existing values rather than silently overwriting them. The content correction form deliberately replaces the complete content object; retain every field that should remain active. The original JSON and values remain in backed-up `scholarship_changes` history, accessible in the administrator inspection response.
4. Saving a correction requires the inspected row hash, a substantive note, administrator authentication and CSRF. It withdraws publication and invalidates destination confirmations. Demo records cannot be converted into real scholarships; rejected/archived records require a separate restore decision.
5. Review details and application links separately. A provider homepage is never a scholarship-specific details page. Confirm provider delegation, exact published link, observed safe redirects and current availability. A shared application portal must use the portal label. Missing/broken/unverified links stay unavailable.
6. Only independently confirm publication after resolving the actual review blockers. Approval is separate from import/correction. Identity verification does not make unknown eligibility criteria confirmed matches.

Duplicate detection uses normalized name/provider and canonical scholarship-specific details URLs within a provider. Shared discovery pages and general application portals do not identify individual schemes. Ambiguous renamed/provider-alias matches still require human inspection; fuzzy automatic merging would risk conflating schemes.

## Versioned offline migration

`tools/manual_candidates_v1.py` is a candidate-only, offline data migration, not an Alembic schema revision or publisher. Schema remains `0009_jobs`. Private plans/receipts contain real data and stay outside Git.

```sh
.venv/bin/python tools/manual_candidates_v1.py --db scholarships.sqlite3 --input private_data/task17/candidates-v1.json
.venv/bin/python tools/manual_candidates_v1.py --db scholarships.sqlite3 --input private_data/task17/candidates-v1.json --apply --receipt private_data/task17/production-receipt.json
```

Dry-run validates the reviewed material, safe URLs, duplicates and existing row hashes without writing. Apply obtains a write lock, verifies a SQLite online backup, applies normalized content atomically, retains original rows/JSON in change history and forces `needs_review`. No network requests, scholarship approval or ML training occur.

Rollback, only if needed:

```sh
.venv/bin/python tools/manual_candidates_v1.py --db scholarships.sqlite3 --input private_data/task17/production-receipt.json --rollback
```

Rollback refuses subsequent row or destination-review changes. It restores pre-existing rows and archives new candidates rather than deleting them. Audit history remains append-only; invalidated destination confirmations require fresh review. The before/after contents and verified backups remain private. The receipt cannot be used repeatedly after successful rollback.

Task 17 rehearsed dry-run, apply, repeated-apply refusal and rollback against a disposable copy. All 27 pre-existing rows were restored exactly; the one new candidate was archived, with no deletions and valid integrity/foreign keys. A first rehearsal caught the outdated 20-record assumption before production changes. Production rollback has not been performed.
