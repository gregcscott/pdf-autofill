from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Default matches docker-compose's Postgres as seen from the host (port 5433).
    database_url: str = "postgresql+psycopg://autofill:autofill@localhost:5433/autofill"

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


settings = Settings()
