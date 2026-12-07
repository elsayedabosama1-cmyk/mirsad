# MIRSAD Advanced Modules — API Contract

Status: proposed API contract for implementation. These routes are not claimed to exist on the audited main branch.

## 1. API conventions

- Base path: `/api/v1`.
- JSON request/response; UTF-8; Arabic content supported.
- Authentication: server-validated Neon Managed Better Auth session/JWT once the approved backend is deployed. The browser must not hold database credentials.
- Authorization: enforce role, brand/destination scope and record-level ACL on every request. Never trust client-supplied role fields.
- Pagination: cursor-based; bounded page size.
- Mutations: validate inputs, use transactions, return stable IDs and append audit records.
- Retryable writes: accept idempotency key and return the original receipt for a repeated operation.
- Errors: stable machine code plus safe Arabic/English message; never include secrets or confidential record details.
- Search, export, file download and background-job endpoints must apply the same authorization rules as detail endpoints.

## 2. Shared endpoints

| Method | Route | Purpose |
|---|---|---|
| GET | `/me` | Server-authoritative identity, role and permitted scopes |
| GET | `/modules` | Module availability for the current role; no fabricated readiness |
| GET | `/events` | Authorized operational events with cursor and filters |
| GET | `/audit` | Restricted audit search |
| GET | `/jobs/{id}` | Job status, progress, timestamps and safe error summary |
| POST | `/jobs/{id}/cancel` | Cancel an authorized cancellable job |
| GET | `/health/integrations` | Actual integration state and last successful sync timestamp |

## 3. Module routes

### 01 — Early Warning
- `GET /warnings`
- `POST /warnings/evaluate` — enqueue evaluation for an authorized scope
- `GET /warnings/{id}`
- `POST /warnings/{id}/review`
- `POST /warnings/{id}/resolve`
- `GET /warnings/{id}/evidence`

Warning response includes risk level, confidence, detected_at, geography if known, indicators, source references, explanation, review state and resolution history. Probabilistic output must be explicitly labeled as an estimate.

### 02 — Knowledge Graph
- `GET /knowledge/entities`
- `POST /knowledge/entities`
- `GET /knowledge/entities/{id}`
- `PATCH /knowledge/entities/{id}`
- `GET /knowledge/entities/{id}/relationships`
- `POST /knowledge/relationships`
- `PATCH /knowledge/relationships/{id}`
- `GET /knowledge/timeline`

Every relationship stores provenance/evidence. Sensitive or unsupported relationships must not be inferred.

### 03 — Media Forensics
- `POST /media/forensics/jobs`
- `GET /media/forensics/jobs/{id}`
- `GET /media/forensics/reports/{id}`
- `POST /media/forensics/reports/{id}/review`

Original media is immutable. Hash, metadata, methods, findings, confidence, limitations, reviewer decision and evidence references are separate report fields. Provider availability must be explicit.

### 04 — Investigation Desk
- `GET /investigations`
- `POST /investigations`
- `GET /investigations/{id}`
- `PATCH /investigations/{id}`
- `POST /investigations/{id}/members`
- `POST /investigations/{id}/evidence`
- `POST /investigations/{id}/questions`
- `POST /investigations/{id}/interviews`
- `GET /investigations/{id}/timeline`
- `POST /investigations/{id}/exports`

Every route checks case membership/role and logs access. Confidential-source data is never exposed through public APIs or ordinary search.

### 05 — News Gap Detector
- `GET /coverage-gaps`
- `POST /coverage-gaps/analyze`
- `GET /coverage-gaps/{id}`
- `POST /coverage-gaps/{id}/recommendation`

Each result includes related story, missing destination/coverage dimension, suggested angle, evidence, priority and recommendation state.

### 06 — Follow-up Generator
- `GET /followups`
- `POST /stories/{id}/followups/generate`
- `POST /followups`
- `GET /followups/{id}`
- `PATCH /followups/{id}`
- `POST /followups/{id}/assign`
- `POST /followups/{id}/responses`
- `POST /followups/{id}/approve-update`

No allegation or unverified claim is published automatically.

### 07 — Ad Manager
- `GET|POST /advertisers`
- `GET|PATCH /advertisers/{id}`
- `GET|POST /campaigns`
- `GET|PATCH /campaigns/{id}`
- `POST /campaigns/{id}/approve`
- `POST /campaigns/{id}/placements`
- `POST /campaigns/{id}/deliverables`
- `GET /campaigns/{id}/performance`
- `POST /campaigns/{id}/invoices`

Campaign status must follow the approved enum. Sponsored content must be labeled and separated from editorial content.

### 08 — Business Intelligence
- `GET|POST /finance/transactions`
- `GET /finance/summary`
- `GET /finance/brands/{brandId}`
- `GET|POST /finance/budgets`
- `GET /finance/receivables`
- `GET /finance/reports`

Actual transactions and estimates are separate. Revenue is recognized only from verified payment records; every KPI includes its source and calculation method.

### 09 — Content Licensing Marketplace
- `GET|POST /licenses`
- `GET /licenses/{id}`
- `PATCH /licenses/{id}`
- `POST /licenses/{id}/evidence`
- `POST /licenses/{id}/approve`
- `POST /licenses/{id}/revoke`
- `GET /licenses/{id}/usage`
- `GET /licensing/requests`

A license check is mandatory before distribution/syndication. Expired/revoked permissions block use where applicable.

### 10 — Distribution Engine
- `GET /destinations`
- `POST /destinations/{id}/connection-check`
- `POST /distribution/jobs`
- `GET /distribution/jobs/{id}`
- `POST /distribution/jobs/{id}/retry`
- `GET /distribution/reports`

Require approval, valid license, successful media processing, destination authorization and idempotency key. Store destination, timestamp, outcome and external post ID. Never imply a configured destination is connected.

### 11 — Smart Thumbnail Lab
- `GET /videos/{id}/thumbnails`
- `POST /videos/{id}/thumbnails/generate`
- `PATCH /thumbnails/{id}`
- `POST /thumbnails/{id}/approve`
- `POST /thumbnail-experiments`
- `GET /thumbnail-experiments/{id}`

Performance comparisons use measured impressions/views/CTR/watch time and test window; do not declare a winner without sufficient data.

### 12 — Content Accessibility
- `POST /content/{id}/accessibility/check`
- `GET /content/{id}/accessibility/report`
- `POST /content/{id}/subtitles/draft`
- `PUT /content/{id}/subtitles/{assetId}`
- `POST /content/{id}/alt-text/draft`
- `PUT /content/{id}/alt-text`

AI drafts remain editable and must pass human review. Store SRT/VTT assets and report validation results.

### 13 — Content Syndication
- `GET|POST /syndication/partners`
- `GET|PATCH /syndication/partners/{id}`
- `POST /syndication/partners/{id}/deliveries`
- `GET /syndication/deliveries/{id}`
- `POST /syndication/partners/{id}/revoke`
- `GET /syndication/feeds/{feedId}`

Enforce partner authentication, rate limits, selection rules, license, attribution, canonical URL, expiry and revocation.

### 14 — Control Tower
- `GET /control-tower/overview`
- `GET /control-tower/events`
- `POST /control-tower/events/{id}/acknowledge`
- `GET|PUT /control-tower/widgets`
- `GET /control-tower/health`

Only actual persisted/observed states are displayed. Include last successful synchronization timestamps.

### 15 — Autonomous Workflow Agent
- `GET|POST /agents`
- `GET|PATCH /agents/{id}`
- `POST /agents/{id}/runs`
- `GET /agent-runs/{id}`
- `POST /agent-runs/{id}/pause`
- `POST /agent-runs/{id}/cancel`
- `POST /agent-tasks/{id}/approve`
- `GET /agent-runs/{id}/actions`

Modes: OBSERVE, ASSIST, EXECUTE APPROVED TASKS, PUBLISH. Explicit scopes, permission checks, human review, rate/cost limits, idempotency and full action history are mandatory. PUBLISH delegates to the existing approval engine and cannot bypass it.

## 4. Publishing gate

The distribution API must reject unless all conditions are satisfied:
1. Content is in an approved/scheduled state under current policy.
2. Approval is still valid for the current content version.
3. Required media processing succeeded.
4. Accessibility checks required by policy passed.
5. License/ownership rules permit the selected destination and use.
6. Destination connection is verified and its API permits the operation.
7. An idempotency key is present and not already consumed for a different payload.

A material content edit invalidates prior approval and returns the item to review.

## 5. Implementation note

These contracts are a design baseline. Route names, schemas and response fields must be reconciled with the final shared schema and existing Worker before implementation. Do not advertise endpoints as available until code and authorization tests exist.
