import csv
import difflib
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
import pgeocode
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from routing.models import FuelStation, USLocation
from routing.services.geocoder import US_STATE_CODES, normalize_city_name
from routing.services.spatial_index import invalidate_station_index


class Command(BaseCommand):
    help = "Load US locations and deduplicated US fuel stations from CSV into the database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--csv",
            type=str,
            default=settings.FUEL_CSV_PATH,
        )

    def handle(self, *args, **options):
        csv_path = Path(options["csv"])
        if not csv_path.exists():
            self.stderr.write(self.style.ERROR(f"CSV file not found: {csv_path}"))
            return

        nomi = pgeocode.Nominatim("us")
        df = nomi._data

        city_coords = defaultdict(list)
        location_rows = []
        seen_zips = set()

        for row in df.itertuples(index=False):
            state = str(getattr(row, "state_code", "") or "").strip().upper()
            city = str(getattr(row, "place_name", "") or "").strip()
            postal = str(getattr(row, "postal_code", "") or "").strip()
            lat = getattr(row, "latitude", None)
            lon = getattr(row, "longitude", None)

            if state not in US_STATE_CODES or not city or lat is None or lon is None:
                continue
            if lat != lat or lon != lon:
                continue

            norm_city = normalize_city_name(city)
            city_coords[(norm_city, state)].append((float(lat), float(lon), city))

            if postal and postal not in seen_zips:
                seen_zips.add(postal)
                location_rows.append(
                    USLocation(
                        city=city,
                        normalized_city=norm_city,
                        state=state,
                        postal_code=postal,
                        latitude=float(lat),
                        longitude=float(lon),
                    )
                )

        city_centroids = {}
        state_city_index = defaultdict(list)

        for (norm_city, state), points in city_coords.items():
            avg_lat = sum(p[0] for p in points) / len(points)
            avg_lon = sum(p[1] for p in points) / len(points)
            display_city = points[0][2]
            city_centroids[(norm_city, state)] = (avg_lat, avg_lon)
            state_city_index[state].append(norm_city)
            location_rows.append(
                USLocation(
                    city=display_city,
                    normalized_city=norm_city,
                    state=state,
                    postal_code="",
                    latitude=avg_lat,
                    longitude=avg_lon,
                )
            )

        best_by_opis = {}
        with csv_path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                state = (row.get("State") or "").strip().upper()
                if state not in US_STATE_CODES:
                    continue
                try:
                    opis_id = int(row["OPIS Truckstop ID"].strip())
                    rack_id = int(row["Rack ID"].strip())
                    price = Decimal(row["Retail Price"].strip())
                except (KeyError, ValueError):
                    continue

                existing = best_by_opis.get(opis_id)
                if existing is None or price < existing["retail_price"]:
                    best_by_opis[opis_id] = {
                        "opis_id": opis_id,
                        "name": row["Truckstop Name"].strip(),
                        "address": row["Address"].strip(),
                        "city": row["City"].strip(),
                        "state": state,
                        "rack_id": rack_id,
                        "retail_price": price,
                    }

        station_rows = []
        unmatched = 0
        for item in best_by_opis.values():
            norm_city = normalize_city_name(item["city"])
            state = item["state"]
            coords = city_centroids.get((norm_city, state))
            if coords is None:
                matches = difflib.get_close_matches(
                    norm_city,
                    state_city_index.get(state, []),
                    n=1,
                    cutoff=0.80,
                )
                if matches:
                    coords = city_centroids[(matches[0], state)]

            if coords is None:
                unmatched += 1
                continue

            station_rows.append(
                FuelStation(
                    opis_id=item["opis_id"],
                    name=item["name"],
                    address=item["address"],
                    city=item["city"],
                    state=state,
                    rack_id=item["rack_id"],
                    retail_price=item["retail_price"],
                    latitude=coords[0],
                    longitude=coords[1],
                )
            )

        with transaction.atomic():
            USLocation.objects.all().delete()
            FuelStation.objects.all().delete()
            USLocation.objects.bulk_create(location_rows, batch_size=2000)
            FuelStation.objects.bulk_create(station_rows, batch_size=1000)

        invalidate_station_index()
        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(location_rows)} US locations and {len(station_rows)} fuel stations "
                f"(skipped {unmatched} unmatched stations)."
            )
        )
