"""Sun and moon positions over a single observing night.

A "night" is the 24 hours from local noon on its date to local noon the next
day, so the night of 2025-01-10 covers the evening of the 10th and the early
morning of the 11th. All times are timezone-aware; ephem itself works in UTC.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from typing import List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import ephem
from timezonefinder import TimezoneFinder

logger = logging.getLogger(__name__)

ASTRONOMICAL_TWILIGHT_DEG = -18.0
SAMPLE_MINUTES = 10

_timezone_finder = TimezoneFinder()


@lru_cache(maxsize=4096)
def _timezone_name(lat: float, lon: float) -> Optional[str]:
    return _timezone_finder.timezone_at(lat=lat, lng=lon)


def timezone_for(latitude: float, longitude: float) -> ZoneInfo:
    """The IANA time zone at a coordinate, or UTC if none can be found."""
    name = _timezone_name(round(latitude, 3), round(longitude, 3))
    if name:
        try:
            return ZoneInfo(name)
        except ZoneInfoNotFoundError:
            logger.warning("Unknown time zone %s at %s, %s", name, latitude, longitude)
    return ZoneInfo("UTC")


def night_date_for(now: datetime, tz: ZoneInfo) -> date:
    """The date of the night in progress (or about to start) at `now`.

    Before local noon the previous evening's night is still the current one.
    """
    local = now.astimezone(tz)
    return local.date() if local.hour >= 12 else local.date() - timedelta(days=1)


def night_bounds(night_date: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(night_date, time(12), tzinfo=tz)
    end = datetime.combine(night_date + timedelta(days=1), time(12), tzinfo=tz)
    return start, end


def _to_ephem(dt: datetime) -> ephem.Date:
    return ephem.Date(dt.astimezone(timezone.utc).replace(tzinfo=None))


def _from_ephem(d: ephem.Date) -> datetime:
    return d.datetime().replace(tzinfo=timezone.utc)


def moon_phase(when: datetime) -> tuple[str, float]:
    """Phase name and illuminated percentage (0-100) of the moon at `when`."""
    d = _to_ephem(when)
    illumination = ephem.Moon(d).moon_phase * 100

    previous_new = ephem.previous_new_moon(d)
    next_new = ephem.next_new_moon(d)
    lunation = (d - previous_new) / (next_new - previous_new)  # 0 new, 0.5 full

    if lunation < 0.03 or lunation > 0.97:
        name = "New Moon"
    elif lunation < 0.22:
        name = "Waxing Crescent"
    elif lunation < 0.28:
        name = "First Quarter"
    elif lunation < 0.47:
        name = "Waxing Gibbous"
    elif lunation < 0.53:
        name = "Full Moon"
    elif lunation < 0.72:
        name = "Waning Gibbous"
    elif lunation < 0.78:
        name = "Last Quarter"
    else:
        name = "Waning Crescent"
    return name, illumination


@dataclass(frozen=True)
class Sample:
    when: datetime  # UTC
    sun_alt: float  # degrees
    moon_alt: float  # degrees


@dataclass
class NightAstronomy:
    night_date: date
    tz: ZoneInfo
    latitude: float
    longitude: float
    samples: List[Sample]
    sunset: Optional[datetime]
    sunrise: Optional[datetime]
    dark_start: Optional[datetime]  # end of evening astronomical twilight
    dark_end: Optional[datetime]  # start of morning astronomical twilight
    moonrise: Optional[datetime]
    moonset: Optional[datetime]
    moon_phase: str
    moon_illumination: float  # percent, at local midnight

    @property
    def sample_hours(self) -> float:
        return SAMPLE_MINUTES / 60

    def dark_hours(self) -> float:
        return sum(1 for s in self.samples if s.sun_alt <= ASTRONOMICAL_TWILIGHT_DEG) * self.sample_hours

    def moon_free_dark_hours(self) -> float:
        return sum(
            1 for s in self.samples
            if s.sun_alt <= ASTRONOMICAL_TWILIGHT_DEG and s.moon_alt <= 0
        ) * self.sample_hours


def _observer(latitude: float, longitude: float) -> ephem.Observer:
    observer = ephem.Observer()
    observer.lat = str(latitude)
    observer.lon = str(longitude)
    return observer


def _next_event(observer: ephem.Observer, body, start: datetime, end: datetime,
                rising: bool, horizon: str = "0", use_center: bool = False) -> Optional[datetime]:
    """The body's next rising or setting between start and end, if any."""
    observer.date = _to_ephem(start)
    observer.horizon = horizon
    try:
        found = (observer.next_rising if rising else observer.next_setting)(body, use_center=use_center)
    except (ephem.AlwaysUpError, ephem.NeverUpError):
        return None
    finally:
        observer.horizon = "0"
    when = _from_ephem(found)
    return when if when < end else None


def compute_night(latitude: float, longitude: float, night_date: date,
                  tz: Optional[ZoneInfo] = None) -> NightAstronomy:
    """The sun and moon over one night. The result is shared between callers: don't modify it."""
    return _compute_night(latitude, longitude, night_date, tz or timezone_for(latitude, longitude))


# A night's sky depends only on the place and the date, and the dark sky zones are fixed,
# so every visitor near the same zones reuses the work (~31 nights x 257 zones fits).
@lru_cache(maxsize=8192)
def _compute_night(latitude: float, longitude: float, night_date: date, tz: ZoneInfo) -> NightAstronomy:
    start, end = night_bounds(night_date, tz)
    start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)

    observer = _observer(latitude, longitude)
    sun, moon = ephem.Sun(), ephem.Moon()

    samples: List[Sample] = []
    step = timedelta(minutes=SAMPLE_MINUTES)
    t = start_utc
    while t < end_utc:
        observer.date = _to_ephem(t)
        sun.compute(observer)
        moon.compute(observer)
        samples.append(Sample(t, math.degrees(sun.alt), math.degrees(moon.alt)))
        t += step

    sunset = _next_event(observer, sun, start_utc, end_utc, rising=False)
    sunrise = _next_event(observer, sun, sunset or start_utc, end_utc, rising=True)

    twilight = str(ASTRONOMICAL_TWILIGHT_DEG)
    dark_start = _next_event(observer, sun, start_utc, end_utc, rising=False,
                             horizon=twilight, use_center=True)
    dark_end = _next_event(observer, sun, dark_start or start_utc, end_utc, rising=True,
                           horizon=twilight, use_center=True)
    if dark_start is None or dark_end is None:
        # Polar night (dark all window) or no darkness at all: read it off the samples.
        dark = [s.when for s in samples if s.sun_alt <= ASTRONOMICAL_TWILIGHT_DEG]
        dark_start = dark_start or (dark[0] if dark else None)
        dark_end = dark_end or (dark[-1] + step if dark else None)

    moonrise = _next_event(observer, moon, start_utc, end_utc, rising=True)
    moonset = _next_event(observer, moon, start_utc, end_utc, rising=False)

    midnight = datetime.combine(night_date + timedelta(days=1), time(0), tzinfo=tz)
    phase, illumination = moon_phase(midnight)

    return NightAstronomy(
        night_date=night_date,
        tz=tz,
        latitude=latitude,
        longitude=longitude,
        samples=samples,
        sunset=sunset,
        sunrise=sunrise,
        dark_start=dark_start,
        dark_end=dark_end,
        moonrise=moonrise,
        moonset=moonset,
        moon_phase=phase,
        moon_illumination=illumination,
    )
