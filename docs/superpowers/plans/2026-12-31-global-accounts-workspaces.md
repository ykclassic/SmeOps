# Global Accounts and Multi-Business Workspaces Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace tenant-specific credential ownership with one globally unique Account identity while retaining every existing `users` row as a business membership and preserving all existing membership IDs and tenant-scoped behavior.

**Architecture:** Add `accounts` as the global credential table. Keep `users` as the business-membership table, add `account_id`, retain membership UUIDs/roles/status/tenant references, and remove its legacy credential fields only after all consumers have migrated. Use account-scoped and business-scoped JWTs, with database-backed membership and lifecycle checks on each business request. Add generated immutable Business IDs to Tenant and expose workspace list/select/create operations.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy async, Alembic, PostgreSQL, PyJWT, pwdlib, Next.js 15, React 19, TypeScript, existing GitHub Actions CI.

**Spec:** `docs/superpowers/specs/2026-12-31-global-account-business-memberships-design.md`

## Global Constraints

- One normalized email maps to one global Account; enforce uniqueness in PostgreSQL, not only application code.
- Existing `users.id`, `users.tenant_id`, role, status and all references to membership IDs must remain unchanged.
- Keep `users` as business memberships; do not replace it with a new membership table.
- Business ID is generated server-side using cryptographically secure randomness, immutable and unique; suggested format is `SME-` plus 10 uppercase alphanumeric characters.
- Login accepts email and password only; no tenant slug or Business ID is an authentication selector.
- Account tokens grant no business access. Business tokens require explicit scope and DB validation of Account, membership and Tenant.
- Legacy tokens without explicit scope are rejected after cutover.
- Preserve existing active/deactivated/suspended/pending lifecycle behavior, including the restricted owner lifecycle path.
- Preserve the existing password policy: 12–128 characters.
- Never merge duplicate normalized-email memberships or select a legacy password hash automatically.
- No production migration, production environment change, deployment, or merge without separate explicit authorization.
- Password-reset tokens are high entropy, single use, expiring, hashed at rest, rate limited and never logged.
- Keep access tokens and reset tokens out of browser local storage and logs; preserve HTTP-only, Secure-in-production, SameSite cookie behavior.

## Review Focus

1. Existing duplicate/case-variant emails across tenants may represent different people; migration must halt before account backfill where identity ownership is unresolved.
2. Concurrent registration or business creation may race on global email or Business ID uniqueness; database constraints and bounded collision handling must determine the winner safely.
3. An old business token may outlive a membership disablement, account disablement, tenant lifecycle transition or password reset; authorization must re-read authoritative state.
4. Deactivated owners must retain only the existing approved lifecycle access; account-level workspace listing must not accidentally authorize ordinary tenant routes.
5. Telegram, WhatsApp, audit and appointment paths may still read `User.email` or `User.password_hash`; all credential consumers must be found and migrated before legacy columns are dropped.

---

## File and subsystem map

- Create `app/models/account.py`: global account identity and credential state.
- Modify `app/models/user.py`: add account membership FK and uniqueness; later remove legacy email/password fields in the contract migration.
- Modify `app/models/tenant.py`: immutable public Business ID.
- Modify `app/models/__init__.py` and `app/db/base.py`: model registration and metadata.
- Create focused account/workspace schemas and services under `app/schemas/` and `app/services/`.
- Modify `app/core/security.py` and `app/api/dependencies.py`: typed account/business token claims and DB-backed authorization.
- Modify `app/api/auth.py`; add `app/api/workspaces.py` (or equivalent focused router) for list/select/create.
- Modify `app/api/account.py`: owner reauthentication reads global Account credentials while retaining membership authorization.
- Add sequential Alembic revisions under `migrations/versions/`: expand schema, read-only duplicate-email preflight, backfill/contract only after collision resolution.
- Modify `frontend/app/page.tsx` and `frontend/app/api/[...path]/route.ts` for login/register, workspace selection/switching, workspace creation and Business ID display.
- Add focused tests in `tests/test_global_accounts.py`, `tests/test_workspace_api.py`, `tests/test_token_scopes.py`, and migration verification scripts.
- Add frontend tests using existing Playwright setup only if an established browser test harness is present; otherwise add type-safe component/flow tests using the project's existing available test tooling rather than introducing a new framework without need.

## Dependency and parallelization map

**Independent after repository baseline inspection:**
- A. Account/Business ID model and schema unit tests (no route dependency).
- B. Legacy credential-consumer inventory and compatibility test coverage.
- C. Frontend workspace-flow contract tests against agreed API response shapes (implementation waits for backend contract).
- D. Migration preflight read-only script/tests (must not write or mutate any database).

**Ordered backend foundation:**
1. A → account + membership + tenant model constraints and unit tests.
2. Migration expand + duplicate-email preflight; resolve collisions before any backfill.
3. Account service + registration/login; global uniqueness and transactionality.
4. Typed token scopes + account/business dependencies.
5. Workspace list/select/create APIs.
6. Adapt lifecycle reauthentication and all credential consumers.
7. Contract migration to make `users.account_id` non-null and remove legacy credentials only after consumer inventory is clean.

**Frontend dependency:**
- Backend request/response contracts and token exchange must stabilize before frontend implementation.
- Frontend auth forms → workspace selection/session restoration → switch/create → Business ID display.
- Password recovery can be implemented in parallel after Account service/schema interfaces are fixed, but integration tests must run after session revocation is available.

**Final integration:**
- Full backend suite, populated PostgreSQL migration/concurrency tests, frontend typecheck/build, lifecycle regressions, staging acceptance.
- Production rollout remains a separate authorization gate.

---

### Task 1: Global Account and membership data model

**Files:**
- Create: `app/models/account.py`
- Modify: `app/models/user.py`
- Modify: `app/models/tenant.py`
- Modify: `app/models/__init__.py`
- Test: `tests/test_global_accounts.py`

**Interfaces:**
- `Account.id: UUID`, `email: str`, `password_hash: str`, `status: active|disabled`, `credential_version: int`.
- `User.account_id: UUID | None` during expand phase; final schema non-null.
- `Tenant.business_id: str | None` during expand phase; final schema non-null.
- User remains the membership/actor object and retains its UUID.

- [ ] Write tests for normalized global email uniqueness, account status, account-to-membership relationship, unique account/tenant membership, and Business ID format/immutability.
- [ ] Run the targeted tests and confirm expected failures against current schema.
- [ ] Implement only the model and metadata changes needed by those tests; do not remove legacy User credential fields yet.
- [ ] Run targeted model tests and existing model/lifecycle tests.
- [ ] Commit the model foundation.

### Task 2: Read-only legacy identity preflight

**Files:**
- Create: `scripts/audit_global_account_migration.py`
- Create: `tests/test_global_account_migration_preflight.py`
- Modify: migration documentation only if needed.

**Interfaces:**
- Script reports aggregate duplicate normalized-email group counts and safe membership/tenant UUID references; never prints email addresses, password hashes or secrets.
- Exit non-zero when unresolved duplicate groups exist.
- Read-only transaction; no schema or row mutation.

- [ ] Write tests for case-insensitive duplicates, unique emails, empty dataset, safe output redaction and read-only behavior.
- [ ] Run tests and confirm failures.
- [ ] Implement the read-only query and deterministic report.
- [ ] Verify no INSERT/UPDATE/DELETE/DDL is issued by the script.
- [ ] Run against a disposable populated PostgreSQL fixture, not production.
- [ ] Commit preflight tooling.

### Task 3: Expand migration and Business ID backfill

**Files:**
- Create: next sequential `migrations/versions/0025_global_accounts_expand.py` (confirm current migration head before naming).
- Create: `tests/test_global_account_migration.py`
- Modify: `app/models/account.py`, `app/models/user.py`, `app/models/tenant.py` only as required by migration tests.

**Interfaces:**
- Expand revision creates Account table and nullable `users.account_id` and `tenants.business_id`; it does not drop or rewrite existing membership IDs or legacy credential columns.
- Backfill is a separate gated operation after duplicate-email groups are resolved and explicitly mapped; never infer identity ownership from email alone.
- Business ID generator retries only on the specific unique-constraint collision, with a bounded attempt count.

- [ ] Write populated-PostgreSQL tests for expand schema, unchanged existing IDs/FKs/roles/status, nullable staging columns and safe rollback.
- [ ] Write tests proving unresolved duplicate groups prevent backfill and leave data unchanged.
- [ ] Run tests and verify expected failures.
- [ ] Implement the additive migration and collision-gated backfill command.
- [ ] Verify row counts, membership mappings, orphan detection, tenant lifecycle preservation and Business ID uniqueness.
- [ ] Commit expand migration and backfill tooling.

### Task 4: Account registration and email/password login

**Files:**
- Modify: `app/schemas/auth.py`
- Modify: `app/api/auth.py`
- Create: `app/services/accounts.py`
- Modify: `tests/test_auth_api.py`

**Interfaces:**
- `RegisterRequest(business_name, email, password, business_timezone)`; no tenant_slug.
- `LoginRequest(email, password)`; no tenant_slug.
- Registration transaction creates Account + Tenant + owner User membership atomically.
- Login verifies Account credentials and returns an account-scoped token.
- Duplicate normalized email returns 409 with no partial Tenant or User rows.
- Authentication rate limit key is global normalized email, not tenant slug.

- [ ] Write tests for login without tenant_slug, case-insensitive duplicate registration, wrong password, disabled Account, atomic rollback and concurrent duplicate registration.
- [ ] Run tests and confirm failures.
- [ ] Implement Account service, registration and login with DB uniqueness as the final concurrency guard.
- [ ] Run auth API and rate-limit suites.
- [ ] Commit account authentication.

### Task 5: Typed token scopes and authorization dependencies

**Files:**
- Modify: `app/core/security.py`
- Modify: `app/api/dependencies.py`
- Create: `tests/test_token_scopes.py`

**Interfaces:**
- `create_account_access_token(account_id: UUID, credential_version: int) -> str`.
- `create_business_access_token(account_id: UUID, membership_id: UUID, tenant_id: UUID, credential_version: int) -> str`.
- Token payload includes required explicit `scope` claim (`account` or `business`).
- Account dependency validates active Account and credential version; it does not return or authorize a User membership.
- Business dependency returns existing User membership after checking account, membership, tenant and credential version in PostgreSQL.
- Lifecycle-owner dependency preserves active/deactivated owner-only behavior.

- [ ] Write tests for scope confusion, missing/legacy scope, account token on business route, business token on account route, disabled account/membership, credential-version mismatch, cross-tenant membership mismatch and tenant lifecycle states.
- [ ] Run tests and confirm failures.
- [ ] Implement typed token constructors/decoder and separate account/business dependencies.
- [ ] Adapt all existing business route dependencies without changing their membership actor type.
- [ ] Run all existing API and lifecycle suites.
- [ ] Commit scoped authorization.

### Task 6: Workspace listing, selection and business creation

**Files:**
- Create: `app/api/workspaces.py`
- Create: `app/schemas/workspaces.py`
- Create: `app/services/workspaces.py`
- Modify: `app/main.py`
- Create: `tests/test_workspace_api.py`

**Interfaces:**
- `GET /workspaces`: account-authenticated; returns only memberships for that Account, including tenant name, Business ID, role, membership status and lifecycle status.
- `POST /workspaces/{membership_id}/select`: account-authenticated; DB-validates membership and issues business token.
- `POST /workspaces`: account-authenticated; creates Tenant and owner membership atomically; ignores/rejects client-supplied account ID or role.
- Suspended/pending tenants are not selectable for ordinary workspace access. Deactivated tenant owner path remains restricted and cannot be widened by workspace selection.

- [ ] Write tests for multi-business list, role differences, no cross-account leakage, disabled membership rejection, tenant lifecycle filtering, selection token contents and atomic business creation.
- [ ] Run tests and confirm failures.
- [ ] Implement workspace service/router and response schemas.
- [ ] Run workspace, auth, authorization and lifecycle suites.
- [ ] Commit workspace APIs.

### Task 7: Migrate credential consumers and preserve lifecycle controls

**Files:**
- Modify: `app/api/account.py`
- Modify any exact files identified by the credential-consumer inventory (including auth, integrations or notification code only where they currently read User credentials).
- Test: existing lifecycle tests plus new account/membership regression tests.

**Interfaces:**
- Owner deactivation/reactivation reauth reads Account.password_hash by the authenticated membership's account_id.
- Authorization still requires the exact existing owner membership and tenant.
- No business integration may use Account as a substitute for tenant-owned membership identity.
- Legacy User email/password columns remain until all references and migration checks pass.

- [ ] Search all code, tests, jobs and integrations for `User.email`, `User.password_hash`, raw SQL references to `users.email` and `users.password_hash`.
- [ ] Add regression tests for owner reauthentication, audit attribution and tenant lifecycle enforcement with Account credentials.
- [ ] Run tests and confirm failures.
- [ ] Update every verified credential consumer; preserve business actor/membership references.
- [ ] Run Telegram, WhatsApp, lifecycle, appointment, retail and full backend suites.
- [ ] Commit compatibility changes.

### Task 8: Contract migration and legacy credential removal

**Files:**
- Create: next sequential `migrations/versions/0026_global_accounts_contract.py` (revision number must follow actual head).
- Modify: `app/models/user.py`
- Modify: migration validation scripts.
- Test: `tests/test_global_account_migration.py`

**Interfaces:**
- Contract is blocked unless every existing membership has exactly one valid Account and no unresolved duplicate normalized-email group remains.
- Make `users.account_id` and `tenants.business_id` non-null; enforce unique `(account_id, tenant_id)` and globally unique normalized Account email.
- Remove `users.email` and `users.password_hash` only after verified consumer inventory and successful populated DB migration tests.
- Downgrade must not claim to restore deleted credential state; document and test the safe restore/forward-fix boundary.

- [ ] Write tests for all contract preconditions, uniqueness, NOT NULL, FK integrity, rollback limitations and preservation of membership IDs.
- [ ] Run tests and confirm failures.
- [ ] Implement the contract revision and safe validation gates.
- [ ] Run upgrade/downgrade tests on disposable populated PostgreSQL snapshots.
- [ ] Commit contract migration only after validation.

### Task 9: Frontend account and workspace flow

**Files:**
- Modify: `frontend/app/page.tsx`
- Modify: `frontend/app/api/[...path]/route.ts`
- Add frontend tests only using established project tooling.

**Interfaces:**
- Login payload: email/password.
- Registration payload: business_name/email/password/business_timezone.
- Workspace APIs use the contracts from Task 6.
- Session restoration without selected business routes to workspace chooser.
- Dashboard workspace switch replaces active business token/session context.
- Business ID is displayed and copyable; it is not used as a credential.

- [ ] Add/adjust tests for no tenant_slug fields, workspace selection after login/session restoration, switching, empty workspace state and Business ID display.
- [ ] Run tests and confirm failures.
- [ ] Implement form and dashboard flow; avoid broad unrelated page redesign.
- [ ] Extend proxy allowlist only for exact required workspace routes and preserve cookie flags/no-store behavior.
- [ ] Run frontend typecheck, production build and available E2E tests.
- [ ] Commit frontend workspace flow.

### Task 10: Account-level password recovery and session revocation

**Files:**
- Create: password-reset model, migration, schemas, service and API router under existing project conventions.
- Modify: `app/core/security.py`, `app/api/dependencies.py`, `frontend/app/api/[...path]/route.ts`, `frontend/app/page.tsx`.
- Create: focused password-reset tests.

**Interfaces:**
- Request endpoint always returns a generic response for known/unknown email.
- Persist only token hash; token is high entropy, single-use and expires after the configured short TTL.
- Successful reset atomically consumes token, updates Account.password_hash and increments credential_version.
- All old account/business tokens become invalid on the next authenticated request.
- Email delivery is behind a provider adapter; production delivery remains disabled until staging provider configuration is verified.

- [ ] Write tests for generic response, token entropy/hash-at-rest, expiry, single use, concurrent consumption, rate limiting, password policy and session invalidation.
- [ ] Run tests and confirm failures.
- [ ] Implement token persistence, reset service, endpoints and provider adapter.
- [ ] Run reset/auth/token suites.
- [ ] Commit account password recovery.

### Task 11: End-to-end migration, regression and staging acceptance

**Files:**
- Modify/add CI workflows and migration verification scripts only where needed.
- Add acceptance documentation.

- [ ] Run full backend tests, Ruff and migration checks.
- [ ] Run populated PostgreSQL upgrade, preflight, collision-gated backfill, contract and recovery tests.
- [ ] Run real concurrent registration and Business ID collision tests on PostgreSQL.
- [ ] Run frontend typecheck, build and available E2E suites.
- [ ] Verify all lifecycle, audit, appointment, retail, Telegram and WhatsApp regressions.
- [ ] Deploy to staging only after CI passes; verify registration, login, workspace selection/switching, multiple roles, Business ID display, password reset and isolation.
- [ ] Confirm staging frontend and backend environment pairing; do not infer it from readiness alone.
- [ ] Produce a PR with test evidence and explicit unresolved-risk list. Do not merge or touch production without separate approval.

---

## Completion gates

- No existing User/membership UUID or historical FK is changed.
- No unresolved duplicate normalized-email identity is silently merged.
- No business route accepts account-only scope.
- Membership/account disablement and credential-version changes revoke effective access immediately.
- Existing lifecycle and notification behavior remains unchanged.
- No production database, environment, or deployment action occurs without separate authorization.
