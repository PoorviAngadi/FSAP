"""Notification channels (SRS FR-NOT-03..05). Each returns True on success."""

import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)


def send_email(recipients: list[str], subject: str, body: str) -> bool:
    s = get_settings()
    if not s.smtp_host or not recipients:
        log.info("Email not configured; skipped: %s", subject)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, ", ".join(recipients), subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        log.warning("Email failed: %s", exc)
        return False


def send_telegram(text: str, chat_id: str | None = None) -> bool:
    s = get_settings()
    chat = chat_id or s.telegram_alert_chat_id
    if not s.telegram_bot_token or not chat:
        log.info("Telegram alerts not configured; skipped")
        return False
    try:
        r = httpx.post(f"https://api.telegram.org/bot{s.telegram_bot_token}/sendMessage",
                       json={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}, timeout=15)
        return r.status_code == 200 and r.json().get("ok", False)
    except httpx.HTTPError as exc:
        log.warning("Telegram alert failed: %s", exc)
        return False


def send_whatsapp(text: str, recipients: list[str]) -> bool:
    """WhatsApp Business Platform needs approved templates and opted-in recipients (CON-09).
    Left as an integration point until the account is approved."""
    log.info("WhatsApp channel not enabled; skipped")
    return False
