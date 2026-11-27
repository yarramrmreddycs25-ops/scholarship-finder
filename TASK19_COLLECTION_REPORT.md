# Task 19 — Collection admission and publication review

**Reviewed:** 26 October 2026  
**Project:** `/Users/pradeep/Documents/Scholarship`

## Outcome

Collection admission and operator diagnostics are improved, but this did **not** produce a new public scholarship. The public catalogue remains empty because the only authorized working collector is a GOV.UK Content API adapter whose existing Chevening announcement is incomplete and past its deadline. No source was enabled from the unreviewed candidate inventory.

| Measure | Verified result |
|---|---:|
| Authorized enabled sources | 1 (GOV.UK, source 112) |
| Live source-specific adapters with a successful current run | 1 (`reviewed_govuk_v1`) |
| Live scholarship records discovered in the latest successful run | 1 (deduplicated to existing record 29) |
| Validated/publishable records from that run | 0 |
| Public verified scholarships | 0 |
| Candidates awaiting review | 10 |
| Rejected records | 16 |
| Demo records, hidden from the public catalogue | 3 |
| Source candidates individually reviewed in this follow-up | 5 (IDs 9, 11, 12, 15 and 19) |
| Candidate sources with enough evidence to activate | 0 |

## Chevening record and run evidence

Existing record 29, **Chevening Scholarships 2027–2028 (India)**, was collected from the approved [GOV.UK Content API entry](https://www.gov.uk/api/content/government/news/applications-open-for-2027-to-2028-chevening-scholarships-to-study-in-the-uk). Its details URL points to the same provider announcement. The announcement reports a one-year UK master's degree, Indian citizenship, at least two years of post-undergraduate work experience, applications opening 4 August 2026 and a deadline of 6 October 2026.

The latest successful run is run 48: one listing discovered and accepted for administrator review, zero validated, one incomplete, zero inserted, one duplicate skipped and zero network/source failures. The extraction matches the source; no parser defect was found and no field was filled from inference.

The exact recorded publication blockers are:

- `application_url` is absent and its missing-information reason is `needs_review`. The announcement does not publish an application destination. It must not be replaced with the Chevening homepage or guessed portal.
- Structural validation therefore lists `application_url` as missing. The latest run's `missing_field_counts` contains `application_url: 1`.
- Field-level `field_evidence` is absent on the existing legacy candidate, as is independent administrator verification evidence; `last_verified` is unset and there is no official link review proof.
- Published information is also absent for course details, year of study, category, state, percentage/CGPA and scale, family income, and required documents. These are explicitly retained as `not_published`; they are not all structural required fields, but they remain unknown eligibility criteria.
- The deadline passed on 6 October 2026. This is not a current open opportunity.

The record remains `needs_review`. It must not be published or counted as open. The record's source and details provenance are preserved; no promotion was made.

## Repeated-click rate limiting

Before the admission change, runs 49–51 each wrote a `rate_limited` `ScrapeRun` within about 46 seconds of run 48. Each had zero pages visited and zero records processed; those were avoidable queue/run failures caused by repeated admin clicks.

The durable queue now checks source permission, an existing queued/running job, and per-source/Retry-After cooldown inside the serialized SQLite admission transaction, before inserting a job. The routes return a structured `already_queued` response with the existing job ID, or `rate_limited` with seconds remaining. Inline collection uses the same cooldown. A cooldown hit before network work no longer writes a misleading failed scrape-history row. Automated test coverage confirms duplicate clicks and cooldown attempts add neither background jobs nor scrape runs.

The historical runs 49–51 remain in audit history; they were not deleted or rewritten. The source currently shows the most recent historical `rate_limited` status until a later permitted run updates health.

## Candidate source review

Review was limited to the highest-priority university/state-portal candidates already registered. This is an evidence review, not authorization to collect. The other candidate entries remain `unknown`, disabled and un-fetched. Robots results and reuse terms are separate evidence; public availability or permissive robots alone is insufficient.

| Source | Finding from official material | Current status and action |
|---|---|---|
| [VIT scholarship page](https://vit.ac.in/scholarship), source 9 | The reviewed `robots.txt` does not disallow `/scholarship`; no applicable public scholarship-content reuse grant was found. Its restricted e-resource terms concern licensed content and do not establish rights for this page. | `unknown`, disabled. No automatic adapter activation; manual item review still needs reuse/evidence assessment. |
| [JNU financial aid](https://www.jnu.ac.in/financial-aid), source 11 | JNU's [website policy](https://www.jnu.ac.in/content/website-policy) says reproduction requires permission and accurate attribution, with third-party material excluded. Robots rules could not be independently established during this review. | Existing registry remains `unknown`, disabled. Reproduction permission required; robots status unresolved. |
| [NITK scholarships](https://www.nitk.ac.in/Scholarships), source 12 | NITK's [IT policy](https://www.nitk.ac.in/IT_Policy) is not a scholarship-content reuse license. Applicable reuse terms and robots evidence were not established. | `unknown`, disabled. |
| [Nagaland Common Scholarship Portal](https://scholarship.nagaland.gov.in/), source 15 | The official [terms of use](https://scholarship.nagaland.gov.in/pages/terms-of-use) prohibit automated scraping/bulk download without authorization. Its [copyright policy](https://scholarship.nagaland.gov.in/pages/copyright-policy) limits reproduction to non-commercial informational use with attribution and excludes third-party/applicant material. Robots evidence was not independently established. | `unknown`, disabled. Automated collection requires real authorization. Manual entry is appropriate only after an administrator confirms the use fits the portal's non-commercial reuse terms and records item-level official evidence. |
| [Odisha State Scholarship Portal](https://www.scholarship.odisha.gov.in/), source 19 | No applicable reuse grant or usable robots evidence was independently established. The site includes authenticated student services, which must not be accessed for collection. | `unknown`, disabled. |
| GOV.UK Content API, source 112 | Existing bounded scope uses [GOV.UK reuse terms](https://www.gov.uk/help/reuse-govuk-content) and [Open Government Licence v3](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/), subject to attribution and third-party-content exclusions. | Approved/enabled only for the current reviewed API scope and adapter. No broader GOV.UK crawl is implied. |
| PIB RSS, source 113 | As recorded in the earlier [Task 18 report](TASK18_COLLECTION_REPORT.md), the bounded RSS response was empty and robots retrieval returned an HTML error, not usable rules. PIB reproduction terms do not grant automated access. | `unknown`, disabled; no collection attempt. |

The earlier seven source reviews are documented in [Task 18](TASK18_COLLECTION_REPORT.md) and [Task 17 source policy report](docs/TASK17_SOURCE_POLICY.md). The remaining 104 potential-source inventory rows were not individually re-reviewed here and remain disabled/unknown. No live fetches were made against the five new candidate sites during this follow-up.

## Changes in this follow-up

- Added pre-queue source admission checks with queued-job deduplication and source/Retry-After cooldown.
- Added identical cooldown handling to inline scrape paths and suppressed local cooldown-only scrape failure records.
- Added actionable `Retry-After` seconds and existing job identifiers to admin API responses.
- Added latest collection result, missing fields and blocker reasons to the Sources & Collection dashboard.
- Added a per-record admin publication-blocker panel covering structural validation, missing-information reasons, independent verification, official details/application proof, and expired deadlines.
- Updated legacy durability tests whose old behavior expected disallowed scrape jobs to enter the queue. Sources lacking current permission are now rejected before a job exists; the worker's interrupted-state test uses a properly scoped disposable fixture source.

No production scholarship, source policy, user, profile, or collection-history rows were modified during this follow-up. No database migration was needed.

## Verification

Commands run in the existing virtual environment:

```text
.venv/bin/python -m pytest -q --tb=short       577 passed, 1 SciPy deprecation warning
.venv/bin/python -m unittest tests -q          30 passed
.venv/bin/python -m pytest -q e2e --tb=short   9 passed
.venv/bin/ruff check .                         All checks passed
.venv/bin/python tools/audit.py --db "$PWD/scholarships.sqlite3"
  integrity_check=['ok']; foreign_key_issues=0; scholarships=29;
  status counts: demo 3, needs_review 10, rejected 16;
  public verified catalogue=0; sources=113;
  historical run statuses: success 37, no_records 7,
  no_valid_records 4, rate_limited 3; invalid structural records=27.
```

Live read-only HTTP checks against the running local service returned `200` for `/health/ready` and `/api/scholarships`; the public API contains zero results. These checks do not constitute a verified scholarship link or a live test of other source candidates. No database backup was needed because this follow-up did not change production data or schema.

## Run commands

From the project directory, with the existing `.venv` configured:

```sh
.venv/bin/python tools/db.py upgrade head
.venv/bin/python -m scholarship_finder.worker
# In a separate terminal:
HOST=127.0.0.1 PORT=5000 .venv/bin/python app.py
```

Only source 112 currently meets the automation policy gate. The application remains technically reachable, but its student-facing catalogue is empty until a real current record receives source-backed field evidence, verified destination evidence, independent review and approval.
