# ScholarPath Feature Priority Matrix

**Prepared:** 26 November 2026. Effort is an indicative engineering estimate. External source permissions, human curation and user research can extend calendar duration. Database/API changes are proposals, not implemented changes.

## Priority 1 — Essential improvements

| Feature | Student benefit / admin benefit | Implementation, data/API/AI | Complexity / effort | Dependencies and risks | Success metrics |
|---|---|---|---|---|---|
| Verified catalogue coverage & freshness operations | Students see current opportunities; admins focus review effort. | Admin metrics/queues from existing record status, evidence, deadline and `last_verified`; define review-age policies. No AI/API required. | Medium / 3–5 weeks plus ongoing curation | Requires independently reviewed records and a human SOP. Risk: misleading aggregate if definitions unclear. | Public verified active count, % within review age, missing critical-field rate, time-to-review. |
| Student provenance/freshness card | Understand source, review date and confidence of facts. | Use existing field evidence/missing information/official-link policy; UI/API projection may need safe public provenance fields. No ML. | Low-medium / 2–3 weeks | Exclude private audit notes; evidence reuse rights. | % detail views with provenance; user comprehension; correction rate. |
| Report a correction/suspicious listing | Flag outdated/broken/suspicious content. Admin gets triage. | New `catalogue_reports` table or equivalent, status/audit, rate limit, report API/UI. No automatic publication. | Medium / 3–5 weeks | Admin review capacity, privacy, abuse handling. | Median triage time; confirmed correction rate; false report rate. |
| Better empty and profile-gap states | Know whether to update profile or wait for catalogue growth. Admin sees weak coverage areas. | Derive from current deterministic checks and published facets. No schema/ML likely. | Low / 1–2 weeks | Must not expose unpublished records or imply profile blame. | Zero-result next-action rate; profile completion for needed fields; reduced search abandonment. |
| Privacy-minimized funnel measurement | Students get a smoother journey; admin learns where discovery breaks. | Aggregate event model or privacy-safe analytics service; do not include sensitive profile values/raw text. | Medium / 2–4 weeks | Consent/retention policy and deletion support. | Event coverage, retention compliance, funnel conversion; no sensitive fields in logs. |
| Documentation and feature-state cleanup | Current behavior is understandable. Admin/developers avoid relying on retired workflows. | Update authoritative inventory and mark OCR/collection reports historical. No database/AI/API. | Low / 1 week | Reconcile current code and production audit. | No stale active-feature claims; onboarding time. |

## Priority 2 — High-value intelligence

| Feature | Student benefit / admin benefit | Implementation, data/API/AI | Complexity / effort | Dependencies and risks | Success metrics |
|---|---|---|---|---|---|
| Eligibility Simulator | See how one changed fact affects results; fewer misunderstood rules. | Read-only endpoint reuses eligibility engine. No persistence by default. | Low-medium / 2–3 weeks | Clear hypothetical label; never change saved profile accidentally. | Correctness against rule tests; task completion; misunderstanding rate. |
| Scholarship Gap Analyzer / profile guidance | Learn which missing profile fact resolves an unknown; admin sees criteria coverage gaps. | Extend existing rule explanations and aggregate missing fields. No ML; optional schema only for reason taxonomy. | Medium / 3–4 weeks | Sensitive data should remain optional; don't advise misrepresentation. | Reduction in unresolved checks for volunteered fields; user trust survey. |
| Deadline-prioritized action list | Apply effort to eligible, soon-closing items first. Admin sees expiring records to review. | Derived from deadline, verified date, status, saved/application state. Existing models largely sufficient. | Low-medium / 2–3 weeks | Stale deadlines can harm users; suppress action if status/evidence is stale. | On-time application self-report; reminder usefulness; stale deadline incidents. |
| Scholarship comparison | Compare award, dates, requirements, documents and source evidence. | UI plus potentially normalized award duration/renewal/benefit fields and migration when justified. No ML. | Medium / 3–5 weeks | Incomplete field comparisons may look falsely complete. | Comparison usage; decision usefulness survey; correction rate. |
| Application readiness checklist | Know missing documents and procedural steps. Admin can see commonly missing content. | Add structured `application_steps`/document data and user checklist table/API. No ML. | Medium / 4–6 weeks | Provider instructions vary; do not store documents initially. | Checklist completion; application status progression; missing-instructions reports. |
| Deterministic natural-language filter parser | Find records with familiar queries. Admin receives query failure patterns. | Parse safe slots to existing filters; clarify ambiguity and show generated filters. No external API in pilot. | Medium / 3–5 weeks | Ambiguous queries, unsupported geography/language; no fabricated results. | Slot accuracy; false-filter rate; query completion; zero-result rate. |
| Consent-based relevance feedback | Better preference ordering; admin/researcher obtains usable evaluation data. | Add minimal feedback and consent/deletion records; existing Ranking Lab supports judgments. Human feedback is not training-ready automatically. | Medium / 4–6 weeks plus collection | Selection bias, privacy, low volume; consent must be explicit. | Qualified human-reviewed pairs/groups; feedback response; opt-out/deletion success. |

## Priority 3 — Advanced innovation

| Feature | Student benefit / admin benefit | Implementation, data/API/AI | Complexity / effort | Dependencies and risks | Success metrics |
|---|---|---|---|---|---|
| Evidence-grounded scholarship assistant | Ask questions in natural language and get cited explanations. Admin finds unclear source records. | Retrieval service over verified records/evidence; LLM optional, source citations, strict unknown/refusal rules, eval harness. | High / 8–14 weeks | Source reuse rights, cost/privacy review, prompt injection, evaluation set. Hallucination can mislead. | Citation support rate, unsupported fact rate, correct refusal rate, task completion. |
| Multilingual interface/explanations | Use product in preferred language. Admin learns translation gaps. | Localize static UI first; reviewed scholarship explanations and source-language disclosure; optional translation vendor/API. | Medium-high / 6–10 weeks | Human translation review, sensitive eligibility nuance, ongoing maintenance. | Language-task completion, correction rate, comprehension. |
| Opportunity alerts/email | Notice new matching verified awards and changes. Admin can communicate changes. | Notification preferences, mail provider integration, outbox/retry, unsubscribe and event deduplication. Existing in-app notifications can be extended. | Medium / 4–7 weeks | SMTP/vendor, consent, deliverability and costs. | Delivery/bounce/unsubscribe, alert open/action, duplicate rate. |
| Renewal tracker | Plan continuation conditions and dates. Admin maintains accurate next-year terms. | New renewal rules/period records, profile checklist, reminders and audit. No ML. | Medium-high / 5–8 weeks | Annual provider evidence, not inferring renewal from initial eligibility. | Renewal task completion, continuation errors, freshness. |
| Funding planner / compatibility-aware totals | Estimate possible annual aid while avoiding incompatible award sums. Admin spots data gaps. | Normalize amount basis (one-time/annual), duration, stackability and restrictions; calculation service. | High / 6–10 weeks | Provider confirmations and complete amounts. Risk: estimates mistaken for guaranteed aid. | Estimate comprehension, confirmed vs estimated proportion, corrections. |
| Data quality/duplicate/risk triage | Avoid bad or repeated listings. Admin gets ranked review queue. | Deterministic anomaly rules first; possible classifier only from human-reviewed labels. Use audit/official links. | Medium / 4–7 weeks | False positives, source permissions, human resolution. Never auto-publish/remove. | Precision of high-priority flags, review time, missed incident rate. |

## Priority 4 — Future expansion

| Feature | Student benefit / admin benefit | Implementation, data/API/AI | Complexity / effort | Dependencies and risks | Success metrics |
|---|---|---|---|---|---|
| Activate learning-to-rank | More relevant ordering; admin gains measured ranking insight. | Existing structured Ridge candidate, real consented judged data, grouped held-out evaluation and existing activation gate. | Medium / 3–6 weeks after data gate | Current data insufficient; model must only order already eligible results. | NDCG@5/Precision@5 baseline delta, subgroup coverage, drift. |
| Licensed source monitoring/change detection | Faster discovery of changes; admin sees proposed diff. | Individual source agreements, reviewed adapters, durable jobs, snapshots/diffs and human approval. No broad crawler. | High / 8–16+ weeks per source family | Written permission, source-specific parser, operational worker, legal review. | Authorized coverage, change detection precision, review SLA, zero unapproved fetches. |
| Scholarship knowledge graph | Discover related awards and admin coverage holes. | Start with relational joins/taxonomy; only adopt graph store after query evidence. Provenance per relationship. | High / 8–14 weeks | Controlled vocabularies, scale evidence, migration/ops cost. | Useful traversal tasks, query latency, edge provenance coverage. |
| Award-success probability | Could help prioritization, but high risk of false certainty. | Not recommended absent representative consented application/outcome data, calibration and bias review. | Very high / 12+ weeks plus data collection | Current evidence insufficient; selective outcome labels and provider bias. | Calibration and subgroup reliability, only after governance review. |
| Multi-host/PostgreSQL platform | Reliability/scaling if real demand requires it. | Port SQLite-specific backup/audit semantics; migration, concurrency, monitoring and restore plans. | High / 8–16 weeks | Current explicit single-host limit; avoid premature migration. | Availability, restore success, concurrency, integrity. |

## Cross-cutting dependencies and sequencing

1. Re-run the read-only catalogue audit against the target database and reconcile its date/count with historical reports.
2. Establish verified coverage, freshness, source permissions, and human review capacity before advanced discovery.
3. Design migrations with verified backup, versioned upgrade/downgrade behavior, disposable-copy validation and preservation checks as required by `AGENTS.md`.
4. Add accessibility, privacy, role/ownership, CSRF, no-auto-publication and deterministic fallback cases to acceptance criteria.
5. Define success metrics before implementation; report real data separately from fixtures and synthetic mechanics.

## Portfolio-level measures

- Verified active opportunities by region, education level and category; age of latest independent check.
- Critical-field completeness and stale/missing/broken official-action rates.
- Recommendation eligible/unknown separation and unresolved requirement rate.
- Student search→detail→save→application-tracking funnel (aggregate and consented).
- Admin review throughput and time to resolve reports.
- Ranking/assistant quality only on representative reviewed human evaluation sets.

Estimates are sequencing inputs, not commitments. The detailed roadmap groups P1–P4 and explains risks in the main enhancement report.
