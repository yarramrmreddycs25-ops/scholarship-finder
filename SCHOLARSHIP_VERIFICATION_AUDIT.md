# Scholarship verification audit — 2026-10-27

## Scope and result

The requested `plz.json` and `plz5.json` are not present in the current project tree, the searched Documents directory, or the supplied `Scholarship 4.zip`. The importer therefore found **0 supplied JSON records** to classify; no source-file records were imported or repaired. A per-file qualification report cannot be produced until those files are available. The repeatable audit command below will classify each row when they are supplied.

A read-only audit of the current `scholarships.sqlite3` found 197 scholarship rows. SQLite integrity is `ok`, with 0 foreign-key violations. Current classifications:

| Classification | Count | Meaning |
|---|---:|---|
| Eligible and published | 7 | Active, independently reviewed, and passing the minimum evidence policy |
| Needs review | 171 | No automatic promotion; 22 have minimum name/source/benefit fields but still lack current independent review evidence; 149 lack documented award/benefit evidence |
| Rejected | 16 | Existing rejection decisions retained |
| Demo quarantine | 3 | Kept out of public results |

No existing rows were changed. No record was newly verified, published, or rejected. These counts are a snapshot of the local database at audit time.

## Root cause

The shared validator required a provider and description, treated names shorter than 12 characters as suspicious, and accepted eligibility/deadline fields as substitutes for documented award evidence. The direct administrator CRUD path added further blockers: provider and scheme-specific details URL were mandatory for publication, education criteria had to be populated, and expired deadlines prevented activation. The public policy also excluded expired records outright. The JSON upload path recognized only canonical field names and trusted too much incoming structure; repeated imports could be counted as updates even when nothing changed.

## Updated rules

Publication candidates need a meaningful name, a syntactically safe official source URL, and a documented award amount or benefit. An official homepage/portal may serve as source evidence without being the details or application URL. Provider, description, category, dates, income, academic thresholds, and application URL may remain unknown. Unknown eligibility stays unknown. Conflicting aliases are retained for administrator review. Import only creates inactive `needs_review` records; actual publication still requires a logged administrator source and reuse-rights review. Closed and unknown application periods no longer invalidate verification, and the API/frontend label their application status separately.

The offline audit checks URL syntax only. A government or institutional looking hostname is not proof of ownership or reuse permission; those still require human evidence. No live network check or fetching was performed.

## Files changed

- `scholarship_finder/eligibility.py` — minimum evidence validator and benefit detection.
- `scholarship_finder/managed_catalogue.py` — flexible field aliases, conflict reporting, optional-field rules, homepage evidence, closed-period handling, and pending-only bulk imports.
- `scholarship_finder/catalogue_policy.py` — publication minimum evidence and support for existing reviewed proof records; closed windows do not unpublish.
- `scholarship_finder/catalogue_audit.py` — approval checks minimum evidence and conflicts while retaining independent human review.
- `scholarship_finder/routes/admin_review.py` — deadline is informational and not a publication blocker.
- `scholarship_finder/routes/scholarships.py` — JSON alias handling, trusted status fields ignored, conflicting updates returned to review, audit history, and idempotent repeat imports.
- `scholarship_finder/records.py` — separate `application_status` API field.
- `admin_scholarships.html`, `admin_scholarships.js` — clarify minimum data and optional fields; drafts default inactive.
- `admin_review.html`, `admin_review.js` — display award/category, application status, and allow optional provider/description on manual entry.
- `script.js` — display application status separately on public cards.
- `tools/verification_audit.py` — read-only database and JSON audit.
- `tools/verification_import.py` — repeatable dry-run-first importer; `--apply` only creates pending inactive records with explicit material/reuse review.
- `test_managed_scholarships.py`, `test_manual_catalogue.py`, `test_catalogue_cleanup.py` — minimum evidence, aliases, optional fields, idempotency, closed verified visibility, and test fixtures updated to include benefit evidence.

No schema change was made, so no database migration was necessary.

## Commands

Read-only audit (safe by default):

```bash
.venv/bin/python tools/verification_audit.py --db scholarships.sqlite3 plz.json plz5.json --output reports/verification-audit.json
```

Importer dry run (default):

```bash
.venv/bin/python tools/verification_import.py plz.json plz5.json
```

Explicit apply after reviewing official material and reuse terms; it backs up the database, and imported rows remain pending/inactive:

```bash
.venv/bin/python tools/verification_import.py plz.json plz5.json --apply --official-material-url 'https://official.example/scholarships' --rights-confirmed --rights-note 'Describe the official material and reuse terms you reviewed here.'
```

Start the development server after configuring the normal private signing secret and database environment:

```bash
.venv/bin/flask --app wsgi:app run --host 127.0.0.1 --port 5000
```
