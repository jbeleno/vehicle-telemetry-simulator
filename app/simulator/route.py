"""A made-up street network: straights, bends and corners that a car can drive.

A route is an endless chain of segments of constant curvature. A corner is just a
short segment with a tight radius, so heading and position never jump.
"""
import math
import random
from dataclasses import dataclass, field

METRES_PER_DEGREE = 111_320.0
ROAM_RADIUS_M = 6_000.0


@dataclass(frozen=True, slots=True)
class Segment:
    length_m: float
    limit_ms: float
    curvature: float = 0.0  # 1/radius; positive turns right
    stop_s: float = 0.0  # seconds waiting at the end, for lights and crossings


@dataclass(slots=True)
class Route:
    rng: random.Random
    home: tuple[float, float]
    lat: float = 0.0
    lon: float = 0.0
    heading: float = 0.0  # radians clockwise from north
    remaining_m: float = 0.0
    segment: Segment = field(init=False)
    upcoming: Segment = field(init=False)
    _planned: list[Segment] = field(default_factory=list)
    _planned_heading: float = 0.0  # the heading once everything planned is driven

    def __post_init__(self) -> None:
        self.lat, self.lon = self.home
        self.heading = self._planned_heading = self.rng.uniform(0, math.tau)
        self.segment = self._plan()
        self.upcoming = self._plan()
        self.remaining_m = self.segment.length_m

    def advance(self, distance_m: float) -> None:
        """Move along the route, carrying whatever is left over into the next segment."""
        while distance_m > 0:
            stretch = min(distance_m, self.remaining_m)
            turned = stretch * self.segment.curvature
            self._move(stretch, self.heading + turned / 2)
            self.heading = (self.heading + turned) % math.tau
            self.remaining_m -= stretch
            distance_m -= stretch
            if distance_m > 0:
                self.next_segment()

    def next_segment(self) -> None:
        self.segment, self.upcoming = self.upcoming, self._plan()
        self.remaining_m = self.segment.length_m

    def _move(self, distance_m: float, bearing: float) -> None:
        self.lat += distance_m * math.cos(bearing) / METRES_PER_DEGREE
        self.lon += (
            distance_m * math.sin(bearing) / (METRES_PER_DEGREE * math.cos(math.radians(self.lat)))
        )

    def _plan(self) -> Segment:
        if not self._planned:
            self._planned = self._next_block()
        return self._planned.pop(0)

    def _next_block(self) -> list[Segment]:
        rng = self.rng
        if rng.random() < 0.25:  # arterial road
            length, limit = rng.uniform(400, 1_200), rng.choice((60, 70, 80)) / 3.6
        else:  # street
            length, limit = rng.uniform(80, 350), rng.choice((30, 40, 50)) / 3.6
        bend = rng.uniform(-1, 1) / 250.0 if rng.random() < 0.4 else 0.0
        stop = rng.uniform(5, 75) if rng.random() < 0.45 else 0.0
        block = [Segment(length, limit, bend, stop)]
        self._planned_heading += length * bend
        turn = self._choose_turn()
        if turn:
            radius = rng.uniform(8, 16)
            block.append(Segment(radius * math.pi / 2, limit, turn / radius))
            self._planned_heading += turn * math.pi / 2
        return block

    def _choose_turn(self) -> int:
        """-1 left, 0 straight on, 1 right; always towards home once too far from it."""
        north = (self.home[0] - self.lat) * METRES_PER_DEGREE
        east = (self.home[1] - self.lon) * METRES_PER_DEGREE * math.cos(math.radians(self.lat))
        if math.hypot(north, east) < ROAM_RADIUS_M:
            return self.rng.choices((-1, 0, 1), (22, 56, 22))[0]
        off_course = math.remainder(math.atan2(east, north) - self._planned_heading, math.tau)
        if abs(off_course) < math.pi / 4:
            return 0
        return 1 if off_course > 0 else -1
