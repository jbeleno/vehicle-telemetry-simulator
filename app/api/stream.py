"""Live broadcast of a fleet over WebSocket, one bounded queue per client."""
import asyncio
import logging
import math
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from fastapi import WebSocket, WebSocketDisconnect, status

from app.simulator.fleet import Fleet

logger = logging.getLogger(__name__)

# How far a client may fall behind before it is disconnected; a packet takes about 600 bytes
MAX_CLIENT_LAG_S = 10.0
MIN_QUEUE, MAX_QUEUE = 100, 20_000
PACKETS_PER_TURN = 50
SHORTEST_PAUSE_S = 0.005


@dataclass(eq=False, slots=True)
class Client:
    queue: asyncio.Queue[str]
    too_slow: asyncio.Event = field(default_factory=asyncio.Event)


class Broadcaster:
    def __init__(self, fleet: Fleet) -> None:
        self.fleet = fleet
        self.clients: set[Client] = set()
        self.published = 0
        self.slow_clients = 0
        self.behind = 0
        lag = math.ceil(MAX_CLIENT_LAG_S / fleet.spacing_s)
        self._queue_size = min(MAX_QUEUE, max(MIN_QUEUE, lag))

    async def run(self) -> None:
        """Send every packet at its turn; if the machine cannot keep up, ``behind`` grows."""
        clock = asyncio.get_running_loop().time
        spacing, start, sent = self.fleet.spacing_s, clock(), 0
        while True:
            due = int((clock() - start) / spacing) + 1
            for _ in range(min(due - sent, PACKETS_PER_TURN)):
                self._send_next(late_s=clock() - start - sent * spacing)
                sent += 1
            self.behind = due - sent
            pause = start + sent * spacing - clock()
            await asyncio.sleep(max(pause, SHORTEST_PAUSE_S) if pause > 0 else 0)

    async def serve(self, websocket: WebSocket) -> None:
        """Keep one client fed until it leaves or stops reading."""
        await websocket.accept()
        if await self._feed(websocket):
            # Waits until the client reads or goes away, which may be never
            with suppress(WebSocketDisconnect):
                await websocket.close(status.WS_1013_TRY_AGAIN_LATER, "El cliente no lee a tiempo")

    async def _feed(self, websocket: WebSocket) -> bool:
        """Whether it ended because the client was too slow. Its queue is not kept after that."""
        client = Client(asyncio.Queue(self._queue_size))
        self.clients.add(client)
        logger.info("Cliente conectado. Total: %d", len(self.clients))
        tasks = [
            asyncio.create_task(_send_queue(websocket, client.queue)),
            asyncio.create_task(_read_until_closed(websocket)),
            asyncio.create_task(client.too_slow.wait()),
        ]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            self.clients.discard(client)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            logger.info("Cliente desconectado. Total: %d", len(self.clients))
        return client.too_slow.is_set()

    def _send_next(self, late_s: float) -> None:
        """Dated when it was due: the vehicle has only moved on until then."""
        for packet in self.fleet.report(datetime.now(UTC) - timedelta(seconds=late_s)):
            self.published += 1
            if self.clients:
                self._deliver(packet.model_dump_json())

    def _deliver(self, message: str) -> None:
        for client in list(self.clients):
            try:
                client.queue.put_nowait(message)
            except asyncio.QueueFull:
                self.clients.discard(client)
                self.slow_clients += 1
                client.too_slow.set()
                logger.warning("Cliente lento: %d paquetes sin leer", client.queue.qsize())


async def _send_queue(websocket: WebSocket, queue: asyncio.Queue[str]) -> None:
    while True:
        await websocket.send_text(await queue.get())


async def _read_until_closed(websocket: WebSocket) -> None:
    """Clients have nothing to say, but reading is what notices that they left."""
    try:
        while True:
            await websocket.receive()
    except (WebSocketDisconnect, RuntimeError):
        return
