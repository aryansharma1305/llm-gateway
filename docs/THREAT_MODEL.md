# LLM Gateway Threat Model

## Scope

This model covers dashboard authentication, organization boundaries, gateway API keys, provider credentials, prompts and responses, alert webhooks, routing configuration, usage exports, and billing webhooks.

## Assets and trust boundaries

| Asset | Primary boundary | Required protection |
| --- | --- | --- |
| User sessions | Browser to dashboard/API | HttpOnly cookies, CSRF, short expiry, revocation |
| Gateway API keys | Customer application to gateway | Hash at rest, rate and policy enforcement |
| Provider credentials | API/database to provider | Dedicated encryption key, redaction, rotation |
| Prompt/response data | Gateway processing and logs | no-log mode, redaction, retention |
| Tenant records | Organization-scoped API/database | membership check and `organization_id` predicate |
| Billing state | Stripe webhook to API | signed payload, timestamp tolerance |
| Webhook targets | API to customer endpoint | SSRF validation and HTTPS in production |

## Highest-risk threats and controls

### Account and session takeover

- **Threats:** credential stuffing, token theft through XSS, CSRF, replayed reset tokens, stale sessions.
- **Controls:** login/signup/reset rate limits, opaque short-lived sessions, Secure HttpOnly SameSite cookies, CSRF double-submit validation, server-side revocation, single-use expiring verification/reset tokens, strong password checks, optional TOTP MFA.
- **Residual risk:** email delivery account compromise and user endpoint malware. Production must use a reputable transactional email provider and monitor anomalous logins.

### Cross-tenant access

- **Threats:** changing an organization path ID, joining through an unscoped key, exporting another tenant's data, selecting another tenant's routing alias.
- **Controls:** membership checks return 404 for foreign organizations; customer queries include `organization_id`; joins include the organization boundary; adversarial tests cover logs, keys, credentials, billing, alerts, routing, and exports.
- **Residual risk:** future routes can omit scoping. Any new customer table or endpoint must add a negative cross-tenant test.

### Provider-key disclosure

- **Threats:** database theft, plaintext migration records, key exposure in logs/errors/traces, compromised encryption key.
- **Controls:** dedicated provider encryption key required in production, plaintext rejected, previous-key decrypt/current-key re-encrypt rotation, masked responses, sanitized provider errors, secret-redacted audit metadata.
- **Residual risk:** an attacker with both application runtime access and secret-manager access can decrypt keys. Separate access roles and audit secret reads.

### Prompt and response disclosure

- **Threats:** PII or secrets persisted in request logs, excessive retention, error bodies containing sensitive content.
- **Controls:** PII/secret redaction before persistence, no-log suppression of payload fields, organization-specific scheduled retention, bounded body sizes, sanitized persisted errors.
- **Residual risk:** upstream providers receive prompts by design. Customer contracts and provider data-retention settings remain necessary.

### SSRF and network pivoting

- **Threats:** custom provider or alert URL targets metadata services, loopback, private networks, or DNS rebinding.
- **Controls:** scheme/credential validation, private/special IP rejection, production DNS resolution checks, HTTPS requirement, trusted-proxy handling.
- **Residual risk:** DNS can change after validation. Production egress policy should allow only approved provider and webhook destinations.

### Billing manipulation

- **Threats:** forged or replayed Stripe events, cross-tenant customer metadata.
- **Controls:** HMAC signature verification, five-minute timestamp tolerance, organization resolution from stored customer/subscription identity, audit events.
- **Residual risk:** event idempotency should be stored if billing automation expands beyond current subscription state updates.

## Operational requirements

1. Keep Postgres and Redis on private networks with authenticated, encrypted connections.
2. Store all production secrets in the deployment platform's secret manager, never repository variables or image layers.
3. Restrict application egress and secret-manager IAM to the runtime identity.
4. Alert on authentication throttling, provider-test spikes, audit-export use, and repeated tenant-boundary failures.
5. Run dependency, secret, image, and static scans on every change.
6. Review this model whenever a new provider, webhook channel, identity provider, or data export is added.
