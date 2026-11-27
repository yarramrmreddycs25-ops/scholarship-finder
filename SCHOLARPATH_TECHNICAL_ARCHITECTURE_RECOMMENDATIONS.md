# ScholarPath Technical Architecture Recommendations

**Prepared:** 26 November 2026. This is an assessment and target direction; architecture and source code were not changed.

## 1. Current architecture snapshot

```mermaid
flowchart LR
  Student[Student browser<br/>HTML CSS vanilla JS] --> Flask[Flask app factory / WSGI]
  Admin[Admin browser] --> Flask
  Flask --> Routes[Route blueprints]
  Routes --> Auth[Flask-Login / CSRF / roles]
  Routes --> Eligibility[Deterministic eligibility]
  Routes --> Rank[Explainable baseline<br/>guarded relevance fallback]
  Routes --> Services[Profiles / catalogue / reminders / audit]
  Services --> DB[(SQLite + SQLAlchemy + Alembic)]
  Services --> Backup[Verified backups before protected catalogue writes]
  Routes --> Official[Verified catalogue + link policy]
```

The project is a modular Flask monolith with static frontend assets, SQLAlchemy ORM models, versioned migrations and SQLite. This is appropriate for the current single-host scale and team size. The architecture documentation explicitly does not claim PostgreSQL or multi-host compatibility.

Current active data areas include scholarship records, profile fields, saved opportunities, application tracking, reminders/notifications, authentication/session/rate-limit records, audit/history, official link evidence, and model/evaluation metadata. Historical source, scrape, document and job tables/mappings remain in the schema for retention but their active collection/OCR workflows were retired according to current README and Task 24 report.

## 2. Recommended target: evolve the modular monolith

Do not split services or introduce a new frontend framework now. Keep business rules in service modules, routes thin, and browser views accessible. Add only boundaries that support near-term needs:

1. **Catalogue evidence service:** one API/service boundary for source attribution, field evidence, independent check date, official-link validity and missing reasons.
2. **Student opportunity service:** shared eligibility, ranking, saved/tracked state and deadline action projection; deterministic policy remains the source of truth.
3. **Review/report workflow:** correction reports, stale records, duplicate suggestions and proposed source changes enter a human queue; no automation directly publishes.
4. **Search adapter:** safe conversion of structured or natural-language intent into existing normalized filters.
5. **Optional assistant boundary:** if approved later, retrieval service accepts only published records and evidence snippets, returns answer plus citations/unknowns; model vendor implementation stays behind an interface.

Keep module interfaces independent from Flask request context where practical so eligibility, ranking and evidence can be evaluated offline without initializing the production app.

## 3. Data model direction

### Existing fields to preserve and build on

The scholarship model already has normalized award, education/course/year/state/category, grade/CGPA-scale, income, dates, details/application URLs, evidence and missing-information fields. It also tracks active/record status, verification evidence, last verified and field-level audit/change records. Do not duplicate these casually.

### Potential additive schema changes

Only migrate fields required by an approved feature:

- `catalogue_reports`: report ID, scholarship ID, category, minimized description/evidence URL, reporter token or nullable user reference, created/status/resolution timestamps, reviewer and resolution audit.
- Rich application requirements: normalized `application_steps`, `award_basis` (one-time/annual/period), renewal rules, stackability and required-document evidence. Use child tables or JSON based on query/update patterns; document versioning and per-field provenance.
- Student checklist state: owner-scoped opportunity task table keyed by profile and record/academic-year round, with status, user-entered note only if needed, and expiry/deletion policy.
- Explicit interaction feedback: event type, opportunity, profile pseudonym/consent reference, timestamp, feedback reason, data-retention and deletion linkage. Avoid copying full profile snapshots into labels.
- Source freshness policy: policy version and review-by date may be derivable or stored; use explicit dates if operations need durable snapshots.

Each migration requires verified SQLite online backup, versioned migration and rollback plan, disposable-copy validation, integrity and record-retention comparison. Preserve legacy rows and audit evidence. No import-time schema mutation.

## 4. Data provenance and publication contract

Define a public record contract with:

- provider and official source URL;
- source-language and reuse/permission basis where relevant;
- critical eligibility/deadline/amount field evidence and check timestamps;
- independent reviewer and review status, while hiding internal notes;
- separate official details and application destinations;
- last link check and safe redirect/provider-domain result;
- explicit missing/ambiguous fields;
- active publication state and current review age policy.

Public results, facets, recommendations and counts must all call the same publication predicate. A change to any material eligibility/date/link field should invalidate verification or trigger a specific re-review rule. Model output and a successful HTTP fetch are never verification.

## 5. Recommendation and assistant architecture

```mermaid
flowchart TD
  Profile[Student profile fields explicitly supplied] --> Rules[Deterministic eligibility engine]
  Catalogue[Public verified catalogue] --> Rules
  Rules --> Groups{Eligibility state}
  Groups -->|eligible| Rank[Baseline ranking]
  Groups -->|needs verification| Explain[Unknown criteria and evidence]
  Groups -->|ineligible| Why[Known disqualifying checks]
  Rank --> Cards[Explainable recommendations]
  Explain --> Cards
  Catalogue --> Search[Structured search / future query parser]
  Search --> Cards
  Catalogue --> Retrieve[Future bounded retrieval]
  Retrieve --> Assistant[Optional assistant answer + citations + unknown]
```

The assistant must only answer from retrieved public verified records and approved instructions. Preserve citation identifiers to source fields/URLs. If evidence is absent, say so and point to provider contact/guidelines. Treat retrieved text as untrusted input; strip/contain prompt-like instructions. Do not include private student attributes unless necessary for a requested comparison, and do not send them to a model provider without separate privacy/cost approval. Add answer evaluation, rate limits, cost limits and graceful deterministic fallback.

## 6. Security, privacy and trust controls

- Preserve current scrypt auth, session rotation/revocation, CSRF, login throttles, role checks and authenticated ownership. Derive profile owner from the session, never client IDs.
- Add explicit rate limits for report, search and assistant endpoints; bound request and response sizes.
- Keep secrets, model artifacts, training data, backups and private student data outside Git and operational logs.
- Define retention/deletion for raw search queries, feedback, profile attributes, alerts and assistant traces. Default to not logging sensitive fields.
- Use aggregate admin analytics with minimum group thresholds to avoid re-identification.
- Keep operational diagnostics sanitized and preserve request IDs without user-provided data.
- Establish backup encryption/access control, restore drills, retention and incident response. Existing per-write backups are not a complete disaster-recovery plan.
- Review threat model for malicious links, open redirects, CSV formula injection, bulk import payloads, stored HTML/XSS and prompt injection as features expand.
- Add account recovery only as a separately secured, rate-limited workflow; current README notes no password recovery capability.

## 7. Operations and scale

### Near term

- Maintain single-host SQLite deployment with persistent local disk, explicit migrations, private random secret, HTTPS termination and monitored backups.
- Add structured, privacy-safe operational metrics: app readiness, DB integrity/space, backup age, notification run status, error classes, catalogue freshness and admin review backlog.
- Schedule routine restore rehearsal; monitoring should alert when readiness or backup age fails.
- Keep deadline reminder scheduling supervised and idempotent; document how duplicate scheduler instances are prevented.

### Scale only after evidence

If concurrency or availability requires multiple app instances, first port/test SQLite-specific audit/backup/locking semantics to PostgreSQL. Review transaction boundaries, uniqueness/idempotency, migrations, backup/PITR, job ownership and race conditions. Do not claim compatibility from SQLAlchemy alone. Add external queue/worker only when a durable background workflow is actually reintroduced and permission-approved.

## 8. Testing/evaluation architecture

- Unit test eligibility boundaries, unknowns, explicit universal criteria, scales, date windows and explanation fidelity.
- Integration test publication policy across listing, facets, recommendations, counts and detail routes for every role.
- Security test ownership, CSRF, role boundaries, data deletion, query abuse, link safety and report throttling.
- Migration test upgrades/downgrades on disposable copies and compare every retained relevant row, integrity and foreign keys.
- Browser test keyboard/mobile journeys and understandable empty/error states; treat screenshots as review evidence, not accessibility proof.
- Evaluate ranking only with real consented human judgments and profile-group holdouts; compare to deterministic baseline.
- Evaluate assistant citations and refusals with human-labeled and adversarial cases before controlled release.
- Clearly label fixture/synthetic software tests separately from live source, user outcome, model or provider accuracy evidence.

## 9. Deployment and external integrations

- **Email:** choose a transactional provider only after opt-in and unsubscribe behavior, bounce suppression, secret handling and message templates are ready. Do not send sensitive eligibility details in subject lines.
- **Calendar:** offer ICS export before paid calendar APIs; no synchronization/permission broadening is needed for a student-controlled file.
- **Source integrations:** require individual documented permission, approved domains, source-specific parser contract, rate limit, evidence, retention and human approval. No generalized crawler.
- **LLM/embedding APIs:** defer until a data-flow review establishes what profile/content can leave the service, cost caps, provider retention terms and deletion semantics. Local deterministic query parsing is preferred for first iteration.
- **External application portals:** keep the user in control, label that provider account/submission is external, and do not request/store provider passwords or OTR/Aadhaar identifiers.

## 10. Recommended phased architecture work

1. Reconcile target production database state with current code using read-only audit.
2. Define catalogue freshness/evidence schema semantics and review policy; extend public API safely.
3. Add report and student checklist workflows as owner-scoped, audited capabilities.
4. Add privacy-safe event/feedback contracts and deletion controls before collecting ML labels.
5. Add query parser and retrieval assistant as isolated optional services with deterministic fallback.
6. Revisit database/worker architecture only when measured scale or licensed automation needs justify it.

## 11. Explicit non-goals for this roadmap

- No immediate rewrite, microservices split, React migration, vector database, Kubernetes, or paid LLM requirement.
- No public success probability or uncalibrated “AI eligibility score.”
- No automated publication, generic scraping, OCR upload restoration or provider form submission.
- No claim that historical task reports, old training results, or synthetic fixtures establish current production behavior.
