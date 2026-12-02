# Interview Prep & 5–7 Minute Demo Video Script

## 1. 60-Second Elevator Pitch
> "I built the **Codenixia AI Business Automation Assistant** using FastAPI, SQLite, pure-Python TF-IDF RAG, and Google Gemini (`gemini-3.5-flash-lite`). Public visitors get a Codenixia-branded portal where they can explore programs, chat with an AI Counselor grounded in real `codenixia.com` data, and submit applications either via an inline chat form or the main request form. Every submission triggers an asynchronous `BackgroundTasks` workflow that scores the lead (`HOT`/`WARM`/`COLD`), drafts a personalized follow-up email, dispatches notifications, and logs every step into SQLite—visible to staff inside a passcode-protected `/admin` portal."

---

## 2. Top 6 Interview Questions & Clear Answers

1. **Why did you use TF-IDF instead of a heavy vector database / PyTorch embeddings?**
   - Our knowledge base (`data/knowledge_base.json`) contains structured, high-signal company and course facts. Pure-Python TF-IDF cosine similarity with keyword boosting retrieves the top-3 chunks in `< 1 ms`, requires zero extra RAM (preventing out-of-memory crashes on free cloud containers), and prevents Gemini from hallucinating fees or addresses.

2. **How does the Automation Workflow run without slowing down the user?**
   - In `app/main.py`, `POST /api/leads` inserts the lead into SQLite immediately, returns `201 Created`, and schedules `run_lead_automation(lead_id)` in FastAPI `BackgroundTasks`. That decouples slow LLM and SMTP network calls from the user's HTTP response.

3. **How does the AI qualify leads reliably?**
   - `qualify_lead_and_draft_email()` in `app/llm.py` calls Gemini with `responseMimeType: "application/json"`, forcing structured JSON (`priority`, `intent`, `summary`, `email_subject`, `email_body`). If the API is ever unreachable, it degrades gracefully to rule-based scoring rather than crashing.

4. **Why is the Admin Dashboard on `/admin` instead of a tab on the public homepage?**
   - Exposing customer names, emails, and phone numbers on a public home page violates privacy. Placing it at `/admin` and gating `/api/dashboard`, `PATCH /api/leads/{id}/status`, and `/api/leads/export` with `X-Admin-Passcode` (`hmac.compare_digest` in `verify_admin`) protects lead data while keeping evaluator access effortless.

5. **Where is data stored, and why SQLite?**
   - In `data/assistant.db` with 4 relational tables: `leads`, `chat_messages`, `automation_logs`, and `email_outbox`. SQLite is zero-config, transactional, built into Python, and supports one-click CSV export (`/api/leads/export`).

6. **How did you keep secrets safe?**
   - `GEMINI_API_KEY` and `ADMIN_PASSCODE` live in `.env` locally (blocked by `.gitignore`) and in cloud environment secrets on deployment—never hardcoded in source files.

---

## 3. 5–7 Minute Demo Video Flow (Record Screen + Mic)

1. **0:00 – 0:45 | Introduction & Architecture (`docs/architecture.md`)**
   - Show the system overview and explain the 4 layers: Public UI -> FastAPI -> RAG + Gemini + Background Automation -> SQLite.
2. **0:45 – 2:15 | Live AI Counselor (`/` Public Site)**
   - Show the Codenixia portal (`Code to Cosmic Intelligence`).
   - Click a program card (*Master in DevOps* or *45-Day Free Track*) and ask a real question—highlight the **Sources:** RAG tag beneath Gemini's answer.
   - Click **Quick Apply in Chat** to demonstrate inline conversational form capture.
3. **2:15 – 3:45 | Lead Form & Background Automation (`/` -> `/admin`)**
   - Submit an inquiry in **Request Program Brochure / Callback**.
   - Open **`/admin`**, show that it's protected by a passcode gate, unlock with `codenixia2026`, and show the new lead with its AI-assigned `HOT`/`WARM` badge, AI summary, and drafted email modal.
4. **3:45 – 5:15 | Database, Audit Logs & CSV Export (`/admin`)**
   - Walk through **Automation Execution Logs** (`1_ai_qualification`, `2_email_dispatch`, `3_webhook_alert`), **Automated Email Outbox**, **Recent Chatbot Activity**, and click **Export CSV**.
5. **5:15 – 6:15 | Code Walkthrough & Deployment**
   - Briefly show `app/rag.py`, `app/llm.py`, `app/automation.py`, `Dockerfile`, and your live hosted URL + GitHub repo.
