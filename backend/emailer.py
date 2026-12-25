"""Emergent managed email (runs on Resend) — used for login OTP codes."""
import logging
import os
from html import escape

import httpx

from email_guard import _assert_safe_email

logger = logging.getLogger(__name__)
# `or`, not a default= argument: the platform sets this to "" when it has no value.
EMAIL_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
EMAIL_FROM_NAME = "JK Products"
EMAIL_REPLY_TO = None
BILLING_CODES = ("insufficient_credits", "integration_disabled", "daily_limit_reached")


class EmailError(RuntimeError):
    pass


async def send_email(*, to: list[str], subject: str, html: str, idempotency_key: str | None = None) -> str:
    """Send one email; `html` comes from a server-side template. Returns the provider id."""
    _assert_safe_email(subject, html)
    key = os.environ.get("EMERGENT_EMAIL_KEY")
    if not key:
        raise EmailError("Email is not configured yet")
    payload = {"to": to, "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    if EMAIL_REPLY_TO:
        payload["contact_email"] = EMAIL_REPLY_TO
    if idempotency_key:
        payload["idempotency_key"] = idempotency_key
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{EMAIL_BASE.rstrip('/')}/api/v1/email/send",
                                 headers={"X-Email-Key": key}, json=payload)
    if resp.status_code == 202:
        return resp.json().get("id", "")
    try:
        err = resp.json()
    except ValueError:
        err = {}
    if err.get("code") in BILLING_CODES:
        logger.warning("Email paused: %s: %s", err.get("code"), err.get("message", ""))
        raise EmailError("Email is temporarily unavailable")
    if resp.status_code == 422:
        logger.warning("Email rejected: %s", err.get("error") or resp.text[:200])
        raise EmailError("This email could not be sent")
    if resp.status_code == 429:
        raise EmailError("Too many emails, try again in a few minutes")
    logger.error("Email send failed: %s %s", resp.status_code, resp.text[:200])
    raise EmailError("Failed to send email")


def build_otp_email(code: str) -> tuple[str, str]:
    brand = escape(EMAIL_FROM_NAME)
    subject = f"Your {EMAIL_FROM_NAME} login code"
    html = (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f0f2f5">'
        '<tr><td align="center" style="padding:32px 12px">'
        '<table role="presentation" width="440" cellpadding="0" cellspacing="0" '
        'style="background:#ffffff;border-radius:8px;font-family:Arial,sans-serif">'
        f'<tr><td style="padding:24px 28px 8px;font-size:20px;font-weight:bold;color:#1877F2">{brand}</td></tr>'
        '<tr><td style="padding:8px 28px;font-size:14px;color:#1c1e21">Use this one-time code to finish signing in:</td></tr>'
        f'<tr><td style="padding:12px 28px;font-size:32px;letter-spacing:8px;font-weight:bold;color:#1c1e21">{escape(code)}</td></tr>'
        '<tr><td style="padding:8px 28px 24px;font-size:12px;color:#606770">The code expires in a few minutes. '
        'If you did not try to sign in, you can ignore this email.</td></tr>'
        f'<tr><td style="padding:12px 28px;border-top:1px solid #e4e6eb;font-size:11px;color:#8a8d91">Sent by {brand}. '
        'We never ask for your password by email.</td></tr>'
        '</table></td></tr></table>'
    )
    return subject, html
