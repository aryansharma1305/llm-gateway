from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)
    name: str = Field(min_length=1, max_length=160)
    organization_name: str = Field(min_length=1, max_length=160)


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthTokenResponse(BaseModel):
    access_token: str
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
    password: str = Field(min_length=8)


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
