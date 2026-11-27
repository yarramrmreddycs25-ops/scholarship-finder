"""
Scholarship Gap Analyzer Engine for ScholarPath.

Comprehensive, deterministic, explainable, and privacy-respecting gap analysis engine.
Compares verified student profiles against open scholarship criteria, identifies missing profile
fields, computes mathematically exact opportunity projections (in percentage points with monetary values),
categorizes eligibility into Eligible, Potentially Eligible, Remediable Gaps, and Ineligible,
and produces a prioritized, actionable improvement roadmap.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import re
from typing import Any

from .deadline_filter import is_scholarship_open, today_ist
from .eligibility_rules import (
    AXES,
    LABELS,
    UNIVERSAL,
    date_value,
    evaluate,
    normalize,
    number,
    options,
    value,
)

# Immutable axes: personal and structural attributes that CANNOT and MUST NEVER be suggested as student improvement actions.
IMMUTABLE_AXES = {
    "maximum_income",
    "category",
    "gender",
    "state",
    "excluded_state",
    "excluded_category",
    "nationality",
    "age",
    "special_groups",
}

# Core mandatory profile attributes evaluated for eligibility
CORE_PROFILE_FIELDS = {
    "name": {
        "label": "Full Name",
        "description": "Student's registered full name for scholarship matching",
        "weight": 5,
    },
    "education_level": {
        "label": "Education Level",
        "description": "Current level of study (e.g., Undergraduate, Postgraduate, Class 12)",
        "weight": 15,
    },
    "course": {
        "label": "Course / Branch",
        "description": "Specific degree or field of study (e.g., B.Tech Computer Science, B.Sc)",
        "weight": 15,
    },
    "percentage": {
        "label": "Academic Performance",
        "description": "Aggregate marks percentage or equivalent CGPA",
        "weight": 15,
        "alt_field": "cgpa",
    },
    "annual_income": {
        "label": "Family Annual Income",
        "description": "Total gross family income per annum in INR",
        "weight": 15,
    },
    "state": {
        "label": "State of Domicile",
        "description": "Official state or union territory of permanent residence",
        "weight": 15,
    },
    "year_of_study": {
        "label": "Year of Study",
        "description": "Current academic year (e.g., 1st Year, 2nd Year, 3rd Year)",
        "weight": 10,
    },
    "academic_year": {
        "label": "Academic Year",
        "description": "Current academic session (e.g., 2024-2025)",
        "weight": 5,
    },
    "gender": {
        "label": "Gender",
        "description": "Gender identity for gender-specific scholarship opportunities",
        "weight": 5,
    },
}

# Voluntary and context-specific profile fields (never penalized if absent)
VOLUNTARY_PROFILE_FIELDS = {
    "institution": {
        "label": "Institution Name",
        "description": "Name of college, university, or school",
    },
    "category": {
        "label": "Reservation Category",
        "description": "Social reservation category (General, OBC, SC, ST, EWS) if voluntarily supplied",
    },
    "disability": {
        "label": "Disability Status (PwD)",
        "description": "Person with Disability status, only where explicitly relevant",
    },
    "date_of_birth": {
        "label": "Date of Birth / Age",
        "description": "Birth date for age-restricted fellowship programs",
    },
    "bank_details_ready": {
        "label": "Bank Account Details",
        "description": "Active Aadhaar-seeded bank account for direct benefit transfer (DBT)",
    },
}


def analyze_profile_completeness(profile_data: dict[str, Any] | None) -> dict[str, Any]:
    """
    Evaluates profile completeness using a transparent weighted formula.

    - Mandatory fields carry weights totaling 100.
    - Voluntary fields are recorded if present but never penalized if absent.
    - Missing fields produce structured recommendation updates.
    """
    profile = profile_data if isinstance(profile_data, dict) else {}

    completed_fields: list[str] = []
    missing_fields: list[str] = []
    completed_details: list[dict[str, Any]] = []
    missing_field_details: list[dict[str, Any]] = []
    recommended_updates: list[str] = []

    earned_weight = 0
    total_weight = sum(item["weight"] for item in CORE_PROFILE_FIELDS.values())

    for field_name, meta in CORE_PROFILE_FIELDS.items():
        val = profile.get(field_name)
        alt_field = meta.get("alt_field")
        has_val = val is not None and str(val).strip() not in ("", "unknown", "none", "null")
        if not has_val and alt_field:
            alt_val = profile.get(alt_field)
            has_val = alt_val is not None and str(alt_val).strip() not in ("", "unknown", "none", "null")
            if has_val:
                val = alt_val

        if has_val:
            completed_fields.append(field_name)
            earned_weight += meta["weight"]
            completed_details.append({
                "field": field_name,
                "label": meta["label"],
                "value": str(val),
            })
        else:
            missing_fields.append(field_name)
            missing_field_details.append({
                "field": field_name,
                "label": meta["label"],
                "description": meta["description"],
                "impact": f"Required for {meta['label']} verification on multiple scholarships",
            })
            recommended_updates.append(f"Add your {meta['label']} in Profile Settings to unlock verification.")

    # Voluntary fields
    for v_field, v_meta in VOLUNTARY_PROFILE_FIELDS.items():
        v_val = profile.get(v_field)
        if v_val is not None and str(v_val).strip() not in ("", "unknown", "none", "null"):
            completed_fields.append(v_field)
            completed_details.append({
                "field": v_field,
                "label": v_meta["label"],
                "value": str(v_val),
            })

    completeness_score = int(round((earned_weight / total_weight) * 100)) if total_weight > 0 else 0
    completeness_score = max(0, min(100, completeness_score))

    return {
        "completeness_score": completeness_score,
        "completed_fields": completed_fields,
        "missing_fields": missing_fields,
        "completed_details": completed_details,
        "missing_field_details": missing_field_details,
        "recommended_updates": recommended_updates,
        "total_core_fields": len(CORE_PROFILE_FIELDS),
        "completed_core_fields": len(CORE_PROFILE_FIELDS) - len(missing_fields),
    }


def analyze_scholarship_gap(
    profile_data: dict[str, Any] | None,
    scholarship: dict[str, Any],
    today: date | None = None,
) -> dict[str, Any]:
    """
    Performs deterministic gap analysis for a single scholarship against a student profile.

    Returns structured requirements, exact reasons for qualifying/failing, and remediation guidance.
    """
    if today is None:
        today = today_ist()

    profile = profile_data if isinstance(profile_data, dict) else {}
    eval_result = evaluate(profile, scholarship, today=today)

    checks = eval_result.get("checks", [])
    classified_criteria: list[dict[str, Any]] = []

    failed_immutable: list[dict[str, Any]] = []
    failed_remediable: list[dict[str, Any]] = []
    unknown_criteria: list[dict[str, Any]] = []
    matched_criteria: list[dict[str, Any]] = []

    for check_item in checks:
        key = check_item.get("key", "")
        met = check_item.get("met")
        criterion = check_item.get("criterion", key.replace("_", " ").title())
        student_val = check_item.get("student_value")
        required_val = check_item.get("required_value")
        explanation = check_item.get("explanation", "")

        is_immutable = key in IMMUTABLE_AXES
        is_academic = key in ("minimum_percentage", "minimum_cgpa", "academic")

        if met is True:
            status_tag = "MATCH"
            matched_criteria.append(check_item)
            item_detail = {
                "key": key,
                "criterion": criterion,
                "status": status_tag,
                "met": True,
                "student_value": student_val,
                "required_value": required_val,
                "explanation": explanation,
                "remediable": False,
            }
        elif met is False:
            status_tag = "GAP"
            remediable = is_academic or key in ("course", "education_level", "year_of_study", "academic_year")
            if is_immutable:
                remediable = False

            item_detail = {
                "key": key,
                "criterion": criterion,
                "status": status_tag,
                "met": False,
                "student_value": student_val,
                "required_value": required_val,
                "explanation": explanation,
                "remediable": remediable,
                "is_immutable": is_immutable,
            }

            if is_academic:
                s_num = number(student_val)
                r_num = number(required_val)
                if s_num is not None and r_num is not None and r_num > s_num:
                    item_detail["gap_delta"] = float(r_num - s_num)

            if remediable:
                failed_remediable.append(item_detail)
            else:
                failed_immutable.append(item_detail)
        else:
            status_tag = "UNKNOWN"
            is_profile_missing = False
            missing_field_name = None
            if "student" in explanation.lower() or student_val is None:
                is_profile_missing = True
                missing_field_name = key

            item_detail = {
                "key": key,
                "criterion": criterion,
                "status": status_tag,
                "met": None,
                "student_value": student_val,
                "required_value": required_val,
                "explanation": explanation,
                "remediable": is_profile_missing,
                "profile_missing": is_profile_missing,
                "missing_field": missing_field_name,
            }
            unknown_criteria.append(item_detail)

        classified_criteria.append(item_detail)

    # Classify into 4 principal categories
    if len(failed_immutable) > 0:
        category = "ineligible"
    elif len(failed_remediable) > 0:
        category = "remediable"
    elif len(unknown_criteria) > 0:
        category = "potentially_eligible"
    else:
        category = "eligible"

    # Extract standard criteria strings
    academic_req = scholarship.get("minimum_percentage") or scholarship.get("minimum_cgpa") or "Not Specified"
    if academic_req != "Not Specified" and scholarship.get("minimum_percentage"):
        academic_req = f"Minimum {scholarship.get('minimum_percentage')}% aggregate"
    elif academic_req != "Not Specified" and scholarship.get("minimum_cgpa"):
        academic_req = f"Minimum {scholarship.get('minimum_cgpa')} CGPA"

    income_req = scholarship.get("maximum_income")
    if income_req:
        income_req = f"Maximum annual income ₹{income_req:,.0f}"
    else:
        income_req = "Unrestricted / Not Specified"

    courses_raw = scholarship.get("eligible_courses") or []
    course_req = ", ".join(str(c) for c in courses_raw) if courses_raw else "All Courses"

    states_raw = scholarship.get("eligible_states") or []
    location_req = ", ".join(str(s) for s in states_raw) if states_raw else "All India"

    # Construct "Why you qualify", "Why you do not qualify", and "How to improve eligibility"
    matched_names = [c["criterion"] for c in matched_criteria]
    why_qualify = (
        f"You satisfy {len(matched_names)} verified condition(s): {', '.join(matched_names)}."
        if matched_names
        else "No conditions verified yet."
    )

    why_not_qualify = []
    for f in failed_immutable:
        why_not_qualify.append(f"{f['criterion']}: {f['explanation']}")
    for f in failed_remediable:
        delta_str = f" (gap of {f['gap_delta']:.1f} percentage points)" if "gap_delta" in f else ""
        why_not_qualify.append(f"{f['criterion']}: {f['explanation']}{delta_str}")
    for u in unknown_criteria:
        why_not_qualify.append(f"{u['criterion']} (Pending Verification): {u['explanation']}")
    why_not_qualify_text = "; ".join(why_not_qualify) if why_not_qualify else "None. All requirements met."

    how_to_improve = []
    if category == "remediable":
        for r in failed_remediable:
            if "gap_delta" in r:
                how_to_improve.append(
                    f"Improve academic marks by at least {r['gap_delta']:.1f} percentage points in upcoming examinations to meet the {r['required_value']}% threshold."
                )
            elif r["key"] == "course":
                how_to_improve.append("Consider enrolling in an approved stream if seeking this specific quota.")
    elif category == "potentially_eligible":
        for u in unknown_criteria:
            if u.get("profile_missing"):
                how_to_improve.append(f"Update your profile with verified {u['criterion']}.")
            else:
                how_to_improve.append(f"Confirm published details for {u['criterion']} directly with the scholarship provider.")
    elif category == "eligible":
        how_to_improve.append("No changes needed. You satisfy all conditions and can proceed to application submission.")
    else:
        how_to_improve.append("This scholarship has fixed mandatory requirements (e.g. income ceiling, gender, domicile) that cannot be altered.")
    how_to_improve_text = " ".join(how_to_improve)

    # Narrative explanation
    ai_explanation = generate_ai_gap_explanation(
        profile_data=profile,
        scholarship_dict=scholarship,
        category=category,
        failed_immutable=failed_immutable,
        failed_remediable=failed_remediable,
        unknown_criteria=unknown_criteria,
    )

    raw_amt_val = scholarship.get("award_amount_value")
    amt_val = float(raw_amt_val) if raw_amt_val is not None else 0.0

    return {
        "scholarship_id": scholarship.get("id"),
        "title": scholarship.get("title") or scholarship.get("name") or "Scholarship Opportunity",
        "provider": scholarship.get("provider") or scholarship.get("organization") or "Scholarship Provider",
        "deadline": scholarship.get("deadline"),
        "amount": scholarship.get("amount") or scholarship.get("award_amount") or "Amount specified by provider",
        "award_amount_value": amt_val,
        "academic_requirement": academic_req,
        "income_requirement": income_req,
        "course_requirement": course_req,
        "location_requirement": location_req,
        "other_conditions": scholarship.get("mandatory_conditions") or [],
        "category": category,
        "criteria": classified_criteria,
        "matched_count": len(matched_criteria),
        "gap_count": len(failed_immutable) + len(failed_remediable),
        "unknown_count": len(unknown_criteria),
        "failed_immutable": failed_immutable,
        "failed_remediable": failed_remediable,
        "unknown_criteria": unknown_criteria,
        "why_you_qualify": why_qualify,
        "why_you_do_not_qualify": why_not_qualify_text,
        "how_to_improve_eligibility": how_to_improve_text,
        "ai_explanation": ai_explanation,
    }


def perform_full_gap_analysis(
    profile_data: dict[str, Any] | None,
    catalogue_items: list[dict[str, Any]],
    today: date | None = None,
    progress_map: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """
    Executes a complete gap analysis across all open catalogue scholarships for a student.

    - Permanently filters out expired/closed scholarships.
    - Prevents duplicate evaluations.
    - Calculates mathematically exact opportunity expansion projections (+5%, +10% percentage points).
    - Sums total monetary value unlocked per scenario.
    - Generates dynamic, prioritized action roadmap.
    """
    if today is None:
        today = today_ist()

    profile = profile_data if isinstance(profile_data, dict) else {}
    completeness = analyze_profile_completeness(profile)

    seen_ids: set[int] = set()
    open_items: list[dict[str, Any]] = []

    for item in catalogue_items:
        sid = item.get("id")
        if sid in seen_ids:
            continue
        if not is_scholarship_open(item, today=today):
            continue
        seen_ids.add(sid)
        open_items.append(item)

    eligible_list: list[dict[str, Any]] = []
    potential_list: list[dict[str, Any]] = []
    remediable_list: list[dict[str, Any]] = []
    ineligible_list: list[dict[str, Any]] = []

    for item in open_items:
        analysis = analyze_scholarship_gap(profile, item, today=today)
        cat = analysis["category"]
        if cat == "eligible":
            eligible_list.append(analysis)
        elif cat == "potentially_eligible":
            potential_list.append(analysis)
        elif cat == "remediable":
            remediable_list.append(analysis)
        else:
            ineligible_list.append(analysis)

    # Opportunity expansion projections
    # Scenario A: Profile Completion Projection
    profile_completion_unlocks = 0
    for pot in potential_list:
        has_profile_missing = any(c.get("profile_missing") for c in pot["unknown_criteria"])
        if has_profile_missing:
            profile_completion_unlocks += 1

    # Scenario B & C: +5% and +10% Percentage Points Academic Targets
    raw_marks = profile.get("percentage")
    current_marks_num = number(raw_marks)
    current_marks = float(current_marks_num) if current_marks_num is not None else 0.0

    target_5 = min(100.0, current_marks + 5.0)
    target_10 = min(100.0, current_marks + 10.0)

    marks_plus_5_unlocks = 0
    marks_plus_5_value = 0.0
    marks_plus_10_unlocks = 0
    marks_plus_10_value = 0.0

    if current_marks > 0:
        for rem in remediable_list:
            remediable_checks = rem["failed_remediable"]
            # Purely academic marks/cgpa gaps
            is_purely_academic = all(
                c.get("key") in ("minimum_percentage", "academic") for c in remediable_checks
            )
            if is_purely_academic:
                max_required = 0.0
                for c in remediable_checks:
                    req_num = number(c.get("required_value"))
                    if req_num is not None:
                        max_required = max(max_required, float(req_num))
                if max_required > 0:
                    amt_val = rem.get("award_amount_value", 0.0)
                    if target_5 >= max_required:
                        marks_plus_5_unlocks += 1
                        marks_plus_5_value += amt_val
                    if target_10 >= max_required:
                        marks_plus_10_unlocks += 1
                        marks_plus_10_value += amt_val

    opportunity_expansion = {
        "profile_completion_potential": profile_completion_unlocks,
        "current_marks": current_marks,
        "marks_plus_5_percent": marks_plus_5_unlocks,
        "marks_plus_5_target": target_5,
        "marks_plus_5_value": marks_plus_5_value,
        "marks_plus_5_value_formatted": f"₹{marks_plus_5_value:,.0f}" if marks_plus_5_value > 0 else "₹0",
        "marks_plus_10_percent": marks_plus_10_unlocks,
        "marks_plus_10_target": target_10,
        "marks_plus_10_value": marks_plus_10_value,
        "marks_plus_10_value_formatted": f"₹{marks_plus_10_value:,.0f}" if marks_plus_10_value > 0 else "₹0",
        "still_inaccessible_5": max(0, len(remediable_list) - marks_plus_5_unlocks),
        "still_inaccessible_10": max(0, len(remediable_list) - marks_plus_10_unlocks),
        "total_remediable": len(remediable_list),
        "total_potential": len(potential_list),
        "current_eligible": len(eligible_list),
    }

    # Generate dynamic, prioritized action roadmap
    roadmap = generate_improvement_roadmap(
        profile_data=profile,
        remediable_list=remediable_list,
        potential_list=potential_list,
        completeness=completeness,
        progress_map=progress_map or {},
    )

    # Executive AI summary covering all 7 core dimensions
    summary_text = generate_ai_gap_explanation(
        profile_data=profile,
        overall_summary={
            "eligible_count": len(eligible_list),
            "potential_count": len(potential_list),
            "remediable_count": len(remediable_list),
            "ineligible_count": len(ineligible_list),
            "total_open": len(open_items),
            "completeness_score": completeness["completeness_score"],
            "missing_fields": completeness["missing_fields"],
            "expansion": opportunity_expansion,
            "eligible_items": eligible_list,
            "remediable_items": remediable_list,
        },
    )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_evaluated": len(open_items),
        "counts": {
            "eligible": len(eligible_list),
            "potentially_eligible": len(potential_list),
            "remediable": len(remediable_list),
            "ineligible": len(ineligible_list),
            "total_open": len(open_items),
        },
        "profile_completeness": completeness,
        "opportunity_expansion": opportunity_expansion,
        "roadmap": roadmap,
        "ai_summary": summary_text,
        "categories": {
            "eligible": eligible_list,
            "potentially_eligible": potential_list,
            "remediable": remediable_list,
            "ineligible": ineligible_list,
        },
    }


def generate_improvement_roadmap(
    profile_data: dict[str, Any],
    remediable_list: list[dict[str, Any]],
    potential_list: list[dict[str, Any]],
    completeness: dict[str, Any],
    progress_map: dict[str, bool],
) -> list[dict[str, Any]]:
    """
    Produces dynamic, prioritized action checklist with estimated effort and expected impact.

    STRICT CONSTRAINTS:
    - Never suggests modifying immutable attributes (family income, caste, gender, domicile).
    - Provides:
      1. Missing profile completion tasks.
      2. Academic marks target milestones (with exact percentage points).
      3. Supporting documentation tasks.
    """
    tasks: list[dict[str, Any]] = []

    # 1. Missing Profile Field Tasks
    missing_fields = completeness.get("missing_field_details", [])
    for field_info in missing_fields:
        f_name = field_info["field"]
        if f_name in ("category", "gender"):
            continue

        affected_potentials = [
            p["title"] for p in potential_list
            if any(u.get("missing_field") == f_name for u in p["unknown_criteria"])
        ]
        count = len(affected_potentials)
        action_key = f"complete_profile_{f_name}"
        is_completed = progress_map.get(action_key, False)

        tasks.append({
            "action_key": action_key,
            "title": f"Update Profile: {field_info['label']}",
            "explanation": f"Your profile currently lacks verified {field_info['label']} information.",
            "category": "profile",
            "why_it_matters": (
                f"Adding your verified {field_info['label']} helps confirm eligibility for "
                f"{count} pending scholarship{'s' if count != 1 else ''}."
                if count > 0
                else f"Adding your {field_info['label']} ensures accurate platform-wide eligibility matching."
            ),
            "required_action": f"Navigate to Profile Settings and save your verified {field_info['label']}.",
            "scholarships_affected": affected_potentials[:5],
            "related_scholarships": affected_potentials[:5],
            "scholarships_count": count,
            "priority": "High" if count >= 3 else "Medium",
            "estimated_effort": "Quick (5–10 mins)",
            "expected_eligibility_impact": f"Helps resolve eligibility for {count} pending opportunities",
            "immediately_achievable": True,
            "completed": is_completed,
        })

    # 2. Academic Target Tasks (Marks / CGPA milestones)
    academic_targets: dict[float, list[dict[str, Any]]] = {}
    for rem in remediable_list:
        for c in rem["failed_remediable"]:
            if c.get("key") in ("minimum_percentage", "academic"):
                req_num = number(c.get("required_value"))
                if req_num is not None:
                    target_pct = float(req_num)
                    academic_targets.setdefault(target_pct, []).append(rem)

    current_marks = float(number(profile_data.get("percentage")) or 0.0)

    for target_pct, schols in sorted(academic_targets.items()):
        action_key = f"academic_target_{int(target_pct)}_pct"
        is_completed = progress_map.get(action_key, False)
        count = len(schols)
        schol_titles = [s["title"] for s in schols]
        total_value = sum(s.get("award_amount_value", 0.0) for s in schols)
        val_str = f" worth up to ₹{total_value:,.0f}" if total_value > 0 else ""
        delta = max(0.0, target_pct - current_marks)

        tasks.append({
            "action_key": action_key,
            "title": f"Target {target_pct:.0f}% Academic Score",
            "explanation": f"Achieving {target_pct:.0f}% requires a {delta:.1f} percentage point improvement from your current {current_marks:.1f}%.",
            "category": "academic",
            "why_it_matters": (
                f"Reaching {target_pct:.0f}% aggregate unlocks eligibility for "
                f"{count} scholarship{'s' if count != 1 else ''}{val_str}."
            ),
            "required_action": f"Focus on core coursework to reach an aggregate of {target_pct:.0f}% or higher in upcoming semester examinations.",
            "scholarships_affected": schol_titles[:5],
            "related_scholarships": schol_titles[:5],
            "scholarships_count": count,
            "priority": "High" if count >= 2 else "Medium",
            "estimated_effort": "Semester Milestone (1–3 months)",
            "expected_eligibility_impact": f"Unlocks {count} scholarship{'s' if count != 1 else ''}{val_str}",
            "immediately_achievable": False,
            "completed": is_completed,
        })

    # 3. Document Preparation Tasks
    has_income_schol = any(
        any(c.get("key") == "maximum_income" and c.get("met") is True for c in p["criteria"])
        for p in (potential_list + remediable_list)
    )
    if has_income_schol:
        doc_key = "doc_income_certificate"
        tasks.append({
            "action_key": doc_key,
            "title": "Obtain Official Income Certificate",
            "explanation": "Need-based scholarships require a government-authorized family income certificate for the current financial year.",
            "category": "document",
            "why_it_matters": "Verified government income certificates are required at application submission.",
            "required_action": "Apply through your local revenue authority (Tehsildar/SDM) or online state portal for the current financial year.",
            "scholarships_affected": ["Need-based government and CSR scholarships"],
            "related_scholarships": ["Need-based government and CSR scholarships"],
            "scholarships_count": 1,
            "priority": "High",
            "estimated_effort": "Moderate (1–2 weeks)",
            "expected_eligibility_impact": "Prevents application rejection on need-based schemes",
            "immediately_achievable": True,
            "completed": progress_map.get(doc_key, False),
        })

    has_state_schol = any(
        any(c.get("key") == "state" and c.get("met") is True for c in p["criteria"])
        for p in (potential_list + remediable_list)
    )
    if has_state_schol:
        dom_key = "doc_domicile_certificate"
        tasks.append({
            "action_key": dom_key,
            "title": "Verify Domicile Certificate",
            "explanation": "State quota scholarships require a valid domicile certificate matching your home state.",
            "category": "document",
            "why_it_matters": "State quota scholarships require a valid domicile certificate issued by your home state.",
            "required_action": "Ensure your state domicile certificate is current and matches your Aadhaar records.",
            "scholarships_affected": ["State government and regional merit scholarships"],
            "related_scholarships": ["State government and regional merit scholarships"],
            "scholarships_count": 1,
            "priority": "Medium",
            "estimated_effort": "Moderate (1–2 weeks)",
            "expected_eligibility_impact": "Confirms eligibility for state-specific opportunities",
            "immediately_achievable": True,
            "completed": progress_map.get(dom_key, False),
        })

    priority_order = {"High": 0, "Medium": 1, "Low": 2}
    tasks.sort(
        key=lambda t: (1 if t["completed"] else 0, priority_order.get(t["priority"], 3))
    )

    return tasks


def generate_ai_gap_explanation(
    profile_data: dict[str, Any],
    scholarship_dict: dict[str, Any] | None = None,
    category: str | None = None,
    failed_immutable: list[dict[str, Any]] | None = None,
    failed_remediable: list[dict[str, Any]] | None = None,
    unknown_criteria: list[dict[str, Any]] | None = None,
    overall_summary: dict[str, Any] | None = None,
) -> str:
    """
    Generates explainable, empathetic, and comprehensive AI gap explanations.

    Synthesizes the 7 core dimensions required for student guidance:
      1. Current eligibility situation
      2. Strongest scholarship opportunities
      3. Most common reasons for ineligibility
      4. Missing profile information
      5. Most achievable eligibility improvements
      6. High-value scholarship opportunities
      7. Recommended next steps
    """
    if overall_summary:
        eligible_c = overall_summary.get("eligible_count", 0)
        potential_c = overall_summary.get("potential_count", 0)
        remediable_c = overall_summary.get("remediable_count", 0)
        ineligible_c = overall_summary.get("ineligible_count", 0)
        total_open = overall_summary.get("total_open", 0)
        comp_score = overall_summary.get("completeness_score", 0)
        missing_f = overall_summary.get("missing_fields", [])
        expansion = overall_summary.get("expansion", {})
        eligible_items = overall_summary.get("eligible_items", [])
        remediable_items = overall_summary.get("remediable_items", [])

        sections: list[str] = []

        # 1. Current Eligibility Situation
        if eligible_c > 0:
            sections.append(
                f"You currently satisfy all mandatory eligibility conditions for {eligible_c} verified open scholarship{'s' if eligible_c != 1 else ''} out of {total_open} active opportunities."
            )
        else:
            sections.append(
                f"You currently have 0 confirmed eligible scholarships out of {total_open} active catalogue opportunities, with {potential_c} awaiting profile confirmation and {remediable_c} within reach through targeted academic improvement."
            )

        # 2. Strongest & High-Value Opportunities
        if eligible_items:
            top_eligible = sorted(eligible_items, key=lambda x: x.get("award_amount_value", 0.0), reverse=True)[:2]
            top_names = [f"'{s['title']}' ({s['amount']})" for s in top_eligible]
            sections.append(f"Your strongest ready-to-apply opportunities include: {', '.join(top_names)}.")
        elif remediable_items:
            top_rem = sorted(remediable_items, key=lambda x: x.get("award_amount_value", 0.0), reverse=True)[:2]
            top_names = [f"'{s['title']}' ({s['amount']})" for s in top_rem]
            sections.append(f"High-value target opportunities accessible with achievable mark milestones include: {', '.join(top_names)}.")

        # 3. Missing Profile Information
        if missing_f:
            sections.append(
                f"Your profile completeness is {comp_score}%. Completing {len(missing_f)} unpopulated field(s) ({', '.join(missing_f[:3])}) could immediately help verify {expansion.get('profile_completion_potential', potential_c)} potentially eligible scholarships."
            )
        else:
            sections.append("Your core profile details are 100% complete with verified academic and domicile records.")

        # 4. Most Common Ineligibility Reasons
        if ineligible_c > 0:
            sections.append(
                f"The most common reasons for ineligibility among {ineligible_c} excluded scholarships are fixed structural requirements such as state domicile quotas, gender restrictions, or family income caps."
            )

        # 5. Achievable Improvements & Expansion
        p5 = expansion.get("marks_plus_5_percent", 0)
        v5 = expansion.get("marks_plus_5_value_formatted", "₹0")
        p10 = expansion.get("marks_plus_10_percent", 0)
        v10 = expansion.get("marks_plus_10_value_formatted", "₹0")

        if p5 > 0 or p10 > 0:
            sections.append(
                f"A +5 percentage point marks increase unlocks {p5} additional scholarship{'s' if p5 != 1 else ''} ({v5}), while a +10 point improvement unlocks {p10} ({v10})."
            )

        # 6. Recommended Next Steps
        sections.append(
            "Recommended Next Steps: Check off items on your Action Roadmap below, secure your income and domicile certificates, and review the Remediable Gaps tab to plan your academic target."
        )

        return " ".join(sections)

    if scholarship_dict:
        s_title = scholarship_dict.get("title") or scholarship_dict.get("name") or "this scholarship"

        if category == "eligible":
            return (
                f"You satisfy all verified mandatory eligibility conditions for {s_title}. "
                "Your academic marks, family income, domicile state, and study program match the published criteria."
            )

        if category == "potentially_eligible":
            unknown_names = [u.get("criterion", "Requirement") for u in (unknown_criteria or [])]
            return (
                f"You have no failing criteria for {s_title}, but {len(unknown_names)} condition(s) "
                f"({', '.join(unknown_names[:3])}) require confirmation. Update your profile or verify with the provider."
            )

        if category == "remediable":
            remed_exps = [r.get("explanation", "") for r in (failed_remediable or [])]
            return (
                f"You are close to qualifying for {s_title}. Remediable gap: {'; '.join(remed_exps[:2])}. "
                "Working towards this academic milestone can make this opportunity accessible."
            )

        if category == "ineligible":
            immut_exps = [i.get("explanation", "") for i in (failed_immutable or [])]
            return (
                f"You do not qualify for {s_title} due to mandatory published criteria: "
                f"{'; '.join(immut_exps[:2])}."
            )

    return "Gap analysis complete. Review specific criteria breakdown for details."
