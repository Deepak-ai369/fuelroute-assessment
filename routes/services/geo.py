"""Small geo helpers: distances, cumulative route miles, nearest point on a route."""
from __future__ import annotations

import math
from typing import Iterable, List, Sequence, Tuple

EARTH_RADIUS_MILES = 3958.7613

Point = Tuple[float, float]  # (lon, lat), the order GeoJSON uses


def haversine_miles(a: Point, b: Point) -> float:
    """Great-circle distance in miles between two (lon, lat) points."""
    lon1, lat1 = a
    lon2, lat2 = b
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    h = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(points: Sequence[Point]) -> List[float]:
    """Distance from the start of the line to each vertex, in miles."""
    out = [0.0]
    for prev, cur in zip(points, points[1:]):
        out.append(out[-1] + haversine_miles(prev, cur))
    return out


class RouteIndex:
    """Spatial index over a route polyline so stations can be snapped to it cheaply.

    A station is snapped to its nearest route vertex (OSRM geometry is dense, so
    this is within a few hundred metres), and its position along the route is
    taken from that vertex's cumulative mileage.
    """

    def __init__(self, points: Sequence[Point], cell_degrees: float = 0.25):
        self.points = list(points)
        self.cumulative = cumulative_miles(self.points)
        self.cell = cell_degrees
        self.grid: dict[Tuple[int, int], List[int]] = {}
        for idx, (lon, lat) in enumerate(self.points):
            self.grid.setdefault(self._key(lon, lat), []).append(idx)

    def _key(self, lon: float, lat: float) -> Tuple[int, int]:
        return (int(math.floor(lon / self.cell)), int(math.floor(lat / self.cell)))

    def snap(self, point: Point) -> Tuple[float, float]:
        """Return (miles_from_route_start, miles_off_route) for the nearest vertex."""
        lon, lat = point
        cx, cy = self._key(lon, lat)
        best_idx, best_dist = None, float("inf")
        # Grow the search ring until we have a hit, then check one ring further.
        for ring in range(0, 6):
            for gx in range(cx - ring, cx + ring + 1):
                for gy in range(cy - ring, cy + ring + 1):
                    for idx in self.grid.get((gx, gy), ()):
                        d = haversine_miles(point, self.points[idx])
                        if d < best_dist:
                            best_idx, best_dist = idx, d
            if best_idx is not None:
                break
        if best_idx is None:
            return (0.0, float("inf"))
        return (self.cumulative[best_idx], best_dist)


def total_miles(points: Sequence[Point]) -> float:
    return cumulative_miles(points)[-1] if points else 0.0


def decode_polyline(encoded: str) -> List[Point]:
    """Decode a Google-encoded polyline into (lon, lat) points (OSRM 'polyline' format)."""
    coords: List[Point] = []
    index = lat = lon = 0
    while index < len(encoded):
        for target in ("lat", "lon"):
            shift = result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else (result >> 1)
            if target == "lat":
                lat += delta
            else:
                lon += delta
        coords.append((lon / 1e5, lat / 1e5))
    return coords
