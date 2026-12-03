"""Dual SQLite / PostgreSQL persistence layer for leads, chat history, automation logs, and outbox."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from app.config import settings

_pg_initialized = False


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _is_postgres() -> bool:
    """Return True when DATABASE_URL is configured for PostgreSQL."""
    return bool(settings.DATABASE_URL)


def _q(sql: str) -> str:
    """Adapt SQLite ? placeholders to PostgreSQL %s when running on Postgres."""
    return sql.replace("?", "%s") if _is_postgres() else sql


def _execute(conn: Any, sql: str, params: tuple[Any, ...] = ()) -> Any:
    """Execute a parameterized query against the active database backend."""
    return conn.execute(_q(sql), params)


def _insert_and_get_id(conn: Any, sql: str, params: tuple[Any, ...]) -> int:
    """Insert a row and return its generated primary key ID on both SQLite and Postgres."""
    if _is_postgres():
        row = _execute(conn, f"{sql.rstrip()} RETURNING id", params).fetchone()
        return int(row["id"])
    cursor = _execute(conn, sql, params)
    return int(cursor.lastrowid)


def _ensure_tables(conn: Any) -> None:
    """Create all required tables if they do not yet exist."""
    id_col = "SERIAL PRIMARY KEY" if _is_postgres() else "INTEGER PRIMARY KEY AUTOINCREMENT"
    statements = [
        f"""
        CREATE TABLE IF NOT EXISTS leads (
            id {id_col},
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT DEFAULT '',
            organization TEXT DEFAULT '',
            interest TEXT NOT NULL,
            message TEXT NOT NULL,
            source TEXT DEFAULT 'lead_form',
            ai_priority TEXT DEFAULT 'PENDING',
            ai_intent TEXT DEFAULT 'PENDING',
            ai_summary TEXT DEFAULT '',
            ai_draft_reply TEXT DEFAULT '',
            status TEXT DEFAULT 'NEW',
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id {id_col},
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            matched_topics TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS automation_logs (
            id {id_col},
            lead_id INTEGER,
            workflow_name TEXT NOT NULL,
            step_name TEXT NOT NULL,
            status TEXT NOT NULL,
            details TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (lead_id) REFERENCES leads (id)
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS email_outbox (
            id {id_col},
            lead_id INTEGER,
            recipient_email TEXT NOT NULL,
            subject TEXT NOT NULL,
            body TEXT NOT NULL,
            delivery_mode TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (lead_id) REFERENCES leads (id)
        )
        """,
    ]
    for stmt in statements:
        conn.execute(stmt)
    conn.commit()


@contextmanager
def get_connection() -> Iterator[Any]:
    """Yield a database connection (PostgreSQL if DATABASE_URL is set, else SQLite)."""
    global _pg_initialized

    if _is_postgres():
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(settings.DATABASE_URL, row_factory=dict_row)
        if not _pg_initialized:
            _ensure_tables(conn)
            _pg_initialized = True
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return

    settings.DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    db_missing = not settings.DATABASE_PATH.exists() or settings.DATABASE_PATH.stat().st_size == 0
    conn = sqlite3.connect(str(settings.DATABASE_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if db_missing:
        _ensure_tables(conn)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create database tables on startup and seed one initial demo lead if empty."""
    global _pg_initialized
    with get_connection() as conn:
        _ensure_tables(conn)
        if _is_postgres():
            _pg_initialized = True

        count = int(_execute(conn, "SELECT COUNT(*) AS cnt FROM leads").fetchone()["cnt"])
        if count == 0:
            now = utc_now_iso()
            sample_lead_id = _insert_and_get_id(
                conn,
                """
                INSERT INTO leads (
                    name, email, phone, organization, interest, message, source,
                    ai_priority, ai_intent, ai_summary, ai_draft_reply, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "Aarav Mehta",
                    "aarav.mehta@example.com",
                    "+91-9876543210",
                    "Pune Institute of Computer Technology",
                    "AI / LLM / Automation Internship",
                    "I want to join the upcoming AI/LLM cohort and need syllabus + fee details.",
                    "lead_form",
                    "HOT",
                    "Program Enrollment",
                    "Student actively seeking AI/LLM internship syllabus and batch details.",
                    "Hi Aarav,\n\nThank you for contacting Codenixia! Our AI / LLM / Automation Internship covers Python FastAPI backends, RAG pipelines, workflow automation, and cloud deployment. Our team will share the full syllabus and batch schedule with you shortly.\n\nBest regards,\nCodenixia Team | Pune",
                    "AUTO_REPLIED",
                    now,
                ),
            )
            _execute(
                conn,
                """
                INSERT INTO automation_logs (lead_id, workflow_name, step_name, status, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    sample_lead_id,
                    "lead_onboarding_pipeline",
                    "1_ai_qualification",
                    "SUCCESS",
                    "Classified priority=HOT, intent=Program Enrollment",
                    now,
                ),
            )
            _execute(
                conn,
                """
                INSERT INTO automation_logs (lead_id, workflow_name, step_name, status, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    sample_lead_id,
                    "lead_onboarding_pipeline",
                    "2_email_dispatch",
                    "SUCCESS",
                    "Personalized follow-up logged to outbox (demo seed)",
                    now,
                ),
            )
            _execute(
                conn,
                """
                INSERT INTO email_outbox (lead_id, recipient_email, subject, body, delivery_mode, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    sample_lead_id,
                    "aarav.mehta@example.com",
                    "Welcome to Codenixia — AI / LLM Internship Details",
                    "Hi Aarav,\n\nThank you for contacting Codenixia! Our AI / LLM / Automation Internship covers Python FastAPI backends, RAG pipelines, workflow automation, and cloud deployment.\n\nBest regards,\nCodenixia Team | Pune",
                    "OUTBOX_LOG",
                    now,
                ),
            )


def create_lead(
    name: str,
    email: str,
    phone: str,
    organization: str,
    interest: str,
    message: str,
    source: str = "lead_form",
) -> int:
    """Insert a new lead and return its generated row ID."""
    with get_connection() as conn:
        return _insert_and_get_id(
            conn,
            """
            INSERT INTO leads (name, email, phone, organization, interest, message, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, email, phone, organization, interest, message, source, utc_now_iso()),
        )


def update_lead_ai_fields(
    lead_id: int,
    ai_priority: str,
    ai_intent: str,
    ai_summary: str,
    ai_draft_reply: str,
    status: str,
) -> None:
    """Update AI qualification results and workflow status on a lead."""
    with get_connection() as conn:
        _execute(
            conn,
            """
            UPDATE leads
            SET ai_priority = ?, ai_intent = ?, ai_summary = ?, ai_draft_reply = ?, status = ?
            WHERE id = ?
            """,
            (ai_priority, ai_intent, ai_summary, ai_draft_reply, status, lead_id),
        )


def update_lead_status(lead_id: int, status: str) -> None:
    """Update a lead's CRM status."""
    with get_connection() as conn:
        _execute(conn, "UPDATE leads SET status = ? WHERE id = ?", (status, lead_id))


def get_lead_by_id(lead_id: int) -> dict[str, Any] | None:
    """Fetch a single lead record by ID."""
    with get_connection() as conn:
        row = _execute(conn, "SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return dict(row) if row else None


def get_all_leads(limit: int = 100) -> list[dict[str, Any]]:
    """Return newest leads first."""
    with get_connection() as conn:
        rows = _execute(
            conn, "SELECT * FROM leads ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def save_chat_message(
    session_id: str, role: str, content: str, matched_topics: str = ""
) -> None:
    """Persist a user or assistant chat turn."""
    with get_connection() as conn:
        _execute(
            conn,
            """
            INSERT INTO chat_messages (session_id, role, content, matched_topics, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, role, content, matched_topics, utc_now_iso()),
        )


def get_chat_history(session_id: str, limit: int = 10) -> list[dict[str, Any]]:
    """Fetch recent turns for a chat session in chronological order."""
    with get_connection() as conn:
        rows = _execute(
            conn,
            """
            SELECT role, content, matched_topics, created_at
            FROM chat_messages
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]


def get_recent_chat_activity(limit: int = 20) -> list[dict[str, Any]]:
    """Return recent user-assistant chat turns for Admin Dashboard monitoring."""
    with get_connection() as conn:
        rows = _execute(
            conn,
            """
            SELECT id, session_id, role, content, matched_topics, created_at
            FROM chat_messages
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def log_automation_step(
    lead_id: int | None,
    workflow_name: str,
    step_name: str,
    status: str,
    details: str,
) -> None:
    """Record each automation workflow step for auditability."""
    with get_connection() as conn:
        _execute(
            conn,
            """
            INSERT INTO automation_logs (lead_id, workflow_name, step_name, status, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (lead_id, workflow_name, step_name, status, details, utc_now_iso()),
        )


def save_outbox_email(
    lead_id: int | None,
    recipient_email: str,
    subject: str,
    body: str,
    delivery_mode: str,
) -> None:
    """Record every generated/sent email notification."""
    with get_connection() as conn:
        _execute(
            conn,
            """
            INSERT INTO email_outbox (lead_id, recipient_email, subject, body, delivery_mode, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (lead_id, recipient_email, subject, body, delivery_mode, utc_now_iso()),
        )


def get_automation_logs(limit: int = 100) -> list[dict[str, Any]]:
    """Return latest automation execution logs."""
    with get_connection() as conn:
        rows = _execute(
            conn, "SELECT * FROM automation_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_email_outbox(limit: int = 50) -> list[dict[str, Any]]:
    """Return latest automated emails."""
    with get_connection() as conn:
        rows = _execute(
            conn, "SELECT * FROM email_outbox ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_dashboard_stats() -> dict[str, Any]:
    """Compute top-level KPI metrics and priority breakdown for the Admin Dashboard."""
    with get_connection() as conn:
        total_leads = _execute(conn, "SELECT COUNT(*) AS cnt FROM leads").fetchone()["cnt"]
        hot_leads = _execute(
            conn, "SELECT COUNT(*) AS cnt FROM leads WHERE ai_priority = 'HOT'"
        ).fetchone()["cnt"]
        warm_leads = _execute(
            conn, "SELECT COUNT(*) AS cnt FROM leads WHERE ai_priority = 'WARM'"
        ).fetchone()["cnt"]
        cold_leads = _execute(
            conn, "SELECT COUNT(*) AS cnt FROM leads WHERE ai_priority = 'COLD'"
        ).fetchone()["cnt"]
        total_chats = _execute(
            conn, "SELECT COUNT(*) AS cnt FROM chat_messages WHERE role = 'user'"
        ).fetchone()["cnt"]
        total_automations = _execute(
            conn, "SELECT COUNT(*) AS cnt FROM automation_logs WHERE status = 'SUCCESS'"
        ).fetchone()["cnt"]
        interest_rows = _execute(
            conn,
            """
            SELECT interest, COUNT(*) AS count
            FROM leads
            GROUP BY interest
            ORDER BY count DESC
            LIMIT 5
            """,
        ).fetchall()
        return {
            "total_leads": int(total_leads),
            "hot_leads": int(hot_leads),
            "warm_leads": int(warm_leads),
            "cold_leads": int(cold_leads),
            "total_chats": int(total_chats),
            "total_automations": int(total_automations),
            "top_interests": [dict(r) for r in interest_rows],
        }
