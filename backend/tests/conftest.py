import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("TRUSTED_HOSTS", "testserver,localhost")

import weather  # noqa: E402
from weather import Forecast, HourWeather  # noqa: E402


def make_hour(cloud=0.0, low=None, mid=None, high=None, precip=0.0, humidity=50.0,
              visibility=30_000.0, code=0):
    return HourWeather(
        temperature_f=50.0, humidity=humidity, cloud_cover=cloud,
        cloud_low=cloud if low is None else low, cloud_mid=0.0 if mid is None else mid,
        cloud_high=0.0 if high is None else high, precipitation_probability=precip,
        visibility_m=visibility, wind_mph=5.0, wind_deg=180.0, weather_code=code,
    )


def make_forecast(start: datetime, hours: int, cloud_at=lambda t: 0.0) -> Forecast:
    """A synthetic forecast; cloud_at(utc datetime) gives each hour's cloud cover."""
    first = int(start.timestamp()) // 3600 * 3600
    return Forecast(timezone="UTC", hours={
        first + 3600 * i: make_hour(cloud=cloud_at(datetime.fromtimestamp(first + 3600 * i, timezone.utc)))
        for i in range(hours)
    })


@pytest.fixture(autouse=True)
def _clear_weather_cache():
    weather.clear_cache()
    yield
    weather.clear_cache()
