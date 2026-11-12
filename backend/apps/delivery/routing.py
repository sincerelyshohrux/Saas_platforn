"""Stop ordering (pure): greedy nearest neighbour on straight-line (haversine) distance."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

EARTH_KM = 6371.0088


@dataclass(frozen=True)
class Point:
    key: object
    latitude: float | None
    longitude: float | None


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(h))


def nearest_neighbour(start: tuple[float, float] | None, points: Sequence[Point]) -> list[object]:
    """Visit order from `start`. Points without coordinates go last, in their given order.

    Without a start (shop has no location) the first located point opens the route.
    """
    located = [p for p in points if p.latitude is not None and p.longitude is not None]
    unknown = [p.key for p in points if p.latitude is None or p.longitude is None]
    route: list[object] = []
    current = start
    remaining = list(located)
    while remaining:
        if current is None:
            nxt = remaining[0]
        else:
            nxt = min(remaining, key=lambda p: (distance_km(current, (p.latitude, p.longitude)), str(p.key)))
        route.append(nxt.key)
        current = (nxt.latitude, nxt.longitude)
        remaining.remove(nxt)
    return route + unknown


def route_length_km(start: tuple[float, float] | None, coords: Sequence[tuple[float, float]]) -> float:
    total, current = 0.0, start
    for point in coords:
        if current is not None:
            total += distance_km(current, point)
        current = point
    return total
