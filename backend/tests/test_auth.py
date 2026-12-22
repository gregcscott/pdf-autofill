import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import SharedPasswordMiddleware


def make_client() -> TestClient:
    app = FastAPI()
    app.add_middleware(SharedPasswordMiddleware, password="correct horse")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/clinics")
    def clinics() -> list[str]:
        return ["a"]

    @app.get("/fill")
    def page() -> str:
        return "page"

    return TestClient(app)


def basic(credentials: str) -> dict[str, str]:
    return {"Authorization": "Basic " + base64.b64encode(credentials.encode()).decode()}


def test_requests_without_the_password_are_refused():
    client = make_client()
    for path in ("/api/clinics", "/fill", "/"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.headers["www-authenticate"].startswith("Basic ")


def test_the_right_password_with_any_username_is_let_in():
    client = make_client()
    assert client.get("/api/clinics", headers=basic("anyone:correct horse")).json() == ["a"]
    assert client.get("/fill", headers=basic(":correct horse")).status_code == 200


def test_wrong_or_malformed_credentials_are_refused():
    client = make_client()
    for headers in (
        basic("tester:wrong"),
        basic("correct horse"),  # no colon: that's a username, not a password
        {"Authorization": "Basic not-base64!"},
        {"Authorization": "Bearer correct horse"},
    ):
        assert client.get("/api/clinics", headers=headers).status_code == 401


def test_health_check_needs_no_password():
    assert make_client().get("/api/health").json() == {"status": "ok"}
