import hashlib
import json
from urllib.parse import urlencode
from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from routing.serializers import RouteRequestSerializer
from routing.services.geocoder import GeocodingError, resolve_us_location
from routing.services.optimizer import OptimizationError, plan_route_fuel
from routing.services.osrm import RoutingError, fetch_route
from routing.services.spatial_index import get_station_index


def _cache_key(start_input, finish_input):
    raw = json.dumps({"start": start_input, "finish": finish_input}, sort_keys=True)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"route_plan:{digest}"


def _location_param(value):
    if isinstance(value, dict):
        return f"{value['lat']},{value['lon']}"
    return str(value)


def build_route_plan(start_input, finish_input, request):
    key = _cache_key(start_input, finish_input)
    cached = cache.get(key)
    if cached is not None:
        return cached

    start_loc = resolve_us_location(start_input)
    finish_loc = resolve_us_location(finish_input)

    external_calls = 1
    if start_loc["external_call"]:
        external_calls += 1
    if finish_loc["external_call"]:
        external_calls += 1

    route_data = fetch_route(
        start_loc["lat"],
        start_loc["lon"],
        finish_loc["lat"],
        finish_loc["lon"],
    )

    station_index = get_station_index()
    stops, total_gallons, total_cost = plan_route_fuel(
        route_data["coordinates"],
        route_data["distance_miles"],
        station_index,
        max_range_miles=settings.VEHICLE_MAX_RANGE_MILES,
        mpg=settings.VEHICLE_MPG,
    )

    avg_price = round(total_cost / total_gallons, 4) if total_gallons > 0 else 0.0
    query_string = urlencode(
        {
            "start": _location_param(start_input),
            "finish": _location_param(finish_input),
        }
    )
    map_url = request.build_absolute_uri(f"/api/route/map/?{query_string}")

    result = {
        "start": {
            "query": start_loc["query"],
            "resolved_name": start_loc["resolved_name"],
            "lat": round(start_loc["lat"], 6),
            "lon": round(start_loc["lon"], 6),
        },
        "finish": {
            "query": finish_loc["query"],
            "resolved_name": finish_loc["resolved_name"],
            "lat": round(finish_loc["lat"], 6),
            "lon": round(finish_loc["lon"], 6),
        },
        "route": {
            "distance_miles": round(route_data["distance_miles"], 2),
            "duration_hours": round(route_data["duration_hours"], 2),
            "geometry": route_data["geometry"],
        },
        "fuel_summary": {
            "mpg": settings.VEHICLE_MPG,
            "max_range_miles": settings.VEHICLE_MAX_RANGE_MILES,
            "total_gallons": total_gallons,
            "total_fuel_cost_usd": total_cost,
            "average_price_per_gallon_usd": avg_price,
            "stop_count": len(stops),
        },
        "fuel_stops": stops,
        "map_url": map_url,
        "external_api_calls": external_calls,
    }

    cache.set(key, result, timeout=3600)
    return result


class OptimalRouteView(APIView):
    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        start_input = serializer.validated_data["start"]
        finish_input = serializer.validated_data["finish"]

        try:
            payload = build_route_plan(start_input, finish_input, request)
        except GeocodingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except RoutingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except OptimizationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        return Response(payload, status=status.HTTP_200_OK)


class RouteMapView(APIView):
    def get(self, request):
        start_input = request.query_params.get("start", "").strip()
        finish_input = request.query_params.get("finish", "").strip()
        if not start_input or not finish_input:
            return Response(
                {"error": "Both 'start' and 'finish' query parameters are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            payload = build_route_plan(start_input, finish_input, request)
        except GeocodingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except RoutingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except OptimizationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        return render(
            request,
            "routing/map.html",
            {
                "route_json": json.dumps(payload),
                "start_name": payload["start"]["resolved_name"],
                "finish_name": payload["finish"]["resolved_name"],
                "distance_miles": payload["route"]["distance_miles"],
                "total_fuel_cost_usd": payload["fuel_summary"]["total_fuel_cost_usd"],
                "total_gallons": payload["fuel_summary"]["total_gallons"],
                "stop_count": payload["fuel_summary"]["stop_count"],
            },
        )
