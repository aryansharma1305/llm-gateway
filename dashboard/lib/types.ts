export type Organization = {
  id: string;
  name: string;
  slug: string;
  role: "owner" | "admin" | "developer" | "viewer";
};

export type Session = {
  access_token?: string | null;
  token_type?: string;
  user: {
    id: string;
    email: string;
    name: string;
    email_verified: boolean;
  };
  organizations: Organization[];
};

export type ApiKey = {
  id: string;
  name: string;
  team: string;
  prefix: string;
  enabled: boolean;
  requests_per_minute: number;
  requests_per_day: number;
  tokens_per_day: number | null;
  daily_cost_limit_usd: string;
  monthly_cost_limit_usd: string | null;
  model_allowlist: string[];
  provider_allowlist: string[];
  created_at: string;
  revoked_at: string | null;
};

export type ProviderCredential = {
  id: string;
  provider: ProviderName;
  base_url: string | null;
  enabled: boolean;
  configured: boolean;
  key_hint: string;
  updated_at: string;
};

export type ProviderName = "openai" | "anthropic" | "gemini" | "groq";

export type DashboardSummary = {
  organization: { id: string; name: string; slug: string };
  range: { days: number; since: string };
  totals: {
    requests: number;
    cost_usd: string;
    input_tokens: number;
    output_tokens: number;
    average_latency_ms: number;
    cache_hit_rate: number;
    error_rate: number;
  };
  by_day: Array<{ date: string; requests: number; cost_usd: string }>;
  by_provider: Array<{ provider: string; requests: number; cost_usd: string; average_latency_ms?: number }>;
  by_team: Array<{ team: string; requests: number; cost_usd: string }>;
  by_model: Array<{ model_alias: string; requests: number; cost_usd: string }>;
  api_keys: ApiKey[];
  providers: Array<{
    provider: string;
    enabled: boolean;
    base_url: string | null;
    configured: boolean;
  }>;
};

export type RequestLog = {
  id: string;
  request_id: string | null;
  api_key_id: string;
  api_key_name: string;
  api_key_prefix: string;
  team: string;
  model_alias: string;
  provider: string;
  provider_model: string;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: string;
  billable_cost_usd: string;
  latency_ms: number;
  cache_hit: boolean;
  fallback_used: boolean;
  status: string;
  error_message: string | null;
  created_at: string;
};

export type RequestLogDetail = {
  log: RequestLog;
  attempts: Array<{
    id: string;
    provider: string;
    provider_model: string;
    status: string;
    latency_ms: number;
    error_message: string | null;
    created_at: string;
  }>;
  redacted_request: string | null;
  redacted_response: string | null;
};

export type ModelAlias = {
  id: string;
  alias: string;
  routing_strategy: "fallback" | "weighted" | "cheapest" | "fastest";
  primary_provider: string;
  primary_model: string;
  enabled: boolean;
  fallback: Array<{ provider: string; model: string; priority: number; weight: number }>;
  created_at: string;
};

export type GuardrailPolicy = {
  id: string;
  name: string;
  enabled: boolean;
  block_pii: boolean;
  block_secrets: boolean;
  blocked_keywords: string[];
  max_prompt_chars: number | null;
  created_at: string;
};

export type AlertPolicy = {
  id: string;
  name: string;
  metric: string;
  threshold: string;
  window_minutes: number;
  channel: string;
  target: string | null;
  enabled: boolean;
  last_triggered_at: string | null;
  created_at: string;
};

export type AlertEvent = {
  id: string;
  policy_id: string;
  metric: string;
  value: string;
  threshold: string;
  channel: string;
  status: string;
  details: Record<string, unknown>;
  created_at: string;
};

export type BillingPlan = {
  id: string;
  name: string;
  monthly_price_usd: number | null;
  monthly_request_limit: number | null;
  monthly_cost_limit_usd: string | null;
  api_key_limit: number | null;
  provider_limit: number | null;
  seat_limit: number | null;
  features: string[];
};

export type BillingSummary = {
  organization: {
    id: string;
    name: string;
    slug: string;
    plan: string;
    billing_status: string;
    stripe_customer_id: string | null;
    stripe_subscription_id: string | null;
  };
  current_plan: BillingPlan;
  plans: BillingPlan[];
  period: { start: string; end: string };
  usage: {
    requests: number;
    cost_usd: string;
    provider_cost_usd: string;
    billable_cost_usd: string;
    gross_margin_usd: string;
    api_keys: number;
    provider_credentials: number;
  };
  limits: {
    monthly_requests: number | null;
    monthly_cost_usd: string | null;
    api_keys: number | null;
    provider_credentials: number | null;
    seats: number | null;
  };
  utilization: {
    requests: number;
    cost: number;
    api_keys: number;
    provider_credentials: number;
  };
};

export type EnterpriseSettings = {
  organization_id: string;
  ip_allowlist: string[];
  no_log_mode: boolean;
  data_retention_days: number;
  sso_enabled: boolean;
};

export type AuditLog = {
  id: string;
  user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
};
