"""One vehicle: a driver, a route and an engine advancing together in time.

The driver follows Gipps' rule: accelerate towards the speed they like, but never
go faster than what still lets them brake comfortably for what comes next.
"""
import math
import random
from dataclasses import dataclass

from app.simulator.engine import Engine, available_power_w
from app.simulator.route import Route, Segment

GRAVITY = 9.81
MASS_KG = 1_350.0
ROLLING_RESISTANCE = 0.012
DRAG = 0.5 * 0.9 * 0.68  # half the air density at Bogotá's altitude times CdA
DRIVELINE_EFFICIENCY = 0.92
HARDEST_BRAKING = 6.0
TANK_L = 50.0
LITRES_PER_KM = 0.073


@dataclass(frozen=True, slots=True)
class Driver:
    acceleration: float
    braking: float
    cornering: float
    haste: float

    @classmethod
    def random(cls, rng: random.Random) -> "Driver":
        temper = rng.triangular(0, 1, 0.25)  # most drivers are calm
        return cls(
            acceleration=0.9 + 1.6 * temper,
            braking=1.0 + 1.8 * temper,
            cornering=1.8 + 1.8 * temper,
            haste=0.88 + 0.22 * temper,
        )

    def cruise_speed(self, segment: Segment) -> float:
        speed = segment.limit_ms * self.haste
        if segment.curvature:
            speed = min(speed, math.sqrt(self.cornering / abs(segment.curvature)))
        return speed


class Vehicle:
    """Physical truth of a vehicle, before any device measures it."""

    def __init__(self, rng: random.Random, home: tuple[float, float]) -> None:
        self._rng = rng
        self.driver = Driver.random(rng)
        self.route = Route(rng, home)
        ambient = rng.uniform(12, 20)
        self.engine = Engine(ambient_c=ambient, coolant_c=rng.uniform(ambient, 85))
        self.speed_ms = 0.0
        self.acceleration = 0.0
        self.lateral = 0.0
        self.odometer_m = rng.uniform(2e6, 9e7)
        self.trip_m = 0.0
        self.fuel_l = TANK_L * rng.uniform(0.25, 1.0)
        self.fuel_used_l = self.odometer_m / 1_000 * LITRES_PER_KM
        self._trip_length_m = 0.0
        self._waiting_s = 0.0
        if rng.random() < 0.75:
            self._start_trip()
        else:
            self._waiting_s = rng.uniform(0, 600)

    @property
    def speed_kmh(self) -> float:
        return self.speed_ms * 3.6

    def step(self, dt: float) -> None:
        if self._waiting_s > 0:
            self._waiting_s -= dt
            self._roll(0.0, dt)
        elif not self.engine.running:
            self._start_trip()
            self._roll(0.0, dt)
        else:
            self._roll(self._choose_speed(dt), dt)
            if self.speed_ms == 0:
                self._arrive()

    def _choose_speed(self, dt: float) -> float:
        driver, route = self.driver, self.route
        cruise = driver.cruise_speed(route.segment)
        eagerness = 1.0 - (self.speed_ms / cruise) ** 4
        wanted = self.speed_ms + (driver.acceleration * eagerness + self._rng.gauss(0, 0.12)) * dt

        exit_speed = 0.0 if route.segment.stop_s else driver.cruise_speed(route.upcoming)
        braking = driver.braking
        half = braking * dt / 2
        room = half * half + 2 * braking * (route.remaining_m - self.speed_ms * dt / 2)
        safe = math.sqrt(max(0.0, room + exit_speed * exit_speed)) - half

        speed = min(wanted, safe, self._power_limit(dt))
        if exit_speed == 0 and speed < max(0.15, dt / 2) and route.remaining_m < 1:
            return 0.0
        return max(speed, self.speed_ms - HARDEST_BRAKING * dt, 0.1)

    def _power_limit(self, dt: float) -> float:
        """Speed the engine can reach within ``dt`` flat out."""
        spare = 0.8 * available_power_w(5_500) * dt
        return math.sqrt(self.speed_ms * self.speed_ms + 2 * spare / MASS_KG)

    def _roll(self, speed: float, dt: float) -> None:
        mean = (self.speed_ms + speed) / 2
        self.acceleration = (speed - self.speed_ms) / dt
        self.lateral = mean * mean * abs(self.route.segment.curvature)
        self.speed_ms = speed
        force = MASS_KG * (self.acceleration + GRAVITY * ROLLING_RESISTANCE) + DRAG * mean * mean
        traction = force * mean
        if traction > 0:
            traction /= DRIVELINE_EFFICIENCY
        self.engine.step(mean * 3.6, traction, dt)

        distance = mean * dt
        self.route.advance(distance)
        self.odometer_m += distance
        self.trip_m += distance
        burnt = self.engine.fuel_lph * dt / 3600
        self.fuel_l -= burnt
        self.fuel_used_l += burnt

    def _start_trip(self) -> None:
        self.engine.running = True
        self.trip_m = 0.0
        self._trip_length_m = self._rng.uniform(2_000, 12_000)
        self._waiting_s = self._rng.uniform(3, 15)

    def _arrive(self) -> None:
        """Standing at the end of a segment: either a red light or the end of the trip."""
        self._waiting_s = self.route.segment.stop_s
        self.route.next_segment()
        if self.trip_m >= self._trip_length_m:
            self.engine.stop()
            self._waiting_s = self._rng.uniform(180, 1_200)
            if self.fuel_l < TANK_L * 0.2:
                self.fuel_l = TANK_L
