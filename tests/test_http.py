import json
import urllib.request

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        yield client


def test_root_points_to_the_websocket_the_docs_and_the_panel(client):
    body = client.get("/").json()

    assert body["websocket_endpoint"] == "/ws/telemetria"
    assert client.get(body["documentation"]).status_code == 200
    assert client.get(body["panel"]).status_code == 200


def test_health_answers_over_http(server):
    url, _ = server
    with urllib.request.urlopen(f"http://{url}/health", timeout=5) as response:
        body = json.load(response)

    assert body["status"] == "healthy"
    assert body["imei_config"]["configured_imeis"] == 1
    assert body["imei_config"]["imeis_preview"][0] == "352099001761481"


def test_health_fails_once_the_emission_dies(monkeypatch):
    app = create_app(Settings(_env_file=None, EMIT_INTERVAL=0.1))

    def explode(_now):
        raise RuntimeError("boom")

    monkeypatch.setattr(app.state.broadcaster.fleet, "report", explode)
    with pytest.raises(RuntimeError, match="boom"), TestClient(app) as client:
        while not app.state.emission.done():
            client.get("/health")
        response = client.get("/health")
        assert response.status_code == 503
        assert response.json()["status"] == "unhealthy"


def test_stats_tell_what_was_simulated(client):
    body = client.get("/stats").json()

    assert body["vehicles"] == 1
    assert body["packets"]["generated"] >= 1
    assert body["packets"]["lost"] == 0
