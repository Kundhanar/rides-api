"""Application settings, loaded from environment variables (or a .env file)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://rides:rides@localhost:5434/rides"
    db_null_pool: bool = False  # tests use NullPool so connections never cross event loops

    jwt_secret: str = "dev-only-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    bcrypt_rounds: int = 12

    reservation_minutes: int = 10
    run_background_jobs: bool = True
    expiry_job_interval_seconds: int = 30

    unlock_fee_cents: int = 100
    per_minute_cents: int = 25

    log_level: str = "INFO"


settings = Settings()
