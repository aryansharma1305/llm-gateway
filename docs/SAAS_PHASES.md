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
