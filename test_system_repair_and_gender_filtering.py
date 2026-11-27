"""Comprehensive verification tests for System Repair, Gender Filtering, Expiry Safeguards, and Model Dashboard."""

import copy
from datetime import date, datetime, timedelta, timezone
import json
import os
import pytest
from zoneinfo import ZoneInfo

from tests import app
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship, Profile, Application, Saved, Notification, CatalogueManagementAudit
from scholarship_finder.eligibility_rules import evaluate, filter_check, extract_gender_requirement, list_check
from scholarship_finder.expiry import (
    check_and_purge_expired_scholarships,
    get_expiry_stats,
    is_auto_deletion_enabled,
    parse_deadline,
    KOLKATA_TZ,
)
from scholarship_finder.ranking import recommend
from security_test_support import authenticated_client


# =========================================================================
# 1. GENDER FILTERING AND THREE-STATE ELIGIBILITY TESTS
# =========================================================================

def test_gender_filtering_explorer_neutral_and_restrictions():
    """Verify gender matching on Explorer filter:
    - Neutral matches both male and female
    - Female-only matches female, rejects male
    - Male-only matches male, rejects female
    - Unknown/missing gender remains unknown
    """
    neutral_scheme = {
        'id': 1001,
        'name': 'National General Merit Scholarship',
        'gender': 'all',
        'active': True,
        'record_status': 'verified',
    }
    female_scheme = {
        'id': 1002,
        'name': 'Pragati Technical Scholarship for Girls',
        'gender': 'female',
        'active': True,
        'record_status': 'verified',
    }
    male_scheme = {
        'id': 1003,
        'name': 'Boys Hostel Fellowship Scheme',
        'gender': 'male',
        'active': True,
        'record_status': 'verified',
    }
    unknown_scheme = {
        'id': 1004,
        'name': 'Unverified Draft Scholarship',
        'gender': None,
        'active': True,
        'record_status': 'candidate',
    }

    # 1. Gender-neutral scheme
    fc_male = filter_check(neutral_scheme, 'gender', 'male')
    fc_female = filter_check(neutral_scheme, 'gender', 'female')
    assert fc_male['met'] is True, "Male student must match gender-neutral scholarship"
    assert fc_female['met'] is True, "Female student must match gender-neutral scholarship"

    # 2. Female-only scheme
    fc_f_male = filter_check(female_scheme, 'gender', 'male')
    fc_f_female = filter_check(female_scheme, 'gender', 'female')
    assert fc_f_male['met'] is False, "Male student must NOT match female-only scholarship"
    assert fc_f_female['met'] is True, "Female student must match female-only scholarship"

    # 3. Male-only scheme
    fc_m_male = filter_check(male_scheme, 'gender', 'male')
    fc_m_female = filter_check(male_scheme, 'gender', 'female')
    assert fc_m_male['met'] is True, "Male student must match male-only scholarship"
    assert fc_m_female['met'] is False, "Female student must NOT match male-only scholarship"

    # 4. Unknown/missing gender scheme
    fc_u_male = filter_check(unknown_scheme, 'gender', 'male')
    assert fc_u_male['met'] is None, "Missing gender must evaluate to unknown/None"
    assert fc_u_male['status'] == 'unknown'


def test_recommendation_pipeline_gender_isolation():
    """Verify that in recommendation evaluations:
    - Male profiles receive eligible status on matching gender-neutral scholarships
    - Male profiles are strictly marked INELIGIBLE on female-restricted scholarships
    - Female profiles receive eligible status on female scholarships
    """
    base_scheme = {
        'id': 2001,
        'name': 'Engineering Excellence Award',
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['B.Tech'],
        'eligible_years': ['1st Year'],
        'eligible_academic_years': ['2026-2027'],
        'eligible_states': ['All India'],
        'eligible_categories': ['All Categories'],
        'minimum_percentage': 70.0,
        'maximum_income': 500000.0,
        'opening_date': '2026-01-01',
        'deadline': '2026-12-31',
        'gender': 'all',
    }

    female_only_scheme = {
        **base_scheme,
        'id': 2002,
        'name': 'Women in Engineering Scholarship',
        'gender': 'female',
        'description': 'Scholarship exclusively for female students in technology.',
    }

    male_profile = {
        'gender': 'Male',
        'education_level': 'Undergraduate',
        'course': 'B.Tech',
        'year_of_study': '1st Year',
        'academic_year': '2026-2027',
        'percentage': 80.0,
        'annual_income': 300000.0,
        'state': 'Karnataka',
        'category': 'General',
    }

    female_profile = {
        **male_profile,
        'gender': 'Female',
    }

    # Evaluate Male against neutral scheme -> eligible
    res_male_neutral = evaluate(male_profile, base_scheme)
    assert res_male_neutral['status'] == 'eligible', f"Expected eligible, got: {res_male_neutral}"
    gender_check_m = next(c for c in res_male_neutral['checks'] if c['key'] == 'gender')
    assert gender_check_m['met'] is True

    # Evaluate Male against female-only scheme -> ineligible
    res_male_female_scheme = evaluate(male_profile, female_only_scheme)
    assert res_male_female_scheme['status'] == 'ineligible', "Male must be ineligible for female-only scheme"
    assert 'Gender' in res_male_female_scheme['failed']
    failed_check = next(c for c in res_male_female_scheme['checks'] if c['key'] == 'gender')
    assert failed_check['met'] is False

    # Evaluate Female against female-only scheme -> eligible
    res_female = evaluate(female_profile, female_only_scheme)
    assert res_female['status'] == 'eligible'


def test_incomplete_profile_handling():
    """Verify that an incomplete profile (e.g. only gender specified)
    does not cause crashes and places opportunities in needs_verification rather than crashing.
    """
    incomplete_male = {'gender': 'Male'}
    scheme = {
        'id': 2003,
        'name': 'National Merit Scheme',
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['B.Tech'],
        'eligible_states': ['All India'],
        'minimum_percentage': 75.0,
        'gender': 'all',
    }

    res = evaluate(incomplete_male, scheme)
    # Since education_level and percentage are missing, it must be needs_verification
    assert res['status'] == 'needs_verification'
    assert 'Gender' in res['passed']
    assert len(res['unknown']) > 0


# =========================================================================
# 2. AUTOMATED EXPIRY SERVICE AND SAFEGUARDS TESTS
# =========================================================================

def test_expiry_deadline_parsing():
    """Test safe parsing of various deadline formats."""
    assert parse_deadline("2026-11-26") == date(2026, 11, 26)
    assert parse_deadline("2026-12-31T23:59:59") == date(2026, 12, 31)
    assert parse_deadline("rolling") is None
    assert parse_deadline("ongoing") is None
    assert parse_deadline("open") is None
    assert parse_deadline("none") is None
    assert parse_deadline("") is None
    assert parse_deadline(None) is None


def test_expiry_dry_run_never_deletes():
    """Test that dry-run mode evaluates candidates but NEVER modifies the database."""
    today = datetime.now(KOLKATA_TZ).date()
    yesterday = today - timedelta(days=2)

    with Session() as db:
        # Create a temporary candidate row with expired deadline in data
        temp_s = Scholarship(
            name="Temporary Test Expired Award for Dry-Run",
            provider="Test Provider",
            description="Testing dry-run non-deletion safety.",
            data={"deadline": yesterday.isoformat()},
            source_type="manual_entry",
            fingerprint="test-dryrun-fp-" + datetime.now().isoformat(),
            active=True,
            record_status="verified",
        )
        db.add(temp_s)
        db.commit()
        temp_id = temp_s.id

    try:
        # Run dry-run check
        summary = check_and_purge_expired_scholarships(dry_run=True, actor_id="test:dry_run")
        assert summary["dry_run"] is True
        assert summary["deleted_count"] == 0
        candidate_ids = [it["id"] for it in summary["items"]]
        assert temp_id in candidate_ids, "Temporary expired scholarship must be detected"

        # Verify record still exists in database
        with Session() as db:
            row = db.get(Scholarship, temp_id)
            assert row is not None, "Scholarship must not be deleted in dry-run mode"
            assert row.active is True
    finally:
        # Clean up temporary test row
        with Session() as db:
            row = db.get(Scholarship, temp_id)
            if row:
                db.delete(row)
                db.commit()


# =========================================================================
# 3. MODELS & EVALUATION STATUS ENDPOINT RESILIENCE TESTS
# =========================================================================

def test_admin_model_status_endpoint():
    """Test that /api/admin/model-status returns valid structured statuses
    for all 3 models without crashing or returning unhandled exceptions.
    """
    admin_client, user, _ = authenticated_client(app, role="admin")
    resp = admin_client.get("/api/admin/model-status")
    assert resp.status_code == 200
    data = resp.get_json()

    # 1. Outcome predictor
    assert "legacy_outcome_predictor" in data
    legacy = data["legacy_outcome_predictor"]
    assert "available" in legacy
    assert "metadata" in legacy

    # 2. Content classifier lab
    assert "content_classifier" in data
    cc = data["content_classifier"]
    assert "active" in cc
    assert "stats" in cc

    # 3. Relevance ranker lab
    assert "relevance_ranker" in data
    rr = data["relevance_ranker"]
    assert "available" in rr
    assert "stats" in rr


# =========================================================================
# 4. EXPLORER API INTEGRATION TESTS
# =========================================================================

def test_explorer_gender_query_api():
    """Verify that the public /api/scholarships endpoint correctly handles gender filters."""
    import uuid
    from security_test_support import test_review_proof

    with Session() as db:
        s_neutral = Scholarship(
            name="Test Merit Scholarship Neutral " + uuid.uuid4().hex,
            provider="Test Provider Neutral",
            description="Open to all genders.",
            source_url="https://example.org/test-neutral",
            source_type="manual_import",
            active=True,
            record_status="verified",
            data={
                "details_url": "https://example.org/details-neutral",
                "application_url": "https://example.org/apply-neutral",
                "amount": "INR 20000",
                "education_levels": ["Undergraduate"],
                "gender": "all",
            },
            last_verified=datetime.now(timezone.utc),
        )
        s_female = Scholarship(
            name="Test Pragati Scholarship Female " + uuid.uuid4().hex,
            provider="Test Provider Female",
            description="Exclusively for female students.",
            source_url="https://example.org/test-female",
            source_type="manual_import",
            active=True,
            record_status="verified",
            data={
                "details_url": "https://example.org/details-female",
                "application_url": "https://example.org/apply-female",
                "amount": "INR 50000",
                "education_levels": ["Undergraduate"],
                "gender": "female",
            },
            last_verified=datetime.now(timezone.utc),
        )
        db.add_all([s_neutral, s_female])
        db.flush()
        s_neutral.verification_evidence = test_review_proof(s_neutral)
        s_female.verification_evidence = test_review_proof(s_female)
        db.commit()
        id_n = s_neutral.id
        id_f = s_female.id

    try:
        with app.test_client() as client:
            # Male query: should match neutral, but not female-only
            res_m = client.get("/api/scholarships?gender=Male")
            assert res_m.status_code == 200
            data_m = res_m.get_json()
            m_ids = [item["id"] for item in data_m.get("items", [])]
            assert id_n in m_ids, "Neutral scholarship must appear in Male query"
            assert id_f not in m_ids, "Female-only scholarship must NOT appear in Male query"

            # Female query: should match both neutral and female-only
            res_f = client.get("/api/scholarships?gender=Female")
            assert res_f.status_code == 200
            data_f = res_f.get_json()
            f_ids = [item["id"] for item in data_f.get("items", [])]
            assert id_n in f_ids, "Neutral scholarship must appear in Female query"
            assert id_f in f_ids, "Female-only scholarship must appear in Female query"

            # Facets
            res_facets = client.get("/api/scholarships/facets")
            assert res_facets.status_code == 200
            facets = res_facets.get_json()
            assert "Female" in facets.get("genders", [])
            assert "All Genders" in facets.get("genders", [])
    finally:
        with Session() as db:
            for row_id in (id_n, id_f):
                row = db.get(Scholarship, row_id)
                if row:
                    db.delete(row)
            db.commit()
