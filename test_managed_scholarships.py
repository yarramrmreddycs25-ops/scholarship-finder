"""Software-only tests for database-backed admin CRUD; data is synthetic."""

import csv
import hashlib
import io
import json
import uuid

from sqlalchemy import select, text

from tests import app
from security_test_support import authenticated_client
from scholarship_finder.database import Session
from scholarship_finder.models import Application, CatalogueManagementAudit, Notification, Profile, Saved, Scholarship, ScholarshipChange


def record(name=None, **extra):
    name = name or "Software regression scholarship " + uuid.uuid4().hex[:10]
    token = hashlib.sha256(name.encode()).hexdigest()[:16]
    return {
        "name": name,
        "provider": "Synthetic test provider",
        "description": "Synthetic software test data only; not a real opportunity.",
        "award_amount": "Published fixture amount",
        "eligible_courses": ["Computer Science"],
        "minimum_percentage": 70,
        "source_url": f"https://example.org/announcements/{token}",
        "details_url": f"https://example.org/scholarships/{token}",
        "application_url": f"https://example.org/apply/{token}",
        "active": True,
        "source_checked": True,
        "education_eligibility_checked": True,
        "reuse_rights_confirmed": True,
        "evidence_url": "https://example.org/scholarships/fixture-award",
        "verification_note": "Synthetic verification evidence used only by this isolated software test.",
        **extra,
    }


def test_admin_direct_crud_publishes_only_after_valid_evidence_and_logs_backup():
    admin, _, _ = authenticated_client(app)
    anon = app.test_client()
    assert anon.get("/api/admin/managed-scholarships").status_code == 401
    student, _, student_profile_id = authenticated_client(app, "student")
    assert student.get("/api/admin/managed-scholarships").status_code == 403
    created = admin.post("/api/admin/managed-scholarships", json=record())
    assert created.status_code == 201, created.json
    item = created.json["item"]
    sid = item["id"]
    assert item["active"] is True and item["record_status"] == "verified"
    assert item["minimum_percentage"] == 70
    assert created.json["backup"]
    assert sid in [x["id"] for x in anon.get("/api/scholarships").json["items"]]

    detail = admin.get(f"/api/admin/managed-scholarships/{sid}").json
    assert detail["history"][-1]["operation"] == "create"
    assert detail["history"][-1]["backup_path"] == created.json["backup"]
    changed = record(name=item["name"], description="Corrected fixture detail for software update check.", active=True)
    changed["source_checked"] = changed["reuse_rights_confirmed"] = True
    changed["education_eligibility_checked"] = True
    changed["verification_note"] = "Rechecked synthetic source fixture and reuse terms for software test."
    updated = admin.put(f"/api/admin/managed-scholarships/{sid}", json=changed)
    assert updated.status_code == 200, updated.json
    assert updated.json["item"]["description"].startswith("Corrected fixture")
    assert len(admin.get(f"/api/admin/managed-scholarships/{sid}").json["history"]) == 2

    # 1. Verification of dependent records: attach saved, notification, and application
    with Session() as db:
        profile = db.get(Profile, student_profile_id)
        assert profile is not None
        keep = Scholarship(name="Unrelated retained software award", provider="Retained provider",
                           description="Unrelated user-data preservation fixture.", source_url="https://example.org/keep",
                           record_status="needs_review", active=False)
        db.add(keep)
        db.flush()
        keep_id = keep.id
        db.add(Saved(profile_id=profile.id, scholarship_id=keep_id))
        db.add(Saved(profile_id=profile.id, scholarship_id=sid))
        db.add(Notification(profile_id=profile.id, scholarship_id=sid, message="Scholarship alert"))
        db.add(Application(profile_id=profile.id, scholarship_id=sid, status="Started"))
        db.commit()

    # Unauthorized requests rejected (requirement 7)
    assert anon.delete(f"/api/admin/managed-scholarships/{sid}").status_code == 401
    assert student.delete(f"/api/admin/managed-scholarships/{sid}").status_code == 403

    # CSRF protection works (requirement 8)
    assert admin.delete(f"/api/admin/managed-scholarships/{sid}", headers={"X-CSRFToken": "invalid"}).status_code == 400

    # Genuine permanent deletion executed by admin
    removed = admin.delete(f"/api/admin/managed-scholarships/{sid}")
    assert removed.status_code == 200
    assert removed.json["deleted"] is True
    assert removed.json["permanent"] is True

    # 1. Scholarship is genuinely absent from SQLite after deletion (requirement 1)
    with Session() as db:
        assert db.get(Scholarship, sid) is None

    # 2. Dependent scholarship-specific records handled correctly (requirement 2)
    with Session() as db:
        # Saved and notifications for deleted scholarship were removed (no orphan FKs)
        assert db.scalar(select(Saved.id).where(Saved.scholarship_id == sid)) is None
        assert db.scalar(select(Notification.id).where(Notification.scholarship_id == sid)) is None
        # Unrelated records and student accounts remain intact (requirement 3)
        assert db.scalar(select(Saved.id).where(Saved.scholarship_id == keep_id)) is not None
        assert db.get(Profile, student_profile_id) is not None
        # Relevant student application history preserved with detached scholarship FK
        application = db.scalar(select(Application).where(Application.profile_id == student_profile_id))
        assert application is not None and application.status == "Started"
        assert application.scholarship_id is None and application.deleted_scholarship_id == sid

        # Operational tables cleaned up
        assert db.scalar(select(ScholarshipChange.id).where(ScholarshipChange.scholarship_id == sid)) is None

        # Minimal deletion event preserved; detailed content removed (requirement 2 & section 2)
        audit_events = db.scalars(
            select(CatalogueManagementAudit).where(CatalogueManagementAudit.scholarship_id == sid)
        ).all()
        assert len(audit_events) == 1
        assert audit_events[0].operation == "permanent_delete"
        ref_data = audit_events[0].before_state if isinstance(audit_events[0].before_state, dict) else json.loads(audit_events[0].before_state)
        assert ref_data["deleted_scholarship_id"] == sid
        assert "name" not in ref_data and "data" not in ref_data

        # No foreign-key violations occur and SQLite integrity is ok (requirement 10)
        assert db.execute(text("PRAGMA integrity_check")).scalar() == "ok"
        assert db.execute(text("PRAGMA foreign_key_check")).fetchall() == []

    # 4. Deleted scholarship does not appear in public catalogue (requirement 4)
    assert sid not in [x["id"] for x in anon.get("/api/scholarships").json["items"]]
    assert anon.get(f"/api/scholarships/{sid}").status_code == 404

    # 5. Deleted scholarship does not appear in recommendations (requirement 5)
    recommendations = student.get("/api/recommend").json
    assert sid not in {entry["id"] for group in ("eligible_opportunities", "needs_verification", "ineligible") for entry in recommendations.get(group, [])}

    # 6. Deleted scholarship does not appear in admin review queues (requirement 6)
    assert sid not in {item["id"] for item in admin.get("/api/admin/managed-scholarships", query_string={"q": item["name"]}).json["items"]}
    assert sid not in {item["id"] for item in admin.get("/api/admin/scholarships", query_string={"q": item["name"]}).json["items"]}
    assert sid not in {item["id"] for item in admin.get("/api/admin/managed-scholarships").json["items"]}

    # 7. Repeated deletion handled safely with 404 (requirement 9)
    assert admin.delete(f"/api/admin/managed-scholarships/{sid}").status_code == 404

    # 8. Restore endpoint removed (returns 404)
    assert admin.post(f"/api/admin/managed-scholarships/{sid}/restore").status_code == 404


def test_invalid_unknown_and_unsafe_values_do_not_publish():
    admin, _, _ = authenticated_client(app)
    invalid = record(name="About Us", details_url="https://example.org/about")
    response = admin.post("/api/admin/managed-scholarships", json=invalid)
    assert response.status_code == 400
    invalid = record(name="Unknown CGPA scale fixture")
    invalid.update(minimum_cgpa=7.5, cgpa_scale=None)
    assert admin.post("/api/admin/managed-scholarships", json=invalid).status_code == 400
    invalid = record(name="Unsafe application URL fixture", application_url="javascript:alert(1)")
    assert admin.post("/api/admin/managed-scholarships", json=invalid).status_code == 400
    unverified = record(name="Inactive incomplete fixture", active=False, source_checked=False, reuse_rights_confirmed=False)
    created = admin.post("/api/admin/managed-scholarships", json=unverified)
    assert created.status_code == 201, created.json
    assert created.json["item"]["active"] is False
    assert created.json["item"]["record_status"] == "needs_review"
    assert created.json["item"]["application_url"]
    assert created.json["item"]["verification_status"] == "unverified"
    assert created.json["item"]["id"] not in [x["id"] for x in app.test_client().get("/api/scholarships").json["items"]]


def test_distinct_named_tracks_can_share_a_guideline_pdf():
    admin, _, _ = authenticated_client(app)
    token=uuid.uuid4().hex
    shared='https://example.org/guidelines/'+token+'.pdf'
    first=record(name='First named software scholarship '+token,details_url=shared,active=False)
    second=record(name='Second named software scholarship '+token,details_url=shared,active=False)
    assert admin.post('/api/admin/managed-scholarships',json=first).status_code==201
    assert admin.post('/api/admin/managed-scholarships',json=second).status_code==201
    assert admin.post('/api/admin/managed-scholarships',json=first).status_code==409


def test_malformed_legacy_record_remains_visible_with_repair_reason():
    admin, _, _ = authenticated_client(app)
    name='Malformed retained software scholarship '+uuid.uuid4().hex
    with Session() as db:
        row=Scholarship(name=name,provider='Offline software board',description='Synthetic malformed legacy-field test.',
                        source_url='https://example.org/award',record_status='needs_review',active=False,
                        data={'minimum_cgpa':8,'cgpa_scale':None})
        db.add(row);db.commit()
    response=admin.get('/api/admin/managed-scholarships',query_string={'q':name})
    assert response.status_code==200
    assert len(response.json['items'])==1
    assert any('cgpa_scale' in reason for reason in response.json['items'][0]['activation_reasons'])


def test_activation_allows_unpublished_optional_fields_but_requires_education_review():
    admin, _, _ = authenticated_client(app)
    optional_unknowns = record(name="Optional fields software validation scholarship")
    for key in ("application_url", "award_amount_value", "deadline", "maximum_income",
                "minimum_percentage", "eligible_states", "eligible_categories", "required_documents"):
        optional_unknowns[key] = None
    optional_unknowns["education_levels"] = ["Undergraduate"]
    optional_unknowns["education_eligibility_checked"] = True
    created = admin.post("/api/admin/managed-scholarships", json=optional_unknowns)
    assert created.status_code == 201, created.json
    item = created.json["item"]
    assert item["active"] is True and item["application_url"] is None
    assert item["missing_information"]["application_url"] == "not_published"

    missing_review = record(name="Education confirmation required software fixture")
    missing_review.pop("education_eligibility_checked")
    response = admin.post("/api/admin/managed-scholarships", json=missing_review)
    assert response.status_code == 400
    assert "education eligibility" in response.json["error"].lower()


def test_minimum_evidence_allows_homepage_and_all_optional_criteria_unknown():
    admin, _, _ = authenticated_client(app)
    item = record(name="Four year merit scholarship")
    item.update(provider="", description="", source_url="https://example.org/", details_url=None,
                application_url=None, eligible_courses=None, minimum_percentage=None,
                eligible_categories=None, eligible_states=None, opening_date=None,
                deadline=None, maximum_income=None, academic_year=None)
    created = admin.post("/api/admin/managed-scholarships", json=item)
    assert created.status_code == 201, created.json
    assert created.json["item"]["active"] is True


def test_award_benefit_missing_keeps_record_under_review():
    admin, _, _ = authenticated_client(app)
    item = record(name="Benefit missing software case", award_amount=None, award_amount_value=None)
    response = admin.post("/api/admin/managed-scholarships", json=item)
    assert response.status_code == 400
    assert "award_or_benefit" in response.json["error"]


def test_temporary_source_dns_failure_is_unknown_not_suspicious(monkeypatch):
    from scholarship_finder import eligibility
    def unresolved(_url):
        raise ValueError("Hostname could not be safely resolved")
    monkeypatch.setattr(eligibility, "validate_public_url", unresolved)
    result = eligibility.record_validation({"name": "A named award", "source_url": "https://official.example/",
        "benefit": "Documented fee waiver"}, check_urls=True)
    assert result["valid"] is True
    assert result["unknown_checks"] == ["source_url"]
    assert "source_url" not in result["suspicious_fields"]


def test_expired_record_remains_verified_published_and_closed():
    admin, _, _ = authenticated_client(app)
    item = record(name="Closed but verified scholarship")
    item.update(deadline="2020-01-01", opening_date="2019-01-01")
    created = admin.post("/api/admin/managed-scholarships", json=item)
    assert created.status_code == 201, created.json
    results = admin.get("/api/admin/scholarships", query_string={"q": item["name"]}).json["items"]
    assert len(results) == 1 and results[0]["application_status"] == "closed"


def test_duplicate_detection_and_json_bulk_row_errors():
    admin, _, _ = authenticated_client(app)
    one = record(name="Bulk database software scholarship one")
    two = record(name=one["name"])
    three = record(name="Invalid unsafe software scholarship", application_url="file:///tmp/private")
    response = admin.post("/api/admin/managed-scholarships/import", json={"records": [one, two, three]})
    assert response.status_code == 200
    assert response.json["imported"] == 1
    assert response.json["duplicates"] == 1
    assert response.json["rejected"] == 1
    assert response.json["errors"][0]["row"] == 2
    assert response.json["errors"][1]["row"] == 3


def test_csv_bulk_import_supports_inactive_records_and_row_level_errors():
    admin, _, _ = authenticated_client(app)
    good = record(name="CSV software regression award")
    good["active"] = False
    good["source_checked"] = False
    good["reuse_rights_confirmed"] = False
    good["verification_note"] = ""
    bad = record(name="Bad CSV software award", details_url="javascript:alert(1)")
    columns = list(good)
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader(); writer.writerow(good); writer.writerow(bad)
    upload = {"file": (io.BytesIO(stream.getvalue().encode()), "scholarships.csv")}
    response = admin.post("/api/admin/managed-scholarships/import", data=upload, content_type="multipart/form-data")
    assert response.status_code == 200, response.json
    assert response.json["imported"] == 1 and response.json["rejected"] == 1
    assert response.json["items"][0]["active"] is False
    assert response.json["errors"][0]["row"] == 2


def test_management_api_rejects_invalid_csrf_and_allows_expired_verified_record():
    admin, _, _ = authenticated_client(app)
    bad_csrf = admin.patch("/api/admin/managed-scholarships/123/active", json={"active": False}, headers={"X-CSRFToken": "bad"})
    assert bad_csrf.status_code == 400
    expired = record(name="Expired software regression scholarship", deadline="2020-01-01")
    response = admin.post("/api/admin/managed-scholarships", json=expired)
    assert response.status_code == 201, response.json
    assert response.json["item"]["record_status"] == "verified"
