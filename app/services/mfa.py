import base64
import hashlib
import hmac
import secrets
import struct
import time

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


def generate_mfa_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def encrypt_mfa_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_mfa_secret(encrypted: str) -> str:
    try:
        return _fernet().decrypt(encrypted.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("MFA secret cannot be decrypted") from exc


def verify_totp(secret: str, code: str, *, now: int | None = None) -> bool:
    if len(code) != 6 or not code.isdigit():
        return False
    current = int(now or time.time()) // 30
    return any(hmac.compare_digest(_totp(secret, counter), code) for counter in range(current - 1, current + 2))


def provisioning_uri(*, secret: str, email: str, issuer: str = "GatewayHQ") -> str:
    from urllib.parse import quote

    return f"otpauth://totp/{quote(issuer)}:{quote(email)}?secret={secret}&issuer={quote(issuer)}"


def _totp(secret: str, counter: int) -> str:
    padded = secret + "=" * (-len(secret) % 8)
    key = base64.b32decode(padded, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{number:06d}"


def _fernet() -> Fernet:
    settings = get_settings()
    raw_key = settings.mfa_encryption_key
    if not raw_key:
        if settings.is_production:
            raise ValueError("MFA_ENCRYPTION_KEY is required to configure MFA")
        raw_key = settings.auth_token_secret
    derived = base64.urlsafe_b64encode(hashlib.sha256(raw_key.encode("utf-8")).digest())
    return Fernet(derived)
