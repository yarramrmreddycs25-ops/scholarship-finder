# ScholarPath recommendations and model audit

Audit date: 2026-10-28

## Existing system

- The application is Flask with SQLAlchemy and a migrated SQLite catalogue. `scholarship_finder/routes/recommendations.py` handles authenticated `GET`/`POST /api/recommend`; `catalogue_items()` uses the shared public publication predicate for every role.
- `scholarship_finder/eligibility_rules.py` deterministically returns `eligible`, `ineligible`, or `needs_verification`. Missing scholarship criteria do not establish an unrestricted rule; they produce an unknown check. Known failures override unknowns.
- `scholarship_finder/ranking.py` ranks eligible and needs-verification groups separately. The legacy outcome predictor is not used for relevance.
- `script.js` renders the recommendation page; the API returns `eligible_opportunities`, `needs_verification`, and diagnostic `ineligible` results. The compatibility `recommendations` key remains an alias for eligible matches.
- The optional relevance ranker in `scholarship_finder/relevance_learning.py` is `StandardScaler + Ridge` over transparent structured ranking features. It accepts only currently eligible, real, consented, human-judged opportunities; it cannot rank unknown/ineligible results or change eligibility.

## Root causes and current evidence

1. A caller that reads only `recommendations` sees confirmed eligible results, not potential matches. Potential results are in the separate `needs_verification` array. The page now renders both groups and keeps ineligible diagnostics out of recommendation cards.
2. A closed or not-yet-open application period was treated as an eligibility failure. Application availability is separate from student eligibility, so this could remove an otherwise plausible scholarship. It now remains `needs_verification` with a distinct `period_status` of `closed` or `not_yet_open`; confirmed open dates remain informational/ranking evidence.
3. The course normalizer did not cover common CSE/AIML variants. It now canonicalizes the requested aliases for comparison without rewriting the student's saved original text or merging broader, distinct course names.
4. Publication safeguards intentionally restrict recommendations to active, independently reviewed public records. On the audited database, 12 rows have stored `verified` status, but only 5 pass the shared public-catalogue predicate. The other 7 are not eligible inputs to student recommendations until their publication evidence is current. The read-only audit reports 3 demo, 166 archived, 16 rejected and 12 stored verified records; it reports 5 public catalogue rows. No status or scholarship data was changed for this task.
5. No usable relevance training set or active trained relevance artifact exists. The private relevance-ranker status reports **0** qualified real consented human-reviewed pairs, **0** profile groups and `insufficient_data`; no model artifact is present. The `training_template.csv` file is for the separate legacy predictor and is not valid relevance labels. `torch`, `transformers`, and `sentence_transformers` are not installed. There is no trustworthy relevance label set with which to compare a pretrained cross-encoder, fine-tune it, or claim recommendation quality. No synthetic labels were added, no cross-encoder download/benchmark was claimed, and no model was trained or activated.

## Changes in this task

- Application-period status no longer causes a personal eligibility failure when an application has not opened or has closed.
- Course aliases now include CSE / Computer Science Engineering, AIML / AI & ML / Artificial Intelligence and Machine Learning, plus BTech and the existing B.Tech / Bachelor of Technology forms. Existing state aliases include AP / Andhra Pradesh.
- Recommendation results now include additive `matching_criteria`, `missing_or_unverified_eligibility`, and `eligibility_explanation` fields. The existing detailed deterministic checks, application status, rank score, and response groups remain intact.
- The UI now displays “Scholarships you're eligible for” and “Other scholarships that may suit you.” Potential cards expose known matches and criteria still to verify. Ineligible records remain available only as separate API diagnostics and are not presented as recommendations.
- The relevance ranker remains disabled and the deterministic fallback remains active. This is the safe result of the current dataset sufficiency and held-out activation gates, not a claimed trained-model deployment.

## Model and evaluation status

- Existing model architecture: structured ranking-feature regression (`StandardScaler + Ridge(alpha=10, solver='lsqr')`), trained only on eligible opportunities with actual consented human relevance judgements.
- A pretrained cross-encoder such as `cross-encoder/ms-marco-MiniLM-L6-v2` has **not** been installed, downloaded, benchmarked, or selected. With zero relevant labels, semantic scores or synthetic fixtures cannot establish that it improves scholarship recommendations.
- Relevance training/evaluation has not completed. Training, validation, test counts are all zero qualified examples; grade counts 0–3 are all zero. There are no baseline-versus-trained precision, recall, F1, Precision@5, or NDCG@5 results to report.
- The current ranker gate requires at least 200 real consented judged pairs, 40 stable profile groups and usable queries, plus diverse courses/states/scholarships. Activation further requires a source-separated profile-group holdout, at least 10 test groups and 10 evaluated queries, NDCG@5 and Precision@5 of at least 0.80 and at least 0.01 over the fixed baseline, with complete query coverage and no coverage regression. No gate was bypassed.

## Reproducible next steps

1. Keep student profile snapshots minimized and pseudonymous. In the administrator-only Ranking Lab, record actual human relevance judgements only for published, already eligible scholarships, with explicit consent and stable profile-group/query tokens. Do not turn unknown or ineligible cases into relevance labels.
2. Inspect the current private dataset and model gate at `/admin/ranking-lab` or authenticated `GET /api/admin/ranking-lab`.
3. Once the real dataset meets the stated sufficiency rules, train through the authenticated administrator-only `POST /api/admin/ranking-lab/train` endpoint. The existing training routine uses a fixed seed and profile-group holdout, records versions/configuration and real metrics, and saves a private artifact only if the fixed activation gates pass.
4. Explicitly activate only after the fresh report passes. Otherwise keep the deterministic baseline. Dataset changes invalidate activation.
5. Start the existing application with `.venv/bin/python app.py`. The general app and deterministic recommendation fallback do not require paid external AI APIs.

No database migration was needed. Private datasets, profiles and model artifacts remain under ignored private-data paths and must not be committed.
