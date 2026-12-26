"""
Cliente de consola: muestra los paquetes que llegan o mide el flujo como lo vería un consumidor
"""
import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from datetime import datetime
from typing import Any

import websockets


def describe(packet: dict[str, Any]) -> str:
    data = packet["data"]
    state = "en marcha" if data["ignition_status"] else "apagado"
    faults = ", ".join(data["obd_faults"]) or "ninguna"
    return (
        f"{packet['timestamp']}  {packet['imei']}  {state:<9}  {data['speed']:>3} km/h  "
        f"{data['rpm']:>4} rpm  {data['engine_temp']:>3} °C  "
        f"combustible {data['fuel_level']:>3} %  fallas: {faults}  {data['gps_location']}"
    )


async def show(url: str, count: int) -> None:
    async with websockets.connect(url) as websocket:
        for _ in range(count):
            print(describe(json.loads(await websocket.recv())))


async def measure(url: str, seconds: float) -> None:
    """Counts duplicates and disorder by IMEI and timestamp, as an ingestion system would"""
    seen: set[tuple[str, str]] = set()
    newest: dict[str, str] = {}
    counts: Counter[str] = Counter()
    delays: list[float] = []
    async with websockets.connect(url, max_queue=None) as websocket:
        start = time.monotonic()
        while (left := start + seconds - time.monotonic()) > 0:
            try:
                packet = json.loads(await asyncio.wait_for(websocket.recv(), left))
            except TimeoutError:
                break
            imei, stamp = packet["imei"], packet["timestamp"]
            delays.append(time.time() - datetime.fromisoformat(stamp).timestamp())
            counts["duplicados"] += (imei, stamp) in seen
            counts["desordenados"] += stamp < newest.get(imei, "")
            seen.add((imei, stamp))
            newest[imei] = max(stamp, newest.get(imei, ""))
    delays.sort()
    rate = len(delays) / seconds
    print(f"{len(delays)} paquetes de {len(newest)} vehículos: {rate:.1f} por segundo")
    print(f"duplicados: {counts['duplicados']}, desordenados: {counts['desordenados']}")
    if delays:
        p50, p95 = (delays[int(len(delays) * share)] * 1000 for share in (0.5, 0.95))
        print(f"retraso desde que le tocaba salir: p50 {p50:.1f} ms, p95 {p95:.1f} ms")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="ws://localhost:8003/ws/telemetria")
    parser.add_argument("--paquetes", type=int, default=5, help="cuántos paquetes mostrar")
    parser.add_argument("--medir", type=float, metavar="SEGUNDOS", help="mide en vez de mostrar")
    options = parser.parse_args()
    try:
        if options.medir:
            asyncio.run(measure(options.url, options.medir))
        else:
            asyncio.run(show(options.url, options.paquetes))
    except OSError:
        sys.exit(f"No hay nadie escuchando en {options.url}: ¿está arrancado el servicio?")
    except websockets.ConnectionClosed as error:
        sys.exit(f"El servicio cerró la conexión: {error}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
