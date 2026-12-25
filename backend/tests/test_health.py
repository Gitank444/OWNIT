from fastapi.testclient import TestClient

from ownit.api.app import create_app


def test_health() -> None:
    client = TestClient(create_app(), base_url="http://127.0.0.1:8321")
    assert client.get("/api/health").json()["status"] == "ok"
