# LLM Gateway SaaS Architecture

This document describes the system architecture for the hosted, multi-tenant LLM Gateway. It complements `SAAS_VISION.md`, `SAAS_REQUIREMENTS.md`, `SAAS_PHASES.md`, and `SAAS_DATA_MODEL.md`.

## 1. Architectural Goals

- Stateless gateway that can scale horizontally
- Strict tenant isolation at every layer (network, data, cache, logs)
- Low added latency on the hot path (chat completions)
- Durable, auditable logging of every request
- Pluggable provider layer (OpenAI, Anthropic, Gemini, Groq, others)
- Clean separation between the hot path (gateway) and the control plane (dashboard, billing, auth)

## 2. High-Level System Diagram (Textual)

```
                          ┌─────────────────────────┐
                          │   Customer Application   │
                          │ (OpenAI SDK, base_url =  │
                          │   gateway endpoint)      │
                          └────────────┬─────────────┘
                                       │ HTTPS
                                       ▼
                          ┌─────────────────────────┐
                          │      Load Balancer /      │
                          │      API Edge / WAF        │
                          └────────────┬─────────────┘
                                       ▼
                     ┌───────────────────────────────────┐
                     │         Gateway Service(s)          │
                     │  (stateless, horizontally scaled)   │
                     │  - AuthN (gateway API key)          │
                     │  - Rate limiting (Redis)            │
                     │  - Guardrails                       │
                     │  - Model alias resolution            │
                     │  - Provider routing + fallback       │
                     │  - Response caching (Redis)          │
                     │  - Usage + cost accounting            │
                     │  - Async request log writer          │
                     └───────┬───────────────┬─────────────┘
                             │               │
             ┌───────────────┘               └───────────────┐
             ▼                                                 ▼
   ┌───────────────────┐                            ┌───────────────────────┐
   │   Redis Cluster    │                            │   LLM Providers        │
   │  - rate limits      │                            │  OpenAI / Anthropic /  │
   │  - response cache    │                           │  Gemini / Groq / ...   │
   │  - short-lived state │                           └───────────────────────┘
   └───────────────────┘

                             ▼
                  ┌───────────────────────────┐
                  │      Postgres (primary)     │
                  │  - organizations, users      │
                  │  - gateway_api_keys           │
                  │  - provider_credentials        │
                  │  - model_aliases/fallbacks      │
                  │  - request_logs, attempts        │
                  │  - usage_rollups, audit_logs      │
                  └──────────────┬─────────────┘
                                 ▲
                                 │
                     ┌───────────────────────────┐
                     │   Control Plane Services    │
                     │  - Auth service               │
                     │  - Org/membership service      │
                     │  - Dashboard API                │
                     │  - Billing service (Stripe)      │
                     │  - Usage rollup / metering job    │
                     │  - Alerting service                 │
                     └───────────────┬─────────────┘
                                     ▼
                          ┌─────────────────────────┐
                          │   Customer Dashboard (SPA) │
                          └─────────────────────────┘
```

## 3. Core Components

### 3.1 Gateway Service (Data Plane)

Responsibilities:

- Terminate OpenAI-compatible requests (`/v1/chat/completions`, etc.)
- Authenticate the request using a hashed gateway API key lookup
- Resolve `organization_id` from the API key
- Enforce per-key rate limits (RPM, RPD, token/day, cost/day, cost/month) via Redis
- Run guardrail checks (PII, secrets, blocked keywords, prompt length, allowlists)
- Resolve model alias to a primary provider/model, with fallback chain
- Check response cache (Redis) before calling a provider
- Call the provider using the organization's encrypted credential
- Retry/fallback across providers on failure per configured priority
- Stream responses (SSE) when `stream: true`
- Compute token usage and cost (provider cost and billable cost)
- Emit an immutable request log row (async, non-blocking where possible)
- Emit provider attempt rows for each provider call made

Design principle: the gateway itself holds **no durable state in memory**. Any instance can serve any request. All shared state lives in Redis (fast, ephemeral) or Postgres (durable).

### 3.2 Control Plane Services

Split from the gateway so that dashboard/billing traffic never competes with, or risks destabilizing, the hot LLM request path.

- **Auth service**: signup, login, session/JWT issuance, invites, password reset
- **Org service**: organization CRUD, membership, role management
- **Dashboard API**: usage aggregation, request log search, key management, provider credential management, guardrail policy CRUD
- **Billing service**: Stripe customer/subscription lifecycle, webhook handling, plan enforcement
- **Metering job**: periodic (e.g. hourly/daily) rollup of `request_logs` into `usage_rollups`
- **Alerting service**: evaluates budget/error/latency/provider thresholds and dispatches email/Slack notifications

### 3.3 Data Stores

- **Postgres**: system of record for all durable, tenant-scoped data (see `SAAS_DATA_MODEL.md`)
- **Redis**: rate limit counters, response cache, ephemeral session/lock state
- **Object storage (optional, later phase)**: export files (log exports, usage exports), if exports grow large

### 3.4 Customer Dashboard (Frontend)

A single-page application that talks only to the Control Plane Dashboard API (never directly to Postgres/Redis). Provides:

- Org switcher
- Usage/cost overview with time-range filters
- API key management
- Provider credential vault UI
- Request log search/detail view
- Guardrail policy configuration
- Billing/plan management (Stripe portal redirect)
- Alerts configuration

## 4. Request Lifecycle (Chat Completion)

1. Customer app sends `POST /v1/chat/completions` with `Authorization: Bearer gw_...` to the gateway.
2. Gateway hashes the key and looks up `gateway_api_keys` (cached in Redis) to resolve `organization_id`, enabled state, and limits.
3. Gateway checks rate limits and budget limits in Redis (sliding window / token bucket).
4. Gateway resolves the requested model alias to `model_aliases` (+ `model_fallbacks`), scoped to the org.
5. Gateway runs guardrail checks (`guardrail_policies`) attached to the key or org.
6. Gateway checks the response cache in Redis using a normalized request hash.
7. On cache miss, gateway loads the org's encrypted `provider_credentials`, decrypts in-memory only, and calls the primary provider.
8. On provider failure/timeout, gateway retries the next entry in the fallback chain and records a `provider_attempts` row per attempt.
9. Gateway streams or returns the response, computes token counts and cost.
10. Gateway writes a `request_logs` row (async) with redacted request/response as configured, and updates the response cache.
11. Rate limit and budget counters are decremented/incremented in Redis; if a hard limit is hit, subsequent requests are rejected with a clear error before any provider call is made.

## 5. Tenant Isolation Strategy

- Every tenant-owned table carries `organization_id` (see `SAAS_DATA_MODEL.md`).
- All control-plane and gateway queries are required to filter by `organization_id`; this is enforced through a shared data-access layer rather than ad hoc queries in each endpoint.
- Gateway API keys, once resolved, are only ever associated with a single `organization_id`; there is no cross-org key.
- Redis keys are namespaced by `organization_id` (e.g. `rl:{org_id}:{key_id}:rpm`) to prevent cross-tenant leakage of rate limit or cache state.
- Provider credentials are encrypted per-organization; the decryption key material is never returned to clients and is not logged.
- Postgres row-level security (RLS) is used as a defense-in-depth layer in addition to application-level scoping, where the hosting environment supports it.
- Audit logs are append-only and scoped per organization; enterprise customers can additionally configure IP allowlists and no-log mode (Phase 13).

## 6. Reliability and Failure Handling

- Gateway instances are stateless and can be added/removed behind the load balancer without coordination.
- Redis is used for anything that must be extremely fast and can tolerate being ephemeral (rate limits, cache); Redis outage degrades to "no cache / fail-open or fail-closed rate limiting" per configuration, but never blocks Postgres writes.
- Postgres is the durable system of record; request logs are written asynchronously but durably (e.g. via a bounded queue with retry) so that a slow log write never blocks the response to the customer.
- Provider fallback chains and circuit breakers (Phase 12) protect against a single provider outage taking down the gateway.
- Health and metrics endpoints (`/healthz`, `/metrics`) allow the load balancer and monitoring stack to detect unhealthy instances.

## 7. Deployment Topology

- Gateway service and Control Plane services are deployed as separate, independently scalable services (can start as separate containers/processes behind the same Docker Compose setup already in the codebase, and later split into separate deployments).
- Postgres and Redis run as managed services in production (e.g. managed Postgres + managed Redis) to reduce operational burden; Docker Compose remains useful for local development.
- Alembic migrations (already scaffolded) continue to manage schema evolution, extended with the SaaS tables in `SAAS_DATA_MODEL.md`.
- A CDN/static host serves the dashboard SPA; the SPA calls the Control Plane API over HTTPS.

## 8. Security Architecture Summary

- Passwords hashed (e.g. bcrypt/argon2), never stored in plaintext.
- Gateway API keys stored only as hashes; raw key shown once at creation time.
- Provider credentials encrypted at rest (envelope encryption with a managed KMS in production).
- All inter-service and client traffic over TLS.
- Structured, redaction-aware logging so secrets and PII never land in logs.
- Every privileged/admin action recorded in append-only `audit_logs`.
- Enterprise-tier controls (SSO/SAML, SCIM, IP allowlists, retention policy, no-log mode) layered on top of this base architecture in Phase 13 without requiring a redesign.

## 9. What Changes vs. the Current Local Gateway

The current codebase (per `SAAS_VISION.md`) already has the gateway request path, provider wrappers, rate limiting, caching, fallback chains, and an admin dashboard. Architecturally, the SaaS build:

- Introduces the Control Plane as a new set of services sitting in front of/alongside the existing gateway
- Adds `organization_id` scoping through the existing gateway request path
- Replaces the single global `ADMIN_API_KEY` model with per-org authenticated dashboard access
- Moves provider credentials and model aliases from global config into org-scoped, encrypted, database-backed configuration
- Adds asynchronous usage rollup and billing reconciliation on top of the existing request logging
