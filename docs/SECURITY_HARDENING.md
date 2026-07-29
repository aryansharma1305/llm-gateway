# Security Hardening

## What changed

| Area | Previous behavior | Hardened behavior |
| --- | --- | --- |
| Browser authentication | Stateless bearer token in `localStorage` | Opaque server-side session in Secure HttpOnly SameSite cookie |
| Session termination | Client deleted local data | Server revokes session; cookie is cleared |
| Browser writes | Bearer token only | CSRF cookie plus matching `X-CSRF-Token` |
| Account recovery | No verification or reset flow | Expiring, hashed, single-use email and reset tokens |
| MFA | Not available | Optional TOTP enrollment and enforcement |
| Auth abuse | No focused throttling | IP/email rate limits for signup, login, reset, and verification |
| Provider encryption | Could fall back to auth secret | Dedicated production key; prior keys accepted only for rotation |
| Legacy credentials | Plaintext compatibility everywhere | Plaintext is rejected in production |
| Provider checks | Format-only | Production live authentication check against provider model endpoint |
| Outbound URLs | Accepted as supplied | HTTPS and SSRF validation with private/internal target blocking |
| Tenant tests | Individual scoping tests | Explicit adversarial matrix across all high-value resources |
| Network response | Minimal request ID | CORS allowlist, HTTPS redirect, HSTS, CSP, frame, MIME, referrer and permissions headers |
| Request size | Unbounded | Configured ASGI body limit |
| Prompt privacy | Redaction depended on caller | Central persistence redaction and no-log payload suppression |
| Retention | Configuration only | Scheduled organization-specific request/attempt deletion |
| Audit events | Ordinary mutable rows | Append-only ORM enforcement, secret redaction and event hash |
| Audit portability | List endpoint only | Tenant-scoped CSV export with rate limiting |
| Billing webhook | Parsed unsigned JSON | Stripe signature and timestamp verification when configured |

## Why these controls exist

- Database sessions make stolen browser sessions revocable instead of valid until a signed token expires.
- HttpOnly cookies remove the bearer credential from JavaScript and `localStorage`; CSRF is therefore required for writes.
- A dedicated provider key separates the blast radius of user-session signing and customer provider credentials.
- Organization predicates are defense in depth after membership authorization and prevent unsafe joins.
- URL validation stops customer-controlled configuration from turning the gateway into an internal network probe.
- Central redaction, no-log enforcement, and retention make privacy settings affect stored data rather than only UI state.
- Immutable, hashed audit records make silent application-level tampering harder and provide exportable evidence.

## Production setup

Use `.env.production.example` as the variable inventory, but inject values from AWS Secrets Manager, GCP Secret Manager, Azure Key Vault, Vault, or the hosting platform's equivalent. Do not upload a production `.env` file.

Generate unrelated random values for:

- `AUTH_TOKEN_SECRET`
- `ADMIN_API_KEY`
- `PROVIDER_ENCRYPTION_KEY`
- `MFA_ENCRYPTION_KEY`
- Postgres and Redis credentials
- `STRIPE_WEBHOOK_SECRET`

For provider-key rotation:

1. Put the old key in `PROVIDER_ENCRYPTION_KEY_PREVIOUS`.
2. Put the new key in `PROVIDER_ENCRYPTION_KEY`.
3. Deploy, call `POST /orgs/{organization_id}/provider-credentials/rotate-encryption` for every organization, and verify.
4. Remove the old key and redeploy.

Production startup fails when critical security configuration is missing or insecure. Postgres and Redis must be private services; only the API and dashboard should be internet reachable.

## Email delivery

Verification and reset tokens are delivered through the configured SMTP service. Use a transactional provider, put SMTP credentials in the platform secret manager, and monitor background-task delivery failures. Development responses expose the token for testing; production responses never do.
