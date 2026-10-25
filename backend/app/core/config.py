from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    secret_key: str = "dev-only-secret-key-change-me-in-env-0000"
    access_token_minutes: int = 60

    database_url: str = "sqlite:///./fsap_dev.db"
    redis_url: str = "redis://localhost:6379/0"
    process_inline: bool = True

    bootstrap_admin_email: str = "admin@fsap.local"
    bootstrap_admin_password: str = "ChangeMe!2026"

    storage_backend: str = "local"  # local | minio
    evidence_dir: str = "./data/evidence"
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "fsap-evidence"

    telegram_bot_token: str = ""
    telegram_alert_chat_id: str = ""
    telegram_api_id: str = ""
    telegram_api_hash: str = ""
    telegram_session: str = "fsap_research"

    meta_graph_version: str = "v21.0"
    meta_access_token: str = ""
    meta_ig_user_id: str = ""
    meta_approved: bool = False

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "alerts@fsap.local"

    google_safe_browsing_key: str = ""

    # Upload limits (SRS DR-VAL-04)
    max_files_per_report: int = 5
    max_file_mb: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()
