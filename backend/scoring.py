"""How good a night is for stargazing, judged hour by hour.

Every 10-minute sample of the night gets a quality from 0 to 1:

    darkness = how far the sun is below the horizon, less moonlight if the moon is up
    weather  = clear sky, dry air, good visibility, no rain (1 when no forecast)
    quality  = darkness * weather

The night's score rewards both how good its best stretch is and how long the
good stretch lasts, and is then capped by the site's light pollution (Bortle).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import mean
from typing import List, Optional, Sequence

from astronomy import ASTRONOMICAL_TWILIGHT_DEG, NightAstronomy, SAMPLE_MINUTES
from weather import MAX_FORECAST_DAYS, Forecast, HourWeather

NAUTICAL_TWILIGHT_DEG = -12.0
GOOD_QUALITY = 0.5  # a sample at least this good counts toward the best window
FULL_CREDIT_HOURS = 5.0  # this many good hours earns the full duration credit
MIN_PEAK_HOURS = 2.0  # the peak is judged over at least this long
FORECAST_COVERAGE = 0.9  # share of the night's hours the forecast must cover
MAX_MOON_PENALTY = 0.85  # even a high full moon leaves the brightest stars


def sky_factor(bortle: int) -> float:
    """1.0 for a pristine Bortle 1 sky, down to 0.2 for an inner-city Bortle 9."""
    bortle = min(max(bortle, 1), 9)
    return 1.0 - 0.8 * (bortle - 1) / 8


def sun_factor(sun_alt: float) -> float:
    """1 in full astronomical darkness, 0 above nautical twilight, linear between."""
    if sun_alt <= ASTRONOMICAL_TWILIGHT_DEG:
        return 1.0
    if sun_alt >= NAUTICAL_TWILIGHT_DEG:
        return 0.0
    return (NAUTICAL_TWILIGHT_DEG - sun_alt) / (NAUTICAL_TWILIGHT_DEG - ASTRONOMICAL_TWILIGHT_DEG)


def moon_penalty(moon_alt: float, illumination: float) -> float:
    """Sky brightening from the moon, 0-MAX_MOON_PENALTY. `illumination` is 0-1.

    Zero when the moon is below the horizon; grows with its phase and altitude.
    """
    if moon_alt <= 0:
        return 0.0
    altitude_weight = min(1.0, 0.35 + moon_alt / 40)
    return min(MAX_MOON_PENALTY, illumination * altitude_weight)


def weather_factor(hour: HourWeather) -> float:
    """0-1 for how much of the sky the weather leaves usable."""
    layers = [hour.cloud_low, hour.cloud_mid, hour.cloud_high]
    if all(v is not None for v in layers):
        # Thin high cloud dims the sky less than low and mid-level cloud.
        cloud = max(hour.cloud_low, hour.cloud_mid, 0.6 * hour.cloud_high)
    else:
        cloud = hour.cloud_cover
    factor = 1 - min(cloud, 100) / 100

    if hour.precipitation_probability is not None:
        factor *= 1 - 0.6 * hour.precipitation_probability / 100
    if hour.humidity is not None and hour.humidity > 70:
        factor *= 1 - 0.4 * (min(hour.humidity, 100) - 70) / 30  # haze and dew
    if hour.visibility_m is not None and hour.visibility_m < 10_000:
        factor *= max(0.3, hour.visibility_m / 10_000)
    return max(0.0, min(1.0, factor))


@dataclass
class NightScore:
    night_score: float  # 0-100, everything combined
    astronomy_score: float  # 0-100, darkness and moon only
    weather_score: Optional[float]  # 0-100, None without a forecast
    best_start: Optional[datetime]
    best_end: Optional[datetime]
    dark_hours: float
    moon_free_dark_hours: float
    good_hours: float
    weather_hours: List[HourWeather]
    hourly: List[dict]
    description: str
    notes: List[str] = field(default_factory=list)


def _best_run(values: Sequence[float]) -> Optional[tuple[int, int]]:
    """Indices (first, last) of the stretch with the most quality above GOOD_QUALITY."""
    best, best_range = 0.0, None
    running, run_start = 0.0, 0
    for i, value in enumerate(values):
        if running <= 0:
            running, run_start = 0.0, i
        running += value - GOOD_QUALITY
        if running > best:
            best, best_range = running, (run_start, i)
    return best_range


def _best_rolling_mean(values: Sequence[float], width: int) -> float:
    width = min(width, len(values))
    window = sum(values[:width])
    best = window
    for i in range(width, len(values)):
        window += values[i] - values[i - width]
        best = max(best, window)
    return best / width


def _score(values: Sequence[float], sky: float) -> tuple[float, Optional[tuple[int, int]], float]:
    if not values:
        return 0.0, None, 0.0
    run = _best_run(values)
    min_samples = int(MIN_PEAK_HOURS * 60 / SAMPLE_MINUTES)
    if run and run[1] - run[0] + 1 >= min_samples:
        peak = mean(values[run[0]:run[1] + 1])
    else:
        # A short break in the clouds isn't worth a trip: judge the best couple of hours instead.
        peak = _best_rolling_mean(values, min_samples)
    good_hours = sum(1 for v in values if v >= GOOD_QUALITY) * SAMPLE_MINUTES / 60
    score = 100 * sky * (0.6 * peak + 0.4 * min(1.0, good_hours / FULL_CREDIT_HOURS))
    return round(score, 1), run, good_hours


def format_time(when: Optional[datetime], astro: NightAstronomy) -> Optional[str]:
    return when.astimezone(astro.tz).strftime("%H:%M") if when else None


def format_clock(when: Optional[datetime], astro: NightAstronomy) -> str:
    """12-hour time for sentences: "9 PM", "9:30 PM", "midnight"."""
    if when is None:
        return ""
    local = when.astimezone(astro.tz)
    if local.hour == 0 and local.minute == 0:
        return "midnight"
    hour = local.hour % 12 or 12
    suffix = "AM" if local.hour < 12 else "PM"
    return f"{hour} {suffix}" if local.minute == 0 else f"{hour}:{local.minute:02d} {suffix}"


def quality_label(score: float) -> str:
    score = round(score)  # match the rounded score users see
    if score >= 80:
        return "Excellent"
    if score >= 60:
        return "Good"
    if score >= 40:
        return "Fair"
    if score >= 20:
        return "Poor"
    return "Very poor"


def score_night(astro: NightAstronomy, forecast: Optional[Forecast], bortle: int,
                now: Optional[datetime] = None) -> NightScore:
    """Score one night. Samples that end before `now` are ignored."""
    sky = sky_factor(bortle)
    illumination = astro.moon_illumination / 100
    step = timedelta(minutes=SAMPLE_MINUTES)

    considered = [
        s for s in astro.samples
        if sun_factor(s.sun_alt) > 0 and (now is None or s.when + step > now)
    ]

    darkness, factors, hours_used = [], [], []
    for s in considered:
        darkness.append(sun_factor(s.sun_alt) * (1 - moon_penalty(s.moon_alt, illumination)))
        hour = forecast.at(s.when.timestamp()) if forecast else None
        factors.append(weather_factor(hour) if hour else None)
        if hour and hour not in hours_used:
            hours_used.append(hour)

    weather = [w for w in factors if w is not None]
    # Only trust the weather if the forecast covers (nearly) all of the night;
    # a night at the forecast's edge is scored like one beyond it.
    has_forecast = bool(considered) and len(weather) >= FORECAST_COVERAGE * len(considered)
    if has_forecast:
        typical = mean(weather)
        combined = [d * (w if w is not None else typical) for d, w in zip(darkness, factors)]
        weather_hours = hours_used
    else:
        weather, weather_hours, combined = [], [], list(darkness)

    astronomy_score, _, _ = _score(darkness, sky)
    night_score, run, good_hours = _score(combined, sky)
    weather_score = round(100 * mean(weather), 1) if weather else None
    window_weather = (
        round(100 * mean(w for w in factors[run[0]:run[1] + 1] if w is not None), 1)
        if run and has_forecast and any(w is not None for w in factors[run[0]:run[1] + 1]) else None
    )
    best_start = considered[run[0]].when if run else None
    best_end = considered[run[1]].when + step if run else None

    hourly = []
    for s in astro.samples:
        local = s.when.astimezone(astro.tz)
        if s.sun_alt >= 0 or local.minute != 0:
            continue
        hour = forecast.at(s.when.timestamp()) if forecast and has_forecast else None
        dark = sun_factor(s.sun_alt) * (1 - moon_penalty(s.moon_alt, illumination))
        quality = dark * weather_factor(hour) if hour else dark
        hourly.append({
            "time": local.isoformat(),
            "sun_altitude": round(s.sun_alt, 1),
            "moon_altitude": round(s.moon_alt, 1),
            "cloud_cover": round(hour.cloud_cover) if hour else None,
            "score": round(100 * sky * quality, 1),
        })

    notes = []
    if forecast is None:
        notes.append("Weather forecast unavailable: this score reflects only darkness and the moon.")
    elif not has_forecast and considered:
        notes.append(f"Beyond the {MAX_FORECAST_DAYS}-day weather forecast: this score reflects only "
                     "darkness and the moon. Check back closer to the date.")
    if now is not None and len(considered) < sum(1 for s in astro.samples if sun_factor(s.sun_alt) > 0):
        notes.append("Part of this night has already passed; only the remaining hours are scored.")

    result = NightScore(
        night_score=night_score,
        astronomy_score=astronomy_score,
        weather_score=weather_score,
        best_start=best_start,
        best_end=best_end,
        dark_hours=round(astro.dark_hours(), 1),
        moon_free_dark_hours=round(astro.moon_free_dark_hours(), 1),
        # Reported hours count only full darkness, so they never exceed dark_hours.
        good_hours=round(sum(
            1 for s, q in zip(considered, combined)
            if q >= GOOD_QUALITY and s.sun_alt <= ASTRONOMICAL_TWILIGHT_DEG
        ) * SAMPLE_MINUTES / 60, 1),
        weather_hours=weather_hours,
        hourly=hourly,
        description="",
        notes=notes,
    )
    result.description = describe(astro, result, has_darkness=bool(considered), window_weather=window_weather)
    return result


def describe(astro: NightAstronomy, score: NightScore, has_darkness: bool,
             window_weather: Optional[float] = None) -> str:
    if not has_darkness:
        return ("The sky doesn't get dark enough for stargazing this night: "
                "the sun stays less than 12° below the horizon.")

    sentences = []
    label = quality_label(score.night_score)
    if score.best_start and score.best_end:
        sentences.append(f"{label} night, best from {format_clock(score.best_start, astro)} "
                         f"to {format_clock(score.best_end, astro)}.")
    else:
        sentences.append(f"{label} night, with no stretch of good viewing.")

    illumination = astro.moon_illumination
    if score.dark_hours == 0:
        sentences.append("The sky never gets fully dark; the best it gets is twilight.")
    elif illumination < 10 or score.moon_free_dark_hours >= score.dark_hours - 0.1:
        sentences.append("The moon is out of the way all through the dark hours.")
    elif score.moon_free_dark_hours < 0.1:
        sentences.append(f"A {illumination:.0f}% lit moon is up all through the dark hours.")
    elif astro.moonset and astro.dark_start and astro.dark_end and astro.dark_start < astro.moonset < astro.dark_end:
        sentences.append(f"The {illumination:.0f}% lit moon sets at {format_clock(astro.moonset, astro)}.")
    elif astro.moonrise and astro.dark_start and astro.dark_end and astro.dark_start < astro.moonrise < astro.dark_end:
        sentences.append(f"The {illumination:.0f}% lit moon rises at {format_clock(astro.moonrise, astro)}.")

    if window_weather is not None:
        # Describe the weather when it matters: during the best window.
        if window_weather >= 80:
            sentences.append("Skies should be clear then.")
        elif window_weather >= 50:
            sentences.append("Expect some cloud then.")
        else:
            sentences.append("Expect a fair amount of cloud even then.")
        if score.weather_score is not None and score.weather_score < 50 <= window_weather:
            sentences.append("The rest of the night looks cloudier.")
    elif score.weather_score is not None:
        if score.weather_score >= 80:
            sentences.append("Clear skies are forecast.")
        elif score.weather_score >= 50:
            sentences.append("Some cloud is forecast.")
        elif score.weather_score >= 20:
            sentences.append("Mostly cloudy skies are forecast.")
        else:
            sentences.append("Overcast or wet weather is forecast.")
    return " ".join(sentences)
