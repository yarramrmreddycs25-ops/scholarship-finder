# Project status — final source release

> **Historical report superseded by Task 24.** OCR and source-collection results below describe the pre-cleanup application. See [TASK24_CLEANUP_REPORT.md](TASK24_CLEANUP_REPORT.md) for the current feature set.

26 October 2026. The existing Scholarship Finder has passed the critical student and administrator **software journeys** on disposable fixtures. It is ready for a source handoff, not a claim of a populated live service or fully validated hosted production deployment.

| Feature | Working / Fallback / Blocked / Failed | Tests | Notes |
|---|---|---|---|
| Registration, login/logout and roles | Working | Security tests + real browser registration/login/logout | Password hashing, sessions, CSRF and admin guards preserved |
| Private profile creation/edit/save/reload | Working | API and Playwright | Authenticated ownership; legacy data never assigned to new users |
| Explorer, search and filters | Working | API/rule matrix + Playwright | Public policy excludes demos, advertisements and pending records |
| Verified real opportunity content | Blocked | Read-only database audit | **0 independently verified public scholarships**; 20 legacy records retained |
| Internal details and separate official actions | Working | API/link tests + intercepted browser popups | `.example` fixture targets only; no homepage substitutions |
| Actual live provider-link verification | Blocked | Permission registry audit | No approved live source/verified public record available |
| Deterministic eligibility | Working | Boundary/unknown/normalization matrix | eligible / ineligible / needs_verification; unknown is not a match |
| OCR upload/review/confirmation | Working | OCR/privacy tests + separate-worker browser upload | Local synthetic benchmark only; selected confirmation preserves unselected fields |
| Recommendation ranking | Fallback | Ranking tests + Playwright | Deterministic eligibility-first ranker; no validated trained relevance model |
| GPA/future scholarship advisor | Working | Exact math/counterfactual tests + Playwright | Read-only, actual scales, no invented thresholds or award promises |
| Saved scholarships/deadline tracking | Working | API + browser save/status/reload | Known dates only; unavailable saved items preserve history |
| Source health, errors and history | Working | Policy/queue tests + browser | Permission reasons visible; automated fetching remains disabled |
| Automated live sources | Blocked | Registry audit | **7 blocked**; no bypass or fixture-as-live claim |
| Reviewed manual import and duplicate prevention | Working | API/extraction tests + new browser case | Material/reuse acknowledgement; duplicate updates same item; never auto-publishes |
| Candidate approve/reject/restore and missing data | Working | Audited review tests + browser | Synthetic workflow evidence; real records require independent official review |
| Content classifier ML | Fallback | Safeguard/model-loading/gate tests | 0 real reviewed samples; no trained active classifier or real performance claim |
| Relevance ML | Fallback | Group/gate/model fallback tests | Insufficient real human-reviewed relevance data; real NDCG@5/Precision@5 unavailable |
| Durable jobs and diagnostics | Working | Worker/process/security/health tests + Gunicorn journeys | SQLite state, leases, bounded subprocesses, private cleanup and sanitized logs |
| SQLite migration and backup | Working | Disposable upgrade/downgrade/upgrade + integrity/value comparison | Schema **0009_jobs**; no database change in this final cleanup task |
| Docker/hosted CI/HTTPS deployment | Blocked | Config supplied; local checks pass | Docker unavailable; remote CI and real TLS hosting not executed |
| PostgreSQL/multi-host operation | Blocked | Startup rejection tested | SQLite-specific review/audit/backup code is not ported |
| Email reminders | Blocked | In-app preferences tested | SMTP credentials/service not configured |
| Release packaging and cleanup | Working | Privacy/manifest/cleanup tests + extracted-release validation | Source-only allowlist; protected originals preserved; measured final results in report |

## Actual catalogue and AI state

The production database retains 20 scholarship records: 3 demo, 16 rejected and 1 needs_review. The public verified count is zero. NSP, Buddy4Study, Vidyasaarathi, AICTE, UGC, Reliance Foundation and myScheme stay disabled; myScheme has no written authorization. No new real records, model labels or training outcomes were fabricated. Relevance/content ML remains unavailable and deterministic safeguards work.

The OCR benchmark measures 14 synthetic documents, 14 correct classifications, 66 correct expected fields, zero false positives and 116 correct abstentions on the tested local OCR installation. This is not real-world student-document accuracy. No real learned-model metrics are available.

## Release boundaries

The source archive contains runtime code, migrations, development tests, explicit synthetic fixtures, current instructions and reviewed screenshots. It contains no private database/accounts, signing key, uploads, models, real training data, old archives/backups or caches. An extracted install starts with an empty public catalogue and no default administrator. Keep the existing database/configuration separately; the source release does not replace them.

See [README](README.md), [test evidence](FINAL_TEST_REPORT.md), [file audit](FILE_AUDIT.md), [student/admin guide](docs/user-guide.md) and [deployment](docs/deployment.md). Existing backups, unique assets, historical task documentation and Git index/history remain preserved in the original workspace/checkpoint. The unborn Git branch was not falsely tagged; delivery uses a new checksummed source archive.
