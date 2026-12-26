"""The clock of the broadcast, without a network."""
import asyncio
import time
from itertools import pairwise

import pytest

from app.api.stream import Broadcaster
from app.simulator.fleet import Fleet


def test_packets_sent_late_are_dated_when_they_were_due(monkeypatch):
    fleet = Fleet(["001001000000015"], interval_s=0.05, seed="7")
    stamps = []
    monkeypatch.setattr(fleet, "report", lambda now: stamps.append(now) or [])

    async def stall():
        emission = asyncio.create_task(Broadcaster(fleet).run())
        await asyncio.sleep(0.2)
        asyncio.get_running_loop().call_soon(time.sleep, 0.5)
        await asyncio.sleep(0.7)
        emission.cancel()

    asyncio.run(stall())

    gaps = [(after - before).total_seconds() for before, after in pairwise(stamps)]
    assert len(gaps) > 10
    assert gaps == pytest.approx([0.05] * len(gaps), abs=0.01)
