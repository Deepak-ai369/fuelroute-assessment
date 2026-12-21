"""Cheapest fuel plan along a route with a 500 mile range and 10 miles per gallon.

The classic greedy is provably optimal for this setting (fixed tank capacity,
known prices, no detours): at each station, if a cheaper station is within
range, buy just enough to reach the first one; otherwise fill the tank and drive
to the cheapest station in range. The vehicle leaves the start with a full tank,
and that first tank is treated as free, which is stated in the response.
"""
from __future__ import annotations

from typing import List

EPS = 1e-6


class InfeasibleRoute(RuntimeError):
    """Raised when the gap between usable stations is longer than the vehicle's range."""


def plan_fuel_stops(
    stations: List[dict],
    total_miles: float,
    capacity_miles: float = 500.0,
    mpg: float = 10.0,
) -> dict:
    """Return the cheapest set of fuel stops for a route of `total_miles` miles."""
    capacity_gallons = capacity_miles / mpg
    usable = sorted(
        (s for s in stations if 0 < s["mile"] < total_miles - EPS),
        key=lambda s: (s["mile"], s["price"]),
    )

    pos = 0.0
    tank = capacity_miles  # miles of range left; the start tank is full and free
    price_here = 0.0       # start fuel is free, so nothing is cheaper than it
    cost = 0.0
    gallons_bought = 0.0
    stops: List[dict] = []
    current = None         # the station we are standing at, if any

    guard = 0
    while pos < total_miles - EPS:
        guard += 1
        if guard > 10_000:  # pragma: no cover - defensive
            raise InfeasibleRoute("Fuel planning did not converge")

        ahead = [s for s in usable if pos + EPS < s["mile"] <= pos + capacity_miles + EPS]
        cheaper = next((s for s in ahead if s["price"] < price_here - EPS), None)

        if cheaper is not None:
            # A cheaper station is reachable: buy just enough to get there.
            target = cheaper
            need = target["mile"] - pos
            gallons = max(0.0, (need - tank) / mpg)
        elif ahead:
            # Nothing cheaper ahead: fill the tank and drive to the cheapest stop.
            target = min(ahead, key=lambda s: (s["price"], s["mile"]))
            need = target["mile"] - pos
            fill = capacity_gallons - tank / mpg
            # Never buy more than the rest of the trip needs: leftover fuel is wasted money.
            enough_to_finish = max(0.0, (total_miles - pos - tank) / mpg)
            gallons = min(fill, enough_to_finish) if enough_to_finish < fill else fill
        else:
            # No station left within range: drive to the destination on what we have.
            target = None
            need = total_miles - pos
            gallons = max(0.0, (need - tank) / mpg)

        if gallons > EPS:
            if current is None or tank / mpg + gallons > capacity_gallons + EPS:
                raise InfeasibleRoute(
                    f"No fuel station within {capacity_miles:.0f} miles of route mile {pos:.0f}"
                )
            cost += gallons * price_here
            gallons_bought += gallons
            tank += gallons * mpg
            stops.append(
                {
                    **{k: current[k] for k in ("station_id", "name", "city", "state", "price_per_gallon")},
                    "route_mile": round(pos, 1),
                    "gallons": round(gallons, 2),
                    "cost": round(gallons * price_here, 2),
                    "tank_after_gallons": round(tank / mpg, 2),
                }
            )

        tank -= need
        pos = target["mile"] if target is not None else total_miles
        if target is not None:
            price_here = target["price"]
            current = target

    fuel_used_gallons = total_miles / mpg
    leftover_gallons = max(0.0, tank / mpg)
    return {
        "stops": stops,
        "total_fuel_cost": round(cost, 2),
        "gallons_bought": round(gallons_bought, 2),
        "fuel_used_gallons": round(fuel_used_gallons, 2),
        "leftover_gallons_at_destination": round(leftover_gallons, 2),
        "capacity_gallons": round(capacity_gallons, 2),
    }
