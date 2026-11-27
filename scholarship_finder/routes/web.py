from __future__ import annotations
from ..config import BASE
from flask import jsonify
from flask import send_from_directory
from ..access import model_summary
from .blueprint import bp


@bp.get("/")
def index():
    return send_from_directory(BASE, "index.html")


@bp.get("/style.css")
def style():
    return send_from_directory(BASE, "style.css")


@bp.get("/script.js")
def script():
    return send_from_directory(BASE, "script.js")


@bp.get("/api/status")
def status():
    from .ui import relevance_summary
    from ..config import STATUSES
    return jsonify(
        {
            "model": model_summary(),
            "scholarships": "SQLite",
            "catalogue": "Scholarship records are maintained in the existing database; automated collection has been removed.",
            "relevance_ranking":relevance_summary(),
            "application_statuses":STATUSES,
        }
    )


@bp.errorhandler(413)
def too_large(_):
    return jsonify({"error": "Request exceeds the configured size limit"}), 413


