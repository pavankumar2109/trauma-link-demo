"""OSRM road-network routing service with safe, transparent fallback.

SAFETY INVARIANT:
Straight-line (Haversine) distance is NEVER presented as actual road distance.
When OSRM is disabled, times out, fails, or returns no route, `road_distance_km`
remains `None`, `routing_source` clearly indicates fallback, and callers see an
explicit `routing_note`.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging
import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import httpx

from config import (
    DISPATCH_BUFFER_MINUTES,
    ESTIMATED_URBAN_SPEED_KMH,
    OSRM_BASE_URL,
    OSRM_ENABLED,
    OSRM_TIMEOUT_SECONDS,
)

logger = logging.getLogger("trauma_link.routing")


@dataclass(frozen=True)
class RouteEstimate:
    routing_source: str  # "osrm" | "straight_line_estimate_fallback"
    road_distance_km: Optional[float]  # Populated ONLY by OSRM
    straight_line_distance_km: float
    estimated_travel_minutes: float
    osrm_used: bool
    routing_note: str


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(r * c, 2)


def estimate_fallback_minutes(straight_line_km: float) -> float:
    """Estimate conservative fallback travel time from straight-line distance."""
    speed = max(5.0, ESTIMATED_URBAN_SPEED_KMH)
    minutes = (straight_line_km / speed) * 60.0 + DISPATCH_BUFFER_MINUTES
    return round(minutes, 1)


def compute_route(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    client: Optional[httpx.Client] = None,
) -> RouteEstimate:
    """
    Request driving route distance & duration from OSRM.

    Falls back safely on disabled config, network timeout, HTTP errors,
    invalid JSON, or unavailable routes (`code != "Ok"` or empty `routes`).
    """
    straight_km = haversine_km(origin_lat, origin_lon, dest_lat, dest_lon)
    fallback_min = estimate_fallback_minutes(straight_km)

    if not OSRM_ENABLED:
        return RouteEstimate(
            routing_source="straight_line_estimate_fallback",
            road_distance_km=None,
            straight_line_distance_km=straight_km,
            estimated_travel_minutes=fallback_min,
            osrm_used=False,
            routing_note=(
                "OSRM routing disabled by configuration; travel time is a rough "
                "straight-line estimate ONLY (not actual road distance)."
            ),
        )

    # Identical origin/destination coordinates -> immediate zero-distance response
    if straight_km == 0.0:
        return RouteEstimate(
            routing_source="osrm",
            road_distance_km=0.0,
            straight_line_distance_km=0.0,
            estimated_travel_minutes=round(DISPATCH_BUFFER_MINUTES, 1),
            osrm_used=True,
            routing_note="Origin matches destination coordinates; dispatch buffer applied.",
        )

    url = (
        f"{OSRM_BASE_URL}/route/v1/driving/"
        f"{origin_lon:.6f},{origin_lat:.6f};{dest_lon:.6f},{dest_lat:.6f}"
    )
    params = {"overview": "false"}

    try:
        if client is not None:
            resp = client.get(url, params=params, timeout=OSRM_TIMEOUT_SECONDS)
        else:
            with httpx.Client(timeout=OSRM_TIMEOUT_SECONDS) as tmp_client:
                resp = tmp_client.get(url, params=params)

        if resp.status_code != 200:
            raise RuntimeError(f"OSRM HTTP {resp.status_code}")

        data = resp.json()
        if not isinstance(data, dict) or data.get("code") != "Ok":
            code = data.get("code") if isinstance(data, dict) else "invalid_json"
            raise RuntimeError(f"OSRM returned code '{code}'")

        routes = data.get("routes")
        if not isinstance(routes, list) or not routes:
            raise RuntimeError("OSRM returned empty routes list")

        best = routes[0]
        dist_m = float(best["distance"])
        dur_s = float(best["duration"])
        if not (math.isfinite(dist_m) and math.isfinite(dur_s)) or dist_m < 0 or dur_s < 0:
            raise RuntimeError("OSRM returned invalid distance/duration values")

        road_km = round(dist_m / 1000.0, 2)
        travel_min = round(dur_s / 60.0 + DISPATCH_BUFFER_MINUTES, 1)
        return RouteEstimate(
            routing_source="osrm",
            road_distance_km=road_km,
            straight_line_distance_km=straight_km,
            estimated_travel_minutes=travel_min,
            osrm_used=True,
            routing_note=(
                f"OSRM road-network route: {road_km:.2f} km driving distance "
                f"(+{DISPATCH_BUFFER_MINUTES:.0f} min dispatch buffer; live traffic not included)."
            ),
        )
    except Exception as exc:
        logger.warning("OSRM routing unavailable (%s); falling back to straight-line estimate.", exc)
        return RouteEstimate(
            routing_source="straight_line_estimate_fallback",
            road_distance_km=None,
            straight_line_distance_km=straight_km,
            estimated_travel_minutes=fallback_min,
            osrm_used=False,
            routing_note=(
                f"OSRM road routing unavailable ({exc}); travel time uses a straight-line "
                "fallback estimate ONLY — actual road distance is unknown."
            ),
        )


def _try_osrm_table(
    origin_lat: float,
    origin_lon: float,
    destinations: Sequence[Tuple[float, float]],
    client: httpx.Client,
) -> Optional[List[RouteEstimate]]:
    """
    Fetch driving distances and durations from OSRM /table/v1/driving/ in a single HTTP request.
    Returns None if the table endpoint is unavailable or returns invalid data.
    """
    if len(destinations) > 99:
        return None
    coords = ";".join(
        [f"{origin_lon:.6f},{origin_lat:.6f}"]
        + [f"{d_lon:.6f},{d_lat:.6f}" for d_lat, d_lon in destinations]
    )
    url = f"{OSRM_BASE_URL}/table/v1/driving/{coords}"
    params = {"sources": "0", "annotations": "distance,duration"}
    try:
        resp = client.get(url, params=params, timeout=OSRM_TIMEOUT_SECONDS)
        if resp.status_code != 200:
            return None
        data = resp.json()
        if not isinstance(data, dict) or data.get("code") != "Ok":
            return None
        distances = (data.get("distances") or [None])[0]
        durations = (data.get("durations") or [None])[0]
        if (
            not isinstance(distances, list)
            or not isinstance(durations, list)
            or len(distances) != len(destinations) + 1
            or len(durations) != len(destinations) + 1
        ):
            return None

        estimates: List[RouteEstimate] = []
        for idx, (d_lat, d_lon) in enumerate(destinations, start=1):
            straight_km = haversine_km(origin_lat, origin_lon, d_lat, d_lon)
            dist_raw = distances[idx]
            dur_raw = durations[idx]
            if dist_raw is None or dur_raw is None:
                estimates.append(
                    RouteEstimate(
                        routing_source="straight_line_estimate_fallback",
                        road_distance_km=None,
                        straight_line_distance_km=straight_km,
                        estimated_travel_minutes=estimate_fallback_minutes(straight_km),
                        osrm_used=False,
                        routing_note=(
                            "OSRM table returned no drivable route for this destination; "
                            "travel time uses a straight-line fallback estimate ONLY."
                        ),
                    )
                )
                continue
            dist_m = float(dist_raw)
            dur_s = float(dur_raw)
            if not (math.isfinite(dist_m) and math.isfinite(dur_s)) or dist_m < 0 or dur_s < 0:
                return None
            road_km = round(dist_m / 1000.0, 2)
            travel_min = round(dur_s / 60.0 + DISPATCH_BUFFER_MINUTES, 1)
            estimates.append(
                RouteEstimate(
                    routing_source="osrm",
                    road_distance_km=road_km,
                    straight_line_distance_km=straight_km,
                    estimated_travel_minutes=travel_min,
                    osrm_used=True,
                    routing_note=(
                        f"OSRM road-network route: {road_km:.2f} km driving distance "
                        f"(+{DISPATCH_BUFFER_MINUTES:.0f} min dispatch buffer; live traffic not included)."
                    ),
                )
            )
        return estimates
    except Exception:
        return None


def compute_routes_batch(
    origin_lat: float,
    origin_lon: float,
    destinations: Sequence[Tuple[float, float]],
    max_workers: int = 6,
    client: Optional[httpx.Client] = None,
) -> List[RouteEstimate]:
    """
    Compute routes for multiple destinations using OSRM /table (1 HTTP request)
    with concurrent /route fallback via a shared httpx.Client.

    Preserves destination ordering. When OSRM is disabled or there is <= 1 destination,
    avoids spawning threads.
    """
    if not destinations:
        return []
    if not OSRM_ENABLED or len(destinations) == 1:
        return [
            compute_route(origin_lat, origin_lon, d_lat, d_lon, client=client)
            for d_lat, d_lon in destinations
        ]

    workers = max(1, min(max_workers, len(destinations)))
    if client is not None:
        table_res = _try_osrm_table(origin_lat, origin_lon, destinations, client)
        if table_res is not None:
            return table_res
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(
                pool.map(
                    lambda dest: compute_route(origin_lat, origin_lon, dest[0], dest[1], client=client),
                    destinations,
                )
            )

    with httpx.Client(timeout=OSRM_TIMEOUT_SECONDS) as shared_client:
        table_res = _try_osrm_table(origin_lat, origin_lon, destinations, shared_client)
        if table_res is not None:
            return table_res
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(
                pool.map(
                    lambda dest: compute_route(origin_lat, origin_lon, dest[0], dest[1], client=shared_client),
                    destinations,
                )
            )
