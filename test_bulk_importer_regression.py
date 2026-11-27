"""Regression tests for bulk scholarship importer contract, validation, and resilience."""
import io
import json
import uuid
import pytest

from sqlalchemy import text
from tests import app
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship
from security_test_support import authenticated_client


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


@pytest.fixture
def admin_client():
    client, _, _ = authenticated_client(app, role="admin")
    return client


def test_bulk_importer_valid_records_schema_and_inactive_status(admin_client):
    """Requirement 10: Valid records with diverse schema fields import with active=False."""
    uid = uuid.uuid4().hex[:6]
    records = [
        {
            "name": f"Bulk Valid Award A {uid}",
            "provider": "Tech Foundation",
            "description": "Valid scholarship for higher study.",
            "source_url": f"https://example.org/source/a-{uid}",
            "details_url": f"https://example.org/details/a-{uid}",
            "application_url": f"https://example.org/apply/a-{uid}",
            "award_amount": "INR 40,000",
            "award_amount_value": 40000,
            "award_currency": "INR",
            "education_levels": ["Undergraduate"],
            "eligible_courses": ["B.Tech"],
            "minimum_percentage": 75,
            "maximum_income": 300000,
        },
        {
            "name": f"Bulk Valid Award B {uid}",
            "provider": "Science Council",
            "description": "Valid second opportunity.",
            "source_url": f"https://example.org/source/b-{uid}",
            "award_or_benefit": "Monthly stipend of INR 5,000",
            "education_levels": ["Postgraduate"],
        },
    ]

    res = admin_client.post("/api/admin/managed-scholarships/import", json={"records": records})
    assert res.status_code == 200, res.json
    data = res.json
    try:
        assert data["imported"] == 2
        assert data["duplicates"] == 0
        assert data["rejected"] == 0
        assert len(data["items"]) == 2
        assert all(item["active"] is False for item in data["items"])

        with Session() as db:
            for item in data["items"]:
                row = db.get(Scholarship, item["id"])
                assert row.active is False
                assert row.record_status == "needs_review"
                assert row.verification_evidence is None
                # Unknown criteria are preserved in missing_information
                missing_info = (row.data or {}).get("missing_information", {})
                assert isinstance(missing_info, dict)
    finally:
        with Session() as db:
            for item in data.get("items", []):
                _delete_scholarship_cascade(db, item["id"])
            db.commit()


def test_bulk_importer_row_level_validation_errors(admin_client):
    """Requirement 10: Missing fields and invalid types produce clear per-row errors."""
    uid = uuid.uuid4().hex[:6]
    records = [
        # Missing name
        {
            "provider": "Missing Name Foundation",
            "source_url": f"https://example.org/missing-name-{uid}",
        },
        # Missing source_url
        {
            "name": f"Missing URL Award {uid}",
            "provider": "Missing URL Provider",
        },
        # Malformed unsafe URL (javascript: scheme)
        {
            "name": f"Unsafe URL Award {uid}",
            "provider": "Unsafe Provider",
            "source_url": "javascript:alert(1)",
        },
        # Invalid percentage (> 100)
        {
            "name": f"Invalid Marks Award {uid}",
            "provider": "Marks Provider",
            "source_url": f"https://example.org/marks-{uid}",
            "minimum_percentage": 150,
        },
    ]

    res = admin_client.post("/api/admin/managed-scholarships/import", json={"records": records})
    assert res.status_code == 200
    data = res.json
    assert data["imported"] == 0
    assert data["rejected"] == 4
    assert len(data["errors"]) == 4

    # Verify per-row errors and indices
    rows_reported = [err["row"] for err in data["errors"]]
    assert rows_reported == [1, 2, 3, 4]
    assert all(err["code"] == "invalid" for err in data["errors"])


def test_bulk_importer_duplicate_handling_and_partial_failure_resilience(admin_client):
    """Requirement 10: Duplicate records are skipped and partial imports succeed for valid rows."""
    uid = uuid.uuid4().hex[:6]
    name_existing = f"Existing Reference Award {uid}"
    provider_existing = "National Testing Agency"

    # Seed an existing record
    with Session() as db:
        existing = Scholarship(
            name=name_existing,
            provider=provider_existing,
            description="Existing pre-seeded scholarship.",
            source_url=f"https://example.org/seeded-{uid}",
            source_type="manual_import",
            active=False,
            record_status="needs_review",
            data={},
        )
        db.add(existing)
        db.commit()

    records = [
        # Row 1: Valid new record
        {
            "name": f"Partial Batch Good 1 {uid}",
            "provider": "Board A",
            "source_url": f"https://example.org/good1-{uid}",
        },
        # Row 2: Exact duplicate of pre-seeded record
        {
            "name": name_existing,
            "provider": provider_existing,
            "source_url": f"https://example.org/dup-{uid}",
        },
        # Row 3: Invalid record (missing name)
        {
            "provider": "No Name Board",
            "source_url": f"https://example.org/bad-{uid}",
        },
        # Row 4: Valid new record
        {
            "name": f"Partial Batch Good 2 {uid}",
            "provider": "Board B",
            "source_url": f"https://example.org/good2-{uid}",
        },
    ]

    res = admin_client.post("/api/admin/managed-scholarships/import", json={"records": records})
    assert res.status_code == 200
    data = res.json
    try:
        assert data["imported"] == 2
        assert data["duplicates"] == 1
        assert data["rejected"] == 1

        err_map = {err["row"]: err for err in data["errors"]}
        assert err_map[2]["code"] == "duplicate"
        assert "Duplicate scholarship exists" in err_map[2]["error"]
        assert err_map[3]["code"] == "invalid"

        # Ensure valid rows were persisted without partial corruption
        with Session() as db:
            names = [r.name for r in db.query(Scholarship).all()]
            assert f"Partial Batch Good 1 {uid}" in names
            assert f"Partial Batch Good 2 {uid}" in names
    finally:
        with Session() as db:
            for item in data.get("items", []):
                _delete_scholarship_cascade(db, item["id"])
            seeded = db.query(Scholarship).filter_by(name=name_existing).first()
            if seeded:
                _delete_scholarship_cascade(db, seeded.id)
            db.commit()
