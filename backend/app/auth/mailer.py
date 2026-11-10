
from email.message import EmailMessage
from html import escape
import logging
import os
import re
from urllib.parse import urlsplit, parse_qs

import aiosmtplib
import httpx

logger = logging.getLogger(__name__)

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"


def _development_mode() -> bool:
    return os.getenv("APP_ENV", "development").lower() == "development"


def _safe_smtp_host(host: str) -> str:
    try:
        parts = urlsplit(f"//{host}")
        if parts.username or parts.password:
            return "<redacted>"
        return parts.hostname or "<invalid>"
    except ValueError:
        return "<invalid>"


def _safe_smtp_error(exc: Exception, sensitive_values: list[str]) -> str:
    message = str(exc)
    for value in sorted(
        (value for value in sensitive_values if value),
        key=len,
        reverse=True,
    ):
        message = message.replace(value, "[REDACTED]")

    message = re.sub(r"https?://\S+", "[REDACTED_URL]", message)
    message = re.sub(r"(?i)(token=)[^\s&]+", r"\1[REDACTED]", message)
    return message[:500]


async def send_password_reset(email: str, reset_url: str) -> bool:
    sender = (
        os.getenv("EMAIL_FROM")
        or os.getenv("SMTP_FROM_EMAIL")
        or ""
    ).strip()

    if not sender:
        logger.warning("Password reset email is unavailable")
        return False

    message = EmailMessage()
    message["Subject"] = "Reset your ChurnGuard password"
    message["From"] = sender
    message["To"] = email

    plain_body = (
        "A password reset was requested for your ChurnGuard account.\n\n"
        f"Reset your password using this link "
        f"(it expires in 30 minutes): {reset_url}\n\n"
        "If you did not request a password reset, you can ignore this email."
    )

    safe_url = escape(reset_url, quote=True)

    html_body = f"""<!doctype html>
<html>
<body style="margin:0;background:#f4f6fb;font-family:Arial,sans-serif;color:#172033">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 12px">
<tr><td align="center">
<table role="presentation" width="560" cellspacing="0" cellpadding="0"
style="max-width:560px;background:#fff;border-radius:16px;padding:36px">
<tr><td>
<div style="font-size:13px;font-weight:bold;letter-spacing:1px;color:#5149c8">
CHURNGUARD
</div>
<h1 style="font-size:25px;margin:22px 0 12px">Reset your password</h1>
<p style="font-size:16px;line-height:1.6">
We received a request to reset the password for your ChurnGuard account.
Use the button below to choose a new password.
</p>
<p style="margin:28px 0">
<a href="{safe_url}"
style="display:inline-block;background:#5149c8;color:#fff;text-decoration:none;
font-weight:bold;padding:14px 22px;border-radius:9px">
Reset password
</a>
</p>
<p style="font-size:14px;line-height:1.6;color:#4b5565">
This link expires in 30 minutes. If you did not request a password reset,
you can ignore this email.
</p>
<p style="font-size:12px;line-height:1.6;color:#667085">
If the button does not work, copy and paste this link into your browser:<br>
<a href="{safe_url}" style="color:#5149c8;word-break:break-all">{safe_url}</a>
</p>
</td></tr></table>
</td></tr></table>
</body>
</html>"""

    message.set_content(plain_body)
    message.add_alternative(html_body, subtype="html")

    # Production uses Brevo's HTTPS API instead of SMTP.
    if os.getenv("APP_ENV", "development").lower() == "production":
        api_key = os.getenv("BREVO_API_KEY", "").strip()

        if not api_key:
            logger.warning("Password reset email unavailable: API key not configured")
            return False

        payload = {
            "sender": {
                "name": os.getenv("EMAIL_FROM_NAME", "ChurnGuard"),
                "email": sender,
            },
            "to": [{"email": email}],
            "subject": message["Subject"],
            "textContent": plain_body,
            "htmlContent": html_body,
        }

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    BREVO_API_URL,
                    headers={
                        "accept": "application/json",
                        "api-key": api_key,
                        "content-type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()

            logger.info("Password reset email accepted by email provider")
            return True

        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Password reset API delivery failed: HTTP %s",
                exc.response.status_code,
            )
            return False

        except httpx.RequestError as exc:
            logger.warning(
                "Password reset API connection failed: %s",
                type(exc).__name__,
            )
            return False

    # Local development continues using the existing SMTP configuration.
    email_host = (os.getenv("EMAIL_HOST") or "").strip()
    smtp_host = (os.getenv("SMTP_HOST") or "").strip()
    host = email_host or smtp_host

    if not host:
        logger.warning("Password reset email unavailable: SMTP host not configured")
        return False

    port_text = os.getenv("EMAIL_PORT") or os.getenv("SMTP_PORT", "587")

    try:
        port = int(port_text)
    except ValueError:
        logger.warning("Password reset SMTP configuration is invalid")
        return False

    username = os.getenv("EMAIL_USERNAME") or os.getenv("SMTP_USERNAME") or None
    password = os.getenv("EMAIL_PASSWORD") or os.getenv("SMTP_PASSWORD") or None

    start_tls = os.getenv("SMTP_STARTTLS", "true").lower() == "true"
    use_tls = os.getenv("SMTP_USE_TLS", "false").lower() == "true"

    if _development_mode():
        logger.info(
            "Password reset SMTP configured: host=%s port=%d auth_configured=%s",
            _safe_smtp_host(host),
            port,
            bool(username and password),
        )

    try:
        await aiosmtplib.send(
            message,
            hostname=host,
            port=port,
            username=username,
            password=password,
            start_tls=start_tls,
            use_tls=use_tls,
            timeout=10,
        )

        if _development_mode():
            logger.info(
                "Password reset SMTP delivery accepted: host=%s port=%d",
                _safe_smtp_host(host),
                port,
            )

        return True

    except Exception as exc:
        if _development_mode():
            token = parse_qs(
                urlsplit(reset_url).fragment
            ).get("token", [""])[0]

            safe_message = _safe_smtp_error(
                exc,
                [email, reset_url, token, host, sender,
                 username or "", password or ""],
            )

            logger.warning(
                "Password reset SMTP delivery failed: exception=%s message=%s",
                type(exc).__name__,
                safe_message,
            )
        else:
            logger.warning("Password reset SMTP delivery failed")

        return False
