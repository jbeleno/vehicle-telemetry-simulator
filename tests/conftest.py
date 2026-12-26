import os
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
import uvicorn

os.environ["DEVICE_IMEI"] = "352099001761481"

from app.config import Settings
from app.main import create_app


@contextmanager
def running_server(**options) -> Iterator[tuple[str, object]]:
    """The real server on a free port, with its broadcaster at hand"""
    app = create_app(Settings(_env_file=None, **options))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    wait_until(lambda: server.started)
    try:
        yield f"127.0.0.1:{listener.getsockname()[1]}", app.state.broadcaster
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def wait_until(condition, timeout: float = 8) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


@pytest.fixture(scope="module")
def server():
    with running_server(FLEET_SIZE=3, EMIT_INTERVAL=0.3, SEED="7") as running:
        yield running
