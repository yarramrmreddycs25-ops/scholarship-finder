# Task 21 conversion plan

## Protected baseline

Before editing, `tools/backup.py` created a SQLite online backup and verified its contents by comparing SQLite dumps. The backup is `private_backups/task21/pre-change/db/20261026T114356Z-52560805/scholarships.sqlite3` (mode `0600`); integrity is `ok`, foreign-key issues are zero. Counts include 2 users, 3 profiles, 29 scholarships, 2 applications, 113 source rows, 52 scrape runs, 22 catalogue audit entries, 120 source-policy audit entries, and 10 durable job rows. A source archive is `private_backups/task21/pre-change/project-files.tar.gz` (mode `0600`); it excludes databases, secrets, `.git`, virtualenv, private data, and existing backups.

## Dependency/removal plan

The source registry is not isolated: collection APIs, `app.py` compatibility imports, `routes/__init__.py`, durable jobs, worker maintenance, link URL policy, discovery pages, source status on the administrator dashboard, and a substantial retained test suite reference source modules. `ScrapeRun`, `Source`, source-policy audit/history and job rows are retained in the live schema. Deleting this dependency tree now would break import contracts, lose historical audit context, and risk the shared URL-validation/link checks. No scraping file or historical table will be deleted in this conversion. Instead, collection remains disabled by default and scheduled execution stays absent; the student recommendation path continues reading the same SQLite scholarship table. The administrator navigation and new database management UI are separated from collection controls. Any later physical deletion must be a separate cleanup with a complete reference scan, archival receipt, and compatibility test.

## Schema change

Revision `0012_active_catalogue` adds a non-null `scholarships.active` flag and a `catalogue_management_audit` table. Existing rows migrate inactive; no demo, rejected, incomplete, or legacy record becomes public by migration. The current record ID and all foreign-key relationships remain unchanged. New administrator-created records are inactive unless the administrator explicitly marks the record active and supplies current source-check and reuse-rights evidence. Public visibility continues to require the existing independent-verification proof. Deactivation and deletion are soft operations (`active = false`), so saved rows, applications, notifications and reminders retain their foreign keys and history.

Rollback on a disposable database is `tools/db.py downgrade 0011_source_http`; downgrade intentionally refuses while any scholarship remains active, protecting active-catalogue state from silent loss. For recovery after real catalogue edits, restore the verified pre-change/operation backup instead of downgrading away entered records. The migration and upgrade/downgrade/upgrade round trip are tested against temporary copies before any production database migration.

## Data and compatibility policy

No scholarship details, accounts, profiles, application history, source history, or audit rows are deleted. CRUD edits append field-level `scholarship_changes`; each mutating operation takes a verified online backup first. Duplicate imports are reported/skipped instead of overwriting existing facts. Unknown optional fields remain null. The current real catalogue remains empty unless an administrator enters and attests to genuine, source-backed information.

