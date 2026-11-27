# Permanent development rules

- Work on this existing Flask project; discover actual files before editing.
- Never invent scholarship details or training results. Synthetic test outcomes are never real model performance.
- Never put demo scholarships in public results. Existing violations must be reported and fixed in a separately scoped task.
- Never treat missing eligibility data as a confirmed match; report unknown criteria explicitly.
- Never scrape prohibited websites or bypass robots rules, authentication, CAPTCHAs or access restrictions.
- Never remove existing tests to make new changes pass. Report conflicting legacy expectations.
- Never change unrelated functionality unnecessarily.
- Every database change needs migration and backup protection: verified SQLite online backup first, explicit versioned migration and rollback plan, test against a disposable copy, then verify integrity and retained records. Never rely on import-time schema changes as a migration plan.
- Keep credentials, profiles, databases, uploads, training data, model artifacts and backups out of Git. Inspect staged files before committing.
- Never import app.py for a production audit: composing the app can initialize an empty schema and seed data. Use tools/audit.py instead.
- Tests and startup checks must use a temporary SCHOLARSHIP_DB_PATH. Never run destructive checks against the user's database.
- Run `python -m pytest` and `python -m ruff check .`; document existing failures without broad cleanup. Do not regenerate the legacy ZIP with private files.

- Derive private ownership only from Flask-Login's authenticated user. Never authorize through client-supplied profile IDs or assign unclaimed legacy profiles to new accounts.
- Preserve role checks, CSRF protection and owner-scoped document queries. Never disable them to make tests pass; authenticate test clients and obtain real CSRF tokens.
- Keep signing secrets private and random. Never hard-code an administrator password or put credentials in command-line arguments.

- Public catalogue results, facets, recommendations and counters must share the independent-verification publication policy for every role. Use the dedicated administrator queue for unpublished records.
- Never auto-verify from titles, scrape success or legacy timestamps. Preserve review evidence and append-only audit history; restore decisions return to needs_review. Keep cleanup dry runs read-only and refuse stale plans or reversions that would overwrite subsequent edits.

- Source fetching requires separate, current terms and robots evidence and explicit approved domains; unknown or prohibited permission fails closed on every fetching path. myScheme always requires real written authorization. Never infer permission from robots alone, a public page or a government domain.
- Preserve source-policy audit history. Scope changes invalidate approval; manual imports require administrator review of official material and reuse rights. Access denial, captcha, rate limits and parser failures must never generate fallback scholarship records.

- Collection must use a reviewed, source-specific listing/detail parser contract included in the source permission scope. Never fall back to whole-page text, link-title keywords or a listing URL as an application URL.
- Require matching published identifiers for detail pages and associated PDF guidelines. Preserve per-field URL/quote evidence and explicit missing reasons; identity conflicts require review. Fixture validation never establishes real source permission or live accuracy.

- Keep discovery, official details and application URLs distinct. Official actions require current independent provider-domain, published-link and safe-redirect evidence. Never substitute a homepage; label verified general application portals accurately.
- Hide expired, changed or invalid destination actions immediately and return broken/outdated links to review through backed-up audit operations. Live rechecks still require source permission; offline fixture evidence is never real link verification.

- Eligibility and selected eligibility filters must share the deterministic engine. Return only eligible, ineligible or needs_verification; known failures override unknowns, and missing restrictions never imply unrestricted eligibility.
- Use exact normalized allowed values, explicit source-backed universal conditions and actual CGPA grading scales. Never invent CGPA/percentage conversions. Keep unresolved records separate from confirmed recommendations; model scores cannot override mandatory failures.

- Document extraction is a suggestion, never an automatic profile update. Require explicit selected-field confirmation, additional uncertainty/conflict acknowledgements and stale-profile protection. Keep manual entry usable on OCR failure.
- Process documents locally with bounded resources, redact identity numbers before persistence, remove private temporary files immediately and expire owner-scoped derived results. OCR confidence is heuristic; report measured synthetic benchmarks separately from real-world accuracy.

- Content-classifier labels require actual human review and documented lawful excerpt reuse. Never convert catalogue statuses, model predictions, demos or generated examples into real training labels. Isolated synthetic tests establish software behavior only.
- Content-model activation requires sufficient diverse data and the fixed source-separated held-out gates, including at least 95% genuine precision. Never tune against the held-out report or let classification publish/verify records. Dataset changes invalidate activation; missing, stale, corrupt or poor models use deterministic review fallback.

- Recommendation relevance is separate from eligibility and the legacy outcome predictor. Evaluate every opportunity first; keep eligible, needs-verification and ineligible groups separate. Rank only within groups; ML may order only already eligible opportunities and must never resolve missing requirements.
- Relevance labels require actual human judgement and consented, minimized real profiles, with stable pseudonymous profile groups. Synthetic personas and unjudged items never become real relevance labels. Group held-out evaluation by profile, compare NDCG@5/Precision@5 and coverage against the fixed deterministic baseline, and fail back to deterministic ranking unless current representative evaluation supports activation.
- Flask test modules must establish the disposable test app/database before importing configuration-dependent project modules, and explicitly refuse the production database path.

- Academic improvement advice is a read-only counterfactual, never a saved grade or award promise. Use only compatible published thresholds, keep current eligibility separate, expose unresolved requirements and suppress future opportunities with other known mandatory failures. Never convert CGPA scales or percentages arbitrarily.
- Credit projections require documented completed/remaining credits and the actual grading scale. Use exact credit-weighted arithmetic for feasibility; distinguish a student-selected target from the scholarship minimum, flag impossible targets and report insufficient history instead of guessing semester grades.

- Production scraping, link checking and document extraction must use durable owner/role-scoped jobs and the separate bounded worker. Preserve 202/polling UI flows; never return to process-local job state or long-running work in request handlers. Recheck source permission and current worker authorization before execution.
- Keep queued uploads and OCR scratch data private, bounded and cleaned on success/failure/expiry; never place document text, filenames, credentials or student fields in job metadata or operational logs. Preserve request-ID diagnostics with route templates, and monitor worker readiness/retention.
- Production requires explicit backed-up migrations and external signing material. Do not silently initialize production schema or claim PostgreSQL/multi-host compatibility while SQLite-specific review/audit/backup paths remain. Browser fixtures and captured destinations are software evidence only; CI/container results must be measured, never assumed.
