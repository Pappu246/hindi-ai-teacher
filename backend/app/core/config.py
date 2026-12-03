from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Hindi AI Teacher API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"
    log_level: str = "INFO"
    redis_url: str = "redis://localhost:6379/0"

    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_role_key: str | None = None
    supabase_db_url: str | None = None
    supabase_storage_bucket: str = "generated-media"
    # Postgres TLS mode: require | verify-ca | verify-full. verify-full also
    # validates the certificate chain and hostname.
    supabase_db_ssl_mode: str = "verify-full"

    quota_max_active_jobs: int = 5
    quota_daily_jobs: int = 20

    # Retention: delete terminal jobs older than this many days. 0 disables.
    retention_days: int = 90

    research_provider: str = "tavily"
    tavily_api_key: str | None = None
    serper_api_key: str | None = None
    research_max_results: int = 8

    content_provider: str = "openai"
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    content_model: str = "gpt-4.1-mini"

    sarvam_api_key: str | None = None
    sarvam_model: str = "bulbul:v4-flash"
    sarvam_speaker: str = "shubh_enhi_ads"
    sarvam_language_code: str = "hi-IN"
    sarvam_audio_codec: str = "wav"
    sarvam_sample_rate: int = 22050
    sarvam_pace: float = 1.0
    sarvam_pitch: float = 0.0
    sarvam_loudness: float = 1.0
    sarvam_temperature: float = 0.6
    sarvam_enable_preprocessing: bool = False
    sarvam_dict_id: str | None = None

    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
