# Task 12 — academic improvement and future scholarship advisor

Completed 25 October 2026 in the existing Flask application. The feature compares a student's saved academics with the independently verified public catalogue, without changing the profile, scholarship data, source permissions or existing recommendation ranking.

## Working flow

Sign in, enter/update CGPA and its actual grading scale in **Your student profile**, then save with **Get recommendations**. Open **Academic improvement & future opportunities** and choose **Load current academic advisor**. Current verified matches are shown separately from conditional future academic cards. Optional target CGPA input/slider and independent percentage input let students explore a hypothetical grade. Completed and remaining credit inputs enable the optional aggregate future-GPA calculation.

The slider is disabled until the saved profile supplies an actual positive grading scale. Its maximum comes from that saved scale; no 10-point default is assumed. The slider steps by 0.01; the numeric input supports finer exact targets. Grade, target and credit inputs in the advisor are never saved. Manual profile entry, OCR confirmation, deterministic eligibility and the Task 11 recommendation groups remain available.

Examples show the requested statement:

> Reaching 8 CGPA would satisfy this scholarship's published CGPA threshold, subject to other requirements and availability.

For current 7.5 on a 10-point scale and a published minimum of 8, the exact academic gap is **+0.5 CGPA**. Percentage gaps are percentage points, never proportional conversions or CGPA equivalents.

## Eligibility and source protection

The same Task 8 deterministic engine evaluates the current profile, proposed published-threshold profile and student-selected what-if profile. Only catalogue records satisfying the existing independent-verification publication predicate are considered, for every role.

A future academic card requires a known positive gap on a compatible scale and an interpretable academic rule whose outcome can improve. It is suppressed when another known mandatory condition fails, including course/year, domicile/category, income, exclusions, closed applications or a not-yet-open mandatory application period. No future application cycle, course progression, grade improvement timeline or scholarship award is predicted.

Missing/ambiguous non-academic requirements remain explicitly unresolved; reaching the threshold can still leave `needs_verification`. Unknown academic AND branches also remain unresolved. A published OR rule that is already satisfied does not generate a misleading “needed improvement” card for its other branch. When both AND thresholds fail, both gaps are shown; changing CGPA alone does not silently satisfy a failed percentage requirement.

No target is generated for missing thresholds, invalid thresholds, unknown student performance, absent/incompatible CGPA scales or unparseable academic operators. Published scale and student scale must match exactly; no percentage/CGPA or scale conversion is invented. Explicit missing-information flags (`not_published`, `extraction_failed`, `not_applicable`, `needs_review`) defeat stale academic scalar values in the advisor's local input view. This conservative projection is passed to the unchanged central eligibility engine and never writes to the stored record.

Cards link to the internal verified scholarship details page. Field evidence is retained in response gaps where present. An absent official link is never replaced with a homepage or an invented destination.

## Exact mathematics

For a compatible published threshold:

`academic_gap = published_minimum − current_performance`

Decimal arithmetic produces normalized exact strings, avoiding binary floating-point gaps such as `0.099999999...`. No gap or target is fabricated for a missing official value.

For documented same-scale credit-weighted CGPA:

`required_future_gpa = [target_cgpa × (completed_credits + remaining_credits) − current_cgpa × completed_credits] / remaining_credits`

`maximum_final_cgpa = [current_cgpa × completed_credits + grading_scale × remaining_credits] / total_credits`

Inputs are validated finite, nonnegative bounded-precision numbers. The actual scale must be positive and current CGPA must not exceed it. Feasibility uses exact rational arithmetic (`Fraction`), not rounded display values. Required future GPA is conservatively rounded **up** to four decimal places; maximum final CGPA is rounded **down**, with exact fractions returned alongside both. If the required average exceeds the scale, status is **impossible**, including cases infinitesimally above the boundary.

| Current → target | Completed / remaining | Scale | Required future average | Result |
| --- | --- | --- | --- | --- |
| 7.5 → 8 | 60 / 60 | 10 | 8.5 (`17/2`) | Mathematically achievable under assumptions |
| 7.5 → 8 | 90 / 30 | 10 | 9.5 (`19/2`) | Mathematically achievable under assumptions |
| 7.5 → 9 | 90 / 30 | 10 | 13.5 (`27/2`) | **Impossible**; maximum final is 8.125 |
| 3 → 3.5 | 60 / 60 | 4 | 4 | Boundary achievable |
| 3 → 3.6 | 60 / 60 | 4 | 4.2 | **Impossible** |
| 7 → 8 | 1 / 3 | 10 | `25/3`, displayed 8.3334 | Exact fraction controls feasibility |

A negative algebraic requirement means the completed grade points already suffice even at zero future GPA; the displayed minimum is clamped to zero while the exact algebraic fraction is preserved. With zero remaining credits, there is no division: the target is either already satisfied or impossible through remaining credits. Zero completed credits or absent required inputs produce **insufficient_academic_history**, without guessed semester results.

The selected target and the scholarship minimum have separate credit calculations. For example, with 7.5 over 90 credits and 30 remaining, a selected 9.0 target is impossible, while a scholarship's 8.0 minimum could mathematically be reached with 9.5 in the remaining credits. The UI explicitly labels both targets and selected-target feasibility. Passing eligibility rules at an unattainable hypothetical grade is not presented as proof that the grade can be achieved.

These are continuous credit-weighted aggregate calculations, not forecasts of semester grades, successful course completion or scholarship awards. They assume all supplied credits participate in GPA on the same scale and do not model retakes, grade replacement, discrete institutional grade bands, institutional rounding or special credit rules. Students must confirm their institution's actual rules. No marks-to-GPA conversion is performed.

## API and privacy

Authenticated `GET /api/academic-advisor` returns current comparisons and published academic gaps. CSRF-protected `POST /api/academic-advisor` accepts only optional:

```json
{
  "target_cgpa": "8",
  "completed_credits": "60",
  "remaining_credits": "60"
}
```

`target_percentage` is also supported independently. This is illustrative input, not a real student record. The profile and ownership are derived from Flask-Login's authenticated user. Client-supplied profile/user IDs and extra fields are refused. Responses use `Cache-Control: no-store`. The public JavaScript asset contains no private data.

Response groups include `current_eligible_opportunities`, `current_needs_verification`, `future_academic_opportunities`, `excluded_by_other_requirements`, `academic_review_required` and separately labelled `what_if` groups. Each future entry includes exact gaps, current eligibility, unresolved academic/non-academic checks, conditional eligibility at published thresholds and, when requested, the selected scenario and its credit feasibility. `profile_updated` is always false. Credit inputs/results are not persisted.

No database schema or data migration is needed; this is a read-only calculation endpoint. Current recommendations are neither replaced nor re-ranked by hypothetical grades.

## Actual catalogue and test evidence

The existing database still contains **20** original records: **3 demo, 16 rejected, 1 needs_review**, with **0 independently verified public records**. Consequently the real public advisor currently returns no scholarship opportunity cards. No scholarship was fabricated, fetched, auto-verified or relabelled to fill the feature.

**474 pytest tests passed**, including **77 new advisor cases**. The separate legacy unittest run passed **30 tests**. Ruff, JavaScript syntax and diff checks passed. The existing content-classifier synthetic fitting test emits one non-failing installed optimizer deprecation warning; no remaining failing test was observed.

Coverage includes exact decimal CGPA/percentage gaps; same/different/missing scales; equality and above-threshold cases; known income/state/category/course/date/exclusion failures; explicit unknown non-academic criteria; academic AND/OR and unsupported rules; normalized-field precedence; declared missing-source reasons; read-only profile/catalogue behavior; rational credit formulae; exact upper-bound feasibility; upward/downward display rounding; negative algebraic minima; fractional/zero/missing credits; invalid/NaN/infinite/boolean inputs; owner isolation; CSRF; publication filtering; and differentiation of an impossible selected target from an attainable scholarship minimum.

[Full test output](../reports/task12-tests.txt), [read-only report with mathematical examples](../reports/task12-advisor-report.json). All examples/personas and browser scholarship cases are explicitly **synthetic software validation**, not real student projections or model performance. The report does not read production profiles.

Browser validation used `tools/browser_fixture_task12.py`, a new temporary database, random disposable credentials, no scheduler, real authentication/CSRF and the actual advisor form. It demonstrated separate current/future lists, the +0.5 gap, explicit unresolved state requirements, missing-threshold review, the excluded income failure, 8.5 required future GPA and an impossible 13.5 requirement on a 10-point scale. Screenshots: [future cards](../reports/task12-future-opportunities.png), [impossible selected target](../reports/task12-impossible-target.png). The disposable server was stopped after validation.

Reproduction commands from `/Users/pradeep/Documents/Scholarship`:

```sh
.venv/bin/python -m pytest -q test_academic_advisor.py
.venv/bin/python -m pytest -q
.venv/bin/python -m unittest tests.py
.venv/bin/python -m ruff check .
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check academic_advisor.js
.venv/bin/python tools/academic_advisor_report.py
git diff --check
```

Flask tests bind the disposable test database before configuration imports and explicitly refuse the production database path. The read-only report never imports `app.py` or initializes a schema, and performs no network fetching.

## Backup and rollback

Verified pre-task SQLite online backup:

`/Users/pradeep/Documents/Scholarship/private_backups/task12/database/20261025T090047Z-207b3482/scholarships.sqlite3`

The backup's manifest verifies integrity, a complete source/backup dump comparison and SHA-256. Final per-table/value and integrity/foreign-key verification is recorded in `reports/task12-preservation.json`. No original production record was deleted or changed. Schema remains `0008_documents`; no production grades or credits were saved.

The main application was restarted with the completed advisor at `http://127.0.0.1:5000`. Only the disposable browser-test server was shut down.

To roll back, stop the app, take a fresh verified online backup, and restore the prior code plus frontend. No database downgrade or blind restoration is necessary. Do not restore an old backup over later user edits.

Changed files: `scholarship_finder/academic_advisor.py`, `routes/academic_advisor.py`, routes `__init__.py`, `access.py`; `academic_advisor.js`, `index.html`; `test_academic_advisor.py`, `tools/academic_advisor_report.py`, `tools/browser_fixture_task12.py`; AGENTS, README and this report. No new dependencies or model artifacts were introduced. Work stops after Task 12.
