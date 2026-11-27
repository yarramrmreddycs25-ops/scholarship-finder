"""Real session, role, CSRF and owner-isolation checks; no security bypasses."""

from datetime import timedelta
import json
from pathlib import Path
import secrets
import uuid

import pytest
from sqlalchemy import select
from werkzeug.security import check_password_hash

# The preserved legacy suite initializes the application's disposable database.
from tests import app
from scholarship_finder.auth import utcnow
from scholarship_finder.database import Session
from scholarship_finder.models import (
    User,
    Profile,
    Notification,
    AuthSession,
    Scholarship,
)
from security_test_support import authenticated_client


@pytest.fixture
def anonymous():
    client = app.test_client()
    client.environ_base["REMOTE_ADDR"] = "security-" + uuid.uuid4().hex
    return client


@pytest.fixture
def students():
    a, ua, pa = authenticated_client(app, "student")
    b, ub, pb = authenticated_client(app, "student")
    return (a, ua, pa), (b, ub, pb)


@pytest.fixture
def published():
    with Session() as db:
        row = Scholarship(
            name="ZZ security published award " + uuid.uuid4().hex,
            provider="Fixture board",
            description="Temporary security test only",
            source_url="https://example.org/source",
            source_type="manual_import",
            active=True,
            last_verified=utcnow(),
            data={
                "minimum_percentage": 70,
                "application_url": "https://example.org/apply",
                "eligible_courses": ["Security test course"],
                "benefit": "Synthetic security test assistance; not a real award.",
            },
        )
        from security_test_support import test_review_proof

        row.verification_evidence = test_review_proof(row)
        db.add(row)
        db.commit()
        sid = row.id
    return sid


def csrf(client):
    return {"X-CSRFToken": client.get("/api/auth/csrf").json["csrf_token"]}


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/profile"),
        ("POST", "/api/profile"),
        ("GET", "/api/saved"),
        ("POST", "/api/saved"),
        ("DELETE", "/api/saved"),
        ("GET", "/api/applications"),
        ("POST", "/api/applications"),
        ("GET", "/api/notifications"),
        ("GET", "/api/reminder-settings"),
        ("POST", "/api/reminder-settings"),
        ("POST", "/api/recommend"),
        ("GET", "/api/recommendations/needy"),
        ("GET", "/api/dashboard"),
    ],
)
def test_anonymous_private_requests_rejected(anonymous, method, path):
    response = anonymous.open(path, method=method, json={})
    assert response.status_code == 401
    assert response.json["code"] == "login_required"


ADMIN_APIS = [
    ("POST", "/api/import"),
    ("PATCH", "/api/scholarships/1/review"),
    ("PATCH", "/api/scholarships/1/status"),
    ("GET", "/api/scholarships/1/history"),
    ("POST", "/api/model/train"),
    ("GET", "/api/model/metrics"),
]


@pytest.mark.parametrize("method,path", ADMIN_APIS)
def test_admin_apis_reject_anonymous_and_students(anonymous, students, method, path):
    assert anonymous.open(path, method=method, json={}).status_code == 401
    student = students[0][0]
    assert student.open(path, method=method, json={}).status_code == 403


def test_password_hash_registration_and_login_logout(anonymous):
    password = secrets.token_urlsafe(24)
    email = uuid.uuid4().hex + "@example.test"
    response = anonymous.post(
        "/api/auth/register",
        headers=csrf(anonymous),
        json={"email": "  " + email.upper() + "  ", "password": password},
    )
    assert response.status_code == 201
    assert response.json["user"]["role"] == "student"
    uid = response.json["user"]["id"]
    assert password not in json.dumps(response.json)
    with Session() as db:
        user = db.get(User, uid)
        assert user.email == email
        assert user.password_hash != password and user.password_hash.startswith(
            "scrypt:"
        )
        assert check_password_hash(user.password_hash, password)
        profile = db.scalar(select(Profile).where(Profile.user_id == uid))
        assert profile.data == {}
    assert anonymous.get("/api/profile").status_code == 200
    assert (
        anonymous.post("/api/auth/logout", headers=csrf(anonymous)).status_code == 200
    )
    assert anonymous.get("/api/profile").status_code == 401
    assert (
        anonymous.post(
            "/api/auth/login",
            headers=csrf(anonymous),
            json={"email": email, "password": password + "wrong"},
        ).status_code
        == 401
    )
    assert (
        anonymous.post(
            "/api/auth/login",
            headers=csrf(anonymous),
            json={"email": email, "password": password},
        ).status_code
        == 200
    )
    assert anonymous.get("/api/auth/me").json["user"]["id"] == uid


def test_register_cannot_choose_role_or_claim_legacy_profile(anonymous):
    legacy = "legacy-" + uuid.uuid4().hex[:24]
    with Session() as db:
        db.add(Profile(id=legacy, data={"institution": "Private legacy fixture"}))
        db.commit()
    password = secrets.token_urlsafe(24)
    email = uuid.uuid4().hex + "@example.test"
    for extra in (
        {"role": "admin"},
        {"profile_id": legacy},
        {"user_id": legacy},
        {"id": legacy},
    ):
        assert (
            anonymous.post(
                "/api/auth/register",
                headers=csrf(anonymous),
                json={"email": email, "password": password, **extra},
            ).status_code
            == 400
        )
    response = anonymous.post(
        "/api/auth/register",
        headers=csrf(anonymous),
        json={"email": email, "password": password},
    )
    assert response.status_code == 201
    assert (
        anonymous.get(
            "/api/profile?profile_id=" + legacy, headers={"X-Profile-Id": legacy}
        ).json
        == {}
    )
    with Session() as db:
        row = db.get(Profile, legacy)
        assert row.user_id is None and row.data == {
            "institution": "Private legacy fixture"
        }


def test_profile_saved_tracker_notifications_and_settings_are_owner_scoped(
    students, published
):
    (a, ua, pa), (b, ub, pb) = students
    a.post("/api/profile", json={"course": "Owner A", "institution": "Private A"})
    b.post("/api/profile", json={"course": "Owner B", "institution": "Private B"})
    stolen = {"X-Profile-Id": pb}
    assert (
        a.get("/api/profile?profile_id=" + pb, headers=stolen).json["institution"]
        == "Private A"
    )
    a.post(
        "/api/profile?profile_id=" + pb,
        headers=stolen,
        json={"course": "Changed A", "profile_id": pb, "user_id": ub.id},
    )
    assert b.get("/api/profile").json["institution"] == "Private B"
    a.post("/api/saved", json={"scholarship_id": published, "profile_id": pb})
    assert [r["id"] for r in a.get("/api/saved").json] == [published]
    assert b.get("/api/saved?profile_id=" + pa, headers={"X-Profile-Id": pa}).json == []
    b.delete("/api/saved?scholarship_id=" + str(published) + "&profile_id=" + pa)
    assert [r["id"] for r in a.get("/api/saved").json] == [published]
    a.post(
        "/api/applications",
        json={"scholarship_id": published, "status": "Applied", "profile_id": pb},
    )
    assert b.get("/api/applications?profile_id=" + pa).json == []
    b.post(
        "/api/applications",
        json={"scholarship_id": published, "status": "Interested", "profile_id": pa},
    )
    assert a.get("/api/applications").json[0]["status"] == "Applied"
    a.post("/api/reminder-settings", json={"reminder_days": [2], "profile_id": pb})
    assert b.get("/api/reminder-settings").json["reminder_days"] != [2]
    with Session() as db:
        db.add(
            Notification(
                profile_id=pa,
                scholarship_id=published,
                message="Private owner A notification",
            )
        )
        db.commit()
    assert not any(
        n["message"] == "Private owner A notification"
        for n in b.get("/api/notifications?profile_id=" + pa).json
    )
    with Session() as db:
        assert db.scalar(select(Profile.id).where(Profile.user_id == ua.id)) == pa
        assert db.scalar(select(Profile.id).where(Profile.user_id == ub.id)) == pb


def test_recommendation_profile_write_uses_account_identity(students):
    (a, ua, pa), (b, ub, pb) = students
    b.post("/api/profile", json={"institution": "Keep B private"})
    response = a.post(
        "/api/recommend?profile_id=" + pb,
        headers={"X-Profile-Id": pb},
        json={"course": "Security course", "profile_id": pb},
    )
    assert response.status_code == 200
    assert a.get("/api/profile").json["course"] == "Security course"
    assert b.get("/api/profile").json == {"institution": "Keep B private"}




@pytest.mark.parametrize("path", ["/api/auth/register", "/api/auth/login"])
def test_auth_posts_reject_missing_invalid_and_other_session_csrf(anonymous, path):
    body = {
        "email": uuid.uuid4().hex + "@example.test",
        "password": secrets.token_urlsafe(24),
    }
    assert anonymous.post(path, json=body).status_code == 400
    anonymous.get("/api/auth/csrf")
    assert (
        anonymous.post(path, json=body, headers={"X-CSRFToken": "invalid"}).json["code"]
        == "csrf_failed"
    )
    other = app.test_client()
    assert (
        anonymous.post(path, json=body, headers=csrf(other)).json["code"]
        == "csrf_failed"
    )


def test_authenticated_mutations_reject_invalid_csrf(students, published):
    (a, _, _), _ = students
    for method, path, body in [
        ("POST", "/api/profile", {"course": "Must not save"}),
        ("POST", "/api/saved", {"scholarship_id": published}),
        ("POST", "/api/auth/logout", {}),
    ]:
        response = a.open(
            path, method=method, json=body, headers={"X-CSRFToken": "invalid"}
        )
        assert response.status_code == 400 and response.json["code"] == "csrf_failed"
    assert a.get("/api/profile").json == {}


def test_admin_valid_csrf_required_and_authorized_paths_still_work():
    admin, _, _ = authenticated_client(app)
    assert (
        admin.post(
            "/api/model/train", json={}, headers={"X-CSRFToken": "invalid"}
        ).status_code
        == 400
    )
    assert admin.post("/api/model/train", json={}).status_code == 409


def test_logout_revokes_replayed_cookie_and_rotates_csrf(students):
    (a, _, _), _ = students
    old_cookie = a.get_cookie("scholarpath_session").value
    old_token = a.get("/api/auth/csrf").json["csrf_token"]
    response = a.post("/api/auth/logout")
    assert response.json["csrf_token"] != old_token
    a.set_cookie("scholarpath_session", old_cookie)
    assert a.get("/api/profile").status_code == 401


def test_expired_sessions_and_disabled_users_rejected(students):
    (a, ua, _), (b, ub, _) = students
    with Session() as db:
        row = db.scalar(select(AuthSession).where(AuthSession.user_id == ua.id))
        row.expires_at = utcnow() - timedelta(seconds=1)
        db.get(User, ub.id).active = False
        db.commit()
    assert a.get("/api/profile").status_code == 401
    assert b.get("/api/profile").status_code == 401


def test_cookie_tampering_does_not_authenticate(students):
    (a, _, _), _ = students
    value = a.get_cookie("scholarpath_session").value
    a.set_cookie("scholarpath_session", value + "tampered")
    assert a.get("/api/profile").status_code == 401


def test_cookie_flags_security_headers_and_cache_controls(students):
    (a, _, _), _ = students
    response = a.get("/api/auth/me")
    cookie = a.get_cookie("scholarpath_session")
    assert cookie.http_only and cookie.same_site == "Lax"
    assert app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() == 3600
    assert "no-store" in response.headers["Cache-Control"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    secure = a.get("/api/auth/csrf", base_url="https://localhost")
    assert "max-age=" in secure.headers["Strict-Transport-Security"]


def test_verified_catalogue_stays_public_and_unverified_data_is_restricted(
    anonymous, published
):
    with Session() as db:
        row = Scholarship(
            name="ZZ secret candidate fixture " + uuid.uuid4().hex,
            provider="Fixture board",
            description="Candidate restricted to admin",
            source_type="manual_import",
            data={"eligible_states": ["RestrictedCandidateState"]},
        )
        db.add(row)
        db.commit()
        candidate = row.id
    response = anonymous.get("/api/scholarships?per_page=50")
    assert response.status_code == 200
    ids = [i["id"] for i in response.json["items"]]
    assert published in ids and candidate not in ids
    assert all(
        i["record_status"] == "verified"
        and i["source_type"] not in ("demo", "test", "fixture")
        for i in response.json["items"]
    )
    assert (
        "RestrictedCandidateState"
        not in anonymous.get("/api/scholarships/facets").json["states"]
    )
    student, _, _ = authenticated_client(app, "student")
    assert (
        student.post("/api/saved", json={"scholarship_id": candidate}).status_code
        == 404
    )
    assert (
        student.post(
            "/api/applications", json={"scholarship_id": candidate, "status": "Applied"}
        ).status_code
        == 404
    )
    admin, _, _ = authenticated_client(app)
    assert candidate in [
        i["id"]
        for i in admin.get("/api/admin/scholarships?q=ZZ%20secret%20candidate").json[
            "items"
        ]
    ]


def test_admin_command_uses_hidden_password_prompt_without_promoting_students():
    runner = app.test_cli_runner()
    password = secrets.token_urlsafe(24)
    email = uuid.uuid4().hex + "@example.test"
    result = runner.invoke(
        args=["create-admin", "--email", email], input=password + "\n" + password + "\n"
    )
    assert result.exit_code == 0, result.output
    assert password not in result.output
    with Session() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user.role == "admin" and check_password_hash(
            user.password_hash, password
        )
    result = runner.invoke(
        args=["create-admin", "--email", email], input=password + "\n" + password + "\n"
    )
    assert result.exit_code != 0


def test_login_throttling_and_generic_failure_response(anonymous):
    email = uuid.uuid4().hex + "@example.test"
    body = {"email": email, "password": secrets.token_urlsafe(24)}
    for _ in range(10):
        response = anonymous.post("/api/auth/login", json=body, headers=csrf(anonymous))
        assert (
            response.status_code == 401
            and response.json["error"] == "Invalid email or password"
        )
    assert (
        anonymous.post(
            "/api/auth/login", json=body, headers=csrf(anonymous)
        ).status_code
        == 429
    )


def test_invalid_password_and_duplicate_registration(anonymous):
    email = uuid.uuid4().hex + "@example.test"
    assert (
        anonymous.post(
            "/api/auth/register",
            headers=csrf(anonymous),
            json={"email": email, "password": "short"},
        ).status_code
        == 400
    )
    assert (
        anonymous.post(
            "/api/auth/register",
            headers=csrf(anonymous),
            json={"email": "not-email", "password": secrets.token_urlsafe(24)},
        ).status_code
        == 400
    )
    password = secrets.token_urlsafe(24)
    assert (
        anonymous.post(
            "/api/auth/register",
            headers=csrf(anonymous),
            json={"email": email, "password": password},
        ).status_code
        == 201
    )
    assert (
        anonymous.post(
            "/api/auth/register",
            headers=csrf(anonymous),
            json={"email": email.upper(), "password": password},
        ).status_code
        == 400
    )




def test_production_cookie_settings_require_external_secret(monkeypatch):
    from scholarship_finder.factory import create_app

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()
    monkeypatch.setenv("SECRET_KEY", secrets.token_urlsafe(64))
    secure_app = create_app()
    assert secure_app.config["SESSION_COOKIE_SECURE"] is True
    assert secure_app.config["SESSION_COOKIE_HTTPONLY"] is True
    client = secure_app.test_client()
    response = client.get("/api/auth/csrf", base_url="https://localhost")
    assert "; Secure" in response.headers["Set-Cookie"]
    assert "; HttpOnly" in response.headers["Set-Cookie"]
    assert "SameSite=Lax" in response.headers["Set-Cookie"]




def test_new_blueprint_routes_are_admin_only_by_default():
    from scholarship_finder.access import authorize_request
    from flask import request

    with app.test_request_context("/api/future-operation"):
        request.url_rule = type(
            "Rule", (), {"endpoint": "scholarship_api.future_operation"}
        )()
        assert authorize_request()[1] == 401




