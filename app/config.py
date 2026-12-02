"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """Central settings object loaded from .env."""

    APP_NAME: str = "Codenixia AI Business Automation Assistant"
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

    DATABASE_PATH: Path = BASE_DIR / os.getenv("DATABASE_PATH", "data/assistant.db")

    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip()
    NOTIFY_TO_EMAIL: str = os.getenv("NOTIFY_TO_EMAIL", "").strip()

    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "").strip()
    ADMIN_PASSCODE: str = os.getenv("ADMIN_PASSCODE", "codenixia2026").strip()


settings = Settings()
