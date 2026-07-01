# LLM Gateway SaaS Technology Stack

This document lists the technology choices for the hosted SaaS build, building on what already exists in the current codebase per `SAAS_VISION.md`.

## 1. Existing Foundation (Already In Codebase)

- OpenAI-compatible chat completion endpoint
- Multi-provider wrapper layer (OpenAI, Anthropic, Gemini, Groq, ...)
- API key authentication
- Request logging (SQLite for local dev, Postgres-ready)
- Cost calculation logic
- Redis-backed rate limiting
- Redis-backed response caching
- Provider fallback chains
- Admin dashboard (internal, `ADMIN_API_KEY`-gated)
- Metrics endpoint
- Docker Compose for local orchestration
- Alembic migration scaffold

## 2. Backend

- **Language/runtime**: Python
- **Web framework**: FastAPI (or equivalent ASGI framework) — async-first, fits the existing OpenAI-compatible streaming requirement
- **ASGI server**: Uvicorn/Gunicorn+Uvicorn workers
- **ORM/migrations**: SQLAlchemy + Alembic (existing scaffold retained and extended for SaaS tables)
- **Background jobs / scheduling**: Celery, RQ, or an async task runner for usage rollups, alert evaluation, and export generation
- **Validation**: Pydantic (paired naturally with FastAPI) for request/response schemas, including OpenAI-compatible payload validation

## 3. Data Stores

- **Primary database**: PostgreSQL (system of record for organizations, users, keys, credentials, logs, billing, guardrails, audit logs — see `SAAS_DATA_MODEL.md`)
- **Cache / rate limiting / ephemeral state**: Redis (rate limit counters, response cache, short-lived locks)
- **Object storage** (as export volume grows): S3-compatible storage for large log/usage exports

## 4. Auth & Security

- **Password hashing**: bcrypt or argon2
- **Session/auth tokens**: JWT (access + refresh) or server-side sessions, depending on dashboard architecture
- **Secrets/credential encryption**: envelope encryption using a managed KMS (e.g. cloud provider KMS) for provider credentials at rest
- **Transport security**: TLS everywhere (client → gateway, client → dashboard, service → service)
- **Enterprise auth (Phase 13)**: SAML/SSO and SCIM provisioning via a standards-compliant identity library or third-party auth provider

## 5. Billing

- **Payments/subscriptions**: Stripe (Checkout, Billing Portal, Subscriptions, Webhooks)
- **Plan/feature gating**: application-level checks driven by `organizations.plan` and `billing_status`, reconciled against Stripe webhook events

## 6. Frontend (Customer Dashboard)

- **Framework**: React (SPA), consistent with modern dashboard tooling and the existing admin dashboard's likely stack
- **Data fetching/state**: React Query (or equivalent) for API data, plus lightweight client state management
- **Charts**: a charting library (e.g. Recharts/Chart.js) for usage, cost, latency, and request-volume visualizations
- **Styling/components**: a utility-first CSS approach (e.g. Tailwind) with a component library for tables, filters, and forms used across usage, logs, and key-management screens

## 7. Infrastructure & Operations

- **Containerization**: Docker (existing), Docker Compose for local dev
- **Orchestration (production)**: Kubernetes or a managed container platform for horizontal scaling of the stateless gateway service
- **Load balancing / edge**: managed load balancer / API gateway with TLS termination, optionally a WAF
- **Managed data services (production)**: managed Postgres and managed Redis to reduce operational overhead
- **CI/CD**: standard pipeline running tests, migrations, and deployments per environment (staging/production)
- **Observability**: structured logging, metrics endpoint (existing) exposed to a metrics backend (e.g. Prometheus/Grafana-compatible), request ID propagation for tracing

## 8. Notifications (Phase 11)

- **Email delivery**: transactional email provider (e.g. SES/Postmark/SendGrid-class service)
- **Slack**: Slack incoming webhooks for alert delivery

## 9. Provider Integrations

- OpenAI API
- Anthropic API
- Google Gemini API
- Groq API
- Extensible provider interface so additional providers can be added without changing the gateway's core routing logic

## 10. Guardrails (Phase 10)

- PII detection: pattern/entity-based detection (regex + optional NER model) for common PII types
- Secret detection: pattern-based scanning (API key/token shapes, credential formats)
- Policy engine: configurable rules (blocked keywords, max prompt length, model/provider allowlists) evaluated per key/org before a provider call is made

## 11. Summary Table

| Layer | Technology |
|---|---|
| Backend language | Python |
| Web framework | FastAPI |
| ORM / migrations | SQLAlchemy + Alembic |
| Primary database | PostgreSQL |
| Cache / rate limiting | Redis |
| Background jobs | Celery/RQ (or equivalent) |
| Auth | JWT/session + bcrypt/argon2 |
| Credential encryption | Envelope encryption via KMS |
| Billing | Stripe |
| Frontend | React SPA + React Query + charting library |
| Containerization | Docker / Docker Compose |
| Orchestration | Kubernetes (production) |
| Email | Transactional email provider |
| Chat alerts | Slack webhooks |
| Observability | Structured logs + metrics endpoint |
