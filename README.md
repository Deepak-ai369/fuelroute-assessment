# Fuel-optimal route API

A small Django service that answers one question: **driving from A to B in the USA,
where should I buy fuel, and what will it cost?**

Give it a start and a finish inside the USA and it returns the route, the cheapest
set of fuel stops along it, and the total fuel bill. The vehicle has a 500 mile
range and does 10 miles to the gallon.

```
GET /api/route/?start=Austin,%20TX&finish=Los%20Angeles,%20CA
```

```json
{
  "start":  {"label": "Austin, TX", "lon": -97.75413, "lat": 30.29862},
  "finish": {"label": "Los Angeles, CA", "lon": -118.24278, "lat": 34.05494},
  "route": {
    "distance_miles": 1389.08,
    "duration_hours": 24.01,
    "provider": "OSRM public demo server",
    "routing_api_calls": 1,
    "cached": false,
    "geometry": {"type": "LineString", "coordinates": [[-97.75, 30.29], "..."]}
  },
  "vehicle": {"max_range_miles": 500.0, "miles_per_gallon": 10.0, "capacity_gallons": 50.0,
               "starts_with_full_tank": true, "first_tank_free": true},
  "fuel_stops": [
    {"station_id": "12345", "name": "PILOT TRAVEL CENTER #123", "city": "Junction",
     "state": "TX", "price_per_gallon": 2.919, "route_mile": 138.8,
     "gallons": 5.35, "cost": 15.61, "tank_after_gallons": 41.47}
  ],
  "total_fuel_cost": 249.92,
  "gallons_bought": 88.91,
  "fuel_used_gallons": 138.91,
  "leftover_gallons_at_destination": 0.0,
  "stations_considered": 103,
  "assumptions": ["..."]
}
```

## How it works

1. **Places are resolved locally.** Start and finish are looked up in the US Census
   Bureau 2023 Gazetteer (`data/2023_Gaz_place_national.txt`, public domain), so
   geocoding costs no API calls at all.
2. **One routing call.** OSRM's public demo server returns the driving route once
   (`overview=full`). The result is cached on disk, so the same trip twice makes
   **zero** calls the second time. Nothing else in the service touches the network.
3. **Stations are placed on the route.** The supplied OPIS price file has no
   coordinates, only City/State, so each truckstop takes its city centroid from the
   gazetteer, and is kept only if it is within 5 miles of the route. Its position is
   measured in miles from the start of the route.
4. **Fuel plan.** The classic greedy for the gas station problem: at each stop, if a
   cheaper station is within range, buy just enough to reach it; otherwise fill the
   tank and drive to the cheapest station in range. It never buys more than the rest
   of the trip needs, because fuel left in the tank at the destination is money
   wasted.

## Why the greedy is the right answer, not just a plausible one

`scripts/verify_optimal.py` runs the greedy and an exhaustive dynamic program over
the same stations and compares the totals:

```
$ python3 scripts/verify_optimal.py "Austin, TX" "Los Angeles, CA"
Austin, TX -> Los Angeles, CA: 1389.1 miles, 103 stations on route
greedy total cost : $249.92 over 7 stops
exact DP optimum  : $249.92
RESULT: greedy is optimal
```

The DP allows every station to either buy just enough or fill the tank, which covers
the optimal solution space, so a match means the greedy really is optimal for these
inputs.

## Assumptions (also returned in every response)

- The vehicle leaves with a full 50 gallon tank and **that first tank is free**. This
  is the one judgement call in the model; it is stated in the response so nobody has
  to guess.
- Fuel is bought only at truckstops in the supplied price file, within 5 miles of the
  route.
- Fuel left in the tank at the destination is paid for and not credited back.
- Prices are per gallon from the supplied file. No taxes, no detour costs.
- Route distance comes from OSRM; the sum of the route geometry is within a fraction
  of a percent of it.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 manage.py runserver
```

Then:

```bash
curl "http://127.0.0.1:8000/api/route/?start=Austin,TX&finish=Los%20Angeles,CA"
curl "http://127.0.0.1:8000/api/health/"
```

Optional query parameters: `range_miles` (default 500), `mpg` (default 10),
`geometry=0` to drop the route geometry from the response.

Errors are explicit: `400` for a bad or unknown place, `422` when the gap between
usable stations is longer than the range, `502` when the routing API fails.

## Tests

```bash
python3 manage.py test routes
```

14 tests: the optimiser's edge cases (no stop needed, single stop, picking the
cheaper of two stations, buying just enough to reach a cheaper one, an infeasible
gap, tank capacity never exceeded), the geo helpers, place lookup, and the endpoint
including its error paths.

## Layout

```
fuelroute/          Django project (settings, urls)
routes/
  views.py          the one endpoint + health check
  services/
    places.py       Census gazetteer lookup, "City, ST" parsing
    routing.py      OSRM client, disk cache, one call per new trip
    stations.py     OPIS CSV -> stations with coordinates, snapped to the route
    optimizer.py    the fuel plan
    pipeline.py     glue: places -> route -> stations -> plan
  tests.py
data/               fuel prices CSV + gazetteer (public domain)
scripts/
  verify_optimal.py greedy vs exact DP
  demo.sh           curl examples for the walkthrough
  DEMO_SCRIPT.md    what to show in the Loom, in order
```

## Data sources

- Fuel prices: the OPIS truckstop price file supplied with the task.
- Place coordinates: US Census Bureau 2023 Gazetteer (public domain).
- Routing: OSRM public demo server (`router.project-osrm.org`). For production you
  would run your own OSRM instance or use a keyed provider; the client is a single
  function, so that swap is one file.
