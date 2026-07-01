# LLM Gateway SaaS Vision

## What We Are Building

We are building a hosted LLM Gateway SaaS: a control plane that companies put between their applications and LLM providers.

Instead of every engineering team calling OpenAI, Anthropic, Gemini, Groq, or other providers directly, they call one gateway endpoint. The SaaS handles provider routing, API key management, budgets, rate limits, caching, fallbacks, logs, analytics, guardrails, and billing.

The product is not a chatbot. It is infrastructure for companies already using LLMs in production.

## One-Line Positioning

One API to route, control, observe, and govern all company LLM traffic.

## Target Customers

- Startups building AI products
- SaaS companies adding AI features
- Internal platform teams
- AI engineering teams
- Enterprises that need cost control and governance
- Agencies managing many customer AI apps

## Core User Personas

### Platform Admin

Owns provider keys, budgets, teams, routing, and compliance controls.

Needs:
- Org-wide usage visibility
- Cost controls
- Provider reliability
- Audit logs
- Security and access management

### Developer

Integrates the gateway into applications.

Needs:
- OpenAI-compatible API
- Easy API key creation
- Clear docs
- Logs for debugging
- Stable model aliases

### Finance / Operations

Tracks spend and budgets.

Needs:
- Spend by team
- Spend by model
- Spend by customer/project
- Budget alerts
- Invoice visibility

## Product Promise

Teams can ship AI features faster while the company keeps control over cost, reliability, security, and observability.

## Current Project State

The current codebase already has:

- OpenAI-compatible chat endpoint
- Multi-provider wrappers
- API key authentication
- SQLite/Postgres-ready request logging
- Cost calculation
- Redis rate limiting
- Redis response caching
- Provider fallback chains
- Admin dashboard
- Metrics endpoint
- Docker Compose
- Alembic migration scaffold

This is now a strong local gateway. The next work turns it into a hosted multi-tenant SaaS.

## SaaS North Star

A customer should be able to:

1. Sign up.
2. Create an organization.
3. Add provider credentials.
4. Create a gateway API key.
5. Replace their OpenAI base URL with our gateway URL.
6. See usage, cost, logs, latency, cache hits, and failures.
7. Set budgets, limits, guardrails, and routing policies.
8. Pay through Stripe.

## MVP SaaS Scope

The SaaS MVP should include:

- Auth and signup
- Organizations
- Users and roles
- API key management
- Provider key management
- Hosted gateway endpoint
- Usage dashboard
- Request logs
- Per-key limits
- Stripe subscription billing
- Basic docs

## Post-MVP Scope

After MVP:

- Streaming support
- Guardrails
- Prompt library
- Alerts
- Advanced routing
- SSO/SAML
- Audit logs
- Team-level budgets
- Enterprise deployments
