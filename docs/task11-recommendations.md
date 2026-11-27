# Task 11 — eligibility-first personalized recommendation ranking

Completed 25 October 2026 in the existing Flask project. The recommendation engine now has a functional explainable deterministic baseline and a separate, fail-closed relevance-model training/activation path. It does not use the legacy student-outcome classifier as a validated relevance ranker.

## Actual data, metrics and model availability

Read-only inspection found 20 original records (3 demo, 16 rejected, 1 needs_review), zero independently verified public opportunities, zero authenticated student accounts and one unclaimed legacy profile. There were **zero real human-reviewed relevance pairs**, no relevance-ranking artifacts and no legacy outcome model file. The unclaimed profile was not used, assigned or relabelled. No website was fetched and no real profile was invented.

| Production evaluation item | Actual result |
| --- | --- |
| Real consented relevance pairs | **0** |
| Reviewed profile groups / queries | **0 / 0** |
| Real relevance grades 0, 1, 2, 3 | **0, 0, 0, 0** |
| Deterministic baseline NDCG@5 / Precision@5 | **Unavailable: no labelled evaluation data** |
| ML NDCG@5 / Precision@5 / held-out coverage | **Unavailable: no labelled evaluation data** |
| Training gate | **insufficient_data; no fitting attempted** |
| ML artifact / artifact digest | **None** |
| Ranking in use | **Deterministic baseline** |

The suggested ≥0.80 NDCG@5 and Precision@5 acceptance gate has **not** been established on real data. There are no fabricated performance figures. An empty public result remains correct until genuine scholarships are independently verified.

Actual inventory and explanation report: [task11-ranking-report.json](../reports/task11-ranking-report.json). The report explicitly separates real dataset/model statistics from fictional software examples. Actual gate result: [task11-training-gate.json](../reports/task11-training-gate.json). These ignored reports contain no invented real labels or training outcomes.

## API and eligibility separation

`POST /api/recommend` retains authenticated profile submission, CSRF protection and the established `recommendations` response field. It evaluates the independently verified public catalogue with Task 8's unchanged deterministic engine **before ranking** and returns:

- `eligible_opportunities`: every represented mandatory requirement passed.
- `recommendations`: compatibility alias of `eligible_opportunities`.
- `needs_verification`: no known mandatory failure, but at least one unresolved requirement.
- `ineligible`: known mandatory failures, including their actual explanations. Failed requirements take precedence over missing information.

Each opportunity includes `eligibility_status`, full `eligibility` / `criteria_comparison`, deadline status and, where appropriate, a separate `ranking` object. Ineligible items have `method: not_ranked` and failed-rule reasons. Unknown requirements are never labelled confirmed. Structurally incomplete but independently verified public items are still evaluated conservatively rather than silently dropping an opportunity solely because it lacks an application URL.

`model.available` in this recommendation response refers specifically to the guarded relevance ranker. The compatibility `prediction` field explicitly states that official eligibility comes from deterministic rules and that the legacy outcome predictor is not used for relevance ranking. Existing legacy `/api/model/train` and `/api/model/metrics` interfaces remain separate and unchanged; their outcome metrics do not activate this relevance ranker.

`GET /api/recommendations/needy` retains its requirement for a known passing published income ceiling and uses the same three groups/ranker within that specialized catalogue subset. It does not recommend a scholarship merely because income passes when another requirement fails.

Every role uses the existing independent-verification publication predicate. Demo/unpublished/rejected catalogue records cannot enter any of these student-facing groups. Profile ownership comes only from the authenticated session; client-provided IDs do not authorize access. Recommendations still save only that authenticated account's submitted profile.

## Explainable deterministic score

Points are preference/suitability scores, **not eligibility probabilities**. Unknown or failed criteria receive no passed-condition points. All academic AND branches must pass before academic points are given. Explicit source-backed universal conditions remain valid passes; missing restrictions do not become universal.

| Factor | Balanced | Deadline priority | Amount priority |
| --- | ---: | ---: | ---: |
| Published course match | 20 | 15 | 15 |
| Published education-level match | 10 | 5 | 5 |
| Academic requirements passed | 15 | 10 | 10 |
| Income condition passed | 10 | 5 | 5 |
| State/domicile condition passed | 5 | 5 | 5 |
| Category condition passed | 5 | 5 | 5 |
| Exact preferred provider | 10 | 10 | 10 |
| Exact preferred scholarship type | 5 | 5 | 5 |
| Published comparable INR amount | 10 | 5 | 35 |
| Confirmed-open deadline urgency | 10 | 35 | 5 |
| Maximum points | **100** | **100** | **100** |

Amount factor is `min(published_amount_value / 100000, 1)` only when a valid nonnegative numeric amount and explicit INR currency are published. Other currencies, unknown/invalid amounts and raw descriptive strings receive no amount advantage. No exchange rate, annualization, one-time equivalence or undocumented award amount is invented. This compares published numeric amounts as listed and can be an imperfect suitability signal when payment periods differ; students can select balanced/deadline priority.

Urgency is `1 / (1 + days_until_deadline / 30)` only for a valid dated deadline with a confirmed-open application period. Missing/ambiguous dates get zero urgency points and their unresolved eligibility remains visible. Closed/not-yet-open mandatory periods are ineligible. Ties use normalized name then textual record ID; ranking is reproducible for the same profile, catalogue, model state and explicit evaluation date. Deadline-dependent scores can appropriately change on a later date.

Manual profile entry adds optional `recommendation_preferences`:

```json
{
  "priority": "deadline",
  "providers": ["Exact provider name"],
  "scholarship_types": ["Exact published type"]
}
```

These are example preference strings, not real provider claims. Priority supports `balanced`, `deadline`, `amount`; provider/type lists allow at most 10 nonempty exact normalized values. Eligibility aliases remain solely in the Task 8 engine; ranking preferences do not relax restrictions. The frontend accepts semicolon-separated provider/type preferences and preserves them on reload.

## Sample explanations — fictional software checks only

The standalone report's explicitly synthetic cases demonstrate behavior without supplying real training labels:

- Complete known requirements: “Published course requirement matched”, “Published academic requirements satisfied”, “Published income eligibility condition passed”, and “Confirmed-open deadline in 7 day(s)”. Separate point components show why the order was chosen.
- Missing marks threshold: `needs_verification`, with “Academic threshold is not published; it cannot be assumed unrestricted.” No academic pass points or confirmed-match description.
- Student 80%, requirement 85%: `ineligible`, with “80.0 ≥ 85.0: requirement failed.” It receives no recommendation ranking, even if its award/preference features would otherwise be attractive.

The browser's independent disposable example used an 80% student against a 90% requirement and correctly showed a separate ineligible card. Screenshots: [eligible ranking factors](../reports/task11-eligible-ranking.png), [ineligible group/reason](../reports/task11-ineligible-reason.png). These screenshots demonstrate software behavior, not real scholarship eligibility or model quality.

## Human relevance judgement workflow

Administrators can open `/admin/ranking-lab` from the review queue. Students/anonymous users cannot read the lab or dataset, train or activate models; mutations require real CSRF tokens.

For a legitimate reviewed study, record a minimized consented student profile snapshot, a stable pseudonymous `profile_group`, a review-session `query_id`, a currently public verified scholarship ID, a grade and human rationale. Explicitly confirm real data, human review and consent/training use permission. Names, institutions, emails and account IDs are refused in snapshots. No private profile is automatically copied, no user browsing/action is automatically labelled, and no legacy outcome is converted into relevance.

Grades mean **0 irrelevant to preferences, 1 weak relevance, 2 relevant, 3 strongly relevant**. Eligibility is independently checked first; unresolved/ineligible items cannot supply eligible-ranking labels. Judge at least five distinct eligible awards for each query. Unjudged awards are not presumed irrelevant. A query must keep the same profile/group/date; repeated profile snapshots (including changed preferences with the same core profile) must retain the same group. Reusing a person across changed snapshots also requires the same stable group; no identifier-free system can automatically identify every such duplicate.

Judgements are privately stored as append-only events with reviewer, consent note, rationale, source/scholarship snapshot and evaluation date. Deliberate relabelling requires the current version hash and preserves previous events. Before appending to an existing journal, the old journal is copied and byte-verified. Dataset changes invalidate activation immediately. Synthetic rows have separate `synthetic_test` origin in tests and cannot satisfy the production `real_human_reviewed` gate.

These minimized snapshots can still be sensitive data; consent and private storage are required. The workflow records an administrator's explicit consent review; it does not independently prove that consent was obtained. Do not put identity details in tokens or notes.

## Sufficiency, training, grouped benchmark and activation

Fixed policy `relevance-ranking-v1` requires at least:

- 200 real consented human-reviewed relevance pairs and 40 profile groups.
- 40 queries with at least five distinct judged eligible awards and both relevant (2–3) and low/non-relevant (0–1) judgements.
- 50 relevant and 50 low/non-relevant pairs, three courses, three states and ten scholarships.

If insufficient, the ranker remains fully functional and no fit/model artifact is created. When sufficient, a fixed seed-42 GroupShuffleSplit assigns 25% of **profile groups** to the test set; all queries/updated snapshots for that group stay together. The split is fixed before fitting. Features are the ten visible normalized deterministic factors plus baseline points divided by 100; profile/source IDs, names and human grades are not input features. A standardized pointwise Ridge relevance regressor (`alpha=10`, `lsqr`, tolerance `1e-6`) is fitted on training groups only. It learns relevance scores rather than official eligibility probabilities. Parameters, feature schema, versions, dataset hash and train/test row IDs are retained with actual evaluation.

The benchmark evaluates **human-judged eligible candidate pools**, using the same fixed snapshot date and deterministic tie breaks for model and baseline:

- NDCG@5 uses graded gain `2^grade - 1` and `log2(rank + 1)` discount.
- Precision@5 counts grades 2–3 in the top five, divided by five. Queries with fewer than five judgements cannot support this benchmark.
- Query coverage is evaluated queries / held-out queries.
- Catalogue coverage is distinct top-five awards / distinct judged held-out candidate awards. This is benchmark coverage, not a claim about the entire live catalogue.

Activation requires **NDCG@5 ≥0.80 and Precision@5 ≥0.80**, with **≥0.01 absolute improvement over the fixed baseline on each**. It additionally requires at least ten held-out profile groups, ten evaluated queries, three held-out courses/states, ten held-out scholarships, complete query coverage and catalogue coverage no worse than baseline. Finite metric values, matching policy/features and current dataset/artifact hashes are required. A passing fit still needs explicit administrator activation. Failed/poor evaluations retain their real report, but no newly activatable artifact. Do not tune against this holdout; future tuning requires independent evaluation data/protocol.

Coverage/diversity gates are explicit initial requirements, not a guarantee of representativeness or confidence intervals. Real labels must still be reviewed for sampling bias, repeated people, temporal/catalogue drift and subjective quality. A consented real benchmark does not yet exist, so none of these evaluation claims have been made for production.

At inference, only the already eligible bucket reaches the ML ranker. Unknown candidates retain deterministic ordering; failed candidates remain unranked. Missing/corrupt/private-permission failures, version mismatches, invalid predictions, stale labels or failed activation gates all retain the deterministic baseline. The loaded model is only a private server-generated hash-checked artifact; no pickle/joblib upload endpoint exists.

## Validation and operation

**397 pytest tests passed**, including **25 new relevance-ranking tests**; a separate legacy run passed **30 tests**. Ruff, JavaScript syntax and diff checks passed. The existing synthetic content-classifier fitting test emits one non-failing installed optimizer deprecation warning. No remaining test failure was observed.

New tests cover known-failure precedence over unknowns, all three groups, eligibility-before-ML boundaries, reproducible tie ordering, exact preferences, component arithmetic, priority changes, unknown amounts/currencies/deadlines, unavailable/poor/corrupt models, activation thresholds and baseline improvement, group separation, consent/minimization, immutable label history, student/admin/CSRF controls, API/UI assets, private preference ownership and actual fit mechanics.

The metric-arithmetic and fitting-mechanics tests use isolated, explicitly synthetic software data. The fitting test explicitly mocks real-data gates to exercise the code; its results/artifacts are temporary and **never** count as production metrics or examples. Flask tests initialize the disposable test application before configuration and explicitly refuse the user's DB path. The initial new API fixture title triggered the existing demo/fixture publication blocker; the fixture was corrected, and the blocker and all old tests were preserved.

Commands from `/Users/pradeep/Documents/Scholarship`:

```sh
.venv/bin/python -m pytest -q test_relevance_ranking.py
.venv/bin/python -m pytest -q
.venv/bin/python -m unittest tests.py
.venv/bin/python -m ruff check .
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check script.js
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check ranking_lab.js
.venv/bin/python tools/ranking_report.py
git diff --check
```

`tools/ranking_report.py` is read-only, performs no network activity and never imports `app.py`. The actual empty-data training gate was exercised through `relevance_learning.train('local-project-owner')`; it stopped before fitting. Browser validation used `tools/browser_fixture_task11.py` on a new temporary database with random throwaway credentials, real auth/CSRF, the actual profile form and no scheduler; the temporary server was stopped afterward.

## Backup, storage and rollback

Verified pre-task online backup:

`/Users/pradeep/Documents/Scholarship/private_backups/task11/database/20261025T084801Z-f0f7b719/scholarships.sqlite3`

No schema change or migration was required: student preferences use existing profile JSON; relevance labels/models are private files. The SQLite version remains `0008_documents`. Final preservation verification compares every table and row to the backup, with integrity/foreign-key checks; no original record is removed or modified.

The exact backup digest and per-table comparison are retained in [task11-preservation.json](../reports/task11-preservation.json). The main application was restarted with this implementation at `http://127.0.0.1:5000` after validation.

Private relevance files default to `private_data/relevance_ranker/` beside the database, or `RELEVANCE_RANKER_DIR`. Directory mode is 0700; journals, reports, locks, backups and artifacts use 0600. These are ignored by Git and never shared as benchmark assets. Actual production storage contains only the insufficient-data report/disabled state and **no labelled examples or model artifacts**.

To disable learned ranking, use **Disable ML ranking** in the lab; deterministic ranking continues. Code rollback needs a fresh verified DB backup and private relevance-directory copy, then the prior application code. Existing extra profile JSON preferences can remain. No schema downgrade or blind database restore is necessary. Do not overwrite later user edits or real labels with the pre-task backup.

Changed files: `scholarship_finder/ranking.py`, `relevance_learning.py`, `routes/recommendations.py`, `routes/ranking_lab.py`, routes `__init__.py`, `access.py`, `eligibility.py`; `index.html`, `script.js`, `style.css`, `admin_review.html`, `ranking_lab.html`, `ranking_lab.js`; `test_relevance_ranking.py`, `tools/ranking_report.py`, `tools/browser_fixture_task11.py`; `.env.example`, `AGENTS.md`, README and this report. Existing ML dependencies are reused. Legacy training/model endpoints and existing tests remain intact.
