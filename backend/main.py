import asyncio
import json
import logging
import os
from datetime import datetime, time, timedelta, timezone
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from geopy.distance import geodesic
from pydantic import BaseModel, Field
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

import weather
from astronomy import NightAstronomy, compute_night, night_date_for, timezone_for
from lightpollution import describe_bortle, get_bortle
from scoring import NightScore, format_time, score_night

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("stargazr")
security_logger = logging.getLogger("stargazr.security")

MAX_RECOMMENDATION_DAYS = 30

app = FastAPI(title="Stargazr API", version="2.0.0")

# Rate limiting
rate_limit_per_minute = os.getenv("RATE_LIMIT_PER_MINUTE", "60")
limiter = Limiter(key_func=get_remote_address, default_limits=[f"{rate_limit_per_minute}/minute"])
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={"detail": {
            "error": "Rate limit exceeded",
            "message": "Too many requests. Please wait a moment before trying again.",
            "retry_after": 60,
            "limit": str(exc.detail),
        }},
        headers={"Retry-After": "60"},
    )


allowed_origins = [o.strip() for o in os.getenv(
    "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")]
trusted_hosts = [h.strip() for h in os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1").split(",")]

app.add_middleware(TrustedHostMiddleware, allowed_hosts=trusted_hosts)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def validate_request(request: Request, call_next):
    # Raising HTTPException inside middleware becomes a 500, so return responses directly.
    content_length = request.headers.get("content-length")
    if content_length:
        if not content_length.isdigit():
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length"})
        if int(content_length) > 1024 * 1024:
            return JSONResponse(status_code=413, content={"detail": "Request too large"})

    user_agent = request.headers.get("user-agent", "").lower()
    if any(agent in user_agent for agent in ["sqlmap", "nikto", "nmap", "masscan", "zap"]):
        security_logger.warning("Suspicious User-Agent %r from %s", user_agent, get_remote_address(request))
        return JSONResponse(status_code=403, content={"detail": "Forbidden"})

    return await call_next(request)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    production = os.getenv("ENVIRONMENT") == "production"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["X-Robots-Tag"] = "index, follow" if production else "noindex, nofollow"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    if production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"
    if "server" in response.headers:
        del response.headers["server"]
    return response


# ---- Models ----

class LocationInput(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    # Any script: place names come from a worldwide search ("Mont-Mégantic", "São Paulo").
    name: Optional[str] = Field(None, max_length=100, min_length=1, pattern=r"^[\w\s\-.,()']+$")


class WeatherConditions(BaseModel):
    """The weather averaged over the night's dark hours."""
    temperature_f: float
    temperature_c: float
    humidity: int
    cloud_cover: int
    visibility_miles: float
    wind_speed_mph: float
    wind_direction: str
    condition: str
    condition_description: str
    weather_score: float  # 0-100, higher is better for stargazing
    precipitation_chance: int  # highest chance in any hour of the night


class DarkSkyZone(BaseModel):
    name: str
    latitude: float
    longitude: float
    bortle_scale: int
    designation_type: Optional[str] = "Undesignated"
    distance_miles: float
    description: str


class HourlyCondition(BaseModel):
    time: str  # local ISO 8601 with offset
    sun_altitude: float
    moon_altitude: float
    cloud_cover: Optional[int]
    score: float  # 0-100


class AstronomicalConditions(BaseModel):
    # Times are HH:MM in the observing site's local time zone.
    moon_phase: str
    moon_illumination: float
    moon_rise_time: Optional[str]
    moon_set_time: Optional[str]
    best_viewing_start: Optional[str]  # None when no stretch of the night is good
    best_viewing_end: Optional[str]
    visibility_score: float  # 0-100, darkness and moon only
    night_score: float  # 0-100, darkness, moon, weather and light pollution combined
    conditions_description: str
    bortle_scale: int
    bortle_scale_estimated: bool
    bortle_scale_source: str
    timezone: str
    timezone_abbreviation: str
    sunset_time: Optional[str]
    sunrise_time: Optional[str]
    darkness_start: Optional[str]
    darkness_end: Optional[str]
    dark_hours: float
    moon_free_dark_hours: float
    good_hours: float
    weather_available: bool
    notes: List[str]
    hourly: List[HourlyCondition]
    weather: Optional[WeatherConditions] = None


class HomeSky(BaseModel):
    bortle_scale: int
    estimated: bool
    description: str


class OutlookNight(BaseModel):
    date: str  # the night's local date: the evening it starts
    weather_available: bool
    best_place: Optional[int]  # index into `places` of the highest-scoring place that night
    places: List[Optional[AstronomicalConditions]]  # one per place, in the order of `places`


class Outlook(BaseModel):
    home: HomeSky
    places: List[DarkSkyZone]
    nights: List[OutlookNight]


class StargazingRecommendation(BaseModel):
    date: str  # the night's local date: the evening it starts
    conditions: AstronomicalConditions
    dark_sky_zones: List[DarkSkyZone]


# ---- Dark sky zones ----

def load_dark_sky_zones() -> list:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dark_sky_zones.json")
    try:
        with open(path, encoding="utf-8") as f:
            zones = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        logger.error("Could not load dark sky zones: %s", exc)
        return []
    required = ("name", "latitude", "longitude", "bortle_scale", "description")
    return [z for z in zones if all(z.get(k) is not None for k in required)]


DARK_SKY_ZONES = load_dark_sky_zones()


def zones_by_distance(latitude: float, longitude: float) -> List[DarkSkyZone]:
    origin = (latitude, longitude)
    zones = [
        DarkSkyZone(
            name=z["name"],
            latitude=z["latitude"],
            longitude=z["longitude"],
            bortle_scale=z["bortle_scale"],
            designation_type=z.get("designation_type") or "Undesignated",
            distance_miles=round(geodesic(origin, (z["latitude"], z["longitude"])).miles, 1),
            description=z["description"],
        )
        for z in DARK_SKY_ZONES
    ]
    return sorted(zones, key=lambda z: z.distance_miles)


# ---- Building responses ----

def build_conditions(astro: NightAstronomy, score: NightScore, bortle: int,
                     bortle_estimated: bool, bortle_source: str) -> AstronomicalConditions:
    summary = weather.summarize(score.weather_hours)
    weather_conditions = (
        WeatherConditions(**summary, weather_score=score.weather_score)
        if summary and score.weather_score is not None else None
    )
    local_midnight = datetime.combine(astro.night_date + timedelta(days=1), time(0), tzinfo=astro.tz)
    return AstronomicalConditions(
        moon_phase=astro.moon_phase,
        moon_illumination=round(astro.moon_illumination, 1),
        moon_rise_time=format_time(astro.moonrise, astro),
        moon_set_time=format_time(astro.moonset, astro),
        best_viewing_start=format_time(score.best_start, astro),
        best_viewing_end=format_time(score.best_end, astro),
        visibility_score=score.astronomy_score,
        night_score=score.night_score,
        conditions_description=score.description,
        bortle_scale=bortle,
        bortle_scale_estimated=bortle_estimated,
        bortle_scale_source=bortle_source,
        timezone=str(astro.tz.key),
        timezone_abbreviation=local_midnight.tzname() or "",
        sunset_time=format_time(astro.sunset, astro),
        sunrise_time=format_time(astro.sunrise, astro),
        darkness_start=format_time(astro.dark_start, astro),
        darkness_end=format_time(astro.dark_end, astro),
        dark_hours=score.dark_hours,
        moon_free_dark_hours=score.moon_free_dark_hours,
        good_hours=score.good_hours,
        weather_available=score.weather_score is not None,
        notes=score.notes,
        hourly=[HourlyCondition(**h) for h in score.hourly],
        weather=weather_conditions,
    )


async def forecast_nights(latitude: float, longitude: float, nights: int, bortle: int,
                          now: Optional[datetime] = None):
    """[(astronomy, score)] for the next `nights` nights at a site, starting tonight."""
    now = now or datetime.now(timezone.utc)
    tz = timezone_for(latitude, longitude)
    first = night_date_for(now, tz)

    forecast_task = asyncio.create_task(weather.get_forecast(latitude, longitude))
    # The sun and moon sampling is CPU work; keep it off the event loop.
    astros = await asyncio.to_thread(
        lambda: [compute_night(latitude, longitude, first + timedelta(days=i), tz) for i in range(nights)]
    )
    forecast = await forecast_task
    return [(astro, score_night(astro, forecast, bortle, now=now)) for astro in astros]


# ---- Endpoints ----

@app.get("/")
async def root():
    return {"message": "Stargazr API", "version": app.version}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "weather": weather.status()}


@app.post("/find-dark-sky-zones")
@limiter.limit("30/minute")
async def find_dark_sky_zones(request: Request, location: LocationInput, limit: int = 0):
    """The dark sky zones nearest a location (limit 0 = all)."""
    zones = zones_by_distance(location.latitude, location.longitude)
    return {"dark_sky_zones": zones if limit <= 0 else zones[:limit]}


@app.post("/stargazing-recommendations")
@limiter.limit("20/minute")
async def get_stargazing_recommendations(request: Request, location: LocationInput,
                                         zone_name: Optional[str] = None, days: int = 7):
    """The next `days` nights (1-30) at a dark sky zone, best night first.

    Nights beyond the weather forecast come after those within it, scored on
    darkness and the moon only.

    Uses `zone_name` if given, otherwise the zone nearest the location.
    """
    days = min(max(days, 1), MAX_RECOMMENDATION_DAYS)
    zones = zones_by_distance(location.latitude, location.longitude)

    if zone_name:
        zone = next((z for z in zones if z.name == zone_name), None)
        if zone is None:
            raise HTTPException(status_code=404, detail=f"Zone '{zone_name}' not found")
    else:
        zone = zones[0] if zones else None

    if zone:
        latitude, longitude = zone.latitude, zone.longitude
        bortle, estimated, source = zone.bortle_scale, False, f"Dark Sky Zone: {zone.name}"
    else:
        latitude, longitude = location.latitude, location.longitude
        bortle, estimated = await get_bortle(latitude, longitude)
        source = "Estimated based on location" if estimated else "Clear Outside"

    nights = await forecast_nights(latitude, longitude, days, bortle)
    recommendations = [
        StargazingRecommendation(
            date=astro.night_date.isoformat(),
            conditions=build_conditions(astro, score, bortle, estimated, source),
            dark_sky_zones=zones[:3],
        )
        for astro, score in nights
    ]
    # Nights with a weather forecast first: a moon-only score can't be compared with one
    # that includes clouds.
    recommendations.sort(key=lambda r: (r.conditions.weather_available, r.conditions.night_score),
                         reverse=True)
    return {"recommendations": recommendations}


@app.post("/outlook")
@limiter.limit("20/minute")
async def get_outlook(request: Request, location: LocationInput, places: int = 6, days: int = 30):
    """Every night for the next `days` (1-30) at the `places` (1-10) nearest dark sky zones.

    Ranks place and night together: each night names its best place. Also reports the
    light pollution at the location itself.
    """
    days = min(max(days, 1), MAX_RECOMMENDATION_DAYS)
    zones = zones_by_distance(location.latitude, location.longitude)[:min(max(places, 1), 10)]

    async def place_nights(zone: DarkSkyZone):
        nights = await forecast_nights(zone.latitude, zone.longitude, days, zone.bortle_scale)
        source = f"Dark Sky Zone: {zone.name}"
        return {astro.night_date.isoformat(): build_conditions(astro, score, zone.bortle_scale, False, source)
                for astro, score in nights}

    home_task = asyncio.create_task(get_bortle(location.latitude, location.longitude))
    per_place = await asyncio.gather(*(place_nights(z) for z in zones))
    home_bortle, home_estimated = await home_task

    dates = sorted({d for nights in per_place for d in nights})[:days]
    outlook_nights = []
    for d in dates:
        row = [nights.get(d) for nights in per_place]
        # Ties go to the nearer place.
        scored = [(c.night_score, -i) for i, c in enumerate(row) if c is not None]
        outlook_nights.append(OutlookNight(
            date=d,
            weather_available=any(c is not None and c.weather_available for c in row),
            best_place=-max(scored)[1] if scored else None,
            places=row,
        ))
    return Outlook(
        home=HomeSky(bortle_scale=home_bortle, estimated=home_estimated, description=describe_bortle(home_bortle)),
        places=zones,
        nights=outlook_nights,
    )


@app.post("/current-location-conditions")
@limiter.limit("60/minute")
async def get_current_location_conditions(request: Request, location: LocationInput):
    """Tonight's conditions at the location itself."""
    bortle, estimated = await get_bortle(location.latitude, location.longitude)
    source = "Estimated based on location" if estimated else "Clear Outside"
    [(astro, score)] = await forecast_nights(location.latitude, location.longitude, 1, bortle)
    return {
        "location": location,
        "date": astro.night_date.isoformat(),
        "conditions": build_conditions(astro, score, bortle, estimated, source),
    }


@app.get("/bortle-scale/{latitude}/{longitude}")
@limiter.limit("60/minute")
async def get_bortle_scale_endpoint(request: Request, latitude: float, longitude: float):
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise HTTPException(status_code=400, detail="Coordinates out of range")
    bortle, estimated = await get_bortle(latitude, longitude)
    return {
        "latitude": latitude,
        "longitude": longitude,
        "bortle_scale": bortle,
        "estimated": estimated,
        "source": "Estimated based on location" if estimated else "Clear Outside",
        "description": describe_bortle(bortle),
    }


@app.get("/weather-forecast/{latitude}/{longitude}")
@limiter.limit("30/minute")
async def get_weather_forecast_endpoint(request: Request, latitude: float, longitude: float, days: int = 5):
    """The weather over each of the next `days` nights (1-30) at a location.

    Nights beyond the forecast are left out.
    """
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise HTTPException(status_code=400, detail="Coordinates out of range")
    if not 1 <= days <= MAX_RECOMMENDATION_DAYS:
        raise HTTPException(status_code=400, detail=f"Days must be between 1 and {MAX_RECOMMENDATION_DAYS}")

    nights = await forecast_nights(latitude, longitude, days, bortle=1)
    forecasts = []
    for astro, score in nights:
        summary = weather.summarize(score.weather_hours)
        if summary and score.weather_score is not None:
            forecasts.append({
                "date": astro.night_date.isoformat(),
                "weather": WeatherConditions(**summary, weather_score=score.weather_score),
            })
    return {"latitude": latitude, "longitude": longitude, "forecasts": forecasts}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
