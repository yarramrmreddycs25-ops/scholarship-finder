# ScholarPath — Safe Project Cleanup and Unwanted File Removal Report

**Run Date:** 29 October 2026  
**Status:** Completed successfully  
**Verification:** 499 / 499 pytest tests passed | Ruff: 0 errors | Database audit: OK (0 foreign key errors)

---

## 1. Executive Summary

A comprehensive, non-destructive audit and cleanup of the ScholarPath project was performed. Every file in the repository was catalogued and verified against runtime references, test suites, database dependencies, and migration tools before any action was taken.

### Primary Safety Guarantees Preserved:
1. **Zero Database Modifications:** The production database (`scholarships.sqlite3`) and all its historical tables, schemas, migrations, users, profiles, applications, and scholarship records were untouched.
2. **Deterministic & ML Pipelines Preserved:** `eligibility_model.joblib`, `model_metadata.json`, `scholarships_verified_54.json`, `scholarships.json` (required default seed for bootstrap), `training.csv`, and `training_template.csv` remain intact and active.
3. **No File Deleted Without Quarantine:** All potentially redundant or duplicate project files were relocated into a dated, gitignored quarantine directory (`private_backups/quarantine_cleanup_20261029_182500/`) rather than permanently deleted.
4. **Zero Regressions:** Pytest test suite ran post-cleanup with **499 passed (100%)**, `ruff check .` passed with **0 errors**, and `tools/audit.py` confirmed 0 integrity or foreign-key issues.

---

## 2. File Categorization

### Category 1: Required (Must be retained)
These files are directly referenced by backend routes, frontend interfaces, background services, build systems, or automated test suites:
- **Core Application & Deployment:** `app.py`, `wsgi.py`, `gunicorn.conf.py`, `compose.yaml`, `Dockerfile`, `pyproject.toml`, `requirements*.txt`.
- **Application Modules:** All files under `scholarship_finder/` (including `routes/`, `eligibility_rules.py`, `ranking.py`, `relevance_learning.py`, `academic_advisor.py`, `bootstrap.py`, etc.).
- **Frontend Assets:** `index.html`, `script.js`, `style.css`, `ui.js`, `page_nav.js`, `admin_scholarships.html`, `admin_scholarships.js`, `admin_review.html`, `admin_review.js`, `auth.html`, `auth.js`, `ranking_lab.html`, `ranking_lab.js`, `content_lab.html`, `content_lab.js`, `scholarship_details.js`, `academic_advisor.js`.
- **Active Data Assets:**
  - `scholarships.sqlite3`: Canonical SQLite database (120 scholarships, 100 verified).
  - `scholarships_verified_54.json`: 54 verified official scholarships dataset.
  - `scholarships.json`: Essential fallback seed referenced by `scholarship_finder/bootstrap.py` line 20.
  - `training.csv` & `training_template.csv`: Model training dataset and validated template.
  - `eligibility_model.joblib` & `model_metadata.json`: Machine learning recommendation artifacts.
- **Maintenance & Release Tools:** `tools/audit.py`, `tools/clean_generated.py`, `tools/build_release.py`, `tools/file_inventory.py`, `tools/db_backup.py`, `tools/alembic_db.py`.
- **Test Infrastructure:** `tests.py`, `conftest.py`, `security_test_support.py`, all `test_*.py` test files, and `e2e/`.
- **Documentation & Task Reports:** `AGENTS.md`, `README.md`, `docs/*.md`, and canonical task reports (`TASK*_REPORT.md`, `FILE_AUDIT.md`, `ML_INTEGRATION_REPORT.md`, `CURRENT_PROJECT_STATUS.md`).

---

### Category 2: Potentially Unnecessary / Ambiguous (Preserved in Quarantine)
These files were suspected of being redundant or obsolete. Rather than being deleted, they were safely moved to `private_backups/quarantine_cleanup_20261029_182500/` for recovery if needed:
- `Scholarship_Finder_Updated.zip` (55 KB legacy ZIP archive dated Oct 23, 2026).
- `scholarships.sqlite3.backup-20261023` (102 KB loose database backup from Oct 23, 2026).
- `scholarships.sqlite3.backup-repair-20261023` (262 KB loose database backup from Oct 23, 2026).
- `batch.json` (22 B temporary test fixture created during interactive testing).

---

### Category 3: Safe to Remove (Confirmed Temporary / Duplicate / Cache)
These files were confirmed to be build artifacts, duplicate OS metadata, or unreferenced draft duplicates:
- **Duplicate Documentation Drafts (Quarantined):**
  - `README 2.md` $\rightarrow$ Quarantined.
  - `docs/architecture 2.md` $\rightarrow$ Quarantined.
  - `docs/discovery-and-collection 2.md` $\rightarrow$ Quarantined.
  - `docs/authentication 2.md` $\rightarrow$ Quarantined.
- **Redundant Bytecode & Metadata (Deleted via `clean_generated.py`):**
  - 44 duplicate compiled bytecode files (`* 2.pyc`) located in `__pycache__` directories.
  - All `.DS_Store` macOS metadata files across workspace trees.
  - 153 stale cache files (2.35 MB) cleaned safely via `tools/clean_generated.py --apply`.

---

### Category 4: Sensitive or Critical (Never Delete)
The following directories and files are strictly protected from cleanup or deletion:
- `scholarships.sqlite3` & `instance/` (contains live DB, session secrets, and authentication keys).
- `private_backups/` (contains historical migration backups and the quarantine backup).
- `private_data/` (contains reviewer judgement logs and locks).
- `.git/` & `.venv/` (version control and Python virtual environment).

---

## 3. Quarantine Inventory

All files moved during this cleanup operation reside in:
`private_backups/quarantine_cleanup_20261029_182500/`

| Quarantined Path | Original Location | Size | Reason |
|---|---|---|---|
| `Scholarship_Finder_Updated.zip` | Root | 55 KB | Legacy zip archive from Oct 23 |
| `scholarships.sqlite3.backup-20261023` | Root | 100 KB | Redundant loose backup from Oct 23 |
| `scholarships.sqlite3.backup-repair-20261023` | Root | 256 KB | Redundant loose repair backup from Oct 23 |
| `README 2.md` | Root | 9.0 KB | Unreferenced macOS copy of README.md |
| `batch.json` | Root | 22 B | Temporary test json fixture |
| `docs/architecture 2.md` | `docs/` | 4.5 KB | Unreferenced macOS copy of architecture.md |
| `docs/authentication 2.md` | `docs/` | 2.8 KB | Unreferenced macOS copy of authentication.md |
| `docs/discovery-and-collection 2.md` | `docs/` | 3.5 KB | Unreferenced macOS copy of discovery-and-collection.md |

---

## 4. Verification & Validation Results

1. **Database Audit (`tools/audit.py --db scholarships.sqlite3`):**
   - Integrity Check: `["ok"]`
   - Foreign Key Issues: `0`
   - Total Scholarships: `120` (100 verified, 20 needs_review)
   - Users / Profiles / Sessions: All preserved.

2. **Full Pytest Suite:**
   - Ran: `pytest --ignore=e2e -q --tb=short`
   - Result: **499 passed, 1 warning (deprecation from scipy in sklearn)**
   - Pass Rate: **100%**

3. **Linter Check:**
   - Ran: `ruff check .`
   - Result: **All checks passed! (0 errors)**

4. **Recommendation & UI Regression Suite:**
   - Ran: `pytest test_recommendation_pipeline_regression.py test_ui_integration.py -v`
   - Result: **24 passed in 2.09s (100%)**
   - Verified that STEM/B.Tech matching, percentage/income thresholds, gender criteria, unknown criteria handling, and empty-state messaging operate as designed.
