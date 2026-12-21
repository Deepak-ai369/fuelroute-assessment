"""Load the OPIS truckstop price file and place each station on the map.

The CSV has no coordinates, only City/State, so station coordinates come from the
Census gazetteer (city centroid). That keeps the routing API untouched: one route
call per request, nothing else.
"""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from typing import Dict, List, Optional

from .geo import RouteIndex
from .places import PlaceIndex

DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data"
)
FUEL_CSV_PATH = os.path.join(DATA_DIR, "fuel-prices-for-be-assessment.csv")


@dataclass(frozen=True)
class Station:
    station_id: str
    name: str
    city: str
    state: str
    price: float
    lon: float
    lat: float

    def as_dict(self) -> dict:
        return {
            "station_id": self.station_id,
            "name": self.name,
            "city": self.city,
            "state": self.state,
            "price_per_gallon": round(self.price, 3),
        }


def load_stations(places: Optional[PlaceIndex] = None, path: str = FUEL_CSV_PATH) -> List[Station]:
    """Read every truckstop that can be given coordinates, cheapest first on ties by id."""
    places = places or PlaceIndex()
    stations: List[Station] = []
    missing_cities: Dict[str, int] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            city = (row.get("City") or "").strip()
            state = (row.get("State") or "").strip().upper()
            try:
                price = float(row["Retail Price"])
            except (KeyError, TypeError, ValueError):
                continue
            point = places.lookup(city, state)
            if point is None:
                missing_cities[f"{city}, {state}"] = missing_cities.get(f"{city}, {state}", 0) + 1
                continue
            stations.append(
                Station(
                    station_id=(row.get("OPIS Truckstop ID") or "").strip(),
                    name=(row.get("Truckstop Name") or "").strip(),
                    city=city,
                    state=state,
                    price=price,
                    lon=point[0],
                    lat=point[1],
                )
            )
    return stations


def stations_on_route(
    stations: List[Station], index: RouteIndex, max_off_route_miles: float = 5.0
) -> List[dict]:
    """Snap stations to the route and return those close enough to use.

    Each result is a dict with the station plus 'mile' (distance from the route
    start). Sorted by mile, then price.
    """
    on_route: List[dict] = []
    for station in stations:
        mile, off = index.snap((station.lon, station.lat))
        if off > max_off_route_miles:
            continue
        entry = station.as_dict()
        entry["mile"] = round(mile, 2)
        entry["off_route_miles"] = round(off, 2)
        entry["price"] = station.price
        on_route.append(entry)
    on_route.sort(key=lambda s: (s["mile"], s["price"]))
    return on_route
