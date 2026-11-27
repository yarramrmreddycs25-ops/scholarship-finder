"""Test suite verifying the 50+ fully researched and verified scholarships dataset.

Requirements covered:
1. At least 50 unique qualifying scholarships loaded from scholarships_verified_54.json.
2. Complete data fields: identity, provider, description, URLs, award amounts/benefits,
   education levels, eligible courses/states/categories, minimum %/CGPA, maximum income.
3. Genuine verification evidence adhering to all backend checks (source_checked, reuse_rights,
   note >= 20 chars, valid safe evidence URL, valid subject hash).
4. Full import into catalogue preserves record_status = 'verified' and active = False.
5. Inactive verified scholarships appear in Admin Verified filters but NOT in public listings
   or public recommendations.
6. Idempotent import: re-importing identical records detects duplicates without corrupting state.
7. Verification evidence passes cryptographic verification_subject_hash checks.
"""
import json
from pathlib import Path
import pytest
from sqlalchemy import select

from tests import app
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship
from scholarship_finder.catalogue_policy import (
    blocker,
    public_record,
    independently_reviewed,
    verification_subject_hash,
    valid_evidence_url,
)
from scholarship_finder.eligibility import record_validation
from scholarship_finder.managed_catalogue import bulk_import, normalize_input
from scholarship_finder.official_links import safe_url
from security_test_support import authenticated_client


DATASET_PATH = Path(__file__).resolve().parent / "scholarships_verified_54.json"


@pytest.fixture
def dataset():
    assert DATASET_PATH.exists(), f"Dataset file missing at {DATASET_PATH}"
    with open(DATASET_PATH, encoding="utf-8") as f:
        data = json.load(f)
    assert isinstance(data, list)
    return data


@pytest.fixture
def admin_client():
    client, user, _ = authenticated_client(app, role="admin")
    return client, user


def test_dataset_contains_at_least_50_scholarships(dataset):
    """The researched dataset must contain at least 50 scholarships."""
    assert len(dataset) >= 50, f"Expected >= 50 scholarships, got {len(dataset)}"


def test_dataset_fields_and_integrity(dataset):
    """Every scholarship in the dataset must satisfy all data validation requirements."""
    seen_names = set()
    seen_urls = set()

    for idx, item in enumerate(dataset, start=1):
        name = item.get("name")
        assert name and len(name.strip()) >= 4, f"Row {idx} invalid name: {name}"
        assert name not in seen_names, f"Row {idx} duplicate name: {name}"
        seen_names.add(name)

        # Provider and description
        assert item.get("provider"), f"Row {idx} ({name}) missing provider"
        assert len(item.get("description", "").strip()) >= 20, f"Row {idx} ({name}) description too short"

        # URLs
        for url_key in ("source_url", "details_url", "application_url"):
            url = item.get(url_key)
            if url:
                assert safe_url(url), f"Row {idx} ({name}) {url_key} not safe: {url}"

        # Award and benefits
        assert item.get("award_amount"), f"Row {idx} ({name}) missing award_amount"
        assert item.get("award_currency") in ("INR", "USD", "GBP", "EUR"), f"Row {idx} ({name}) invalid currency"
        val = item.get("award_amount_value")
        if val is not None:
            assert isinstance(val, (int, float)) and val > 0, f"Row {idx} ({name}) invalid award_amount_value: {val}"

        # Eligibility lists
        assert isinstance(item.get("education_levels"), list) and len(item["education_levels"]) >= 1, f"Row {idx} ({name}) missing education_levels"
        assert isinstance(item.get("eligible_courses"), list) and len(item["eligible_courses"]) >= 1, f"Row {idx} ({name}) missing eligible_courses"
        assert isinstance(item.get("eligible_states"), list) and len(item["eligible_states"]) >= 1, f"Row {idx} ({name}) missing eligible_states"
        assert isinstance(item.get("eligible_categories"), list) and len(item["eligible_categories"]) >= 1, f"Row {idx} ({name}) missing eligible_categories"

        # Percentage and CGPA
        pct = item.get("minimum_percentage")
        if pct is not None:
            assert 0 <= pct <= 100, f"Row {idx} ({name}) minimum_percentage {pct} out of range"
        cgpa = item.get("minimum_cgpa")
        scale = item.get("cgpa_scale")
        if cgpa is not None:
            assert scale is not None and cgpa <= scale, f"Row {idx} ({name}) cgpa {cgpa} exceeds scale {scale}"

        # No blocker
        assert blocker(item) is None, f"Row {idx} ({name}) blocked by blocker()"

        # record_validation
        rec_val = record_validation(item, check_urls=False)
        assert rec_val["valid"], f"Row {idx} ({name}) record_validation failed: {rec_val}"

        # Verification evidence
        evidence = item.get("verification_evidence")
        assert isinstance(evidence, dict), f"Row {idx} ({name}) missing verification_evidence dict"
        assert evidence.get("source_checked") is True, f"Row {idx} ({name}) source_checked not True"
        assert evidence.get("reuse_rights_confirmed") is True, f"Row {idx} ({name}) reuse_rights_confirmed not True"
        assert evidence.get("education_eligibility_checked") is True, f"Row {idx} ({name}) education_eligibility_checked not True"
        note = evidence.get("note", "")
        assert isinstance(note, str) and len(note.strip()) >= 20, f"Row {idx} ({name}) verification note < 20 chars"
        assert valid_evidence_url(evidence.get("evidence_url")), f"Row {idx} ({name}) invalid evidence_url"


def test_bulk_import_and_verification_status(dataset):
    """Importing the dataset preserves record_status = 'verified' and active = False."""
    res = bulk_import(dataset, "admin:system-test")
    assert res["rejected"] == 0, f"Bulk import had rejected items: {res['errors']}"
    assert res["imported"] == len(dataset), f"Expected {len(dataset)} imported, got {res['imported']}"

    # Verify rows in database
    with Session() as db:
        imported_names = [item["name"] for item in dataset]
        rows = db.scalars(select(Scholarship).where(Scholarship.name.in_(imported_names))).all()
        assert len(rows) == len(dataset)

        for row in rows:
            assert row.record_status == "verified", f"Row {row.name} has status {row.record_status}"
            assert row.active is False, f"Row {row.name} should be inactive (active: False)"
            assert row.last_verified is not None, f"Row {row.name} missing last_verified timestamp"
            assert isinstance(row.verification_evidence, dict), f"Row {row.name} missing verification_evidence"
            assert row.verification_evidence.get("subject_hash") == verification_subject_hash(row), (
                f"Row {row.name} subject hash mismatch"
            )
            assert independently_reviewed(row) is True, f"Row {row.name} failed independently_reviewed()"
            # Public visibility check: inactive records are NOT public_record
            assert public_record(row) is False, f"Row {row.name} must not be publicly visible while active=False"


def test_idempotent_import_rejects_duplicates(dataset):
    """Re-importing the same dataset must be idempotent without creating duplicate rows."""
    res = bulk_import(dataset, "admin:system-test")
    assert res["imported"] == 0, "Second import should import 0 new rows"
    assert res["duplicates"] == len(dataset), f"Expected {len(dataset)} duplicates, got {res['duplicates']}"


def test_inactive_verified_scholarships_visibility(admin_client, dataset):
    """Admin verified filters show the imported records, but public API does NOT list them."""
    client, _ = admin_client

    sample_name = dataset[0]["name"]

    # 1. Admin review queue under status=verified
    res_admin = client.get(f"/api/admin/scholarships?status=verified&q={sample_name}")
    assert res_admin.status_code == 200
    data_admin = res_admin.get_json()
    assert any(s["name"] == sample_name for s in data_admin["items"]), (
        f"Admin review endpoint did not return {sample_name}"
    )

    # 2. Admin managed scholarships under status=verified
    res_managed = client.get(f"/api/admin/managed-scholarships?status=verified&q={sample_name}")
    assert res_managed.status_code == 200
    data_managed = res_managed.get_json()
    assert any(s["name"] == sample_name for s in data_managed["items"]), (
        f"Admin managed endpoint did not return {sample_name}"
    )

    # 3. Public scholarship list must NOT return the inactive record
    res_pub = client.get(f"/api/scholarships?q={sample_name}")
    assert res_pub.status_code == 200
    data_pub = res_pub.get_json()
    scholarships_pub = data_pub.get("scholarships", [])
    assert not any(s["name"] == sample_name for s in scholarships_pub), (
        f"Public catalogue must not expose inactive verified scholarship {sample_name}"
    )

    # 4. Review counts should report at least len(dataset) verified records
    res_counts = client.get("/api/admin/scholarships/review-counts")
    assert res_counts.status_code == 200
    counts = res_counts.get_json()
    assert counts.get("verified", 0) >= len(dataset), f"Expected >= {len(dataset)} verified in review counts"
