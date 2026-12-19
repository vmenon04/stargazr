"""Bortle class (light pollution) at a location.

Read from Clear Outside's forecast page, which shows the Bortle class for any
coordinate. When that fails, fall back to a rough estimate from the distance
to a few large cities, and say it's an estimate.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Dict, Tuple

import httpx
from geopy.distance import geodesic

logger = logging.getLogger(__name__)

CACHE_TTL_SECONDS = 24 * 60 * 60  # light pollution doesn't change day to day
ESTIMATE_TTL_SECONDS = 10 * 60  # retry the real source soon after a failure
_cache: Dict[Tuple[float, float], Tuple[int, bool, float]] = {}  # value, estimated, expires at

MAJOR_CITIES = [
    (40.7128, -74.0060),  # New York
    (34.0522, -118.2437),  # Los Angeles
    (41.8781, -87.6298),  # Chicago
    (29.7604, -95.3698),  # Houston
    (33.4484, -112.0740),  # Phoenix
    (39.7392, -104.9903),  # Denver
    (37.7749, -122.4194),  # San Francisco
    (47.6062, -122.3321),  # Seattle
    (25.7617, -80.1918),  # Miami
    (42.3601, -71.0589),  # Boston
    (51.5074, -0.1278),  # London
    (48.8566, 2.3522),  # Paris
    (35.6762, 139.6503),  # Tokyo
    (55.7558, 37.6176),  # Moscow
]


def parse_bortle(html: str) -> int | None:
    match = re.search(r"<strong>Class\s+(\d+)</strong>", html)
    if match:
        return min(max(int(match.group(1)), 1), 9)
    match = re.search(r"Bortle\.\s*&nbsp;<strong>([\d.]+)</strong>", html)
    if match:
        return min(max(int(round(float(match.group(1)))), 1), 9)
    return None


def estimate_bortle(latitude: float, longitude: float) -> int:
    nearest_km = min(geodesic((latitude, longitude), city).kilometers for city in MAJOR_CITIES)
    if nearest_km < 10:
        return 8
    if nearest_km < 50:
        return 6
    if nearest_km < 100:
        return 4
    if nearest_km < 200:
        return 3
    return 2


async def get_bortle(latitude: float, longitude: float) -> tuple[int, bool]:
    """(Bortle class 1-9, whether it is an estimate rather than measured)."""
    key = (round(latitude, 2), round(longitude, 2))
    cached = _cache.get(key)
    if cached and time.time() < cached[2]:
        return cached[0], cached[1]

    url = f"https://clearoutside.com/forecast/{key[0]:.2f}/{key[1]:.2f}"
    bortle = None
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            bortle = parse_bortle(response.text)
        if bortle is None:
            logger.warning("Could not find a Bortle class on %s", url)
    except httpx.HTTPError as exc:
        logger.warning("Clear Outside request failed for %s: %s", key, exc)

    if bortle is not None:
        result = (bortle, False)
    else:
        result = (estimate_bortle(latitude, longitude), True)
    ttl = ESTIMATE_TTL_SECONDS if result[1] else CACHE_TTL_SECONDS
    _cache[key] = (result[0], result[1], time.time() + ttl)
    return result


def describe_bortle(bortle: int) -> str:
    return {
        1: "Excellent dark-sky site",
        2: "Typical truly dark site",
        3: "Rural sky",
        4: "Rural/suburban transition",
        5: "Suburban sky",
        6: "Bright suburban sky",
        7: "Suburban/urban transition",
        8: "City sky",
        9: "Inner-city sky",
    }.get(bortle, "Unknown")
