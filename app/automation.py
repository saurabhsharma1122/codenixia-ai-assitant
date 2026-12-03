"""Automated multi-step workflow triggered when a lead is captured."""

import smtplib
from email.message import EmailMessage
from typing import Any

import httpx

from app.config import settings
from app.database import (
    get_lead_by_id,
    log_automation_step,
    save_outbox_email,
    update_lead_ai_fields,
)
from app.llm import qualify_lead_and_draft_email

WORKFLOW_NAME = "lead_onboarding_pipeline"


def _send_brevo_email(
    lead: dict[str, Any], subject: str, body: str
) -> tuple[str, str]:
    """Send email via Brevo HTTPS API (works on Render Free tier)."""
    payload: dict[str, Any] = {
        "sender": {
            "name": settings.BREVO_SENDER_NAME,
            "email": settings.BREVO_SENDER_EMAIL,
        },
        "to": [{"email": lead["email"], "name": lead["name"]}],
        "subject": subject,
        "textContent": body,
    }
    if settings.NOTIFY_TO_EMAIL and settings.NOTIFY_TO_EMAIL != lead["email"]:
        payload["bcc"] = [{"email": settings.NOTIFY_TO_EMAIL}]

    try:
        resp = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": settings.BREVO_API_KEY,
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=10.0,
        )
        resp.raise_for_status()
        return "BREVO_LIVE", f"Live email sent via Brevo HTTPS API to {lead['email']}."
    except Exception as exc:
        return "OUTBOX_LOG", f"Brevo API error ({type(exc).__name__}); preserved in Email Outbox log."


def _send_resend_email(
    lead: dict[str, Any], ai_result: dict[str, str]
) -> tuple[str, str]:
    """Send email via Resend HTTPS API (works on Render Free tier)."""
    using_sandbox_sender = "onboarding@resend.dev" in settings.RESEND_FROM_EMAIL.lower()
    if using_sandbox_sender and settings.NOTIFY_TO_EMAIL:
        # Resend's free onboarding@resend.dev sender delivers only to the verified owner inbox.
        recipients = [settings.NOTIFY_TO_EMAIL]
        bcc_list: list[str] = []
        subject = f"[{ai_result['priority']} Lead] {lead['name']} — {ai_result['email_subject']}"
        body = (
            f"New Lead Captured (#{lead['id']}):\n"
            f"Name: {lead['name']}\n"
            f"Email: {lead['email']}\n"
            f"Interest: {lead['interest']}\n"
            f"Priority: {ai_result['priority']} ({ai_result['intent']})\n\n"
            f"AI-Drafted Reply:\n{ai_result['email_body']}"
        )
    else:
        recipients = [lead["email"]]
        bcc_list = (
            [settings.NOTIFY_TO_EMAIL]
            if settings.NOTIFY_TO_EMAIL and settings.NOTIFY_TO_EMAIL != lead["email"]
            else []
        )
        subject = ai_result["email_subject"]
        body = ai_result["email_body"]

    payload: dict[str, Any] = {
        "from": settings.RESEND_FROM_EMAIL,
        "to": recipients,
        "subject": subject,
        "text": body,
    }
    if bcc_list:
        payload["bcc"] = bcc_list

    try:
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=10.0,
        )
        resp.raise_for_status()
        mode = "RESEND_ADMIN_ONLY" if (using_sandbox_sender and settings.NOTIFY_TO_EMAIL) else "RESEND_LIVE"
        return mode, f"Live email sent via Resend HTTPS API to {', '.join(recipients)}."
    except Exception as exc:
        return "OUTBOX_LOG", f"Resend API error ({type(exc).__name__}); preserved in Email Outbox log."


def _send_gmail_script(
    lead: dict[str, Any], subject: str, body: str
) -> tuple[str, str]:
    """Send personalized email to user via Google Apps Script Gmail Web App over HTTPS."""
    payload: dict[str, Any] = {
        "to": lead["email"],
        "subject": subject,
        "body": body,
    }
    if settings.NOTIFY_TO_EMAIL and settings.NOTIFY_TO_EMAIL != lead["email"]:
        payload["bcc"] = settings.NOTIFY_TO_EMAIL

    try:
        resp = httpx.post(
            settings.GMAIL_SCRIPT_URL,
            json=payload,
            follow_redirects=True,
            timeout=15.0,
        )
        resp.raise_for_status()
        return "GMAIL_LIVE", f"Personalized email sent via Gmail Web App to {lead['email']}."
    except Exception as exc:
        return "OUTBOX_LOG", f"Gmail Script error ({type(exc).__name__}); preserved in Email Outbox log."


def _send_smtp_email(to_email: str, subject: str, body: str) -> tuple[str, str]:
    """Send an email via SMTP if credentials are configured."""
    msg = EmailMessage()
    msg["From"] = settings.SMTP_USER
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    if settings.NOTIFY_TO_EMAIL and settings.NOTIFY_TO_EMAIL != to_email:
        msg["Bcc"] = settings.NOTIFY_TO_EMAIL

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return "SMTP_LIVE", f"Live email sent via {settings.SMTP_HOST} to {to_email}"
    except Exception as exc:
        return "OUTBOX_LOG", f"SMTP send failed ({type(exc).__name__}); preserved in Email Outbox log."


def _dispatch_email(
    lead: dict[str, Any], ai_result: dict[str, str]
) -> tuple[str, str]:
    """Dispatch email via Brevo, Google Apps Script, Resend, SMTP, or Outbox fallback."""
    if settings.BREVO_API_KEY and settings.BREVO_SENDER_EMAIL:
        return _send_brevo_email(lead, ai_result["email_subject"], ai_result["email_body"])
    if settings.GMAIL_SCRIPT_URL:
        return _send_gmail_script(lead, ai_result["email_subject"], ai_result["email_body"])
    if settings.RESEND_API_KEY:
        return _send_resend_email(lead, ai_result)
    if settings.SMTP_USER and settings.SMTP_PASSWORD:
        return _send_smtp_email(lead["email"], ai_result["email_subject"], ai_result["email_body"])
    return "OUTBOX_LOG", "Email provider credentials not configured; recorded in Email Outbox log."


def _send_webhook(lead: dict[str, Any], ai_result: dict[str, str]) -> tuple[str, str]:
    """Dispatch an optional webhook notification (Discord / Slack / n8n)."""
    if not settings.WEBHOOK_URL:
        return "SKIPPED", "Optional WEBHOOK_URL not configured."

    payload = {
        "content": (
            f"New **{ai_result['priority']}** Lead: **{lead['name']}** ({lead['email']})\n"
            f"Interest: {lead['interest']}\n"
            f"AI Summary: {ai_result['summary']}"
        ),
        "lead_id": lead["id"],
        "priority": ai_result["priority"],
        "intent": ai_result["intent"],
        "email": lead["email"],
    }
    try:
        resp = httpx.post(settings.WEBHOOK_URL, json=payload, timeout=8.0)
        resp.raise_for_status()
        return "SUCCESS", f"Webhook delivered (HTTP {resp.status_code})."
    except Exception as exc:
        return "FAILED", f"Webhook error: {type(exc).__name__}"


def run_lead_automation(lead_id: int) -> None:
    """Execute the 3-step lead automation pipeline for a newly captured lead."""
    lead = get_lead_by_id(lead_id)
    if not lead:
        return

    try:
        ai_result = qualify_lead_and_draft_email(lead)
        update_lead_ai_fields(
            lead_id=lead_id,
            ai_priority=ai_result["priority"],
            ai_intent=ai_result["intent"],
            ai_summary=ai_result["summary"],
            ai_draft_reply=ai_result["email_body"],
            status="AUTO_REPLIED",
        )
        log_automation_step(
            lead_id=lead_id,
            workflow_name=WORKFLOW_NAME,
            step_name="1_ai_qualification",
            status="SUCCESS",
            details=(
                f"Priority={ai_result['priority']}, Intent={ai_result['intent']}, "
                f"Engine={ai_result['ai_mode']}"
            ),
        )
    except Exception as exc:
        log_automation_step(
            lead_id=lead_id,
            workflow_name=WORKFLOW_NAME,
            step_name="1_ai_qualification",
            status="FAILED",
            details=f"Qualification failed: {exc}",
        )
        return

    delivery_mode, email_note = _dispatch_email(lead, ai_result)
    save_outbox_email(
        lead_id=lead_id,
        recipient_email=lead["email"],
        subject=ai_result["email_subject"],
        body=ai_result["email_body"],
        delivery_mode=delivery_mode,
    )
    log_automation_step(
        lead_id=lead_id,
        workflow_name=WORKFLOW_NAME,
        step_name="2_email_dispatch",
        status="SUCCESS",
        details=email_note,
    )

    wh_status, wh_details = _send_webhook(lead, ai_result)
    log_automation_step(
        lead_id=lead_id,
        workflow_name=WORKFLOW_NAME,
        step_name="3_webhook_alert",
        status=wh_status,
        details=wh_details,
    )
