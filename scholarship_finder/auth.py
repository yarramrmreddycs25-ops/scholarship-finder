"""Authentication, account creation and revocable Flask-Login sessions."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import uuid

import click
from flask import current_app, jsonify, session
from flask_login import LoginManager, login_user, logout_user
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from .config import BASE, DB_PATH
from .database import Session
from .models import User, Profile, AuthSession, AuthAttempt

login_manager = LoginManager()
csrf = CSRFProtect()
# Make nonexistent-account checks perform a real password hash comparison too.
_DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32), method="scrypt")


def utcnow():
    return datetime.now(timezone.utc)


def aware(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def signing_key():
    key = os.getenv("SECRET_KEY")
    if key:
        if len(key) < 32:
            raise RuntimeError(
                "SECRET_KEY must contain at least 32 characters of random secret material"
            )
        return key
    if os.getenv("APP_ENV") == "production":
        raise RuntimeError("Set a random SECRET_KEY before production startup")
    # Test databases keep their own secret in their disposable directory.
    path = Path(
        os.getenv("SCHOLARSHIP_SECRET_FILE")
        or (
            BASE / "instance" / "session-secret"
            if DB_PATH.parent == BASE
            else DB_PATH.with_suffix(".session-secret")
        )
    )
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w") as handle:
            handle.write(secrets.token_urlsafe(64))
    if os.name != "nt" and path.stat().st_mode & 0o077:
        raise RuntimeError(
            "Session signing file must be private to its owner (chmod 600)"
        )
    key = path.read_text().strip()
    if len(key) < 32:
        raise RuntimeError("Session signing file is missing a valid random key")
    return key


def normalize_email(value):
    if not isinstance(value, str):
        raise ValueError("A valid email address is required")
    value = value.strip().casefold()
    if (
        len(value) > 254
        or not value.isascii()
        or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", value)
    ):
        raise ValueError("A valid email address is required")
    return value


def validate_password(password):
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        raise ValueError("Use a password of 12 to 128 characters")
    return password


def create_account(email, password, *, role="student"):
    email = normalize_email(email)
    validate_password(password)
    if role not in ("student", "admin"):
        raise ValueError("Invalid account role")
    user = User(
        id=uuid.uuid4().hex,
        email=email,
        password_hash=generate_password_hash(password, method="scrypt"),
        role=role,
        active=True,
    )
    # New random profile; never select a legacy profile by email, headers or IDs.
    profile = Profile(id=uuid.uuid4().hex, user_id=user.id, data={})
    from .models import NotificationPreference
    pref = NotificationPreference(
        profile_id=profile.id,
        email_enabled=True,
        saved_scholarships_enabled=True,
        deadline_reminders_enabled=True,
        status_updates_enabled=True,
        new_matches_enabled=True,
        reminder_days=[30, 14, 7, 3, 1, 0],
    )
    try:
        with Session() as db:
            db.add(user)
            db.flush()
            db.add(profile)
            db.add(pref)
            db.commit()
    except IntegrityError as exc:
        raise ValueError("An account cannot be created with these details") from exc
    return user


def account_json(user):
    return {"id": user.id, "email": user.email, "role": user.role}


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(user):
    # Session rotation defeats login fixation and rotates the CSRF secret.
    end_session()
    nonce = secrets.token_urlsafe(32)
    with Session() as db:
        db.add(
            AuthSession(
                token_hash=token_hash(nonce),
                user_id=user.id,
                expires_at=utcnow() + current_app.permanent_session_lifetime,
            )
        )
        db.commit()
    session.clear()
    login_user(user, remember=False, fresh=True)
    session["auth_nonce"] = nonce
    session.permanent = True


def end_session():
    nonce = session.get("auth_nonce")
    if isinstance(nonce, str):
        with Session() as db:
            existing = db.get(AuthSession, token_hash(nonce))
            if existing:
                db.delete(existing)
                db.commit()
    logout_user()
    session.clear()


@login_manager.user_loader
def load_user(user_id):
    nonce = session.get("auth_nonce")
    if not isinstance(nonce, str) or len(nonce) > 256:
        return None
    with Session() as db:
        proof = db.get(AuthSession, token_hash(nonce))
        if not proof or proof.user_id != user_id or aware(proof.expires_at) <= utcnow():
            return None
        user = db.get(User, user_id)
        return user if user and user.active else None


def limit_attempt(kind, identity, limit, seconds):
    """Count attempts before hashing. HMAC keys avoid storing login/email input."""
    raw = f"{kind}:{identity}".encode()
    key = hmac.new(current_app.secret_key.encode(), raw, hashlib.sha256).hexdigest()
    now = utcnow()
    # SQLite serializes the update so parallel workers cannot bypass the limit.
    with Session() as db:
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        row = db.get(AuthAttempt, key)
        if row and aware(row.reset_at) > now:
            if row.failures >= limit:
                return False
            row.failures += 1
        else:
            row = row or AuthAttempt(key=key)
            row.failures = 1
            row.reset_at = now + timedelta(seconds=seconds)
            db.add(row)
        db.commit()
    return True


def init_auth(app):
    app.config.update(
        SECRET_KEY=signing_key(),
        SESSION_COOKIE_NAME="scholarpath_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("APP_ENV") == "production"
        or os.getenv("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=1),
        SESSION_REFRESH_EACH_REQUEST=False,
        WTF_CSRF_TIME_LIMIT=3600,
        MAX_FORM_MEMORY_SIZE=64 * 1024,
        MAX_FORM_PARTS=20,
    )
    login_manager.session_protection = "strong"
    login_manager.init_app(app)
    login_manager.unauthorized_handler(
        lambda: (jsonify({"error": "Login required", "code": "login_required"}), 401)
    )
    from .access import authorize_request, security_headers

    # Authentication/role checks run before CSRF, giving clear 401/403 responses.
    app.before_request(authorize_request)
    csrf.init_app(app)
    app.after_request(security_headers)

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return jsonify(
            {
                "error": "CSRF token is missing, invalid or expired. Refresh and try again.",
                "code": "csrf_failed",
            }
        ), 400

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    def create_admin(email):
        """Create a new administrator with a hidden, confirmed password prompt."""
        password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        try:
            create_account(email, password, role="admin")
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        click.echo("Administrator created. Sign in through the normal login page.")

