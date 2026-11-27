"""Comprehensive test suite for scholarship verification status flow.

Tests:
1. Importing verified records with genuine verification checks passing -> record_status == 'verified'.
2. Importing records marked 'verified' that lack genuine evidence -> record_status == 'needs_review'.
3. Importing rejected records -> record_status == 'rejected', active == False.
4. Importing pending / review records -> record_status == 'needs_review'.
5. Filter query parameters handling casing and aliases ('Verified', 'Review', 'Rejected', etc.).
6. Admin dashboard review-counts and managed list endpoints reflect correct statuses.
7. Admin status update endpoints (PATCH /api/scholarships/<id>/status and PATCH /api/admin/scholarships/<id>/review).
8. Bulk import and manual import both preserve valid status and adhere to genuine verification checks.
"""
import io
import json
import uuid
import pytest
from sqlalchemy import text, select

from tests import app
from scholarship_finder.database import Session
from scholarship_finder.models import Scholarship
from security_test_support import authenticated_client, material_review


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
    client, user, _ = authenticated_client(app, role="admin")
    return client, user


def test_import_verified_record_with_genuine_evidence_retains_verified(admin_client):
    """A record with verification_status: 'verified' and genuine verification proof is stored as verified."""
    client, user = admin_client
    uid = uuid.uuid4().hex[:8]
    source_url = f"https://example.org/verified-award-{uid}"
    details_url = f"https://example.org/details-{uid}"

    verified_evidence = {
        "reviewer_id": user.id,
        "source_checked": True,
        "reuse_rights_confirmed": True,
        "education_eligibility_checked": True,
        "note": "Independently verified from official provider announcement page in test.",
        "evidence_url": source_url,
    }

    records = [
        {
            "name": f"Verified Engineering Award {uid}",
            "provider": "State Science Foundation",
            "description": "Annual merit award for undergraduate engineering students.",
            "source_url": source_url,
            "details_url": details_url,
            "award_amount": "INR 50,000",
            "award_amount_value": 50000,
            "award_currency": "INR",
            "education_levels": ["Undergraduate"],
            "eligible_courses": ["B.Tech"],
            "verification_status": "verified",
            "verification_evidence": verified_evidence,
            "source_checked": True,
            "reuse_rights_confirmed": True,
            "education_eligibility_checked": True,
            "verification_note": "Independently verified from official provider announcement page in test.",
            "evidence_url": source_url,
        }
    ]

    res = client.post(
        "/api/scholarships/import",
        json={"records": records, "reviewed_material": material_review(source_url)},
    )
    assert res.status_code == 200, res.json
    assert res.json["imported"] == 1

    created_id = None
    with Session() as db:
        row = db.scalar(
            select(Scholarship).where(Scholarship.name == f"Verified Engineering Award {uid}")
        )
        assert row is not None
        created_id = row.id
        assert row.record_status == "verified"
        assert row.last_verified is not None
        assert row.verification_evidence is not None
        assert row.verification_evidence.get("source_checked") is True
        assert "subject_hash" in row.verification_evidence

    try:
        # Check that admin review list returns it under verified
        res_ver = client.get(f"/api/admin/scholarships?status=verified&q=Verified+Engineering+Award+{uid}")
        assert res_ver.status_code == 200
        ids = [item["id"] for item in res_ver.json["items"]]
        assert created_id in ids

        # Check review counts include it in verified
        res_counts = client.get("/api/admin/scholarships/review-counts")
        assert res_counts.status_code == 200
        assert res_counts.json["verified"] >= 1
    finally:
        if created_id:
            with Session() as db:
                _delete_scholarship_cascade(db, created_id)
                db.commit()


def test_import_unverified_record_marked_verified_stays_in_review(admin_client):
    """A record with verification_status: 'verified' but missing genuine verification checks remains in review."""
    client, _ = admin_client
    uid = uuid.uuid4().hex[:8]
    source_url = f"https://example.org/unverified-claim-{uid}"

    # Missing award / benefit and missing genuine verification evidence
    records = [
        {
            "name": f"Unverified Claim Award {uid}",
            "provider": "Unverified Provider",
            "description": "Award claiming verified status without evidence.",
            "source_url": source_url,
            "verification_status": "verified",
            # No verification_evidence dict and no verification_note
        }
    ]

    res = client.post(
        "/api/scholarships/import",
        json={"records": records, "reviewed_material": material_review(source_url)},
    )
    assert res.status_code == 200, res.json
    assert res.json["imported"] == 1

    created_id = None
    with Session() as db:
        row = db.scalar(
            select(Scholarship).where(Scholarship.name == f"Unverified Claim Award {uid}")
        )
        assert row is not None
        created_id = row.id
        # Must NOT be marked verified; must stay in needs_review
        assert row.record_status == "needs_review"
        assert row.verification_evidence is None
        assert row.last_verified is None

    try:
        # Appears in review queue
        res_rev = client.get(f"/api/admin/scholarships?status=needs_review&q={uid}")
        assert res_rev.status_code == 200
        ids = [item["id"] for item in res_rev.json["items"]]
        assert created_id in ids

        # Does NOT appear in verified filter
        res_ver = client.get(f"/api/admin/scholarships?status=verified&q={uid}")
        ids_ver = [item["id"] for item in res_ver.json["items"]]
        assert created_id not in ids_ver
    finally:
        if created_id:
            with Session() as db:
                _delete_scholarship_cascade(db, created_id)
                db.commit()


def test_import_rejected_record_stored_as_rejected(admin_client):
    """A record with verification_status: 'rejected' is stored as rejected and not overwritten with review."""
    client, _ = admin_client
    uid = uuid.uuid4().hex[:8]
    source_url = f"https://example.org/rejected-source-{uid}"

    records = [
        {
            "name": f"Rejected Fraudulent Award {uid}",
            "provider": "Suspicious Foundation",
            "description": "Disqualified commercial scheme.",
            "source_url": source_url,
            "award_amount": "INR 10,000",
            "award_amount_value": 10000,
            "award_currency": "INR",
            "verification_status": "rejected",
        }
    ]

    res = client.post(
        "/api/scholarships/import",
        json={"records": records, "reviewed_material": material_review(source_url)},
    )
    assert res.status_code == 200, res.json
    assert res.json["imported"] == 1

    created_id = None
    with Session() as db:
        row = db.scalar(
            select(Scholarship).where(Scholarship.name == f"Rejected Fraudulent Award {uid}")
        )
        assert row is not None
        created_id = row.id
        assert row.record_status == "rejected"
        assert row.active is False

    try:
        # Appears under rejected status
        res_rej = client.get("/api/admin/scholarships?status=rejected")
        assert res_rej.status_code == 200
        ids = [item["id"] for item in res_rej.json["items"]]
        assert created_id in ids

        # Does NOT appear under needs_review or verified
        res_rev = client.get("/api/admin/scholarships?status=needs_review")
        assert created_id not in [item["id"] for item in res_rev.json["items"]]
    finally:
        if created_id:
            with Session() as db:
                _delete_scholarship_cascade(db, created_id)
                db.commit()


def test_import_pending_record_stored_as_needs_review(admin_client):
    """A record with verification_status: 'pending' or 'review' is stored as needs_review."""
    client, _ = admin_client
    uid = uuid.uuid4().hex[:8]
    source_url = f"https://example.org/pending-source-{uid}"

    records = [
        {
            "name": f"Pending Curation Award {uid}",
            "provider": "State Department of Higher Education",
            "description": "Scholarship awaiting review by administrator.",
            "source_url": source_url,
            "award_amount": "INR 25,000",
            "award_amount_value": 25000,
            "award_currency": "INR",
            "verification_status": "pending",
        }
    ]

    res = client.post(
        "/api/scholarships/import",
        json={"records": records, "reviewed_material": material_review(source_url)},
    )
    assert res.status_code == 200, res.json
    assert res.json["imported"] == 1

    created_id = None
    with Session() as db:
        row = db.scalar(
            select(Scholarship).where(Scholarship.name == f"Pending Curation Award {uid}")
        )
        assert row is not None
        created_id = row.id
        assert row.record_status == "needs_review"

    try:
        res_rev = client.get(f"/api/admin/scholarships?status=needs_review&q={uid}")
        assert res_rev.status_code == 200
        assert created_id in [item["id"] for item in res_rev.json["items"]]
    finally:
        if created_id:
            with Session() as db:
                _delete_scholarship_cascade(db, created_id)
                db.commit()


def test_status_filtering_casing_and_aliases(admin_client):
    """Test that query parameters handle casing ('Verified', 'Review', 'Rejected') and alias names."""
    client, _ = admin_client
    uid = uuid.uuid4().hex[:8]

    # Create one of each status directly for isolated filtering test
    with Session() as db:
        s_ver = Scholarship(
            name=f"Filter Test Verified {uid}",
            provider="Provider V",
            description="Verified description.",
            source_url=f"https://example.org/v-{uid}",
            source_type="admin_database",
            record_status="verified",
            active=False,
        )
        s_rev = Scholarship(
            name=f"Filter Test Review {uid}",
            provider="Provider R",
            description="Review description.",
            source_url=f"https://example.org/r-{uid}",
            source_type="admin_database",
            record_status="needs_review",
            active=False,
        )
        s_rej = Scholarship(
            name=f"Filter Test Rejected {uid}",
            provider="Provider X",
            description="Rejected description.",
            source_url=f"https://example.org/x-{uid}",
            source_type="admin_database",
            record_status="rejected",
            active=False,
        )
        db.add_all([s_ver, s_rev, s_rej])
        db.commit()
        ver_id, rev_id, rej_id = s_ver.id, s_rev.id, s_rej.id

    try:
        # 1. status=Verified (capitalized)
        res = client.get("/api/admin/scholarships?status=Verified")
        ids = [item["id"] for item in res.json["items"]]
        assert ver_id in ids
        assert rev_id not in ids
        assert rej_id not in ids

        # 2. verification_status=verified
        res = client.get("/api/admin/scholarships?verification_status=verified")
        ids = [item["id"] for item in res.json["items"]]
        assert ver_id in ids
        assert rev_id not in ids

        # 3. status=Review (alias for needs_review)
        res = client.get("/api/admin/scholarships?status=Review")
        ids = [item["id"] for item in res.json["items"]]
        assert rev_id in ids
        assert ver_id not in ids
        assert rej_id not in ids

        # 4. status=under_review / pending
        res = client.get("/api/admin/scholarships?status=pending")
        ids = [item["id"] for item in res.json["items"]]
        assert rev_id in ids

        # 5. status=Rejected (capitalized)
        res = client.get("/api/admin/scholarships?status=Rejected")
        ids = [item["id"] for item in res.json["items"]]
        assert rej_id in ids
        assert ver_id not in ids
        assert rev_id not in ids

        # 6. Managed scholarships endpoint with status filter
        res = client.get(f"/api/admin/managed-scholarships?status=verified&q={uid}")
        ids = [item["id"] for item in res.json["items"]]
        assert ver_id in ids
        assert rev_id not in ids

        res = client.get(f"/api/admin/managed-scholarships?status=needs_review&q={uid}")
        ids = [item["id"] for item in res.json["items"]]
        assert rev_id in ids
        assert ver_id not in ids

        res = client.get(f"/api/admin/managed-scholarships?status=rejected&q={uid}")
        ids = [item["id"] for item in res.json["items"]]
        assert rej_id in ids
        assert ver_id not in ids
    finally:
        with Session() as db:
            for sid in [ver_id, rev_id, rej_id]:
                _delete_scholarship_cascade(db, sid)
            db.commit()


def test_bulk_import_with_verification_status(admin_client):
    """Test bulk import (/api/admin/managed-scholarships/import) retains status and evaluates evidence."""
    client, user = admin_client
    uid = uuid.uuid4().hex[:8]

    records = [
        {
            "name": f"Bulk Verified Award {uid}",
            "provider": "Tech Foundation",
            "description": "Scholarship with genuine verification evidence.",
            "source_url": f"https://example.org/bulk-source-{uid}",
            "award_amount": "INR 30,000",
            "award_amount_value": 30000,
            "award_currency": "INR",
            "verification_status": "verified",
            "verification_evidence": {
                "reviewer_id": user.id,
                "source_checked": True,
                "reuse_rights_confirmed": True,
                "education_eligibility_checked": True,
                "note": "Independently verified from official provider source in test.",
                "evidence_url": f"https://example.org/bulk-source-{uid}",
            },
        },
        {
            "name": f"Bulk Rejected Award {uid}",
            "provider": "Spam Board",
            "description": "Invalid commercial entry.",
            "source_url": f"https://example.org/bulk-spam-{uid}",
            "award_amount": "INR 5,000",
            "award_amount_value": 5000,
            "award_currency": "INR",
            "verification_status": "rejected",
        },
        {
            "name": f"Bulk Pending Award {uid}",
            "provider": "Open Education Org",
            "description": "Scholarship awaiting review.",
            "source_url": f"https://example.org/bulk-pending-{uid}",
            "award_amount": "INR 15,000",
            "award_amount_value": 15000,
            "award_currency": "INR",
            "verification_status": "pending",
        },
    ]

    res = client.post("/api/admin/managed-scholarships/import", json={"records": records})
    assert res.status_code == 200, res.json
    assert res.json["imported"] == 3

    item_ids = [item["id"] for item in res.json["items"]]
    try:
        with Session() as db:
            row_ver = db.get(Scholarship, item_ids[0])
            row_rej = db.get(Scholarship, item_ids[1])
            row_pen = db.get(Scholarship, item_ids[2])

            assert row_ver.record_status == "verified"
            assert row_ver.verification_evidence is not None

            assert row_rej.record_status == "rejected"
            assert row_rej.active is False

            assert row_pen.record_status == "needs_review"
    finally:
        with Session() as db:
            for sid in item_ids:
                _delete_scholarship_cascade(db, sid)
            db.commit()


def test_admin_update_scholarship_status(admin_client):
    """Test updating status through the admin interface via PATCH /api/scholarships/<id>/status."""
    client, user = admin_client
    uid = uuid.uuid4().hex[:8]

    with Session() as db:
        row = Scholarship(
            name=f"Status Update Award {uid}",
            provider="Provider SU",
            description="Scholarship to test status updates.",
            source_url=f"https://example.org/su-{uid}",
            source_type="admin_database",
            record_status="needs_review",
            active=False,
            data={
                "award_amount": "INR 10,000",
                "award_amount_value": 10000,
                "award_currency": "INR",
            },
        )
        db.add(row)
        db.commit()
        sid = row.id

    try:
        # 1. Update to Rejected
        res = client.patch(
            f"/api/scholarships/{sid}/status",
            json={
                "status": "Rejected",
                "review_note": "Software test reject decision note of at least twenty characters.",
            },
        )
        assert res.status_code == 200, res.json
        assert res.json["record_status"] == "rejected"

        with Session() as db:
            r = db.get(Scholarship, sid)
            assert r.record_status == "rejected"

        # 2. Update to Verified (with required review fields)
        res = client.patch(
            f"/api/scholarships/{sid}/status",
            json={
                "status": "Verified",
                "review_note": "Independent verification completed with valid official source details.",
                "evidence_url": f"https://example.org/su-{uid}",
                "source_checked": True,
                "reuse_rights_confirmed": True,
                "education_eligibility_checked": True,
            },
        )
        assert res.status_code == 200, res.json
        assert res.json["record_status"] == "verified"

        with Session() as db:
            r = db.get(Scholarship, sid)
            assert r.record_status == "verified"
            assert r.verification_evidence is not None

        # 3. Restore to needs_review
        res = client.patch(
            f"/api/scholarships/{sid}/status",
            json={
                "status": "needs_review",
                "review_note": "Returning scholarship back to review queue for further checks.",
            },
        )
        assert res.status_code == 200, res.json
        assert res.json["record_status"] == "needs_review"

        with Session() as db:
            r = db.get(Scholarship, sid)
            assert r.record_status == "needs_review"
    finally:
        with Session() as db:
            _delete_scholarship_cascade(db, sid)
            db.commit()
