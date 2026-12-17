from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient
from routing.models import FuelStation, USLocation
from routing.services.optimizer import compute_optimal_fuel_stops
from routing.services.spatial_index import invalidate_station_index


class OptimizerUnitTests(TestCase):
    def test_short_route_picks_cheapest_station(self):
        candidates = [
            {
                "opis_id": 1,
                "name": "Station A",
                "address": "I-35",
                "city": "Austin",
                "state": "TX",
                "latitude": 30.27,
                "longitude": -97.74,
                "mile_marker": 20.0,
                "distance_from_route_miles": 1.0,
                "retail_price": 3.50,
            },
            {
                "opis_id": 2,
                "name": "Station B",
                "address": "I-35",
                "city": "Waco",
                "state": "TX",
                "latitude": 31.55,
                "longitude": -97.15,
                "mile_marker": 100.0,
                "distance_from_route_miles": 0.5,
                "retail_price": 2.90,
            },
        ]
        stops, gallons, cost = compute_optimal_fuel_stops(candidates, 200.0, max_range_miles=500.0, mpg=10.0)
        self.assertEqual(len(stops), 1)
        self.assertEqual(stops[0]["opis_id"], 2)
        self.assertEqual(gallons, 20.0)
        self.assertEqual(cost, 58.0)

    def test_long_route_buys_exact_fuel_to_cheaper_station(self):
        candidates = [
            {
                "opis_id": 10,
                "name": "Start Stop",
                "address": "I-80",
                "city": "Newark",
                "state": "NJ",
                "latitude": 40.73,
                "longitude": -74.17,
                "mile_marker": 10.0,
                "distance_from_route_miles": 1.0,
                "retail_price": 4.00,
            },
            {
                "opis_id": 20,
                "name": "Cheap Mid",
                "address": "I-80",
                "city": "Toledo",
                "state": "OH",
                "latitude": 41.65,
                "longitude": -83.53,
                "mile_marker": 300.0,
                "distance_from_route_miles": 1.0,
                "retail_price": 2.50,
            },
            {
                "opis_id": 30,
                "name": "Expensive Late",
                "address": "I-80",
                "city": "Des Moines",
                "state": "IA",
                "latitude": 41.58,
                "longitude": -93.62,
                "mile_marker": 750.0,
                "distance_from_route_miles": 1.0,
                "retail_price": 3.20,
            },
        ]
        stops, gallons, cost = compute_optimal_fuel_stops(candidates, 900.0, max_range_miles=500.0, mpg=10.0)
        self.assertEqual(gallons, 90.0)
        self.assertEqual(stops[0]["gallons_purchased"], 30.0)
        self.assertEqual(stops[1]["gallons_purchased"], 50.0)
        self.assertEqual(stops[2]["gallons_purchased"], 10.0)
        self.assertEqual(cost, 277.0)


class OptimalRouteAPITests(TestCase):
    def setUp(self):
        invalidate_station_index()
        USLocation.objects.create(
            city="Austin",
            normalized_city="AUSTIN",
            state="TX",
            postal_code="",
            latitude=30.2672,
            longitude=-97.7431,
        )
        USLocation.objects.create(
            city="Dallas",
            normalized_city="DALLAS",
            state="TX",
            postal_code="",
            latitude=32.7767,
            longitude=-96.7970,
        )
        FuelStation.objects.create(
            opis_id=1001,
            name="Waco Fuel",
            address="I-35 EXIT 335",
            city="Waco",
            state="TX",
            rack_id=1,
            retail_price="2.95000",
            latitude=31.5493,
            longitude=-97.1467,
        )
        self.client = APIClient()

    @patch("routing.views.fetch_route")
    def test_post_route_returns_optimal_plan_with_single_api_call(self, mock_fetch):
        mock_fetch.return_value = {
            "distance_miles": 195.0,
            "duration_hours": 3.0,
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [-97.7431, 30.2672],
                    [-97.1467, 31.5493],
                    [-96.7970, 32.7767],
                ],
            },
            "coordinates": [
                [-97.7431, 30.2672],
                [-97.1467, 31.5493],
                [-96.7970, 32.7767],
            ],
        }
        response = self.client.post(
            "/api/route/",
            {"start": "Austin, TX", "finish": "Dallas, TX"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["external_api_calls"], 1)
        self.assertEqual(data["fuel_summary"]["total_gallons"], 19.5)
        self.assertEqual(data["fuel_summary"]["total_fuel_cost_usd"], 57.53)
        self.assertEqual(len(data["fuel_stops"]), 1)
