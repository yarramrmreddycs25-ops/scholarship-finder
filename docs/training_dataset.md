# ScholarPath Machine Learning Training Dataset Documentation

## Overview

- **Dataset File:** `training.csv`
- **Generator Script:** `build_training_dataset.py`
- **Schema:** 15 input features + `label` (binary 0/1) + `student_group`
- **Total Rows:** 30,788
- **Class Balance:**
  - `label = 1` (Eligible): 274 examples (0.89%)
  - `label = 0` (Ineligible): 30,514 examples (99.11%)
- **Number of Synthetic Profiles:** 1,060
- **Number of Fully-Specified Scholarship Templates:** 31
- **Pairs Evaluated:** 32,860
- **`needs_verification` Pairs Skipped:** 2,072

---

## 1. Important Notice on Synthetic Data (AGENTS.md Compliance)

> [!IMPORTANT]
> **This is a BOOTSTRAP DATASET generated from rules and synthetic personas.**
> - The labels reflect only what the deterministic published-requirement comparison engine concludes from fully specified synthetic scholarship templates.
> - **They are NOT real student outcomes.**
> - **Synthetic test outcomes are never real model performance.**
> - This dataset establishes software behavior of the eligibility and outcome prediction pipeline, not real-world applicant success rates.

---

## 2. Feature Schema

The dataset adheres strictly to `FEATURE_SCHEMA` defined in `scholarship_finder/config.py`:

| Column | Type | Description |
|---|---|---|
| `course` | Categorical / String | Student's degree and field of study (e.g. `B.Tech Computer Science and Engineering`) |
| `state` | Categorical / String | Student's state of domicile (e.g. `Bihar`, `Karnataka`) |
| `category` | Categorical / String | Reservation category (`SC`, `ST`, `OBC`, `EWS`, `General`) |
| `cgpa` | Float (0–10) | Student cumulative grade point average |
| `percentage` | Float (0–100) | Student aggregate marks percentage |
| `annual_income` | Float / Integer | Family annual gross income in INR |
| `gender` | Categorical / String | Student gender (`Male`, `Female`, `Transgender`) |
| `year_of_study` | Categorical / String | Current academic study year (e.g. `1st year`, `2nd year`) |
| `scholarship_provider` | Categorical / String | Sponsoring body or organization |
| `eligible_courses` | Pipe-delimited string | Allowed course tokens published by the provider |
| `eligible_states` | Pipe-delimited string | Allowed states or regions (`all india` for universal) |
| `eligible_categories` | Pipe-delimited string | Eligible categories or reservations |
| `minimum_cgpa` | Float / Numeric | Published minimum CGPA threshold |
| `minimum_percentage` | Float / Numeric | Published minimum percentage threshold |
| `maximum_income` | Float / Numeric | Published family income ceiling |
| `label` | Integer (0 or 1) | Deterministic outcome: 1 = Eligible, 0 = Ineligible |
| `student_group` | String (Hash) | Pseudonymous profile hash for `GroupShuffleSplit` (prevents data leakage) |

---

## 3. Label Generation Methodology

1. **Profile Synthesis:**
   - 1,060 fictional student profiles generated across 30 states, 5 categories, 3 genders, multiple degree levels (UG, PG, Diploma), varied income bands (₹50k to ₹25L), and academic performance ranges (CGPA 5.0–9.8, marks 45%–95%).
   - No real student records or personal identifiable information (PII) were used.

2. **Scholarship Templates:**
   - 31 diverse synthetic scholarship configurations with all eligibility fields explicitly declared (including universal `eligible_years` and open application dates).
   - Real database scholarships contain unrecorded criteria that yield `needs_verification`; fully specified synthetic templates provide definitive yes/no answers.

3. **Deterministic Evaluation:**
   - Each profile–scholarship pair was evaluated using `scholarship_finder.eligibility_rules.evaluate()`.
   - Pairs evaluated as `eligible` were assigned `label = 1`.
   - Pairs evaluated as `ineligible` were assigned `label = 0`.
   - Pairs resulting in `needs_verification` were **excluded** (not assigned labels) per AGENTS.md rules prohibiting unverified labels.

4. **Data Leakage Prevention:**
   - Profiles are hashed into stable `student_group` identifiers.
   - The training pipeline uses `GroupShuffleSplit` to ensure that a profile never appears simultaneously in training and test splits.

---

## 4. Model Training Results

- **Trained Model:** `RandomForestClassifier(n_estimators=300, class_weight="balanced")` with probability calibration via `CalibratedClassifierCV(method="sigmoid", cv=3)`.
- **Selected by:** Validation ROC-AUC (0.9999).
- **Held-Out Test Set Performance:**
  - Accuracy: 99.87%
  - Precision (Macro avg): 0.9993
  - Recall (Macro avg): 0.9298
  - Macro F1: 0.9619
  - ROC-AUC: 0.9996
- **Top Predictive Features:**
  1. `maximum_income` (19.53%)
  2. `minimum_percentage` (13.28%)
  3. `scholarship_provider` (6.99%)
  4. `eligible_states` (5.67%)
  5. `percentage` (4.87%)

---

## 5. Limitations & Future Work

1. **Rule-Derived Labels:** The labels are synthetic and represent deterministic rule execution, not real human awarding committee decisions.
2. **Relevance Ranking Remains Deterministic Baseline:** Relevance ranking (`relevance_learning.py`) requires real human judgements and consent-confirmed profiles; it remains safely on the explainable deterministic baseline until genuine human data is collected.
3. **Hard Eligibility Remains Authoritative:** The ML model is an outcome predictor and diagnostic aid; it never overrides mandatory eligibility failures, application deadlines, or required verification.
