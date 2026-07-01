# LLM Gateway SaaS Design

This document covers system and UX design decisions: API design, auth/key design, database design rationale, dashboard design, and security design. It sits alongside `SAAS_ARCHITECTURE.md` (system structure) and `SAAS_TECHNOLOGY.md` (tech choices).

## 1. API Design

### 1.1 Public Gateway API (Data Plane)

- Must remain OpenAI-compatible (NFR-4): `POST /v1/chat/completions` and related endpoints accept standard OpenAI-shaped payloads and return OpenAI-shaped responses, including streaming (SSE) event shape.
- Authentication via `Authorization: Bearer gw_<key>` header; no other auth mechanism on this surface.
- Model selection uses **model aliases** (e.g. `gpt-4-fast`, `default-chat`) rather than requiring the caller to know provider-specific model names. The gateway resolves the alias to `primary_provider`/`primary_model` plus an ordered `model_fallbacks` chain.
- Errors follow a consistent JSON error shape (`error.type`, `error.message`, `error.code`) so failures (auth, rate limit, guardrail block, provider failure) are distinguishable by client code.
- Every response includes a `request_id` so customers can cross-reference the dashboard's request logs when debugging.

### 1.2 Control Plane / Dashboard API

- Separate base path/host from the gateway (e.g. `api.<product>.com` for control plane vs `gateway.<product>.com` for data plane), so the two can be scaled, rate-limited, and secured independently.
- REST-style resource endpoints scoped under the authenticated user's active organization, e.g. `GET /orgs/{org_id}/keys`, `GET /orgs/{org_id}/usage`, `GET /orgs/{org_id}/logs`.
- All endpoints require a valid session/JWT **and** verify the user is a member of `org_id` with a sufficient role before returning data — this is the primary enforcement point for tenant isolation on the control plane.
- List/search endpoints (request logs, audit logs) support pagination, time-range filters, and field-level filters (key, model, provider, status, cache hit) per SR-6.

## 2. Authentication & Authorization Design

### 2.1 User Authentication

- Email/password signup with hashed password storage; email verification flag tracked (`users.email_verified`).
- Login issues a session or JWT (access + refresh) used for all Control Plane API calls.
- Password reset flow via emailed, time-limited token (standard pattern; no raw tokens stored).

### 2.2 Organizations & Membership

- A user can belong to multiple organizations (`organization_members`), each with exactly one role per org.
- Role model: **owner, admin, developer, viewer** (SR-2), applied consistently across:
  - Owner: full control, including billing and deleting the org
  - Admin: manage members, keys, credentials, guardrails; no billing/org-deletion
  - Developer: create/manage own API keys, view logs/usage; cannot manage members or credentials
  - Viewer: read-only access to dashboard, usage, and logs
- The active organization is tracked client-side (org switcher) and passed/validated on every Control Plane request; there is no implicit "default org" assumption on the backend.

### 2.3 Gateway API Key Design

- Keys are generated with a recognizable prefix (e.g. `gw_live_...`) stored in `prefix` for display purposes, while the full key is only ever shown once at creation time (SR-3).
- Only a hash of the key (`key_hash`) is persisted; verification hashes the incoming key and looks up the hash.
- Each key carries its own limits (`requests_per_minute`, `requests_per_day`, `tokens_per_day`, `daily_cost_limit_usd`, `monthly_cost_limit_usd`) and optional model/provider allowlists, enforced by the gateway before a provider call is made.
- Revocation is immediate: `revoked_at` is checked on every request (via a cache with short TTL, invalidated on revoke) so a revoked key stops working without waiting for cache expiry under normal operation.

## 3. Data Design Rationale

(Full schema in `SAAS_DATA_MODEL.md`; this section explains the *why* behind key choices.)

- **`organization_id` on every tenant-owned table**: the single simplest mechanism to guarantee tenant isolation is queryable and auditable — every access-control bug reduces to "did this query filter by org_id."
- **Separate `request_logs` and `provider_attempts`**: a single logical request may involve multiple provider attempts (fallback). Splitting these lets the dashboard show "1 request, 2 provider attempts, succeeded on fallback" without denormalizing attempt data into the request row.
- **`usage_rollups` derived from `request_logs`**: billing and dashboard summaries read from precomputed rollups for performance, while `request_logs` remains the immutable source of truth they're derived from (NFR-6) — rollups can always be recomputed/reconciled.
- **`audit_logs` append-only**: enterprise and security requirements (SR-12, NFR-2) depend on being able to prove nothing was altered after the fact; the application layer never issues `UPDATE`/`DELETE` against this table.
- **Redaction fields on `request_logs`**: `redacted_request`/`redacted_response` allow guardrail/privacy settings (NFR-7) to store a safe-to-display version separately from raw content, or to omit raw content entirely in no-log mode.

## 4. Dashboard (Customer-Facing) Design

### 4.1 Information Architecture

- **Org switcher** (persistent, top-level) — everything below it is scoped to the selected org.
- **Overview**: usage + cost summary, top keys/models/providers, request volume chart, error/latency snapshot (SR-5).
- **API Keys**: list, create (raw key shown once), rename, revoke, set limits/allowlists (SR-3, Phase 4).
- **Providers**: credential vault — add/test/rotate/mask provider credentials, enable/disable per provider (SR-4, Phase 5).
- **Logs**: searchable/filterable request log table with a detail view per request, including provider attempts and redaction-aware content display (SR-6, Phase 8).
- **Guardrails**: policy list/editor — PII/secret detection toggles, blocked keywords, prompt length limits, model/provider allowlists, attach to keys or org (SR-10, Phase 10).
- **Billing**: current plan, usage against plan limits, link to Stripe billing portal (SR-7, Phase 6).
- **Alerts**: threshold configuration for budget/error-rate/latency/provider-failure alerts, delivery channel setup (SR-11, Phase 11).
- **Settings**: org profile, member management/invites, roles, (later) SSO/SCIM/IP allowlists/retention (Phase 13).

### 4.2 Key UX Principles

- **No manual `ADMIN_API_KEY` entry** — replacing the internal admin dashboard's auth model is an explicit acceptance criterion (Phase 3); all access is via normal login + org membership.
- **Time-range filtering everywhere usage is shown** (SR-5), with sensible presets (24h, 7d, 30d, billing period) rather than requiring manual date entry.
- **Raw secrets shown exactly once**: gateway API keys and, where applicable, provider credentials are never re-displayable after creation — the UI makes this explicit at creation time to set correct customer expectations.
- **Progressive disclosure for enterprise features**: SSO, SCIM, IP allowlists, and retention settings appear only for plans/tiers where they apply, keeping the default dashboard uncluttered for smaller customers.

## 5. Security & Privacy Design

- **Defense in depth for tenant isolation**: application-level `organization_id` filtering as the primary control, with database-level row-level security as a secondary control (see `SAAS_ARCHITECTURE.md` §5).
- **Credential handling**: provider credentials are decrypted only in-memory at the point of use for a provider call, never logged, never returned in API responses (only a masked display form, e.g. last 4 characters).
- **Guardrails run before provider calls**, not after — blocked content never reaches an external provider, which matters both for safety and for avoiding unnecessary provider spend.
- **No-log mode and redaction (Phase 13/NFR-7)** are designed as configuration on top of the same `request_logs` table (via redaction fields and a per-org "store raw content" toggle) rather than a separate logging pipeline, keeping the debugging and billing paths consistent regardless of privacy settings.
- **Audit logging** captures who did what (user_id, action, resource_type/id, metadata, timestamp) for all privileged actions: credential changes, key creation/revocation, member/role changes, guardrail policy changes, billing changes.

## 6. Design Open Questions / Decisions Deferred to Implementation

- Session vs. JWT for dashboard auth (either satisfies SR-2; choice affects logout/revocation semantics).
- Exact PII/secret detection approach for guardrails V1 (regex-only vs. regex + lightweight NER) — tradeoff between latency added to the hot path and detection quality.
- Whether usage rollups are computed via scheduled batch jobs or incrementally on write — affects dashboard freshness vs. write-path complexity.
- Export format(s) for logs/usage (CSV vs. JSON vs. both) per SR-6/SR-8.
