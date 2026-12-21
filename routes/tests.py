"""Tests: the fuel optimiser, the geo helpers, and the HTTP endpoint."""
from __future__ import annotations

import os
from unittest import mock

from django.test import TestCase

from routes.services.geo import decode_polyline, haversine_miles
from routes.services.optimizer import InfeasibleRoute, plan_fuel_stops
from routes.services.places import PlaceIndex


def station(mile, price, name="S"):
    return {"station_id": name, "name": name, "city": "X", "state": "TX", "price": price,
            "price_per_gallon": price, "mile": mile}


class OptimizerTests(TestCase):
    def test_short_trip_needs_no_fuel(self):
        plan = plan_fuel_stops([station(100, 3.0)], total_miles=400)
        self.assertEqual(plan["stops"], [])
        self.assertEqual(plan["total_fuel_cost"], 0.0)

    def test_single_stop_when_route_just_exceeds_range(self):
        plan = plan_fuel_stops([station(450, 3.0)], total_miles=600)
        self.assertEqual(len(plan["stops"]), 1)
        self.assertEqual(plan["stops"][0]["route_mile"], 450.0)
        # 600 miles at 10 mpg needs 60 gallons; 50 come from the free first tank.
        self.assertAlmostEqual(plan["gallons_bought"], 10.0, places=2)
        self.assertAlmostEqual(plan["total_fuel_cost"], 30.0, places=2)

    def test_picks_the_cheaper_of_two_reachable_stations(self):
        plan = plan_fuel_stops(
            [station(200, 3.50, "pricey"), station(300, 3.00, "cheap")], total_miles=700
        )
        self.assertEqual(plan["stops"][0]["name"], "cheap")
        # The free first tank covers the 300 miles to the cheap station, so the
        # only purchase is the 20 gallons needed for the last 200 miles.
        self.assertAlmostEqual(plan["gallons_bought"], 20.0, places=2)
        self.assertAlmostEqual(plan["total_fuel_cost"], 60.0, places=2)

    def test_buys_just_enough_to_reach_a_cheaper_station(self):
        plan = plan_fuel_stops(
            [station(400, 4.00, "a"), station(600, 3.00, "b")], total_miles=900
        )
        names = [s["name"] for s in plan["stops"]]
        self.assertEqual(names, ["a", "b"])
        # At "a" only the fuel needed to reach "b" is bought: 600 - 500 = 100 miles.
        self.assertAlmostEqual(plan["stops"][0]["gallons"], 10.0, places=2)
        # At "b", 300 miles remain: 30 gallons.
        self.assertAlmostEqual(plan["stops"][1]["gallons"], 30.0, places=2)

    def test_gap_longer_than_range_is_infeasible(self):
        with self.assertRaises(InfeasibleRoute):
            plan_fuel_stops([station(200, 3.0), station(900, 3.0)], total_miles=1200)

    def test_never_exceeds_tank_capacity(self):
        stations = [station(m, 3.0 + (m % 7) / 100) for m in range(50, 2000, 50)]
        plan = plan_fuel_stops(stations, total_miles=2000)
        for stop in plan["stops"]:
            self.assertLessEqual(stop["tank_after_gallons"], plan["capacity_gallons"] + 0.01)
        # Fuel accounting: free first tank + everything bought = burned + leftover.
        self.assertAlmostEqual(
            plan["gallons_bought"] + plan["capacity_gallons"],
            plan["fuel_used_gallons"] + plan["leftover_gallons_at_destination"],
            delta=0.05,
        )


class GeoAndPlaceTests(TestCase):
    def test_haversine_known_distance(self):
        austin = (-97.7431, 30.2672)
        dallas = (-96.7970, 32.7767)
        self.assertAlmostEqual(haversine_miles(austin, dallas), 182, delta=3)

    def test_decode_polyline_round_trip(self):
        # Encoded for (38.5, -120.2), (40.7, -120.95), (43.252, -126.453)
        points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
        self.assertEqual(len(points), 3)
        self.assertAlmostEqual(points[0][1], 38.5, places=3)
        self.assertAlmostEqual(points[2][0], -126.453, places=3)

    def test_resolve_us_place(self):
        lon, lat, label = PlaceIndex().resolve("Austin, TX")
        self.assertAlmostEqual(lon, -97.75, delta=0.2)
        self.assertAlmostEqual(lat, 30.30, delta=0.2)
        self.assertEqual(label, "Austin, TX")

    def test_resolve_full_state_name(self):
        self.assertIsNotNone(PlaceIndex().lookup("Los Angeles", "CA"))
        lon, lat, label = PlaceIndex().resolve("Los Angeles, California")
        self.assertEqual(label, "Los Angeles, CA")


class EndpointTests(TestCase):
    def test_missing_parameters(self):
        response = self.client.get("/api/route/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("start", response.json()["error"])

    def test_unknown_place(self):
        response = self.client.get("/api/route/", {"start": "Nowhere, ZZ", "finish": "Austin, TX"})
        self.assertEqual(response.status_code, 400)

    def test_health(self):
        self.assertEqual(self.client.get("/api/health/").json(), {"status": "ok"})

    @mock.patch("routes.services.pipeline.route")
    def test_endpoint_returns_plan_with_one_route_call(self, route_mock):
        # A straight 700 mile line across Texas, so no network call is made.
        points = [(-100.0, 31.0), (-95.0, 31.0)]
        route_mock.return_value = {
            "points": points,
            "distance_miles": 298.0,
            "duration_hours": 5.0,
            "provider": "test",
            "api_calls": 1,
            "cached": False,
        }
        response = self.client.get("/api/route/", {"start": "Austin, TX", "finish": "El Paso, TX"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["route"]["routing_api_calls"], 1)
        self.assertIn("fuel_stops", body)
        self.assertGreaterEqual(body["total_fuel_cost"], 0)
        self.assertEqual(route_mock.call_count, 1)
