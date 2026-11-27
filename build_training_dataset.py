"""Bootstrap training dataset generator for ScholarPath eligibility model.

IMPORTANT — READ BEFORE USE
============================
This script generates a SYNTHETIC, RULE-DERIVED training dataset by running the
deterministic eligibility engine against diverse fictional student profiles
paired with fully-specified synthetic scholarship templates.

The labels are NOT real student outcome data. They reflect only what the
deterministic published-requirement comparison engine concludes from fully
specified synthetic scholarship configurations. They establish software
behaviour of the eligibility engine — NOT real-world applicant outcomes.

Production scholarships in the database have many unspecified eligibility
fields, which correctly produce `needs_verification` outcomes. To generate
definitive eligible/ineligible binary labels for ML training, this script
instead uses synthetic scholarship templates with all relevant eligibility
fields explicitly set, so the engine can give clear yes/no answers.

This dataset must NOT be presented as real student performance data, used to
claim model accuracy on real applicants, or used to infer any real eligibility
decision. Isolated synthetic tests establish software behaviour only (AGENTS.md).

Only `eligible` (label=1) and `ineligible` (label=0) pairs are included.
`needs_verification` pairs are excluded — they cannot be labelled without
human review.

Output: training.csv  (schema matches training_template.csv exactly)
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import sys
from datetime import date
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Import eligibility engine (no DB required for evaluation).
# ---------------------------------------------------------------------------
from scholarship_finder.eligibility_rules import evaluate  # noqa: E402
from scholarship_finder.config import FEATURE_SCHEMA  # noqa: E402

# ---------------------------------------------------------------------------
# Reproduce a stable pseudo-random ordering.
# ---------------------------------------------------------------------------
RNG = random.Random(42)

# ---------------------------------------------------------------------------
# Student profile axes
# ---------------------------------------------------------------------------
UG_COURSES = [
    "B.Tech Computer Science and Engineering",
    "B.Tech Information Technology",
    "B.Tech Electrical Engineering",
    "B.Tech Mechanical Engineering",
    "B.Tech Civil Engineering",
    "B.Tech Electronics and Communication",
    "B.Tech Chemical Engineering",
    "B.Tech Biotechnology",
    "B.Sc Computer Science",
    "B.Sc Physics",
    "B.Sc Chemistry",
    "B.Sc Mathematics",
    "B.Sc Biology",
    "B.Com",
    "BA",
    "BCA",
    "MBBS",
    "B.Pharm",
    "BBA",
    "B.Arch",
]

PG_COURSES = [
    "M.Tech Computer Science",
    "M.Tech Electrical Engineering",
    "M.Sc Computer Science",
    "M.Sc Physics",
    "M.Sc Mathematics",
    "MBA",
    "MCA",
    "M.A. English",
    "M.Com",
    "M.Sc Chemistry",
]

DIPLOMA_COURSES = [
    "Diploma in Mechanical Engineering",
    "Diploma in Civil Engineering",
    "Diploma in Computer Science",
    "Diploma in Electrical Engineering",
]

STATES = [
    "Bihar", "Maharashtra", "Karnataka", "Tamil Nadu", "Uttar Pradesh",
    "Delhi", "Rajasthan", "West Bengal", "Gujarat", "Odisha",
    "Assam", "Punjab", "Kerala", "Himachal Pradesh", "Arunachal Pradesh",
    "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Sikkim",
    "Tripura", "Andhra Pradesh", "Telangana", "Madhya Pradesh", "Chhattisgarh",
    "Jharkhand", "Uttarakhand", "Haryana", "Goa", "Jammu and Kashmir",
]

CATEGORIES = ["SC", "ST", "OBC", "EWS", "General"]
GENDERS = ["Male", "Female", "Transgender"]

INCOMES = [
    50000, 80000, 100000, 150000, 200000, 250000, 300000, 350000,
    400000, 500000, 600000, 800000, 1000000, 1200000, 1500000, 2500000,
]

CGPAS = [5.0, 5.5, 6.0, 6.5, 7.0, 7.2, 7.5, 7.8, 8.0, 8.2, 8.5, 8.7, 9.0, 9.2, 9.5, 9.8]
PERCENTAGES = [45, 50, 55, 58, 60, 62, 65, 68, 70, 72, 75, 78, 80, 82, 85, 88, 90, 92, 95]
YEARS_OF_STUDY_UG = ["1st year", "2nd year", "3rd year", "4th year"]
YEARS_OF_STUDY_PG = ["1st year", "2nd year"]
ACADEMIC_YEAR = "2026-27"

# ---------------------------------------------------------------------------
# Synthetic scholarship templates with FULLY SPECIFIED eligibility fields.
# These are plain dicts — NOT database rows — used only for engine evaluation.
# ---------------------------------------------------------------------------
# Template format matches the dict shape accepted by evaluate():
#   eligible_courses: list[str] | None  (None = not restricted)
#   eligible_states:  list[str] | None
#   eligible_categories: list[str] | None
#   minimum_percentage: float | None
#   minimum_cgpa: float | None
#   maximum_income: int | None
#   gender: list[str] | None
#   education_levels: list[str] | None
#   year_of_study: str | None
#   academic_year: str
#   provider: str
#   name: str
#   opening_date: str  (YYYY-MM-DD, in future relative to 2026-10-15)
#   deadline: str
# ---------------------------------------------------------------------------

# We build templates programmatically to cover diverse eligibility combinations.

def _scholarship_template(
    name: str,
    provider: str,
    education_levels: list[str] | None,
    eligible_courses: list[str] | None,
    eligible_states: list[str] | None,
    eligible_categories: list[str] | None,
    min_pct: float | None,
    min_cgpa: float | None,
    max_income: int | None,
    gender: list[str] | None = None,
    year_of_study: list[str] | None = None,
) -> dict:
    """Build a fully-specified synthetic scholarship dict.

    All axes not explicitly restricted are set to their UNIVERSAL value so the
    deterministic engine can produce definitive eligible/ineligible verdicts
    rather than needs_verification.
    """
    # year_of_study: use universal "all years" when not restricted
    elig_years = year_of_study if year_of_study else ["all years"]
    return {
        "name": name,
        "provider": provider,
        "education_levels": education_levels,
        "eligible_courses": eligible_courses,
        "eligible_states": eligible_states,
        "eligible_categories": eligible_categories,
        "minimum_percentage": min_pct,
        "minimum_cgpa": min_cgpa,
        "maximum_income": max_income,
        "gender": gender,
        # Application period: explicitly open window (2026-09-01 to 2027-03-31)
        "opening_date": "2026-09-01",
        "deadline": "2027-03-31",
        # Year-of-study and academic year axes
        "eligible_years": elig_years,
        "year_of_study": elig_years,
        "eligible_academic_years": [ACADEMIC_YEAR],
        "academic_year": ACADEMIC_YEAR,
        # Declare income/academic unrestricted when None (to avoid needs_verification)
        "eligibility_requirements": {
            "income": {
                "published": True,
                "status": "unrestricted",
                "evidence": "No income restriction published",
            } if max_income is None else {},
            "academic": {
                "published": True,
                "status": "unrestricted",
                "evidence": "No academic threshold published",
            } if (min_pct is None and min_cgpa is None) else {},
        },
    }


def _build_synthetic_scholarships() -> list[dict]:
    """Generate ~50–100 fully-specified synthetic scholarship templates."""
    templates = []

    # --- All-India, all-category, UG engineering ---
    templates.append(_scholarship_template(
        "National Merit Scholarship for Engineering (Synthetic)",
        "Synthetic Provider A",
        education_levels=["undergraduate"],
        eligible_courses=["stem-related fields"],
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=60.0, min_cgpa=None, max_income=800000,
    ))

    # --- SC/ST specific, all states, low income ---
    templates.append(_scholarship_template(
        "SC/ST Merit Award (Synthetic)",
        "Synthetic Provider B",
        education_levels=["undergraduate", "postgraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["SC", "ST"],
        min_pct=50.0, min_cgpa=None, max_income=250000,
    ))

    # --- OBC, all India, UG ---
    templates.append(_scholarship_template(
        "OBC Post-Matric Scholarship (Synthetic)",
        "Synthetic Provider C",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["OBC"],
        min_pct=55.0, min_cgpa=None, max_income=300000,
    ))

    # --- Women only, STEM, all India ---
    templates.append(_scholarship_template(
        "Women in STEM Scholarship (Synthetic)",
        "Synthetic Provider D",
        education_levels=["undergraduate"],
        eligible_courses=["stem-related fields"],
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=65.0, min_cgpa=None, max_income=400000,
        gender=["female"],
    ))

    # --- Bihar state specific, SC/ST ---
    templates.append(_scholarship_template(
        "Bihar SC/ST Merit Scholarship (Synthetic)",
        "Synthetic Provider E",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["Bihar"],
        eligible_categories=["SC", "ST"],
        min_pct=55.0, min_cgpa=None, max_income=200000,
    ))

    # --- Maharashtra, all categories, UG ---
    templates.append(_scholarship_template(
        "Maharashtra State Scholarship (Synthetic)",
        "Synthetic Provider F",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["Maharashtra"],
        eligible_categories=["all categories"],
        min_pct=60.0, min_cgpa=None, max_income=600000,
    ))

    # --- Postgraduate, STEM, all India ---
    templates.append(_scholarship_template(
        "PG STEM Research Fellowship (Synthetic)",
        "Synthetic Provider G",
        education_levels=["postgraduate"],
        eligible_courses=["stem-related fields"],
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=70.0, min_cgpa=7.5, max_income=None,
    ))

    # --- EWS, all India, general UG ---
    templates.append(_scholarship_template(
        "EWS Higher Education Award (Synthetic)",
        "Synthetic Provider H",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["EWS"],
        min_pct=60.0, min_cgpa=None, max_income=800000,
    ))

    # --- Disability specific ---
    templates.append(_scholarship_template(
        "Scholarship for Differently Abled (Synthetic)",
        "Synthetic Provider I",
        education_levels=["undergraduate", "postgraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=45.0, min_cgpa=None, max_income=500000,
    ))

    # --- High academic bar, all categories ---
    templates.append(_scholarship_template(
        "Excellence Scholarship High CGPA (Synthetic)",
        "Synthetic Provider J",
        education_levels=["undergraduate"],
        eligible_courses=["stem-related fields"],
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=85.0, min_cgpa=8.5, max_income=None,
    ))

    # --- Specific northeast states ---
    for state in ["Arunachal Pradesh", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Sikkim", "Tripura"]:
        templates.append(_scholarship_template(
            f"{state} Tribal Scholarship (Synthetic)",
            "Synthetic Provider K",
            education_levels=["undergraduate"],
            eligible_courses=None,
            eligible_states=[state],
            eligible_categories=["ST", "SC"],
            min_pct=45.0, min_cgpa=None, max_income=200000,
        ))

    # --- B.Tech specific courses ---
    templates.append(_scholarship_template(
        "CSE/IT Engineering Scholarship (Synthetic)",
        "Synthetic Provider L",
        education_levels=["undergraduate"],
        eligible_courses=["B.Tech Computer Science and Engineering", "B.Tech Information Technology"],
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=70.0, min_cgpa=None, max_income=500000,
    ))

    # --- Medical/MBBS specific ---
    templates.append(_scholarship_template(
        "Medical Education Award (Synthetic)",
        "Synthetic Provider M",
        education_levels=["undergraduate"],
        eligible_courses=["MBBS", "B.Pharm"],
        eligible_states=["all india"],
        eligible_categories=["SC", "ST", "OBC"],
        min_pct=60.0, min_cgpa=None, max_income=400000,
    ))

    # --- SC/ST PG ---
    templates.append(_scholarship_template(
        "SC/ST Postgraduate Fellowship (Synthetic)",
        "Synthetic Provider N",
        education_levels=["postgraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["SC", "ST"],
        min_pct=55.0, min_cgpa=None, max_income=None,
    ))

    # --- General merit, very low income ---
    templates.append(_scholarship_template(
        "BPL Merit Award (Synthetic)",
        "Synthetic Provider O",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=50.0, min_cgpa=None, max_income=100000,
    ))

    # --- Karnataka state, SC/ST/OBC ---
    templates.append(_scholarship_template(
        "Karnataka State Minority Scholarship (Synthetic)",
        "Synthetic Provider P",
        education_levels=["undergraduate", "postgraduate"],
        eligible_courses=None,
        eligible_states=["Karnataka"],
        eligible_categories=["SC", "ST", "OBC"],
        min_pct=55.0, min_cgpa=None, max_income=350000,
    ))

    # --- All-India, first-year UG only ---
    templates.append(_scholarship_template(
        "Fresher UG Grant (Synthetic)",
        "Synthetic Provider Q",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=60.0, min_cgpa=None, max_income=500000,
        year_of_study=["1st year"],
    ))

    # --- OBC/EWS combined ---
    templates.append(_scholarship_template(
        "OBC and EWS Merit Scholarship (Synthetic)",
        "Synthetic Provider R",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["OBC", "EWS"],
        min_pct=58.0, min_cgpa=None, max_income=400000,
    ))

    # --- Women-only postgraduate ---
    templates.append(_scholarship_template(
        "Women PG Excellence Award (Synthetic)",
        "Synthetic Provider S",
        education_levels=["postgraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=60.0, min_cgpa=None, max_income=None,
        gender=["female"],
    ))

    # --- Uttarakhand/Himachal Pradesh hill states ---
    for state in ["Uttarakhand", "Himachal Pradesh"]:
        templates.append(_scholarship_template(
            f"{state} Hill Region Scholarship (Synthetic)",
            "Synthetic Provider T",
            education_levels=["undergraduate"],
            eligible_courses=None,
            eligible_states=[state],
            eligible_categories=["all categories"],
            min_pct=55.0, min_cgpa=None, max_income=300000,
        ))

    # --- Diploma level ---
    templates.append(_scholarship_template(
        "Diploma Engineering Award (Synthetic)",
        "Synthetic Provider U",
        education_levels=["diploma"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["SC", "ST", "OBC"],
        min_pct=50.0, min_cgpa=None, max_income=200000,
    ))

    # --- Narrow income band ---
    templates.append(_scholarship_template(
        "Sub-Poverty Merit Award (Synthetic)",
        "Synthetic Provider V",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=45.0, min_cgpa=None, max_income=80000,
    ))

    # --- High income, no restriction ---
    templates.append(_scholarship_template(
        "Open Merit Excellence (Synthetic)",
        "Synthetic Provider W",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["all india"],
        eligible_categories=["all categories"],
        min_pct=90.0, min_cgpa=9.0, max_income=None,
    ))

    # --- Tamil Nadu specific ---
    templates.append(_scholarship_template(
        "Tamil Nadu State SC Scholarship (Synthetic)",
        "Synthetic Provider X",
        education_levels=["undergraduate"],
        eligible_courses=None,
        eligible_states=["Tamil Nadu"],
        eligible_categories=["SC"],
        min_pct=50.0, min_cgpa=None, max_income=200000,
    ))

    return templates


def _profile_group_key(profile: dict) -> str:
    """Pseudonymous stable group identifier — no real student data."""
    key_parts = "|".join(
        str(profile.get(k, ""))
        for k in ("education_level", "course", "state", "category", "gender",
                  "cgpa", "percentage", "annual_income", "year_of_study")
    )
    return hashlib.sha256(key_parts.encode()).hexdigest()[:16]


def _build_profiles() -> list[dict]:
    """Generate diverse fictional student profiles with fixed seed."""
    profiles: list[dict] = []

    def _add(edu_level, course, state, category, gender, cgpa, pct, income,
             year_of_study, disability=False, first_gen=False, intl=False):
        profiles.append({
            "education_level": edu_level,
            "course": course,
            "state": state,
            "category": category,
            "gender": gender,
            "cgpa": cgpa,
            "cgpa_scale": 10,
            "percentage": pct,
            "annual_income": income,
            "year_of_study": year_of_study,
            "academic_year": ACADEMIC_YEAR,
            "disability": disability,
            "first_generation": first_gen,
            "international_student": intl,
            "nationality": "Indian",
        })

    ug_sample_courses = [
        "B.Tech Computer Science and Engineering",
        "B.Tech Mechanical Engineering",
        "B.Sc Physics",
        "B.Sc Mathematics",
        "B.Com",
        "BA",
        "BCA",
        "MBBS",
        "B.Tech Information Technology",
        "B.Tech Electrical Engineering",
    ]
    pg_sample_courses = [
        "M.Tech Computer Science",
        "M.Sc Physics",
        "MBA",
        "MCA",
    ]

    # UG profiles: course × state × category grid
    for course in ug_sample_courses:
        for state in RNG.sample(STATES, 12):
            for category in CATEGORIES:
                gender = RNG.choice(GENDERS)
                cgpa = RNG.choice(CGPAS)
                pct = RNG.choice(PERCENTAGES)
                income = RNG.choice(INCOMES)
                year = RNG.choice(YEARS_OF_STUDY_UG)
                first_gen = RNG.choice([True, False])
                _add("undergraduate", course, state, category, gender,
                     cgpa, pct, income, year, first_gen=first_gen)

    # PG profiles
    for course in pg_sample_courses:
        for state in RNG.sample(STATES, 8):
            for category in CATEGORIES:
                gender = RNG.choice(GENDERS)
                cgpa = RNG.choice(CGPAS[-8:])
                pct = RNG.choice(PERCENTAGES[-10:])
                income = RNG.choice(INCOMES[:10])
                _add("postgraduate", course, state, category, gender,
                     cgpa, pct, income, "1st year")

    # Diploma profiles
    for course in DIPLOMA_COURSES:
        for state in RNG.sample(STATES, 6):
            for category in ["SC", "ST", "OBC", "General"]:
                _add("diploma", course, state, category, RNG.choice(GENDERS),
                     RNG.choice(CGPAS[:8]), RNG.choice(PERCENTAGES[:10]),
                     RNG.choice(INCOMES[:8]), "1st year")

    # Female-only profiles (for gender-restricted scholarships)
    for course in ug_sample_courses[:6]:
        for state in RNG.sample(STATES, 10):
            cgpa = RNG.choice(CGPAS)
            pct = RNG.choice(PERCENTAGES)
            income = RNG.choice(INCOMES[:12])
            category = RNG.choice(CATEGORIES)
            year = RNG.choice(YEARS_OF_STUDY_UG)
            _add("undergraduate", course, state, category, "Female",
                 cgpa, pct, income, year, first_gen=True)
            _add("postgraduate", "M.Tech Computer Science", state, category, "Female",
                 RNG.choice(CGPAS[-6:]), RNG.choice(PERCENTAGES[-8:]),
                 RNG.choice(INCOMES[:8]), "1st year")

    # High-income profiles (should fail income-restricted scholarships)
    for state in RNG.sample(STATES, 8):
        _add("undergraduate", "B.Tech Computer Science and Engineering", state,
             "General", "Male", 8.5, 80, 2500000, "2nd year")

    # Low CGPA / percentage (fail academic thresholds)
    for state in RNG.sample(STATES, 8):
        _add("undergraduate", "B.Tech Mechanical Engineering", state,
             "OBC", "Female", 5.0, 45, 120000, "1st year")

    # Disability profiles
    for state in RNG.sample(STATES, 8):
        category = RNG.choice(CATEGORIES)
        _add("undergraduate", "B.Sc Physics", state, category, RNG.choice(GENDERS),
             RNG.choice(CGPAS), RNG.choice(PERCENTAGES), RNG.choice(INCOMES[:10]),
             "2nd year", disability=True)

    # Northeast states
    northeast = ["Arunachal Pradesh", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Sikkim", "Tripura", "Assam"]
    for state in northeast:
        for category in ["ST", "SC", "General"]:
            for gender in ["Female", "Male"]:
                _add("undergraduate", "B.Sc Mathematics", state, category, gender,
                     RNG.choice(CGPAS), RNG.choice(PERCENTAGES), RNG.choice(INCOMES[:8]),
                     "1st year")

    # First-year UG only profiles (for year_of_study restricted scholarships)
    for state in RNG.sample(STATES, 6):
        _add("undergraduate", "B.Tech Computer Science and Engineering", state,
             RNG.choice(CATEGORIES), RNG.choice(GENDERS),
             RNG.choice(CGPAS), RNG.choice(PERCENTAGES), RNG.choice(INCOMES[:10]),
             "1st year")
        _add("undergraduate", "B.Tech Computer Science and Engineering", state,
             RNG.choice(CATEGORIES), RNG.choice(GENDERS),
             RNG.choice(CGPAS), RNG.choice(PERCENTAGES), RNG.choice(INCOMES[:10]),
             "3rd year")  # Should fail year_of_study=["1st year"] scholarships

    return profiles


def _build_row(profile: dict, scholarship: dict, label: int) -> dict:
    """Assemble a single CSV row matching FEATURE_SCHEMA + label + student_group."""
    return {
        "course": profile.get("course"),
        "state": profile.get("state"),
        "category": profile.get("category"),
        "cgpa": profile.get("cgpa"),
        "percentage": profile.get("percentage"),
        "annual_income": profile.get("annual_income"),
        "gender": profile.get("gender"),
        "year_of_study": profile.get("year_of_study"),
        "scholarship_provider": scholarship.get("provider"),
        "eligible_courses": "|".join(
            scholarship.get("eligible_courses") or []
        ),
        "eligible_states": "|".join(
            scholarship.get("eligible_states") or []
        ),
        "eligible_categories": "|".join(
            scholarship.get("eligible_categories") or []
        ),
        "minimum_cgpa": scholarship.get("minimum_cgpa"),
        "minimum_percentage": scholarship.get("minimum_percentage"),
        "maximum_income": scholarship.get("maximum_income"),
        "label": label,
        "student_group": _profile_group_key(profile),
    }


def build_dataset(output_path: Path | str) -> dict:
    """Generate the bootstrap dataset and write to *output_path*.

    Returns a summary dict with class counts and metadata.
    """
    output_path = Path(output_path)
    profiles = _build_profiles()
    scholarships = _build_synthetic_scholarships()

    rows: list[dict] = []
    skipped_nv = 0
    errors = 0

    # Use a fixed date in 2026 within the scholarship open window (2026-09-01 to 2027-03-31)
    fixed_today = date(2026, 10, 15)

    for profile in profiles:
        for scholarship in scholarships:
            try:
                result = evaluate(profile, scholarship, today=fixed_today)
            except Exception:
                errors += 1
                continue

            status = result.get("status")
            if status == "eligible":
                rows.append(_build_row(profile, scholarship, 1))
            elif status == "ineligible":
                rows.append(_build_row(profile, scholarship, 0))
            else:
                # needs_verification — skip per AGENTS.md rules
                skipped_nv += 1

    if not rows:
        raise RuntimeError(
            "No eligible or ineligible pairs were produced. "
            "Check that the eligibility engine and synthetic scholarship templates are correct."
        )

    # Deduplicate on all FEATURE_SCHEMA + label columns.
    seen: set[tuple] = set()
    deduped: list[dict] = []
    for row in rows:
        key = tuple(row[c] for c in FEATURE_SCHEMA + ["label"])
        if key not in seen:
            seen.add(key)
            deduped.append(row)

    # Count class balance.
    n_eligible = sum(1 for r in deduped if r["label"] == 1)
    n_ineligible = sum(1 for r in deduped if r["label"] == 0)

    # Write CSV.
    fieldnames = FEATURE_SCHEMA + ["label", "student_group"]
    with open(output_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(deduped)

    summary = {
        "output": str(output_path),
        "profiles_generated": len(profiles),
        "synthetic_scholarship_templates": len(scholarships),
        "pairs_evaluated": len(profiles) * len(scholarships),
        "pairs_eligible": n_eligible,
        "pairs_ineligible": n_ineligible,
        "pairs_needs_verification_skipped": skipped_nv,
        "pairs_error_skipped": errors,
        "total_rows": len(deduped),
        "class_balance": {"eligible_1": n_eligible, "ineligible_0": n_ineligible},
        "note": (
            "BOOTSTRAP DATASET — synthetic rule-derived labels only. "
            "Labels generated by the deterministic eligibility engine applied to "
            "synthetic scholarship templates with fully-specified eligibility fields. "
            "NOT real student outcomes. Establishes software behaviour only."
        ),
    }
    return summary


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(_PROJECT_ROOT / "training.csv"),
        help="Path to write the output CSV (default: training.csv)",
    )
    args = parser.parse_args()

    print("Generating bootstrap training dataset …")
    summary = build_dataset(args.output)
    print(json.dumps(summary, indent=2))
    print()
    print("NOTE: Labels are rule-derived (synthetic). Do NOT treat as real outcomes.")
