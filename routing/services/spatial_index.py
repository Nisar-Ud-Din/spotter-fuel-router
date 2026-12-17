import math
import numpy as np
from scipy.spatial import cKDTree

EARTH_RADIUS_MILES = 3958.7613


def latlon_to_unit_xyz(lat_deg, lon_deg):
    lat_rad = np.radians(lat_deg)
    lon_rad = np.radians(lon_deg)
    cos_lat = np.cos(lat_rad)
    x = cos_lat * np.cos(lon_rad)
    y = cos_lat * np.sin(lon_rad)
    z = np.sin(lat_rad)
    return np.column_stack((x, y, z))


def miles_to_chord(miles):
    return 2.0 * math.sin(miles / (2.0 * EARTH_RADIUS_MILES))


def chord_to_miles(chord):
    clamped = min(max(chord / 2.0, -1.0), 1.0)
    return 2.0 * EARTH_RADIUS_MILES * math.asin(clamped)


class StationSpatialIndex:
    def __init__(self, stations):
        self.stations = stations
        if stations:
            lats = np.array([s["latitude"] for s in stations], dtype=np.float64)
            lons = np.array([s["longitude"] for s in stations], dtype=np.float64)
            self.xyz = latlon_to_unit_xyz(lats, lons)
            self.tree = cKDTree(self.xyz)
        else:
            self.xyz = np.empty((0, 3), dtype=np.float64)
            self.tree = None

    def find_stations_along_points(self, sample_lats, sample_lons, sample_miles, radius_miles=15.0):
        if self.tree is None or len(sample_lats) == 0:
            return []

        query_xyz = latlon_to_unit_xyz(
            np.asarray(sample_lats, dtype=np.float64),
            np.asarray(sample_lons, dtype=np.float64),
        )
        chord_radius = miles_to_chord(radius_miles)
        neighbor_lists = self.tree.query_ball_point(query_xyz, r=chord_radius)

        best_by_station = {}
        for pt_idx, station_indices in enumerate(neighbor_lists):
            if not station_indices:
                continue
            pt_vec = query_xyz[pt_idx]
            pt_mile = sample_miles[pt_idx]
            for s_idx in station_indices:
                chord = float(np.linalg.norm(self.xyz[s_idx] - pt_vec))
                dist_miles = chord_to_miles(chord)
                existing = best_by_station.get(s_idx)
                if existing is None or dist_miles < existing[0]:
                    best_by_station[s_idx] = (dist_miles, pt_mile)

        candidates = []
        for s_idx, (dist_miles, mile_marker) in best_by_station.items():
            station = dict(self.stations[s_idx])
            station["mile_marker"] = float(mile_marker)
            station["distance_from_route_miles"] = float(dist_miles)
            candidates.append(station)

        candidates.sort(key=lambda item: (item["mile_marker"], item["retail_price"]))
        return candidates


_cached_index = None


def get_station_index(force_reload=False):
    global _cached_index
    if _cached_index is None or force_reload:
        from routing.models import FuelStation

        rows = list(
            FuelStation.objects.values(
                "opis_id",
                "name",
                "address",
                "city",
                "state",
                "retail_price",
                "latitude",
                "longitude",
            )
        )
        for row in rows:
            row["retail_price"] = float(row["retail_price"])
        _cached_index = StationSpatialIndex(rows)
    return _cached_index


def invalidate_station_index():
    global _cached_index
    _cached_index = None
