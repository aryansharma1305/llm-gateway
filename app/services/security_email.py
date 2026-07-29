import asyncio
from email.message import EmailMessage
import smtplib
from urllib.parse import quote

from app.config import get_settings


async def send_verification_email(email: str, token: str) -> None:
    settings = get_settings()
    link = f"{settings.dashboard_public_url.rstrip('/')}/verify-email?token={quote(token)}"
    await _send(
        email,
        "Verify your GatewayHQ email",
        f"Verify your email by opening this link:\n\n{link}\n\nThis link expires shortly and can be used once.",
    )


async def send_password_reset_email(email: str, token: str) -> None:
    settings = get_settings()
    link = f"{settings.dashboard_public_url.rstrip('/')}/reset-password?token={quote(token)}"
    await _send(
        email,
        "Reset your GatewayHQ password",
        f"Reset your password by opening this link:\n\n{link}\n\nThis link expires shortly and can be used once.",
    )


async def _send(recipient: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        return
    message = EmailMessage()
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    await asyncio.to_thread(_deliver, message)


def _deliver(message: EmailMessage) -> None:
    settings = get_settings()
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password or "")
        smtp.send_message(message)
