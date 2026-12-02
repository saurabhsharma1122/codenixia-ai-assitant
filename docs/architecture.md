# Project Architecture & Data Flow

```mermaid
flowchart TB
    User["User / Student / Client\n(Enterprise Web UI: Chat, Lead Form, Admin Console)"]

    subgraph FastAPI["FastAPI Backend (app/main.py)"]
        API_Chat["POST /api/chat"]
        API_Lead["POST /api/leads"]
        API_Dash["GET /api/dashboard & /api/leads/export"]
    end

    subgraph AI_RAG["AI & Retrieval Layer"]
        KB[("data/knowledge_base.json\n(Codenixia Catalog, Fees & Pune Contacts)")]
        RAG["TF-IDF Retriever\n(app/rag.py)"]
        Gemini["Google Gemini API\n(app/llm.py - gemini-3.5-flash-lite)"]
    end

    subgraph Automation["Background Automation Pipeline (app/automation.py)"]
        Step1["1. AI Lead Scoring & Draft\n(HOT / WARM / COLD + Email Draft)"]
        Step2["2. Email Notification\n(Live SMTP + Email Outbox)"]
        Step3["3. Webhook Alert\n(Optional Discord / Slack / n8n)"]
    end

    DB[("SQLite Database\n(data/assistant.db)\nleads | chat_messages | automation_logs | email_outbox")]

    User -->|"1. Ask Question"| API_Chat
    API_Chat --> RAG
    KB --> RAG
    RAG -->|"Top-3 Grounded Chunks"| Gemini
    Gemini -->|"Grounded Answer"| API_Chat
    API_Chat -->|"Save Turn"| DB
    API_Chat -->|"Reply + RAG Sources"| User

    User -->|"2. Submit Lead Form"| API_Lead
    API_Lead -->|"Insert Lead"| DB
    API_Lead -->|"BackgroundTasks"| Step1
    Step1 --> Gemini
    Step1 -->|"Update Priority & Summary"| DB
    Step1 --> Step2
    Step2 -->|"Save Outbox & Log"| DB
    Step2 --> Step3
    Step3 -->|"Log Result"| DB

    User -->|"3. Open Admin Dashboard"| API_Dash
    DB --> API_Dash
    API_Dash -->|"KPIs, Leads, Logs, CSV"| User
```
