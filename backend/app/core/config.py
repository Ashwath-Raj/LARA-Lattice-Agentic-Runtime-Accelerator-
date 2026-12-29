"""Server-only configuration. Selecting an environment never selects a cloud."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.app.core.private_files import local_session_key

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        env_ignore_empty=True,
    )

    PROJECT_NAME: str = "LARA Runtime"
    VERSION: str = "2.1.2"
    ENVIRONMENT: Literal["development", "test", "production", "prod"] = Field(
        default="development", validation_alias=AliasChoices("ENVIRONMENT", "APP_ENV")
    )
    LOG_LEVEL: str = "INFO"
    SECRET_KEY: str | None = Field(None, repr=False)
    SESSION_COOKIE_NAME: str = "lara_session"
    SESSION_MAX_AGE_SECONDS: int = Field(86400, ge=60, le=2592000)
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["strict", "lax"] = "lax"
    CORS_ALLOWED_ORIGINS: list[str] = []
    DEMO_PASSWORD: str = Field("demo-password", repr=False)
    LARA_DEMO: bool | None = None
    LARA_DATA_DIR: Path = ROOT / ".lara"
    LARA_REPOSITORY: Literal["sqlite", "postgres", "firestore", "memory"] = "sqlite"
    LARA_STORAGE: Literal["local", "s3", "gcs"] = "local"
    DATABASE_URL: str | None = Field(None, repr=False)
    S3_BUCKET: str | None = None
    S3_ENDPOINT_URL: str | None = None
    S3_REGION: str | None = None

    # Optional services. Nothing in the base install imports a cloud SDK.
    GOOGLE_CLOUD_PROJECT: str | None = None
    FIRESTORE_DATABASE: str = "(default)"
    GCS_BUCKET: str | None = None
    VERTEX_AI_LOCATION: str = "global"
    VERTEX_AI_MODEL: str | None = None
    LARA_USE_LIVE_FIRESTORE: bool = False
    LARA_USE_LIVE_VERTEX_AI: bool = False

    LARA_MODEL_PROVIDER: Literal["ollama", "openai", "gemini", "anthropic", "vertex", "rules"] = (
        "ollama"
    )
    LARA_MODEL: str | None = None
    LARA_MODEL_BASE_URL: str | None = None
    LARA_MODEL_API_KEY: str | None = Field(None, repr=False)
    LARA_MODEL_TIMEOUT_SECONDS: float = Field(120, ge=1, le=600)
    LARA_MODEL_FORMAT: Literal["json_schema", "json_object", "text"] = "json_schema"
    LARA_MODEL_MAX_TOKENS: int = Field(768, ge=128, le=8192)
    LARA_MODEL_MAX_CLASSIFICATION: Literal["INTERNAL", "CONFIDENTIAL"] = "INTERNAL"
    LARA_MODEL_CONCURRENCY: int = Field(1, ge=1, le=16)
    LARA_MODEL_CONTEXT_SIZE: int = Field(4096, ge=2048, le=131072)

    GOBOXD_BASE_URL: str = "http://localhost:8081"
    GOBOXD_INTERNAL_AUTH_TOKEN: str | None = Field(None, repr=False)
    GOBOXD_TIMEOUT_SECONDS: float = Field(15, gt=0, le=120)
    GOBOXD_KILL_SWITCH: bool = True
    GOBOXD_TLS_CA_CERT_PATH: str | None = None
    GOBOXD_TLS_CLIENT_CERT_PATH: str | None = None
    GOBOXD_TLS_CLIENT_KEY_PATH: str | None = None
    GOBOXD_PROGRAMS: dict[str, Literal["py3", "cpp", "c"]] = {}
    SANDBOX_MAX_WALL_TIME_S: int = Field(10, ge=1, le=30)
    SANDBOX_MAX_MEMORY_KB: int = Field(1048576, ge=1024, le=1048576)
    SANDBOX_MAX_PROCESSES: int = Field(100, ge=1, le=100)
    SANDBOX_MAX_OUTPUT_BYTES: int = Field(65536, ge=256, le=262144)
    SANDBOX_ALLOWED_LANGUAGES: list[Literal["py3", "cpp", "c"]] = ["py3", "cpp", "c"]

    GRAPH_MAX_DEPTH: int = Field(5, ge=1, le=12)
    GRAPH_MAX_PATHS: int = Field(50, ge=1, le=500)
    GRAPH_CACHE_TTL_SECONDS: int = Field(60, ge=0, le=3600)
    TASK_TIMEOUT_SECONDS: int = Field(420, ge=10, le=3600)
    APPROVAL_TTL_SECONDS: int = Field(86400, ge=60, le=2592000)
    MAX_REQUEST_BODY_BYTES: int = 1048576
    MAX_UPLOAD_SIZE_BYTES: int = Field(10485760, ge=1024, le=26214400)
    ALLOWED_UPLOAD_MIME_TYPES: list[str] = [
        "application/pdf",
        "text/plain",
        "text/markdown",
        "application/json",
        "image/png",
        "image/jpeg",
    ]

    @property
    def production(self) -> bool:
        return self.ENVIRONMENT in {"production", "prod"}

    @model_validator(mode="after")
    def validate_profile(self):
        # Old deployments can still use the legacy switches. An explicit driver
        # always wins, including the launcher's --rules and the local AI overlay.
        if self.LARA_USE_LIVE_FIRESTORE and "LARA_REPOSITORY" not in self.model_fields_set:
            self.LARA_REPOSITORY = "firestore"
        if self.LARA_USE_LIVE_VERTEX_AI and "LARA_MODEL_PROVIDER" not in self.model_fields_set:
            self.LARA_MODEL_PROVIDER = "vertex"
        if self.LARA_DEMO is None:
            self.LARA_DEMO = not self.production and self.LARA_REPOSITORY in {"sqlite", "memory"}
        if self.production:
            if self.LARA_DEMO or self.LARA_REPOSITORY == "memory":
                raise ValueError("Production requires durable storage and disables demo accounts")
            if (
                not self.SECRET_KEY
                or len(self.SECRET_KEY) < 32
                or self.SECRET_KEY.startswith("lara-")
            ):
                raise ValueError("Set a unique SECRET_KEY of at least 32 characters")
            if not self.COOKIE_SECURE:
                raise ValueError("Set COOKIE_SECURE=true and terminate HTTPS at the public origin")
        if "*" in self.CORS_ALLOWED_ORIGINS:
            raise ValueError("Wildcard origins are incompatible with credentialed sessions")
        if self.LARA_REPOSITORY == "postgres" and not self.DATABASE_URL:
            raise ValueError("PostgreSQL requires DATABASE_URL")
        if self.LARA_STORAGE == "s3" and not self.S3_BUCKET:
            raise ValueError("S3 requires S3_BUCKET")
        if self.LARA_STORAGE == "gcs" and not self.GCS_BUCKET:
            raise ValueError("GCS requires GCS_BUCKET")
        if (
            self.LARA_STORAGE == "gcs"
            or self.LARA_REPOSITORY == "firestore"
            or self.LARA_MODEL_PROVIDER == "vertex"
        ) and not self.GOOGLE_CLOUD_PROJECT:
            raise ValueError("The selected Google adapter requires GOOGLE_CLOUD_PROJECT")
        if not self.GOBOXD_KILL_SWITCH:
            if not self.GOBOXD_INTERNAL_AUTH_TOKEN or len(self.GOBOXD_INTERNAL_AUTH_TOKEN) < 16:
                raise ValueError("Enabling goboxd requires a private authentication token")
            if not self.GOBOXD_PROGRAMS or any(
                len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)
                or language not in self.SANDBOX_ALLOWED_LANGUAGES
                for digest, language in self.GOBOXD_PROGRAMS.items()
            ):
                raise ValueError(
                    "Register reviewed SHA-256 digests and languages before enabling goboxd"
                )
            endpoint = urlsplit(self.GOBOXD_BASE_URL)
            if (
                not endpoint.hostname
                or endpoint.username
                or endpoint.password
                or endpoint.query
                or endpoint.fragment
                or (
                    endpoint.scheme != "https"
                    and (
                        self.production
                        or endpoint.scheme != "http"
                        or endpoint.hostname not in {"127.0.0.1", "localhost", "::1"}
                    )
                )
            ):
                raise ValueError("Use a credential-free HTTPS URL for remote goboxd")
            if bool(self.GOBOXD_TLS_CLIENT_CERT_PATH) != bool(self.GOBOXD_TLS_CLIENT_KEY_PATH):
                raise ValueError("Supply both the sandbox client certificate and its key")
        if self.LARA_MODEL_PROVIDER == "ollama":
            self.LARA_MODEL = self.LARA_MODEL or "gemma4:e2b-it-q4_K_M"
            self.LARA_MODEL_BASE_URL = self.LARA_MODEL_BASE_URL or "http://127.0.0.1:11434"
        elif self.LARA_MODEL_PROVIDER == "rules":
            self.LARA_MODEL = "evidence-rules-v1"
            self.LARA_MODEL_BASE_URL = None
            self.LARA_MODEL_API_KEY = None
        elif self.LARA_MODEL_PROVIDER == "vertex":
            self.LARA_MODEL = self.LARA_MODEL or self.VERTEX_AI_MODEL
            self.LARA_MODEL_BASE_URL = None
            self.LARA_MODEL_API_KEY = None
        else:
            self.LARA_MODEL_BASE_URL = (
                self.LARA_MODEL_BASE_URL
                or {
                    "openai": "https://api.openai.com/v1",
                    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
                    "anthropic": "https://api.anthropic.com/v1",
                }[self.LARA_MODEL_PROVIDER]
            )
            if not self.LARA_MODEL_API_KEY and (
                self.LARA_MODEL_PROVIDER != "openai"
                or self.LARA_MODEL_BASE_URL.rstrip("/") == "https://api.openai.com/v1"
            ):
                raise ValueError("Set LARA_MODEL_API_KEY for this hosted provider")
        if not self.LARA_MODEL or not self.LARA_MODEL.strip():
            raise ValueError("Set LARA_MODEL to a model available at the selected provider")
        if self.LARA_MODEL_BASE_URL:
            url = urlsplit(self.LARA_MODEL_BASE_URL)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username
                or url.password
                or url.query
                or url.fragment
            ):
                raise ValueError(
                    "Use an HTTP(S) base URL without embedded credentials or query parameters"
                )
            if (
                self.LARA_MODEL_API_KEY
                and url.scheme != "https"
                and url.hostname not in {"localhost", "127.0.0.1", "::1"}
            ):
                raise ValueError("Model API keys require HTTPS outside loopback")
        return self

    def require_drivers(self) -> None:
        """An explicit adapter must be usable before a workspace accepts work."""
        from importlib.metadata import PackageNotFoundError, version

        selected = {self.LARA_REPOSITORY, self.LARA_STORAGE, self.LARA_MODEL_PROVIDER}
        optional = {
            "postgres": ("portable", ["psycopg", "psycopg-pool"]),
            "s3": ("portable", ["boto3"]),
            "firestore": ("google", ["google-cloud-firestore"]),
            "gcs": ("google", ["google-cloud-storage"]),
            "vertex": ("google", ["google-genai"]),
        }
        profiles, missing = set(), []
        for name in sorted(selected & optional.keys()):
            profile, packages = optional[name]
            profiles.add(profile)
            for package in packages:
                try:
                    version(package)
                except PackageNotFoundError:
                    missing.append(package)
        if missing:
            profile = "all" if len(profiles) > 1 else profiles.pop()
            raise RuntimeError(
                f"Missing LARA drivers ({', '.join(missing)}). "
                f"Run python3 run.py --adapters {profile} or rebuild the container "
                f"with --build-arg LARA_ADAPTERS={profile}."
            )

    def get_secret_key(self) -> str:
        return self.SECRET_KEY or local_session_key(
            self.LARA_DATA_DIR if self.LARA_REPOSITORY == "sqlite" else None
        )


settings = Settings()
