# Spotter Fuel Route Optimizer API

Django 6.1.4 + Django REST Framework API that computes the driving route between two US locations, selects cost-optimal fuel stops along the route for a vehicle with a 500-mile max range and 10 MPG fuel economy, calculates total fuel spend, and serves an interactive Leaflet map.

## Architecture Highlights

- **Single External Routing Call:** Resolves US city/state and ZIP inputs locally from an indexed US locations table (populated offline from GeoNames via `pgeocode`) and makes a single HTTP request to the free OSRM routing API per uncached route.
- **Fast Spatial Lookups:** Pre-geocodes US stations from `data/fuel-prices-for-be-assessment.csv` (filtering out Canadian provinces and deduplicating by `OPIS Truckstop ID` using the lowest retail price) and builds an in-memory 3D unit-sphere `scipy.spatial.cKDTree` for millisecond corridor queries.
- **Exact Minimum-Cost Refueling:** Uses a greedy lookahead refueling algorithm with a 500-mile (50-gallon) tank constraint to minimize total fuel cost across the entire route.
- **Caching & Map Output:** Caches route plans in memory and provides both GeoJSON route geometry in JSON and a ready-to-open interactive Leaflet map URL (`map_url`).

## Setup (Python 3.12+)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py load_fuel_stations
python manage.py runserver
```

## Endpoints

### `POST /api/route/`

Request body (accepts `City, ST`, 5-digit ZIP, `"lat,lon"`, or `{"lat": ..., "lon": ...}`):

```json
{
  "start": "New York, NY",
  "finish": "Los Angeles, CA"
}
```

Response includes `start`, `finish`, `route` (distance, duration, GeoJSON `LineString`), `fuel_summary`, itemized `fuel_stops`, `map_url`, and `external_api_calls`.

### `GET /api/route/map/?start=New%20York,%20NY&finish=Los%20Angeles,%20CA`

Renders an interactive Leaflet map showing the route polyline, origin/destination markers, and clickable fuel-stop pins with station pricing and gallons purchased.

## Tests & Postman

```bash
python manage.py test
```

Import `postman_collection.json` into Postman to test sample routes immediately.
