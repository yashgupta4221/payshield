"""All settings come from environment variables (the .env file)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "PayShield"
    app_env: str = "development"
    database_url: str = "sqlite:///./payshield.db"
    cors_origins: str = "http://localhost:5173"
    artifacts_dir: str = "artifacts"
    rules_path: str = "rules/merchant_rules.yaml"

    @property
    def cors_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
