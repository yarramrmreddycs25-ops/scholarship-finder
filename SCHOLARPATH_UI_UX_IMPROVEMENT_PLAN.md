# ScholarPath UI/UX Improvement Plan

**Prepared:** 26 November 2026. Based on the current HTML/CSS/vanilla-JS workspace and documented UI/browser work. No UI code was modified.

## Current interface

The main `index.html` is a student workspace with Overview, Scholarship Explorer, My Profile, Recommendations, Future & GPA Advisor, Saved Scholarships and Tracking & Reminders. It also has admin-only navigation for Manage Scholarships and Models & Evaluation. Separate pages/scripts support auth, scholarship management/review and model labs; a server-rendered detail page is present. Current documentation describes responsive layouts and successful browser journey checks at common widths, while noting those checks are not a full accessibility/device audit.

The highest-priority UX issue is the empty verified catalogue documented in current project reports. An empty search must be explained honestly and help the student distinguish “no public verified opportunities yet” from “your profile rules out available awards.”

## Shared design direction

- Keep the existing Flask and static JavaScript architecture until measured needs justify a frontend framework.
- Use a small design system: consistent type scale, spacing, semantic color tokens, form controls, cards, status badges and focus states.
- Use status labels plus icons/text, never color alone: **Eligible**, **Needs verification**, **Not eligible**, **Expired/closed**, **Last checked**.
- Show the next useful action on each view, with plain language and no opaque match percentages.
- Keep keyboard operation, skip links, visible focus, reduced motion, screen-reader announcements, sufficient contrast and large touch targets as acceptance criteria.
- Design mobile-first for one-column cards and collapsible filters, then enhance desktop density. Test the real interface, not just static screenshots.

## Screen-by-screen recommendations

| Area | Preserve | Improve next |
|---|---|---|
| Landing / Overview | Existing product framing and verified catalogue count. | Make the count and last data refresh explicit; explain what “verified” means in one short link; empty state offers profile setup, browse guidance and honest catalogue coverage state. Avoid inflated claims about AI or award amounts. |
| Student dashboard | Existing private workspace and summary cards. | Prioritize “next deadline,” “finish profile fields that resolve unknowns,” saved/tracked progress and newest verified opportunities. Hide empty widgets or explain why they are empty. |
| Explorer | Existing search, filters, facets, pagination and URL state. | Mobile filter drawer with active-filter chips, clear-all, result count, sort explanation, accessible checkbox groups and persistent query. Distinguish no results due to filters from no published verified records. |
| Scholarship detail | Existing normalized details and separate official details/application links. | Add provenance panel: source, last verified, critical field evidence, missing fields and link status. Put deadline/status above the fold. Explain external navigation and warn when a condition needs provider confirmation. |
| Recommendations | Existing eligible and needs-verification groups and deterministic explanations. | Put matched criteria and criteria to confirm in compact expandable sections; show source freshness and period status; sort rationale; allow helpful/not-for-me feedback without changing eligibility. Use “fit” language, not “chance to win.” |
| Profile | Existing manual editing and partial save behavior. | Group minimum useful matching fields, show optional fields and why asked, support “prefer not to say” where meaningful, show completeness by resolvable criteria rather than a vanity percentage, and let users review/delete data. |
| Future & GPA advisor | Existing exact scale-aware counterfactual. | Add a simple “what this calculation assumes” note and preserve hypothetical/real data distinction. Keep equation detail available without overwhelming primary action. |
| Saved / Tracking | Existing saved opportunities and student-entered status. | Kanban/list/calendar choice; clear note that tracking is local to ScholarPath and not synced to provider; checklist and deadline priority; preserve unavailable/withdrawn items with history. |
| Admin dashboard | Existing management/review and audit controls. | Put stale evidence, incomplete records, user reports, duplicate suggestions and approaching deadlines into queues with human review status. Display counts with definitions/time window. Never expose student identifiers in aggregate analytics. |
| Models & Evaluation | Existing model status and ranking lab. | Lead with active/fallback state and actual dataset sufficiency; label synthetic mechanics separately; no default “AI health” score. Include baseline comparison, coverage and date. |

## Components and interaction patterns

- **Opportunity card:** title/provider, eligibility state, deadline/period, award summary, last-verified label, one primary action, one save action; matched/unresolved evidence details on demand.
- **Evidence row:** student fact → published requirement → result → source/date. Show “not provided” separately from “does not meet.”
- **Deadline treatment:** absolute date plus relative time; closed/open state; timezone policy consistent with India-local eligibility logic.
- **Filters:** clear labels and counts; avoid hiding active filters on mobile; never silently infer or broaden criteria.
- **Loading/error/empty:** skeletons only for actual loading; retryable error with non-sensitive request ID where useful; empty states offer a concrete next action.
- **Notifications:** grouped, dismissible, linked to the opportunity, deduplicated and configurable.
- **Admin destructive actions:** existing backup/audit safeguards should be mirrored with clear record and consequence summaries; no generic “success” without resulting status.

## Visual and accessibility work

1. Run a WCAG 2.2 AA review on core student journeys: registration, profile, explorer, details, recommendations, save and tracking.
2. Check contrast for body text, muted labels, status badges, buttons and disabled actions.
3. Verify keyboard focus order, dialogs/filter drawer Escape behavior, tables, form errors and dynamic updates.
4. Check zoom/reflow and 320 CSS-pixel content width; do not rely on historical viewport checks as current proof.
5. Add reduced-motion support and avoid motion that delays completion.
6. Provide accessible chart alternatives and downloadable data tables if admin analytics are added.
7. Localize date/number display consistently, especially INR amounts, CGPA scale and application windows.

## Measurement

Track aggregate, minimized events for: explorer search success, filter abandonment, detail opens, save rate, transition to student-entered applied status, correction reports, reminder usefulness and recommendation feedback. Do not log raw queries or sensitive profile values by default. Pair behavioral metrics with periodic student interviews and record coverage/freshness so a UX “improvement” does not mask catalogue scarcity.

## Suggested implementation order

1. Verified-empty and profile-gap states; source/freshness detail block.
2. Mobile Explorer filter usability and keyboard/contrast audit.
3. Recommendation evidence hierarchy and feedback affordance.
4. Dashboard “next action” composition and tracking checklist.
5. Admin stale/incomplete/report queue.
6. Comparison/calendar visualizations after the underlying data fields are governed.

## Risks

More visual density can confuse students; progressive disclosure should keep the eligibility result and next action obvious. A colored “match score” risks being read as probability of winning. Translation can alter legal eligibility nuance. Charts can imply confidence or funding compatibility the data does not support. Validate each design with ordinary students, including mobile and low-bandwidth use.
