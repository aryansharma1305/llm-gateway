# LLM Gateway SaaS Build Phases

## Phase 1: Multi-Tenant Foundation

Goal: convert the local gateway into a SaaS data model.

Build:

- Organizations
- Users
- Memberships
- Roles: owner, admin, developer, viewer
- Org-scoped API keys
- Org-scoped request logs
- Org-scoped provider credentials
- Database migrations for the new schema

Acceptance criteria:

- Every request belongs to an organization
- Users can belong to multiple organizations
- API keys cannot access data from another organization
- Admin APIs return only org-scoped data

Status: implemented in the local gateway foundation.

Implemented:

- `organizations`
- `users`
- `organization_members`
- org-scoped gateway API keys
- org-scoped request logs
- org-scoped provider attempts
- org-scoped model aliases seeded from `config/models.yaml`
- provider credential vault table
- usage rollup, guardrail policy, and audit log tables
- bootstrap development organization and owner user
- Redis rate-limit and cache namespaces include organization context
- admin usage API is scoped to the bootstrap organization

## Phase 2: SaaS Authentication

Goal: allow customers to sign up and log in.

Build:

- Email/password signup
- Login/logout
- Password hashing
- Session or JWT auth
- Invite users to organization
- Role-based access checks
- Protected dashboard routes

Acceptance criteria:

- A user can create an account
- A user can create or join an organization
- Only authenticated users can access the dashboard
- Role permissions are enforced

Status: implemented for the API/control-plane foundation.

Implemented:

- `POST /auth/signup`
- `POST /auth/login`
- `GET /auth/me`
- PBKDF2 password hashing
- HMAC-signed bearer tokens
- `POST /orgs/{organization_id}/invites`
- `POST /auth/accept-invite`
- `GET /orgs/{organization_id}/members`
- Role enforcement for invite creation
- Invite tokens are hashed before storage

## Phase 3: Customer Dashboard

Goal: replace the internal admin dashboard with a customer-facing SaaS dashboard.

Build:

- Organization switcher
- Usage overview
- Cost overview
- API key list
- Provider status
- Request volume chart
- Model/provider breakdowns
- Error and latency views

Acceptance criteria:

- A customer can see usage for their org
- A customer can filter usage by time range
- A customer can see top keys, models, and providers
- Dashboard no longer requires manually entering `ADMIN_API_KEY`

Status: implemented for the first customer-facing dashboard.

Implemented:

- `/dashboard/` customer dashboard UI
- Next.js customer dashboard app under `dashboard/`
- Tailwind CSS utility styling and shared design tokens
- Framer Motion page transitions and animated panels
- GSAP staggered shell/card reveals and ambient hero motion
- Recharts usage charts
- lucide-react dashboard icons
- Login and signup forms
- Stored bearer-token session in the browser
- Organization switcher
- Time-range filter
- `GET /orgs/{organization_id}/usage`
- `GET /orgs/{organization_id}/dashboard-summary`
- org-scoped usage KPIs
- request volume by day
- provider breakdown
- API key summary
- provider credential summary
- cross-org access denial

## Phase 4: API Key Management

Goal: let customers create and control gateway keys.

Build:

- Create API key
- Show raw key only once
- Hash key before storage
- Revoke key
- Rename key
- Set key-level limits
- Set allowed models
- Set allowed providers

Acceptance criteria:

- A customer can create a key and use it against `/v1/chat/completions`
- Revoked keys stop working immediately
- Key limits are enforced
- Key access is org-scoped

Status: implemented and hardened for editable, scoped gateway keys.

Implemented:

- `PUT /orgs/{organization_id}/api-keys/{api_key_id}`
- API key rename/edit without rotating the secret
- Editable team, enabled state, rate limits, token limits, and spend limits
- Model allowlists are stored on the API key
- Provider allowlists are stored on the API key
- Gateway blocks disallowed model aliases/provider models before provider calls
- Gateway filters fallback chains by provider allowlist
- Cache namespace includes the API key so key-level route policies cannot share cached responses
- Blocked allowlist decisions are logged with `status="blocked"`
- Next.js API Keys screen can edit key limits and allowlists
- SQLite compatibility migration for allowlist columns

## Phase 5: Provider Credential Vault

Goal: let customers bring their own provider credentials.

Build:

- Store OpenAI, Anthropic, Gemini, Groq credentials per org
- Encrypt provider keys at rest
- Test provider connection button
- Provider enable/disable toggle
- Provider credential rotation
- Masked display of provider keys

Acceptance criteria:

- Gateway uses the requesting org's provider keys
- Provider keys are never logged
- Provider credentials can be rotated without downtime
- Missing provider credentials produce clear errors

Status: implemented and hardened for encrypted, org-scoped provider credentials.

Implemented:

- Provider API keys are encrypted at rest with Fernet
- Legacy `dev-plaintext:` credentials remain readable for migration compatibility
- `PROVIDER_ENCRYPTION_KEY` support
- Org-scoped provider credentials are used in gateway provider calls
- Provider credential rotation endpoint
- Provider credential test endpoint
- Masked key hints are generated without exposing full keys
- Seeded provider credentials are encrypted before storage

## Phase 6: Billing And Plans

Goal: monetize the product.

Build:

- Stripe customer creation
- Subscription checkout
- Free, Pro, Team, Enterprise plans
- Plan limits
- Billing portal
- Trial support
- Subscription webhooks
- Plan-based feature gating

Acceptance criteria:

- A customer can subscribe through Stripe
- Subscription status controls access
- Webhooks update billing state
- Plan limits are enforced

Status: implemented for the first billing control-plane foundation.

Implemented:

- Free, Pro, Team, Enterprise, and Development plan catalog
- `GET /orgs/{organization_id}/billing/summary`
- `POST /orgs/{organization_id}/billing/checkout`
- `POST /orgs/{organization_id}/billing/portal`
- `POST /billing/webhook`
- Stripe-ready checkout and portal helpers
- Development-mode checkout and portal fallback links
- Stripe-style webhook plan/status reconciliation
- Organization billing status gates gateway traffic
- Plan limits for active API key creation
- Plan limits for provider credential creation
- Current billing-period request and spend usage
- Next.js Billing screen in the SaaS dashboard
- Billing portal and plan upgrade actions in the dashboard

## Phase 7: Usage Metering

Goal: track cost, revenue, and margins.

Build:

- Meter requests per org
- Meter tokens per org
- Track provider cost
- Track customer billable usage
- Daily usage rollups
- Monthly usage rollups
- Usage export

Acceptance criteria:

- Billing usage matches request logs
- Customer dashboard shows current billing-period usage
- Internal admin can see gross margin by org

Status: implemented for request-log-derived usage metering.

Implemented:

- Request logs remain the immutable source of truth for usage
- Usage summaries include provider cost, billable revenue, gross margin, and margin rate
- Grouped usage by team, model, provider, and day includes billable and margin data
- `GET /orgs/{organization_id}/usage/rollups`
- `POST /orgs/{organization_id}/usage/rollups/recompute`
- `GET /orgs/{organization_id}/usage/export`
- Daily usage rollup recomputation
- Monthly usage rollup recomputation
- CSV export with request-level usage, cost, revenue, and margin columns
- `GET /admin/margins`
- Billing screen can export 30-day usage CSV
- Billing current-period summary shows provider cost, billable revenue, and gross margin

## Phase 8: Request Logs And Debugging

Goal: make the product useful during production incidents.

Build:

- Request log table UI
- Search logs
- Filter by key, model, provider, status, date
- View request details
- View response details
- Redact sensitive content
- Export logs

Acceptance criteria:

- A developer can debug failed LLM calls from the UI
- Sensitive fields can be hidden
- Logs are scoped to organization

Status: implemented for the first request-log debugging workflow.

Implemented:

- `GET /orgs/{organization_id}/request-logs`
- `GET /orgs/{organization_id}/request-logs/{log_id}`
- Org-scoped log access checks
- Filters for status, model, provider, API key, search query, and limit
- Request log detail response with provider attempts
- Redacted request/response payload fields
- Next.js Logs screen in the SaaS dashboard
- Logs search/filter controls
- Request log table and selected-request detail panel
- Demo fallback rows when a new organization has no traffic yet

## Phase 9: Streaming Support

Goal: support production LLM apps that require token streaming.

Build:

- `stream: true` support
- Server-sent events forwarding
- Streaming token accounting
- Streaming request logs
- Streaming error handling

Acceptance criteria:

- OpenAI SDK streaming works through the gateway
- Streamed responses preserve OpenAI-compatible event shape
- Usage is logged after stream completion

Status: implemented for OpenAI-compatible SSE streaming.

Implemented:

- `stream: true` support on `POST /v1/chat/completions`
- `text/event-stream` responses with `data: ...` events and final `[DONE]`
- OpenAI-compatible `chat.completion.chunk` event shape
- Fake provider streaming for local development and tests
- OpenAI provider streaming
- Groq provider streaming through the OpenAI-compatible SDK
- Streaming fallback before the HTTP response starts
- Streaming request logs after completion
- Streaming provider attempt logs
- Streaming bypasses response caching
- Clear `502` when all stream-capable providers fail before the first chunk

## Phase 10: Guardrails V1

Goal: add governance and safety controls.

Build:

- PII detection
- Secret detection
- Prompt length limits
- Blocked keyword policies
- Model allowlists
- Provider allowlists
- Per-key guardrail policies

Acceptance criteria:

- A policy can block unsafe requests before provider calls
- Guardrail decisions are logged
- Customers can configure policies from the dashboard

Status: implemented for workspace-level guardrail policies.

Implemented:

- `GET /orgs/{organization_id}/guardrail-policies`
- `POST /orgs/{organization_id}/guardrail-policies`
- `PUT /orgs/{organization_id}/guardrail-policies/{policy_id}`
- Role enforcement for policy management
- Blocked keyword policies
- Prompt character limits
- Email and phone PII blocking
- Common secret/API-key/private-key blocking
- Guardrail checks run before cache lookup and provider calls
- Blocked requests are logged with `status="blocked"`
- Redacted blocked payloads are stored for debugging
- Next.js Guardrails screen in the SaaS dashboard
- Policy create/edit form with Tailwind UI controls
- Logs screen can filter and display blocked requests

## Phase 11: Alerts And Notifications

Goal: notify teams before incidents become expensive.

Build:

- Budget alerts
- Error-rate alerts
- Latency alerts
- Provider failure alerts
- Email notifications
- Slack webhook notifications

Acceptance criteria:

- Customers can configure alert thresholds
- Alerts fire when thresholds are crossed
- Alerts include useful debugging context

Status: implemented for threshold-based alert policy evaluation.

Implemented:

- `GET /orgs/{organization_id}/alert-policies`
- `POST /orgs/{organization_id}/alert-policies`
- `PUT /orgs/{organization_id}/alert-policies/{policy_id}`
- `POST /orgs/{organization_id}/alerts/evaluate`
- `GET /orgs/{organization_id}/alert-events`
- Budget, error-rate, latency, and provider-failure alert metrics
- Alert events include metric value, threshold, channel, and debugging context
- Email, Slack, and webhook channel configuration fields

## Phase 12: Advanced Routing

Goal: make the gateway smarter than direct provider usage.

Build:

- Weighted routing
- Cheapest-provider routing
- Fastest-provider routing
- Region-aware routing
- Circuit breakers
- Canary routing
- Retry policy configuration

Acceptance criteria:

- Routing policies are configurable per model alias
- Provider failures can temporarily remove a provider from routing
- Customers can run controlled traffic experiments

Status: implemented for org-scoped configurable routing aliases.

Implemented:

- `GET /orgs/{organization_id}/routing/model-aliases`
- `PUT /orgs/{organization_id}/routing/model-aliases/{alias}`
- Org-specific model aliases override static config aliases
- Fallback routing strategy
- Weighted routing strategy
- Cheapest-provider routing strategy
- Fastest-provider routing strategy using observed org latency
- Configurable fallback targets with priority and weight
- Gateway resolves org routing policies before static YAML config

## Phase 13: Enterprise Readiness

Goal: sell to larger companies.

Build:

- SSO/SAML
- SCIM
- Audit logs
- IP allowlists
- Data retention policies
- No-log mode
- Workspace-level RBAC
- Security documentation

Acceptance criteria:

- Enterprise admins can manage users centrally
- Security-sensitive actions are audit logged
- Customers can configure retention and privacy controls

Status: implemented for first enterprise control-plane foundations.

Implemented:

- `GET /orgs/{organization_id}/enterprise/settings`
- `PUT /orgs/{organization_id}/enterprise/settings`
- `GET /orgs/{organization_id}/audit-logs`
- Gateway IP allowlist enforcement for API key traffic
- No-log mode configuration field
- Data retention days configuration field
- SSO enabled configuration field
- Enterprise settings updates are audit logged

## Recommended Build Order

Build in this order:

1. Multi-tenant foundation
2. SaaS authentication
3. Customer dashboard
4. API key management
5. Provider credential vault
6. Billing and plans
7. Usage metering
8. Request logs
9. Streaming
10. Guardrails
11. Alerts
12. Advanced routing
13. Enterprise readiness

The first launchable SaaS version is complete after Phase 8.
