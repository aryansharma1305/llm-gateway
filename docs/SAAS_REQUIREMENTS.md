# LLM Gateway SaaS Requirements

## Functional Requirements

### SR-1: Organizations

The system must support multiple customer organizations.

Acceptance criteria:

- Users can create organizations
- Users can belong to multiple organizations
- All API keys, logs, provider credentials, and settings are scoped to an organization
- Organization data is isolated from other organizations

### SR-2: Users And Roles

The system must support user accounts and role-based access.

Acceptance criteria:

- Users can sign up, log in, and log out
- Users can be invited to an organization
- Supported roles: owner, admin, developer, viewer
- Restricted actions require the right role

### SR-3: Gateway API Keys

Customers must be able to manage their own gateway API keys.

Acceptance criteria:

- Users can create keys
- Raw keys are shown only once
- Keys are stored as hashes
- Keys can be revoked
- Keys can have request, token, cost, model, and provider limits

### SR-4: Provider Credentials

Customers must be able to configure provider credentials.

Acceptance criteria:

- Provider credentials are encrypted at rest
- Credentials are scoped to an organization
- Credentials are never logged
- Users can test provider connectivity
- Users can rotate credentials

### SR-5: Usage Dashboard

Customers must be able to monitor usage.

Acceptance criteria:

- Dashboard shows requests, cost, cache hit rate, error rate, and latency
- Dashboard supports time range filters
- Dashboard shows breakdowns by key, model, provider, and team
- Dashboard is organization-scoped

### SR-6: Request Logs

Customers must be able to inspect request history.

Acceptance criteria:

- Logs can be filtered by date, key, model, provider, status, and cache hit
- Logs show latency, cost, tokens, fallback usage, and error message
- Sensitive request/response content can be redacted
- Logs can be exported

### SR-7: Billing

The system must support paid SaaS subscriptions.

Acceptance criteria:

- Stripe checkout works
- Stripe billing portal works
- Subscription webhooks update account state
- Plans can define limits and features
- Suspended or unpaid accounts are blocked according to policy

### SR-8: Metering

The system must track billable usage.

Acceptance criteria:

- Requests are metered per organization
- Tokens are metered per organization
- Provider cost is tracked
- Customer billable usage is tracked
- Monthly usage can be reconciled with Stripe

### SR-9: Streaming

The gateway must support OpenAI-compatible streaming.

Acceptance criteria:

- `stream: true` returns server-sent events
- OpenAI SDK streaming works without client code changes
- Streamed usage is logged
- Stream failures are logged

### SR-10: Guardrails

Customers must be able to enforce basic AI safety and security policies.

Acceptance criteria:

- Guardrails can block prompts before provider calls
- Guardrail results are logged
- Policies can be attached to API keys or organizations
- PII and secret detection are available in V1

### SR-11: Alerts

Customers must be able to configure alerts.

Acceptance criteria:

- Budget alerts
- Error-rate alerts
- Latency alerts
- Provider failure alerts
- Email and Slack delivery

### SR-12: Enterprise Controls

The product must support enterprise security needs after MVP.

Acceptance criteria:

- SSO/SAML
- Audit logs
- IP allowlists
- Data retention settings
- No-log mode
- SCIM provisioning

## Non-Functional Requirements

### NFR-1: Tenant Isolation

No organization can access another organization's keys, logs, provider credentials, billing data, or settings.

### NFR-2: Security

- Passwords are hashed
- Provider credentials are encrypted
- Gateway API keys are hashed
- Secrets are never logged
- Admin actions are audit logged

### NFR-3: Reliability

- Gateway must remain stateless
- Redis stores rate limits and cache
- Postgres stores durable state
- Provider failures use fallback chains
- Health and metrics endpoints are available

### NFR-4: Compatibility

The public API must remain OpenAI-compatible for chat completions.

### NFR-5: Observability

- Every request has a request ID
- Structured logs are emitted
- Metrics are exposed
- Request logs are queryable

### NFR-6: Billing Accuracy

Billable usage must reconcile with request logs and subscription limits.

### NFR-7: Privacy

Customers must be able to redact or disable prompt/response storage.

## SaaS MVP Definition

The SaaS MVP is launchable when these are complete:

- Organizations
- Users and roles
- Login/signup
- API key management
- Provider credential vault
- Customer dashboard
- Request logs
- Billing plans
- Usage metering
- Basic hosted deployment

## Demo Story

The launch demo should show:

1. A user signs up.
2. The user creates an organization.
3. The user adds an OpenAI or fake provider credential.
4. The user creates a gateway API key.
5. The user calls `/v1/chat/completions`.
6. The dashboard updates with usage and cost.
7. The user sets a limit on the key.
8. The gateway blocks requests after the limit is reached.
9. The user views request logs and provider attempts.
