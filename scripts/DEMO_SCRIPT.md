# Loom script (5 minutes max)

Record the screen, talk over it. The order below is the order that reads best.

## 0:00–0:30 — what it does

"This is a Django API that plans the cheapest fuel stops for a drive in the USA.
You give it a start and a finish, it gives you back the route, where to stop for
fuel, and the total bill. The car has a 500 mile range and does 10 miles per gallon."

## 0:30–1:30 — show it working in Postman

Request: `GET http://127.0.0.1:8000/api/route/?start=Austin,TX&finish=Los Angeles,CA&geometry=0`

Point at, in this order:
- `route.distance_miles` — 1389 miles, from OSRM.
- `route.routing_api_calls` — **1**. Say the number out loud: one call per new trip.
- `fuel_stops` — 7 stops, each with the mile it happens at, the price, gallons and cost.
- `total_fuel_cost` — 249.92.

Then send the same request again and show `routing_api_calls: 0, cached: true`. That
is the caching.

Then the short trip, `Austin,TX` to `Dallas,TX`: 196 miles, no stops, cost zero,
because the first tank is free and 500 miles covers it.

Then the error path: `start=Nowhere,ZZ` returns a clear 400 with a message.

## 1:30–2:30 — the interesting decision

"The prices file has no coordinates, only city and state. So I take city centroids
from the Census gazetteer, keep only stations within 5 miles of the route, and
measure each one's position in miles from the start. That means zero geocoding calls.
The only network call in the whole request is the route itself."

## 2:30–3:30 — the algorithm

"The fuel plan is the classic greedy for the gas station problem: at each stop, if a
cheaper station is within range, buy just enough to reach it; otherwise fill the tank
and drive to the cheapest one in range. It never buys more than the rest of the trip
needs, because fuel left in the tank is wasted money."

Show `routes/services/optimizer.py` and scroll through `plan_fuel_stops`.

Then: "I did not want to just claim that is optimal. There is a script that runs the
greedy against an exhaustive dynamic program over the same stations."

Run: `python3 scripts/verify_optimal.py "Austin, TX" "Los Angeles, CA"` and let them
see `RESULT: greedy is optimal`.

## 3:30–4:15 — the tests

`python3 manage.py test routes` — 14 tests, all passing. Mention two of them by name:
an infeasible gap raises a clear error, and the tank capacity is never exceeded.

## 4:15–4:45 — layout

`places.py` (local lookup), `routing.py` (one call, cached), `stations.py` (CSV to
route), `optimizer.py` (the plan), `pipeline.py` (glue). Say the README has the same
map and the assumptions.

## 4:45–5:00 — close

"Assumptions are in the response itself, not buried: the first tank is free, fuel
left at the destination is not credited, and only stations within 5 miles of the
route are used. Those are the three choices I would want a reviewer to push back on."
