# Discovery and authorized collection upgrade — 26 October 2026

The existing project now supports a larger disabled source-candidate registry, retained archives, reviewed structured adapters, durable per-source schedules and an administrator discovery dashboard. **Broad Indian-source collection is not yet operational:** 104 researched candidates still need individual permission/scope review. One licensed public API was actually exercised and saved a real scholarship candidate; it is expired and incomplete, so **nothing was automatically published**.

## Actual final numbers

| Measure | Result |
|---|---:|
| New source entries discovered | **105**: 104 potential replacement sources plus the separately researched GOV.UK API |
| New candidate entries with individual collection permission not yet verified | **104**, disabled |
| Sources with verified current collection permission | **1**, licensed GOV.UK Content API |
| Active working adapters/sources | **1** live-tested source using `reviewed_govuk_v1` |
| Retained source registry total | **112** |
| Original blocked source configurations archived | **7**, none deleted or reactivated |
| Actual new scholarships collected into production | **1** |
| New records passing the basic complete-record validator | **0**, application URL missing |
| New records independently validated and published | **0** |
| Total scholarship records | **29** |
| Total awaiting administrator scholarship review | **10**, including the new candidate |
| Retained rejected records / demos | **16 / 3** |
| Public verified catalogue | **0** |

The 104 candidate entries represent potential source scopes, not 104 confirmed independent providers or licences. They prioritize Indian government departments/portals, universities and foundations; 23 are historical official PDF documents. Their source URLs are backed by actual search results, but current institution identity, terms, robots, licence and extraction scope still require review. See the [104-entry readable inventory](docs/discovered-sources-2026-10-26.md) and [machine-readable registration inventory](source_policies/discovery-2026-10-26.json). Unknown permission is explicitly recorded, never inferred from an accessible page or government domain.

Across the complete retained registry, current classifications are one licensed API, two archived permission-required sources, one archived prohibited source, and 108 not-yet-verified entries (104 new candidates plus four archived legacy unknowns). The seven old adapters remain retired and their history/provenance stays available. Source fetching no longer depends on them.

## Permission and genuine live extraction evidence

The [GOV.UK reuse policy](https://www.gov.uk/help/reuse-govuk-content) explicitly documents API reuse under the Open Government Licence. The [official API reference](https://content-api.publishing.service.gov.uk/reference.html) documents `/api/content/{path}`. [GOV.UK robots](https://www.gov.uk/robots.txt) was separately fetched and parsed: the reviewed endpoint is allowed for this collector; search/print restrictions were not bypassed. Attribution and the [OGL v3.0 licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) are recorded. This approval covers one first-party announcement, not external sites, photographs, arbitrary searches or all GOV.UK content.

Actual registered endpoint:

`https://www.gov.uk/api/content/government/news/applications-open-for-2027-to-2028-chevening-scholarships-to-study-in-the-uk`

The API responded HTTP 200. The source-specific adapter checks its published identity, British High Commission New Delhi publisher and expected scholarship fields. It extracted **Chevening Scholarships 2027–2028 (India)**, its published education/work/citizenship conditions, financial-support description and application dates. The [official announcement](https://www.gov.uk/government/news/applications-open-for-2027-to-2028-chevening-scholarships-to-study-in-the-uk) is stored as the individual details URL. No application destination was invented from the provider homepage.

The published closing date is **6 October 2026**, which has passed. Complete academic/income/category/documents rules and a suitable application link remain unconfirmed. The record is **ID 29, `needs_review`**, with source evidence and explicit unknown reasons. It is not a currently open opportunity, a verified public scholarship or a claimed award recommendation. A read-only comparison against this actual record returned `ineligible` because its application period has closed; unknown conditions did not override that failure.

Saved-fixture adapter validation preceded actual collector runs. On a disposable copy, the first real network collection inserted one candidate and a second live run reported `duplicates_skipped: 1`, `inserted: 0`. A separate durable worker also processed a specifically selected copy job successfully without changing unrelated jobs. Production then used a queued owner-scoped job and the separate worker: **one page fetched, one record extracted/inserted, zero transport/parser failures, zero complete records, zero published**. These are measured collection outcomes, not fixture counts or model metrics.

Private evidence: `private_data/discovery/govuk-live.json`, `govuk-robots.txt`, `govuk-terms.txt`, `copy-collection.log`, `copy-queued-collection.log`, `copy-worker.log`, `production-collection-result.json`, and `production-worker.log`. No scholarship content was automatically fetched from the 104 unapproved candidate sources. No CAPTCHA, authentication barrier, source restriction or rate limit was bypassed.

## Implemented changes

- Revision **`0010_discovery`** adds nullable source archive timestamps, discovery evidence and persistent schedule configuration. Existing row values are preserved. A downgrade refuses to discard populated evidence.
- A backed-up, versioned registry operation archived source IDs 1–7, registered 104 disabled candidates and separately approved the licensed API source, ID 112. Archive retains IDs, relationships, policy audits and run history; restoration returns a source to review with fetching disabled.
- The existing HTML/detail/permitted-PDF parser remains. New reviewed contracts support JSON/API field paths, CSV columns and RSS item fields. They require published identity, an individual details URL, an exact record-type filter, approved fetch URLs and per-field evidence. Unsupported layout/identity changes fail clearly, without fallback scholarships. Multiple approved feeds on the same host resolve to their own adapter/scope.
- Bounded pagination, existing safe URL/redirect/robots/rate/retry gates, source health, missing reasons and conservative identity deduplication are retained. Repeated and cross-source canonical-identity cases are tested. Uncertain fuzzy aliases are not automatically merged.
- The worker now atomically queues due approved-source jobs from persisted schedules, prevents duplicate active work and rechecks current permission and active administrator ownership. The licensed source has a daily schedule, owned by the existing sole active administrator under the user's upgrade authorization. Its first scheduled refresh is after the initial collection. No account, password or privilege was changed.
- Collection changes retain scholarship history, invalidate verification and use existing update notifications. Closed deadlines remain out of eligible recommendations while records stay stored.
- `/admin/discovery` provides active, candidate, permission-review and archived source sections; Add Source/bulk registration; policy inspection/review; enable/pause/archive/restore/scheduling controls; collection logs; and newly collected (last 24 hours), pending, verified and expired scholarship sections. Admin authentication and CSRF remain mandatory.
- The existing Flask entry point, public publication policy, student ownership protections, manual imports, OCR, recommendations and GPA behavior were preserved. No real classifier/relevance training or activation is claimed.

## Verification results

| Command/check | Actual result |
|---|---|
| `.venv/bin/python -m pytest -q` | **567 passed, 0 failed**, 1 dependency deprecation warning; **74.16 seconds** |
| Browser subset `.venv/bin/python -m pytest e2e -q` | **8 passed**, 26.80 seconds; included in full pytest total |
| Non-browser coverage | **559 cases** in the final combined run; do not add separate reruns to the total |
| `.venv/bin/python -m unittest tests -q` | **30 passed**, 7.124 seconds; overlaps pytest coverage |
| `.venv/bin/python -m ruff check .` | Passed |
| `.venv/bin/python -m pip check` | No broken requirements |
| `git diff --check` | Passed |
| Migration copy upgrade → downgrade to `0009_jobs` → upgrade | Passed, preserving all 28 existing scholarships and seven existing sources |
| Retained-evidence downgrade refusal | Passed; transaction rolled back without evidence loss |
| Production retention/integrity | Passed: original 28 scholarships, original seven source projections, accounts/profiles/saves/applications and pre-existing logs/jobs retained; integrity `ok`, no foreign-key violations |
| Actual-registry startup/browser smoke | Gunicorn startup, administrator login, correct 1/104/7 source sections, real expired candidate, empty public catalogue, active queue and mobile overflow checks passed on a disposable actual-data copy |

Fixture tests cover HTML, JSON, CSV, RSS and the specific API path. Only the GOV.UK path has new authorized live evidence; JSON/CSV/RSS support must not be described as successful live extraction from unapproved Indian sources. Browser accounts/data used for software journeys are explicitly temporary. Actual-registry screenshots use a database copy and a temporary administrator without inserting fictional sources/scholarships.

The original two migration-test failures were repaired by isolating those tests' intended source/identity fixtures from unrelated production job/archive history. The job-history refusal tests remain. Schema-head assertions now expect `0010_discovery`. No tests or migration protections were removed. An initial source CRUD regression was repaired by preserving the old 404 update contract for archived entries while retaining the archived row. New test-fixture serialization/required-column mistakes were fixed; the final complete suite passes. The remaining warning is scikit-learn's SciPy L-BFGS deprecation in an isolated synthetic training-mechanics test, not a new project failure or real performance result.

There were no startup errors in the final Gunicorn smoke. Docker/hosted CI/HTTPS deployment was not run in this upgrade, and PostgreSQL remains unsupported. All validation web servers and targeted workers were stopped. The two pre-existing queued **document** jobs were left unchanged; production validation did not process students' uploads.

Screenshots: [actual registry desktop](reports/discovery-actual-registry.png), [actual registry mobile](reports/discovery-mobile.png), [synthetic browser workflow evidence](reports/discovery-dashboard-fixture.png). Private raw test logs are under `private_data/discovery/logs/`; migration, retention, dashboard and expired-rule evidence is in that same private directory.

## Database backups and rollback

Pre-upgrade verified online backup:

`private_backups/discovery-upgrade/20261026T055953Z-6656cdd0/scholarships.sqlite3`

Schema-migration backup:

`private_backups/migrations/20261026T062241Z-c4b95442/scholarships.sqlite3`

Registry data-operation backup:

`private_backups/migrations/20261026T062242Z-8979a1ce/scholarships.sqlite3`

Backup manifests include integrity, table counts and SHA-256; the online backup implementation compares complete source/backup dumps. Production schema is now **`0010_discovery`**. No production rollback or record deletion occurred. See [migration, safe rollback and exact application/worker commands](docs/discovery-and-collection.md). Do not force a downgrade through retained-evidence protection or overwrite later student work from an old snapshot.

Actual production commands included:

```sh
.venv/bin/python tools/db.py --db scholarships.sqlite3 upgrade head
.venv/bin/python tools/discovery_registry.py --db scholarships.sqlite3 --apply --approve-govuk --schedule --collect
.venv/bin/python -m scholarship_finder.worker --once --job a1fa073c4a31440190f4f1f1dcbbdeba
.venv/bin/python tools/audit.py --db scholarships.sqlite3
```

The selected job is complete; it is not a command to recollect repeatedly. The one-time approval tool refuses to renew its 26 October permission evidence on a later date. Normal operation uses the running worker and authenticated dashboard, with current policy review. A persisted schedule cannot run while the worker is stopped.

## Files changed

- Migration: `migrations/versions/0010_discovery.py`.
- Registry/policy/storage: `scholarship_finder/models.py`, `source_registry.py`, `source_policy.py`, `discovery.py`, `database.py`, `catalogue_audit.py`, and compatibility whitelist in `tools/source_policy.py`.
- Collection: `scholarship_finder/parsers/structured.py`, `parsers/__init__.py`, `collection.py`, `durable_jobs.py`, `worker.py`.
- HTTP/UI: `scholarship_finder/routes/discovery.py`, `routes/__init__.py`, `routes/sources.py`, `operations.py`, `access.py`, `source_discovery.html`, `source_discovery.js`, `index.html`.
- Operator/data configuration: `tools/discovery_registry.py`, `source_policies/discovery-2026-10-26.json`, `.env.example`.
- Tests/evidence fixture: `test_discovery_collection.py`, `test_migrations.py`, `test_operations.py`, `test_source_policy.py`, `test_source_extraction.py`, `e2e/test_journeys.py`, `fixtures/extraction/govuk_api.json`.
- Documentation: this report, `README.md`, `docs/discovery-and-collection.md`, `docs/discovered-sources-2026-10-26.md`.
- Private database, backups, operational receipts/logs/screenshots; private paths remain excluded from Git. Existing staged/untracked work was preserved; no broad staging, reset or commit occurred.

## Remaining work and limitations

Individual current terms, robots, licence and scope review is **not complete for the 104 new candidates**. They remain disabled and classified Not yet verified. No Indian candidate is yet approved for automation. The archived permission-required/prohibited sites still need applicable provider consent/written authorization; public access does not solve that requirement. No outreach or permission agreement was fabricated.

The single approved adapter covers a fixed, expired annual announcement. It demonstrates actual licensed ingestion and scheduling, not continuous discovery of future annual rounds or a useful active catalogue. New annual identities/layouts require contract review. Historical PDF candidates, JavaScript/login sites, authenticated/licensed feeds without credentials, complex RSS namespaces and stricter rate policies need suitable independently reviewed adapters before activation. No broad keyword crawler or browser bypass was added.

There is still **no verified public scholarship collection**. To achieve useful broad discovery, prioritize current Indian provider feeds with explicit reuse/automation grants, finish those policy reviews, validate their fixtures/live scope, and independently verify complete current scholarship and application-link evidence. The dashboard, migration and permission gates now support that work, but neither a large candidate list nor passing tests substitutes for it.
