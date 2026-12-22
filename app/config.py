from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

APIFY_MAX_COMMENTS = 10_000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str = ""
    apify_token: str = ""
    apify_actor: str = "laptime/instagram-comments-scraper"
    apify_backup_actor: str = "luzivanlt/instagram-comments-scraper"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/instagram_random"
    webapp_url: str = "http://localhost:8000"
    webhook_secret: str = ""
    admin_ids: str = ""
    provider: Literal["apify", "mock"] = "apify"
    target_users: int = 1000
    max_paid_comments: int = 1500
    daily_limit_per_user: int = 5
    daily_limit_global: int = 10

    environment: str = ""
    railway_environment_name: str = ""
    cache_minutes: int = 30
    comments_ttl_days: int = 7
    run_timeout_seconds: int = 300
    apify_cost_per_1000: float = 0.25
    apify_backup_cost_per_1000: float = 0.40
    mock_delay: float = 6.0

    @field_validator("bot_token", "apify_token", "webhook_secret", "apify_actor", "apify_backup_actor", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("webapp_url")
    @classmethod
    def _url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        return value if value.startswith(("http://", "https://")) else f"https://{value}"

    @field_validator("target_users", "max_paid_comments")
    @classmethod
    def _max(cls, value: int) -> int:
        # 0 Apify'da "hammasi" degani, shuning uchun hech qachon ruxsat berilmaydi.
        if not 1 <= value <= APIFY_MAX_COMMENTS:
            raise ValueError(f"TARGET_USERS va MAX_PAID_COMMENTS 1 va {APIFY_MAX_COMMENTS} orasida bo'lishi kerak")
        return value

    @property
    def is_production(self) -> bool:
        return bool(self.railway_environment_name) or self.environment.lower() == "production"

    @property
    def admins(self) -> set[int]:
        return {int(p) for p in self.admin_ids.replace(";", ",").split(",") if p.strip().isdigit()}

    @property
    def async_database_url(self) -> str:
        return to_async_url(self.database_url)

    def check(self) -> None:
        """Xavfli sozlama bilan ishga tushishga yo'l qo'ymaydi."""
        if self.is_production:
            if self.provider == "mock":
                raise RuntimeError("PROVIDER=mock production'da taqiqlangan")
            if len(self.webhook_secret) < 16:
                raise RuntimeError("WEBHOOK_SECRET kamida 16 belgi bo'lishi kerak")


def to_async_url(url: str) -> str:
    for prefix in ("postgresql+asyncpg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix) :].replace("sslmode=", "ssl=")
    raise ValueError("DATABASE_URL PostgreSQL manzili bo'lishi kerak")


@lru_cache
def get_settings() -> Settings:
    return Settings()
