from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Default matches docker-compose's Postgres as seen from the host (port 5433).
    database_url: str = "postgresql+psycopg://autofill:autofill@localhost:5433/autofill"


settings = Settings()
