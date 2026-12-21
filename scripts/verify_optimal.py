"""Cross-check the greedy fuel plan against an exhaustive dynamic program.

Run it with a real route to see both answers side by side:

    python3 scripts/verify_optimal.py "Austin, TX" "Los Angeles, CA"

The DP is exact for the same assumptions (fixed prices, 500 mile range, 10 mpg,
free full tank at the start, no credit for fuel left at the destination), so if
the two totals match, the greedy is not just plausible, it is optimal.
"""
from __future__ import annotations

import os
import sys

import django

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "fuelroute.settings")
django.setup()

from routes.services.geo import RouteIndex  # noqa: E402
from routes.services.optimizer import plan_fuel_stops  # noqa: E402
from routes.services.pipeline import _places, _stations  # noqa: E402
from routes.services.routing import route  # noqa: E402
from routes.services.stations import stations_on_route  # noqa: E402

CAPACITY = 500.0
MPG = 10.0


def exact_min_cost(candidates, total_miles):
    """Exact DP: cost to arrive at each station with each reachable fuel level."""
    nodes = [(0.0, 0.0, None)]  # (mile, price, name) - start is free
    for s in sorted(candidates, key=lambda s: s["mile"]):
        nodes.append((s["mile"], s["price"], s["name"]))
    nodes.append((total_miles, None, "destination"))

    # best[i] maps miles-of-range-on-arrival -> cheapest cost so far
    best = {0: {CAPACITY: 0.0}}
    for i, (mile_i, price_i, _) in enumerate(nodes):
        if i not in best:
            continue
        for j in range(i + 1, len(nodes)):
            mile_j, price_j, _ = nodes[j]
            distance = mile_j - mile_i
            if distance > CAPACITY:
                break
            arrivals = best.setdefault(j, {})
            for fuel, cost in best[i].items():
                options = []
                # (a) buy just enough to reach the next station
                if fuel >= distance:
                    options.append((fuel - distance, 0.0))
                else:
                    options.append((0.0, (distance - fuel) / MPG * price_i))
                # (b) fill the tank here (only ever worth it when this price is low)
                if price_i is not None and fuel < CAPACITY:
                    options.append(
                        (CAPACITY - distance, (CAPACITY - fuel) / MPG * price_i)
                    )
                for new_fuel, extra in options:
                    if new_fuel < -1e-9:
                        continue
                    total = cost + extra
                    if total < arrivals.get(new_fuel, float("inf")) - 1e-9:
                        arrivals[new_fuel] = total
    destination = len(nodes) - 1
    return min(best.get(destination, {0: float("inf")}).values())


def main() -> None:
    start = sys.argv[1] if len(sys.argv) > 1 else "Austin, TX"
    finish = sys.argv[2] if len(sys.argv) > 2 else "Los Angeles, CA"
    places = _places()
    start_lon, start_lat, start_label = places.resolve(start)
    finish_lon, finish_lat, finish_label = places.resolve(finish)

    routed = route((start_lon, start_lat), (finish_lon, finish_lat))
    index = RouteIndex(routed["points"])
    total = index.cumulative[-1]
    candidates = stations_on_route(_stations(), index)

    greedy = plan_fuel_stops(candidates, total, CAPACITY, MPG)
    optimum = exact_min_cost(candidates, total)

    print(f"{start_label} -> {finish_label}: {total:.1f} miles, {len(candidates)} stations on route")
    print(f"greedy total cost : ${greedy['total_fuel_cost']:.2f} over {len(greedy['stops'])} stops")
    print(f"exact DP optimum  : ${optimum:.2f}")
    delta = greedy["total_fuel_cost"] - optimum
    print(f"difference        : ${delta:.2f}")
    print("RESULT:", "greedy is optimal" if abs(delta) < 0.01 else "greedy is NOT optimal")


if __name__ == "__main__":
    main()
