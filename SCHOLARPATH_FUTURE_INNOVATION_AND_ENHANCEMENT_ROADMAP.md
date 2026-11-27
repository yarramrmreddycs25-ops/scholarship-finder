# ScholarPath: Future Innovation and Enhancement Roadmap

**Prepared:** 26 November 2026  
**Scope:** Read-only assessment of the existing project and a product/technical roadmap. No source code or database was changed to prepare this report.

## 1. Executive summary

ScholarPath already has more than a listing page: it is a Flask/SQLAlchemy student workspace backed by SQLite, with authentication, private profiles, deterministic three-state eligibility, explainable recommendation groups, a guarded relevance-ranking experiment, saved opportunities, application tracking, reminders, GPA advising, and administrator catalogue management/review. It has a strong trust-oriented foundation: public records are gated by an independent verification policy, missing requirements stay unknown, changes are audited, and consequential catalogue writes have backup safeguards.

The critical product constraint is the actual opportunity supply. Current project documentation and database audits report **zero independently verified public scholarships**. The project also has **no active, validated relevance model** and no sufficient real human-judged relevance dataset. Therefore the highest-value investment is verified catalogue operations and a student-facing understanding of record provenance and freshness. Better verified coverage and freshness improve every downstream recommendation; model complexity cannot compensate for an empty or stale catalogue.

Recommended sequence: (1) measure and improve verified catalogue coverage and freshness; (2) polish and measure the existing eligibility, explanation, discovery and tracking journey; (3) add low-risk intelligence such as deadline prioritization, comparison and profile-gap guidance; (4) collect consented feedback and evaluate ranking only when real data supports it; (5) consider a retrieval-grounded assistant and broader opportunity graph after coverage, privacy, and operations are ready.

## 2. Existing project assessment

### Architecture and implementation

- **Frontend:** server-served HTML, CSS and vanilla JavaScript (`index.html`, `style.css`, `script.js`, `ui.js`, `page_nav.js`), with separate authentication, administrator review/management and model lab pages/scripts. The main app is a multi-view workspace, not a component-framework SPA. A scholarship detail template is server-rendered.
- **Backend:** Flask application factory and route blueprints in `scholarship_finder/`; SQLAlchemy models and services separate authentication, profiles, eligibility, ranking, catalogue policy, import, review, link policy and operations. `app.py` is the compatibility entry point and `wsgi.py` supports Gunicorn.
- **Database:** SQLite with Alembic migrations. Current architecture documentation explicitly limits supported deployment to one host/local persistent storage; PostgreSQL and multi-host operation are not supported. Models retain historical source/document/job data as well as active catalogue and user tables.
- **Catalogue schema:** normalized scholarship fields include award amount/currency, education level, course/year/state/category, marks/CGPA and scale, maximum income, opening/deadline dates, details/application URLs, field evidence and missing-information reasons. Records have statuses including demo, candidate, needs_review, verified, rejected and archived; active status and publication policy are separate concerns.
- **Student data:** User, Profile, Saved, Application, ReminderSetting and Notification models. Applications are a personal progress tracker, not the provider's application system. Notification generation and user-selected reminder offsets exist.
- **Identity/security:** Flask-Login, scrypt password hashing, random secret handling, CSRF protection, session rotation/revocation, login attempt throttling, role checks and profile ownership enforcement. Admin and student accounts are explicit roles.
- **Recommendation:** deterministic criteria evaluation classifies opportunities as eligible, ineligible or needs_verification. Known failures override unknowns. Ranking is separate from eligibility; optional relevance learning may only reorder already eligible records and has a deterministic fallback. The admin model overview reports content classifier, relevance ranker and legacy outcome predictor separately.
- **Administration:** manual create/edit/activate/deactivate, JSON/CSV import, duplicate checks, review queue, verification and official-link evidence, audit history, catalogue diagnostics, expiry management, ranking lab and model status. Public catalogue, facets, recommendations and counters use the publication policy.
- **Automated discovery:** retired from active product routes and runtime. The source/history schema and past reports remain, but no active scraper, source discovery dashboard, collector, parser or worker should be described as current functionality. Prior work documented disabled candidates and one licensed GOV.UK experiment, but current README/Task 24 state no active collection workflow; any revival needs a new policy and permission audit.
- **Documents/OCR:** retired from active product routes/runtime. Historical tables/migrations and reports remain for preservation; they are not a current document assistant.
- **Testing/operations:** extensive pytest, unittest and browser journey coverage, audit/smoke tools, health/readiness endpoints, migration validation and ruff configuration. Historical reports show broad disposable-database and Playwright validation; this roadmap did not rerun tests.

### Current implemented features

1. Student registration/login/logout and role-scoped sessions.
2. Private profile editing and persistence with explicit unknown/false values.
3. Public scholarship explorer with search, filters, facets, pagination and verified-only publication.
4. Scholarship detail pages and separately gated official details/application links.
5. Deterministic eligibility checks with known-match, missing/unverified and failure explanations.
6. Eligible, needs-verification and ineligible recommendation groups; ranking scores are not probabilities.
7. Profile-aware recommendation baseline and optional guarded relevance ranker with a deterministic fallback.
8. GPA/future-grade counterfactual advisor using explicit grading scales and exact credit arithmetic.
9. Save/unsave opportunities and private application status tracking.
10. In-app notifications and configurable deadline reminder offsets; optional deadline notification scheduler.
11. Admin scholarship management, bulk import, duplicate prevention and review queue.
12. Verification evidence, official-link review, catalogue audit trail and guarded expiry management.
13. Admin Models & Evaluation summary plus content/relevance lab workflows.
14. Account/session, CSRF, authorization, ownership, backup and operational safeguards.
15. Responsive layouts and browser journeys documented at multiple viewport widths.

### Weaknesses and limits established by project evidence

- **Verified catalogue supply is the blocker:** repository's current README/Task 24 and current project audit report zero public verified opportunities. An older report may show a different database snapshot; treat counts as time/database-specific and re-run `tools/audit.py` before operational decisions.
- **Freshness still requires human operations:** manual curation/import is active, but there is no active automated source monitoring. Deadline expiry can hide/mark records, but does not independently confirm that a provider changed terms or dates.
- **Ranking AI is not production-validated:** no active relevance artifact or sufficient qualified human judgments; the deterministic ranker is the production-safe baseline. Historical ML reports are superseded or describe separate legacy experiments and must not be treated as current performance.
- **Outcome prediction is not recommendation quality:** legacy outcome prediction lacks a demonstrated representative, valid scholarship-award outcome dataset in current evidence. A predicted probability of winning is not justified.
- **Email and provider application integration are absent/unconfigured:** current reminders are in-app; application tracking records student-entered state and does not submit or query provider applications.
- **Single-host SQLite limits scale/availability:** there is no supported PostgreSQL/multi-instance deployment or externally managed job queue in current architecture.
- **Limited evidence of real-world UX:** passing fixtures/browser checks establish software behavior, not catalogue usefulness, recommendation precision on live data, accessibility certification, or user outcomes.
- **Historical feature residue can confuse maintainers:** retained schemas and old reports describe removed source/OCR capabilities. Documentation and admin navigation need a current/retired marker and one authoritative feature inventory.

## 3. Product principles

1. Treat official provider evidence, review date and change history as first-class product data.
2. Separate **eligibility**, **application availability**, **ranking relevance** and **award likelihood**; do not collapse them into a single “AI match” number.
3. Present confirmed eligible, needs verification, and ineligible distinctly. A ranking model never resolves missing criteria.
4. Explain every recommendation with field-level evidence and plain language.
5. Minimize sensitive profile data; ask only for fields that unlock useful matching and let students skip optional data.
6. A student report or automated signal creates a review task, never an automatic public record or verification.
7. Keep official application actions external and clearly identify when an action takes the student to a provider.

## 4. Fifteen-plus differentiating opportunities

All ideas below are proposals, not current capabilities. “Now” means technically feasible with current architecture; it does not imply a useful result before verified catalogue coverage exists.

| # | Feature | Usefulness / student & admin value | Feasibility, data and limits |
|---|---|---|---|
| 1 | Eligibility Simulator | Student changes one profile fact and sees which matches change, with the exact criterion causing the change. Helps explain rules and profile sensitivity. | High feasibility using current deterministic engine; no ML/API. Store nothing by default. Must clearly label hypothetical profile values and never convert scales. |
| 2 | Scholarship Gap Analyzer | Shows why there are few confirmed matches: missing profile fields vs. unmet criteria vs. no relevant verified records. Admin sees coverage gaps. | High, derived from checks and catalogue facets. Requires explicit reason taxonomy. Cannot imply that changing a protected characteristic is advisable. |
| 3 | Application Readiness Checklist | Turns known required documents/steps into a checklist, highlights unknown requirements and next actions. | Medium; requires normalized, source-backed documents/application steps and user-owned checklist state. Avoid collection/storage of document scans in first release. |
| 4 | Deadline Intelligence Queue | Orders suitable awards by time remaining, application status and checklist progress, not just award size. | High; current dates, saved/application records and reminders suffice. Requires a freshness indicator and time-zone-consistent date logic. |
| 5 | Side-by-side Scholarship Comparison | Compare amount, duration, renewal, eligibility, documents, deadline, source and confidence. | High; current schema covers some but not all fields. New optional normalized renewal/duration/benefit fields need migration only when governance is ready. |
| 6 | Source Provenance Card | Shows official source, last independently checked date, field evidence, and separate details/apply destination. | High and foundational; current evidence fields/link policy exist. Student view should avoid exposing internal/private reviewer data. |
| 7 | “Report a change” student signal | Students flag closed link, changed deadline or suspicious request; admin sees prioritized triage with evidence. | Medium; add report table/status, abuse throttling and append-only resolution. Reports never self-verify or publish edits. |
| 8 | Profile Improvement Assistant | Says which optional profile fact would resolve which unknown criteria and how that changes results. | High with deterministic checks; must not pressure students to provide sensitive data. Show local/on-demand processing and deletion controls. |
| 9 | Opportunity Alert Digest | Personalized in-app or opt-in email alerts for newly verified matches and changed deadlines. | Medium; in-app notifications exist, email integration does not. Requires mail provider, consent, unsubscribe, deduplication and reliable record-change events. |
| 10 | Scholarship Portfolio / Funding Planner | Shows potential annual award value and application workload, with clear estimates and incompatible awards separated. | Medium; award amount completeness and renewability are missing. Never sum mutually exclusive or one-time awards as guaranteed funding. |
| 11 | Renewal Tracker | Tracks renewal window, continuation GPA/credit conditions and actions. | Medium; requires verified renewal criteria and year-specific scholarship instances. Do not infer continuation from initial award rules. |
| 12 | Verified Opportunity Timeline | Upcoming openings, closures, verification age and student tasks in one calendar view. | Medium; requires opening dates, time-zone rules and calendar UI. External calendar export can follow; no provider sync assumed. |
| 13 | Natural-language catalogue search | “Engineering scholarships in Karnataka closing next month” maps to existing structured filters and returns matched records. | Medium; start with deterministic query parsing and clarify ambiguity. LLM optional later. No result may be invented outside published catalogue. |
| 14 | Evidence-grounded Scholarship Assistant | Answers requirements/deadline/document questions with citations to reviewed fields and official source excerpts. | Medium-to-high complexity; requires source evidence retention, retrieval, refusal behavior, prompt-injection defenses and ongoing quality review. RAG does not establish truth beyond its records. |
| 15 | Multilingual plain-language explanations | Translate UI/explanations for Indian language users while preserving official wording and source language. | Medium; translate static UI first. Scholarship-specific translation requires human QA, source links and a visible machine-translation label. Avoid silently translating legal conditions. |
| 16 | Scholarship Knowledge Graph | Connect course, level, state/category, provider, institution, documents and opportunities; support related matches and admin coverage analysis. | Medium; relational queries first may be sufficient. Graph DB is not justified without measured query needs. Requires controlled vocabularies and provenance for every edge. |
| 17 | Data Quality & Freshness Score | Admin queue ranks records with missing fields, stale verification, broken official action, contradictions and duplicates. | High-to-medium; rules are feasible now, but freshness thresholds need policy. Score prioritizes human review; it cannot certify authenticity. |
| 18 | Duplicate/near-duplicate review assistant | Groups likely repeated awards across annual rounds and providers, preserving distinct years and variants. | Medium; normalized identity features and human resolution. False merges could erase legitimate schemes; never auto-delete/merge uncertain pairs. |
| 19 | Deadline change and link change detection | If lawful official feeds/manual reports indicate change, creates before/after diff and review task. | Future; depends on individual source permissions and source-specific contracts. No broad crawling or automatic publication. |
| 20 | Application effort estimator | Estimates checklist burden (documents, essays, references, external account) so students can prioritize. | Medium; needs structured step counts/effort labels and validation with students. Estimates are approximate and should be user-adjustable. |
| 21 | Scholarship scam/risk triage | Flags fee requests, non-official domains, sensitive-data requests and mismatched provider identity for review. | Medium; start with transparent rules and a report button. False positives/negatives are likely; never call a listing “safe” solely because it passed rules. |
| 22 | Student opportunity roadmap | Shows near-term actions: complete profile fields, prepare verified documents, revisit future openings, ask provider about unresolved rules. | Medium; combines existing advisor, profile, deadlines and checklist. Advice must not promise awards or recommend altering truthful profile details. |

## 5. AI/ML innovation plan (summary)

Prefer a staged intelligence stack: deterministic rules and explanation; optional NLP for query parsing/retrieval; feedback-informed ranking only after qualified judgments; anomaly detection for admin review. Full model definitions and gates are in [SCHOLARPATH_AI_ML_INNOVATION_PLAN.md](SCHOLARPATH_AI_ML_INNOVATION_PLAN.md).

Avoid near-term deep learning, generative award writing, award-success probability, OCR/document ingestion, and autonomous web crawling. These require data, permission, evaluation or safety maturity not evidenced by the current project.

## 6. UI/UX transformation (summary)

The existing interface already provides a responsive student workspace, navigation, explorer, profile, recommendations, advisor, saved/tracking views and admin tools. The next redesign should make **evidence and next action** more visible rather than replacing the working architecture: recommendation cards should show status, matched criteria, unresolved checks, last verified, deadline and official action; explorer filters should work well on mobile; empty states should explain whether the issue is profile completeness or catalogue coverage. Full screen-by-screen guidance is in [SCHOLARPATH_UI_UX_IMPROVEMENT_PLAN.md](SCHOLARPATH_UI_UX_IMPROVEMENT_PLAN.md).

## 7. Trust, privacy and security

Preserve current authentication, CSRF, role/owner scoping, audited catalogue edits, backup-before-write protections and verified-only public policy. Improve the product by exposing a simple record freshness/provenance panel, establishing a review-age policy, recording source evidence per critical field, adding user reporting with triage/audit, reviewing retention/deletion for profile and interaction data, and documenting breach/backup restore procedures. Keep sensitive profile fields optional and out of URLs/logs/model datasets. Apply least-privilege admin roles if the team grows. Add rate limits to public query/report surfaces and operational alerting before external launch. Do not promise a security certification from existing tests.

See architecture recommendations for deployment boundaries and the current SQLite single-host limitation.

## 8. Competitive analysis (current public product claims checked 26 Nov 2026)

This is a public-feature comparison, not an independent quality audit. Vendor claims are attributed and may change.

| Platform | Publicly documented strengths | Differentiation opportunity for ScholarPath |
|---|---|---|
| Buddy4Study | Describes education funding opportunity aggregation and application support; public materials describe search by categories/skills/education/state/country, student profile, application tracking and reminders. [About](https://www.buddy4study.com/about-us), [search/application guidance](https://www.buddy4study.com/article/applying-for-a-scholarship-through-buddy4study), [tracking guidance](https://www.buddy4study.com/article/mastering-scholarship-applications-on-buddy4study). | Build a transparent eligibility ledger with field-level official evidence and explicit unresolved criteria; focus on trust and a student-controlled workflow. Do not claim competitor records are untrustworthy. |
| National Scholarship Portal (NSP) | Official government service publishes scheme guidelines, eligibility discovery, OTR-based applications and tracking, renewal/application dates and payment/status links. [NSP Students](https://scholarships.gov.in/Students). | Complement official transaction portals: independent discovery, comparison and readiness across official sources, while directing students back to NSP/provider for application and payment. Avoid duplicating identity/payment handling. |
| Fastweb | Says a completed profile is used to match students against its scholarship database; describes researcher vetting and organizes new/top/current matches, favorites and applied statuses. [How Fastweb works](https://www.fastweb.com/about), [FAQ](https://www.fastweb.com/content/faq), [match dashboard](https://www.fastweb.com/college-scholarships/articles/fastweb-scholarship-search-update-made-easy-for-you.amp). | Borrow evolving profile, match feedback and new-match organization; focus on India-specific criteria, explainable rules, official record provenance and minimal data collection. |
| Scholarships.com | Documents personalized matching and profile-driven search, favorites/applied/won/hide organization, alerts, and a stated scholarship vetting process. [About](https://www.scholarships.com/about-us), [FAQ](https://www.scholarships.com/support/frequently-asked-questions), [vetting overview](https://www.scholarships.com/PDF/Educators_Vetting.pdf). | Borrow organization and user feedback patterns; make verification date, source evidence and unknown criteria visible. Avoid sponsored-placement incentives affecting eligibility ordering without clear disclosure. |

**Evidence limits:** competitor pages are first-party marketing/help pages, not independent validation of coverage, match precision or student outcomes. Detailed regional coverage, pricing, privacy practice, accessibility, fraud outcomes and exact current features require separate, methodical product research before stronger claims.

## 9. Prioritized roadmap

### Priority 1 — Essential improvements (0–2 months)

- Create a verified catalogue coverage/freshness operating process and dashboard.
- Publish provenance, last-checked date and link status on student-facing detail/recommendation views.
- Add report-a-correction flow to admin triage with abuse controls and audit trail.
- Improve empty states, verified-catalogue count, profile gap guidance and accessible mobile filter states.
- Instrument privacy-minimized funnel metrics: search→detail→save→tracked, no sensitive profile fields.
- Consolidate current/retired feature documentation and ensure stale OCR/collection claims are clearly marked.

### Priority 2 — High-value intelligence (2–5 months)

- Eligibility simulator and profile gap analyzer using the existing rules engine.
- Deadline-prioritized action list and richer saved/tracking checklist.
- Scholarship comparison and verified application-readiness checklist.
- Deterministic natural-language search pilot (parse into existing facets, ask clarifying questions).
- Consented, minimized interaction feedback and relevance-judgment collection with quality gates.

### Priority 3 — Advanced innovation (5–10 months)

- Retrieval-grounded scholarship assistant with source citations, refusal/unknown handling and red-team evaluation.
- Opt-in alerts/email after delivery/consent infrastructure exists.
- Multilingual explanation pilot with review and provenance labels.
- Renewal tracker and funding planner when award structure/compatibility data is complete.
- Data quality, duplicate and suspicious-listing triage views.

### Priority 4 — Future expansion (10+ months / evidence-dependent)

- Activate learning-to-rank only after the existing gates pass on representative fresh data.
- Licensed source change monitoring by individually approved provider contracts.
- Opportunity knowledge graph if relational exploration is demonstrably insufficient.
- Calibrated success estimates only if reliable, consented, representative application outcomes exist and selection bias can be addressed. Likely do not build.
- Multi-region database/service architecture only when availability/load requirements justify a reviewed migration.

Feature-level dependencies, data changes, effort, risk and metrics are in [SCHOLARPATH_FEATURE_PRIORITY_MATRIX.md](SCHOLARPATH_FEATURE_PRIORITY_MATRIX.md).

## 10. Development roadmap and effort

Planning estimates below are engineering person-weeks, not calendar promises. They assume one experienced full-stack engineer and review support; data operations and source-provider outreach can dominate elapsed time.

| Phase | Deliverables | Indicative effort |
|---|---|---:|
| 0. Baseline & governance | Re-audit current production DB; current feature inventory; catalogue verification SOP, freshness tiers, privacy/data retention decisions, KPI definitions | 2–4 person-weeks |
| 1. Trust & catalogue operations | Evidence/freshness card, correction intake/review, admin coverage/freshness queues, updated empty states, safe instrumentation | 4–8 person-weeks plus ongoing human curation |
| 2. Student workflow | Eligibility simulator, gap analyzer, comparison, task checklist, deadline prioritization; migrations only for genuinely missing normalized fields | 5–9 person-weeks |
| 3. Query & feedback | NL filter parser pilot, consent UX, feedback storage/deletion, relevance dataset governance and offline evaluation | 4–8 person-weeks; data sufficiency may take months |
| 4. Assistant & language pilot | Retrieval/evidence service, answer citations/refusal, threat evaluation, small multilingual UI cohort | 8–14 person-weeks plus ongoing evaluation |
| 5. Scale/integrations | Mail/calendar integration, licensed provider feeds, or DB migration, each separately scoped | 4–12+ person-weeks per integration; permission and operational dependencies vary |

Avoid concurrent implementation of multiple AI features until the phase 0 data baseline and outcome metrics exist.

## 11. Risks and limitations

- A verified-only policy can mean a sparse catalogue; coverage operations need staffing and provider cooperation.
- Source terms/licensing differ by provider. Public availability is not permission to scrape, reuse or monitor.
- Scholarship data changes each academic year. Deadlines and renewal conditions need dated evidence and re-review.
- Sensitive eligibility attributes can create discrimination/privacy concerns. Minimize, explain, and allow omission.
- Search/LLM hallucinations or stale retrieved text can mislead students; constrain assistants to published records and cite source fields.
- User feedback is biased by exposure, application effort, and award outcomes; clicks are not relevance labels and awards are not solely recommendation outcomes.
- Success prediction risks false certainty and selection bias; do not expose without calibration and meaningful uncertainty.
- Email alerts, multilingual support and document readiness add consent, translation, retention and support burden.
- SQLite single-host is a clear deployment ceiling; migrate only with backup, versioned migration, rollback rehearsal and data-retention verification.
- Competitive comparison reflects the pages cited and date checked; avoid unsupported performance/weakness claims.

## 12. Expected impact

The recommended sequence makes ScholarPath more useful by improving the trust and actionability of every opportunity before adding model complexity. Students should be able to understand what is known, what is unknown, why a match appears, what to do next and where official action occurs. Administrators should be able to prioritize stale/incomplete records and resolve user-reported changes with an audit trail. Long-term defensibility comes from a high-quality, evidence-backed, India-aware catalogue and careful explanations—not from a chatbot or model count.

## 13. Evidence and source index

Project evidence consulted: `AGENTS.md`, `README.md`, `docs/architecture.md`, `TASK24_CLEANUP_REPORT.md`, `SCHOLARSHIP_VERIFICATION_AUDIT.md`, `docs/task25-recommendation-model-audit.md`, `docs/task13-ui.md`, `scholarship_finder/models.py`, route modules, eligibility/ranking/relevance modules, and frontend entry files. Historical reports were treated as historical where explicitly superseded.

Research links appear in the competitive analysis above. Product claims were checked on 26 November 2026.
