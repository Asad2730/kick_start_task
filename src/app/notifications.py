"""Email (SMTP) and Microsoft Teams webhook notifications."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Optional

import requests

from .config import cfg

logger = logging.getLogger(__name__)


def notify(subject: str, body: str, to_email: Optional[str] = None) -> None:
    """Send Teams webhook (if configured) and/or SMTP email."""
    if cfg.teams_webhook:
        try:
            # Office 365 / Teams Incoming Webhook commonly expects a top-level "text" field.
            text_payload = f"**{subject}**\n\n{body}"
            requests.post(cfg.teams_webhook, json={"text": text_payload}, timeout=15)
        except Exception as e:
            logger.warning("Teams webhook failed: %s", e)

    if not (cfg.smtp_host and cfg.smtp_user):
        return

    recipient = to_email or cfg.smtp_to
    if not recipient:
        logger.info("SMTP configured but no recipient (set SMTP_TO); skipping email")
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.smtp_user
    msg["To"] = recipient
    msg.set_content(body)

    try:
        context = ssl.create_default_context()
        if cfg.smtp_port == 465:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, context=context) as server:
                server.login(cfg.smtp_user, cfg.smtp_pass)
                server.send_message(msg)
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port) as server:
                server.starttls(context=context)
                server.login(cfg.smtp_user, cfg.smtp_pass)
                server.send_message(msg)
    except Exception as e:
        logger.warning("SMTP send failed: %s", e)
