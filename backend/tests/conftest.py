"""Test fixtures.

- Database: a separate `autofill_test` database on the same Postgres server, created fresh and migrated with
  Alembic for every test session.
- No paid calls: tests never call the Anthropic API (PLAN.md §6). The API key is removed from the environment,
  the app's labeler is replaced with a fake, and constructing the real client fails the test.
- Storage: in memory.
"""

import os

# Before any app import reads settings.
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)
os.environ["LLM_MODE"] = "fake"
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.db import get_session
from app.ingest import labeling
from app.ingest.labeling import HeuristicLabeler, Labeler
from app.ingest.service import get_labeler
from app.main import app
from app.seed.run import seed_database
from app.storage import MemoryStorage, get_storage

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or make_url(settings.database_url).set(
    database="autofill_test"
).render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = make_url(TEST_DATABASE_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(config, "head")

    engine = create_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def seeded(engine: Engine) -> None:
    with Session(engine) as session:
        seed_database(session)


@pytest.fixture(autouse=True)
def no_paid_llm_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args, **kwargs):
        raise AssertionError("Tests must not create a real Anthropic client (PLAN.md §6). Use a fake labeler.")

    monkeypatch.setattr(labeling.AnthropicLabeler, "__init__", refuse)


@pytest.fixture
def storage() -> MemoryStorage:
    return MemoryStorage()


@pytest.fixture
def labeler() -> list[Labeler]:
    """The labeler the app uses, in a one-item list so a test can swap it: `labeler[0] = ReplayLabeler(...)`."""
    return [HeuristicLabeler()]


@pytest.fixture
def client(engine: Engine, seeded: None, storage: MemoryStorage, labeler: list[Labeler]) -> Iterator[TestClient]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_labeler] = lambda: labeler[0]
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
