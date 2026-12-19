from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from astronomy import compute_night, moon_phase, night_date_for, timezone_for

NYC = (40.7128, -74.0060)
NEW_YORK = ZoneInfo("America/New_York")


def test_full_and_new_moon_on_known_dates():
    # Full moon 2025-01-13 22:27 UTC; new moon 2025-01-29 12:36 UTC.
    name, illumination = moon_phase(datetime(2025, 1, 13, 22, 27, tzinfo=timezone.utc))
    assert name == "Full Moon" and illumination > 99
    name, illumination = moon_phase(datetime(2025, 1, 29, 12, 36, tzinfo=timezone.utc))
    assert name == "New Moon" and illumination < 1


def test_first_quarter_is_half_lit():
    # First quarter 2025-02-05 08:02 UTC.
    name, illumination = moon_phase(datetime(2025, 2, 5, 8, 2, tzinfo=timezone.utc))
    assert name == "First Quarter" and 45 < illumination < 55


def test_timezone_lookup():
    assert timezone_for(*NYC).key == "America/New_York"
    assert timezone_for(28.6, 77.2).key == "Asia/Kolkata"
    assert timezone_for(0.0, -140.0) is not None  # open ocean doesn't crash


def test_night_date_rolls_over_at_local_noon():
    assert night_date_for(datetime(2025, 1, 10, 3, 0, tzinfo=NEW_YORK), NEW_YORK) == date(2025, 1, 9)
    assert night_date_for(datetime(2025, 1, 10, 15, 0, tzinfo=NEW_YORK), NEW_YORK) == date(2025, 1, 10)
    # 02:00 UTC on the 10th is still the evening of the 9th in New York.
    assert night_date_for(datetime(2025, 1, 10, 2, 0, tzinfo=timezone.utc), NEW_YORK) == date(2025, 1, 9)


def test_summer_darkness_is_in_local_time():
    night = compute_night(*NYC, date(2025, 6, 20))
    dusk = night.dark_start.astimezone(NEW_YORK)
    dawn = night.dark_end.astimezone(NEW_YORK)
    # Astronomical twilight in NYC at the solstice ends ~22:40 EDT and starts ~03:50 EDT.
    assert dusk.date() == date(2025, 6, 20) and 22 <= dusk.hour <= 23
    assert dawn.date() == date(2025, 6, 21) and 3 <= dawn.hour <= 4
    assert 4 < night.dark_hours() < 6


def test_full_moon_rises_near_sunset_and_is_up_all_night():
    night = compute_night(*NYC, date(2025, 1, 13))
    assert abs(night.moonrise - night.sunset) < timedelta(hours=1.5)
    assert night.moon_free_dark_hours() < 0.5
    assert night.moon_illumination > 98


def test_new_moon_night_is_entirely_moon_free():
    night = compute_night(*NYC, date(2025, 1, 29))
    assert night.moon_free_dark_hours() >= night.dark_hours() - 0.5


def test_no_darkness_in_arctic_summer():
    night = compute_night(69.65, 18.96, date(2025, 6, 21))  # Tromsø
    assert night.dark_hours() == 0
    assert night.dark_start is None and night.sunset is None


def test_polar_night_is_long_and_dark():
    night = compute_night(69.65, 18.96, date(2025, 12, 21))
    assert night.dark_hours() > 12
    assert night.sunrise is None


def test_dst_nights_have_23_and_25_hours():
    assert len(compute_night(*NYC, date(2025, 3, 8)).samples) == 23 * 6
    assert len(compute_night(*NYC, date(2025, 11, 1)).samples) == 25 * 6
