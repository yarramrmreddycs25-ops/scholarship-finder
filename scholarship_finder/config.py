from pathlib import Path
import os
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parents[1]
for _env_file in (BASE / ".env", BASE.parent / ".env"):
    if _env_file.exists():
        load_dotenv(_env_file)
DB_PATH = (
    Path(os.getenv("SCHOLARSHIP_DB_PATH") or BASE / "scholarships.sqlite3")
    .expanduser()
    .resolve()
)
MODEL_PATH = BASE / "eligibility_model.joblib"
UPLOAD_LIMIT = 2 * 1024 * 1024
STATUSES = [
    "Interested",
    "Saved / Shortlisted",
    "Preparing documents",
    "Preparing",
    "Ready to apply",
    "Application submitted",
    "Applied",
    "Under review",
    "Under Verification",
    "Shortlisted",
    "Selected",
    "Awarded",
    "Approved",
    "Rejected",
    "Withdrawn",
    "Not Applied",
    "Started",
    "Documents Uploaded",
    "Submitted",
]


FEATURE_SCHEMA = [
    "course",
    "state",
    "category",
    "cgpa",
    "percentage",
    "annual_income",
    "gender",
    "year_of_study",
    "scholarship_provider",
    "eligible_courses",
    "eligible_states",
    "eligible_categories",
    "minimum_cgpa",
    "minimum_percentage",
    "maximum_income",
]


import logging

log = logging.getLogger("scholarship_finder")
