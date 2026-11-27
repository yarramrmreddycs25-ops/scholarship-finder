# Database migrations and rollback

Current head: **`0014_detach_deleted_application_history`**. Use the existing Alembic chain; never edit a user's database through import-time schema changes or reset it to pass a test.

| Revision | Purpose |
|---|---|
| `0001_legacy` | Adopt/create original schema without replacing legacy records |
| `0002_normalized` | Typed scholarship fields, unknown reasons and evidence while retaining legacy JSON |
| `0003_auth` | Accounts, sessions, nullable legacy profile ownership and document results |
| `0004_catalogue` | Independent verification evidence and append-only catalogue audit |
| `0005_sources` | Permission/health registry and source-policy history |
| `0006_extraction` | Source identifiers/canonical URL duplicate-prevention history |
| `0007_links` | Separate official destination reviews and audit history |
| `0008_documents` | Field evidence, confirmation and stale-profile metadata |
| `0009_jobs` | Durable owner-scoped job table, state, leases and index |
| `0010_discovery` | Retained source archive, discovery evidence and schedules |
| `0011_source_http` | Source-specific request intervals, response cache and host pacing |
| `0012_active_catalogue` | Inactive-by-default legacy catalogue flag and append-only direct-management audit |
| `0013_scholarship_soft_delete` | Audited `deleted_at` tombstones; preserves rows and linked user history while excluding deleted scholarships from normal catalogue reads |
| `0014_detach_deleted_application_history` | Allows historical application rows to remain after a scholarship is permanently deleted, retaining the former scholarship ID on the application row |

## Upgrade

Stop the web process before migration. Keep the database and signing/model/private configuration outside Git and source releases.

```sh
.venv/bin/python tools/db.py current
.venv/bin/python tools/db.py upgrade head
```

For another database, pass `--db /absolute/path/database.sqlite3` before the action or consistently export `SCHOLARSHIP_DB_PATH`. The migration runner uses SQLite writer locking, takes a verified online backup before changing an existing database, compares retained row counts/legacy values and checks integrity/foreign keys. `SCHOLARSHIP_BACKUP_DIR` can select private persistent backup storage. An empty database can be migrated through the same chain; production startup refuses to initialize it implicitly. Do not copy over a running SQLite file.

## Rehearsal

```sh
.venv/bin/python tools/validate_job_migration.py
```

This makes an online copy, upgrades it, downgrades the **disposable copy** to `0008_documents`, upgrades again, and compares every existing table value. The production database is untouched unless `--apply` is explicitly supplied. Full tests also exercise legacy revisions on synthetic/disposable databases. No production data is used for destructive checks. The historical document/source/job tables remain in the chain to preserve legacy data; their former OCR and collection workflows are retired.

## Rollback

Stop all processes and take another verified backup. Deploy code matching the intended schema. With empty job history, `python tools/db.py downgrade 0008_documents` is supported. Nonempty job history refuses downgrade; earlier revisions likewise refuse to drop populated account/document/audit/source/link/identity histories. Do not bypass those guards or delete tests/history. Use a separately reviewed archive/restore plan if rollback would otherwise discard data.

`0012_active_catalogue` downgrade refuses to discard any direct-management audit history or active catalogue entries. The preferred recovery for entered data is to preserve the current database and restore the verified task/operation backup only while stopped. Restoring an older backup can lose changes made after that snapshot. Preserve the current database and signing key first, verify the selected backup, restore only while stopped, check integrity/ownership, and restart matching code. Never expose the historical unauthenticated app as a rollback shortcut. PostgreSQL migration/backup support has not been implemented; SQLite-specific safeguards deliberately fail closed.

`0013_scholarship_soft_delete` adds a nullable tombstone only. It performs no record deletion or status promotion. Downgrade refuses while any tombstones exist because removing them would make those records visible again. Restore the verified pre-migration backup or explicitly review each tombstone before a downgrade; never clear the marker automatically.

`0014_detach_deleted_application_history` adds a nullable current scholarship reference and an unlinked former ID for application history. Downgrade refuses once any application has been detached, because that would discard the reference or make its foreign key invalid. The permanent scholarship deletion utility backs up the database and any rewritten seed JSON before it purges scholarship-specific child history.

See [deployment procedures](../docs/deployment.md), [architecture](../docs/architecture.md) and [final measured results](../FINAL_TEST_REPORT.md). Historical task notes and original versions remain in the workspace/checkpoint; they do not supersede this revision/status.
