"""
Scholarship Gap Analyzer API Routes.

Provides authenticated endpoints for:
- Student profile completeness inspection
- Overall gap analysis summary & AI explanation
- Filtered lists for Eligible, Potentially Eligible, Remediable Gaps, and Ineligible scholarships
- Actionable improvement roadmap tracking and task completion
- Analysis snapshot management
"""
from __future__ import annotations

from datetime import datetime, timezone
from flask import jsonify, request, send_from_directory
from sqlalchemy import delete, select

from ..config import BASE
from ..database import Session
from ..deadline_filter import today_ist
from ..gap_analyzer import (
    analyze_profile_completeness,
    perform_full_gap_analysis,
)
from ..models import GapAnalysisSnapshot, GapRoadmapTaskProgress
from ..profiles import current_profile, get_profile_id
from .blueprint import bp
from .recommendations import catalogue_items


@bp.get("/gap-analyzer.js")
@bp.get("/gap_analyzer.js")
def gap_analyzer_script():
    """Serves the Gap Analyzer frontend client script."""
    return send_from_directory(BASE, "gap_analyzer.js")


def _get_analysis_for_user(db, pid, today=None):
    """Helper to run gap analysis for the authenticated student using active catalogue items."""
    _today = today or today_ist()
    prof_data = current_profile(db, pid)

    # Load task completion progress
    progress_rows = db.scalars(
        select(GapRoadmapTaskProgress).where(GapRoadmapTaskProgress.profile_id == pid)
    ).all()
    progress_map = {row.action_key: row.completed for row in progress_rows}

    items = catalogue_items(db, today=_today)
    return perform_full_gap_analysis(
        profile_data=prof_data,
        catalogue_items=items,
        today=_today,
        progress_map=progress_map,
    )


@bp.get("/api/gap-analyzer/overview")
def gap_analyzer_overview():
    """
    Returns student profile completeness, category count summary, opportunity expansion metrics,
    top improvement roadmap tasks, and high-level AI narrative summary.
    """
    pid = get_profile_id()
    with Session() as db:
        analysis = _get_analysis_for_user(db, pid)

        # Return lightweight overview without the full scholarship lists
        return jsonify({
            "generated_at": analysis["generated_at"],
            "counts": analysis["counts"],
            "profile_completeness": analysis["profile_completeness"],
            "opportunity_expansion": analysis["opportunity_expansion"],
            "top_roadmap_tasks": analysis["roadmap"][:5],
            "ai_summary": analysis["ai_summary"],
        })


@bp.get("/api/gap-analyzer/eligible")
def gap_analyzer_eligible():
    """Returns verified scholarships for which the student satisfies all mandatory criteria."""
    pid = get_profile_id()
    with Session() as db:
        analysis = _get_analysis_for_user(db, pid)
        return jsonify({
            "count": len(analysis["categories"]["eligible"]),
            "items": analysis["categories"]["eligible"],
        })


@bp.get("/api/gap-analyzer/potential")
def gap_analyzer_potential():
    """Returns scholarships with 0 failed criteria, requiring provider or profile confirmation."""
    pid = get_profile_id()
    with Session() as db:
        analysis = _get_analysis_for_user(db, pid)
        return jsonify({
            "count": len(analysis["categories"]["potentially_eligible"]),
            "items": analysis["categories"]["potentially_eligible"],
        })


@bp.get("/api/gap-analyzer/gaps")
def gap_analyzer_gaps():
    """
    Returns categorized breakdown of remediable scholarships (e.g. marks targets)
    and ineligible scholarships (immutable criteria mismatches).
    """
    pid = get_profile_id()
    with Session() as db:
        analysis = _get_analysis_for_user(db, pid)
        return jsonify({
            "remediable": {
                "count": len(analysis["categories"]["remediable"]),
                "items": analysis["categories"]["remediable"],
            },
            "ineligible": {
                "count": len(analysis["categories"]["ineligible"]),
                "items": analysis["categories"]["ineligible"],
            },
        })


@bp.get("/api/gap-analyzer/roadmap")
def gap_analyzer_roadmap():
    """Returns the complete actionable improvement roadmap for the student."""
    pid = get_profile_id()
    with Session() as db:
        analysis = _get_analysis_for_user(db, pid)
        return jsonify({
            "tasks": analysis["roadmap"],
            "total_tasks": len(analysis["roadmap"]),
            "completed_tasks": sum(1 for t in analysis["roadmap"] if t.get("completed")),
        })


@bp.route("/api/gap-analyzer/analyze", methods=["GET", "POST"])
def gap_analyzer_analyze():
    """
    Executes a comprehensive gap analysis for the authenticated student and persists a historical snapshot.
    Returns the full analysis payload.
    """
    pid = get_profile_id()
    with Session() as db:
        analysis = _get_analysis_for_user(db, pid)

        # Persist snapshot for historical tracking if POST or requested
        if request.method == "POST":
            snapshot = GapAnalysisSnapshot(
                profile_id=pid,
                summary=analysis["counts"],
                analysis_data={
                    "profile_completeness": analysis["profile_completeness"],
                    "opportunity_expansion": analysis["opportunity_expansion"],
                    "ai_summary": analysis["ai_summary"],
                    "generated_at": analysis["generated_at"],
                },
            )
            db.add(snapshot)
            db.commit()

        return jsonify(analysis)


@bp.post("/api/gap-analyzer/roadmap/toggle")
def gap_analyzer_roadmap_toggle():
    """Toggles or updates the completion status of a roadmap improvement task."""
    pid = get_profile_id()
    payload = request.get_json(force=True) or {}
    action_key = payload.get("action_key")
    if not action_key:
        return jsonify({"error": "action_key is required", "code": "missing_action_key"}), 400

    completed = bool(payload.get("completed", True))
    notes = payload.get("notes")

    with Session() as db:
        task_row = db.scalar(
            select(GapRoadmapTaskProgress).where(
                GapRoadmapTaskProgress.profile_id == pid,
                GapRoadmapTaskProgress.action_key == action_key,
            )
        )
        if task_row:
            task_row.completed = completed
            task_row.completed_at = datetime.now(timezone.utc) if completed else None
            if notes is not None:
                task_row.notes = notes
        else:
            task_row = GapRoadmapTaskProgress(
                profile_id=pid,
                action_key=action_key,
                completed=completed,
                completed_at=datetime.now(timezone.utc) if completed else None,
                notes=notes,
            )
            db.add(task_row)

        db.commit()

        return jsonify({
            "action_key": action_key,
            "completed": completed,
            "completed_at": task_row.completed_at.isoformat() if task_row.completed_at else None,
            "notes": task_row.notes,
        })


@bp.delete("/api/gap-analyzer/history")
def gap_analyzer_history_delete():
    """Safely clears stored gap analysis historical snapshots for the authenticated student."""
    pid = get_profile_id()
    with Session() as db:
        deleted = db.execute(
            delete(GapAnalysisSnapshot).where(GapAnalysisSnapshot.profile_id == pid)
        )
        db.commit()
        return jsonify({"status": "cleared", "deleted_snapshots": deleted.rowcount or 0})
