# ScholarPath AI/ML Innovation Plan

**Prepared:** 26 November 2026. This is a proposal based on the current code and project audit; no model training or source change was performed.

## Current AI/ML position

- **Eligibility:** active deterministic rule engine; returns `eligible`, `ineligible`, or `needs_verification`. Unknown criteria do not imply eligibility; known failures override unknowns.
- **Ranking:** transparent baseline ranks within eligibility groups. The optional relevance ranker is structured-feature `StandardScaler + Ridge`, guarded by real consented human judgments and profile-grouped evaluation. Current audit documents insufficient qualified data and no active validated model.
- **Content classifier / legacy outcome predictor:** status is surfaced to admins, but current evidence does not establish a useful active model for student recommendations. Historical ML metrics are not current product performance.
- **No semantic assistant:** no production LLM, embedding retrieval or natural-language assistant is established in current code. OCR/document extraction was retired from active routes/runtime.

## Recommended model portfolio

| Capability | Problem and why ScholarPath needs it | Data/features | Training/evaluation | Benefit and complexity |
|---|---|---|---|---|
| Deterministic eligibility + explanations (keep and improve) | Correctly separates confirmed matches from unknowns; this is the highest-risk user decision and should remain rule-based. | Reviewed scholarship criteria, normalized fields, profile fields explicitly supplied by student, per-field evidence. | Rule test matrix, boundary tests, expert-reviewed cases, unknown/failure behavior, error audit. No learned training. | High trust value, low-to-medium effort; already implemented. Improve source evidence and rule coverage. |
| Content-based structured relevance ranker (existing candidate) | Orders already eligible results by fit and user priorities without changing eligibility. | Existing transparent features: academic level/course/state/category, award/deadline, profile preferences; only actual eligible pairs and consented relevance judgments. | Use existing grouped profile holdout, compare with fixed baseline on NDCG@5, Precision@5 and coverage; retain the existing sufficiency/activation gates. Monitor feature and label drift. | Medium value once catalogue and labels are substantial; low infrastructure complexity, high data-collection dependency. Do not activate until actual gate passes. |
| Preference learning (later, simple contextual ranking) | Learns whether a student values deadline, award size, provider, geography or effort. | Explicit “useful/not useful” reasons, saves, dismissals and optional preferences; distinguish explicit feedback from implicit clicks. Minimize profile snapshot. | Offline time-based/profile-group holdout, per-group fairness/coverage, ablation, opt-out/delete tests. Clicks alone are not ground truth. | Moderate value; medium complexity. Add only after privacy/consent and enough exposure data. |
| Search query parsing (rules first; optional small NLP) | Converts plain-language filters to Explorer facets. | User query and structured catalogue facets. Avoid retaining raw query unless needed and disclosed. | Human-authored intent/query set; slot accuracy, clarification rate, empty-result accuracy, false constraints. | High utility, low-medium complexity with deterministic parser; no model needed initially. |
| Retrieval-grounded assistant (LLM optional) | Explains record requirements and procedural steps in ordinary language. Current UI already has details, but complexity of criteria can be a barrier. | Only published verified records, field evidence, official text snippets with reuse rights, freshness metadata; retrieval rank and answer-source links. | Citation correctness, unsupported-claim rate, refusal accuracy on absent data, adversarial prompt tests, multilingual tests, latency/cost. Human evaluation before release. | High potential; high complexity. LLM must not introduce scholarship facts or substitute for provider decisions. Use a small, bounded retrieval set and provider-specific source citation. |
| Data-quality anomaly triage (rules/statistics first) | Finds missing values, contradictory dates, duplicate candidates, stale verification or suspicious destination changes for admins. | Structured records, field evidence, audit history, source domain/link checks; only authorized evidence. | Precision/recall against human-reviewed issues; monitor false alerts and missed high-risk cases. Keep triage recommendation-only. | High admin value; medium complexity; begin with deterministic checks, not a learned fraud classifier. |
| Scholarship success probability (do not build now) | Would estimate chance of receiving award, but risks misleading students and could encode provider selection bias. | Large, representative, consented applications and outcome data, including non-award outcomes and provider/round context; not merely profile and clicks. | Calibration, subgroup calibration, temporal validation, selection-bias analysis, confidence intervals and prospective monitoring. | Very high data/ethical complexity; current project evidence is insufficient. Avoid displaying a probability absent exceptional data and governance. |

## Dataset and governance requirements

1. Keep eligibility facts separate from relevance labels, application events and eventual award outcomes.
2. A student click/save is not a confirmed relevance label. Collect explicit “helpful / not for me” feedback with reasons and consent.
3. Use stable pseudonymous groups for leakage-safe train/validation/test partitioning; keep source/profile lineage and dataset version.
4. Do not use synthetic personas or generated labels as evidence of real performance.
5. Minimize attributes; consider excluding sensitive characteristics from ranking features even when they are needed for deterministic eligibility. Give students direct control and clear deletion pathways.
6. Evaluate each major student subgroup for coverage and error; relevance performance must not conceal eligibility errors.
7. Keep a deterministic fallback. Every model version, evaluation, activation and rollback must be auditable; new data invalidates stale evaluation.
8. Store model artifacts/data outside Git and protect access. Do not send profiles or private scholarship data to an external LLM API without a separate privacy and cost review.

## Evaluation dashboard recommendations

Show dataset date/version and qualified rows; source/profile group split; baseline and model metrics; coverage; confidence intervals where statistically supportable; subgroup results; feature drift; model status; last evaluation; current fallback; and reason the activation gate passed/failed. Do not show a single accuracy score as product quality. Add live outcome metrics only in aggregate and with privacy thresholds.

## Suggested sequence

1. Maintain and expand deterministic rule tests and field-level provenance.
2. Instrument catalogue freshness and student funnel with minimized data.
3. Pilot query-to-filter parsing without generative answers.
4. Collect explicit consented relevance feedback, then run the existing ranker gate.
5. Add retrieval-grounded assistant only after verified records include enough source-backed content and a human evaluation set exists.
6. Reconsider more complex ranking or multilingual generation only where measured user evidence supports it.

## What not to add yet

- Deep neural ranking, fine-tuning or embeddings without a real benchmark that demonstrates gains over the baseline.
- An LLM that answers from general web knowledge or may create scholarship details, deadlines, URLs or criteria.
- “AI eligibility percentage” that treats unknowns as partial certainty.
- Winning-probability or scholarship-success prediction using clicks, synthetic records, or selected winners only.
- Automated scholarship publication based on classifier confidence, successful fetch, or URL availability.
- OCR/document upload until data minimization, local processing, retention, consent and real-world accuracy requirements are re-approved.

## Metrics that matter

- Eligibility: false-confirmed-eligible rate on expert-reviewed examples; unresolved criterion rate; rule coverage.
- Discovery: eligible-result precision/coverage, verified catalogue coverage and freshness, zero-result recovery.
- Ranking: NDCG@5, Precision@5, group coverage, baseline delta and subgroup performance.
- Assistant: citation support rate, unsupported factual claim rate, correct “unknown”/provider-referral rate, user task completion.
- Operations: time to review stale/report items, false alert rate, correction lead time, broken-link resolution time.

No current real model metrics are asserted in this plan.
