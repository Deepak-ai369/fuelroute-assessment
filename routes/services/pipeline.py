"""Wire the pieces together: places -> route (one API call) -> stations -> fuel plan."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from .geo import RouteIndex
from .optimizer import InfeasibleRoute, plan_fuel_stops
from .places import PlaceIndex
from .routing import RoutingError, route
from .stations import load_stations, stations_on_route


@lru_cache(maxsize=1)
def _places() -> PlaceIndex:
    return PlaceIndex()


@lru_cache(maxsize=1)
def _stations():
    return load_stations(_places())


def build_route_plan(
    start_query: str,
    finish_query: str,
    capacity_miles: float = 500.0,
    mpg: float = 10.0,
    max_off_route_miles: float = 5.0,
    include_geometry: bool = True,
) -> dict:
    places = _places()
    start_lon, start_lat, start_label = places.resolve(start_query)
    finish_lon, finish_lat, finish_label = places.resolve(finish_query)

    routed = route((start_lon, start_lat), (finish_lon, finish_lat))
    points = routed["points"]
    index = RouteIndex(points)
    route_miles = index.cumulative[-1]

    candidates = stations_on_route(_stations(), index, max_off_route_miles)
    try:
        plan = plan_fuel_stops(candidates, route_miles, capacity_miles, mpg)
    except InfeasibleRoute as exc:
        raise InfeasibleRoute(str(exc)) from exc

    payload = {
        "start": {"query": start_query, "label": start_label, "lon": start_lon, "lat": start_lat},
        "finish": {"query": finish_query, "label": finish_label, "lon": finish_lon, "lat": finish_lat},
        "route": {
            "distance_miles": round(route_miles, 2),
            "duration_hours": routed["duration_hours"],
            "provider": routed["provider"],
            "routing_api_calls": routed["api_calls"],
            "cached": routed["cached"],
        },
        "vehicle": {
            "max_range_miles": capacity_miles,
            "miles_per_gallon": mpg,
            "capacity_gallons": round(capacity_miles / mpg, 2),
            "starts_with_full_tank": True,
            "first_tank_free": True,
        },
        "fuel_stops": plan["stops"],
        "total_fuel_cost": plan["total_fuel_cost"],
        "gallons_bought": plan["gallons_bought"],
        "fuel_used_gallons": plan["fuel_used_gallons"],
        "leftover_gallons_at_destination": plan["leftover_gallons_at_destination"],
        "stations_considered": len(candidates),
        "assumptions": [
            "The vehicle leaves the start with a full 50 gallon tank and that first tank is free.",
            "Fuel is bought only at the OPIS truckstops in the supplied price file, matched to the "
            "route by their city centroid and used only when within 5 miles of the route.",
            "Fuel left in the tank at the destination is paid for but not credited back.",
            "Prices are per gallon from the supplied file; no taxes or detour costs are added.",
        ],
    }
    if include_geometry:
        # OSRM returns a very dense line (~12k points on a coast-to-coast trip).
        # Thin it for the response while keeping the shape and both endpoints.
        step = max(1, len(points) // 2000)
        thinned = points[::step]
        if thinned[-1] != points[-1]:
            thinned.append(points[-1])
        payload["route"]["geometry"] = {
            "type": "LineString",
            "coordinates": [[round(lon, 5), round(lat, 5)] for lon, lat in thinned],
        }
    return payload
