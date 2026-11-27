# ScholarPath — Database Integrity & Verification Report

**Audit Date:** November 26, 2026  
**Auditor:** Database Administrator & Backend Specialist  
**Database Path:** `/Users/pradeep/coding/Scholarship /Scholarship 2/scholarships.sqlite3`  
**Database Size:** 14,553,088 bytes (13.88 MB)  
**Integrity Status:** Passed (0 Errors, 0 Foreign Key Violations)

---

## 1. Safety Backup Verification

Prior to any code modifications or system repairs, a timestamped snapshot of the live SQLite database was created and its integrity verified.

- **Backup Path:** `private_backups/system_repair_20261126T124055Z/scholarships.sqlite3`
- **Backup File Size:** 14,553,088 bytes
- **SHA-256 Checksum:** `06087796a5ca5417ae412bfd4847e0aa96c34b8c9d1a37c98c116cbe656ad981`
- **Manifest File:** `private_backups/system_repair_20261126T124055Z/manifest.json`
- **Backup Timestamp:** `2026-11-26T12:40:55.760117+00:00`

The backup is complete, byte-identical to the pre-modification state, and held in an append-only backup directory.

---

## 2. Table Record Counts & Baseline Comparisons

A full census of the live database tables was executed:

| Table Name | Description | Record Count | Notes / Status |
|:---|:---|:---:|:---|
| `scholarships` | Core scholarship registry | **224** | Intact. Baseline preserved. |
| `users` | User accounts (students + admins) | **32** | 30 students, 2 administrators |
| `profiles` | Student profile records | **34** | Includes test/admin profiles |
| `applications` | Student scholarship applications | **3** | All linked accounts valid |
| `saved` | Student bookmarked scholarships | **2** | All linked accounts valid |
| `notifications` | Deadline reminder notifications | **1** | Valid notification |
| `catalogue_management_audit` | Immutable audit trail | **14** | Reversible & permanent deletion logs |
| `official_links` | Destination proof records | **38** | Verified official links |
| `scholarship_changes` | Field-level modification history | **13** | Change audit trail |
| `alembic_version` | Schema migration state | **1** | Current revision: `0014_detach_deleted_application_history` |

---

## 3. Scholarship Status Breakdown

Within the core `scholarships` table (total 224 records):

```mermaid
pie title Scholarship Record Status Distribution
    "Verified Active" : 192
    "Needs Review Active" : 7
    "Needs Review Inactive" : 21
    "Verified Inactive" : 3
    "Archived" : 1
```

- **Active in Public Catalogue:** 199 records
  - `record_status = 'verified'`, `active = 1`: **192**
  - `record_status = 'needs_review'`, `active = 1`: **7**
- **Inactive / Non-Public:** 25 records
  - `record_status = 'needs_review'`, `active = 0`: **21**
  - `record_status = 'verified'`, `active = 0`: **3** (#29 Chevening, #59, #88)
  - `record_status = 'archived'`: **1**

---

## 4. Foreign Key & Relational Integrity

A deep foreign key consistency check was performed using SQLite's native PRAGMA commands:

```sql
PRAGMA foreign_key_check;
PRAGMA integrity_check;
```

**Results:**
- `PRAGMA foreign_key_check`: Returned **0 rows** (No orphaned records; all foreign keys resolve cleanly).
- `PRAGMA integrity_check`: Returned `ok`.
- Application foreign keys: All records in `applications` reference valid `users.id` and nullable `scholarships.id`.
- Profile foreign keys: All records in `profiles` reference valid `users.id`.
- Saved items foreign keys: All records in `saved` reference valid `users.id` and valid `scholarships.id`.

---

## 5. Schema Conformance & Normalization

All 224 scholarships conform to the typed schema established in migration `0002_normalized` through `0014_detach_deleted_application_history`.
- `data` column contains canonical JSON payloads.
- Normalized columns (`opening_date`, `deadline`, `award_amount_value`, `education_levels`, `eligible_states`, `eligible_categories`) are properly populated.
- SQLite journaling: Write-Ahead Logging (WAL) mode active, guaranteeing atomic transactions and concurrency safety.
