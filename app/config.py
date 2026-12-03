"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _normalize_database_url(raw_url: str) -> str:
    """Normalize postgres:// URIs to postgresql:// for psycopg compatibility."""
    cleaned = raw_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql://" + cleaned[len("postgres://") :]
    return cleaned


class Settings:
    """Central settings object loaded from .env."""

    APP_NAME: str = "Codenixia AI Business Automation Assistant"
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

    DATABASE_PATH: Path = BASE_DIR / os.getenv("DATABASE_PATH", "data/assistant.db")
    DATABASE_URL: str = _normalize_database_url(os.getenv("DATABASE_URL", ""))

    # HTTPS Email APIs (work on Render Free where SMTP ports 25/465/587 are blocked)
    RESEND_API_KEY: str = os.getenv("RESEND_API_KEY", "").strip()
    RESEND_FROM_EMAIL: str = os.getenv("RESEND_FROM_EMAIL", "Codenixia AI <onboarding@resend.dev>").strip()
    BREVO_API_KEY: str = os.getenv("BREVO_API_KEY", "").strip()
    BREVO_SENDER_EMAIL: str = os.getenv("BREVO_SENDER_EMAIL", "").strip()
    BREVO_SENDER_NAME: str = os.getenv("BREVO_SENDER_NAME", "Codenixia AI").strip()
    GMAIL_SCRIPT_URL: str = os.getenv("GMAIL_SCRIPT_URL", "").strip()

    # Optional: Live SMTP notifications (local or paid hosts)
    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip()
    NOTIFY_TO_EMAIL: str = os.getenv("NOTIFY_TO_EMAIL", "").strip()

    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "").strip()
    ADMIN_PASSCODE: str = os.getenv("ADMIN_PASSCODE", "codenixia2026").strip()


settings = Settings()
