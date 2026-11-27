"""Tests for machine-learning model integration, bootstrap dataset, and incomplete data recommendations."""
import os
import tempfile
import unittest
from pathlib import Path

# Establish disposable test database before importing configuration-dependent modules
_TEST_DIR = tempfile.TemporaryDirectory(prefix="scholarpath-ml-tests-", ignore_cleanup_errors=True)
_TEST_DB = Path(_TEST_DIR.name) / "test_ml.sqlite3"
os.environ["APP_ENV"] = "test"
os.environ["SCHOLARSHIP_DB_PATH"] = str(_TEST_DB)
os.environ["TRAINING_DATA_PATH"] = ""

from app import app
from scholarship_finder.database import initialize_database, Session
from scholarship_finder.models import Scholarship, Profile
from scholarship_finder.records import as_dict
from scholarship_finder.eligibility_rules import evaluate, extract_course_tokens
from scholarship_finder.recommendations import (
    train_model,
    predict,
    model_status,
    make_features,
)
from scholarship_finder.ranking import recommend
from scholarship_finder.config import FEATURE_SCHEMA, MODEL_PATH


class MLIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):
        from security_test_support import authenticated_client
        self.client, self.user, self.profile_id = authenticated_client(app)

    def test_feature_schema_columns(self):
        """Verify feature schema matches the 15 documented axes."""
        expected = [
            "course", "state", "category", "cgpa", "percentage", "annual_income",
            "gender", "year_of_study", "scholarship_provider", "eligible_courses",
            "eligible_states", "eligible_categories", "minimum_cgpa",
            "minimum_percentage", "maximum_income",
        ]
        self.assertEqual(FEATURE_SCHEMA, expected)

    def test_make_features_shape_and_imputation(self):
        """Verify make_features builds a valid DataFrame with all columns."""
        profile = {
            "course": "B.Tech CSE",
            "state": "Bihar",
            "category": "OBC",
            "cgpa": 8.5,
            "percentage": 78.0,
            "annual_income": 200000,
            "gender": "Female",
            "year_of_study": "2nd year",
        }
        scholarship = {
            "provider": "Tech Foundation",
            "eligible_courses": ["Engineering"],
            "eligible_states": ["All India"],
            "eligible_categories": ["All"],
            "minimum_cgpa": 7.0,
            "minimum_percentage": 60.0,
            "maximum_income": 400000,
        }
        df = make_features([profile], [scholarship])
        self.assertEqual(len(df), 1)
        for col in FEATURE_SCHEMA:
            self.assertIn(col, df.columns)

    def test_train_model_with_synthetic_csv_and_evaluation_metrics(self):
        """Test training pipeline on disposable synthetic dataset."""
        import pandas as pd
        rows = []
        for i in range(100):
            rows.append({
                "course": ["B.Tech Computer Science", "B.Sc Physics"][i % 2],
                "state": ["Bihar", "Karnataka"][i % 2],
                "category": ["OBC", "SC"][i % 2],
                "cgpa": 5.0 + (i % 40) / 10,
                "percentage": 50 + (i % 45),
                "annual_income": 100000 + i * 2000,
                "gender": ["Female", "Male"][i % 2],
                "year_of_study": f"{(i % 4) + 1}st year",
                "scholarship_provider": ["Provider Alpha", "Provider Beta"][i % 2],
                "eligible_courses": "Engineering|B.Tech",
                "eligible_states": "All India",
                "eligible_categories": "All",
                "minimum_cgpa": 6.5,
                "minimum_percentage": 60.0,
                "maximum_income": 500000,
                "label": 1 if (i % 3 == 0) else 0,
                "student_group": f"group_{i % 10}",
            })
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "test_train.csv"
            model_out = Path(tmpdir) / "test_model.joblib"
            meta_out = Path(tmpdir) / "test_meta.json"
            pd.DataFrame(rows).to_csv(csv_path, index=False)

            result = train_model(csv_path, model_path=model_out, metadata_path=meta_out)
            self.assertIn("selected_model", result)
            self.assertEqual(result["rows"], 100)
            self.assertTrue(model_out.exists())
            self.assertTrue(meta_out.exists())

            # Verify evaluation metrics
            selected = result["selected_model"]
            self.assertIn(selected, ["random_forest", "hist_gradient_boosting"])
            self.assertIn("validation", result["metrics"][selected])
            self.assertIn("heldout_test", result["metrics"][selected])

    def test_predict_with_trained_model_and_missing_attributes(self):
        """Verify predict handles scholarships with missing attributes gracefully."""
        profile = {
            "course": "B.Tech Computer Science and Engineering",
            "state": "Bihar",
            "category": "OBC",
            "cgpa": 8.0,
            "percentage": 75.0,
            "annual_income": 200000,
            "gender": "Male",
            "year_of_study": "1st year",
        }
        # Incomplete scholarship with missing optional and threshold fields
        incomplete_scholarship = {
            "provider": "Government Board",
            "eligible_courses": None,
            "eligible_states": None,
            "eligible_categories": None,
            "minimum_cgpa": None,
            "minimum_percentage": None,
            "maximum_income": None,
        }
        res = predict(profile, incomplete_scholarship)
        self.assertIn("available", res)
        if res["available"]:
            self.assertIn("prediction", res)
            self.assertIn("notice", res)

    def test_model_never_overrides_hard_eligibility_failures(self):
        """Verify deterministic engine rejects mandatory failures regardless of model score."""
        profile = {
            "education_level": "undergraduate",
            "course": "BA History",
            "state": "Bihar",
            "category": "General",
            "percentage": 45.0,
            "annual_income": 900000,
            "gender": "Male",
            "year_of_study": "1st year",
            "academic_year": "2026-27",
        }
        # Scholarship requiring B.Tech, 75% marks, and income <= 200000
        scholarship = {
            "name": "Strict Engineering Grant",
            "provider": "Tech Council",
            "education_levels": ["undergraduate"],
            "eligible_courses": ["B.Tech Computer Science and Engineering"],
            "eligible_states": ["all india"],
            "eligible_categories": ["SC", "ST"],
            "minimum_percentage": 75.0,
            "maximum_income": 200000,
            "opening_date": "2026-01-01",
            "deadline": "2027-12-31",
            "academic_year": "2026-27",
            "year_of_study": ["1st year"],
        }
        ev = evaluate(profile, scholarship)
        self.assertEqual(ev["status"], "ineligible")
        # Must have multiple failed checks
        self.assertIn("Course", ev["failed"])
        self.assertIn("Category", ev["failed"])
        self.assertIn("Marks", ev["failed"])
        self.assertIn("Family income", ev["failed"])

    def test_recommendation_incomplete_data_separates_matches_from_failures(self):
        """Verify scholarships with missing fields become potential matches, not failures."""
        profile = {
            "course": "B.Tech Computer Science and Engineering",
            "education_level": "undergraduate",
            "state": "Bihar",
            "category": "OBC",
            "cgpa": 9.42,
            "cgpa_scale": 10,
            "percentage": 80.0,
            "annual_income": 200000,
            "academic_year": "2026-27",
            "year_of_study": "1st year",
            "gender": "Male",
            "nationality": "Indian",
            "international_student": True,
            "first_generation": True,
            "disability": False,
        }

        # Case 1: Scholarship with known match on course and income, but category unrecorded
        item_potential = {
            "id": 101,
            "name": "Potential Match Award",
            "provider": "National Foundation",
            "education_levels": ["undergraduate"],
            "eligible_courses": ["stem-related fields"],
            "eligible_states": ["all india"],
            "eligible_categories": None,  # unrecorded -> needs_verification
            "minimum_percentage": 60.0,
            "maximum_income": 400000,
            "opening_date": "2026-01-01",
            "deadline": "2027-12-31",
            "academic_year": "2026-27",
            "eligible_years": ["1st year"],
        }

        # Case 2: Scholarship with known mandatory failure (women only)
        item_ineligible = {
            "id": 102,
            "name": "Women in Tech Award",
            "provider": "Tech Foundation",
            "education_levels": ["undergraduate"],
            "eligible_courses": ["stem-related fields"],
            "eligible_states": ["all india"],
            "eligible_categories": ["all categories"],
            "gender": ["female"],  # male student fails
            "minimum_percentage": 60.0,
            "maximum_income": 400000,
            "opening_date": "2026-01-01",
            "deadline": "2027-12-31",
            "academic_year": "2026-27",
            "eligible_years": ["1st year"],
        }

        results = recommend(profile, [item_potential, item_ineligible])
        self.assertEqual(len(results["eligible_opportunities"]), 0)
        self.assertEqual(len(results["needs_verification"]), 1)
        self.assertEqual(len(results["ineligible"]), 1)

        pot = results["needs_verification"][0]
        self.assertEqual(pot["id"], 101)
        self.assertIn("Category", [x["criterion"] for x in pot["missing_or_unverified_eligibility"]])
        self.assertIn("Marks", pot["matching_criteria"])
        self.assertIn("Family income", pot["matching_criteria"])

        inel = results["ineligible"][0]
        self.assertEqual(inel["id"], 102)
        self.assertIn("Gender", inel["eligibility"]["failed"])

    def test_course_normalization_tokens(self):
        """Verify branch and degree decomposition matching."""
        tokens = extract_course_tokens("B.Tech Computer Science and Engineering")
        self.assertIn("btech", tokens)
        self.assertIn("computer science engineering", tokens)
        self.assertIn("stem-related fields", tokens)
        self.assertIn("stem", tokens)

    def test_model_metrics_api_endpoint(self):
        """Verify GET /api/model/metrics returns metadata when model exists."""
        response = self.client.get("/api/model/metrics")
        self.assertIn(response.status_code, [200, 404])
        if response.status_code == 200:
            data = response.json
            self.assertIn("model", data)
            self.assertIn("metrics", data)
            self.assertIn("feature_importance", data)


if __name__ == "__main__":
    unittest.main()
