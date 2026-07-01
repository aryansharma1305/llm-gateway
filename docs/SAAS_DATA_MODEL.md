# LLM Gateway SaaS Data Model

This is the target data model for the SaaS version.

## Core Tables

### organizations

- id
- name
- slug
- plan
- billing_status
- stripe_customer_id
- stripe_subscription_id
- created_at

### users

- id
- email
- password_hash
- name
- email_verified
- created_at

### organization_members

- id
- organization_id
- user_id
- role
- created_at

### gateway_api_keys

- id
- organization_id
- key_hash
- name
- prefix
- enabled
- requests_per_minute
- requests_per_day
- tokens_per_day
- daily_cost_limit_usd
- monthly_cost_limit_usd
- created_by_user_id
- created_at
- revoked_at

### provider_credentials

- id
- organization_id
- provider
- encrypted_api_key
- base_url
- enabled
- created_at
- updated_at

### model_aliases

- id
- organization_id
- alias
- primary_provider
- primary_model
- enabled
- created_at

### model_fallbacks

- id
- model_alias_id
- provider
- model
- priority
- created_at

### request_logs

- id
- organization_id
- api_key_id
- request_id
- model_alias
- provider
- provider_model
- input_tokens
- output_tokens
- estimated_provider_cost_usd
- billable_cost_usd
- latency_ms
- cache_hit
- fallback_used
- status
- error_message
- redacted_request
- redacted_response
- created_at

### provider_attempts

- id
- organization_id
- request_log_id
- provider
- provider_model
- status
- latency_ms
- error_message
- created_at

### usage_rollups

- id
- organization_id
- period
- period_start
- period_end
- requests
- input_tokens
- output_tokens
- provider_cost_usd
- billable_cost_usd
- cache_hits
- errors

### guardrail_policies

- id
- organization_id
- name
- enabled
- block_pii
- block_secrets
- blocked_keywords
- max_prompt_chars
- created_at

### audit_logs

- id
- organization_id
- user_id
- action
- resource_type
- resource_id
- metadata
- created_at

## Important Data Rules

- Every customer-owned row must include `organization_id`.
- Raw gateway API keys must never be stored.
- Provider credentials must be encrypted before storage.
- Request logs should support redaction.
- Billing rollups should be derived from immutable request logs.
- Audit logs should be append-only.

## Migration Strategy From Current App

1. Add `organizations`.
2. Add `users`.
3. Add `organization_members`.
4. Rename current `api_keys` concept into org-scoped gateway keys.
5. Add `organization_id` to request logs and provider attempts.
6. Move global provider keys into org-scoped encrypted credentials.
7. Move global model aliases into org-scoped model aliases.
8. Add usage rollups for billing.
