from collections import Counter
from datetime import UTC, datetime

import pytest

from app.simulator.faults import FaultRates
from app.simulator.fleet import Fleet, generated_imei
from tests.physics import violations

START = datetime(2026, 1, 1, 6, tzinfo=UTC)
PACKETS = 20_000


def run(**rates):
    fleet = Fleet([generated_imei(n) for n in range(10)], 5, "7", FaultRates(**rates))
    return fleet, list(fleet.trace(START, PACKETS))


def key(packet):
    return packet.imei, packet.timestamp


def test_without_rates_nothing_is_touched():
    fleet, packets = run()

    assert len(packets) == PACKETS
    assert not any(fleet.faults.counts.values())


def test_every_packet_can_be_accounted_for():
    fleet, packets = run(loss=0.02, duplicate=0.03, late=0.04)
    counts, copies = fleet.faults.counts, Counter(map(key, packets))

    assert len(copies) == PACKETS - counts["lost"] - fleet.faults.in_transit
    assert sum(copies.values()) - len(copies) == counts["duplicated"]
    for name, rate in (("lost", 0.02), ("duplicated", 0.03), ("late", 0.04)):
        assert counts[name] == pytest.approx(PACKETS * rate, rel=0.2)


def test_late_packets_come_after_newer_ones_of_their_own_vehicle():
    fleet, packets = run(late=0.05)
    newest, late = {}, 0
    for packet in packets:
        late += packet.timestamp < newest.get(packet.imei, "")
        newest[packet.imei] = max(packet.timestamp, newest.get(packet.imei, ""))

    assert late == fleet.faults.counts["late"] - fleet.faults.in_transit > 0


def test_a_broken_sensor_stays_broken_for_a_while_and_breaks_the_physics():
    fleet, packets = run(sensor=0.002)
    unplugged = next(p for p in packets if p.data.engine_temp == -40)
    one_vehicle = [p for p in packets if p.imei == unplugged.imei]

    assert fleet.faults.counts["broken_sensor"] > 5
    assert violations(one_vehicle, 5)


def test_rates_out_of_range_are_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        FaultRates(duplicate=1.5)
