from fastapi.testclient import TestClient

from app.main import app


def test_root_points_to_the_websocket_and_docs():
    with TestClient(app) as client:
        body = client.get("/").json()

    assert body["websocket_endpoint"] == "/ws/telemetria"
    assert body["documentation"] == "/docs"


def test_docs_are_served():
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 200
