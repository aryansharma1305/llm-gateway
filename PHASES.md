# LLM Gateway Build Phases

## Phase 1: Core Gateway MVP

Goal: build a runnable OpenAI-compatible gateway with the minimum production-shaped structure.

- FastAPI application scaffold
- `POST /v1/chat/completions`
- `GET /health`
- `GET /v1/models`
- API key authentication using hashed keys in SQLite
- Config-driven model routing from `config/models.yaml`
- Provider abstraction with a fake local provider and OpenAI provider wrapper
- Basic cost calculation and request logging
- Unit/integration tests that do not require network calls

## Phase 2: Multi-Provider Routing

Goal: support multiple real providers behind one stable client API.

- Anthropic provider wrapper
- Gemini provider wrapper
- Groq provider wrapper through OpenAI-compatible API
- Provider-specific request/response normalization
- Clear 400 errors for unknown aliases

## Phase 3: Durable Logging and Cost Visibility

Goal: make usage queryable and useful for operations.

- Expanded request log fields
- Provider rate table storage
- Admin usage API
- Date/team/model/provider aggregations
- Seed scripts for local demo data

## Phase 4: Redis Rate Limiting

Goal: enforce fair usage before provider calls.

- Redis async client
- Per-key requests-per-minute limit
- Per-key requests-per-day limit
- Daily cost ceiling checks
- `429` responses with `Retry-After`

## Phase 5: Response Caching

Goal: reduce repeated provider calls and cost.

- Deterministic cache key from normalized request body
- Redis cache reads and writes
- `X-Cache: HIT/MISS` response headers
- `X-Cache-Mode: bypass`
- Cache failure warnings that do not fail requests

## Phase 6: Automatic Provider Fallback

Goal: increase availability when providers fail.

- Per-model fallback chains from YAML
- Timeout and 5xx retry policy
- Attempt-level logging
- `502` when all providers fail

## Phase 7: Admin Dashboard

Goal: make the gateway demo-friendly and operationally useful.

- `/admin/` dashboard
- Usage, cost, latency, and cache hit metrics
- Breakdowns by team, model, provider, and time range
- Separate admin credential

Status: implemented.

## Phase 8: Production Hardening

Goal: prepare the project for deployment.

- Dockerfile and Docker Compose
- Postgres configuration
- Alembic migrations
- Structured JSON logs
- Prometheus `/metrics`
- End-to-end README and deployment guide

Status: implemented.
