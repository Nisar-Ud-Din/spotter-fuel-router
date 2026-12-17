import re
import requests
from django.conf import settings
from routing.models import USLocation

US_STATE_NAMES = {
    "ALABAMA": "AL",
    "ALASKA": "AK",
    "ARIZONA": "AZ",
    "ARKANSAS": "AR",
    "CALIFORNIA": "CA",
    "COLORADO": "CO",
    "CONNECTICUT": "CT",
    "DELAWARE": "DE",
    "DISTRICT OF COLUMBIA": "DC",
    "FLORIDA": "FL",
    "GEORGIA": "GA",
    "HAWAII": "HI",
    "IDAHO": "ID",
    "ILLINOIS": "IL",
    "INDIANA": "IN",
    "IOWA": "IA",
    "KANSAS": "KS",
    "KENTUCKY": "KY",
    "LOUISIANA": "LA",
    "MAINE": "ME",
    "MARYLAND": "MD",
    "MASSACHUSETTS": "MA",
    "MICHIGAN": "MI",
    "MINNESOTA": "MN",
    "MISSISSIPPI": "MS",
    "MISSOURI": "MO",
    "MONTANA": "MT",
    "NEBRASKA": "NE",
    "NEVADA": "NV",
    "NEW HAMPSHIRE": "NH",
    "NEW JERSEY": "NJ",
    "NEW MEXICO": "NM",
    "NEW YORK": "NY",
    "NORTH CAROLINA": "NC",
    "NORTH DAKOTA": "ND",
    "OHIO": "OH",
    "OKLAHOMA": "OK",
    "OREGON": "OR",
    "PENNSYLVANIA": "PA",
    "RHODE ISLAND": "RI",
    "SOUTH CAROLINA": "SC",
    "SOUTH DAKOTA": "SD",
    "TENNESSEE": "TN",
    "TEXAS": "TX",
    "UTAH": "UT",
    "VERMONT": "VT",
    "VIRGINIA": "VA",
    "WASHINGTON": "WA",
    "WEST VIRGINIA": "WV",
    "WISCONSIN": "WI",
    "WYOMING": "WY",
}

US_STATE_CODES = set(US_STATE_NAMES.values())

CITY_PREFIX_MAP = {
    "ST ": "SAINT ",
    "FT ": "FORT ",
    "MT ": "MOUNT ",
    "N ": "NORTH ",
    "S ": "SOUTH ",
    "E ": "EAST ",
    "W ": "WEST ",
}


class GeocodingError(Exception):
    pass


def normalize_city_name(city):
    cleaned = re.sub(r"[.,']", " ", city.upper()).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    for prefix, replacement in CITY_PREFIX_MAP.items():
        if cleaned.startswith(prefix):
            cleaned = replacement + cleaned[len(prefix):]
            break
    return cleaned


def is_within_us_bounds(lat, lon):
    in_contiguous = 24.3 <= lat <= 49.5 and -125.0 <= lon <= -66.8
    in_alaska = 51.0 <= lat <= 71.5 and -179.2 <= lon <= -129.9
    in_hawaii = 18.8 <= lat <= 22.3 and -160.3 <= lon <= -154.7
    return in_contiguous or in_alaska or in_hawaii


def _parse_state(token):
    upper = token.strip().upper()
    if upper in US_STATE_CODES:
        return upper
    return US_STATE_NAMES.get(upper)


def _lookup_local(query):
    text = query.strip()
    zip_match = re.fullmatch(r"(\d{5})(?:-\d{4})?", text)
    if zip_match:
        loc = USLocation.objects.filter(postal_code=zip_match.group(1)).first()
        if loc:
            return {
                "query": query,
                "resolved_name": f"{loc.city}, {loc.state} {loc.postal_code}".strip(),
                "lat": loc.latitude,
                "lon": loc.longitude,
                "external_call": False,
            }

    cleaned = re.sub(r",?\s*(USA|US|UNITED STATES)$", "", text, flags=re.IGNORECASE).strip()
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    if len(parts) >= 2:
        state_part = re.sub(r"\d{5}(?:-\d{4})?", "", parts[-1]).strip()
        state_code = _parse_state(state_part)
        if state_code:
            city_norm = normalize_city_name(parts[-2])
            loc = USLocation.objects.filter(
                normalized_city=city_norm,
                state=state_code,
                postal_code="",
            ).first()
            if not loc:
                loc = USLocation.objects.filter(
                    normalized_city=city_norm,
                    state=state_code,
                ).first()
            if loc:
                return {
                    "query": query,
                    "resolved_name": f"{loc.city}, {loc.state}",
                    "lat": loc.latitude,
                    "lon": loc.longitude,
                    "external_call": False,
                }

    words = cleaned.split()
    if len(words) >= 2:
        state_code = _parse_state(words[-1])
        if state_code:
            city_norm = normalize_city_name(" ".join(words[:-1]))
            loc = USLocation.objects.filter(
                normalized_city=city_norm,
                state=state_code,
                postal_code="",
            ).first()
            if loc:
                return {
                    "query": query,
                    "resolved_name": f"{loc.city}, {loc.state}",
                    "lat": loc.latitude,
                    "lon": loc.longitude,
                    "external_call": False,
                }

    return None


def _lookup_nominatim(query):
    url = f"{settings.NOMINATIM_BASE_URL.rstrip('/')}/search"
    params = {
        "q": query,
        "format": "json",
        "limit": 1,
        "countrycodes": "us",
    }
    headers = {
        "User-Agent": "SpotterFuelRouter/1.0",
    }
    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        results = response.json()
    except requests.RequestException as exc:
        raise GeocodingError(f"Failed to geocode '{query}': {exc}") from exc

    if not results:
        raise GeocodingError(f"Location '{query}' could not be found within the USA.")

    top = results[0]
    lat = float(top["lat"])
    lon = float(top["lon"])
    if not is_within_us_bounds(lat, lon):
        raise GeocodingError(f"Location '{query}' is outside the USA.")

    return {
        "query": query,
        "resolved_name": top.get("display_name", query),
        "lat": lat,
        "lon": lon,
        "external_call": True,
    }


def resolve_us_location(location_input):
    if isinstance(location_input, dict):
        lat = float(location_input["lat"])
        lon = float(location_input["lon"])
        if not is_within_us_bounds(lat, lon):
            raise GeocodingError("Coordinates must be within the USA.")
        return {
            "query": f"{lat},{lon}",
            "resolved_name": f"{lat:.4f}, {lon:.4f}",
            "lat": lat,
            "lon": lon,
            "external_call": False,
        }

    text = str(location_input).strip()
    coord_match = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", text)
    if coord_match:
        lat = float(coord_match.group(1))
        lon = float(coord_match.group(2))
        if not is_within_us_bounds(lat, lon):
            raise GeocodingError("Coordinates must be within the USA.")
        return {
            "query": text,
            "resolved_name": f"{lat:.4f}, {lon:.4f}",
            "lat": lat,
            "lon": lon,
            "external_call": False,
        }

    local_hit = _lookup_local(text)
    if local_hit:
        return local_hit

    return _lookup_nominatim(text)
