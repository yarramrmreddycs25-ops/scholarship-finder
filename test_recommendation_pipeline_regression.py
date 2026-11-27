"""Comprehensive regression test suite for ScholarPath recommendation pipeline and eligibility fixes."""
from datetime import date, datetime, timedelta, timezone
import json
import uuid
import pytest
from sqlalchemy import select

from tests import app  # Ensures disposable test DB is established before project configuration
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship, Profile
from scholarship_finder.eligibility_rules import evaluate, list_check, numeric_check, period_check
from scholarship_finder import ranking
from scholarship_finder.routes.recommendations import catalogue_items
from security_test_support import authenticated_client, test_review_proof as proof
from test_eligibility_rules import SCHEME

TODAY = date(2026, 10, 29)

STUDENT_PROFILE = {
    'course': 'B.Tech Computer Science and Engineering',
    'education_level': 'Undergraduate',
    'state': 'Bihar',
    'category': 'OBC',
    'cgpa': 9.42,
    'cgpa_scale': 10,
    'percentage': 80,
    'annual_income': 200000,
    'academic_year': '2026-27',
    'year_of_study': '1st year',
    'gender': 'Male',
    'nationality': 'Indian',
    'international_student': True,
    'first_generation': True,
    'disability': False,
}


def test_scenario_1_cse_matches_stem_and_btech():
    """1. Student in Computer Science and Engineering matches STEM-related and B.Tech scholarships."""
    stem_scheme = {
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['STEM-related fields'],
        'eligible_years': ['1st year'],
        'eligible_academic_years': ['2026-27'],
        'eligible_states': ['India-wide'],
        'opening_date': '2026-09-01',
        'deadline': '2026-12-31',
    }
    ev = evaluate(STUDENT_PROFILE, stem_scheme, today=TODAY)
    course_check = next(c for c in ev['checks'] if c['key'] == 'course')
    assert course_check['met'] is True
    assert 'course' not in ev['failed']

    # Also matches explicit Computer Science and Engineering and B.Tech
    btech_scheme = {**stem_scheme, 'eligible_courses': ['B.Tech']}
    assert evaluate(STUDENT_PROFILE, btech_scheme, today=TODAY)['checks'][1]['met'] is True

    cse_scheme = {**stem_scheme, 'eligible_courses': ['Computer Science and Engineering']}
    assert evaluate(STUDENT_PROFILE, cse_scheme, today=TODAY)['checks'][1]['met'] is True


def test_scenario_2_percentage_and_income_eligibility():
    """2. Eligible student with percentage >= minimum required and income <= maximum allowed."""
    scheme = {
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['STEM-related fields'],
        'eligible_years': ['1st year'],
        'eligible_academic_years': ['2026-27'],
        'eligible_states': ['India-wide'],
        'minimum_percentage': 60,
        'maximum_income': 400000,
        'opening_date': '2026-09-01',
        'deadline': '2026-12-31',
    }
    ev = evaluate(STUDENT_PROFILE, scheme, today=TODAY)
    pct_check = next(c for c in ev['checks'] if c['key'] == 'minimum_percentage')
    inc_check = next(c for c in ev['checks'] if c['key'] == 'maximum_income')
    assert pct_check['met'] is True
    assert inc_check['met'] is True
    assert 'minimum_percentage' not in ev['failed']
    assert 'maximum_income' not in ev['failed']


def test_scenario_3_gender_restriction_excludes_male():
    """3. Ineligible student correctly excluded by explicit conditions (such as gender restrictions)."""
    # Exemplar Record 267: DXC Progressing Minds (restricted to women and transgender applicants)
    dxc_scheme = {
        'name': 'DXC Progressing Minds Scholarship for Graduation Students in STEM',
        'scholarship_type': 'STEM; undergraduate; gender-restricted',
        'eligibility_requirements': 'Woman or transgender student; undergraduate STEM-related field; minimum 60% in previous semester/year; annual family income <= INR 400,000',
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['STEM-related fields'],
        'eligible_years': ['1st year'],
        'eligible_academic_years': ['2026-27'],
        'eligible_states': ['India-wide'],
        'minimum_percentage': 60,
        'maximum_income': 400000,
        'opening_date': '2026-09-01',
        'deadline': '2026-12-31',
    }
    # Male student must be excluded
    ev_male = evaluate(STUDENT_PROFILE, dxc_scheme, today=TODAY)
    assert ev_male['status'] == 'ineligible'
    assert 'Gender' in ev_male['failed']
    gender_check = next(c for c in ev_male['checks'] if c['key'] == 'gender')
    assert gender_check['met'] is False

    # Female student must pass gender requirement
    female_profile = {**STUDENT_PROFILE, 'gender': 'Female'}
    ev_female = evaluate(female_profile, dxc_scheme, today=TODAY)
    assert 'Gender' not in ev_female['failed']
    gender_check_f = next(c for c in ev_female['checks'] if c['key'] == 'gender')
    assert gender_check_f['met'] is True


def test_scenario_4_unknown_category_is_unknown_not_failure():
    """4. Unknown category requirements not incorrectly treated as confirmed mismatches."""
    scheme_no_cat = {
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['STEM-related fields'],
        'eligible_years': ['1st year'],
        'eligible_academic_years': ['2026-27'],
        'eligible_states': ['India-wide'],
        'eligible_categories': None,
        'opening_date': '2026-09-01',
        'deadline': '2026-12-31',
    }
    ev = evaluate(STUDENT_PROFILE, scheme_no_cat, today=TODAY)
    assert 'category' not in ev['failed']
    cat_check = next(c for c in ev['checks'] if c['key'] == 'category')
    assert cat_check['met'] is None
    assert ev['status'] == 'needs_verification'

    # Procedural category string also moves to unknown/unresolved rather than hard failure
    scheme_procedural_cat = {
        **scheme_no_cat,
        'eligible_categories': ['All categories subject to merit/quota rules', 'reservation rules may apply'],
    }
    ev2 = evaluate(STUDENT_PROFILE, scheme_procedural_cat, today=TODAY)
    assert 'category' not in ev2['failed']
    cat_check2 = next(c for c in ev2['checks'] if c['key'] == 'category')
    assert cat_check2['met'] is True  # Universal category matches OBC


def test_scenario_5_missing_cgpa_and_documents_handled_safely():
    """5. Missing CGPA and document data handled according to policy without dropping valid candidates."""
    scheme = {
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['STEM-related fields'],
        'eligible_years': ['1st year'],
        'eligible_academic_years': ['2026-27'],
        'eligible_states': ['India-wide'],
        'minimum_percentage': 60,
        'minimum_cgpa': None,
        'required_documents': None,
        'opening_date': '2026-09-01',
        'deadline': '2026-12-31',
    }
    ev = evaluate(STUDENT_PROFILE, scheme, today=TODAY)
    # Passing percentage satisfies the academic criteria
    assert 'Marks' in ev['passed']
    assert 'Academic requirement' not in ev['failed']
    assert 'CGPA' not in ev['failed']


def test_scenario_6_international_student_evaluated_by_explicit_terms():
    """6. International-student eligibility evaluated according to explicit source terms."""
    base_scheme = {
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['STEM-related fields'],
        'eligible_years': ['1st year'],
        'eligible_academic_years': ['2026-27'],
        'eligible_states': ['India-wide'],
        'opening_date': '2026-09-01',
        'deadline': '2026-12-31',
    }
    # Unspecified international status: Indian national with international_student: True is NOT rejected
    ev_unspecified = evaluate(STUDENT_PROFILE, base_scheme, today=TODAY)
    assert 'international_student' not in ev_unspecified['failed']

    # Explicitly international: True matches student
    scheme_intl = {**base_scheme, 'international': True}
    ev_intl = evaluate(STUDENT_PROFILE, scheme_intl, today=TODAY)
    intl_check = next(c for c in ev_intl['checks'] if c['key'] == 'international_student')
    assert intl_check['met'] is True

    # Explicitly international: False (domestic only) excludes student with international_student: True
    scheme_domestic = {**base_scheme, 'international': False}
    ev_dom = evaluate(STUDENT_PROFILE, scheme_domestic, today=TODAY)
    intl_check_dom = next(c for c in ev_dom['checks'] if c['key'] == 'international_student')
    assert intl_check_dom['met'] is False
    assert ev_dom['status'] == 'ineligible'


def test_scenario_7_application_period_states():
    """7. Application period active, upcoming and expired states."""
    today = date(2026, 10, 29)
    # Open: start <= today <= end
    open_item = {'opening_date': '2026-09-01', 'deadline': '2026-12-31'}
    chk_open = period_check(open_item, today)
    assert chk_open['period_status'] == 'open'
    assert chk_open['met'] is True

    # Not yet open: today < start
    upcoming_item = {'opening_date': '2026-11-01', 'deadline': '2026-12-31'}
    chk_upcoming = period_check(upcoming_item, today)
    assert chk_upcoming['period_status'] == 'not_yet_open'
    assert chk_upcoming['met'] is None

    # Closed: today > end
    expired_item = {'opening_date': '2026-08-01', 'deadline': '2026-10-01'}
    chk_expired = period_check(expired_item, today)
    assert chk_expired['period_status'] == 'closed'
    assert chk_expired['met'] is None


def test_scenario_8_inactive_or_unverified_excluded_from_public(records_cleanup):
    """8. Scholarships with verified: false or active: false excluded from public recommendations."""
    with Session() as db:
        # Inactive row
        inactive_row = Scholarship(
            name='ZZ Test Inactive Award ' + uuid.uuid4().hex,
            provider='Test Board',
            description='Test software only',
            source_url='https://provider.example/inactive',
            source_type='manual_import',
            active=False,
            last_verified=datetime.now(timezone.utc),
            data={'application_url': 'https://provider.example/apply', 'education_levels': ['Undergraduate']},
        )
        # Needs review row (unverified)
        review_row = Scholarship(
            name='ZZ Test Review Award ' + uuid.uuid4().hex,
            provider='Test Board',
            description='Test software only',
            source_url='https://provider.example/review',
            source_type='manual_import',
            active=True,
            record_status='needs_review',
            data={'application_url': 'https://provider.example/apply', 'education_levels': ['Undergraduate']},
        )
        db.add(inactive_row)
        db.add(review_row)
        db.commit()
        records_cleanup.extend([inactive_row.id, review_row.id])

        visible_items = catalogue_items(db)
        visible_ids = {x['id'] for x in visible_items}
        assert inactive_row.id not in visible_ids
        assert review_row.id not in visible_ids


def test_scenario_9_eligible_scholarships_survive_ranking():
    """9. Eligible scholarships surviving ranking and result filtering."""
    fully_eligible_scheme = {
        'id': 99991,
        'name': 'Fully Eligible Test Scholarship',
        'provider': 'Test Provider',
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['B.Tech'],
        'eligible_years': ['1st year'],
        'eligible_academic_years': ['2026-27'],
        'eligible_states': ['India-wide'],
        'eligible_categories': ['OBC'],
        'minimum_percentage': 60,
        'maximum_income': 400000,
        'opening_date': '2026-09-01',
        'deadline': '2026-12-31',
        'amount_value': 50000,
        'currency': 'INR',
    }
    result = ranking.recommend(STUDENT_PROFILE, [fully_eligible_scheme], today=TODAY, use_ml=False)
    assert len(result['eligible_opportunities']) == 1
    assert result['recommendations'][0]['id'] == 99991
    assert result['recommendations'][0]['ranking']['score'] > 0


def test_scenario_10_clear_explanation_when_zero_confirmed_eligible():
    """10. Clear explanation returned when no scholarships are eligible."""
    needs_review_scheme = {
        'id': 99992,
        'name': 'Potential Match Awaiting Provider Verification',
        'provider': 'Test Provider',
        'education_levels': ['Undergraduate'],
        'eligible_courses': ['B.Tech'],
        'eligible_years': ['1st year'],
        'eligible_academic_years': ['2026-27'],
        'eligible_states': ['India-wide'],
        'eligible_categories': None,  # unrecorded
        'opening_date': '2026-09-01',
        'deadline': '2026-12-31',
    }
    result = ranking.recommend(STUDENT_PROFILE, [needs_review_scheme], today=TODAY, use_ml=False)
    assert len(result['eligible_opportunities']) == 0
    assert len(result['needs_verification']) == 1
    assert result['empty_explanation'] is not None
    assert 'No scholarships currently have all mandatory criteria confirmed' in result['empty_explanation']
    assert "Review the 'Other scholarships that may suit you' section below." in result['empty_explanation']


def test_scenario_11_diagnostics_and_privacy(records_cleanup):
    """11. Admin diagnostics exposed to admin, stripped for ordinary students."""
    student_client, student_user, student_pid = authenticated_client(app, role='student')
    admin_client, admin_user, admin_pid = authenticated_client(app, role='admin')

    # Seed one verified active scholarship in DB
    with Session() as db:
        row = Scholarship(
            name='ZZ Public Recommendation Candidate ' + uuid.uuid4().hex,
            provider='Test Provider',
            description='Test description',
            source_url='https://provider.example/source',
            source_type='manual_import',
            active=True,
            record_status='verified',
            last_verified=datetime.now(timezone.utc),
            data={
                **SCHEME,
                'application_url': 'https://provider.example/apply',
            },
        )
        row.verification_evidence = proof(row)
        db.add(row)
        db.commit()
        records_cleanup.append(row.id)

    # Student request: diagnostics stripped
    resp_student = student_client.post('/api/recommend', json=STUDENT_PROFILE)
    assert resp_student.status_code == 200
    assert 'diagnostics' not in resp_student.json

    # Admin request: diagnostics preserved
    resp_admin = admin_client.post('/api/recommend', json=STUDENT_PROFILE)
    assert resp_admin.status_code == 200
    assert 'diagnostics' in resp_admin.json
    diag_list = resp_admin.json['diagnostics']
    assert len(diag_list) > 0
    first_diag = diag_list[0]
    for key in (
        'scholarship_id', 'scholarship_name', 'status', 'active',
        'education_level_match', 'course_match', 'academic_match',
        'income_match', 'category_match', 'gender_match',
        'nationality_and_international_match', 'location_match',
        'deadline_and_cycle', 'missing_data', 'decision', 'reason'
    ):
        assert key in first_diag

    # Admin dedicated diagnostics endpoint
    resp_diag = admin_client.post('/api/admin/recommendations/diagnostics', json=STUDENT_PROFILE)
    assert resp_diag.status_code == 200
    assert 'diagnostics' in resp_diag.json

    # Student forbidden on admin diagnostics endpoint
    resp_forbidden = student_client.post('/api/admin/recommendations/diagnostics', json=STUDENT_PROFILE)
    assert resp_forbidden.status_code == 403


@pytest.fixture
def records_cleanup():
    created_ids = []
    yield created_ids
    with Session() as db:
        for sid in created_ids:
            row = db.get(Scholarship, sid)
            if row:
                db.delete(row)
        db.commit()
