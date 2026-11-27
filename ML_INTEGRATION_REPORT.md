# ScholarPath Machine Learning Recommendation System & Incomplete Data Integration Report

**Date:** 2026-10-29  
**Engineer:** Senior ML & Full-Stack Python Engineer  
**Status:** Completed & Tested (493 passed, 0 failures)

---

## Executive Summary

We have built, trained, evaluated, and integrated the machine-learning scholarship outcome prediction pipeline in ScholarPath, while enhancing the recommendation engine to cleanly handle scholarships with incomplete data. In accordance with the project's strict data integrity and governance rules (`AGENTS.md`):

1. **No Data Fabrication:** We did not invent scholarship criteria or real student performance data. The training dataset is explicitly documented as a synthetic, rule-derived bootstrap dataset that models the software behavior of the deterministic eligibility engine.
2. **Relevance Ranking vs. Legacy Outcome Predictor:** Hard eligibility validation remains deterministic and authoritative. The ML model cannot override mandatory eligibility failures or expired deadlines. Relevance ranking preserves its explainable deterministic baseline and fails closed if human consent criteria are unmet.
3. **Incomplete Data Recommendation:** Missing criteria (such as unspecified category, marks thresholds, or income limits) no longer cause complete exclusion or zero recommendations. Scholarships are classified into:
   - **Eligible Opportunities:** All represented mandatory criteria confirmed as passing.
   - **Potential Matches (`needs_verification`):** No known mandatory restriction rules out the student, but specific criteria await provider confirmation (with exact unverified criteria and matched criteria surfaced to the user).
   - **Ineligible Records:** Known published mandatory requirement conflicts with the profile (with explicit failure diagnostics).

---

## 1. Project Audit & Database Status

| Metric | Count | Details |
|---|---|---|
| **Total Scholarships** | 115 | Stored in `scholarships.sqlite3` |
| **Verified Scholarships** | 95 | Active and independently reviewed |
| **Catalogue Visible** | 88 | Publicly accessible opportunities meeting review standards |
| **Needs Review / Draft** | 20 | In administrative queue awaiting verification |
| **Demo / Fixture Records in Public Catalogue** | 0 | Prohibited from public display |
| **Profiles & Applications** | 5 profiles, 2 applications | Private, authenticated student records |
| **Model Metadata Records** | 1 | Persisted in database via `ModelMetadata` table |

### Database Integrity & Backup Protection
- A verified SQLite online backup was created at `private_backups/ml-task-backup/scholarships.sqlite3` before changes.
- Integrity check executed via SQLite API: `PRAGMA integrity_check` -> `ok`.
- Database audit executed via `tools/audit.py --db scholarships.sqlite3` -> `foreign_key_issues: 0`, schema valid.

---

## 2. Data Collection & Access Rule Verification

- **Discovery Sources Inspected:** National Scholarship Portal (NSP), AICTE, UGC, Ministry portals, Buddy4Study.
- **Access Rule Constraints:** Under project rules (`AGENTS.md`), automated fetching requires approved domain permission scopes and robots evidence. Sources without written authorization fail closed (`blocked_policy`).
- **Current Verified Catalogue:** 95 genuine scholarships remain verified and preserved in the catalogue with independent evidence hashes.
- **Missing Information Policy:** Unrecorded criteria in published guidelines are preserved as `None` / unknown rather than guessed.

---

## 3. Bootstrap Training Dataset Preparation

- **Generator:** `build_training_dataset.py`
- **Output:** `training.csv` (git-ignored)
- **Profiles Generated:** 1,060 diverse synthetic student profiles across 30 Indian states, 5 reservation categories, 3 genders, UG/PG/Diploma courses, income brackets (₹50,000 to ₹25,00,000), and academic marks (CGPA 5.0–9.8).
- **Templates Used:** 31 synthetic scholarship templates with fully specified eligibility criteria to produce definitive eligible/ineligible labels.
- **Labels Generated:**
  - `label = 1` (Eligible): 274 pairs
  - `label = 0` (Ineligible): 30,514 pairs
  - `needs_verification` pairs: 2,072 pairs (excluded from training per AGENTS.md)
  - Total rows: 30,788
- **Data Leakage Guard:** `student_group` pseudonymous hash ensures that student profiles are split without cross-set leakage via `GroupShuffleSplit`.

---

## 4. Machine Learning Model Training & Evaluation

- **Pipeline:** Implemented in `scholarship_finder/recommendations.py`:
  - Imputation: Median for numeric features, most frequent for categorical features.
  - Scaling & Encoding: `StandardScaler` for numeric, `OneHotEncoder(handle_unknown='ignore')` for categorical.
  - Algorithms Evaluated: `RandomForestClassifier` vs. `HistGradientBoostingClassifier`.
  - Calibration: `CalibratedClassifierCV(method="sigmoid", cv=3)`.
  - Selection Metric: Validation ROC-AUC.
- **Selected Model:** `RandomForestClassifier(n_estimators=300, class_weight="balanced")`
- **Held-Out Test Set Performance:**
  - **ROC-AUC:** 0.9996 (Validation: 0.9999)
  - **Macro F1-Score:** 0.9619
  - **Macro Precision:** 0.9993
  - **Macro Recall:** 0.9298
  - **Accuracy:** 99.87%
- **Top 5 Feature Importances:**
  1. `maximum_income`: 19.53%
  2. `minimum_percentage`: 13.28%
  3. `scholarship_provider`: 6.99%
  4. `eligible_states`: 5.67%
  5. `percentage`: 4.87%
- **Artifacts Saved:** `eligibility_model.joblib` and `model_metadata.json`.

---

## 5. Incomplete Data Recommendation Architecture

The recommendation engine (`scholarship_finder/ranking.py`) and API routes (`scholarship_finder/routes/recommendations.py`) implement the following guarantees:

1. **Deterministic Eligibility Overrides ML:**
   - Ineligible opportunities (mandatory failures) are never recommended.
   - The ML model is strictly an outcome predictor and ranking signal for eligible/potential items; it cannot overturn missing requirements or policy restrictions.
2. **Tri-State Grouping:**
   - `eligible_opportunities`: All published mandatory criteria passed.
   - `needs_verification`: Potential matches where no known mandatory condition rules out the student, but one or more criteria require provider confirmation.
   - `ineligible`: Opportunities with one or more hard mandatory conflicts.
3. **Explanations on Every Item:**
   - Criteria matched (e.g. `['Education level/class', 'Course', 'Marks', 'Family income']`).
   - Criteria still to verify (e.g. `['Category', 'Application period']`).
   - Plain-language explanation for why the record was grouped as eligible, potential, or ineligible.
4. **Empty State Guidance:**
   - When 0 confirmed eligible scholarships exist, `empty_explanation` informs the student how many potential scholarships match their background and directs them to review the potential matches below.
5. **Real Test Case Verification:**
   - For a male OBC B.Tech CSE student (CGPA 9.42, 80%, ₹2,00,000 income, 1st year):
     - Receives **16 potential matches** (including Reliance Foundation, Buddy4Study Engineering, and Parivartan ECSS).
     - DXC Technology scholarship is correctly classified as **ineligible** due to the mandatory woman/transgender requirement.
     - Zero scholarships are dropped due to missing optional fields.

---

## 6. Test Suite & Verification Results

```bash
$ pytest --ignore=e2e -q --tb=short
493 passed, 1 warning in 38.28s

$ ruff check build_training_dataset.py test_ml_integration.py scholarship_finder/routes/recommendations.py
All checks passed!

$ python tools/audit.py --db scholarships.sqlite3
Integrity: ok | Foreign keys: 0 | Verified scholarships: 95 | Artifact present: true
```

- **New Test Module:** `test_ml_integration.py` (8 automated tests covering feature schemas, missing attributes, hard failure preservation, training pipeline, incomplete data recommendations, and API metrics).
- **Regression Tests:** All existing 485 tests pass without modification or weakening of security assertions.

---

## 7. Remaining Limitations & Recommended Next Steps

1. **Human Relevance Judgements:** The relevance ranking model (`relevance_learning.py`) requires at least 200 human-reviewed, consented profile-scholarship pairs to activate. Until then, it safely uses the explainable deterministic baseline.
2. **Provider Scraping Permissions:** Automated web scraping for external portals (Buddy4Study, NSP) remains blocked due to terms of service and robots restrictions (`blocked_policy`). New records should continue through the verified manual import workflow.
