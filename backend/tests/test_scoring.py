import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from astronomy import compute_night
from conftest import make_forecast, make_hour
from scoring import moon_penalty, score_night, sky_factor, sun_factor, weather_factor

NYC = (40.7128, -74.0060)
NEW_YORK = ZoneInfo("America/New_York")
NEW_MOON_NIGHT = date(2025, 1, 29)
FULL_MOON_NIGHT = date(2025, 1, 13)


def night_forecast(night_date, cloud_at=lambda t: 0.0):
    start = datetime.combine(night_date, datetime.min.time(), tzinfo=NEW_YORK)
    return make_forecast(start, 72, cloud_at)


def test_factor_bounds():
    assert sky_factor(1) == 1.0 and sky_factor(9) == pytest.approx(0.2) and sky_factor(5) > sky_factor(6)
    assert sun_factor(-30) == 1.0 and sun_factor(-5) == 0.0 and 0 < sun_factor(-15) < 1
    assert moon_penalty(-10, 1.0) == 0.0
    assert moon_penalty(60, 1.0) > moon_penalty(5, 1.0) > moon_penalty(5, 0.2)
    assert moon_penalty(90, 1.0) <= 0.85


def test_weather_factor():
    assert weather_factor(make_hour(cloud=0)) == 1.0
    assert weather_factor(make_hour(cloud=100)) == 0.0
    thin_cirrus = make_hour(cloud=60, low=0, mid=0, high=60)
    low_deck = make_hour(cloud=60, low=60, mid=0, high=0)
    assert weather_factor(thin_cirrus) > weather_factor(low_deck)
    assert weather_factor(make_hour(precip=80)) < weather_factor(make_hour(precip=0))
    assert weather_factor(make_hour(humidity=98)) < weather_factor(make_hour(humidity=60))


def test_clear_new_moon_beats_clear_full_moon():
    new = compute_night(*NYC, NEW_MOON_NIGHT)
    full = compute_night(*NYC, FULL_MOON_NIGHT)
    new_score = score_night(new, night_forecast(NEW_MOON_NIGHT), bortle=2)
    full_score = score_night(full, night_forecast(FULL_MOON_NIGHT), bortle=2)
    assert new_score.night_score > 80
    assert full_score.night_score < 30
    assert full_score.best_start is None


def test_clouds_lower_the_score():
    night = compute_night(*NYC, NEW_MOON_NIGHT)
    clear = score_night(night, night_forecast(NEW_MOON_NIGHT), bortle=2)
    overcast = score_night(night, night_forecast(NEW_MOON_NIGHT, lambda t: 100.0), bortle=2)
    assert overcast.night_score < 5 < 80 < clear.night_score
    assert overcast.weather_score == 0 and clear.weather_score == 100


def test_best_window_follows_the_clear_part_of_the_night():
    night = compute_night(*NYC, NEW_MOON_NIGHT)
    clears_at = datetime(2025, 1, 30, 1, 0, tzinfo=NEW_YORK)  # cloudy until 1 am
    score = score_night(night, night_forecast(NEW_MOON_NIGHT, lambda t: 100.0 if t < clears_at else 0.0), bortle=2)
    assert score.best_start == clears_at
    assert score.best_end >= night.dark_end


def test_moon_window_after_moonset():
    # Waning gibbous: moon rises late in the evening, so the evening is best.
    night_date = date(2025, 1, 17)
    night = compute_night(*NYC, night_date)
    score = score_night(night, night_forecast(night_date), bortle=2)
    assert score.best_start is not None
    # The window closes while the moon is still low, hours before dawn twilight.
    assert night.moonrise < score.best_end <= night.moonrise + timedelta(hours=1.5)
    assert score.best_end < night.dark_end - timedelta(hours=4)


def test_light_pollution_caps_the_score():
    night = compute_night(*NYC, NEW_MOON_NIGHT)
    dark_site = score_night(night, night_forecast(NEW_MOON_NIGHT), bortle=1)
    city = score_night(night, night_forecast(NEW_MOON_NIGHT), bortle=9)
    assert city.night_score <= 20 < dark_site.night_score


def test_no_forecast_is_reported_not_invented():
    night = compute_night(*NYC, NEW_MOON_NIGHT)
    score = score_night(night, None, bortle=2)
    assert score.weather_score is None
    assert score.weather_hours == []
    assert any("Weather forecast unavailable" in n for n in score.notes)
    assert all(h["cloud_cover"] is None for h in score.hourly)


def test_hours_already_past_are_not_scored():
    night = compute_night(*NYC, NEW_MOON_NIGHT)
    now = datetime(2025, 1, 30, 4, 0, tzinfo=NEW_YORK)
    score = score_night(night, night_forecast(NEW_MOON_NIGHT), bortle=2, now=now)
    assert score.best_start >= now - timedelta(minutes=10)
    assert any("already passed" in n for n in score.notes)


def test_no_darkness_scores_zero():
    night = compute_night(69.65, 18.96, date(2025, 6, 21))
    score = score_night(night, None, bortle=1)
    assert score.night_score == 0 and score.best_start is None
    assert "doesn't get dark enough" in score.description


def test_hourly_points_are_local_whole_hours_after_sunset():
    night = compute_night(28.6, 77.2, date(2025, 1, 15))  # India, UTC+5:30
    score = score_night(night, None, bortle=3)
    assert score.hourly
    assert all(h["time"].endswith(":00:00+05:30") for h in score.hourly)
    assert all(h["sun_altitude"] < 0 for h in score.hourly)


def test_one_clear_hour_in_an_overcast_night_scores_low():
    night = compute_night(*NYC, NEW_MOON_NIGHT)
    gap_start = datetime(2025, 1, 30, 1, 0, tzinfo=NEW_YORK)
    one_hour_gap = lambda t: 0.0 if gap_start <= t < gap_start + timedelta(hours=1) else 100.0
    three_hour_gap = lambda t: 0.0 if gap_start <= t < gap_start + timedelta(hours=3) else 100.0
    short = score_night(night, night_forecast(NEW_MOON_NIGHT, one_hour_gap), bortle=2)
    longer = score_night(night, night_forecast(NEW_MOON_NIGHT, three_hour_gap), bortle=2)
    assert short.night_score < 35
    assert longer.night_score > short.night_score + 15


def test_night_only_partly_covered_by_forecast_is_scored_without_weather():
    night = compute_night(*NYC, NEW_MOON_NIGHT)
    start = datetime.combine(NEW_MOON_NIGHT, datetime.min.time(), tzinfo=NEW_YORK)
    # Overcast forecast that stops at 22:00, partway through the night.
    partial = make_forecast(start, 22, lambda t: 100.0)
    score = score_night(night, partial, bortle=2)
    assert score.weather_score is None and score.weather_hours == []
    assert any("Beyond the 16-day" in n for n in score.notes)
    assert all(h["cloud_cover"] is None for h in score.hourly)


def test_description_uses_12_hour_times_and_window_weather():
    night = compute_night(*NYC, NEW_MOON_NIGHT)
    clears_at = datetime(2025, 1, 30, 1, 0, tzinfo=NEW_YORK)  # cloudy until 1 am
    score = score_night(night, night_forecast(NEW_MOON_NIGHT, lambda t: 100.0 if t < clears_at else 0.0), bortle=2)
    assert "best from 1 AM to " in score.description
    assert "Skies should be clear then." in score.description
    assert "The rest of the night looks cloudier." in score.description
    assert not re.search(r"\b\d{2}:\d{2}\b", score.description)


def test_good_hours_never_exceed_dark_hours():
    for night_date in (NEW_MOON_NIGHT, date(2025, 6, 20), date(2025, 1, 17)):
        night = compute_night(*NYC, night_date)
        score = score_night(night, night_forecast(night_date), bortle=1)
        assert score.good_hours <= score.dark_hours
