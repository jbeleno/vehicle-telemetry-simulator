import random
from datetime import UTC, datetime
from itertools import pairwise
from statistics import mean, median

import pytest

from app.simulator.engine import Engine
from app.simulator.fleet import Fleet, generated_imei
from app.simulator.route import METRES_PER_DEGREE, ROAM_RADIUS_M, Route
from app.simulator.tracker import Tracker
from tests.physics import violations

START = datetime(2026, 1, 1, 6, tzinfo=UTC)
INTERVAL = 5
VEHICLES = 20


@pytest.fixture(scope="module")
def traces():
    """Four hours of twenty vehicles, split by vehicle"""
    fleet = Fleet([generated_imei(n) for n in range(VEHICLES)], INTERVAL, "physics")
    packets = list(fleet.trace(START, VEHICLES * 4 * 3600 // INTERVAL))
    return [packets[n::VEHICLES] for n in range(VEHICLES)]


def test_no_vehicle_ever_makes_an_impossible_jump(traces):
    for trace in traces:
        assert violations(trace, INTERVAL) == []


def test_the_fleet_drives_like_real_cars(traces):
    """Ranges from the Vehicle Energy Dataset; see docs/modelo.md"""
    running = [p.data for trace in traces for p in trace if p.data.ignition_status]
    moving = [d for d in running if d.speed >= 3]
    kilometres = sum(t[-1].data.odometer_total - t[0].data.odometer_total for t in traces) / 1000
    litres = sum(t[-1].data.fuel_used_gps - t[0].data.fuel_used_gps for t in traces)

    assert 0.6 < len(moving) / len(running) < 0.95
    assert 30 < median(d.speed for d in moving) < 60
    assert 6 < litres / kilometres * 100 < 11
    assert 25 < mean(d.engine_load for d in moving) < 45
    assert 0.5 < median(d.instant_consumption for d in running if d.speed == 0) < 1.5
    assert all(d.engine_temp < 105 for d in running)


def test_harsh_driving_is_the_exception_and_goes_over_the_threshold(traces):
    data = [p.data for trace in traces for p in trace]
    harsh = [d for d in data if d.event_type]

    assert 0 < len(harsh) < len(data) * 0.05
    assert all(d.event_g_value >= 25 for d in harsh)


def test_braking_stays_human_however_short_the_interval():
    fleet = Fleet([generated_imei(n) for n in range(5)], 0.1, "short")

    peaks = [p.data.event_g_value for p in fleet.trace(START, 5 * 10 * 1200)]

    assert max(peaks) <= 40


def test_the_trip_odometer_restarts_with_every_trip(traces):
    trips = [p.data.odometer_trip for p in traces[0]]

    assert sum(after < before for before, after in pairwise(trips)) >= 2


def test_a_cold_engine_warms_up_in_minutes_and_stays_there():
    engine = Engine(ambient_c=15, coolant_c=15, running=True)
    for _ in range(15 * 60):
        engine.step(50, 6_000, 1)
    assert 85 < engine.coolant_c < 98

    engine.stop()
    for _ in range(3600):
        engine.step(0, 0, 1)
    assert 40 < engine.coolant_c < 75
    assert engine.fuel_lph == 0


def test_a_steeper_demand_needs_more_revs_load_and_fuel():
    calm, hard = Engine(15, 90, running=True), Engine(15, 90, running=True)
    calm.step(60, 4_000, 1)
    hard.step(60, 40_000, 1)

    assert hard.rpm > calm.rpm
    assert hard.load_pct > calm.load_pct
    assert hard.fuel_lph > calm.fuel_lph


def test_a_route_never_strays_far_from_home():
    route = Route(random.Random(3), (4.6, -74.08))
    farthest = 0.0
    for _ in range(100_000):
        route.advance(10)
        farthest = max(farthest, abs(route.lat - 4.6) * METRES_PER_DEGREE)

    assert farthest < ROAM_RADIUS_M * 1.6


@pytest.mark.parametrize(
    ("position", "expected"),
    [((-0.5, -74.08175), "-00.50000-074.08175/"), ((48.8577, 2.295), "+48.85770+002.29500/")],
)
def test_positions_follow_iso_6709_in_every_hemisphere(position, expected):
    tracker = Tracker("352099001761481", random.Random(1))
    tracker.vehicle.route.lat, tracker.vehicle.route.lon = position
    tracker._gps_error = [0, 0]

    assert tracker._position() == expected
