from dataclasses import dataclass
from dotenv import load_dotenv
import os

load_dotenv()


def normalize_supabase_url(url: str) -> str:
    """Supabase client expects project base URL, not PostgREST /rest/v1."""
    if not url:
        return url
    u = url.strip().rstrip("/")
    if u.endswith("/rest/v1"):
        u = u[: -len("/rest/v1")].rstrip("/")
    return u


@dataclass
class Config:
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_key: str = os.getenv("SUPABASE_KEY", "")
    teams_webhook: str = os.getenv("NOTIFICATION_TEAMS_WEBHOOK", "")
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str = os.getenv("SMTP_USER", "")
    smtp_pass: str = os.getenv("SMTP_PASS", "")
    smtp_to: str = os.getenv("SMTP_TO", "")
    postgres_host: str = os.getenv("POSTGRES_HOST", "localhost")
    postgres_port: int = int(os.getenv("POSTGRES_PORT", "5432"))
    postgres_user: str = os.getenv("POSTGRES_USER", "postgres")
    postgres_password: str = os.getenv("POSTGRES_PASSWORD", "postgres")
    postgres_db: str = os.getenv("POSTGRES_DB", "books")
    brave_search_api_key: str = os.getenv("BRAVE_SEARCH_API_KEY", "")
    serpapi_key: str = os.getenv("SERPAPI_KEY", "")
    enable_research: bool = os.getenv("ENABLE_RESEARCH", "false").lower() in ("1", "true", "yes")


cfg = Config()
cfg.supabase_url = normalize_supabase_url(cfg.supabase_url)
