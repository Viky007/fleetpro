from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
ROOT_DIR = BASE_DIR.parent


class Settings(BaseSettings):
    APP_NAME: str = "FleetPro"
    APP_ENV: str = "development"
    DEBUG: bool = True

    SECRET_KEY: str = "fleetpro-dev-secret-key-change-in-production-32chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    REMEMBER_ME_EXPIRE_MINUTES: int = 43200  # 30 days
    RESET_TOKEN_EXPIRE_MINUTES: int = 30

    DATABASE_URL: str = "postgresql+psycopg://fleetpro:fleetpro@localhost:5432/fleetpro"

    DEFAULT_OWNER_NAME: str = "Fleet Owner"
    DEFAULT_OWNER_USERNAME: str = "admin"
    DEFAULT_OWNER_EMAIL: str = "owner@fleetpro.in"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 10

    CURRENCY_CODE: str = "INR"
    CURRENCY_SYMBOL: str = "₹"
    REMINDER_DAYS: str = "30,15,7"

    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BASE_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def upload_path(self) -> Path:
        path = Path(self.UPLOAD_DIR)
        if not path.is_absolute():
            path = BASE_DIR / path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def reminder_days_list(self) -> List[int]:
        days = []
        for item in self.REMINDER_DAYS.split(","):
            item = item.strip()
            if item.isdigit():
                days.append(int(item))
        return sorted(set(days), reverse=True) or [30, 15, 7]


@lru_cache
def get_settings() -> Settings:
    return Settings()
