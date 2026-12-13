from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "AI & Data Radar"
    app_env: str = "development"
    app_debug: bool = True

    backend_host: str = "127.0.0.1"
    backend_port: int = 8000

    database_url: str = "sqlite:///./storage/ai_data_radar.db"

    # Local Ollama model used for summaries (see docs/benchmarks/).
    summary_model: str = "qwen3:4b"
    # Local Ollama model used for document vectors (see docs/benchmarks/).
    embedding_model: str = "qwen3-embedding:0.6b"

    # Local folder for backups, digests and job locks (never committed).
    storage_dir: str = "storage"

    # Optional GitHub token (read-only, no scopes): raises the API limit from 60 to 5000/hour.
    github_token: str | None = None

    # Postgres URI of the Supabase copy (Session pooler). Optional; keep it in .env only.
    supabase_db_url: str | None = None

    # Optional email alerts through your own SMTP account (Gmail: use an app password).
    alert_email_to: str | None = None
    # Resend (https://resend.com): API key; free plan, sender onboarding@resend.dev.
    resend_api_key: str | None = None
    # Also email the weekly digest when it is written. Off until you turn it on.
    weekly_email: bool = False
    alert_email_from: str = "AI & Data Radar <onboarding@resend.dev>"
    smtp_host: str | None = None
    smtp_port: int = 465
    smtp_user: str | None = None
    smtp_password: str | None = None

    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
