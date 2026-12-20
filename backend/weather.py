"""Hourly forecasts from Open-Meteo (free, no API key, up to 16 days)."""
from __future__ import annotations

import logging
import math
import time
from collections import Counter, OrderedDict
from dataclasses import dataclass
from statistics import mean
from typing import Dict, Iterable, Optional

import httpx

logger = logging.getLogger(__name__)

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
MAX_FORECAST_DAYS = 16
CACHE_TTL_SECONDS = 60 * 60
MAX_CACHE_ENTRIES = 1000
# After Open-Meteo turns us away, wait before asking again rather than adding to a rate limit.
BACKOFF_SECONDS = 10 * 60

HOURLY_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "cloud_cover",
    "cloud_cover_low",
    "cloud_cover_mid",
    "cloud_cover_high",
    "precipitation_probability",
    "visibility",
    "wind_speed_10m",
    "wind_direction_10m",
    "weather_code",
]


@dataclass(frozen=True)
class HourWeather:
    temperature_f: Optional[float]
    humidity: Optional[float]
    cloud_cover: float
    cloud_low: Optional[float]
    cloud_mid: Optional[float]
    cloud_high: Optional[float]
    precipitation_probability: Optional[float]
    visibility_m: Optional[float]
    wind_mph: Optional[float]
    wind_deg: Optional[float]
    weather_code: Optional[int]


@dataclass
class Forecast:
    timezone: str
    hours: Dict[int, HourWeather]  # keyed by UTC unix time at the top of the hour

    def at(self, unix_time: float) -> Optional[HourWeather]:
        return self.hours.get(int(unix_time) // 3600 * 3600)


_cache: "OrderedDict[tuple[float, float], tuple[Forecast, float]]" = OrderedDict()


_status = {"ok": None, "last_error": None, "last_error_at": None, "retry_after": 0.0}


def clear_cache() -> None:
    _cache.clear()
    _status.update(ok=None, last_error=None, last_error_at=None, retry_after=0.0)


def status() -> dict:
    """Whether the last forecast request worked, and why not if it didn't."""
    return {k: v for k, v in _status.items() if k != "retry_after"} | {
        "backing_off": time.time() < _status["retry_after"],
    }


def _failed(key, reason: str, back_off: bool) -> None:
    logger.warning("Open-Meteo forecast failed for %s: %s", key, reason)
    _status.update(ok=False, last_error=reason[:300],
                   last_error_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    if back_off:
        _status["retry_after"] = time.time() + BACKOFF_SECONDS


def parse_forecast(data: dict) -> Forecast:
    hourly = data["hourly"]
    columns = {name: hourly.get(name) or [] for name in HOURLY_VARIABLES}

    def value(name: str, i: int):
        column = columns[name]
        return column[i] if i < len(column) else None

    hours: Dict[int, HourWeather] = {}
    for i, unix_time in enumerate(hourly["time"]):
        cloud_cover = value("cloud_cover", i)
        if cloud_cover is None:
            continue  # An hour without cloud cover is no use for stargazing.
        code = value("weather_code", i)
        hours[int(unix_time)] = HourWeather(
            temperature_f=value("temperature_2m", i),
            humidity=value("relative_humidity_2m", i),
            cloud_cover=cloud_cover,
            cloud_low=value("cloud_cover_low", i),
            cloud_mid=value("cloud_cover_mid", i),
            cloud_high=value("cloud_cover_high", i),
            precipitation_probability=value("precipitation_probability", i),
            visibility_m=value("visibility", i),
            wind_mph=value("wind_speed_10m", i),
            wind_deg=value("wind_direction_10m", i),
            weather_code=int(code) if code is not None else None,
        )
    return Forecast(timezone=data.get("timezone", "UTC"), hours=hours)


async def get_forecast(latitude: float, longitude: float,
                       client: Optional[httpx.AsyncClient] = None) -> Optional[Forecast]:
    """The hourly forecast at a location, or None if it can't be fetched.

    Never invents data: callers must handle None and say so to the user.
    """
    key = (round(latitude, 2), round(longitude, 2))  # ~1 km grid
    cached = _cache.get(key)
    if cached and time.time() - cached[1] < CACHE_TTL_SECONDS:
        _cache.move_to_end(key)
        return cached[0]
    if time.time() < _status["retry_after"]:
        return None

    params = {
        "latitude": key[0],
        "longitude": key[1],
        "hourly": ",".join(HOURLY_VARIABLES),
        "forecast_days": MAX_FORECAST_DAYS,
        "timeformat": "unixtime",
        "timezone": "auto",
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
    }
    try:
        if client is None:
            async with httpx.AsyncClient(timeout=10.0) as own_client:
                response = await own_client.get(OPEN_METEO_URL, params=params)
        else:
            response = await client.get(OPEN_METEO_URL, params=params)
    except httpx.HTTPError as exc:
        _failed(key, f"{type(exc).__name__}: {exc}", back_off=False)
        return None
    if response.status_code != 200:
        # Open-Meteo explains refusals in the body: {"error": true, "reason": "..."}.
        try:
            reason = response.json().get("reason") or response.text
        except ValueError:
            reason = response.text
        _failed(key, f"HTTP {response.status_code}: {reason}",
                back_off=response.status_code == 429 or "limit" in str(reason).lower())
        return None
    try:
        forecast = parse_forecast(response.json())
    except (ValueError, KeyError, TypeError) as exc:
        _failed(key, f"Unreadable forecast: {exc}", back_off=False)
        return None
    _status["ok"] = True

    _cache[key] = (forecast, time.time())
    _cache.move_to_end(key)
    while len(_cache) > MAX_CACHE_ENTRIES:
        _cache.popitem(last=False)
    return forecast


# WMO weather codes -> (short condition, description)
def describe_weather_code(code: Optional[int]) -> tuple[str, str]:
    if code is None:
        return "Unknown", "Unknown"
    if code == 0:
        return "Clear", "Clear Sky"
    if code == 1:
        return "Clear", "Mostly Clear"
    if code == 2:
        return "Clouds", "Partly Cloudy"
    if code == 3:
        return "Clouds", "Overcast"
    if code in (45, 48):
        return "Fog", "Fog"
    if 51 <= code <= 57:
        return "Drizzle", "Drizzle"
    if 61 <= code <= 67 or 80 <= code <= 82:
        return "Rain", "Rain"
    if 71 <= code <= 77 or code in (85, 86):
        return "Snow", "Snow"
    if code >= 95:
        return "Thunderstorm", "Thunderstorm"
    return "Clouds", "Cloudy"


def wind_direction(degrees: Optional[float]) -> str:
    if degrees is None:
        return ""
    directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
                  "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    return directions[round(degrees / 22.5) % 16]


def _mean_direction(degrees: Iterable[Optional[float]]) -> Optional[float]:
    """Circular mean, so 350° and 10° average to 0°, not 180°."""
    radians = [math.radians(d) for d in degrees if d is not None]
    if not radians:
        return None
    x = sum(math.cos(r) for r in radians)
    y = sum(math.sin(r) for r in radians)
    return math.degrees(math.atan2(y, x)) % 360


def summarize(hours: Iterable[HourWeather]) -> Optional[dict]:
    """Average a night's hours into the WeatherConditions fields."""
    hours = list(hours)
    if not hours:
        return None

    def avg(values, default=0.0):
        values = [v for v in values if v is not None]
        return mean(values) if values else default

    temp_f = avg(h.temperature_f for h in hours)
    codes = [h.weather_code for h in hours if h.weather_code is not None]
    # Most common code; ties go to the worse (higher) code.
    code = max(Counter(codes).items(), key=lambda kv: (kv[1], kv[0]))[0] if codes else None
    condition, description = describe_weather_code(code)
    visibility_m = avg((h.visibility_m for h in hours), default=None)

    return {
        "temperature_f": round(temp_f, 1),
        "temperature_c": round((temp_f - 32) * 5 / 9, 1),
        "humidity": round(avg(h.humidity for h in hours)),
        "cloud_cover": round(avg(h.cloud_cover for h in hours)),
        "visibility_miles": round(visibility_m * 0.000621371, 1) if visibility_m is not None else 0.0,
        "wind_speed_mph": round(avg(h.wind_mph for h in hours), 1),
        "wind_direction": wind_direction(_mean_direction(h.wind_deg for h in hours)),
        "condition": condition,
        "condition_description": description,
        "precipitation_chance": round(max((h.precipitation_probability or 0) for h in hours)),
    }
