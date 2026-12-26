from datetime import UTC, datetime, timedelta
from itertools import pairwise

from app.simulator.faults import FaultRates
from app.simulator.fleet import Fleet, generated_imei

START = datetime(2026, 1, 1, 6, tzinfo=UTC)
IMEIS = [generated_imei(serial) for serial in range(1, 6)]


def trace(imeis=IMEIS, seed="7", packets=500, faults=None):
    return list(Fleet(imeis, 5, seed, faults).trace(START, packets))


def test_the_same_seed_gives_the_same_bytes_faults_included():
    faults = FaultRates(loss=0.05, duplicate=0.05, late=0.05, sensor=0.01)

    first, second = ([p.model_dump_json() for p in trace(faults=faults)] for _ in range(2))

    assert first == second
    assert first != [p.model_dump_json() for p in trace(seed="8", faults=faults)]


def test_vehicles_take_turns_evenly_spread_over_the_interval():
    packets = trace(packets=10)

    assert [p.imei for p in packets] == IMEIS * 2
    stamps = [datetime.fromisoformat(p.timestamp) for p in packets]
    assert {b - a for a, b in pairwise(stamps)} == {timedelta(seconds=1)}


def test_each_imei_is_its_own_vehicle_whatever_the_size_of_the_fleet():
    alone = [p.data for p in trace(imeis=IMEIS[:1], packets=100)]
    together = [p.data for p in trace(packets=500) if p.imei == IMEIS[0]]
    neighbour = [p.data for p in trace(packets=500) if p.imei == IMEIS[1]]

    assert alone == together
    assert alone != neighbour


def test_generated_imeis_pass_the_luhn_check():
    for imei in IMEIS:
        digits = [int(d) * (1 + i % 2) for i, d in enumerate(reversed(imei))]
        assert len(imei) == 15
        assert sum(sum(divmod(d, 10)) for d in digits) % 10 == 0
