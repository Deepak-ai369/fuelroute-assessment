"""OSRM client: exactly one routing API call per request, cached on disk."""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Optional, Tuple

import requests

from .geo import decode_polyline, total_miles

OSRM_BASE = os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org")
CACHE_DIR = os.environ.get(
    "ROUTE_CACHE_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "cache"),
)
CACHE_TTL_SECONDS = int(os.environ.get("ROUTE_CACHE_TTL_SECONDS", str(7 * 24 * 3600)))
USER_AGENT = "fuelroute-assessment/1.0 (Deepak Adhikari)"


class RoutingError(RuntimeError):
    pass


def _cache_path(start: Tuple[float, float], finish: Tuple[float, float]) -> str:
    key = f"{start[0]:.5f},{start[1]:.5f}->{finish[0]:.5f},{finish[1]:.5f}"
    digest = hashlib.sha256(key.encode()).hexdigest()[:16]
    return os.path.join(CACHE_DIR, f"{digest}.json")


def route(start: Tuple[float, float], finish: Tuple[float, float], timeout: int = 20) -> dict:
    """Return {points, distance_miles, duration_hours, api_calls, cached}.

    start/finish are (lon, lat). One HTTP call to OSRM, then cached on disk so
    repeat requests for the same pair make zero calls.
    """
    path = _cache_path(start, finish)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_TTL_SECONDS:
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
        return {**payload, "api_calls": 0, "cached": True}

    url = (
        f"{OSRM_BASE}/route/v1/driving/{start[0]:.5f},{start[1]:.5f};"
        f"{finish[0]:.5f},{finish[1]:.5f}?overview=full&geometries=polyline&steps=false"
    )
    try:
        response = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
    except requests.RequestException as exc:  # pragma: no cover - network dependent
        raise RoutingError(f"Routing API call failed: {exc}") from exc

    data = response.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError(f"Routing API returned no route: {data.get('code')}")

    best = data["routes"][0]
    points = decode_polyline(best["geometry"])
    payload = {
        "points": points,
        "distance_miles": round(best["distance"] / 1609.344, 2),
        "duration_hours": round(best["duration"] / 3600.0, 2),
        "geometry_miles": round(total_miles(points), 2),
        "provider": "OSRM public demo server",
    }
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    return {**payload, "api_calls": 1, "cached": False}
