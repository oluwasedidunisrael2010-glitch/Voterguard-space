from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_SECRET = "change-me-in-production-use-at-least-32-random-bytes"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    app_name: str = "VoterGuard"
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"

    database_url: str = "sqlite:///./data/voterguard.db"
    storage_dir: str = "./data/storage"

    jwt_secret: str = _DEFAULT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 7
    login_max_failures: int = 5
    login_lockout_minutes: int = 15

    max_upload_bytes: int = 12 * 1024 * 1024
    cors_origins: str = ""

    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    ai_enabled: bool = False
    ai_service_url: str | None = None
    ai_service_token: SecretStr | None = None
    ai_model_name: str = "smaug"
    ai_timeout_seconds: float = 30.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_for_runtime(self) -> None:
        if self.environment.lower() == "production":
            if self.jwt_secret == _DEFAULT_SECRET or len(self.jwt_secret) < 32:
                raise RuntimeError("JWT_SECRET must be set to a strong value (>=32 chars) in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
