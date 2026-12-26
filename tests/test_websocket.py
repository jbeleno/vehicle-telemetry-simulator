"""Talks to the real server over the network."""
import gc
import json
import time

import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from app.api.stream import Client
from app.models import TelemetryPacket
from tests.conftest import running_server, wait_until
from tests.physics import violations


def test_a_client_receives_the_whole_fleet_and_is_released_on_close(server):
    url, broadcaster = server
    with connect(f"ws://{url}/ws/telemetria") as websocket:
        messages = [websocket.recv(timeout=5) for _ in range(30)]

    packets = [TelemetryPacket.model_validate_json(message) for message in messages]
    by_vehicle = {packet.imei: [] for packet in packets}
    for packet in packets:
        by_vehicle[packet.imei].append(packet)
    assert len(by_vehicle) == 3
    assert all(violations(trace, 0.3) == [] for trace in by_vehicle.values())
    wait_until(lambda: not broadcaster.clients)


def test_every_client_gets_the_same_packets_once(server):
    url, broadcaster = server
    address = f"ws://{url}/ws/telemetria"
    with connect(address) as first, connect(address) as second:
        wait_until(lambda: len(broadcaster.clients) == 2)
        ours = [first.recv(timeout=5) for _ in range(12)]
        theirs = [second.recv(timeout=5) for _ in range(12)]

    assert len(set(ours)) == len(set(theirs)) == 12
    assert len(set(ours) & set(theirs)) >= 9


def test_the_vehicle_keeps_driving_while_nobody_listens(server):
    url, _ = server
    with connect(f"ws://{url}/ws/telemetria") as websocket:
        before = json.loads(websocket.recv(timeout=5))["timestamp"]
    generated = server[1].fleet.generated
    time.sleep(0.5)
    with connect(f"ws://{url}/ws/telemetria") as websocket:
        assert json.loads(websocket.recv(timeout=5))["timestamp"] > before
    assert server[1].fleet.generated >= generated + 4


def test_a_client_that_does_not_read_is_dropped_without_stopping_the_rest():
    with running_server(FLEET_SIZE=2_000, EMIT_INTERVAL=0.1) as (url, broadcaster):
        address = f"ws://{url}/ws/telemetria"
        with (
            connect(address, compression=None, max_queue=None) as reader,
            connect(address, compression=None, max_queue=1) as sleeper,
        ):
            wait_until(lambda: broadcaster.slow_clients == 1, timeout=60)
            assert len(broadcaster.clients) == 1
            wait_until(lambda: sum(isinstance(o, Client) for o in gc.get_objects()) == 1)
            assert reader.recv(timeout=5)
            with pytest.raises(ConnectionClosed) as closed:
                while True:
                    sleeper.recv(timeout=30)
    assert closed.value.rcvd.code == 1013
