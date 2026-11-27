"""
Automated Test Suite for ScholarPath Scholarship Gap Analyzer.

Implements all 23 required test scenarios:
 1. Complete student profile
 2. Incomplete student profile
 3. Student meeting every mandatory criterion
 4. Student failing academic requirements
 5. Student failing income requirements
 6. Missing eligibility information
 7. Multiple simultaneous eligibility gaps
 8. Remediable academic gaps
 9. Profile completion projection
 10. +5 percentage-point marks projection
 11. +10 percentage-point marks projection
 12. Expired scholarships excluded
 13. Closed scholarships excluded
 14. Missing scholarship deadlines
 15. Scholarship with conflicting criteria
 16. Action roadmap persistence
 17. Action completion and undo
 18. Refresh analysis
 19. Clear snapshots
 20. Student data isolation
 21. Scholarship database updates
 22. AI service failure fallback
 23. Historical application preservation
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import uuid

import pytest
from sqlalchemy import delete, select, text

from scholarship_finder.database import Session
from scholarship_finder.gap_analyzer import (
    analyze_profile_completeness,
    analyze_scholarship_gap,
    generate_ai_gap_explanation,
    generate_improvement_roadmap,
    perform_full_gap_analysis,
)
from scholarship_finder.models import (
    Application,
    GapAnalysisSnapshot,
    GapRoadmapTaskProgress,
    Profile,
    Scholarship,
    User,
)
from security_test_support import authenticated_client, test_review_proof as make_review_proof
from tests import app

FIXED_TODAY = date(2026, 11, 26)

_test_scholarship_ids: list[int] = []


@pytest.fixture(autouse=True)
def cleanup_test_records():
    """Ensure all test fixtures created in this module are removed after each test."""
    yield
    if _test_scholarship_ids:
        with Session() as db:
            for sid in list(_test_scholarship_ids):
                db.execute(text("DELETE FROM saved WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM applications WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM email_notifications WHERE scholarship_id=:s"), {"s": sid})
                db.execute(text("DELETE FROM scholarships WHERE id=:s"), {"s": sid})
            db.commit()
        _test_scholarship_ids.clear()


def make_test_scholarship(
    sid: int | None = None,
    deadline_offset: int = 30,
    active: bool = True,
    **kwargs,
) -> dict:
    if sid is None:
        sid = 96000 + len(_test_scholarship_ids) + 1
    _test_scholarship_ids.append(sid)

    deadline_dt = FIXED_TODAY + timedelta(days=deadline_offset) if deadline_offset is not None else None
    opening_dt = kwargs.get("opening_date")
    if opening_dt is None and "opening_date" not in kwargs:
        opening_dt = FIXED_TODAY - timedelta(days=30)

    deadline_str = deadline_dt.isoformat() if deadline_dt else None
    opening_str = opening_dt.isoformat() if hasattr(opening_dt, "isoformat") else str(opening_dt) if opening_dt else None

    amt_val = float(kwargs.get("award_amount_value", 50000.0))
    amt_str = kwargs.get("award_amount", f"₹{int(amt_val):,}")

    data = {
        "award_description": amt_str,
        "award_amount": amt_str,
        "award_amount_value": amt_val,
        "source_url": f"https://example.gov.in/test-{sid}",
        "eligible_years": kwargs.get("eligible_years", ["all"]),
        "eligible_academic_years": kwargs.get("eligible_academic_years", ["all"]),
        "eligible_categories": kwargs.get("eligible_categories", ["all"]),
    }
    if deadline_str:
        data["deadline"] = deadline_str
    if opening_str:
        data["opening_date"] = opening_str
    if "data" in kwargs and isinstance(kwargs["data"], dict):
        data.update(kwargs["data"])

    col_names = [
        "education_levels", "eligible_courses", "eligible_years",
        "eligible_states", "eligible_categories", "required_documents",
        "minimum_percentage", "minimum_cgpa", "cgpa_scale", "maximum_income",
    ]
    model_attrs = {}
    for c in col_names:
        if c in kwargs:
            model_attrs[c] = kwargs[c]
            data[c] = kwargs[c]

    if "eligible_years" not in model_attrs:
        model_attrs["eligible_years"] = ["all"]
    if "eligible_categories" not in model_attrs:
        model_attrs["eligible_categories"] = ["all"]
    if "eligible_genders" in kwargs:
        data["eligible_genders"] = kwargs["eligible_genders"]
    if "mandatory_conditions" in kwargs:
        data["mandatory_conditions"] = kwargs["mandatory_conditions"]
    if kwargs.get("discontinued"):
        data["discontinued"] = True
    if kwargs.get("provider_closed"):
        data["provider_closed"] = True

    row = Scholarship(
        id=sid,
        name=kwargs.get("name", f"Gap Test Scholarship #{sid}"),
        provider=kwargs.get("provider", "Test Foundation"),
        description=kwargs.get("description", "Gap analyzer test opportunity"),
        data=data,
        source_url=f"https://example.gov.in/test-{sid}",
        source_type="manual_import",
        award_amount=amt_str,
        award_amount_value=amt_val,
        award_currency="INR",
        opening_date=opening_dt,
        deadline=deadline_dt,
        record_status="verified",
        active=active,
        retrieved_at=datetime.now(timezone.utc),
        last_verified=datetime.now(timezone.utc),
        verification_evidence={
            "independently_reviewed": True,
            "review_method": "gap_test",
        },
        **model_attrs,
    )
    with Session() as db:
        existing = db.get(Scholarship, sid)
        if existing:
            db.delete(existing)
            db.flush()
        db.add(row)
        db.flush()
        row.verification_evidence = make_review_proof(row)
        db.commit()
        db.refresh(row)
        from scholarship_finder.records import as_dict
        return as_dict(row)


# ---------------------------------------------------------------------------
# 1. Complete student profile
# ---------------------------------------------------------------------------
def test_01_complete_student_profile():
    profile = {
        "name": "Arjun Sharma",
        "education_level": "Undergraduate",
        "course": "Computer Science and Engineering",
        "year_of_study": "2nd year",
        "academic_year": "2024-25",
        "percentage": 88.5,
        "annual_income": 350000,
        "state": "Karnataka",
        "gender": "Male",
        "institution": "BMS College of Engineering",
        "category": "General",
    }
    result = analyze_profile_completeness(profile)
    assert result["completeness_score"] == 100
    assert len(result["missing_fields"]) == 0
    assert result["completed_core_fields"] == result["total_core_fields"]


# ---------------------------------------------------------------------------
# 2. Incomplete student profile
# ---------------------------------------------------------------------------
def test_02_incomplete_student_profile():
    profile = {
        "name": "Priya Nair",
        "education_level": "Undergraduate",
        # course, percentage, income, state missing
    }
    result = analyze_profile_completeness(profile)
    assert result["completeness_score"] < 50
    assert "course" in result["missing_fields"]
    assert "percentage" in result["missing_fields"]
    assert "annual_income" in result["missing_fields"]
    assert len(result["recommended_updates"]) >= 3


# ---------------------------------------------------------------------------
# 3. Student meeting every mandatory criterion
# ---------------------------------------------------------------------------
def test_03_student_meeting_every_mandatory_criterion():
    profile = {
        "name": "Kavita Rao",
        "education_level": "Undergraduate",
        "course": "B.Tech Computer Science",
        "year_of_study": "1st year",
        "academic_year": "2024-25",
        "percentage": 85.0,
        "annual_income": 200000,
        "state": "Karnataka",
        "gender": "Female",
    }
    scholarship = make_test_scholarship(
        name="Karnataka Tech Fellowship",
        education_levels=["Undergraduate"],
        eligible_courses=["Computer Science Engineering"],
        eligible_states=["Karnataka"],
        eligible_genders=["Female"],
        minimum_percentage=75.0,
        maximum_income=300000.0,
    )
    res = analyze_scholarship_gap(profile, scholarship, today=FIXED_TODAY)
    assert res["category"] == "eligible"
    assert res["gap_count"] == 0
    assert res["unknown_count"] == 0
    assert "You satisfy all verified mandatory eligibility conditions" in res["ai_explanation"]


# ---------------------------------------------------------------------------
# 4. Student failing academic requirements
# ---------------------------------------------------------------------------
def test_04_student_failing_academic_requirements():
    profile = {
        "education_level": "Undergraduate",
        "course": "Mechanical Engineering",
        "percentage": 68.0,
        "annual_income": 200000,
        "state": "Karnataka",
    }
    scholarship = make_test_scholarship(
        name="Merit Mechanical Scholarship",
        education_levels=["Undergraduate"],
        eligible_courses=["Mechanical Engineering"],
        eligible_states=["Karnataka"],
        minimum_percentage=75.0,
    )
    res = analyze_scholarship_gap(profile, scholarship, today=FIXED_TODAY)
    assert res["category"] == "remediable"
    pct_gap = next(c for c in res["failed_remediable"] if c["key"] == "minimum_percentage")
    assert pct_gap["remediable"] is True
    assert pct_gap["gap_delta"] == 7.0  # 75 - 68


# ---------------------------------------------------------------------------
# 5. Student failing income requirements
# ---------------------------------------------------------------------------
def test_05_student_failing_income_requirements():
    profile = {
        "education_level": "Undergraduate",
        "course": "Civil Engineering",
        "annual_income": 600000,
        "percentage": 85.0,
        "state": "Karnataka",
    }
    scholarship = make_test_scholarship(
        name="Need-Based Low Income Grant",
        education_levels=["Undergraduate"],
        eligible_courses=["Civil Engineering"],
        eligible_states=["Karnataka"],
        maximum_income=250000.0,
    )
    res = analyze_scholarship_gap(profile, scholarship, today=FIXED_TODAY)
    assert res["category"] == "ineligible"
    inc_gap = next(c for c in res["failed_immutable"] if c["key"] == "maximum_income")
    assert inc_gap["is_immutable"] is True
    assert inc_gap["remediable"] is False


# ---------------------------------------------------------------------------
# 6. Missing eligibility information (never treated as match)
# ---------------------------------------------------------------------------
def test_06_missing_eligibility_information():
    profile = {
        "education_level": "Undergraduate",
        "course": "B.Tech",
        "percentage": 85.0,
        # annual_income is None
    }
    scholarship = make_test_scholarship(
        name="Need-Based Grant",
        maximum_income=300000.0,
    )
    res = analyze_scholarship_gap(profile, scholarship, today=FIXED_TODAY)
    income_check = next(c for c in res["criteria"] if c["key"] == "maximum_income")
    assert income_check["status"] == "UNKNOWN"
    assert income_check["met"] is None
    assert res["category"] == "potentially_eligible"


# ---------------------------------------------------------------------------
# 7. Multiple simultaneous eligibility gaps
# ---------------------------------------------------------------------------
def test_07_multiple_simultaneous_eligibility_gaps():
    profile = {
        "education_level": "Undergraduate",
        "course": "Electrical Engineering",
        "percentage": 60.0,
        "annual_income": 700000,
        "state": "Karnataka",
    }
    scholarship = make_test_scholarship(
        name="Elite Electrical Scholarship",
        education_levels=["Undergraduate"],
        eligible_courses=["Electrical Engineering"],
        eligible_states=["Karnataka"],
        minimum_percentage=80.0,
        maximum_income=300000.0,
    )
    res = analyze_scholarship_gap(profile, scholarship, today=FIXED_TODAY)
    assert res["category"] == "ineligible"
    assert len(res["failed_remediable"]) >= 1
    assert len(res["failed_immutable"]) >= 1


# ---------------------------------------------------------------------------
# 8. Remediable academic gaps
# ---------------------------------------------------------------------------
def test_08_remediable_academic_gaps():
    profile = {
        "education_level": "Undergraduate",
        "course": "B.Tech",
        "percentage": 72.0,
        "annual_income": 200000,
        "state": "Karnataka",
    }
    scholarship = make_test_scholarship(
        name="Target 75 Scholarship",
        education_levels=["Undergraduate"],
        eligible_courses=["B.Tech"],
        eligible_states=["Karnataka"],
        minimum_percentage=75.0,
    )
    res = analyze_scholarship_gap(profile, scholarship, today=FIXED_TODAY)
    assert res["category"] == "remediable"
    assert "Improve academic marks by at least 3.0 percentage points" in res["how_to_improve_eligibility"]


# ---------------------------------------------------------------------------
# 9. Profile completion projection
# ---------------------------------------------------------------------------
def test_09_profile_completion_projection():
    profile = {
        "education_level": "Undergraduate",
        # missing state & percentage
    }
    schol = make_test_scholarship(
        name="State Merit Grant",
        education_levels=["Undergraduate"],
        eligible_states=["Karnataka"],
        minimum_percentage=70.0,
    )
    full = perform_full_gap_analysis(profile, [schol], today=FIXED_TODAY)
    assert full["opportunity_expansion"]["profile_completion_potential"] >= 1


# ---------------------------------------------------------------------------
# 10. +5 percentage-point marks projection
# ---------------------------------------------------------------------------
def test_10_plus_5_percentage_point_marks_projection():
    profile = {
        "education_level": "Undergraduate",
        "course": "B.Tech",
        "percentage": 72.0,
        "state": "Karnataka",
    }
    # Requires 75.0% -> +3 points away (within 5)
    schol = make_test_scholarship(
        name="75% Target Scholarship",
        education_levels=["Undergraduate"],
        eligible_courses=["B.Tech"],
        eligible_states=["Karnataka"],
        minimum_percentage=75.0,
        award_amount_value=60000.0,
    )
    full = perform_full_gap_analysis(profile, [schol], today=FIXED_TODAY)
    exp = full["opportunity_expansion"]
    assert exp["current_marks"] == 72.0
    assert exp["marks_plus_5_target"] == 77.0
    assert exp["marks_plus_5_percent"] == 1
    assert exp["marks_plus_5_value"] == 60000.0


# ---------------------------------------------------------------------------
# 11. +10 percentage-point marks projection
# ---------------------------------------------------------------------------
def test_11_plus_10_percentage_point_marks_projection():
    profile = {
        "education_level": "Undergraduate",
        "course": "B.Tech",
        "percentage": 72.0,
        "state": "Karnataka",
    }
    # Requires 80.0% -> +8 points away (within 10, outside 5)
    schol = make_test_scholarship(
        name="80% Target Scholarship",
        education_levels=["Undergraduate"],
        eligible_courses=["B.Tech"],
        eligible_states=["Karnataka"],
        minimum_percentage=80.0,
        award_amount_value=85000.0,
    )
    full = perform_full_gap_analysis(profile, [schol], today=FIXED_TODAY)
    exp = full["opportunity_expansion"]
    assert exp["marks_plus_5_percent"] == 0
    assert exp["marks_plus_10_percent"] == 1
    assert exp["marks_plus_10_value"] == 85000.0


# ---------------------------------------------------------------------------
# 12. Expired scholarships excluded
# ---------------------------------------------------------------------------
def test_12_expired_scholarships_excluded():
    profile = {"education_level": "Undergraduate"}
    expired = make_test_scholarship(name="Past Deadline Grant", deadline_offset=-10)
    open_s = make_test_scholarship(name="Active Future Grant", deadline_offset=25)

    full = perform_full_gap_analysis(profile, [expired, open_s], today=FIXED_TODAY)
    all_evaluated = [
        s["scholarship_id"]
        for cat in full["categories"].values()
        for s in cat
    ]
    assert expired["id"] not in all_evaluated
    assert open_s["id"] in all_evaluated


# ---------------------------------------------------------------------------
# 13. Closed scholarships excluded
# ---------------------------------------------------------------------------
def test_13_closed_scholarships_excluded():
    profile = {"education_level": "Undergraduate"}
    closed = make_test_scholarship(name="Provider Closed Grant", provider_closed=True)
    open_s = make_test_scholarship(name="Standard Open Grant", deadline_offset=30)

    full = perform_full_gap_analysis(profile, [closed, open_s], today=FIXED_TODAY)
    all_evaluated = [
        s["scholarship_id"]
        for cat in full["categories"].values()
        for s in cat
    ]
    assert closed["id"] not in all_evaluated
    assert open_s["id"] in all_evaluated


# ---------------------------------------------------------------------------
# 14. Missing scholarship deadlines (retained as unknown, not fabricated)
# ---------------------------------------------------------------------------
def test_14_missing_scholarship_deadlines():
    profile = {"education_level": "Undergraduate"}
    no_dl = make_test_scholarship(name="Rolling Fellowship", deadline_offset=None)
    full = perform_full_gap_analysis(profile, [no_dl], today=FIXED_TODAY)
    all_evaluated = [
        s["scholarship_id"]
        for cat in full["categories"].values()
        for s in cat
    ]
    assert no_dl["id"] in all_evaluated


# ---------------------------------------------------------------------------
# 15. Scholarship with conflicting criteria handled safely
# ---------------------------------------------------------------------------
def test_15_scholarship_with_conflicting_criteria():
    profile = {"education_level": "Undergraduate", "cgpa": 3.8, "cgpa_scale": 4.0}
    schol = make_test_scholarship(
        name="Conflicting Scale Grant",
        minimum_cgpa=8.5,
        cgpa_scale=10.0,
    )
    res = analyze_scholarship_gap(profile, schol, today=FIXED_TODAY)
    cgpa_c = next((c for c in res["criteria"] if c["key"] == "minimum_cgpa"), None)
    assert cgpa_c is not None
    assert cgpa_c["met"] is None
    assert "grading scales differ" in cgpa_c["explanation"]


# ---------------------------------------------------------------------------
# 16. Action roadmap persistence
# ---------------------------------------------------------------------------
def test_16_action_roadmap_persistence():
    client, user, pid = authenticated_client(app, role="student")
    res = client.post("/api/gap-analyzer/roadmap/toggle", json={
        "action_key": "doc_income_certificate",
        "completed": True,
        "notes": "Verified at local SDM portal",
    })
    assert res.status_code == 200

    with Session() as db:
        row = db.scalar(
            select(GapRoadmapTaskProgress).where(
                GapRoadmapTaskProgress.profile_id == pid,
                GapRoadmapTaskProgress.action_key == "doc_income_certificate",
            )
        )
        assert row is not None
        assert row.completed is True
        assert row.notes == "Verified at local SDM portal"


# ---------------------------------------------------------------------------
# 17. Action completion and undo
# ---------------------------------------------------------------------------
def test_17_action_completion_and_undo():
    client, user, pid = authenticated_client(app, role="student")
    # 1. Complete
    res1 = client.post("/api/gap-analyzer/roadmap/toggle", json={
        "action_key": "academic_target_80_pct",
        "completed": True,
    })
    assert res1.json["completed"] is True

    # 2. Undo
    res2 = client.post("/api/gap-analyzer/roadmap/toggle", json={
        "action_key": "academic_target_80_pct",
        "completed": False,
    })
    assert res2.json["completed"] is False


# ---------------------------------------------------------------------------
# 18. Refresh analysis
# ---------------------------------------------------------------------------
def test_18_refresh_analysis():
    client, user, pid = authenticated_client(app, role="student")
    res = client.post("/api/gap-analyzer/analyze")
    assert res.status_code == 200
    assert "generated_at" in res.json
    assert "counts" in res.json


# ---------------------------------------------------------------------------
# 19. Clear snapshots
# ---------------------------------------------------------------------------
def test_19_clear_snapshots():
    client, user, pid = authenticated_client(app, role="student")
    # Create snapshot
    client.post("/api/gap-analyzer/analyze")
    # Delete snapshot history
    del_res = client.delete("/api/gap-analyzer/history")
    assert del_res.status_code == 200
    assert del_res.json["status"] == "cleared"

    with Session() as db:
        snaps = db.scalars(
            select(GapAnalysisSnapshot).where(GapAnalysisSnapshot.profile_id == pid)
        ).all()
        assert len(snaps) == 0


# ---------------------------------------------------------------------------
# 20. Student data isolation
# ---------------------------------------------------------------------------
def test_20_student_data_isolation():
    client_a, user_a, pid_a = authenticated_client(app, role="student")
    client_b, user_b, pid_b = authenticated_client(app, role="student")

    with Session() as db:
        prof_a = db.get(Profile, pid_a)
        prof_a.data = {"percentage": 92.0, "state": "Kerala"}
        prof_b = db.get(Profile, pid_b)
        prof_b.data = {"percentage": 58.0, "state": "Assam"}
        db.commit()

    res_a = client_a.get("/api/gap-analyzer/overview")
    res_b = client_b.get("/api/gap-analyzer/overview")

    assert res_a.json["opportunity_expansion"]["current_marks"] == 92.0
    assert res_b.json["opportunity_expansion"]["current_marks"] == 58.0


# ---------------------------------------------------------------------------
# 21. Scholarship database updates reflected immediately
# ---------------------------------------------------------------------------
def test_21_scholarship_database_updates():
    client, user, pid = authenticated_client(app, role="student")
    with Session() as db:
        prof = db.get(Profile, pid)
        prof.data = {
            "name": "Live Student",
            "education_level": "Undergraduate",
            "course": "B.Tech",
            "state": "Karnataka",
            "percentage": 85.0,
            "annual_income": 200000,
            "gender": "Female",
            "year_of_study": "1st year",
            "academic_year": "2024-25",
        }
        db.commit()

    # Initial overview
    res1 = client.get("/api/gap-analyzer/eligible")
    initial_count = res1.json["count"]

    # Insert a new verified matching scholarship
    new_schol = make_test_scholarship(
        name="Brand New Live Opportunity",
        education_levels=["Undergraduate"],
        eligible_courses=["B.Tech"],
        eligible_states=["Karnataka"],
        eligible_genders=["Female"],
        minimum_percentage=75.0,
        maximum_income=300000.0,
    )

    # Next analysis includes the newly inserted scholarship
    res2 = client.get("/api/gap-analyzer/eligible")
    assert res2.json["count"] == initial_count + 1


# ---------------------------------------------------------------------------
# 22. AI service failure fallback
# ---------------------------------------------------------------------------
def test_22_ai_service_failure_fallback():
    # Calling generate_ai_gap_explanation directly with no network / LLM
    text_summary = generate_ai_gap_explanation(
        profile_data={"percentage": 65.0},
        overall_summary={
            "eligible_count": 1,
            "potential_count": 3,
            "remediable_count": 5,
            "ineligible_count": 10,
            "total_open": 19,
            "completeness_score": 80,
            "missing_fields": ["annual_income"],
            "expansion": {"marks_plus_5_percent": 2, "marks_plus_10_percent": 4},
        },
    )
    assert "1 verified open scholarship" in text_summary
    assert "completeness is 80%" in text_summary
    assert "+5 percentage point marks increase" in text_summary
    assert len(text_summary) > 100


# ---------------------------------------------------------------------------
# 23. Historical application preservation
# ---------------------------------------------------------------------------
def test_23_historical_application_preservation():
    client, user, pid = authenticated_client(app, role="student")
    schol = make_test_scholarship(name="Applied Scholarship", deadline_offset=10)

    # Create an application
    with Session() as db:
        app_record = Application(
            profile_id=pid,
            scholarship_id=schol["id"],
            status="Submitted",
        )
        db.add(app_record)
        db.commit()

    # Run analysis, toggle roadmap, and clear snapshots
    client.post("/api/gap-analyzer/analyze")
    client.delete("/api/gap-analyzer/history")

    # Application MUST remain intact
    with Session() as db:
        existing_app = db.scalar(
            select(Application).where(
                Application.profile_id == pid,
                Application.scholarship_id == schol["id"],
            )
        )
        assert existing_app is not None
        assert existing_app.status == "Submitted"
