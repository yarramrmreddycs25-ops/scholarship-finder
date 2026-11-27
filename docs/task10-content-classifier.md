# Task 10 — scholarship content classifier

Implemented 25 October 2026 in the existing Flask project. The content classifier is separate from the student eligibility predictor. It never grants source permission, decides a student's eligibility, or verifies a scholarship.

## Actual dataset and training result

Read-only inspection found 20 legacy scholarship/page records: 3 demos, 16 rejected pages and 1 needs-review record. These statuses were **not** used as classifier labels. The existing `training_template.csv` is only a header for the earlier student-outcome model, not a content dataset. No reviewed content excerpts or usable content model existed. All seven actual sources remain disabled; no website was fetched to acquire examples.

| Human-reviewed label | Actual samples |
| --- | ---: |
| Genuine individual scholarship | 0 |
| Navigation | 0 |
| Advertisement | 0 |
| Generic scheme/category | 0 |
| Unrelated news/article | 0 |
| Other irrelevant content | 0 |
| Total | **0** |

The real training request returned **`insufficient_data`** before fitting. Precision, recall, F1 and confusion matrix are **unavailable**, not zero and not inferred from tests. There is no production model artifact, model digest, successful-training metadata or activation. The 95% precision acceptance target has **not been established**. [Dataset report](../reports/task10-dataset-report.json), [gate result](../reports/task10-training-gate.json), [inventory](../reports/task10-inventory.json).

No training examples or labels were invented to fill the dataset. This task delivers the workflow and training/inference implementation with an explicit insufficient-data outcome. Actual model fitting and production evaluation remain blocked until lawful, diverse human-reviewed examples exist.

## Administrator workflow and labels

Sign in as an administrator, open `/admin/review` and choose **Content lab**, or open `/admin/content-lab` directly. Student and anonymous access is denied. All writes require CSRF tokens.

1. Add a 40–1200 character excerpt, its provenance page URL, source identifier, page-family description and a substantive acquisition/training reuse note. Explicitly confirm reuse rights and that the material is a real source excerpt rather than generated/demo material. This workflow performs no network fetching and does not confer scraping permission. Remove personal or student data; common identity-number patterns are refused.
2. Independently read the excerpt and select a label with a rationale. Merely adding an excerpt leaves it unlabelled. Labels require explicit human review; predictions are never automatically copied into the dataset.
3. Save the label. Relabelling appends a new event preserving the earlier decision and refuses stale forms. Exact duplicates after case/whitespace normalization are refused.
4. Train after the diversity/count gates are met. Inspect the actual held-out report. Only then explicitly activate a qualifying model. Disable is always available. Any excerpt/label change invalidates activation immediately.

| Label | Definition |
| --- | --- |
| `genuine_individual_scholarship` | A specific identifiable scholarship/award and its substantive description; not merely a programme index or application homepage. This label alone does not verify its facts. |
| `navigation` | Menus, links, accessibility controls, about/contact/legal/help pages. |
| `advertisement` | Commercial promotion or advertising rather than scholarship-specific content. |
| `generic_scheme_category` | A broad directory, scheme family or category without a particular identifiable scholarship. |
| `unrelated_news_article` | Editorial/news reporting rather than a scholarship's own individual listing/details. |
| `other_irrelevant` | Content outside the above categories that does not describe a genuine individual scholarship. |

Excerpts whose identity or context cannot be responsibly determined should remain unlabelled until a human resolves them, rather than guessing a class. Source IDs and page families are provenance only; neither is used as a model feature.

## Training and activation policy

Fixed policy `content-baseline-v1` requires:

- At least 200 human-reviewed, rights-confirmed real excerpts; at least 20 per class.
- At least six distinct source hosts overall and at least three hosts per class.
- A fixed-seed (42) 25% source-host GroupShuffleSplit. Entire hosts, including all their page families, stay in one split. `www`, hostname case, trailing dots and IDN variants are normalized. The first split meeting coverage is selected from at most 100 candidates **using counts only**, never model scores.
- At least 10 training and 5 held-out examples per class and at least 20 genuine held-out examples. If no such split exists, training stops as insufficient holdout coverage.

The baseline uses TF-IDF lowercase/accent-normalized word unigrams and bigrams, sublinear TF, `min_df=2`, maximum 20,000 features, followed by balanced Logistic Regression (`C=1`, `lbfgs`, max 1000 iterations, seed 42). Vocabulary and model are fitted only on training text. Convergence failure does not produce a successful artifact. The evaluated training-split model is the one saved; it is not silently retrained on the holdout.

Reports include per-class precision/recall/F1/support, macro metrics, six-class confusion matrix with explicit label order, thresholded genuine precision/recall/F1 and binary confusion matrix. Training/test sample IDs and hosts, dataset SHA-256, actual library versions, parameters and threshold are recorded.

The fixed inference threshold is **0.90**. Production activation requires thresholded genuine precision **≥0.95**, genuine recall **≥0.50**, argmax macro F1 **≥0.65**, at least 20 accepted-genuine held-out predictions and the coverage gates above. The extra floors prevent a nearly always-abstaining or minority-class-blind model from satisfying precision alone. Administrator activation remains separate from training. Do not tune these parameters on the held-out test report; use a new independent evaluation protocol/data for future tuning.

Twenty genuine examples/predictions is only a minimum gate, not a statistical guarantee. Host separation reduces leakage but does not detect every syndicated or near-duplicate template across different domains/subdomains. A real benchmark still needs human inspection for independence, representativeness and label quality before activation. No such benchmark is claimed here.

Only successful, qualifying fits produce a private, versioned joblib artifact and artifact hash. Poor fits retain their actual evaluation report but no newly activatable artifact; insufficient data and fitting failures retain only their gate/error report. Previous artifacts, if any, cannot remain active through a changed dataset or failed retraining. The private server-generated artifact is hash/permission checked before loading; client-uploaded pickle/joblib files are never accepted. Version mismatch or runtime failure falls back to deterministic review.

## Ingestion and fallback

Reviewed source-specific parser output passes through the classifier before candidate persistence. Manual imports also get a content assessment. Parser/source-permission requirements remain in effect. The evidence stored in the existing scholarship JSON includes the decision, method, reason and, for an active model, confidence threshold and dataset hash.

Exact navigation/legal titles and explicit advertising markers are deterministically rejected. Uncertain content stays `needs_review`. An active high-confidence negative model result is quarantined as `rejected`; a high-confidence genuine prediction remains `needs_review` in storage. No model decision creates independent verification evidence, a verification timestamp or public publication. Rejected records are retained for administrator inspection/restoration. Existing demo/rejected/archived statuses are preserved by the established ingestion path.

The fallback is deliberately narrow and can make mistakes, especially with quoted advertising words; it is not a substitute for source-specific parsers or human review. New candidates with uncertain content are not presented as confirmed genuine records.

## Private storage and rollback

No schema change/migration was necessary: assessments use existing JSON, and annotations use a private append-only journal. Data defaults to `private_data/content_classifier/` beside the configured database, or an explicit `CONTENT_CLASSIFIER_DIR`. The directory is mode 0700; journal, lock, reports and models are mode 0600. Annotation writes are locked and each existing journal is copied and byte-verified before append. Dataset/models/backups are excluded from Git. The dataset is visible only to admin APIs. Preserve this private directory with operational backups when real annotations are added.

Clean verified online database backup:

`/Users/pradeep/Documents/Scholarship/private_backups/task10/clean-baseline/20261025T084412Z-afcd169e/scholarships.sqlite3`

To disable the safeguard's model, use **Disable model** in the lab; deterministic checks remain. To roll back code, stop the app, take a fresh online database backup plus a private classifier-directory copy, and restore the preceding code. Existing JSON evidence can remain; no schema downgrade or production-record deletion is needed. Never overwrite later human labels or user edits with an old backup.

## Validation and isolation incident

Final validation: **372 pytest tests passed**, including **26 new classifier tests**; the separate legacy unittest run passed **30 tests**. Ruff, JavaScript syntax and diff checks passed. The synthetic fitting-mechanics test emits one non-failing installed SciPy/scikit-learn optimizer deprecation warning; no remaining failing test was observed.

`test_content_classifier.py` covers advertisement/navigation rejection, uncertain fallback, rights/human review, duplicate/stale annotation refusal, preserved label history, insufficient-data/no-fit gating, class/source coverage, actual TF-IDF/logistic fitting mechanics on **isolated synthetic software data only**, source-disjoint splitting, explicit activation, exact threshold boundaries, poor-metric/NaN rejection, missing/corrupt artifacts, dataset-change invalidation, training failure, student/anonymous denial, CSRF, import quarantine and no promotion of positive ML candidates to verified.

Synthetic test labels, controlled probabilities and test-fit results are never real dataset statistics, production artifacts or real model performance. They were not copied into the production training directory.

A standalone test initially imported database configuration before the existing temporary test app. It created 6 synthetic accounts, associated test profiles/session/rate-limit rows and 2 synthetic scholarship rows in the live database. This was an implementation error, not a pre-existing failure. The app was stopped, an online pre-recovery backup taken, and every original row/column compared to the verified preceding baseline. All original values were intact. Only the identified test additions were removed under a locked transaction, with foreign-key/integrity verification. The recovery backup and [recovery report](../reports/task10-isolation-recovery.json) were retained. Tests now import the disposable app before configuration and explicitly refuse the production DB path. Subsequent test runs and final preservation checks use the clean baseline; no original production record was deleted or altered.

Reproduction commands (project directory):

```sh
.venv/bin/python -m pytest -q test_content_classifier.py
.venv/bin/python -m pytest -q
.venv/bin/python -m unittest tests.py
.venv/bin/python -m ruff check .
/Users/pradeep/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --check content_lab.js
.venv/bin/python tools/content_classifier.py
git diff --check
```

The read-only CLI does not import `app.py` or fetch websites. The actual zero-sample gate was also exercised directly through `scholarship_finder.content_classifier.model.train('local-project-owner')`; its `insufficient_data` report is retained privately and copied to the ignored task report.

## Changed files

- `scholarship_finder/content_classifier/{__init__,store,model}.py`: private annotation journal, sufficiency/evaluation/activation policy and deterministic/model safeguards.
- `scholarship_finder/routes/content_lab.py`, routes `__init__.py`, `access.py`: admin-only pages/APIs and no-store handling.
- `content_lab.html`, `content_lab.js`, `admin_review.html`: labelling, report inspection, activation controls and navigation.
- `candidate_storage.py`, `routes/scholarships.py`: parser ingestion and manual-import safeguard integration.
- `tools/content_classifier.py`, `test_content_classifier.py`: read-only statistics and isolated software tests.
- `.gitignore`, `.env.example`, `AGENTS.md`, `README.md`, this report: privacy/configuration/permanent rules and operating instructions.
