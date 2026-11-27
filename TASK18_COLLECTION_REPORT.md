# Task 18 — Multi-source collection implementation and verification

**Run date:** 26 October 2026  
**Project:** `/Users/pradeep/Documents/Scholarship`  
**Result:** Collection and manual review infrastructure improved and exercised. The task's populated, student-facing catalogue completion criterion is **not met**: there are still zero independently verified public scholarships.

## Results at a glance

| Measure | Result |
|---|---:|
| Registered source records | 113 |
| Potential replacement sources from the researched inventory | 104 |
| Original blocked sources retained in the archive | 7 |
| Sources with current approved automated permission | 1 |
| Approved sources actually working in a live run | 1 |
| Additional source discovered and registered, permission unknown | 1 (PIB RSS) |
| Live scholarship records extracted in the final run | 1 |
| New scholarship rows inserted by that run | 0; the genuine Chevening record deduplicated to existing record 29 |
| Extracted records meeting independent verification/publication rules | 0 |
| Public verified scholarships | **0** |
| Existing candidates awaiting review | 10 |
| Existing rejected records | 16 |
| Demo records, excluded from public results | 3 |
| Current model artifacts / model metadata | 0 / 0; deterministic fallback |

The final production audit found 113 source rows split into 1 approved/enabled, 2 `permission_required`, 1 `prohibited`, and 109 `unknown` (including the 104 candidate inventory, four legacy unknown sources, and the newly registered PIB candidate). The seven original sources remain archived and disabled. None of the 109 unknown sources was activated.

## Sources examined and collection permission

Formal permission findings for the seven original sources are detailed in [Task 17's source report](docs/TASK17_SOURCE_POLICY.md). Their official homepages, individual findings, retired adapter IDs, and manual-import caveats remain there. In brief:

| Source | Current permission and adapter | Feed/API finding | Manual route |
|---|---|---|---|
| [NSP](https://scholarships.gov.in/Students) | Unknown; disabled and archived. `nsp_students_v1` is retired. | No current reusable public catalogue API verified; its published copyright terms require permission for reproduction. | Only with applicable permission or independently licensed provider material. |
| [Buddy4Study](https://www.buddy4study.com/) | Unknown; disabled and archived. `generic_html_v1` retired. | No open API/feed or licence was established; the partnership offer is not an open feed. | Requires partnership/applicable reuse rights or provider-originated material. |
| [Vidyasaarathi](https://www.vidyasaarathi.co.in/) | Permission required; disabled and archived. `generic_html_v1` retired. | No permitted public feed found; its terms restrict scraping/copying. | Use provider material with separate rights; manual copying is not a workaround. |
| [myScheme](https://www.myscheme.gov.in/) | Prohibited absent express written authorization; disabled and archived. `generic_html_v1` retired. | No authorized feed established. | Prefer ministry/provider originals. No automated reactivation without real written authorization. |
| [AICTE](https://www.aicte-india.org/) | Unknown; disabled and archived. `generic_html_v1` retired. | No current licensed catalogue API verified. | Individual official guidelines only after reuse review. |
| [UGC](https://www.ugc.gov.in/Home/student_Corner) | Unknown; disabled and archived. `generic_html_v1` retired. | No permitted catalogue feed established. | Review individual official materials and rights. |
| [Reliance Foundation](https://scholarships.reliancefoundation.org/) | Permission required; disabled and archived. `generic_html_v1` retired. | No permitted public feed established. | Applicable provider consent or material licence required. |
| [GOV.UK Content API — Chevening India announcement](https://www.gov.uk/api/content/government/news/applications-open-for-2027-to-2028-chevening-scholarships-to-study-in-the-uk) | Approved for one exact endpoint under its current reviewed scope; `reviewed_govuk_v1`; enabled. | Official [GOV.UK reuse terms](https://www.gov.uk/help/reuse-govuk-content) and [Open Government Licence v3](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) support this bounded API use with attribution and third-party-content exclusions. Runtime robots checks remain on. | Candidate was collected into review, not published. |
| [PIB Press Release RSS](https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=1) | Newly registered candidate; unknown, disabled; no parser contract or permission approval. | The [PIB RSS index](https://www.pib.gov.in/ViewRss.aspx?lang=1&reg=1) lists it. A bounded request returned an empty RSS channel (243 bytes). `robots.txt` returned an HTML error page, not usable robots rules. This is inconclusive, so automated access remains disabled. | PIB's [copyright policy](https://www.pib.gov.in/content/3622_2_CopyrightPolicy.aspx?lang=6&reg=17) permits accurate reproduction of PIB-featured material with prominent attribution and excludes third-party material. That supports administrator-reviewed manual use of PIB-authored material; it does not authorize automated fetching. |

The permission classifications are deliberately separate from parser health. No blocked source was fetched to see whether an adapter works, and no policy probe was allowed to approve a source. The 104-source inventory is still a potential-source list, not 104 permission reviews. The PIB candidate review is recorded in [`source_policies/pib-rss-discovery-2026-10-26.json`](source_policies/pib-rss-discovery-2026-10-26.json) and source ID 113.

## Live collection evidence

I queued the existing approved GOV.UK source (ID 112) through the durable job queue and observed the already-running worker complete it. The run fetched one announcement and extracted **Chevening Scholarships 2027–2028 (India)**, provider British High Commission New Delhi. Its source content explicitly reports full support for a one-year UK master's degree, Indian citizenship, two years' post-undergraduate work experience, opening 4 August 2026, and deadline 6 October 2026.

The run stored provenance and missing-information reasons. The record remains `needs_review`: its deadline had passed by the run date, and no verified application URL was published by the source contract. The existing identity (record 29) was deduplicated; it was not inserted, independently validated, or published. The adapter run reported 1 extracted, 1 accepted for review, 1 incomplete, 0 validated, 0 inserted, 0 updated, 1 duplicate skipped, and 0 source failures. The run does **not** establish a current open opportunity.

Live public checks after the run returned HTTP 200 for `/`, `/health/live`, and `/health/ready`; `/api/scholarships` returned 0 items and `/api/scholarships/facets` returned empty facets. Production audit reports SQLite `integrity_check=ok`, no foreign-key issues, 29 retained scholarship records, 113 sources, and 0 verified opportunities. The Chevening record remains in `needs_review`, not the public catalogue. No admin review decision was fabricated or performed.

## Implemented changes

- Added schema revision [`0011_source_http.py`](migrations/versions/0011_source_http.py) for per-source request intervals, persistent host pacing, and a bounded conditional HTTP cache. The cache is source-scope- and body-hash-checked; conditional 304 reuse cannot cross a parser/source scope change. The migration passed disposable upgrade → downgrade → upgrade and production upgrade after verified backups.
- Added HTTP cache and host-rate persistence models in [`models.py`](scholarship_finder/models.py), source-interval validation in [`source_policy.py`](scholarship_finder/source_policy.py), safe transport behavior in [`security.py`](scholarship_finder/security.py), and source audit reporting in [`source_registry.py`](scholarship_finder/source_registry.py).
- Added a bounded, administrator-triggered policy evidence probe. It retrieves terms and robots evidence separately, restricts retrieval to the exact HTTPS source host, records excerpts, and **never grants approval or enables collection**: [`source_policy_evidence.py`](scholarship_finder/source_policy_evidence.py), [`routes/discovery.py`](scholarship_finder/routes/discovery.py), and the source discovery admin page.
- Added a field-based manual scholarship entry form with source URL, distinct details/application links, field excerpts, explicit missing-information reasons, and rights evidence. It submits only to review. Nested structured API records are accepted without changing the legacy bulk JSON contract: [`admin_review.html`](admin_review.html), [`admin_review.js`](admin_review.js), and [`routes/scholarships.py`](scholarship_finder/routes/scholarships.py).
- Added PIB as a disabled, unknown-permission candidate with observed feed/robots/rights findings. No source permission was inferred from HTTP accessibility.
- Fixed test isolation so every test creates its disposable database before configuration-dependent project imports, and added conditional-cache, source-scope, policy-probe, manual-review, migration and browser coverage.
- Updated current schema/startup documentation in [`README.md`](README.md) and [`docs/discovery-and-collection.md`](docs/discovery-and-collection.md).

### Database backup and migration

Immediately before the production migration, the SQLite online backup was written to:

`private_backups/task18/pre-0011-20261026T073734Z/scholarships.sqlite3`

It is ignored by Git and mode `0600`. The backup had `integrity_check=ok`, no foreign-key issues, and retained all 29 scholarships and 112 sources. The migration tool also made its own verified backup at `private_backups/migrations/20261026T073734Z-828e4daa/scholarships.sqlite3`. Post-upgrade audit confirms 29 scholarship rows, all 113 sources after the subsequent backed-up PIB candidate registration, 2 user accounts, 3 profiles, and 2 application-history rows. No scholarship, user, profile, or application row was deleted.

## Test and runtime results

Final commands and results:

```text
.venv/bin/python -m pytest -q --tb=short              574 passed, 1 SciPy deprecation warning
.venv/bin/python -m unittest tests -q                 30 passed
.venv/bin/python -m pytest -q e2e --tb=short           9 passed
.venv/bin/python -m ruff check .                       All checks passed
.venv/bin/python tools/audit.py --db "$PWD/scholarships.sqlite3"
  SQLite integrity ok; foreign-key issues 0; verified scholarships 0; model artifacts 0
```

The disposable migration rehearsal used `tools/db.py --db private_data/task18/migration-rehearsal-fresh.sqlite3 upgrade head`, then `downgrade 0010_discovery`, then `upgrade head`. It retained 29 scholarships and 112 sources through each transition, with integrity `ok` and an empty foreign-key check. The manual-form browser test confirms that evidence is stored and unknowns remain pending. Conditional 304, parser-scope invalidation, permission probe fail-closed behavior, and manual form behavior are covered by automated tests.

The production service initially returned 503 readiness because its pre-existing Gunicorn workers had old code loaded while the database schema was upgraded. Gunicorn was gracefully reloaded and the existing worker restarted; `/health/ready` then returned 200. The worker is running, and no unrelated queued jobs were selected by the collection job. The production audit also shows two older document jobs in `failed/queue_expired`; their payloads were cleared by the existing expiry handler. The historic scrape log contains 7 `no_records` and 4 `no_valid_records` runs from earlier disabled/retired source attempts; the final approved-source run itself had 0 failures.

## Startup and collection commands

See [README startup instructions](README.md#install) and [deployment guide](docs/deployment.md). The local commands are:

```sh
.venv/bin/python tools/db.py upgrade head
.venv/bin/python -m scholarship_finder.worker
# Separate terminal:
HOST=127.0.0.1 PORT=5000 .venv/bin/python app.py
```

For a deliberate one-off job only, use `.venv/bin/python -m scholarship_finder.worker --once --job JOB_ID`; do not use it while the persistent worker owns the database lock. The source scheduler collects only currently approved/enabled sources with valid schedules. The only currently approved source is a single GOV.UK API endpoint, and its present announcement is expired and incomplete.

## Remaining blockers

1. There are no verified public scholarships. The student catalogue is honestly empty. The real Chevening announcement is expired and lacks a verified application destination.
2. The NSP pending NMMSS candidate still lacks a full, independently reviewed record and valid specific application destination. No details were promoted from the PIB notice or the restricted NSP page.
3. PIB's RSS endpoint returned no items and usable robots evidence was unavailable. Its manual material reuse policy does not permit assuming automated access.
4. The 104 replacement candidates have not had individual current terms, robots, licence and parser-scope reviews. They remain disabled. The original seven remain archived and disabled.
5. Student eligibility, recommendations and GPA features have no verified catalogue items to evaluate in production. Synthetic browser tests verify software behavior only.
6. Content and relevance ML have no artifacts or metadata and correctly use deterministic fallback. No real model result is claimed.
7. The collector is durable and tested locally on a single-host SQLite worker. It is not broad-source discovery, deployed production infrastructure, or a multi-host/PostgreSQL worker system.

Task 18 is therefore **partially implemented, not complete** against its requirement to publish genuine verified opportunities and demonstrate a current student-facing real scholarship. The strongest lawful current state is one actual licensed collection route, one expired/incomplete reviewed candidate, a disabled PIB manual-source candidate, and a functioning admin-reviewed import path.
