"""Looks for impossible jumps in a trace using only what the packets say."""
import math
import re
from itertools import pairwise

from app.models import TelemetryPacket

LOCATION = re.compile(r"([+-]\d\d\.\d{5})([+-]\d{3}\.\d{5})/")
GPS_ERROR_M = 25


def metres_apart(one: str, other: str) -> float:
    (lat1, lon1), (lat2, lon2) = (
        map(float, LOCATION.fullmatch(text).groups()) for text in (one, other)
    )
    east = (lon2 - lon1) * math.cos(math.radians(lat1))
    return math.hypot(lat2 - lat1, east) * 111_320


def violations(packets: list[TelemetryPacket], interval: float) -> list[str]:
    """One vehicle's packets, in order and ``interval`` seconds apart"""
    room_for_a_stop_or_a_trip = interval > 60
    found = []
    for index, (before, after) in enumerate(pairwise(p.data for p in packets)):

        def check(fine: bool, what: str, index: int = index) -> None:
            if not fine:
                found.append(f"{index}: {what}")

        driven = after.odometer_total - before.odometer_total
        fastest = max(before.speed, after.speed) / 3.6 + 6 * interval
        moved = metres_apart(before.gps_location, after.gps_location)
        check(0 <= driven <= fastest * interval + 1, f"odometer advanced {driven} m")
        check(moved <= driven + GPS_ERROR_M, f"moved {moved:.0f} m but drove {driven} m")
        check(abs(after.speed - before.speed) <= 6 * 3.6 * interval + 1, "speed jumped")
        check(abs(after.engine_temp - before.engine_temp) <= 1 + interval, "temperature jumped")
        burnt = after.fuel_used_gps - before.fuel_used_gps
        check(0 <= burnt <= 40 / 3600 * interval + 0.011, f"burnt {burnt:.2f} L")
        refuelled = after.fuel_level > before.fuel_level
        stopped = not after.ignition_status or room_for_a_stop_or_a_trip
        check(not refuelled or stopped, "refuelled while running")
        check(after.movement_status == (after.speed > 0) or after.speed == 0, "moving at 0 km/h")
        check(len(set(after.obd_faults)) == len(after.obd_faults), "repeated fault code")
        if after.ignition_status:
            check(700 <= after.rpm <= 6000, f"running at {after.rpm} rpm")
        else:
            off = (after.speed, after.rpm, after.engine_load, after.instant_consumption)
            check(off == (0, 0, 0, 0) and not after.movement_status, f"engine off but {off}")
            travelled = before.ignition_status or (room_for_a_stop_or_a_trip and driven > 0)
            check(moved == 0 or travelled, "drifted while parked")
    return found
