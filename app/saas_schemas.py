from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=12, max_length=256)
    name: str = Field(min_length=1, max_length=160)
    organization_name: str = Field(min_length=1, max_length=160)


class LoginRequest(BaseModel):
    email: str
    password: str
    mfa_code: str | None = Field(default=None, pattern=r"^\d{6}$")


class AuthTokenResponse(BaseModel):
    access_token: str | None = None
    token_type: str = "bearer"
    user: dict[str, object]
    organizations: list[dict[str, object]]


class InviteCreateRequest(BaseModel):
    email: str
    role: str = Field(pattern="^(owner|admin|developer|viewer)$")


class InviteCreateResponse(BaseModel):
    id: str
    email: str
    role: str
    invite_token: str


class InviteAcceptRequest(BaseModel):
    invite_token: str
    name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=12, max_length=256)


class EmailTokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=512)


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=20, max_length=512)
    password: str = Field(min_length=12, max_length=256)


class MfaCodeRequest(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    team: str = Field(default="default", min_length=1, max_length=120)
    requests_per_minute: int = Field(default=100, ge=1, le=100_000)
    requests_per_day: int = Field(default=10_000, ge=1, le=10_000_000)
    tokens_per_day: int | None = Field(default=None, ge=1, le=1_000_000_000)
    daily_cost_limit_usd: float = Field(default=50.0, ge=0)
    monthly_cost_limit_usd: float | None = Field(default=1000.0, ge=0)
    model_allowlist: list[str] = Field(default_factory=list)
    provider_allowlist: list[str] = Field(default_factory=list)


class ApiKeyUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    team: str = Field(default="default", min_length=1, max_length=120)
    requests_per_minute: int = Field(default=100, ge=1, le=100_000)
    requests_per_day: int = Field(default=10_000, ge=1, le=10_000_000)
    tokens_per_day: int | None = Field(default=None, ge=1, le=1_000_000_000)
    daily_cost_limit_usd: float = Field(default=50.0, ge=0)
    monthly_cost_limit_usd: float | None = Field(default=1000.0, ge=0)
    model_allowlist: list[str] = Field(default_factory=list)
    provider_allowlist: list[str] = Field(default_factory=list)
    enabled: bool = True


class ApiKeyResponse(BaseModel):
    id: str
    name: str
    team: str
    prefix: str
    enabled: bool
    requests_per_minute: int
    requests_per_day: int
    tokens_per_day: int | None
    daily_cost_limit_usd: str
    monthly_cost_limit_usd: str | None
    model_allowlist: list[str]
    provider_allowlist: list[str]
    created_at: str
    revoked_at: str | None


class ApiKeyCreateResponse(BaseModel):
    api_key: ApiKeyResponse
    secret_key: str


class ProviderCredentialUpsertRequest(BaseModel):
    provider: str = Field(pattern="^(openai|anthropic|gemini|groq)$")
    api_key: str = Field(min_length=3, max_length=4096)
    base_url: str | None = Field(default=None, max_length=255)
    enabled: bool = True


class ProviderCredentialResponse(BaseModel):
    id: str
    provider: str
    base_url: str | None
    enabled: bool
    configured: bool
    key_hint: str
    updated_at: str


class ProviderCredentialTestResponse(BaseModel):
    status: str
    provider: str
    mode: str
    base_url: str


class BillingCheckoutRequest(BaseModel):
    plan: str = Field(pattern="^(pro|team|enterprise)$")


class BillingCheckoutResponse(BaseModel):
    url: str
    session_id: str
    provider: str


class BillingPortalResponse(BaseModel):
    url: str
    provider: str


class GuardrailPolicyUpsertRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    enabled: bool = True
    block_pii: bool = False
    block_secrets: bool = False
    blocked_keywords: list[str] = Field(default_factory=list, max_length=100)
    max_prompt_chars: int | None = Field(default=None, ge=1, le=1_000_000)


class GuardrailPolicyResponse(BaseModel):
    id: str
    name: str
    enabled: bool
    block_pii: bool
    block_secrets: bool
    blocked_keywords: list[str]
    max_prompt_chars: int | None
    created_at: str


class RequestLogResponse(BaseModel):
    id: str
    request_id: str | None
    api_key_id: str
    api_key_name: str
    api_key_prefix: str
    team: str
    model_alias: str
    provider: str
    provider_model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: str
    billable_cost_usd: str
    latency_ms: int
    cache_hit: bool
    fallback_used: bool
    status: str
    error_message: str | None
    created_at: str


class ProviderAttemptResponse(BaseModel):
    id: str
    provider: str
    provider_model: str
    status: str
    latency_ms: int
    error_message: str | None
    created_at: str


class RequestLogDetailResponse(BaseModel):
    log: RequestLogResponse
    attempts: list[ProviderAttemptResponse]
    redacted_request: str | None
    redacted_response: str | None


class UsageRollupResponse(BaseModel):
    id: str
    period: str
    period_start: str
    period_end: str
    requests: int
    input_tokens: int
    output_tokens: int
    provider_cost_usd: str
    billable_cost_usd: str
    gross_margin_usd: str
    gross_margin_rate: float
    cache_hits: int
    errors: int


class AlertPolicyUpsertRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    metric: str = Field(pattern="^(budget|error_rate|latency|provider_failures)$")
    threshold: float = Field(ge=0)
    window_minutes: int = Field(default=60, ge=5, le=43_200)
    channel: str = Field(default="email", pattern="^(email|slack|webhook)$")
    target: str | None = Field(default=None, max_length=512)
    enabled: bool = True


class AlertPolicyResponse(BaseModel):
    id: str
    name: str
    metric: str
    threshold: str
    window_minutes: int
    channel: str
    target: str | None
    enabled: bool
    last_triggered_at: str | None
    created_at: str


class AlertEventResponse(BaseModel):
    id: str
    policy_id: str
    metric: str
    value: str
    threshold: str
    channel: str
    status: str
    details: dict[str, object]
    created_at: str


class RouteTargetRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=160)
    priority: int = Field(default=1, ge=1, le=100)
    weight: int = Field(default=100, ge=0, le=10_000)


class ModelAliasUpsertRequest(BaseModel):
    alias: str = Field(min_length=1, max_length=120)
    routing_strategy: str = Field(default="fallback", pattern="^(fallback|weighted|cheapest|fastest)$")
    primary_provider: str = Field(min_length=1, max_length=80)
    primary_model: str = Field(min_length=1, max_length=160)
    enabled: bool = True
    fallback: list[RouteTargetRequest] = Field(default_factory=list, max_length=10)


class ModelAliasResponse(BaseModel):
    id: str
    alias: str
    routing_strategy: str
    primary_provider: str
    primary_model: str
    enabled: bool
    fallback: list[dict[str, object]]
    created_at: str


class EnterpriseSettingsRequest(BaseModel):
    ip_allowlist: list[str] = Field(default_factory=list, max_length=100)
    no_log_mode: bool = False
    data_retention_days: int = Field(default=90, ge=1, le=3650)
    sso_enabled: bool = False


class EnterpriseSettingsResponse(BaseModel):
    organization_id: str
    ip_allowlist: list[str]
    no_log_mode: bool
    data_retention_days: int
    sso_enabled: bool


class AuditLogResponse(BaseModel):
    id: str
    user_id: str | None
    action: str
    resource_type: str
    resource_id: str | None
    metadata: dict[str, object]
    created_at: str
