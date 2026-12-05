"""Optional SMTP delivery. Only called when a person clicks Send AND SMTP_HOST is configured."""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from .. import config


class EmailError(Exception):
    pass


def configured() -> bool:
    return bool(config.SMTP_HOST and config.SMTP_FROM)


def send_email(to: str, subject: str, body: str) -> None:
    if not configured():
        raise EmailError("Email sending is not configured (SMTP_HOST / SMTP_FROM are not set)")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = config.SMTP_FROM, to, subject.replace("\n", " ")
    msg.set_content(body)
    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20) as smtp:
            if config.SMTP_STARTTLS:
                smtp.starttls(context=ssl.create_default_context())
            if config.SMTP_USERNAME:
                smtp.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        raise EmailError(f"The mail server rejected or could not deliver the message ({type(e).__name__})") from e
