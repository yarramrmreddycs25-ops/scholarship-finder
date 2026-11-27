# Task 13 — frontend and UI integration

Completed in the existing Flask application, 26 October 2026. Tasks 1–12, existing entry point, authentication, CSRF, ownership, publication policy, eligibility rules, source permissions and model gates are preserved. No database schema change or migration was needed. No live source fetching, model training or production profile changes were performed.

## Student and administrator workflows

The application has ten separate hash-routed workspace views: overview, explorer, profile, documents, recommendations, advisor, saved, tracking, sources and models. The last two require administrator access. Existing scholarship details, authentication, candidate review and content/relevance lab routes remain working. Shared navigation connects standalone pages to the workspace. Old home/scholarships/advisor hash aliases remain supported. Unknown routes show a useful unavailable state.

The desktop sidebar becomes a mobile menu with keyboard focus containment, Escape dismissal and background inertness. Pages include a skip link, named controls, visible keyboard focus, status announcements, and loading, empty, error/retry and success states. System fonts work without third-party font requests. Styling uses a consistent forest/stone palette, wrapping text, responsive grids and locally scrollable administration tables.

Profiles have separate **Save profile** and **Save & get recommendations** buttons. Partial manual entry remains possible; absent restrictions remain unknown. Preferences and explicit false values survive save/reload. Document suggestions remain editable and unchecked by default. Only selected, explicitly confirmed fields can change the authenticated profile; uncertainty/conflict acknowledgements and stale-profile protections remain enforced.

Recommendations use the real read-only backend comparison of the saved profile and verified catalogue, preserving eligible, needs-verification and ineligible groups. Ranking is expressed in baseline points rather than fabricated match probabilities. Future cards, grading scale, slider and exact credit arithmetic use the Task 12 API and never save hypothetical grades. Saved scholarship cards and application tracking use the authenticated account. Withdrawn records retain private associations/history but expose an unavailable placeholder instead of unpublished scholarship content.

The explorer uses actual search/filter/pagination endpoints, reports real result counts and preserves query filters in the URL. Details use distinct official details and application destinations supplied by the verified-link policy. Missing links have an unavailable state; external actions use a new tab with `noopener noreferrer`. The UI never substitutes a homepage. Details load existing saved and tracking state before enabling changes, preventing accidental replacement when that read fails.

Administrators can inspect source permission/health, disabled automation reasons, collection history and errors; review candidates/demos/rejected records; inspect separate official destinations and audit history; and open human labelling/evaluation labs. Fetch buttons stay disabled without approved sources. Model overview reports the actual content-classifier, relevance-ranker and legacy predictor status separately, including unavailable models and real dataset/evaluation reports. Existing guarded operations remain connected; the UI does not activate models or verify scholarships by itself.

## Changes

Frontend: `index.html`, `style.css`, `script.js`, new `ui.js`, `auth.html`, `auth.js`, new `page_nav.js`, `document_review.js`, `scholarship_details.js`, `admin_review.html`, `admin_review.js`, `content_lab.html`, `content_lab.js`, `ranking_lab.html`, and `scholarship_finder/templates/scholarship_detail.html`.

Backend integration: `scholarship_finder/routes/recommendations.py` adds a read-only GET while retaining POST; `routes/profiles.py` supplies publication-safe unavailable saved/tracking placeholders; new `routes/ui.py` serves UI assets and administrator model summaries; `routes/web.py` adds actual status/options for the UI; `routes/__init__.py` and `access.py` register the additions without weakening role guards.

Validation/docs: new `test_ui_integration.py`, disposable `tools/browser_fixture_task13.py`, this document, README, and ignored local `reports/task13-*` evidence. The repository already contained the earlier tasks' changes and staged baseline files; those were preserved. No new staging or commit was performed.

## Functional evidence

- Full suite: **488 passed**, including 14 Task 13 integration cases. Existing optimizer deprecation warning in the isolated content-classifier training mechanics test remains non-failing.
- Legacy unittest suite: **30 passed**.
- Ruff, JavaScript syntax checks and `git diff --check`: passed.
- Tests exercise real authenticated/CSRF APIs, profile persistence and ownership, read-only recommendations/advisor, actual search/filter results, official destination separation, saved/tracking placeholders, OCR explicit confirmation, admin-only model aggregation, asset routes, unique IDs and navigation targets.

Browser validation uses the actual Flask app on port 5113 with a disposable SQLite database, random temporary accounts, synthetic documents and a conspicuous fixture banner. These are software fixtures, never genuine scholarship content, live link verification, permission evidence or real model metrics.

Observed browser outcomes:

1. Anonymous private-route sign-in gate; sign-in returns to the requested workspace. Manual profile save/reload preserves fields.
2. An unmatched search returns zero results; a Merit search returns exactly its fixture record. Recommendations show 1 eligible, 1 needs verification and 2 ineligible opportunities.
3. Save is reflected on internal details and the saved page. Details show distinct `provider.example/awards/academic` and `apply.example/academic` destinations. External fixture URLs were inspected, never fetched.
4. Application status saves as Applied, reloads correctly, then updates to Submitted in tracking. Reminder offsets 14 and 3 survive reload.
5. Retained OCR evidence initially leaves the profile untouched. Selecting only percentage, acknowledging the conflict and confirming updates it to 82.5 while CGPA stays 7.5.
6. The advisor reads those saved academics. Target 8.0 with 60 completed/60 remaining credits yields future GPA 8.5, exact 17/2. The +0.5 future gap is visible; domicile failure remains disqualifying.
7. Mobile menu opens, closes using Escape and routes correctly. All ten workspace views have `scrollWidth == client viewport width` at the measured 383-pixel mobile width; administrator review also measured 383/383. The earlier desktop recommendation capture is 1440×1000 with no major layout overflow.
8. Administrator source fetching is disabled with an intelligible policy reason; scrape errors and actual unavailable model states are visible. Candidate review includes unpublished/demo records, separate from the public catalogue, and opens the official-link evidence controls.

Screenshots: [desktop recommendations](../reports/task13-recommendations-desktop.png), [mobile home](../reports/task13-home-mobile.png), [OCR confirmation](../reports/task13-ocr-mobile.png), [GPA advisor](../reports/task13-advisor-mobile.png), [source page](../reports/task13-sources-mobile.png). Full-page captures were scaled by the browser; use the desktop image and functional evidence alongside them. On the resumed run, the viewport override did not reliably honor requested dimensions, so the reported mobile width is the measured 383 pixels rather than a claimed device simulation. An exhaustive device/browser matrix is not claimed. See [measured route widths](../reports/task13-layout.json), [pytest output](../reports/task13-tests.txt), [legacy output](../reports/task13-legacy-tests.txt), and [integration tests](../reports/task13-ui-tests.txt).

## Data protection and remaining external limitations

Verified Task 13 SQLite online backup:

`private_backups/task13/database/20261025T134208Z-ee513610/scholarships.sqlite3`

Backup SHA-256: `5b7cb6f7fbf86cec9151958cf007a470280ba70ede289aaf2612bd41ead95aca`.

Final read-only comparison confirmed **every table, every row and the entire schema unchanged** from the backup. SQLite integrity is `ok`; foreign-key checks return no issues; Alembic remains `0008_documents`. All 20 scholarship records, 44 scrape runs and legacy associations remain intact. [Preservation evidence](../reports/task13-data-preservation.json), [read-only catalogue audit](../reports/task13-audit.json).

The production catalogue remains honestly empty: 3 demo, 16 rejected and 1 needs-review record, zero independently verified public opportunities. All seven real sources remain disabled. Sufficient genuine reviewed ML data/models remain unavailable; deterministic ranking works. Email delivery still requires SMTP configuration. No automated password recovery exists. These backend/data limitations are disclosed in the UI and were not hidden by sample opportunities or invented metrics. There are no remaining known failing tests or unfinished Task 13 migrations.

Rollback is a code rollback only: restore Task 13 frontend versions from `private_backups/task13/ui-before/` and revert the additive route/integration changes listed above using a reviewed diff. Preserve all earlier task work and private data; do not reset this mixed workspace wholesale. No database downgrade or restore is required for this UI change. Stop the app and take another verified online backup before any later database restoration.

## Commands executed for final verification

From the project root:

```sh
pwd
git status --short
cat AGENTS.md
.venv/bin/python -m pytest -q > reports/task13-tests.txt 2>&1
.venv/bin/python -m pytest -q test_ui_integration.py > reports/task13-ui-tests.txt 2>&1
.venv/bin/python -m unittest tests > reports/task13-legacy-tests.txt 2>&1
.venv/bin/python -m ruff check .
git diff --check
git diff --cached --name-only
.venv/bin/python tools/audit.py > reports/task13-audit.json
.venv/bin/python tools/browser_fixture_task13.py > reports/task13-browser-server.log 2>&1
```

JavaScript syntax was checked with the bundled Node executable and `--check` for `script.js`, `ui.js`, `auth.js`, `page_nav.js`, `scholarship_details.js`, `admin_review.js`, `content_lab.js`, `document_review.js` `academic_advisor.js` and `ranking_lab.js`. The preservation report was generated by an inline Python read-only SQLite snapshot comparison of `sqlite_master` and every table against the verified backup, plus integrity and foreign-key checks. Browser interactions used the local UI with actual session/CSRF flows; no security guards were disabled. The disposable server and credentials are removed after validation. Start the regular application with `.venv/bin/python app.py`; production startup was not used as a destructive test.
