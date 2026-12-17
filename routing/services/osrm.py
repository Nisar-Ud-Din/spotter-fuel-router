import requests
from django.conf import settings

METERS_PER_MILE = 1609.344


class RoutingError(Exception):
    pass


def fetch_route(start_lat, start_lon, end_lat, end_lon):
    base = settings.OSRM_BASE_URL.rstrip("/")
    url = f"{base}/route/v1/driving/{start_lon},{start_lat};{end_lon},{end_lat}"
    params = {
        "overview": "full",
        "geometries": "geojson",
    }
    try:
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise RoutingError(f"Routing service request failed: {exc}") from exc

    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise RoutingError("No drivable route found between the specified US locations.")

    route = payload["routes"][0]
    distance_miles = float(route["distance"]) / METERS_PER_MILE
    duration_hours = float(route["duration"]) / 3600.0
    geometry = route["geometry"]
    coordinates = geometry.get("coordinates", [])

    if len(coordinates) < 2:
        raise RoutingError("Routing service returned an incomplete route geometry.")

    return {
        "distance_miles": distance_miles,
        "duration_hours": duration_hours,
        "geometry": geometry,
        "coordinates": coordinates,
    }
