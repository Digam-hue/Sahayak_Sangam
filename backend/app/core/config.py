from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    APP_NAME: str = "Sangam Sahayak"
    API_PREFIX: str = "/api/v1"

    DATABASE_URL: str = (
        "postgresql+psycopg://sangam_user:sangam_dev_password_change_me@localhost:5435/sangam_sahayak"
    )

    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-in-production-32bytes-min"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CSRF_SECRET_KEY: str = "dev-only-csrf-secret-change-in-production"

    OTP_PROVIDER: Literal["mock_dev", "sms_webhook", "twilio"] = "mock_dev"
    ALLOW_DEMO_OTP: bool = True
    DEMO_OTP_CODE: str = "123456"
    OTP_TTL_SECONDS: int = 300

    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_API_KEY_SID: str = ""
    TWILIO_API_KEY_SECRET: str = ""
    TWILIO_FROM_NUMBER: str = ""
    TWILIO_VERIFY_SERVICE_SID: str = ""

    NOTIFICATION_PROVIDER: Literal["mock", "smtp"] = "mock"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-1.5-flash"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"
    RATE_LIMIT_ENABLED: bool = True

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @model_validator(mode="after")
    def enforce_production_security_guards(self) -> "Settings":
        if self.ENVIRONMENT == "production":
            if self.ALLOW_DEMO_OTP or self.OTP_PROVIDER == "mock_dev":
                raise ValueError(
                    "Production startup blocked: demo OTP and mock_dev OTP provider are prohibited in production."
                )
            if "dev-only" in self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError(
                    "Production startup blocked: JWT_SECRET_KEY must be a strong >=32-byte secret."
                )
            if "dev-only" in self.CSRF_SECRET_KEY:
                raise ValueError(
                    "Production startup blocked: CSRF_SECRET_KEY must be overridden in production."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
