from email.message import EmailMessage
import os

import aiosmtplib


async def send_password_reset(email: str, reset_url: str) -> bool:
    host = os.getenv("SMTP_HOST", "").strip()
    sender = os.getenv("SMTP_FROM_EMAIL", "").strip()
    if not host or not sender:
        return False
    message = EmailMessage()
    message["Subject"] = "Reset your ChurnGuard password"
    message["From"] = sender
    message["To"] = email
    message.set_content(
        "A password reset was requested for your ChurnGuard account. "
        f"Use this one-time link within the configured period: {reset_url}"
    )
    try:
        await aiosmtplib.send(
            message,
            hostname=host,
            port=int(os.getenv("SMTP_PORT", "587")),
            username=os.getenv("SMTP_USERNAME") or None,
            password=os.getenv("SMTP_PASSWORD") or None,
            start_tls=os.getenv("SMTP_STARTTLS", "true").lower() == "true",
            use_tls=os.getenv("SMTP_USE_TLS", "false").lower() == "true",
            timeout=10,
        )
        return True
    except Exception:
        # Do not log the message, token, credentials, or provider exception text.
        return False
