"""A fleet of independent vehicles that report in turns, evenly spread over the interval."""
import random
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from app.models import TelemetryPacket
from app.simulator.faults import FaultInjector, FaultRates
from app.simulator.tracker import Tracker

# Type allocation codes starting with 00 are reserved for tests: no real device has them
TEST_TAC = "00100100"


def generated_imei(serial: int) -> str:
    """A valid IMEI, Luhn check digit included, that cannot belong to a real device."""
    body = f"{TEST_TAC}{serial:06d}"
    doubled = (int(digit) * (1 + position % 2) for position, digit in enumerate(body))
    return f"{body}{-sum(sum(divmod(value, 10)) for value in doubled) % 10}"


class Fleet:
    def __init__(
        self, imeis: list[str], interval_s: float, seed: str, faults: FaultRates | None = None
    ) -> None:
        self.imeis = imeis
        self.interval_s = interval_s
        self.generated = 0
        self.faults = FaultInjector(faults or FaultRates(), random.Random(f"{seed}/faults"))
        self._trackers = [Tracker(imei, random.Random(f"{seed}/{imei}")) for imei in imeis]

    def __len__(self) -> int:
        return len(self._trackers)

    @property
    def spacing_s(self) -> float:
        """Seconds between one packet of the fleet and the next."""
        return self.interval_s / len(self)

    def report(self, now: datetime) -> list[TelemetryPacket]:
        """The next vehicle in turn moves on one interval and sends what the faults let through."""
        tracker = self._trackers[self.generated % len(self)]
        self.generated += 1
        packet = TelemetryPacket(
            imei=tracker.imei,
            timestamp=now.isoformat(timespec="microseconds").replace("+00:00", "Z"),
            data=tracker.sample(self.interval_s),
        )
        return self.faults.apply(packet)

    def trace(self, start: datetime, packets: int) -> Iterator[TelemetryPacket]:
        """The same stream without waiting: simulated time instead of the clock."""
        start = start.astimezone(UTC)
        for index in range(packets):
            yield from self.report(start + timedelta(seconds=index * self.spacing_s))
