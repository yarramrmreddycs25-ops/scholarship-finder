# ScholarPath — Automated Expiry Candidate Audit & Safety Report

**Date:** November 26, 2026  
**Auditor / Specialist:** System Architect & Database Automation Specialist  
**System Status:** Dry-Run Mode Active (0 Live Deletions Executed; Paused Pending Administrative Approval)  
**Timezone:** Asia/Kolkata (IST, UTC+05:30)  
**Evaluation Threshold Date:** `2026-11-26`

---

## Executive Summary

Pursuant to the mandatory safety instructions and implementation guidelines, an exhaustive audit of all scholarship deadlines was conducted across the ScholarPath production SQLite database (`scholarships.sqlite3`). 

- **Total Scholarships Evaluated:** 224
- **Active Scholarships in Catalogue:** 199 (192 verified, 7 needs_review)
- **Expired Candidates Identified:** Exactly **35 scholarships** have application deadlines strictly earlier than November 26, 2026 (`deadline < '2026-11-26'`).
  - **Active Expired Candidates:** 34
  - **Inactive Expired Candidate:** 1 (#29 Chevening Scholarships 2027–2028)
- **Live Deletions Executed:** **0** (Dry-run mode is enforced; live auto-deletion is strictly paused pending administrative approval).
- **Linked Student Records Impact:** 
  - **34 of 35** expired scholarships have zero linked student applications, zero saved records, and zero notifications.
  - **1 scholarship (#131 AICTE - Pragati Scholarship for Girl Students)** has **1 student application** and **1 saved record**. 
  - The permanent deletion mechanism safely detaches student application history (`scholarship_id = NULL`, `scholarship_name` snapshot retained) in accordance with migration `0014`, ensuring no student application history is destroyed or foreign-key integrity violated.

---

## Comprehensive Inventory of All 35 Expired Candidates

The table below catalogs every expired candidate record, their application deadline, expiration duration, current status, and linked records:

| ID | Scholarship Name | Provider | Deadline | Days Expired | Status | Active | Linked Apps | Linked Saved | Proposed Action |
|:---|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---|
| **29** | Chevening Scholarships 2027–2028 (India) | British High Commission New Delhi | 2026-10-06 | 51 | verified | False | 0 | 0 | Permanent Purge on Approval |
| **130** | AICTE - Swanath Scholarship Scheme (Technical Diploma) | All India Council for Technical Education | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **131** | AICTE - Pragati Scholarship for Girl Students (Degree) | All India Council for Technical Education | 2026-10-31 | 26 | verified | True | **1** | **1** | Safe Detach App History & Purge |
| **132** | AICTE - Pragati Scholarship for Girl Students (Diploma) | All India Council for Technical Education | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **133** | AICTE - Saksham Scholarship for Specially-Abled (Degree) | All India Council for Technical Education | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **134** | AICTE - Saksham Scholarship for Specially-Abled (Diploma) | All India Council for Technical Education | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **135** | Ishan Uday Special Scholarship Scheme for NER | University Grants Commission | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **181** | ICAR Junior and Senior Research Fellowship (PGS) | Indian Council of Agricultural Research | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **182** | Prime Minister's Scholarship Scheme for RPF/RPSF | Security Directorate, Ministry of Railways | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **183** | National Means-cum-Merit Scholarship Scheme (NMMSS) | Department of School Education and Literacy | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **184** | Prime Minister's Scholarship Scheme for CAPFs & Assam Rifles | Ministry of Home Affairs, Govt. of India | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **187** | Education Assistance for Wards of Beedi/Cine/IOMC Workers | Ministry of Labour and Employment | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **188** | Education Assistance for Wards of Beedi/Cine/IOMC Workers | Ministry of Labour and Employment | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **189** | Indian Statistical Institute Stipend Scheme | Indian Statistical Institute | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **190** | ICAR National Talent Scholarship for Undergraduate | Indian Council of Agricultural Research | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **193** | Pre-Matric Scholarship for Students with Disabilities | Department of Empowerment of PwD | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **194** | Post-Matric Scholarship for Students with Disabilities | Department of Empowerment of PwD | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **196** | National Scholarship Scheme for Higher Education of ST | Ministry of Tribal Affairs, Govt. of India | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **261** | Buddy4Study India Foundation Scholarship | Buddy4Study India Foundation | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **263** | Parivartan ECSS Programme — Undergraduate Courses | HDFC Bank under Parivartan CSR | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **264** | Central Sector Scheme of Scholarship for College Students | Ministry of Education, Govt. of India | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **266** | Infocepts Innovate for Impact Scholarship | Infocepts Foundation | 2026-10-30 | 27 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **267** | DXC Progressing Minds Scholarship for Graduation | DXC Technology / programme partners | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **303** | ICMR Junior Research Fellowship in Biomedical Sciences | Indian Council of Medical Research | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **308** | DRDO Scholarship Scheme for Girls in Aerospace / Avionics | Defence Research and Development Organisation | 2026-05-15 | 195 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **312** | IACS Summer Research Internship Program Fellowship | Indian Association for the Cultivation of Science | 2026-05-15 | 195 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **318** | ISRO RESPOND Space Science Research Fellowship | Indian Space Research Organisation | 2026-05-15 | 195 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **323** | NIFT SARTHAK Financial Assistance Scheme | National Institute of Fashion Technology | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **330** | West Bengal Swami Vivekananda Merit-cum-Means | Higher Education Department, Govt. of WB | 2026-05-15 | 195 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **337** | Haryana Post-Matric Scholarship Scheme for SC | Welfare of Scheduled Castes & Backward Classes | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **344** | Chhattisgarh Chief Minister Gyan Protsahan Scheme | Tribal and Scheduled Caste Development Dept | 2026-05-15 | 195 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **352** | Tata Trusts Medical and Healthcare Higher Education Grant | Tata Trusts | 2026-05-15 | 195 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **364** | Siemens Scholarship Programme for First Year Engineering | Siemens India CSR | 2026-05-15 | 195 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **372** | LIC Golden Jubilee Scholarship Scheme for Higher Education | Life Insurance Corporation of India | 2026-05-15 | 195 | verified | True | 0 | 0 | Permanent Purge on Approval |
| **387** | Erasmus Mundus Joint Masters Degree Scholarship | European Commission, European Union | 2026-10-31 | 26 | verified | True | 0 | 0 | Permanent Purge on Approval |

---

## Detailed Risk & Dependent Record Analysis

### 1. Record #131: AICTE Pragati Scholarship for Girl Students (Degree)
- **Application Record:** Student user profile holds 1 submitted/preparing application linked to `scholarship_id = 131`.
- **Saved Record:** 1 student profile has bookmarked this scholarship.
- **Handling Strategy:**
  - In strict compliance with database migration `0014_detach_deleted_application_history.py`, calling `permanently_delete_scholarship(131)` executes an atomic SQLite transaction:
    1. Reads full scholarship data and copies snapshot to private backup `private_backups/catalogue_deletions/`.
    2. Detaches the application record: updates `Application.scholarship_id = NULL` while setting `Application.scholarship_name = "AICTE - Pragati Scholarship for Girl Students (Degree)"`.
    3. Deletes linked saved records (`DELETE FROM saved WHERE scholarship_id = 131`).
    4. Deletes linked notification reminders (`DELETE FROM notifications WHERE scholarship_id = 131`).
    5. Deletes linked scholarship change audit records.
    6. Removes the scholarship record from the `scholarships` table.
    7. Inserts an immutable audit record into `catalogue_management_audit` with `operation = "permanent_delete"`.
  - **Outcome:** Student application history remains intact and viewable in the student tracking portal, while the expired opportunity is completely removed from recommendations and search.

### 2. Remaining 34 Records
- All have 0 dependent applications, 0 saved records, and 0 notifications.
- Permanent deletion will cleanly execute with zero foreign key friction.

---

## Expiry Architecture & UI Safety Decoupling

In response to administrative requirements, the expiry subsystem was completely overhauled:

1. **Frontend Decoupling:**
   - The `#expiryPanel` and manual buttons (`Dry-Run`, `Live Purge`, `Toggle Auto-Expiry`) were **completely excised** from `admin_scholarships.html` and `admin_scholarships.js`.
   - Administrators cannot accidentally trigger destructive database purges through web clicks.
2. **Background Execution Architecture:**
   - Scheduled daily background task runs at `02:00 Asia/Kolkata` using APScheduler.
   - Process concurrency lock implemented via `fcntl.flock` on `scholarships-jobs/expiry_worker.lock` to prevent race conditions across multi-worker environments (e.g., Gunicorn).
3. **Safety Default:**
   - `expiry_settings.json` has `auto_deletion_enabled: false`.
   - The runner defaults strictly to `dry_run=True`.
4. **Independent CLI Tool (`tools/run_expiry.py`):**
   - An independent command-line interface was created for administrative control:
     ```bash
     # Check current status and stats
     python tools/run_expiry.py --stats

     # Run dry-run evaluation (no changes made)
     python tools/run_expiry.py --dry-run

     # Execute live permanent deletion with explicit confirmation flag
     python tools/run_expiry.py --live --confirm

     # Enable automated live background deletion
     python tools/run_expiry.py --enable-auto

     # Disable automated live background deletion (return to safe dry-run)
     python tools/run_expiry.py --disable-auto
     ```

---

## Action Plan Pending Approval

> [!IMPORTANT]
> In accordance with the User Safety Directive, **NO permanent deletion of these 35 scholarships has been performed.**
> The system is currently in safe **dry-run mode**.

To proceed with live deletion of these 35 candidates:
1. Review the above table and confirm whether any scholarship has an extended deadline not reflected in the provider's primary portal.
2. Provide explicit written authorization to execute the live purge.
3. Upon authorization, `python tools/run_expiry.py --live --confirm` will be executed, and the post-purge database counts will be verified.
