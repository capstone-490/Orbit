# Below 50% AI-generated code
from functools import lru_cache
from pathlib import Path
from typing import ClassVar, Literal

from pydantic import PostgresDsn, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.api.versions import APIVersion, api_prefix

INSECURE_DEFAULT_SECRET = "local-and-ci-test-only-secret-key"
INSECURE_DEFAULT_ANONYMIZATION_SECRET = "Supercalifragilisticexpialidocious"
# Valid Fernet key for local and CI only (base64 of a fixed 32-byte string)
INSECURE_DEFAULT_GOOGLE_TOKEN_KEY = "bG9jYWwtYW5kLWNpLW9ubHktZ29vZ2xlLWtleS0zMmI="


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", Path(__file__).resolve().parents[3] / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
        validate_default=True,
    )

    TOGGLES_CONFIG_PATH: ClassVar[Path] = (
        Path(__file__).resolve().parents[2] / "config" / "feature_flags.json"
    )

    CORS_ORIGINS: list[str] = ["http://127.0.0.1:5173"]

    ENVIRONMENT: Literal["local", "dev", "test", "staging", "production"] = "local"
    DEBUG: bool = False
    METRICS_ENABLED: bool = True
    ENABLE_DEBUG_ROUTES: bool = False

    COOKIE_SECURE: bool = False
    V1_SESSION_COOKIE_NAME: str = "orbit_session"
    V2_SESSION_COOKIE_NAME: str = "orbit_v2_session"

    SECRET_KEY: str = INSECURE_DEFAULT_SECRET
    ORBIT_AUTH_SECRET: str = ""
    ORBIT_ANONYMIZATION_SECRET: str = INSECURE_DEFAULT_ANONYMIZATION_SECRET

    VITE_API_URL: str = "/api/v1"
    FRONTEND_URL: str = "http://127.0.0.1:5173"
    BACKEND_URL: str = "http://127.0.0.1:8001"

    # OAuth client downloaded from Google Cloud Console (never commit this file)
    GOOGLE_CLIENT_SECRETS_FILE: str = "credentials.json"

    # Fernet key that encrypts advisors' Google OAuth tokens in the database.
    # Generate one with:
    # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    GOOGLE_TOKEN_ENCRYPTION_KEY: str = INSECURE_DEFAULT_GOOGLE_TOKEN_KEY

    # Email configuration
    RESEND_API_KEY: str | None = None
    RESEND_FROM_EMAIL: str = "Orbit <onboarding@resend.dev>"

    # SMTP configuration
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_FROM: str = "no-reply@orbit.local"
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None

    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 5432
    DB_USER: str
    DB_PASSWORD: str
    DB_NAME: str
    DB_DRIVER: str = "postgresql+psycopg"

    # Database administrator credentials
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str

    # Connection Pool Tuning
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    @model_validator(mode="after")
    def enforce_production_secrets(self) -> Settings:
        if (
            not self.ORBIT_ANONYMIZATION_SECRET.strip()
            or len(self.ORBIT_ANONYMIZATION_SECRET.encode("utf-8")) < 32
        ):
            raise ValueError(
                "ORBIT_ANONYMIZATION_SECRET must contain at least 32 bytes"
            )

        if self.ENVIRONMENT in ("staging", "production") and (
            self.SECRET_KEY == INSECURE_DEFAULT_SECRET
            or not self.ORBIT_AUTH_SECRET
            or self.ORBIT_ANONYMIZATION_SECRET == INSECURE_DEFAULT_ANONYMIZATION_SECRET
            or self.GOOGLE_TOKEN_ENCRYPTION_KEY == INSECURE_DEFAULT_GOOGLE_TOKEN_KEY
            or ("localhost" in self.VITE_API_URL or "127.0.0.1" in self.VITE_API_URL)
        ):
            raise ValueError(
                "SECRET_KEY, ORBIT_AUTH_SECRET, ORBIT_ANONYMIZATION_SECRET, "
                "and VITE_API_URL must be set in staging/production"
            )
        if self.ENVIRONMENT in ("staging", "production") and (
            not self.POSTGRES_PASSWORD or not self.DB_PASSWORD
        ):
            raise ValueError("POSTGRES_PASSWORD and DB_PASSWORD must be configured")

        return self

    def _build_database_uri(
        self,
        username: str,
        password: str,
        driver: str,
    ) -> str:
        return str(
            PostgresDsn.build(
                scheme=driver,
                username=username,
                password=password,
                host=self.DB_HOST,
                port=self.DB_PORT,
                path=self.DB_NAME,
            )
        )

    def api_url(self, version: APIVersion) -> str:
        return f"{self.BACKEND_URL.rstrip('/')}{api_prefix(version)}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def sqlalchemy_database_uri(self) -> str:
        return self._build_database_uri(self.DB_USER, self.DB_PASSWORD, self.DB_DRIVER)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def admin_database_uri(self) -> str:
        return self._build_database_uri(
            self.POSTGRES_USER, self.POSTGRES_PASSWORD, self.DB_DRIVER
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def psycopg_database_uri(self) -> str:
        """Application psycopg connection URL (orbit_app)."""
        return self._build_database_uri(self.DB_USER, self.DB_PASSWORD, "postgresql")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def admin_psycopg_database_uri(self) -> str:
        """Privileged psycopg connection URL (postgres)."""
        return self._build_database_uri(
            self.POSTGRES_USER, self.POSTGRES_PASSWORD, "postgresql"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
