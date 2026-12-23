"""Settings and UI serving used by the production image on AWS (PLAN.md §6, M3)."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.config import Settings
from app.web import mount_web


def test_database_url_from_parts_encodes_the_password():
    s = Settings(db_host="db.example.internal", db_port=5432, db_name="autofill", db_user="app", db_password="p@ss/w%rd")
    url = make_url(s.database_url)
    assert (url.host, url.port, url.database, url.username) == ("db.example.internal", 5432, "autofill", "app")
    assert url.password == "p@ss/w%rd"
    assert url.drivername == "postgresql+psycopg"


def test_database_url_used_as_is_without_db_host():
    s = Settings(database_url="postgresql+psycopg://a:b@h:1/d", db_host=None)
    assert s.database_url == "postgresql+psycopg://a:b@h:1/d"


@pytest.fixture
def web_client(tmp_path: Path) -> TestClient:
    (tmp_path / "index.html").write_text("<!doctype html><div id=root></div>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(1)")
    (tmp_path.parent / "secret.txt").write_text("nope")
    app = FastAPI()

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    mount_web(app, str(tmp_path))
    return TestClient(app)


def test_serves_index_and_client_routes(web_client: TestClient):
    for path in ("/", "/templates/3", "/fill"):
        r = web_client.get(path)
        assert r.status_code == 200 and "id=root" in r.text, path
        assert r.headers["cache-control"] == "no-cache"


def test_serves_hashed_assets_with_long_cache(web_client: TestClient):
    r = web_client.get("/assets/index-abc123.js")
    assert r.status_code == 200 and r.text == "console.log(1)"
    assert "immutable" in r.headers["cache-control"]
    assert web_client.get("/assets/missing.js").status_code == 404


def test_api_routes_win_and_unknown_api_paths_404(web_client: TestClient):
    assert web_client.get("/api/health").json() == {"status": "ok"}
    r = web_client.get("/api/nope")
    assert r.status_code == 404 and "id=root" not in r.text


def test_does_not_serve_files_outside_the_web_dir(web_client: TestClient):
    r = web_client.get("/%2e%2e/secret.txt")
    assert "nope" not in r.text


def test_missing_build_fails_fast(tmp_path: Path):
    with pytest.raises(RuntimeError, match="index.html"):
        mount_web(FastAPI(), str(tmp_path))
