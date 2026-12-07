# MIRSAD Advanced Modules — Architecture

Status: repository audit baseline, 2026-12-07. This document is not evidence that the modules are implemented.

## 1. Repository baseline

- Repository: `elsayedabosama1-cmyk/mirsad`
- Audited base: `main` at `5bbe79933a36641e3b13538f36fb207587dde609`
- Work branch: `codex/mirsad-advanced-modules-2026-12-07`
- Existing application: static/PWA website centered on `index.html`, JSON-backed content under `data/`, RSS import scripts, a legacy Cloudflare Worker, and Android application sources.
- Existing main-branch workflows include Facebook page data, generated pages, RSS import, and APK build workflows.
- Main currently has no `backend/db/migrations` or `backend/src` tree. A Neon/PostgreSQL + Cloudflare Worker backend exists on the separate, unmerged `codex/mirsad-integration-staging-2026-11` branch. It is a reuse candidate, not part of the audited main runtime.
- Pull request #5 (community interaction) is merged. Pull requests #2 and #3 (backend foundations) are closed and unmerged; do not treat their contents as deployed or active.

## 2. Non-negotiable architecture decisions

1. Extend this application; do not replace the public website, existing news data, brand assets, or import workflows.
2. Preserve the approved editorial roles: chairman, editor-in-chief, editors/journalists, and reporters as configured by the owner. Public audience accounts remain separate from staff accounts. Do not add a separate managing-editor role.
3. All imported and AI-assisted editorial material enters review. No module or agent may publish around the existing approval process.
4. Keep the free-tier/no-card constraint: Neon + Cloudflare only, no Supabase, no R2, no paid service activation, and no automatic paid overages without explicit owner approval.
5. Never expose secrets, OAuth tokens, sensitive-source identities, investigation evidence, or financial records to public APIs.
6. Preserve existing data and compatibility. Schema changes require additive, reversible migrations and explicit backfill plans.
7. Treat integrations as disconnected until an authenticated end-to-end test proves otherwise.

## 3. Capability map — reuse, extend, add

| Existing capability | Reuse / extension | Boundary |
|---|---|---|
| `index.html` public site and administration UI | Reuse visual system, routing conventions, Arabic RTL, existing news/editorial screens | Do not replace the public app with a second dashboard |
| `data/news.json`, `data/inbox.json`, `data/sources.json`, `data/sources_status.json` | Preserve as current production data during migration; define a controlled import/backfill into normalized tables | Do not create a second competing source of truth |
| `scripts/import_rss.py` and `import-news.yml` | Reuse source parsing and scheduled ingestion concepts; change all editorial imports to review-only | Its existing `mode=auto` behavior can write directly to published news and conflicts with the approved no-bypass rule; disable/remove that path before enabling advanced distribution |
| `worker/worker.js` | Reuse only after security review; retain a compatibility adapter while moving to the approved server-side API | Current Worker uses KV-backed custom login/JWT and GitHub Contents API, not Neon Managed Better Auth |
| `worker/README.md` | Reference for current legacy deployment configuration | Documentation is not proof that a Worker is deployed or connected |
| `android/` | Preserve the existing app and trusted WebView boundary; integrate API bridge only after auth contract is verified | Current main contains a tracked signing keystore; treat as compromised, do not expose or reuse it |
| `.github/workflows/*` | Preserve existing scheduled import/page/APK workflows; add CI incrementally | Do not replace existing workflow triggers or secrets |
| Separate backend staging branch | Reuse reviewed concepts: PostgreSQL core schema, article reviews, audit logs, editorial tasks, notifications, news sources, sync receipts, Worker API tests | Branch is not merged; reconcile against current main and do not blindly merge stale snapshots |

## 4. Module-by-module implementation map

| # | Module | Existing overlap | Required extension / new domain |
|---|---|---|---|
| 01 | Early Warning | RSS ingestion, source health, inbox | Indicator aggregation, warning/evidence records, confidence, review/resolution, accuracy tracking |
| 02 | Knowledge Graph | News/story/source records | Entity registry, mentions, typed relationships, provenance, disambiguation and timeline |
| 03 | Media Forensics | Existing media files and article media references | Immutable media originals, hashes, derivatives, forensic jobs/results, chain of custody |
| 04 | Investigation Desk | Existing editorial users, tasks, audit foundation on staging branch | Restricted cases, evidence, questions, interviews, allegation/fact separation and case ACLs |
| 05 | News Gap Detector | News archive, brands/destinations, source ingestion | Coverage comparison, geographic/perspective gaps, ranked editorial opportunities |
| 06 | Follow-up Generator | Editorial tasks, article timeline/review foundation | Follow-up questions, deadlines, assignments, response/evidence tracking |
| 07 | Ad Manager | Brands and destinations | Advertisers, campaigns, placements, booking calendar, deliverables, approvals, invoices |
| 08 | Business Intelligence | Potential campaign and payment records | Ledger-backed transactions, expenses, cost centers, budgets and actual-vs-estimated reporting |
| 09 | Content Licensing Marketplace | Source reuse-rights metadata exists in RSS configuration | Ownership evidence, licenses, permitted use, expiry, usage and revocation |
| 10 | Distribution Engine | Current publish workflow and scheduled GitHub workflows | Destination adapters, per-destination versions, idempotency, retry/error logs, approval gates |
| 11 | Smart Thumbnail Lab | Existing video/media assets and brand assets | Editable thumbnail variants, experiments, measured destination performance |
| 12 | Content Accessibility | Existing article and media content | Editable subtitles/alt text, SRT/VTT assets, accessibility checks and reports |
| 13 | Content Syndication | RSS generation/import concepts | Partner identities, authenticated feeds/API, permissions, attribution, revocation and delivery analytics |
| 14 | Control Tower | Existing source status and workflow status signals | Event aggregation, role-aware widgets, incidents, integration/backup/storage health |
| 15 | Autonomous Workflow Agent | Existing import jobs, editorial tasks and notifications | Permission-scoped runs/tasks, approval checkpoints, execution budgets, pause/cancel and immutable action history |

## 5. Shared data and service boundaries

Prefer shared records over parallel copies:

- Identity and authorization: one server-authoritative profile/role model.
- Editorial core: stories/articles, story profiles, review decisions, tasks, destinations, source registry.
- Evidence: media assets, hashes, source references, provenance and immutable originals.
- Shared operational services: audit events, notifications, background jobs, idempotency receipts, integration health.
- Business domains: advertisers/campaigns, accounting transactions, licenses/rights, syndication partners.
- Intelligence domains: warnings/indicators, entities/relationships, coverage gaps, follow-up tasks.
- Agent domains: definitions, runs, tasks, scopes, approvals and action logs.

Every domain record must carry ownership, timestamps, status, relationships and audit metadata where applicable. Use tenant/brand scope where needed. Apply least privilege at API and database layers.

## 6. Cross-module event flow

Use versioned, validated events and background jobs; avoid direct synchronous coupling between unrelated modules.

Examples:
- `source.item.ingested` → review queue → story profile → warning/gap analysis.
- `warning.created` → Control Tower alert.
- `story.entity.extracted` → Knowledge Graph with source provenance.
- `media.analysis.completed` → story/investigation evidence.
- `followup.completed` → story timeline update request.
- `campaign.approved` → schedule/placement obligations → BI transaction only when recorded.
- `license.checked` → distribution/syndication permission gate.
- `publication.approved` → accessibility validation → destination distribution.
- `module.operation.completed|failed` → audit + Control Tower event.
- Agent actions pass through the same service APIs, policies and approval engine as human actions.

## 7. Security and operational constraints

- Investigation-level ACLs must be checked on every read, search, export and attachment download.
- Financial access is restricted by role and brand/cost center.
- Public APIs must never return private source identities, confidential evidence, payment records or raw OAuth credentials.
- Media originals are immutable; analysis outputs are separate records.
- No EXIF absence or AI detector score is conclusive proof of manipulation.
- No external destination is considered connected without OAuth/API verification.
- A changed article invalidates prior approval; failed media processing blocks publication.
- Every consequential action is auditable and idempotent where retries are possible.
- No fabricated real-time, audience, revenue, payment, backup or integration metrics.

## 8. Phased delivery

A: audit, shared data model, auth/RBAC, events and audit.
B: Early Warning, Knowledge Graph, Media Forensics, News Gap Detector.
C: Investigation Desk, Follow-up Generator.
D: Ad Manager, Business Intelligence, Content Licensing.
E: Distribution Engine, Thumbnail Lab, Accessibility, Syndication.
F: Control Tower, Autonomous Workflow Agent.

Each phase must pass its tests before dependent phases are enabled.
