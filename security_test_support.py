"""Test-only authenticated clients. Production auth/CSRF are never disabled."""

import secrets
import uuid
from flask.testing import FlaskClient


class CSRFClient(FlaskClient):
    def open(self, *args, **kwargs):
        method = kwargs.get("method", "GET").upper()
        if method not in ("GET", "HEAD", "OPTIONS"):
            headers = dict(kwargs.get("headers") or {})
            if "X-CSRFToken" not in headers:
                response = super().open("/api/auth/csrf", method="GET")
                headers["X-CSRFToken"] = response.json["csrf_token"]
            kwargs["headers"] = headers
        return super().open(*args, **kwargs)


def authenticated_client(app, role="admin"):
    from scholarship_finder.auth import create_account
    from scholarship_finder.database import Session
    from scholarship_finder.models import Profile
    from sqlalchemy import select

    password = secrets.token_urlsafe(24)
    user = create_account(uuid.uuid4().hex + "@example.test", password, role=role)
    client = CSRFClient(app, app.response_class)
    client.environ_base["REMOTE_ADDR"] = "test-" + uuid.uuid4().hex
    response = client.post(
        "/api/auth/login", json={"email": user.email, "password": password}
    )
    assert response.status_code == 200, response.json
    with Session() as db:
        pid = db.scalar(select(Profile.id).where(Profile.user_id == user.id))
    # Header remains deliberately present to exercise ignoring untrusted identity.
    client.environ_base["HTTP_X_PROFILE_ID"] = pid
    return client, user, pid


def test_review_proof(row):
    """Synthetic source-review proof exclusively for disposable test databases."""
    from datetime import datetime, timezone
    from scholarship_finder.catalogue_policy import verification_subject_hash

    return {
        "reviewer_id": "software-test-admin",
        "source_checked": True,
        "reuse_rights_confirmed": True,
        "note": "Synthetic software fixture; not real scholarship verification.",
        "evidence_url": "https://example.org/software-test",
        "verified_fields": ["name", "provider", "scholarship_identity", "education_eligibility"],
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "subject_hash": verification_subject_hash(row),
    }


def confirmation():
    return {
        "source_checked": True,
        "reuse_rights_confirmed": True,
        "education_eligibility_checked": True,
        "evidence_url": "https://example.org/software-test",
        "review_note": "Synthetic source inspection in an isolated software test, not a real verification.",
    }




def material_review(url='https://example.org/source'):
    return {'official_url': url, 'official_material': True, 'rights_confirmed': True,
            'note': 'Synthetic official material and reuse review in a disposable software test only.'}




def migration_copy_or_fixture(source, target):
    """Online-copy an available local DB; clean CI instead uses explicit synthetic data."""
    import sqlite3
    from contextlib import closing
    if source.exists():
        with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(target)) as dest:
            src.backup(dest)
        return
    from tools.db import migrate
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session as LocalSession
    from scholarship_finder.models import Scholarship
    migrate(target,'upgrade')
    engine=create_engine('sqlite:///'+str(target))
    with LocalSession(engine) as db:
        db.add(Scholarship(name='Synthetic migration preservation award',provider='Software fixture provider',description='Synthetic test only, never a real scholarship.',source_type='demo',active=False,data={'minimum_percentage':80,'legacy_note':'preserve me'}))
        db.commit()
    engine.dispose()
