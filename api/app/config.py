from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/workshop"

    # Signing key for participant session cookies. Override in every real environment.
    session_secret: str = "dev-only-change-me"

    # Browsers permit Secure cookies on http://localhost, so this stays True in dev.
    # __Host- prefixed cookies REQUIRE Secure; turning this off breaks them by design.
    cookie_secure: bool = True

    # Origin serving generated workshop HTML. Must be a different host from the app.
    content_origin: str = "http://localhost:3001"

    # Only images from this prefix may appear in generated documents.
    asset_url_prefix: str = "https://storage.googleapis.com/"

    # Local document storage root. Ignored when gcs_bucket is set.
    local_storage_dir: str = "./var/uploads"

    # GCS bucket for uploads and generated documents. Empty = local disk.
    gcs_bucket: str = ""

    # Browser origins allowed to call the API with credentials. Comma-separated.
    cors_origins: str = "http://localhost:3000"

    # Shared secret the worker endpoint requires. Cloud Tasks sends it as a
    # header. In production this should become OIDC, but a secret keeps the
    # endpoint closed today rather than one day.
    worker_secret: str = "dev-only-worker-secret"

    # Set both to dispatch through Cloud Tasks instead of running jobs inline.
    cloud_tasks_queue: str = ""
    worker_url: str = ""

    # Dev-only header auth. Google SSO replaces this; see Technical PRD §4.1.
    allow_dev_header_auth: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
