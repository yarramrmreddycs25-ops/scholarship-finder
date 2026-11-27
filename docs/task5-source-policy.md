# Task 5 — Safe scholarship source management

Completed 2026-10-24. Work stops after Task 5. No external scholarship collection was run, no new scholarship details were invented, and no production scholarship, profile, application or scrape-history row was changed or deleted.

## Official policy review

Terms and robots rules were researched separately using the web research tool on 2026-10-24. A page that the tool could not access is recorded as **unknown**, not as a confirmed site refusal, a permissive robots file, or a grant of permission. Robots permission alone never establishes terms/reuse permission. Government ownership and public page visibility do not establish automation permission.

| ID / source | Terms assessment | Robots assessment for configured URL | Before → after automated fetching | Registry policy |
| --- | --- | --- | --- | --- |
| 1 NSP | No applicable automation permission established on official Students page; attempted terms URL returned 404 | Official robots URL inaccessible through research tool; unknown | Enabled → disabled | unknown |
| 2 Buddy4Study | Official terms page exposed only a heading; applicable permission unverified | Wildcard rules disallow `/media-url/*` and `/UID/*`; configured root not excluded | Enabled → disabled | unknown |
| 3 Vidyasaarathi | Personal/noncommercial use limitation; permission for catalogue automation not established | Official robots URL inaccessible through research tool; unknown | Enabled → disabled | permission_required |
| 4 myScheme | Bots and scrapers prohibited without express written authorization; none available | Official robots URL inaccessible through research tool; unknown | Enabled → disabled | prohibited |
| 5 AICTE | Official site/terms attempts unavailable or timed out; permission unverified | Official robots URL inaccessible through research tool; unknown | Enabled → disabled | unknown |
| 6 UGC | Official home page inspected; applicable automation permission not established; attempted terms endpoint unavailable | Official robots URL inaccessible through research tool; unknown | Enabled → disabled | unknown |
| 7 Reliance Foundation scholarships | Foundation site has copying/reuse restrictions; applicability to scholarship subdomain and permission for this use remain unverified | Scholarship subdomain robots URL inaccessible through research tool; unknown | Enabled → disabled | permission_required |

Official evidence links:

- NSP: [Students page](https://scholarships.gov.in/Students), [attempted terms endpoint (404)](https://scholarships.gov.in/termsAndConditions), [robots](https://scholarships.gov.in/robots.txt).
- Buddy4Study: [terms](https://www.buddy4study.com/terms-and-conditions), [robots](https://www.buddy4study.com/robots.txt). The readable robots file does not resolve the incomplete terms assessment.
- Vidyasaarathi: [terms of use](https://www.vidyasaarathi.co.in/Vidyasaarathi/TermsOfUse), [robots](https://www.vidyasaarathi.co.in/robots.txt). The terms refer to the `.com` domain while served on the configured `.co.in` host; this does not establish permission for this project.
- myScheme: [terms of use, Limitation on Use](https://www.myscheme.gov.in/terms-of-use), [robots](https://www.myscheme.gov.in/robots.txt). The application specifically requires a written-authorization reference and scope note before any myScheme domain may be approved.
- AICTE: [official site](https://www.aicte-india.org/), [attempted terms endpoint](https://www.aicte-india.org/terms-and-conditions), [robots](https://www.aicte-india.org/robots.txt).
- UGC: [official site](https://www.ugc.gov.in/), [attempted terms endpoint](https://www.ugc.gov.in/TermsConditions), [robots](https://www.ugc.gov.in/robots.txt).
- Reliance: [Foundation terms](https://www.reliancefoundation.org/terms-conditions), [scholarship site robots](https://scholarships.reliancefoundation.org/robots.txt). Reuse permission should be confirmed for the actual material and host before import or automation.

These are conservative project decisions, not claims that every disabled website prohibits all automated access. No permission request was sent, no authorization was fabricated, and no CAPTCHA/authentication/anti-bot barrier was bypassed. The reviewed machine-readable assessment is [source_policies/2026-10-24.json](../source_policies/2026-10-24.json).

## Registry and administrator workflow

The existing `sources` table and APIs are retained. Revision `0005_sources` adds exact approved domains, policy status, automation method, adapter name, separate terms/robots evidence, authorization reference, reviewer, review/expiry times, effective health, last error, last attempt and persistent cooldown. The existing name, listing URL, last-success time and collection history are preserved. The API derives the website origin from the listing URL.

Existing successful-run timestamps are historical extraction timestamps; they do not certify source permission or scholarship verification. The current registry shows all seven as `blocked_policy`, with zero effectively enabled sources. The NSP adapter is `nsp_students_v1`; the remaining configured adapters are `generic_html_v1`. Automation method is currently `manual_import` for all seven, with HTTP collection disabled.

Sign in as administrator, open **Data sources** on `/`, then **Review permission** for a source. Review official terms and robots separately, list exact approved hosts (no wildcard/subdomain inheritance), and record the checked scope in notes. If written authorization is needed, retain it privately and record its reference and scope. Approval is an administrator attestation after inspecting real evidence; the application cannot authenticate a legal permission document automatically.

Saving a policy review always leaves the source paused. A separate **Enable** action succeeds only with an approved, unexpired review and available adapter. Reviews expire after 30 days. URL or adapter/source-type changes invalidate the approval and disable fetching. Every registry mutation takes a verified SQLite online backup and records before/after states, actor and time in `source_policy_audit`. Removing a source preserves its audit history and scholarships.

Endpoints (administrator session and CSRF required for mutations):

```text
GET   /api/sources
POST  /api/sources
PATCH /api/sources/<id>
PATCH /api/sources/<id>/policy
GET   /api/sources/<id>/policy-history
DELETE /api/sources/<id>
```

A source starts disabled/unknown, even if `enabled: true` is sent at creation. The existing source-policy JSON review endpoint accepts `policy_status`, `approved_domains`, separate `terms` and `robots` objects (`status`, official `url`, explanatory `note`), and optional `authorization` (`written`, private `reference`, scope `note`). Approval requires both evidence checks; written authorization is required when terms permission is absent, and always for myScheme. Review does not imply public scholarship verification.

## Fetch safety and meaningful outcomes

All entry points share permission gates: synchronous and queued scraping, scheduled collection, direct page/PDF extraction, detail pages and redirect destinations. The old NSP PDF-host exception was removed. Each network URL is validated against reviewed exact domains and public DNS/IP destinations; credentials, nonstandard ports, local/reserved/private addresses and cross-domain redirects outside the approved scope are rejected. Environment proxies/netrc credentials are not inherited.

Robots are checked at runtime, including redirect destinations. Unavailable/malformed rules deny access; a genuine 404/410 represents no published robots file, but still requires an approved terms review. Robots redirects are refused pending review. A crawl-delay/request-rate slower than the supported five-second interval blocks collection pending operator review rather than fetching too fast.

Requests use 5-second per-host spacing, a persisted 60-second minimum between source runs, connect/read timeouts, at most three attempts for transient network/5xx failures, bounded streamed downloads and at most four redirect hops. Authentication/access denial (401/403), CAPTCHA/login/challenge pages and 429 responses are never retried automatically. Retry-After dates/seconds are persisted as a cooldown, shared across sources on that host; an unknown 429 reset defaults to a one-hour hold. Access/robots/domain barriers disable the affected source. No authenticated scraper, browser challenge solver or proxy rotation is provided.

| Outcome | Meaning |
| --- | --- |
| blocked_policy | Missing, prohibited, expired or out-of-scope permission |
| blocked_robots / blocked_domain | Runtime robots refusal/unverifiable rules, or URL outside approved domains |
| blocked_access | Authentication, forbidden access, CAPTCHA or anti-bot challenge |
| rate_limited | Source-run interval, HTTP 429, or Retry-After cooldown |
| network_timeout / network_error | Timeout, connection or HTTP transport failure |
| parser_failure | Adapter exception or fetched content with no recognized scholarship listings |
| no_valid_records | Listings were extracted but none passed structural validation |
| zero_results | Fetched source text explicitly reports no available scholarships; absence of parser matches alone is insufficient |
| success | At least one structurally valid candidate extracted; still no independent scholarship verification |

Errors retain intelligible messages and machine-readable codes. Source health is no longer overwritten by scholarship-count summaries. No fetch/parser failure fabricates fallback scholarship records. Extracted records remain candidates/review items; the Task 4 public-catalogue gate remains in force.

## Reviewed manual imports

Administrators can import JSON without fetching a disabled source. The UI now requires an official material URL, confirmation of official origin and reuse rights, and a review note. The API requires `reviewed_material` alongside `records`:

```json
{
  "reviewed_material": {
    "official_url": "https://official-provider.example/notice",
    "official_material": true,
    "rights_confirmed": true,
    "note": "Explain the actual official material and applicable reuse permission."
  },
  "records": []
}
```

Records must cite that reviewed material domain. Imports take a backup and retain the actual administrator ID, timestamp, material URL and notes in private provenance. Imported verification claims do not publish records; independent scholarship review is still required. A disabled automation policy does not itself grant manual reuse rights. No production import was made.

## Migration, quarantine and rollback

Exact commands executed from `/Users/pradeep/Documents/Scholarship`:

```sh
.venv/bin/python tools/source_policy.py > reports/task5-policy-dry-run.json
.venv/bin/python tools/db.py --db /Users/pradeep/Documents/Scholarship/scholarships.sqlite3 upgrade head
.venv/bin/python tools/source_policy.py --apply > reports/task5-policy-applied.json
.venv/bin/python tools/audit.py > reports/task5-after-audit.json
.venv/bin/python app.py
.venv/bin/python tools/smoke.py > reports/task5-http-smoke.json
.venv/bin/python -m pytest -q > reports/task5-tests.txt
.venv/bin/python -m unittest tests.py > reports/task5-unittest.txt 2>&1
.venv/bin/python -m ruff check .
git diff --check
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check script.js
```

The previous server (PID 9962) was stopped before migration. `tools/source_policy.py` is read-only unless `--apply` is passed. Apply locks writers, backs up the database, disables all registered sources with the reviewed policy (unknown for any unassessed source), and records each source's exact before/after state. It never grants permission or modifies scholarships. Schema migration adds fail-closed defaults while preserving original source values; quarantine is the separate audited operation that changes the seven legacy enabled flags.

Verified backups:

- Code/config checkpoint: `/Users/pradeep/Documents/Scholarship/private_backups/task5-20261024T161615Z/`.
- Pre-task database: `/Users/pradeep/Documents/Scholarship/private_backups/task5-20261024T161615Z/database/20261024T161615Z-a9d1dc5e/scholarships.sqlite3`.
- Pre-migration database: `/Users/pradeep/Documents/Scholarship/private_backups/migrations/20261024T162557Z-c5c07ce4/scholarships.sqlite3`.
- Immediate pre-quarantine database: `/Users/pradeep/Documents/Scholarship/private_backups/migrations/20261024T162557Z-525d7570/scholarships.sqlite3`.

Backup SHA-256 matches its manifest. Original scholarship values (20 records), all 44 scrape runs, Task 4 audit history, private ownership/account tables and all other existing tables are unchanged. All seven sources remain; only their legacy `enabled` flags changed. Seven source-policy audit entries were added. Integrity is OK with no foreign-key violations. Evidence: [applied decisions](../reports/task5-policy-applied.json), [preservation check](../reports/task5-preservation.json), [read-only final audit](../reports/task5-after-audit.json).

Do not restore the old enabled flags just to roll back UI code. Re-enable a source only through a new supported permission review. The schema downgrade to `0004_catalogue` refuses to discard populated source review/audit history. For a full schema/code rollback, stop the server/scheduler, preserve the current database with `tools.backup.backup_database`, verify the saved manifest hash and restore a compatible backup using SQLite's backup API (see the migration guide). Keep automated fetching disabled while resolving policy review. Never delete audit rows to force downgrade.

## Tests and changed files

Final results: **157 pytest tests passed in 21.56 seconds**, **30 original unittest tests passed in 6.918 seconds**, and **27 live localhost HTTP checks returned the expected responses**. Ruff, JavaScript syntax and `git diff --check` passed. The final test evidence is linked below. Tests use disposable databases and explicit synthetic authorization evidence only; none claims permission from a real source. Coverage includes authorized fixture collection; unknown/prohibited policy denial before fetching; myScheme written-authorization enforcement; source scope/expiry invalidation; PDF and scheduled/queued permission gates; exact-domain redirects; runtime robots refusal; 401/403/429 and CAPTCHA barriers; bounded retries/timeouts; persisted host cooldowns; parser-vs-zero-result reporting; no fake scholarships; administrator/CSRF controls; reviewed manual imports; backups; migration data preservation and unsafe downgrade refusal.

- [pytest results](../reports/task5-tests.txt)
- [original 30 unittest results](../reports/task5-unittest.txt)
- [27 live localhost startup/security smoke checks](../reports/task5-http-smoke.json)

New files: `scholarship_finder/source_policy.py`, `scholarship_finder/source_registry.py`, `migrations/versions/0005_source_policy.py`, `tools/source_policy.py`, `source_policies/2026-10-24.json`, `test_source_policy.py`, this report.

Updated files: `scholarship_finder/models.py`, `database.py`, `factory.py`, `catalogue_audit.py`, `scraping.py`, `security.py`, `routes/sources.py`, `routes/scholarships.py`; `tools/audit.py`; `index.html`, `script.js`; `tests.py`, `test_migrations.py`, `security_test_support.py`; `AGENTS.md`, `README.md`, `migrations/README.md`, and the authentication guide. Existing tests were retained, with explicit synthetic permission/material-review setup added where the new policy requires it.

Remaining work: obtain actual permission where required; complete inaccessible official policy/robots checks without bypassing restrictions; repair site-specific adapters only after authorization; and independently verify candidate scholarships before publishing. Public catalogue remains empty. No model training or OCR changes were made.
