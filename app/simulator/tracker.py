"""The telematics device: turns a vehicle's real state into what a tracker reports."""
import math
import random

from app.models import TelemetryData
from app.simulator.route import METRES_PER_DEGREE
from app.simulator.vehicle import GRAVITY, TANK_L, Vehicle

BOGOTA = (4.60971, -74.08175)
SPREAD_M = 5_000.0

# Harsh-driving thresholds in m/s², the defaults of Teltonika's FMC family
HARSH = {1: 2.5, 2: 2.7, 3: 3.4}

GPS_SIGMA_M = 2.5
GPS_CORRELATION_S = 30.0

OBD_FAULTS = (
    "P0135", "P0171", "P0174", "P0300", "P0301", "P0302", "P0303", "P0304",
    "P0420", "U0100", "U0101", "B0001", "B0002",
)
NEW_FAULT_PER_HOUR = 0.05
REPAIR_PER_TRIP = 0.1

OIL_SERVICE_M = 10_000_000


class Tracker:
    def __init__(self, imei: str, rng: random.Random) -> None:
        self.imei = imei
        self.vehicle = Vehicle(rng, _somewhere_near(BOGOTA, rng))
        self._rng = rng
        self._gps_error = [rng.gauss(0, GPS_SIGMA_M), rng.gauss(0, GPS_SIGMA_M)]
        self._gsm = rng.choice((3, 4, 4, 5, 5))
        self._faults = rng.sample(OBD_FAULTS, rng.choices((0, 1, 2), (85, 12, 3))[0])

    def sample(self, elapsed_s: float) -> TelemetryData:
        """Let ``elapsed_s`` go by and report, in steps no longer than a second."""
        steps = max(1, math.ceil(elapsed_s))
        dt = elapsed_s / steps
        peaks = {1: 0.0, 2: 0.0, 3: 0.0}
        vehicle = self.vehicle
        was_running = vehicle.engine.running
        for _ in range(steps):
            vehicle.step(dt)
            peaks[1] = max(peaks[1], vehicle.acceleration)
            peaks[2] = max(peaks[2], -vehicle.acceleration)
            peaks[3] = max(peaks[3], vehicle.lateral)
        self._drift(elapsed_s, started=vehicle.engine.running and not was_running)
        return self._report(peaks)

    def _report(self, peaks: dict[int, float]) -> TelemetryData:
        vehicle, engine = self.vehicle, self.vehicle.engine
        harshest = max(peaks, key=lambda kind: peaks[kind] / HARSH[kind])
        return TelemetryData(
            ignition_status=int(engine.running),
            movement_status=int(vehicle.speed_ms > 0),
            speed=round(vehicle.speed_kmh),
            gps_location=self._position(),
            gsm_signal=self._gsm,
            rpm=round(engine.rpm),
            engine_temp=round(engine.coolant_c),
            engine_load=round(engine.load_pct),
            oil_level=round(100 - 30 * (vehicle.odometer_m % OIL_SERVICE_M) / OIL_SERVICE_M),
            fuel_level=int(100 * vehicle.fuel_l / TANK_L),
            fuel_used_gps=round(vehicle.fuel_used_l, 2),
            instant_consumption=round(engine.fuel_lph, 1),
            obd_faults=list(self._faults),
            odometer_total=int(vehicle.odometer_m),
            odometer_trip=int(vehicle.trip_m),
            event_type=harshest if peaks[harshest] >= HARSH[harshest] else None,
            event_g_value=round(100 * peaks[harshest] / GRAVITY),
        )

    def _position(self) -> str:
        """ISO 6709: two integer digits for the latitude and three for the longitude."""
        route = self.vehicle.route
        north, east = self._gps_error
        lat = route.lat + north / METRES_PER_DEGREE
        lon = route.lon + east / (METRES_PER_DEGREE * math.cos(math.radians(route.lat)))
        return f"{lat:+09.5f}{lon:+010.5f}/"

    def _drift(self, elapsed_s: float, *, started: bool) -> None:
        """Slow changes that belong to the device: GPS error, coverage and stored faults."""
        rng = self._rng
        if self.vehicle.speed_ms > 0:  # trackers freeze the position while parked
            keep = math.exp(-elapsed_s / GPS_CORRELATION_S)
            noise = GPS_SIGMA_M * math.sqrt(1 - keep * keep)
            self._gps_error = [error * keep + rng.gauss(0, noise) for error in self._gps_error]
            if rng.random() < 0.08:
                self._gsm = min(5, max(1, self._gsm + rng.choice((-1, 1, 1))))
        if not self.vehicle.engine.running:
            return
        if self._faults and started and rng.random() < REPAIR_PER_TRIP:
            self._faults.clear()
        if rng.random() < NEW_FAULT_PER_HOUR * elapsed_s / 3600:
            fault = rng.choice(OBD_FAULTS)
            if fault not in self._faults:
                self._faults.append(fault)


def _somewhere_near(centre: tuple[float, float], rng: random.Random) -> tuple[float, float]:
    distance = SPREAD_M * math.sqrt(rng.random()) / METRES_PER_DEGREE
    bearing = rng.uniform(0, math.tau)
    lat = centre[0] + distance * math.cos(bearing)
    return lat, centre[1] + distance * math.sin(bearing) / math.cos(math.radians(lat))
