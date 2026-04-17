from typing import Optional
from fastapi import BackgroundTasks
from app.config import settings
import smtplib
from email.message import EmailMessage


def send_email_background(background_tasks: BackgroundTasks, to: str, subject: str, body: str):
    """Schedule sending an email in background. Falls back to logging when SMTP not configured."""
    if not settings.SMTP_HOST or not settings.EMAIL_FROM:
        # SMTP not configured; log instead
        print(f"EMAIL (not sent) to={to} subject={subject}\n{body}")
        return

    background_tasks.add_task(_send_email, to, subject, body)


def _send_email(to: str, subject: str, body: str):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.EMAIL_FROM
    msg["To"] = to
    msg.set_content(body)

    try:
        if settings.SMTP_USER and settings.SMTP_PASS:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASS)
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)

        server.send_message(msg)
        server.quit()
    except Exception as exc:
        # avoid failing the request flow; print for now
        print(f"Failed to send email to {to}: {exc}")
