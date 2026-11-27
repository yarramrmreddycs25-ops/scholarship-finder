"""Session authentication JSON API, with CSRF on registration/login/logout too."""

from flask import jsonify, request, send_from_directory
from flask_login import current_user
from flask_wtf.csrf import generate_csrf
from sqlalchemy import select
from werkzeug.security import check_password_hash

from ..auth import (
    create_account,
    account_json,
    start_session,
    end_session,
    limit_attempt,
    _DUMMY_HASH,
)
from ..config import BASE
from ..database import Session
from ..models import User
from .blueprint import bp


@bp.get("/auth")
def auth_page():
    return send_from_directory(BASE, "auth.html")


@bp.get("/auth.js")
def auth_script():
    return send_from_directory(BASE, "auth.js")


@bp.get("/api/auth/csrf")
def csrf_token():
    return jsonify({"csrf_token": generate_csrf()})


@bp.get("/api/auth/me")
def whoami():
    return jsonify(
        {
            "authenticated": current_user.is_authenticated,
            "user": account_json(current_user)
            if current_user.is_authenticated
            else None,
            "csrf_token": generate_csrf(),
        }
    )


@bp.post("/api/auth/register")
def register():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or any(
        key in body for key in ("role", "id", "user_id", "profile_id")
    ):
        return jsonify(
            {
                "error": "Provide email and password only; account roles and ownership are server managed"
            }
        ), 400
    if not limit_attempt("registration", request.remote_addr or "", 20, 3600):
        return jsonify({"error": "Too many attempts; try again later"}), 429
    try:
        user = create_account(body.get("email"), body.get("password"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    start_session(user)

    # Dispatch welcome & registration confirmation email
    try:
        from ..notification_engine import send_registration_confirmation_notification
        with Session() as db:
            send_registration_confirmation_notification(db, user.id)
    except Exception:
        pass

    return jsonify({"user": account_json(user), "csrf_token": generate_csrf()}), 201


@bp.post("/api/auth/login")
def login():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Email and password required"}), 400
    email = str(body.get("email") or "")[:254].strip().casefold()
    password = body.get("password")
    # Both account and source IP limits survive restarts and multiple workers.
    if not limit_attempt(
        "login-ip", request.remote_addr or "", 30, 900
    ) or not limit_attempt("login-account", email, 10, 900):
        return jsonify({"error": "Too many attempts; try again later"}), 429
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        return jsonify({"error": "Invalid email or password"}), 401
    with Session() as db:
        user = db.scalar(select(User).where(User.email == email))
    valid = check_password_hash(user.password_hash if user else _DUMMY_HASH, password)
    if not user or not valid or not user.active:
        return jsonify({"error": "Invalid email or password"}), 401
    start_session(user)
    return jsonify({"user": account_json(user), "csrf_token": generate_csrf()})


@bp.post("/api/auth/logout")
def logout():
    end_session()
    return jsonify({"logged_out": True, "csrf_token": generate_csrf()})
