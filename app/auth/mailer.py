from email.message import EmailMessage
from html import escape
import logging
import os
import re
from urllib.parse import parse_qs, urlsplit

import aiosmtplib

logger = logging.getLogger(__name__)


def _development_mode() -> bool:
    return os.getenv("APP_ENV", "development").lower() == "development"


def _safe_smtp_host(host: str) -> str:
    # Avoid logging userinfo if a malformed host value contains credentials.
    try:
        parts = urlsplit(f"//{host}")
        if parts.username or parts.password:
            return "<redacted>"
        return parts.hostname or "<invalid>"
    except ValueError:
        return "<invalid>"


def _safe_smtp_error(exc: Exception, sensitive_values: list[str]) -> str:
    message = str(exc)
    for value in sorted((value for value in sensitive_values if value), key=len, reverse=True):
        message = message.replace(value, "[REDACTED]")
    message = re.sub(r"https?://\S+", "[REDACTED_URL]", message)
    message = re.sub(r"(?i)(token=)[^\s&]+", r"\1[REDACTED]", message)
    return message[:500]


async def send_password_reset(email: str, reset_url: str) -> bool:
    email_host = (os.getenv("EMAIL_HOST") or "").strip()
    smtp_host = (os.getenv("SMTP_HOST") or "").strip()
    email_sender = (os.getenv("EMAIL_FROM") or "").strip()
    smtp_sender = (os.getenv("SMTP_FROM_EMAIL") or "").strip()
    host = email_host or smtp_host
    sender = email_sender or smtp_sender
    host_source = "EMAIL_HOST" if email_host else "SMTP_HOST" if smtp_host else "unset"
    sender_source = "EMAIL_FROM" if email_sender else "SMTP_FROM_EMAIL" if smtp_sender else "unset"
    if not host or not sender:
        if _development_mode():
            logger.warning(
                "Password reset email unavailable: host_configured=%s sender_configured=%s",
                bool(host), bool(sender),
            )
        else:
            logger.warning("Password reset email is unavailable")
        return False
    port_text = os.getenv("EMAIL_PORT") or os.getenv("SMTP_PORT", "587")
    try:
        port = int(port_text)
    except ValueError as exc:
        if _development_mode():
            logger.warning("Password reset SMTP configuration invalid: port is not an integer")
        else:
            logger.warning("Password reset SMTP configuration is invalid")
        return False
    username = os.getenv("EMAIL_USERNAME") or os.getenv("SMTP_USERNAME") or None
    password = os.getenv("EMAIL_PASSWORD") or os.getenv("SMTP_PASSWORD") or None
    start_tls = os.getenv("SMTP_STARTTLS", "true").lower() == "true"
    use_tls = os.getenv("SMTP_USE_TLS", "false").lower() == "true"
    if _development_mode():
        logger.info(
            "Password reset SMTP configured: host=%s port=%d host_source=%s sender_source=%s auth_configured=%s start_tls=%s use_tls=%s",
            _safe_smtp_host(host), port, host_source, sender_source,
            bool(username and password), start_tls, use_tls,
        )
    message = EmailMessage()
    message["Subject"] = "Reset your ChurnGuard password"
    message["From"] = sender
    message["To"] = email
    safe_url = escape(reset_url, quote=True)
    message.set_content(
        "A password reset was requested for your ChurnGuard account.\n\n"
        f"Reset your password using this link (it expires in 30 minutes): {reset_url}\n\n"
        "If you did not request a password reset, you can ignore this email."
    )
    html_body = f"""<!doctype html>
<html><body style="margin:0;background:#f4f6fb;font-family:Arial,sans-serif;color:#172033">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:32px 12px"><tr><td align="center">
<table role="presentation" width="560" cellspacing="0" cellpadding="0" style="max-width:560px;background:#fff;border-radius:16px;padding:36px">
<tr><td><div style="font-size:13px;font-weight:bold;letter-spacing:1px;color:#5149c8">CHURNGUARD</div>
<h1 style="font-size:25px;margin:22px 0 12px">Reset your password</h1>
<p style="font-size:16px;line-height:1.6">We received a request to reset the password for your ChurnGuard account. Use the button below to choose a new password.</p>
<p style="margin:28px 0"><a href="{safe_url}" style="display:inline-block;background:#5149c8;color:#fff;text-decoration:none;font-weight:bold;padding:14px 22px;border-radius:9px">Reset password</a></p>
<p style="font-size:14px;line-height:1.6;color:#4b5565">This link expires in 30 minutes. If you did not request a password reset, you can ignore this email.</p>
<p style="font-size:12px;line-height:1.6;color:#667085">If the button does not work, copy and paste this link into your browser:<br><a href="{safe_url}" style="color:#5149c8;word-break:break-all">{safe_url}</a></p>
</td></tr></table></td></tr></table></body></html>"""
    message.add_alternative(html_body, subtype="html")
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
            logger.info("Password reset SMTP delivery accepted: host=%s port=%d", _safe_smtp_host(host), port)
        return True
    except Exception as exc:
        # Diagnostics are local-only and redact the recipient, URL, credentials,
        # username, sender, and configured host before logging exception text.
        if _development_mode():
            token = parse_qs(urlsplit(reset_url).fragment).get("token", [""])[0]
            safe_message = _safe_smtp_error(
                exc,
                [email, reset_url, token, host, sender, username or "", password or ""],
            )
            logger.warning(
                "Password reset SMTP delivery failed: exception=%s message=%s",
                type(exc).__name__, safe_message,
            )
        else:
            logger.warning("Password reset email delivery failed")
        return False
