"""Faults a real fleet suffers, injected on demand between the devices and the wire."""
import random
from collections import Counter
from dataclasses import dataclass

from app.models import TelemetryPacket

# What a broken sensor looks like: values the schema accepts and physics does not.
# -40 °C is what the ECU reads with the coolant sensor unplugged; 0,0 is a lost GPS fix.
BROKEN_READINGS: tuple[dict[str, object], ...] = (
    {"engine_temp": -40},
    {"fuel_level": 0},
    {"speed": 0},
    {"gps_location": "+00.00000+000.00000/"},
)
BROKEN_PACKETS = (5, 40)
LATE_PACKETS = (1, 3)


@dataclass(frozen=True, slots=True)
class FaultRates:
    """Probability of each fault per packet, from 0 to 1."""

    loss: float = 0.0
    duplicate: float = 0.0
    late: float = 0.0
    sensor: float = 0.0

    def __post_init__(self) -> None:
        for name in ("loss", "duplicate", "late", "sensor"):
            if not 0 <= getattr(self, name) <= 1:
                raise ValueError(f"La tasa de fallo '{name}' debe estar entre 0 y 1")


class FaultInjector:
    def __init__(self, rates: FaultRates, rng: random.Random) -> None:
        self.counts = Counter(lost=0, duplicated=0, late=0, broken_sensor=0)
        self._rates = rates
        self._rng = rng
        self._broken: dict[str, tuple[dict[str, object], int]] = {}
        self._held: dict[str, tuple[TelemetryPacket, int]] = {}

    @property
    def in_transit(self) -> int:
        """Late packets that have not come out yet."""
        return len(self._held)

    def apply(self, packet: TelemetryPacket) -> list[TelemetryPacket]:
        """What reaches the wire when this packet is sent: nothing, itself or more."""
        rng, rates = self._rng, self._rates
        packet = self._break_sensor(packet)
        # While one is late the rest must arrive, or it would not come out of order
        if packet.imei not in self._held:
            if rng.random() < rates.loss:
                self.counts["lost"] += 1
                return []
            if rng.random() < rates.late:
                self.counts["late"] += 1
                self._held[packet.imei] = (packet, rng.randint(*LATE_PACKETS))
                return []
        overdue = self._release(packet.imei)
        if rng.random() < rates.duplicate:
            self.counts["duplicated"] += 1
            return [packet, packet, *overdue]
        return [packet, *overdue]

    def _release(self, imei: str) -> list[TelemetryPacket]:
        """A late packet comes out after one to three newer ones of its own vehicle."""
        if imei not in self._held:
            return []
        packet, wait = self._held[imei]
        if wait > 1:
            self._held[imei] = (packet, wait - 1)
            return []
        del self._held[imei]
        return [packet]

    def _break_sensor(self, packet: TelemetryPacket) -> TelemetryPacket:
        imei = packet.imei
        if imei not in self._broken:
            if self._rng.random() >= self._rates.sensor:
                return packet
            reading = self._rng.choice(BROKEN_READINGS)
            self._broken[imei] = (reading, self._rng.randint(*BROKEN_PACKETS))
        reading, left = self._broken[imei]
        if left > 1:
            self._broken[imei] = (reading, left - 1)
        else:
            del self._broken[imei]
        self.counts["broken_sensor"] += 1
        return packet.model_copy(update={"data": packet.data.model_copy(update=reading)})
