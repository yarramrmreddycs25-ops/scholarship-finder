"""Integration tests for human relevance ranker preparation, gating, and live endpoint ordering."""
import os
import tempfile
import pytest
from pathlib import Path
from unittest.mock import patch
import json
import joblib
import numpy as np

# Establish disposable test database before importing configuration-dependent modules
_TEST_DIR = tempfile.TemporaryDirectory(prefix="scholarpath-relevance-tests-")
_TEST_DB = Path(_TEST_DIR.name) / "test_relevance.sqlite3"
os.environ["APP_ENV"] = "test"
os.environ["SCHOLARSHIP_DB_PATH"] = str(_TEST_DB)

from app import app
from scholarship_finder.database import initialize_database, Session
from scholarship_finder.models import Scholarship
from scholarship_finder.records import as_dict
from scholarship_finder.access import catalogue_visible
from datetime import datetime, timezone
import scholarship_finder.relevance_learning as learning
from scholarship_finder.eligibility_rules import today_local
from scholarship_finder import ranking
from security_test_support import authenticated_client, test_review_proof as make_proof


@pytest.fixture(autouse=True)
def isolated_ranker(tmp_path, monkeypatch):
    from scholarship_finder.config import DB_PATH, BASE
    assert DB_PATH != BASE / "scholarships.sqlite3", "Refusing test against production DB"
    monkeypatch.setenv("RELEVANCE_RANKER_DIR", str(tmp_path / "ranking"))
    initialize_database()


def valid_judgement_body(sid: int) -> dict:
    return {
        "scholarship_id": sid,
        "profile_group": "group_token_12345",
        "query_id": "query_token_12345",
        "profile": {
            "education_level": "undergraduate",
            "course": "B.Tech Computer Science and Engineering",
            "state": "Karnataka",
            "category": "SC",
            "cgpa": 8.5,
            "cgpa_scale": 10,
            "percentage": 82.0,
            "annual_income": 200000,
            "year_of_study": "2nd year",
            "academic_year": "2026-27",
            "gender": "Female",
        },
        "relevance": 3,
        "human_reviewed": True,
        "real_data_confirmed": True,
        "consent_confirmed": True,
        "review_note": "Independently verified student background and career alignment with this award.",
        "consent_note": "Student provided informed consent for private training use on 2026-10-15.",
    }


def seed_verified_scholarship(db, name="Eligible Public Award", **kwargs) -> Scholarship:
    row = Scholarship(
        name=name,
        provider="Karnataka State Board",
        description="Merit scholarship for undergraduate engineering students.",
        source_type="manual_import",
        source_url="https://example.org/award",
        active=True,
        record_status="verified",
        last_verified=datetime.now(timezone.utc),
        data={
            "application_url": "https://example.org/apply",
            "education_levels": ["undergraduate"],
            "eligible_courses": ["stem-related fields"],
            "eligible_states": ["all india"],
            "eligible_categories": ["all categories"],
            "minimum_percentage": 60.0,
            "maximum_income": 400000,
            "eligible_years": ["all years"],
            "eligible_academic_years": ["2026-27"],
            "academic_year": "2026-27",
            "opening_date": "2026-01-01",
            "deadline": "2027-12-31",
            "amount_value": 30000,
            "currency": "INR",
            **kwargs,
        },
    )
    db.add(row)
    db.flush()
    row.verification_evidence = make_proof(row)
    db.commit()
    return row


def test_schema_validation_rejects_synthetic_and_unconfirmed_labels():
    """Verify add_judgement strictly enforces human review, consent, and eligibility."""
    with Session() as db:
        sch = seed_verified_scholarship(db)
        sid = sch.id
        sch_dict = as_dict(sch)

    body = valid_judgement_body(sid)

    # 1. Reject if real_data_confirmed is False
    bad_real = {**body, "real_data_confirmed": False}
    with pytest.raises(ValueError, match="real_data_confirmed"):
        learning.add_judgement(bad_real, sch_dict, "actor-1")

    # 2. Reject if consent_confirmed is False
    bad_consent = {**body, "consent_confirmed": False}
    with pytest.raises(ValueError, match="consent_confirmed"):
        learning.add_judgement(bad_consent, sch_dict, "actor-1")

    # 3. Reject if relevance is outside 0-3
    bad_rel = {**body, "relevance": 4}
    with pytest.raises(ValueError, match="Relevance must be an integer from 0 to 3"):
        learning.add_judgement(bad_rel, sch_dict, "actor-1")

    # 4. Reject if PII is present in profile snapshot
    bad_pii = {**body, "profile": {**body["profile"], "name": "Jane Doe"}}
    with pytest.raises(ValueError, match="without names"):
        learning.add_judgement(bad_pii, sch_dict, "actor-1")

    # 5. Reject if student is not eligible for scholarship
    bad_elig = valid_judgement_body(sid)
    bad_elig["profile"]["percentage"] = 40.0  # scholarship requires 60%
    with pytest.raises(ValueError, match="currently eligible verified opportunity"):
        learning.add_judgement(bad_elig, sch_dict, "actor-1")


def test_secure_add_judgement_records_provenance_and_resets_activation():
    """Verify add_judgement writes to locked store and ensures activation is false."""
    with Session() as db:
        sch = seed_verified_scholarship(db)
        sch_dict = as_dict(sch)

    body = valid_judgement_body(sch.id)
    res = learning.add_judgement(body, sch_dict, "reviewer-42")

    assert res["relevance"] == 3
    assert res["reviewer_id"] == "reviewer-42"
    assert res["data_origin"] == "real_human_reviewed"

    # Verify store status
    st = learning.status()
    assert st["available"] is False
    assert st["activation"]["active"] is False
    assert st["stats"]["pairs"] == 1


def test_batch_import_api_admin_guards_and_execution():
    """Verify POST /api/admin/ranking-lab/batch-import endpoint behavior."""
    admin = authenticated_client(app, role="admin")[0]
    student = authenticated_client(app, role="student")[0]
    endpoint = "/api/admin/ranking-lab/batch-import"

    # Anonymous: 401
    assert app.test_client().post(endpoint, json={"items": []}).status_code == 401

    # Student: 403
    assert student.post(endpoint, json={"items": []}).status_code == 403

    # Admin with valid item
    with Session() as db:
        sch = seed_verified_scholarship(db, name="Batch Test Scholarship")
        sid = sch.id

    body = valid_judgement_body(sid)
    res = admin.post(endpoint, json={"items": [body]})
    assert res.status_code == 200
    data = res.json
    assert data["total"] == 1
    assert data["imported"] == 1
    assert data["rejected"] == 0


def test_cli_import_tool_dry_run_and_execution(tmp_path):
    """Verify tools/import_relevance_judgements.py works for batch review files."""
    from tools.import_relevance_judgements import validate_and_import

    with Session() as db:
        sch = seed_verified_scholarship(db, name="CLI Tool Scholarship")
        sid = sch.id

    body = valid_judgement_body(sid)
    json_path = tmp_path / "judgements_batch.json"
    json_path.write_text(json.dumps([body]))

    # Dry run: validates without modifying dataset
    dry_res = validate_and_import(json_path, actor="cli-auditor", dry_run=True)
    assert dry_res["imported"] == 1
    assert dry_res["failed"] == 0
    assert learning.status()["stats"]["pairs"] == 0  # not committed

    # Live run: commits
    live_res = validate_and_import(json_path, actor="cli-auditor", dry_run=False)
    assert live_res["imported"] == 1
    assert live_res["failed"] == 0
    assert learning.status()["stats"]["pairs"] == 1  # committed


def test_sufficiency_check_lists_exact_missing_requirements():
    """Verify that insufficient data lists all 7 required conditions."""
    st = learning.status()
    assert st["available"] is False
    assert st["stats"]["sufficient"] is False
    reasons = st["stats"]["reasons"]
    assert len(reasons) == 7
    assert any("200 real consented" in r for r in reasons)
    assert any("40 distinct profile groups" in r for r in reasons)
    assert any("40 queries" in r for r in reasons)
    assert any("50 relevant pairs" in r for r in reasons)
    assert any("50 low/non-relevant pairs" in r for r in reasons)
    assert any("three courses and three states" in r for r in reasons)
    assert any("ten distinct scholarships" in r for r in reasons)


class DummyRanker:
    """Mock ranker to test live recommendation ordering when model is activated."""
    def predict(self, vectors):
        # Invert the baseline score: higher baseline points get LOWER ranker score
        # to prove the model reorders the candidates
        return np.array([float(10.0 - v[-1]) for v in vectors], dtype=float)


def install_mock_activated_ranker():
    """Install a valid activated ranker in the isolated test directory."""
    with learning.locked(True) as directory:
        artifact = directory / ("ranker-" + "c" * 32 + ".joblib")
        joblib.dump(DummyRanker(), artifact)
        artifact.chmod(0o600)
        report = {
            "status": "evaluated",
            "policy": ranking.POLICY,
            "feature_schema": list(ranking.FEATURES) + ["baseline_points_divided_by_100"],
            "sufficiency": {"sufficient": True},
            "dataset_sha256": learning.fingerprint([]),
            "benchmark": {
                "group_overlap": False,
                "test_profile_groups": 15,
                "test_courses": 4,
                "test_states": 4,
                "test_scholarships": 12,
            },
            "metrics": {
                "baseline": {"ndcg_at_5": 0.78, "precision_at_5": 0.78, "catalogue_coverage": 0.6},
                "model": {
                    "ndcg_at_5": 0.84,
                    "precision_at_5": 0.82,
                    "catalogue_coverage": 0.6,
                    "query_coverage": 1.0,
                    "evaluated_queries": 15,
                },
            },
            "artifact": {
                "filename": artifact.name,
                "sha256": learning.hashlib.sha256(artifact.read_bytes()).hexdigest(),
            },
            "activation_eligible": True,
        }
        learning.atomic_json(directory / "report.json", report)
        learning.atomic_json(directory / "activation.json", {"active": True})
    return artifact


def test_activated_model_integration_with_live_recommendation_endpoint():
    """Verify that when gates pass and ranker is active, live recommendations order by ML."""
    install_mock_activated_ranker()

    st = learning.status()
    assert st["available"] is True
    assert "Validated relevance ML ranking active" in st["message"]

    profile = {
        "education_level": "undergraduate",
        "course": "B.Tech Computer Science and Engineering",
        "state": "Karnataka",
        "category": "SC",
        "cgpa": 8.5,
        "cgpa_scale": 10,
        "percentage": 82.0,
        "annual_income": 200000,
        "year_of_study": "2nd year",
        "academic_year": "2026-27",
        "gender": "Female",
    }

    # Award 1: Low award amount -> lower baseline score
    award_1 = {
        "id": 1,
        "name": "Small Award",
        "provider": "Board A",
        "education_levels": ["undergraduate"],
        "eligible_courses": ["stem-related fields"],
        "eligible_states": ["all india"],
        "eligible_categories": ["all categories"],
        "minimum_percentage": 60.0,
        "maximum_income": 400000,
        "amount_value": 10000,
        "currency": "INR",
        "academic_year": "2026-27",
        "eligible_years": ["all years"],
        "opening_date": "2026-01-01",
        "deadline": "2027-12-31",
    }

    # Award 2: High award amount -> higher baseline score
    award_2 = {
        "id": 2,
        "name": "Big Award",
        "provider": "Board B",
        "education_levels": ["undergraduate"],
        "eligible_courses": ["stem-related fields"],
        "eligible_states": ["all india"],
        "eligible_categories": ["all categories"],
        "minimum_percentage": 60.0,
        "maximum_income": 400000,
        "amount_value": 90000,
        "currency": "INR",
        "academic_year": "2026-27",
        "eligible_years": ["all years"],
        "opening_date": "2026-01-01",
        "deadline": "2027-12-31",
    }

    # Award 3: Ineligible (fails marks)
    award_3 = {**award_1, "id": 3, "name": "Failing Marks", "minimum_percentage": 95.0}

    # Award 4: Potential match (category unrecorded)
    award_4 = {**award_1, "id": 4, "name": "Unrecorded Category", "eligible_categories": None}

    res = ranking.recommend(profile, [award_1, award_2, award_3, award_4])

    assert res["model"]["available"] is True
    # In baseline: Award 2 (Big Award) scores higher than Award 1.
    # In DummyRanker: DummyRanker inverts scores, so Award 1 gets higher relevance_score.
    assert [x["id"] for x in res["recommendations"]] == [1, 2]
    assert res["recommendations"][0]["ranking"]["method"] == "validated_relevance_ml"
    assert "relevance_score" in res["recommendations"][0]["ranking"]

    # Critical Safeguard: Ineligible and Needs Verification are NEVER touched by ML ranker
    assert res["needs_verification"][0]["id"] == 4
    assert res["needs_verification"][0]["ranking"]["method"] == "deterministic"

    assert res["ineligible"][0]["id"] == 3
    assert res["ineligible"][0]["ranking"]["method"] == "not_ranked"
