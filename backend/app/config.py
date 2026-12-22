from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Default matches docker-compose's Postgres as seen from the host (port 5433).
    database_url: str = "postgresql+psycopg://autofill:autofill@localhost:5433/autofill"
    # On AWS the connection comes in parts instead, with the password injected from Secrets Manager. When
    # DB_HOST is set these replace database_url.
    db_host: str | None = None
    db_port: int = 5432
    db_name: str = "autofill"
    db_user: str = "autofill"
    db_password: str = ""

    # Blank template PDFs. Locally an S3-compatible server (SeaweedFS in docker compose); S3 on AWS (M3).
    # Credentials come from the usual AWS_* environment variables.
    s3_bucket: str = "pa-autofill-templates"
    s3_endpoint_url: str | None = None
    max_upload_bytes: int = 25 * 1024 * 1024

    # Labeling at upload. "fake" labels fields from their tooltips and nearby text without calling any API,
    # for working on the UI without spending money. Tests always use fakes, whatever this says.
    llm_mode: Literal["anthropic", "fake"] = "anthropic"
    llm_model: str = "claude-opus-5-5"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    llm_page_concurrency: int = 4
    llm_timeout_seconds: float = 300.0

    # Filled PDFs use Liberation Sans (SIL Open Font License), which covers accented and Vietnamese names. The
    # Docker image installs it from the Debian package fonts-liberation.
    fill_font_dir: str = "/usr/share/fonts/truetype/liberation"

    # Where samples/ is mounted (docker compose: /samples). Lets a reviewed sample form be saved as an
    # answer key. Unset on deployed environments.
    samples_dir: str | None = None

    # The built React app (frontend/dist). Set in the production image, where the API serves the UI itself;
    # unset locally, where Vite serves it.
    web_dir: str | None = None

    # A shared password for the whole app (HTTP basic auth, any username) until real login arrives. Set on
    # AWS from Secrets Manager; unset locally, where there's no password.
    app_password: str | None = None

    @model_validator(mode="after")
    def _database_url_from_parts(self) -> "Settings":
        if self.db_host:
            self.database_url = URL.create(
                "postgresql+psycopg",
                username=self.db_user,
                password=self.db_password,
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
            ).render_as_string(hide_password=False)
        return self


settings = Settings()
