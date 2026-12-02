# Codenixia AI-Powered Business Automation Assistant

An end-to-end AI counselor and automated lead management platform built for **Codenixia**. It combines a Retrieval-Augmented Generation (RAG) assistant, multi-channel lead capture, asynchronous AI lead qualification and follow-up drafting, relational audit logging, and a passcode-protected operations dashboard.

## What It Solves

Prospective learners and businesses exploring technical programs or enterprise services often wait hours for manual responses, while admissions and sales teams spend repetitive effort qualifying inquiries and drafting initial replies. This project automates the full funnel from first question to triaged lead:

1. **Grounded AI Counseling** — Answers questions about Codenixia programs, pricing, timelines, and Pune office contacts using Google Gemini (`gemini-3.5-flash-lite`) grounded via TF-IDF cosine-similarity retrieval over `data/knowledge_base.json`.
2. **Seamless Lead Capture** — Collects inquiries through both a structured consultation/application form and an inline quick-apply prompt triggered inside the AI chat when a visitor expresses enrollment intent.
3. **Automated Triage & Email Drafting** — Runs an asynchronous FastAPI background pipeline on every new lead to assign priority (`HIGH` / `MEDIUM` / `LOW`), generate a personalized follow-up email draft, dispatch via SMTP or log to the database outbox, and optionally trigger an external webhook.
4. **Relational Storage & Export** — Persists `leads`, `chat_messages`, `automation_logs`, and `email_outbox` in SQLite (`data/assistant.db`) with CSV export support.
5. **Passcode-Gated Admin Console** — Exposes an operations view at `/admin` (authenticated via `ADMIN_PASSCODE`) for inspecting KPIs, reviewing AI-drafted emails, re-running automation pipelines, updating lead statuses, and auditing logs.

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn
- **AI & Retrieval:** Google Gemini REST API (`httpx`), Pure-Python TF-IDF RAG
- **Database:** SQLite (`sqlite3`)
- **Frontend:** HTML, CSS, JavaScript
- **Deployment:** Docker (`Dockerfile`), Render (`render.yaml`)

## Project Structure

```text
codenixia-project/
├── app/
│   ├── main.py           # FastAPI application, public/admin routes, auth middleware
│   ├── config.py         # Environment configuration loader
│   ├── database.py       # SQLite schema initialization & CRUD helpers
│   ├── rag.py            # TF-IDF retriever over the knowledge base
│   ├── llm.py            # Gemini chat & structured lead-qualification integration
│   └── automation.py     # Background triage, email dispatch & webhook workflow
├── data/
│   └── knowledge_base.json
├── docs/
│   ├── architecture.md
│   └── INTERVIEW_AND_DEMO_GUIDE.md
├── static/
│   ├── index.html        # Multi-view public portal & AI counselor UI
│   └── admin.html        # Passcode-protected admin operations dashboard
├── tests/
│   └── smoke_test.py
├── Dockerfile
├── render.yaml
├── requirements.txt
└── .env.example
```

## Setup & Configuration

1. **Create a virtual environment and install dependencies:**
   ```bash
   python -m venv venv
   source venv/bin/activate        # macOS / Linux
   .\venv\Scripts\Activate.ps1     # Windows PowerShell
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**
   Copy `.env.example` to `.env` and set your credentials (`GEMINI_API_KEY`, `ADMIN_PASSCODE`, and optional SMTP or webhook settings).

3. **Run the application:**
   ```bash
   uvicorn app.main:app --reload
   ```

## Architecture

See [docs/architecture.md](docs/architecture.md) for the system architecture diagram and component flow.
