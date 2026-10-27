from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-key-change-me-in-env-0000"
DEV_ADMIN_PASSWORD = "ChangeMe!2026"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"  # development | production
    secret_key: str = DEV_SECRET
    access_token_minutes: int = 60
    public_base_url: str = "http://127.0.0.1:8000"  # https://your-domain in production
    trust_proxy: bool = False  # true behind Caddy/Nginx: read client IP from X-Forwarded-For
    log_json: bool = False
    metrics_token: str = ""  # if set, /metrics requires "Authorization: Bearer <token>"
    api_docs: bool = True  # Swagger at /docs; set false in production if not needed
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    database_url: str = "sqlite:///./fsap_dev.db"
    redis_url: str = "redis://localhost:6379/0"
    process_inline: bool = True

    bootstrap_admin_email: str = "admin@fsap.local"
    bootstrap_admin_password: str = DEV_ADMIN_PASSWORD

    # ---- security
    require_staff_mfa: bool = False  # production: true
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    rate_limit_enabled: bool = True

    storage_backend: str = "local"  # local | minio
    evidence_dir: str = "./data/evidence"
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "fsap-evidence"

    # ---- Telegram
    telegram_bot_token: str = ""
    telegram_alert_chat_id: str = ""
    telegram_webhook_secret: str = ""  # random string; Telegram echoes it in a header
    telegram_api_id: str = ""
    telegram_api_hash: str = ""
    telegram_session: str = "fsap_research"

    # ---- bot behaviour
    bot_guard_min_level: str = "High"  # group posts at/above this level get a warning reply
    bot_store_min_score: float = 40  # group posts below this score are not stored (privacy)
    bot_checks_per_hour: int = 20  # per user, private chats

    # ---- Meta (Instagram, Facebook, WhatsApp)
    meta_graph_version: str = "v21.0"
    meta_access_token: str = ""
    meta_ig_user_id: str = ""
    meta_approved: bool = False
    meta_app_secret: str = ""  # verifies X-Hub-Signature-256 on webhooks
    meta_verify_token: str = ""  # you choose it; Meta sends it when you register the webhook
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    instagram_token: str = ""
    instagram_user_id: str = ""
    instagram_graph_base: str = "https://graph.instagram.com"

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "alerts@fsap.local"

    google_safe_browsing_key: str = ""

    # Upload limits (SRS DR-VAL-04)
    max_files_per_report: int = 5
    max_file_mb: int = 10

    @property
    def production(self) -> bool:
        return self.app_env.lower() == "production"


def check_production(s: Settings) -> list[str]:
    """Settings that must never reach production. Startup refuses if any are found."""
    problems = []
    if s.secret_key == DEV_SECRET or len(s.secret_key) < 32:
        problems.append("SECRET_KEY must be a random string of at least 32 characters")
    if s.bootstrap_admin_password == DEV_ADMIN_PASSWORD:
        problems.append("BOOTSTRAP_ADMIN_PASSWORD is still the default")
    if s.database_url.startswith("sqlite"):
        problems.append("DATABASE_URL must point to PostgreSQL")
    if s.telegram_bot_token and not s.telegram_webhook_secret:
        problems.append("TELEGRAM_WEBHOOK_SECRET is required when the Telegram bot is enabled")
    if (s.whatsapp_token or s.instagram_token) and not (s.meta_app_secret and s.meta_verify_token):
        problems.append("META_APP_SECRET and META_VERIFY_TOKEN are required for WhatsApp/Instagram webhooks")
    return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
