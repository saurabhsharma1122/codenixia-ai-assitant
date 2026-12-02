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


def _send_smtp_email(to_email: str, subject: str, body: str) -> tuple[bool, str]:
    """Send an email via SMTP if credentials are configured."""
    if not (settings.SMTP_USER and settings.SMTP_PASSWORD):
        return False, "SMTP credentials not configured; recorded in Email Outbox log."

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
        return True, f"Live email sent via {settings.SMTP_HOST} to {to_email}"
    except Exception as exc:
        return False, f"SMTP send failed ({type(exc).__name__}); preserved in Email Outbox log."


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

    sent_live, email_note = _send_smtp_email(
        to_email=lead["email"],
        subject=ai_result["email_subject"],
        body=ai_result["email_body"],
    )
    save_outbox_email(
        lead_id=lead_id,
        recipient_email=lead["email"],
        subject=ai_result["email_subject"],
        body=ai_result["email_body"],
        delivery_mode="SMTP_LIVE" if sent_live else "OUTBOX_LOG",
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
