"""Regression tests for catalogue policy immutability, publication, and route visibility."""
import copy
from datetime import datetime, timezone, date, timedelta
import uuid
import pytest
from sqlalchemy import select, text

from tests import app
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship, Profile, Saved
from scholarship_finder.catalogue_policy import (
    public_record,
    independently_reviewed,
    verification_subject_hash,
    payload,
)
from security_test_support import authenticated_client, test_review_proof as review_proof

_CREATED_IDS = []


def _delete_scholarship_cascade(db, sid):
    for tbl in [
        "scholarship_changes",
        "catalogue_management_audit",
        "saved",
        "applications",
        "notifications",
        "catalogue_audit_entries",
        "official_links",
        "official_link_audit",
        "collection_identities",
    ]:
        try:
            db.execute(text(f"DELETE FROM {tbl} WHERE scholarship_id=:sid"), {"sid": sid})
        except Exception:
            pass
    db.execute(text("DELETE FROM scholarships WHERE id=:sid"), {"sid": sid})


@pytest.fixture(autouse=True)
def cleanup_created_awards():
    yield
    if _CREATED_IDS:
        with Session() as db:
            for sid in _CREATED_IDS:
                _delete_scholarship_cascade(db, sid)
            db.commit()
        _CREATED_IDS.clear()


def _make_verified_award(db, **kwargs):
    today = date.today()
    uid = uuid.uuid4().hex[:8]
    data = {
        "education_levels": ["Undergraduate"],
        "eligible_courses": ["B.Tech"],
        "eligible_years": ["2"],
        "eligible_academic_years": ["2026-2027"],
        "eligible_states": ["All India"],
        "eligible_categories": ["All Categories"],
        "minimum_percentage": 70,
        "maximum_income": 500000,
        "opening_date": (today - timedelta(days=5)).isoformat(),
        "deadline": (today + timedelta(days=30)).isoformat(),
        "details_url": f"https://provider.example/awards/{uid}",
        "application_url": f"https://apply.example/awards/{uid}",
        "benefit": "Full academic grant fixture",
        "award_amount": "INR 50,000",
        "award_amount_value": 50000,
        "award_currency": "INR",
    }
    data.update(kwargs.pop("data_updates", {}))
    row = Scholarship(
        name=kwargs.pop("name", f"Verified Policy Test Award {uid}"),
        provider=kwargs.pop("provider", "State Higher Education Authority"),
        description=kwargs.pop("description", "Synthetic regression test award."),
        source_url=kwargs.pop("source_url", f"https://provider.example/source/{uid}"),
        source_type="manual_import",
        active=True,
        last_verified=datetime.now(timezone.utc),
        data=data,
        **kwargs,
    )
    db.add(row)
    db.flush()
    row.verification_evidence = review_proof(row)
    db.commit()
    _CREATED_IDS.append(row.id)
    return row


def test_public_record_does_not_modify_row_data():
    """Requirement 2.1: Calling public_record(row) does not modify the original row.data."""
    with Session() as db:
        row = _make_verified_award(db)
        original_data = copy.deepcopy(row.data)

        # Call public_record repeatedly
        for _ in range(5):
            assert public_record(row) is True

        assert row.data == original_data
        # Ensure payload returns an independent copy
        extracted = payload(row)
        assert extracted == original_data
        extracted["mutated_key"] = "tampered"
        assert "mutated_key" not in row.data


def test_verified_scholarship_remains_verified_after_repeated_calls():
    """Requirement 2.2: A verified scholarship remains verified after repeated public_record() calls."""
    with Session() as db:
        row = _make_verified_award(db)
        assert independently_reviewed(row) is True

        for _ in range(10):
            assert public_record(row) is True

        assert independently_reviewed(row) is True
        assert public_record(row) is True


def test_modified_subject_fails_verification():
    """Requirement 2.3: An actually modified verification subject still fails verification."""
    with Session() as db:
        row = _make_verified_award(db)
        assert independently_reviewed(row) is True

        # Tampering with name changes the subject hash
        row.name = "Tampered Name " + uuid.uuid4().hex[:6]
        assert independently_reviewed(row) is False
        assert public_record(row) is False

        # Reset name, tamper with source_url
        row = db.get(Scholarship, row.id)
        row.source_url = "https://tampered-domain.example/source"
        assert independently_reviewed(row) is False
        assert public_record(row) is False


def test_verified_approved_scholarship_visible_in_public_catalogue():
    """Requirement 2.4: A verified, approved scholarship remains visible through the public catalogue."""
    with Session() as db:
        row = _make_verified_award(db)
        sid = row.id

    client = app.test_client()
    response = client.get("/api/scholarships?per_page=50")
    assert response.status_code == 200
    items = response.json["items"]
    assert sid in [i["id"] for i in items]

    detail_api = client.get(f"/api/scholarships/{sid}")
    assert detail_api.status_code == 200
    assert detail_api.json["id"] == sid
    assert detail_api.json["name"] == row.name

    detail_page = client.get(f"/scholarships/{sid}")
    assert detail_page.status_code == 200
    assert row.name.encode() in detail_page.data


def test_unverified_rejected_deleted_records_hidden_from_public():
    """Requirement 2.5: Unverified, rejected, deleted, or otherwise non-public records remain hidden."""
    client = app.test_client()

    with Session() as db:
        # 1. Unverified candidate
        candidate = Scholarship(
            name="Unverified Candidate " + uuid.uuid4().hex[:6],
            provider="Test Provider",
            description="Pending approval",
            source_url="https://example.org/candidate",
            source_type="manual_import",
            active=False,
            record_status="needs_review",
            data={"benefit": "Pending grant"},
        )
        db.add(candidate)

        # 2. Rejected record
        rejected = Scholarship(
            name="Rejected Opportunity " + uuid.uuid4().hex[:6],
            provider="Test Provider",
            description="Rejected opportunity",
            source_url="https://example.org/rejected",
            source_type="manual_import",
            active=False,
            record_status="rejected",
            data={"benefit": "Rejected grant"},
        )
        db.add(rejected)

        # 3. Soft-deleted record
        deleted = _make_verified_award(db, name="Deleted Verified Award " + uuid.uuid4().hex[:6])
        deleted.deleted_at = datetime.now(timezone.utc)

        db.commit()
        cand_id, rej_id, del_id = candidate.id, rejected.id, deleted.id

    # None of these should appear in public catalogue
    public_items = client.get("/api/scholarships?per_page=50").json["items"]
    public_ids = [i["id"] for i in public_items]
    assert cand_id not in public_ids
    assert rej_id not in public_ids
    assert del_id not in public_ids

    # Detail routes should return 404 for unverified/rejected/deleted
    for target_id in (cand_id, rej_id, del_id):
        assert client.get(f"/api/scholarships/{target_id}").status_code == 404
        assert client.get(f"/scholarships/{target_id}").status_code == 404


def test_scholarship_facets_recommendations_and_saved_routes():
    """Requirement 2.6: Facets, recommendations, and saved behavior remain correct."""
    unique_course = "Robotics Engineering " + uuid.uuid4().hex[:6]
    with Session() as db:
        award = _make_verified_award(db, data_updates={"eligible_courses": [unique_course]})
        sid = award.id

    student_client, user, _ = authenticated_client(app, role="student")
    profile = {
        "education_level": "Undergraduate",
        "course": unique_course,
        "year_of_study": "2",
        "academic_year": "2026-2027",
        "state": "Karnataka",
        "category": "General",
        "percentage": 85,
        "cgpa": 8.5,
        "cgpa_scale": 10,
        "annual_income": 300000,
    }
    save_prof = student_client.post("/api/profile", json=profile)
    assert save_prof.status_code == 200

    # 1. Facets exposes verified record study level
    facets = student_client.get("/api/scholarships/facets").json
    assert "Undergraduate" in facets.get("study_levels", [])

    # 2. Recommendations includes verified award for matching profile
    rec_res = student_client.post("/api/recommend", json=profile)
    assert rec_res.status_code == 200
    rec_ids = [r["id"] for r in rec_res.json["recommendations"]]
    assert sid in rec_ids

    # 3. Save scholarship works for verified record
    save_res = student_client.post("/api/saved", json={"scholarship_id": sid})
    assert save_res.status_code == 200
    saved_list = student_client.get("/api/saved").json
    assert sid in [r["id"] for r in saved_list]

    # Saving a non-existent or unverified scholarship returns 404
    assert student_client.post("/api/saved", json={"scholarship_id": 999999}).status_code == 404
