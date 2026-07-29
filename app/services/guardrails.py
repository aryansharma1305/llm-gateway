import json
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import GuardrailPolicy

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}(?!\d)")
SECRET_PATTERNS = (
    ("openai_api_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("named_api_key", re.compile(r"\b(?:api[_-]?key|access[_-]?token|secret)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{12,}", re.IGNORECASE)),
)


@dataclass(frozen=True)
class GuardrailDecision:
    allowed: bool
    reason: str | None = None
    policy_id: str | None = None
    policy_name: str | None = None
    matched_rule: str | None = None


async def evaluate_guardrails(
    *,
    session: AsyncSession,
    organization_id: str,
    messages: list[dict[str, Any]],
) -> GuardrailDecision:
    prompt_text = prompt_text_from_messages(messages)
    policies = (
        await session.scalars(
            select(GuardrailPolicy)
            .where(GuardrailPolicy.organization_id == organization_id, GuardrailPolicy.enabled.is_(True))
            .order_by(GuardrailPolicy.created_at.asc(), GuardrailPolicy.name.asc())
        )
    ).all()

    for policy in policies:
        if policy.max_prompt_chars and len(prompt_text) > policy.max_prompt_chars:
            return _blocked(
                policy,
                "Prompt exceeds the configured character limit.",
                "max_prompt_chars",
            )

        for keyword in parse_blocked_keywords(policy.blocked_keywords):
            if keyword and keyword.lower() in prompt_text.lower():
                return _blocked(policy, f"Prompt contains blocked keyword: {keyword}.", "blocked_keyword")

        if policy.block_pii and (EMAIL_RE.search(prompt_text) or PHONE_RE.search(prompt_text)):
            return _blocked(policy, "Prompt contains likely personal information.", "pii")

        if policy.block_secrets:
            for name, pattern in SECRET_PATTERNS:
                if pattern.search(prompt_text):
                    return _blocked(policy, "Prompt contains likely secret material.", name)

    return GuardrailDecision(allowed=True)


def prompt_text_from_messages(messages: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for message in messages:
        content = message.get("content", "")
        if isinstance(content, str):
            parts.append(content)
        else:
            parts.append(json.dumps(content, separators=(",", ":"), default=str))
    return "\n".join(parts)


def parse_blocked_keywords(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, list):
        return [str(item).strip() for item in parsed if str(item).strip()]
    return [item.strip() for item in re.split(r"[\n,]", value) if item.strip()]


def serialize_blocked_keywords(keywords: list[str]) -> str:
    normalized = []
    seen = set()
    for keyword in keywords:
        clean = keyword.strip()
        key = clean.lower()
        if clean and key not in seen:
            normalized.append(clean)
            seen.add(key)
    return json.dumps(normalized, separators=(",", ":"))


def redact_messages(messages: list[dict[str, Any]]) -> str:
    redacted_messages = []
    for message in messages:
        content = str(message.get("content", ""))
        content = EMAIL_RE.sub("[redacted-email]", content)
        content = PHONE_RE.sub("[redacted-phone]", content)
        for _, pattern in SECRET_PATTERNS:
            content = pattern.sub("[redacted-secret]", content)
        if len(content) > 500:
            content = f"{content[:500]}...[truncated]"
        redacted_messages.append({"role": message.get("role", "user"), "content": content})
    return json.dumps({"messages": redacted_messages}, separators=(",", ":"))


def redact_sensitive_text(value: str | None, *, max_length: int = 2000) -> str | None:
    if value is None:
        return None
    redacted = EMAIL_RE.sub("[redacted-email]", value)
    redacted = PHONE_RE.sub("[redacted-phone]", redacted)
    for _, pattern in SECRET_PATTERNS:
        redacted = pattern.sub("[redacted-secret]", redacted)
    if len(redacted) > max_length:
        redacted = f"{redacted[:max_length]}...[truncated]"
    return redacted


def _blocked(policy: GuardrailPolicy, reason: str, matched_rule: str) -> GuardrailDecision:
    return GuardrailDecision(
        allowed=False,
        reason=reason,
        policy_id=policy.id,
        policy_name=policy.name,
        matched_rule=matched_rule,
    )
