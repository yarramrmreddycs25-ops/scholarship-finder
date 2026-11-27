# Task 8 — Deterministic eligibility and consistent filters

Completed 2026-10-25. Work stops after Task 8. No production scholarship/profile/source record was changed, no source was fetched and no model was trained.

## Result

`scholarship_finder/eligibility_rules.py` is the centralized deterministic engine. It returns exactly one eligibility `status`:

- `eligible`: every represented mandatory requirement passed, with none unresolved.
- `ineligible`: at least one known mandatory requirement failed, even if other information is unknown.
- `needs_verification`: no known failure, but at least one requirement remains unresolved.

These states compare published conditions; they do not award a scholarship, guarantee selection or replace provider verification. Per-requirement explanation statuses are `passed`, `failed` and `unknown`, with student value, published requirement and a concrete explanation. No model probability can set or override the deterministic eligibility state.

## Correct examples

The following are **synthetic software examples**, not real scholarship determinations. Other requirements are known and passed unless the example says otherwise.

| Student / published requirement | Eligibility | Explanation |
| --- | --- | --- |
| Marks 75%; required 80% | ineligible | `75 ≥ 80: requirement failed.` |
| Marks 80%; required 80% | eligible | Equality passes the minimum boundary. |
| Annual income ₹3 lakh; ceiling ₹2.5 lakh | ineligible | `300000 ≤ 250000: requirement failed.` |
| Annual income ₹2.5 lakh; ceiling ₹2.5 lakh | eligible | Equality passes the maximum boundary. |
| Income ceiling missing | needs_verification | Published numeric requirement is missing/invalid; no match is inferred. |
| Student category ST; allowed SC or ST | eligible | Exact membership in one published allowed alternative passes. |
| Student CGPA 3.5/4; requirement 7/10 | needs_verification | Scales differ; no arbitrary conversion is performed. |
| Student CGPA 8/10, marks missing; requirement 80% | needs_verification | CGPA is not converted into percentage. |
| Deadline unknown | needs_verification | Confirmed-open application status is unavailable. |
| Deadline yesterday | ineligible | Application deadline has passed. |
| Explicit All India; no student state entered | eligible | The published state condition explicitly allows all states. |
| No state restriction information at all | needs_verification | Missing publication is not interpreted as All India. |

A full passing example supplies education level, course, year of study, academic year, state/category, the applicable academic metric, income, and a known application period. Known passed requirements with no unresolved conditions return `eligible`; an otherwise complete profile does not turn missing scholarship information into a pass.

Reproducible machine-readable evidence: [96-case rule matrix and explanations](../reports/task8-rule-matrix.json). Run:

```sh
.venv/bin/python tools/eligibility_matrix.py > reports/task8-rule-matrix.json
```

This development report imports the pure software matrix, not Flask or the production application. It makes no network requests or database writes. Non-finite malformed test values are represented as diagnostic strings in JSON, never as valid scores.

## Rules and normalization

The engine checks education level/class, course, year of study, academic year, state/domicile, category, percentage/CGPA with actual scales, family income, application opening/deadline, relevant gender/special groups and explicitly structured additional conditions. Separately published class requirements and exclusion lists are also mandatory. Unparsed eligibility/exam/renewal/other mandatory text remains unknown instead of being ignored.

Normalization is Unicode/case/whitespace aware, with explicit aliases such as B.Tech/Bachelor of Technology, UG/Undergraduate, KA/Karnataka, Scheduled Caste/SC, ordinal study years and academic-year formats. Class 11–12 ranges and numeric class entry are handled explicitly. Category lists accept multiple allowed alternatives; simple SC/ST notation is recognized. Matching is exact after normalization: `S` is not SC, `Karnataka Rural` is not Karnataka, and a broad Engineering label is not silently equated with every B.Tech course.

Universal conditions are scoped to the relevant field. Explicit **All India**, **All Categories**, **All Courses**, etc. can pass that criterion. General category is not All Categories, and All India is not an unrestricted category. Missing/empty restrictions remain unknown. Source-backed `eligibility_requirements` declarations may explicitly identify a criterion as unrestricted/not applicable; they require `published: true` and a retained evidence statement. Nothing is inferred from an absent declaration. Conditional text such as “All India except …” requires verification unless a structured exclusion is supplied.

Numeric checks use decimal comparisons, inclusive minimum/maximum boundaries, finite values and valid ranges. Zero is a real supplied value, not missing data. Income input accepts INR/rupee notation and lakh/crore units without currency conversion. Different or missing CGPA scales remain unknown; no proportional scaling or CGPA-to-percentage formula is applied. Structural record validation also respects a supplied scale rather than assuming every CGPA is out of ten.

If a scheme publishes percentage and CGPA thresholds, both apply by default. A published `academic_operator: "any"` explicitly represents alternative academic routes; one passed alternative satisfies that group, while failed plus unresolved alternatives remain unresolved. Unsupported operators are unknown. No OR/AND relationship is guessed from free text.

Application boundaries are inclusive. A passed deadline or not-yet-open period is ineligible. Missing/ambiguous/conflicting dates remain unknown. Confirmed-open filters require a known current published period and deadline; unknown deadlines never pass. Runtime dates use Asia/Kolkata, and tests inject a fixed date for repeatability. Optional gender/group data is checked only when the scheme publishes a corresponding condition; it is not demanded globally.

## Filters, recommendations and explanations

Search uses the same engine's per-field checks for state/category/course/level/gender, marks and income, and the same application-period function for dates. A selected numeric filter requires a known passed threshold or an explicit applicable unrestricted declaration. Unknown values cannot pass by omission. Keyword `q` remains a discovery text search; it is not an eligibility check. Search evaluates selected filters only and does not claim that a student passes every other requirement.

`GET /api/scholarships?deadline=open` excludes unknown opening/deadline data, closed periods and future openings. `quick=live` additionally retains Task 7's verified application-destination requirement for public readers. Source/admin queue visibility remains separate from the verified public catalogue.

`POST /api/recommend` retains the authenticated, owner-scoped profile workflow. Responses separate:

```json
{
  "recommendations": ["only deterministic eligible records"],
  "needs_verification": ["records with unresolved requirements; not confirmed matches"]
}
```

Each returned item has `eligibility_status`, the detailed `eligibility` result, and the compatibility `criteria_comparison` field referencing the same result. Known failures are excluded from both arrays. Unresolved records get no model prediction, and a high model score cannot restore a failed record. The frontend labels unresolved records **Needs verification**, provides expandable passed/failed/unknown explanations, and reports their count separately from passed checks.

The needy endpoint requires a published income ceiling and applies all other mandatory checks too. Passing income alone cannot admit a record with failed marks, category, course or application-period requirements. A scheme without an income ceiling is not presented as an income-targeted match.

Authenticated readers can inspect their own assessment with:

```text
GET /api/scholarships/<id>/eligibility
```

The endpoint uses only the current account's profile and the verified public catalogue. Anonymous callers receive 401; unpublished records receive 404. Client profile IDs do not select ownership. Existing CSRF protection, profile ownership, catalogue verification and official-link requirements remain enabled.

## Manual profile entry

The existing manual form remains usable and adds education level, class (where relevant), academic year, actual CGPA scale and optional special group. Percentage and CGPA remain independent entries. Missing values are stored as missing, not inferred. A CGPA above ten is accepted with a valid actual scale; a score exceeding its supplied scale is rejected. Legacy smaller CGPAs without a scale can still be entered but cannot confirm a CGPA requirement. Category/special-group lists are supported, and manually entered values round-trip through the existing private profile APIs.

No schema migration was necessary: these are optional fields in the existing profile JSON, and the new engine reads existing scholarship fields without rewriting them. No existing profile was assigned new values or ownership.

## Automated evidence

The matrix has **96 relevant cases**, covering score/income equality and boundaries; zero, missing, malformed, NaN and infinite values; exact matches and aliases; multiple allowed categories; explicit universals and exclusions; education/class/course/year; CGPA scales and academic alternatives; relevant gender/groups; structured booleans/unsupported conditions; and inclusive, missing, ambiguous or conflicting application dates.

API integration tests verify numeric/date filtering, alias consistency, model-independent mandatory failures, separate unresolved results, complete needy checks, owner-scoped explanations, manual-profile round trips and invalid-filter rejection. The legacy suite remains intact. Its quick-live fixture now publishes an opening date because missing opening information no longer qualifies as confirmed-open; no assertion or test was removed.

Final results: **324 pytest tests passed in 24.71 seconds**, **30 legacy unittest tests passed in 6.447 seconds**, **96/96 matrix cases passed**, and **29 temporary-database HTTP checks passed**. Ruff, JavaScript syntax and `git diff --check` passed.

Final evidence:

- [Complete pytest suite](../reports/task8-tests.txt)
- [Original unittest suite](../reports/task8-unittest.txt)
- [96-case automated matrix](../reports/task8-rule-matrix.json)
- [Temporary-database HTTP startup checks](../reports/task8-http-smoke.json)
- [Production data preservation](../reports/task8-preservation.json)

## Safety checkpoint and commands

Private code/configuration checkpoint:

`/Users/pradeep/Documents/Scholarship/private_backups/task8-20261025T033712Z/`

Verified database backup:

`/Users/pradeep/Documents/Scholarship/private_backups/task8-20261025T033712Z/database/20261025T033712Z-4a758291/scholarships.sqlite3`. The checkpoint is also recorded in [backup location](../reports/task8-backup-location.txt).

Backup SHA-256 matches its manifest. Every original table and row, including all scholarship/profile/source/identity/link/audit data and Alembic version, is unchanged. Integrity is OK with no foreign-key violations. The database remains at `0007_links`; all 20 scholarship records and 44 scrape runs remain, with seven source blocks intact. The public catalogue remains empty. No production account, profile update, eligibility outcome or model artifact was created by the task.

Commands run from `/Users/pradeep/Documents/Scholarship`:

```sh
.venv/bin/python -m pytest -q > reports/task8-tests.txt
.venv/bin/python -m unittest tests.py > reports/task8-unittest.txt 2>&1
.venv/bin/python tools/eligibility_matrix.py > reports/task8-rule-matrix.json
.venv/bin/python -m ruff check .
git diff --check
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check script.js
```

Additional Python verification compared every table's original rows to the verified backup and checked integrity/foreign keys. Startup/HTTP smoke used a separate short-lived server on port 5108 with a temporary `SCHOLARSHIP_DB_PATH` and temporary signing secret, then terminated the test server. Database/configuration/backups and local reports remain out of Git.

Rollback requires no schema downgrade: stop the application, preserve current work/data, restore the changed code files from the private checkpoint with manifest verification, and restart compatible code. Avoid restoring the database just to roll back this code change; no production row changed.

## Changed files and remaining limits

New: `scholarship_finder/eligibility_rules.py`, `test_eligibility_rules.py`, `test_eligibility_api.py`, `tools/eligibility_matrix.py`, this report.

Updated: `scholarship_finder/eligibility.py`, `routes/scholarships.py`, `routes/recommendations.py`, `access.py`, `index.html`, `script.js`, the legacy filter fixture in `tests.py`, README and AGENTS.md.

Provider-specific unstructured conditions and different grading systems still require source verification; the engine does not invent their meaning. Real recommendation quality cannot be demonstrated while the verified catalogue is empty and live sources remain blocked. Software fixtures demonstrate deterministic behavior, not real student eligibility or model performance. Existing non-failing SQLite resource warnings remain visible in legacy test output. Work stops after Task 8.
