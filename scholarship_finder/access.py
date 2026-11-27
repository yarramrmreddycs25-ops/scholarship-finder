"""Central fail-closed HTTP authorization policy and response hardening."""

from flask import jsonify, request
from flask_login import current_user

PUBLIC = {
    "liveness", "readiness",
    "index",
    "style",
    "script",
    "academic_advisor_script",
    "ui_script",
    "page_nav_script",
    "status",
    "scholarships",
    "scholarship_facets",
    "catalogue_statistics",
    "scholarship_detail",
    "scholarship_details_page",
    "scholarship_details_script",
    "auth_page",
    "auth_script",
    "csrf_token",
    "register",
    "login",
    "whoami",
    "unsubscribe",
    "gap_analyzer_script",
}
PRIVATE = {
    "job_status",
    "save_profile",
    "read_profile",
    "saved",
    "applications",
    "notifications",
    "reminder_settings",
    "notification_settings",
    "recommend",
    "eligibility_result",
    "academic_advisor",
    "needy_recommendations",
    "dashboard",
    "logout",
    "gap_analyzer_overview",
    "gap_analyzer_eligible",
    "gap_analyzer_potential",
    "gap_analyzer_gaps",
    "gap_analyzer_roadmap",
    "gap_analyzer_analyze",
    "gap_analyzer_roadmap_toggle",
    "gap_analyzer_history_delete",
}


def is_admin():
    return current_user.is_authenticated and current_user.role == "admin"


def authorize_request():
    endpoint = request.endpoint
    if not endpoint or not endpoint.startswith("scholarship_api."):
        return None
    name = endpoint.split(".", 1)[1]
    if name in PUBLIC:
        return None
    if not current_user.is_authenticated:
        return jsonify({"error": "Login required", "code": "login_required"}), 401
    if name not in PRIVATE and not is_admin():
        return jsonify(
            {"error": "Administrator access required", "code": "admin_required"}
        ), 403
    return None


def catalogue_visible(row):
    from .catalogue_policy import public_record

    return public_record(row)


def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
        "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    )
    if request.path.startswith(('/api/','/scholarships/')) or request.path in (
        "/auth",
        "/",
        "/admin/review",
        "/admin/content-lab",
        "/admin/ranking-lab",
        "/admin/scholarships",
        "/admin/notifications",
    ):
        response.headers["Cache-Control"] = "no-store"
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


def model_summary():
    from .recommendations import model_status

    value = model_status()
    return (
        value
        if is_admin()
        else {"available": value["available"], "message": value["message"]}
    )
