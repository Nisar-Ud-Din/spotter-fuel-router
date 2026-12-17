import math
import numpy as np

EARTH_RADIUS_MILES = 3958.7613


class OptimizationError(Exception):
    pass


def haversine_miles(lat1, lon1, lat2, lon2):
    r_lat1 = math.radians(lat1)
    r_lat2 = math.radians(lat2)
    d_lat = r_lat2 - r_lat1
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(r_lat1) * math.cos(r_lat2) * math.sin(d_lon / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def sample_route_points(coordinates, total_distance_miles, step_miles=5.0):
    coords = np.asarray(coordinates, dtype=np.float64)
    lons = coords[:, 0]
    lats = coords[:, 1]

    lat1 = np.radians(lats[:-1])
    lat2 = np.radians(lats[1:])
    dlat = lat2 - lat1
    dlon = np.radians(lons[1:] - lons[:-1])
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2.0) ** 2
    seg_miles = 2.0 * EARTH_RADIUS_MILES * np.arcsin(np.minimum(1.0, np.sqrt(a)))

    cum_miles = np.concatenate(([0.0], np.cumsum(seg_miles)))
    raw_total = float(cum_miles[-1])
    if raw_total > 0.0 and total_distance_miles > 0.0:
        cum_miles = cum_miles * (total_distance_miles / raw_total)

    sample_lats = [float(lats[0])]
    sample_lons = [float(lons[0])]
    sample_miles = [0.0]

    last_mile = 0.0
    for idx in range(1, len(cum_miles)):
        seg_start = cum_miles[idx - 1]
        seg_end = cum_miles[idx]
        if seg_end - last_mile < step_miles and idx < len(cum_miles) - 1:
            continue

        if seg_end - seg_start > step_miles:
            steps = int(math.floor((seg_end - seg_start) / step_miles))
            for k in range(1, steps + 1):
                target = seg_start + k * step_miles
                if target >= seg_end:
                    break
                frac = (target - seg_start) / (seg_end - seg_start)
                sample_lats.append(float(lats[idx - 1] + frac * (lats[idx] - lats[idx - 1])))
                sample_lons.append(float(lons[idx - 1] + frac * (lons[idx] - lons[idx - 1])))
                sample_miles.append(float(target))

        sample_lats.append(float(lats[idx]))
        sample_lons.append(float(lons[idx]))
        sample_miles.append(float(seg_end))
        last_mile = float(seg_end)

    return sample_lats, sample_lons, sample_miles


def _deduplicate_by_mile(candidates):
    pruned = []
    for station in sorted(candidates, key=lambda s: (s["mile_marker"], s["retail_price"])):
        if pruned and abs(station["mile_marker"] - pruned[-1]["mile_marker"]) < 0.05:
            if station["retail_price"] < pruned[-1]["retail_price"]:
                pruned[-1] = station
        else:
            pruned.append(station)
    return pruned


def compute_optimal_fuel_stops(candidates, total_distance_miles, max_range_miles=500.0, mpg=10.0):
    if total_distance_miles <= 0:
        return [], 0.0, 0.0

    if not candidates:
        raise OptimizationError("No fuel stations found along the route.")

    stations = _deduplicate_by_mile(candidates)

    if total_distance_miles <= max_range_miles:
        cheapest = min(stations, key=lambda s: (s["retail_price"], s["distance_from_route_miles"]))
        gallons = total_distance_miles / mpg
        cost = gallons * cheapest["retail_price"]
        stop = {
            "stop_number": 1,
            "opis_id": cheapest["opis_id"],
            "name": cheapest["name"],
            "address": cheapest["address"],
            "city": cheapest["city"],
            "state": cheapest["state"],
            "lat": round(cheapest["latitude"], 6),
            "lon": round(cheapest["longitude"], 6),
            "mile_marker": round(cheapest["mile_marker"], 2),
            "distance_from_route_miles": round(cheapest["distance_from_route_miles"], 2),
            "retail_price_usd": round(cheapest["retail_price"], 4),
            "gallons_purchased": round(gallons, 2),
            "stop_cost_usd": round(cost, 2),
        }
        return [stop], round(gallons, 2), round(cost, 2)

    start_window = [s for s in stations if s["mile_marker"] <= 50.0]
    if not start_window:
        start_window = [s for s in stations if s["mile_marker"] <= max_range_miles]
    if not start_window:
        raise OptimizationError("No reachable fuel station found within 500 miles of start.")

    first_station = min(start_window, key=lambda s: (s["retail_price"], s["mile_marker"]))
    remaining = [s for s in stations if s["mile_marker"] > first_station["mile_marker"]]

    nodes = [dict(first_station, effective_mile=0.0)]
    for s in remaining:
        nodes.append(dict(s, effective_mile=s["mile_marker"]))
    nodes.append({"effective_mile": total_distance_miles, "retail_price": -1.0, "is_destination": True})

    n = len(nodes)
    current_idx = 0
    fuel_miles = 0.0
    stops = []
    total_gallons = 0.0
    total_cost = 0.0

    while current_idx < n - 1:
        curr = nodes[current_idx]
        curr_pos = curr["effective_mile"]
        curr_price = curr["retail_price"]

        reachable = []
        for j in range(current_idx + 1, n):
            dist = nodes[j]["effective_mile"] - curr_pos
            if dist <= max_range_miles + 1e-6:
                reachable.append(j)
            else:
                break

        if not reachable:
            raise OptimizationError(
                f"Route gap exceeds {int(max_range_miles)} miles near mile {curr_pos:.1f}."
            )

        cheaper_idx = None
        for j in reachable:
            if nodes[j]["retail_price"] < curr_price:
                cheaper_idx = j
                break

        if cheaper_idx is not None:
            next_idx = cheaper_idx
            dist_to_next = nodes[next_idx]["effective_mile"] - curr_pos
            buy_miles = max(0.0, dist_to_next - fuel_miles)
            fuel_miles = fuel_miles + buy_miles - dist_to_next
        else:
            next_idx = min(reachable, key=lambda j: (nodes[j]["retail_price"], -nodes[j]["effective_mile"]))
            dist_to_dest = total_distance_miles - curr_pos
            target_tank_miles = min(max_range_miles, dist_to_dest)
            buy_miles = max(0.0, target_tank_miles - fuel_miles)
            dist_to_next = nodes[next_idx]["effective_mile"] - curr_pos
            fuel_miles = fuel_miles + buy_miles - dist_to_next

        if buy_miles > 1e-6:
            gallons = buy_miles / mpg
            cost = gallons * curr_price
            total_gallons += gallons
            total_cost += cost
            stops.append(
                {
                    "stop_number": len(stops) + 1,
                    "opis_id": curr["opis_id"],
                    "name": curr["name"],
                    "address": curr["address"],
                    "city": curr["city"],
                    "state": curr["state"],
                    "lat": round(curr["latitude"], 6),
                    "lon": round(curr["longitude"], 6),
                    "mile_marker": round(curr["mile_marker"], 2),
                    "distance_from_route_miles": round(curr["distance_from_route_miles"], 2),
                    "retail_price_usd": round(curr_price, 4),
                    "gallons_purchased": round(gallons, 2),
                    "stop_cost_usd": round(cost, 2),
                }
            )

        current_idx = next_idx

    return stops, round(total_gallons, 2), round(total_cost, 2)


def plan_route_fuel(coordinates, total_distance_miles, station_index, max_range_miles=500.0, mpg=10.0):
    sample_lats, sample_lons, sample_miles = sample_route_points(
        coordinates,
        total_distance_miles,
        step_miles=5.0,
    )

    last_error = None
    for radius_miles in (15.0, 30.0, 60.0):
        candidates = station_index.find_stations_along_points(
            sample_lats,
            sample_lons,
            sample_miles,
            radius_miles=radius_miles,
        )
        if not candidates:
            continue
        try:
            return compute_optimal_fuel_stops(
                candidates,
                total_distance_miles,
                max_range_miles=max_range_miles,
                mpg=mpg,
            )
        except OptimizationError as exc:
            last_error = exc

    raise OptimizationError(str(last_error or "No fuel stations available along this route."))
