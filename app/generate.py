"""
Escribe una traza en NDJSON sin esperar al reloj: la misma semilla da siempre los mismos bytes

    uv run python -m app.generate --vehiculos 50 --minutos 60 --semilla 7 > traza.ndjson
"""
import argparse
import os
import sys
from datetime import datetime

from app.simulator.faults import FaultRates
from app.simulator.fleet import Fleet, generated_imei


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.generate",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--vehiculos", type=_positive_int, default=1)
    parser.add_argument("--minutos", type=_positive_float, default=60.0)
    parser.add_argument("--intervalo", type=_positive_float, default=5.0, help="segundos")
    parser.add_argument("--semilla", default="0")
    parser.add_argument(
        "--inicio", type=datetime.fromisoformat, default="2026-01-01T06:00:00Z",
        help="ISO 8601 con zona (%(default)s)",
    )
    for option, meaning in (
        ("perdida", "paquetes que no llegan"),
        ("duplicado", "paquetes repetidos"),
        ("tarde", "paquetes que llegan desordenados"),
        ("sensor", "averías de un sensor"),
    ):
        parser.add_argument(f"--{option}", type=float, default=0.0, metavar="0-1", help=meaning)
    options = parser.parse_args(argv)
    if options.inicio.tzinfo is None:
        parser.error("--inicio necesita zona horaria, por ejemplo 2026-01-01T06:00:00Z")
    try:
        options.fallos = FaultRates(
            options.perdida, options.duplicado, options.tarde, options.sensor
        )
    except ValueError as error:
        parser.error(str(error))
    return options


def main(argv: list[str] | None = None) -> None:
    options = parse_args(argv)
    imeis = [generated_imei(serial) for serial in range(1, options.vehiculos + 1)]
    fleet = Fleet(imeis, options.intervalo, options.semilla, options.fallos)
    packets = round(options.minutos * 60 / fleet.spacing_s)
    written = 0
    for packet in fleet.trace(options.inicio, packets):
        sys.stdout.write(packet.model_dump_json() + "\n")
        written += 1
    faults = ", ".join(f"{name}={count}" for name, count in fleet.faults.counts.items())
    print(
        f"{fleet.generated} paquetes generados, {written} escritos ({faults}, "
        f"in_transit={fleet.faults.in_transit})",
        file=sys.stderr,
    )


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("debe ser mayor que 0")
    return value


def _positive_float(text: str) -> float:
    value = float(text)
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError("debe ser mayor que 0")
    return value


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:  # the reader, `head` for example, already has enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
