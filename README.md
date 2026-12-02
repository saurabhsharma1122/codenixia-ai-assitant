# Codenixia AI-Powered Business Automation Assistant

Built for the **Codenixia Round-1 Practical Assessment (AI / LLM / Automation Internship Program)**. Designed as a production-style Codenixia portal (`Code to Cosmic Intelligence`) with a RAG-grounded AI Counselor, consultation/enrollment form, SQLite database, background automation pipeline, and passcode-protected Admin Portal.

## Mandatory Modules Implemented

| Module | Implementation |
|---|---|
| **AI Assistant / Chatbot** | Google Gemini (`gemini-3.5-flash-lite`) + pure-Python TF-IDF RAG over `data/knowledge_base.json` (real Codenixia courses, pricing, Pune contacts) |
| **Lead Capture System** | Public website application/callback form + Inline Quick Apply form inside the chatbot (`POST /api/leads`) |
| **Data Storage** | SQLite (`data/assistant.db`) storing `leads`, `chat_messages`, `automation_logs`, and `email_outbox` + CSV export |
| **Automation Workflow** | FastAPI `BackgroundTasks` pipeline: AI lead priority & email draft -> SMTP / Outbox dispatch -> optional Webhook + audit logs |
| **Dashboard / Admin View** | Dedicated `/admin` portal protected by `ADMIN_PASSCODE` (401 without passcode) showing KPIs, leads table, email modal, automation logs, chat activity, CSV export |
| **Deployment** | Ready for Render (`render.yaml`) and Docker (`Dockerfile`) |

## Quick Setup

```bash
python -m venv venv
.\venv\Scripts\Activate.ps1   # Windows PowerShell
pip install -r requirements.txt
cp .env.example .env           # Add GEMINI_API_KEY and ADMIN_PASSCODE
uvicorn app.main:app --reload
```

- **Public Portal:** `http://127.0.0.1:8000`
- **Admin Portal:** `http://127.0.0.1:8000/admin` (Demo Passcode: `codenixia2026` or set `ADMIN_PASSCODE` in `.env`)
- **API Docs:** `http://127.0.0.1:8000/docs`

See [docs/architecture.md](docs/architecture.md) for the complete system architecture diagram.
