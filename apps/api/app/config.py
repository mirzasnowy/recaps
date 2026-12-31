"""Konfigurasi dari environment variable.

Nama variabel mengikuti .env.example di brief teknis. Tambahan yang tidak ada
di brief didokumentasikan di sini: LLM_BASE_URL, GOOGLE_*, STRIPE_*,
EXTENSION_ORIGIN, QUEUE_MODE, LOCAL_STORAGE_DIR, STORAGE_SIGNING_SECRET,
MAX_UPLOAD_BYTES, MAX_LIVE_SESSIONS, SMTP_*, METRICS_TOKEN,
EXPOSE_DEV_TOKENS, RETRIEVAL_MIN_SCORE, ASK_RATE_PER_MINUTE,
WS_HEARTBEAT_TIMEOUT_SEC, SHERPA_MODEL_DIR, SILERO_VAD_MODEL,
PRICES_PATH, RELEASE.
"""

from decimal import Decimal
from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_env: str = "dev"
    registration_enabled: bool | None = None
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
    byok_custom_base: str = ""  # Operator-approved OpenAI-compatible HTTPS origin
    byok_encryption_key: SecretStr = SecretStr("")
    llm_monthly_usd: Decimal = Field(default=Decimal(0), ge=0, le=1_000_000)
    llm_input_per_million: Decimal = Field(default=Decimal(0), ge=0)
    llm_output_per_million: Decimal = Field(default=Decimal(0), ge=0)
    llm_model_summary: str = ""
    llm_model_qa: str = ""

    asr_engine: str = "faster_whisper"  # faster_whisper | sherpa | fake
    asr_model: str = "small"
    asr_cpu_threads: int = Field(default=0, ge=0, le=64)
    diarization_model_dir: str = ""
    diarization_nemotron_model_dir: str = ""
    diarization_nemotron_python: str = ""
    diarization_nemotron_rotate_english: bool = False
    diarization_nemotron_recover_english: bool = False
    diarization_word_continuity: bool = False
    diarization_speech_recovery: bool = False
    diarization_asr_window_seconds: int = Field(default=0, ge=0, le=480)
    asr_blocked_features: bool = False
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
    # Shed new work while the RQ backlog is above the warning threshold.
    cloud_queue_threshold: int = 6
    cloud_ingest_enabled: bool = True
    cloud_live_enabled: bool = True
    cloud_ask_enabled: bool = True
    max_upload_bytes: int = 500_000_000
    max_active_uploads_per_user: int = Field(default=3, ge=1)
    max_outstanding_upload_urls: int = Field(default=128, ge=1)
    max_upload_reservation_bytes: int = Field(default=2_000_000_000, ge=1)
    max_document_bytes: int = 50_000_000
    max_live_sessions: int = Field(default=8, ge=1)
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
    def registration_open(self) -> bool:
        return self.is_dev if self.registration_enabled is None else self.registration_enabled

    def validate_production(self) -> None:
        """Reject accidental preview settings without logging configuration values."""
        if self.is_dev:
            return

        def secure_origin(value: str) -> bool:
            try:
                url = urlsplit(value)
                return bool(
                    url.scheme == "https" and url.hostname and "*" not in url.hostname
                    and not url.username and not url.password and not url.path
                    and not url.query and not url.fragment
                )
            except ValueError:
                return False

        paid = bool(self.llm_api_key and self.llm_provider.lower() != "extractive")
        try:
            redis = urlsplit(self.redis_url)
            redis_ok = (redis.scheme in ("redis", "rediss") and redis.hostname
                        and redis.password and redis.password != "change-this-in-production")
        except ValueError:
            redis_ok = False
        invalid = {
            "PUBLIC_API_ORIGIN": not secure_origin(self.public_api_origin),
            "EMBED_MODEL_DIR": not self.embed_model_dir.strip(),
            "SHERPA_MODEL_DIR": self.asr_engine == "sherpa" and not self.sherpa_model_dir,
            "ASR_MODEL": self.asr_engine == "faster_whisper" and not self.asr_model.strip(),
            "LLM_MONTHLY_USD": paid and self.llm_monthly_usd <= 0,
            "LLM_INPUT_PER_MILLION": paid and self.llm_input_per_million <= 0,
            "LLM_OUTPUT_PER_MILLION": paid and self.llm_output_per_million <= 0,
            "PUBLIC_WEB_ORIGIN": not all(
                secure_origin(value.strip()) for value in self.public_web_origin.split(",")
            ),
            "PUBLIC_WS_URL": bool(self.public_ws_url and not self.public_ws_url.startswith("wss://")),
            "EXPOSE_DEV_TOKENS": self.expose_dev_tokens,
            "ASR_ENGINE": self.asr_engine not in ("faster_whisper", "sherpa"),
            "QUEUE_MODE": self.queue_mode != "rq",
            "REDIS_URL": not redis_ok,
            "DATABASE_URL": not self.database_url.startswith(("postgresql:", "postgresql+"))
            or "recaps_dev@" in self.database_url,
            "S3_ENDPOINT": not self.s3_endpoint.startswith("https://"),
            "S3_BUCKET": not self.s3_bucket.strip(),
            "S3_ACCESS_KEY": not self.s3_access_key or self.s3_access_key == "minio",
            "S3_SECRET_KEY": not self.s3_secret_key or self.s3_secret_key == "minio_dev_password",
            "LLM_BASE_URL": bool(self.llm_api_key and not self.llm_base_url.startswith("https://")),
            "SMTP_HOST": not self.smtp_host,
            "SMTP_FROM": "@localhost" in self.smtp_from or ".example>" in self.smtp_from,
        }
        errors = [name for name, invalid_value in invalid.items() if invalid_value]
        if errors:
            raise RuntimeError("Konfigurasi produksi belum siap: " + ", ".join(errors))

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
    settings = Settings()
    settings.validate_production()
    return settings
