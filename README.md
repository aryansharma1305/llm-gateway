# LLM Gateway

A centralized, OpenAI-compatible gateway for routing internal LLM traffic through one controlled API surface.

The gateway handles API key authentication, model alias routing, provider abstraction, cost estimation, request logging, Redis rate limiting, response caching, fallback chains, admin analytics, metrics, and Docker-based deployment.

## Current Phase

All planned phases are implemented.

SaaS Phases 1 through 3 have also started. The gateway now has a multi-tenant foundation with organizations, users, memberships, org-scoped keys, org-scoped logs, provider credential tables, model alias tables, usage rollups, guardrail policy tables, audit logs, signup/login, bearer auth tokens, invites, role checks, and a customer-facing dashboard.

Phase 1 delivered the runnable FastAPI MVP:

- `POST /v1/chat/completions`
- `GET /v1/models`
- `GET /health`
- SQLite-backed API key registry
- SQLite-backed request logs
- YAML model routing config
- Fake provider for local testing
- OpenAI provider wrapper for real calls

Phase 2 adds multi-provider routing:

- Anthropic provider wrapper
- Gemini provider wrapper
- Groq provider wrapper through the OpenAI-compatible API
- Provider-specific response normalization
- Model aliases for `claude-haiku`, `gemini-flash`, and `groq-llama`

Phase 3 adds durable logging and cost visibility:

- Provider rates are seeded into SQLite from `config/models.yaml`
- Chat completion cost calculation reads from the DB rate table
- Authenticated `/admin/usage` summary API
- Authenticated `/admin/rates` API
- Usage breakdowns by team, model, provider, and day

Phase 4 adds Redis-backed rate limiting:

- Per-key sliding requests-per-minute limit
- Per-key requests-per-day limit
- Per-key daily cost ceiling
- `429` responses with `Retry-After`
- `503` response if the rate-limit store is unavailable

Phase 5 adds Redis response caching:

- Deterministic cache keys from model, messages, and sampling params
- `X-Cache: HIT` and `X-Cache: MISS` headers
- Configurable cache TTL through `CACHE_TTL_SECONDS`
- `X-Cache-Mode: bypass` for fresh provider calls
- Cache hits are logged with zero estimated provider cost

Phase 6 adds automatic provider fallback:

- Per-model fallback chains in `config/models.yaml`
- Transparent retry across providers when the primary provider fails
- `X-Fallback-Used: true/false` on cache-miss chat responses
- `provider_attempts` DB table for attempt-level logging
- `502` with `All providers failed` when no provider in the chain succeeds
- Demo aliases: `fake-fallback` succeeds through fallback; `fake-all-fail` returns `502`

Phase 7 adds the admin dashboard:

- Self-contained `/admin/` dashboard UI
- Admin key entry in the browser
- KPI panels for requests, cost, cache hit rate, latency, and error rate
- Usage breakdowns by day, provider, team, and model

Phase 8 adds production hardening:

- Dockerfile
- Docker Compose with gateway, Redis, and Postgres
- Postgres-ready async driver
- Alembic migration scaffold
- Prometheus-compatible `/metrics`
- Request ID response headers
- Structured JSON request logs

## Quick Start

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
redis-server
uvicorn app.main:app --reload
```

`requirements.txt` is the exact Python lock generated from `requirements.in`. With `uv`, recreate and sync the environment with:

```bash
uv venv --python 3.11 .venv
uv pip sync requirements.txt --python .venv/bin/python
```

Regenerate the lock only when intentionally updating dependencies:

```bash
uv pip compile requirements.in --python-version 3.11 --output-file requirements.txt
```

If you prefer Docker for Redis:

```bash
docker run --rm -p 6379:6379 redis:7-alpine
```

The default `.env.example` API key is `dev-key`. The app hashes and stores bootstrap keys in SQLite at startup.
The default admin key is `admin-dev-key`.

Open the dashboard:

```text
http://127.0.0.1:8000/admin/
```

Open the customer dashboard:

```text
http://127.0.0.1:3000
```

The FastAPI `/dashboard/` route redirects to the Next.js dashboard during local development.

Run the Next.js dashboard locally:

```bash
cd dashboard
npm ci
npm run dev
```

The customer dashboard uses Next.js, Tailwind CSS, Framer Motion, GSAP, Recharts, and lucide-react.

Test a request:

```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer dev-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "fake-fast",
    "messages": [{"role": "user", "content": "hello"}]
}'
```

Test streaming:

```bash
curl -N http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer dev-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "fake-fast",
    "stream": true,
    "messages": [{"role": "user", "content": "stream this response"}]
  }'
```

Bypass the response cache:

```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer dev-key" \
  -H "X-Cache-Mode: bypass" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "fake-fast",
    "messages": [{"role": "user", "content": "hello"}]
  }'
```

Test fallback locally:

```bash
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer dev-key" \
  -H "X-Cache-Mode: bypass" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "fake-fallback",
    "messages": [{"role": "user", "content": "test fallback"}]
  }'
```

Prometheus metrics:

```bash
curl -s http://127.0.0.1:8000/metrics
```

SaaS signup:

```bash
curl -s http://127.0.0.1:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{
    "email": "founder@example.com",
    "password": "strong-password",
    "name": "Founder",
    "organization_name": "Founder AI"
  }'
```

## Local Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

Compose is for local development only. It starts:

- `gateway` on port `8000`
- `redis` on port `6379`
- `postgres` on port `5432`

Build the hardened production images separately:

```bash
docker build -f Dockerfile.api -t llm-gateway-api .
docker build -f dashboard/Dockerfile -t llm-gateway-dashboard dashboard
```

## Migrations

The app still creates tables automatically at startup for local convenience. The Alembic scaffold is included for production schema management:

```bash
alembic upgrade head
```

## Tests

```bash
pytest
```

Tests use the fake provider and do not call external LLM APIs.

The GitHub Actions CI workflow runs backend tests, frontend lint/typecheck/build, Alembic round-trip migrations, dependency and secret scans, and both production image builds. The release gate runs only after every required job succeeds on `main`.
