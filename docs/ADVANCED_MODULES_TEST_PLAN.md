# MIRSAD Advanced Modules — Test Plan

Status: planned test coverage. No tests in this document are claimed to have run.

## 1. Test layers

For each module:
- Unit tests for domain rules, validators, scoring and state transitions.
- API tests for success, invalid input, unauthenticated and unauthorized requests.
- Database tests for constraints, indexes, transaction boundaries, migrations and rollback/recovery.
- Authorization tests for roles, brand/destination scope and record-level ACL.
- Workflow tests for event/job orchestration and approval gates.
- Failure/retry tests for provider outages, timeouts, duplicate delivery, partial writes and cancellation.
- UI smoke tests for Arabic RTL, desktop/tablet/mobile, loading/empty/error states and permission-aware controls.

## 2. Cross-cutting security tests

- Public audience cannot call staff, finance, investigation or agent-management routes.
- Reporter/editor cannot approve or publish their own submitted item.
- Editor-in-chief cannot elevate privileges or alter chairman account.
- Chairman permissions are server-validated, not inferred from client state.
- Investigation members alone can read case evidence, notes, attachments and exports.
- Search results and notifications do not leak confidential-source identities or restricted case titles.
- Financial endpoints reject users without the required finance permission.
- License ownership evidence is required before granting reuse.
- API inputs are size-limited, validated and parameterized.
- Rate limits apply to login, public writes, expensive analysis and external delivery.
- Secrets and tokens never appear in API responses, logs, errors, frontend bundles or repository files.
- Every consequential mutation creates an audit event with actor, action, entity, timestamp and safe before/after metadata.

## 3. Module acceptance tests

| Module | Required acceptance tests |
|---|---|
| 01 Early Warning | Indicator thresholds; correlated signals; confidence boundaries; LOW/MEDIUM/HIGH/CRITICAL mapping; evidence links; false-positive review; resolution history; accuracy metrics use labeled outcomes |
| 02 Knowledge Graph | Entity extraction/disambiguation; duplicate merge; typed relationship validation; provenance required; unsupported sensitive relation rejected; manual correction audited |
| 03 Media Forensics | Original hash stable; duplicate/perceptual match; metadata extraction; missing EXIF is not manipulation proof; uncertain detector output labeled; report links evidence and limitations |
| 04 Investigation Desk | Case ACL on detail/search/export/download; allegation separate from verified fact; restricted source access; retention/deletion; all reads and writes audited |
| 05 News Gap Detector | Compare source coverage with published content; avoid duplicate opportunities; geographic/perspective gap evidence; competitor coverage never treated as truth |
| 06 Follow-up Generator | Follow-up links to original story; deadlines and assignments; evidence/response capture; no unverified automatic publication; update approval invalidated after material edit |
| 07 Ad Manager | Campaign state machine; multi-brand placement; approval; sponsored label; invoice/payment reconciliation; revenue not recognized without payment record |
| 08 Business Intelligence | Ledger sums reconcile; actual vs estimate; cost-center/brand filters; gross/net calculations; receivable status; restricted access; exports match source records |
| 09 Licensing | Ownership/authorization proof; allowed destination/type/territory/date checks; expiry/revocation blocks use; attribution enforced; usage/audit history |
| 10 Distribution | Approval gate; changed content requires reapproval; license check; media failure blocks send; idempotency prevents duplicates; retry respects rate limits; external post ID stored |
| 11 Thumbnail Lab | Variants preserve brand constraints; version history; destination dimensions; experiment sample/time metadata; no winner label without sufficient measured evidence |
| 12 Accessibility | Editable subtitle/alt-text drafts; SRT/VTT parse; missing captions/description detection; contrast/readability checks; keyboard smoke test; human approval before publication |
| 13 Syndication | Partner auth; scoped selection; attribution/canonical URL; license/expiry/revocation; rate limiting; duplicate delivery prevention; delivery logs |
| 14 Control Tower | Widget drill-down; role filtering; actual timestamps; alert acknowledgement; job/integration failure reflected; no synthetic live metrics |
| 15 Autonomous Agent | Permission scope enforcement; no privilege escalation; approval checkpoint; pause/cancel; rate/token/cost budgets; idempotent retry; full action audit; PUBLISH cannot bypass editorial engine |

## 4. Mandatory cross-module scenarios

1. A warning creates a valid alert and links to the correct story profile.
2. Extracted entities and relationships retain source provenance.
3. Forensic analysis does not modify the original media file.
4. Unauthorized user cannot access an investigation by guessing its ID.
5. A coverage gap cannot create duplicate follow-up tasks on retry.
6. A follow-up response updates the original story timeline only after review.
7. Campaign revenue equals recorded, verified payment transactions.
8. Expired/revoked license blocks distribution and syndication.
9. Distribution rejects any item without current approval.
10. Thumbnail experiments retain immutable measured observations.
11. Accessibility report detects missing mandatory captions/alt text.
12. Syndication rejects a partner outside its permitted content scope.
13. Control Tower reflects the persisted job/integration state.
14. Agent cannot perform an operation outside its assigned scope.
15. Every consequential operation emits exactly one logical audit event despite retries.

## 5. Regression tests for current application

- Public homepage, news details, categories, search, saved articles and offline PWA behavior remain intact.
- Existing news JSON and media assets are preserved during migrations.
- RSS source parsing and review inbox continue working.
- RSS imports never publish without the configured editorial approval.
- Chairman/editor-in-chief review, reject, return-for-edit, schedule and publish permissions remain correct.
- Existing Android trusted-content navigation boundary remains intact.
- Existing GitHub Actions workflows retain their triggers and required secrets.
- Existing community interaction features merged in PR #5 remain functional.
- Arabic RTL and existing MIRSAD logo/color identity remain unchanged unless explicitly approved.

## 6. CI and release gates

- Run schema lint/validation and migration tests on an ephemeral PostgreSQL database.
- Run backend unit/API/authorization tests.
- Run frontend lint/build/smoke tests using the repository's actual toolchain.
- Run Android debug build and relevant native bridge tests.
- Verify GitHub Actions results by run ID and commit SHA.
- Run live integration tests only after credentials are configured privately and a non-production environment is verified.
- Do not merge to main or deploy until the owner-approved PR passes required checks.
- Do not create a signed production Android release until signing-key rotation and history-remediation decisions are complete.

## 7. Result reporting template

For every test run, record:
- Commit SHA and branch.
- Workflow/run URL and timestamp.
- Test command or workflow job.
- Passed/failed/skipped counts.
- Failure summary and linked logs.
- Database migration version and environment.
- External integrations actually tested.
- Known limitations and release decision.

A test plan, successful syntax check or UI smoke test alone does not establish that a module is implemented.
