"""Starts the real server on a free port and talks to it over the network."""

import json
import socket
import threading
import time
import urllib.request

import pytest
import uvicorn
from websockets.sync.client import connect

from app.api.websocket import manager
from app.main import app
from app.models import TelemetryPacket


@pytest.fixture(scope="module")
def server_url():
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()

    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "the server did not start"
        time.sleep(0.05)

    yield f"127.0.0.1:{port}"

    server.should_exit = True
    thread.join(timeout=10)


def wait_until(condition):
    deadline = time.monotonic() + 8
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.05)


def test_health_answers_over_http(server_url):
    with urllib.request.urlopen(f"http://{server_url}/health", timeout=5) as response:
        body = json.load(response)

    assert body["status"] == "healthy"
    assert body["imei_config"]["configured_imeis"] == 1


def test_client_receives_a_valid_packet_and_is_released_on_close(server_url):
    with connect(f"ws://{server_url}/ws/telemetria") as websocket:
        packet = TelemetryPacket.model_validate_json(websocket.recv(timeout=5))

    assert packet.imei == "352099001761481"
    wait_until(lambda: not manager.active_connections)
    assert manager.broadcast_task is None


def test_reconnecting_does_not_leave_a_second_broadcast_running(server_url):
    url = f"ws://{server_url}/ws/telemetria"
    with connect(url) as first, connect(url) as second:
        first.recv(timeout=5)
        wait_until(lambda: len(manager.active_connections) == 2)
        first.close()
        wait_until(lambda: len(manager.active_connections) == 1)
        second.close()
        wait_until(lambda: not manager.active_connections)

    with connect(url) as third:
        third.recv(timeout=5)
        # One broadcast sends a single packet every 5 seconds
        with pytest.raises(TimeoutError):
            third.recv(timeout=4)
        assert third.recv(timeout=3)
        with pytest.raises(TimeoutError):
            third.recv(timeout=2)
