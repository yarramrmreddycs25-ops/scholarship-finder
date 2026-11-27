# Retired source collection

Automated scholarship source fetching, discovery, source-management routes, parsers, and the collection worker have been removed from the active application. This document remains as a pointer for older task reports; it is not an operating procedure. Do not run source collection from historical instructions.

The SQLite source registry, policy evidence, scrape runs, job rows, related ORM mappings and Alembic revisions are retained solely to preserve existing data and relationships. No database migration or source-history deletion was performed for this code cleanup. Those records do not enable a fetch route or worker.

Use administrator manual entry or bulk import at /admin/scholarships and review unpublished records at /admin/review. Imports remain pending review; they are not automatically verified. See the current [README](../README.md), [architecture](architecture.md), [deployment guide](deployment.md), and [Task 24 cleanup report](../TASK24_CLEANUP_REPORT.md).
