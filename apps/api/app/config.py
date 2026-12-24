"""Konfigurasi dari environment variable.

Nama variabel mengikuti .env.example di brief teknis. Tambahan yang tidak ada
di brief didokumentasikan di sini: LLM_BASE_URL, GOOGLE_*, STRIPE_*,
EXTENSION_ORIGIN, QUEUE_MODE, LOCAL_STORAGE_DIR, STORAGE_SIGNING_SECRET,
MAX_UPLOAD_BYTES, MAX_LIVE_SESSIONS, SMTP_*, METRICS_TOKEN,
EXPOSE_DEV_TOKENS, RETRIEVAL_MIN_SCORE, ASK_RATE_PER_MINUTE,
WS_HEARTBEAT_TIMEOUT_SEC, SHERPA_MODEL_DIR, SILERO_VAD_MODEL,
PRICES_PATH, RELEASE.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    database_url: str = "postgresql+psycopg://recaps:recaps_dev@localhost:5432/recaps"
    redis_url: str = "redis://localhost:6379/0"
    s3_endpoint: str = "http://localhost:9000"
    s3_region: str = "auto"
    s3_bucket: str = "recaps-audio"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    session_cookie_name: str = "recaps_session"
    session_ttl_days: int = 30

    llm_provider: str = ""  # kosong = openai-compatible bila ada API key, else extractive
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model_summary: str = ""
    llm_model_qa: str = ""

    asr_engine: str = "faster_whisper"  # faster_whisper | sherpa | fake
    asr_model: str = "small"
    sherpa_model_dir: str = ""
    silero_vad_model: str = ""
    embed_model_dir: str = ""
    embed_model_name: str = "multilingual-e5-small"

    sentry_dsn: str = ""
    release: str = ""
    public_web_origin: str = "http://localhost:3000"
    extension_origin: str = ""  # mis. chrome-extension://<id>
    public_ws_url: str = ""  # mis. wss://api.example.com/ws/live
    public_api_origin: str = "http://localhost:8000"  # asal URL storage lokal

    # Tambahan terdokumentasi (lihat docstring modul).
    queue_mode: str = "auto"  # auto | rq | inline
    local_storage_dir: str = "./data/storage"
    storage_signing_secret: str = "dev-only-change-me"
    max_upload_bytes: int = 500_000_000
    max_document_bytes: int = 50_000_000
    max_live_sessions: int = 8
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_plus: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "Recaps <no-reply@localhost>"
    metrics_token: str = ""
    expose_dev_tokens: bool = False
    retrieval_min_score: float = 0.08
    ask_rate_per_minute: int = 20
    ws_heartbeat_timeout_sec: float = 60.0
    prices_path: str = "prices.yaml"

    @property
    def is_dev(self) -> bool:
        return self.app_env in ("dev", "test", "local")

    @property
    def billing_live(self) -> bool:
        return self.stripe_secret_key.startswith(("sk_live_", "rk_live_"))

    @property
    def billing_ready(self) -> bool:
        return bool(
            self.stripe_secret_key and self.stripe_price_plus and self.stripe_webhook_secret
            and (self.is_dev or self.billing_live)
        )

    @property
    def use_local_storage(self) -> bool:
        return not self.s3_endpoint or self.s3_endpoint == "local"

    @property
    def allowed_origins(self) -> list[str]:
        origins = [o.strip() for o in self.public_web_origin.split(",") if o.strip()]
        if self.extension_origin:
            origins.append(self.extension_origin.strip())
        return origins

    @property
    def summary_model(self) -> str:
        return self.llm_model_summary or "gpt-4o-mini"

    @property
    def qa_model(self) -> str:
        return self.llm_model_qa or self.summary_model


@lru_cache
def get_settings() -> Settings:
    return Settings()
