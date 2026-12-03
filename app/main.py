"""FastAPI application exposing public Chat/Lead endpoints and passcode-protected Admin APIs."""

import csv
import hmac
import io
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.automation import run_lead_automation
from app.config import BASE_DIR, settings
from app.database import (
    create_lead,
    get_all_leads,
    get_automation_logs,
    get_chat_history,
    get_dashboard_stats,
    get_email_outbox,
    get_lead_by_id,
    get_recent_chat_activity,
    init_db,
    save_chat_message,
    update_lead_status as db_update_lead_status,
)
from app.llm import generate_chat_response
from app.rag import retrieve_context


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ensure SQLite tables exist before serving any request."""
    init_db()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

STATIC_DIR = BASE_DIR / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------- Schemas ----------

class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=3, max_length=80)
    message: str = Field(..., min_length=1, max_length=1500)


class LeadCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=5, max_length=120)
    phone: str = Field(default="", max_length=30)
    organization: str = Field(default="", max_length=120)
    interest: str = Field(..., min_length=2, max_length=120)
    message: str = Field(..., min_length=1, max_length=2000)
    source: str = Field(default="website_form", max_length=40)


class LeadStatusUpdate(BaseModel):
    status: Literal["NEW", "AUTO_REPLIED", "CONTACTED", "CONVERTED"]


class AdminLoginRequest(BaseModel):
    passcode: str = Field(..., min_length=1, max_length=100)


# ---------- Admin Auth Dependency ----------

def verify_admin(
    x_admin_passcode: str | None = Header(default=None, alias="X-Admin-Passcode"),
    passcode: str | None = Query(default=None),
) -> None:
    """Protect admin endpoints with a constant-time passcode check."""
    candidate = (x_admin_passcode or passcode or "").strip()
    if not candidate or not hmac.compare_digest(candidate, settings.ADMIN_PASSCODE):
        raise HTTPException(status_code=401, detail="Invalid or missing admin passcode.")


# ---------- Public Pages & Endpoints ----------

@app.get("/", include_in_schema=False)
def serve_public_site():
    """Serve the public Codenixia AI Business & Admissions Portal."""
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/admin", include_in_schema=False)
def serve_admin_portal():
    """Serve the separate Admin Console page (protected by login gate)."""
    return FileResponse(STATIC_DIR / "admin.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health_check():
    """Report server readiness and active integrations."""
    gemini_ready = bool(
        settings.GEMINI_API_KEY and settings.GEMINI_API_KEY != "your_gemini_api_key_here"
    )
    smtp_ready = bool(settings.SMTP_USER and settings.SMTP_PASSWORD)
    email_ready = bool(
        (settings.BREVO_API_KEY and settings.BREVO_SENDER_EMAIL)
        or settings.GMAIL_SCRIPT_URL
        or settings.RESEND_API_KEY
        or smtp_ready
    )
    return {
        "status": "ok",
        "app_name": settings.APP_NAME,
        "database_backend": "postgresql" if settings.DATABASE_URL else "sqlite",
        "gemini_configured": gemini_ready,
        "gemini_model": settings.GEMINI_MODEL,
        "email_configured": email_ready,
        "smtp_configured": smtp_ready,
        "webhook_configured": bool(settings.WEBHOOK_URL),
    }


@app.post("/api/chat")
def chat_endpoint(payload: ChatRequest):
    """Handle an AI assistant chat message using RAG + Google Gemini."""
    user_msg = payload.message.strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    history = get_chat_history(payload.session_id, limit=8)
    retrieved_docs = retrieve_context(user_msg, top_k=3)

    ai_result = generate_chat_response(
        user_message=user_msg,
        history=history,
        retrieved_docs=retrieved_docs,
    )

    save_chat_message(session_id=payload.session_id, role="user", content=user_msg)
    save_chat_message(
        session_id=payload.session_id,
        role="assistant",
        content=ai_result["reply"],
        matched_topics=", ".join(ai_result["matched_topics"]),
    )
    return ai_result


@app.get("/api/chat/{session_id}")
def get_session_chat(session_id: str):
    """Fetch stored conversation messages for a session."""
    return {"session_id": session_id, "messages": get_chat_history(session_id, limit=30)}


@app.post("/api/leads", status_code=201)
def submit_lead(payload: LeadCreateRequest, background_tasks: BackgroundTasks):
    """Save a new inquiry in SQLite and trigger the background automation pipeline."""
    if "@" not in payload.email or "." not in payload.email:
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")

    lead_id = create_lead(
        name=payload.name.strip(),
        email=payload.email.strip(),
        phone=payload.phone.strip(),
        organization=payload.organization.strip(),
        interest=payload.interest.strip(),
        message=payload.message.strip(),
        source=payload.source.strip(),
    )

    background_tasks.add_task(run_lead_automation, lead_id)

    return {
        "lead_id": lead_id,
        "status": "AUTOMATION_QUEUED",
        "message": "Your request has been received! Check your email/outbox shortly.",
    }


# ---------- Protected Admin Endpoints ----------

@app.post("/api/admin/login")
def admin_login(payload: AdminLoginRequest):
    """Verify the admin passcode before unlocking the dashboard UI."""
    if not hmac.compare_digest(payload.passcode.strip(), settings.ADMIN_PASSCODE):
        raise HTTPException(status_code=401, detail="Incorrect admin passcode.")
    return {"authenticated": True}


@app.get("/api/dashboard", dependencies=[Depends(verify_admin)])
def dashboard_data():
    """Return KPI metrics, captured leads, automation logs, outbox emails, and chat activity."""
    return {
        "stats": get_dashboard_stats(),
        "leads": get_all_leads(limit=100),
        "automation_logs": get_automation_logs(limit=100),
        "email_outbox": get_email_outbox(limit=50),
        "chat_activity": get_recent_chat_activity(limit=25),
    }


@app.post("/api/leads/{lead_id}/run-automation", dependencies=[Depends(verify_admin)])
def trigger_lead_automation(lead_id: int):
    """Manually re-run the automation workflow for an existing lead."""
    lead = get_lead_by_id(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    run_lead_automation(lead_id)
    return {"lead_id": lead_id, "status": "COMPLETED", "lead": get_lead_by_id(lead_id)}


@app.patch("/api/leads/{lead_id}/status", dependencies=[Depends(verify_admin)])
def update_lead_status(lead_id: int, payload: LeadStatusUpdate):
    """Update a lead's CRM status from the Admin Console."""
    lead = get_lead_by_id(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    db_update_lead_status(lead_id, payload.status)
    return {"lead_id": lead_id, "status": payload.status}


@app.get("/api/leads/export", dependencies=[Depends(verify_admin)])
def export_leads_csv():
    """Export all captured leads as a downloadable CSV file."""
    leads = get_all_leads(limit=1000)
    output = io.StringIO()
    fieldnames = [
        "id", "name", "email", "phone", "organization", "interest",
        "message", "source", "ai_priority", "ai_intent", "ai_summary",
        "status", "created_at",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in leads:
        writer.writerow(row)

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=codenixia_leads.csv"},
    )
