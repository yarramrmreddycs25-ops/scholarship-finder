# Current architecture

The existing Flask application remains the composition root. app.py retains compatibility exports; wsgi.py creates the Gunicorn application. Route modules expose authentication, student profile/saved/tracking, verified catalogue browsing, recommendations/advising, scholarship details, administrator review/management and operational health APIs. SQLite is supported and Alembic history remains intact.

```mermaid
flowchart LR
  Browser[HTML / CSS / JavaScript] --> Flask[Flask + Flask-Login + CSRF]
  Flask --> Routes[Retained API and page routes]
  Routes --> Eligibility[Deterministic eligibility]
  Routes --> Rank[Explainable ranking / guarded model fallback]
  Routes --> Catalogue[Scholarship catalogue + audited management]
  Catalogue --> SQLite[(SQLite)]
  SQLite --> Backup[Verified online backup before writes]
  Routes --> Auth[Owner-scoped profiles, saved items and applications]
```

The catalogue is administered through manual entry and bulk import. No runtime web scraper, source-discovery workflow, OCR processor, document upload API or background collection worker remains. Historical source/document tables, models and versioned migrations remain to preserve database rows and relationships; they are not active product workflows. Deadline notification scheduling remains available through the existing explicit scheduler entry point. Link review is offline and does not fetch URLs.

The public catalogue, filters, recommendations and counters share the verified-publication policy. Missing eligibility values remain unknown. Existing AI code may use a model only when its stored status/evaluation permits it; otherwise recommendations remain deterministic. Synthetic tests do not establish trained-model performance.
