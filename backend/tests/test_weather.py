import asyncio

import httpx
import respx

import weather
from conftest import make_hour


def sample_response(times=(0, 3600)):
    n = len(times)
    return {
        "timezone": "America/New_York",
        "hourly": {
            "time": list(times),
            "temperature_2m": [40.0] * n,
            "relative_humidity_2m": [60] * n,
            "cloud_cover": [10, None][:n] if n == 2 else [10] * n,
            "cloud_cover_low": [5] * n,
            "cloud_cover_mid": [None] * n,
            "cloud_cover_high": [20] * n,
            "precipitation_probability": [0] * n,
            "visibility": [None] * n,
            "wind_speed_10m": [3.0] * n,
            "wind_direction_10m": [90] * n,
            "weather_code": [1] * n,
        },
    }


def test_parse_skips_hours_without_cloud_cover_and_keeps_missing_values():
    forecast = weather.parse_forecast(sample_response())
    assert list(forecast.hours) == [0]
    hour = forecast.at(1800)  # any time inside the hour
    assert hour.cloud_cover == 10 and hour.cloud_mid is None and hour.visibility_m is None


def test_summarize_uses_circular_mean_for_wind():
    hours = [
        weather.HourWeather(**{**make_hour().__dict__, "wind_deg": 350.0}),
        weather.HourWeather(**{**make_hour().__dict__, "wind_deg": 10.0}),
    ]
    assert weather.summarize(hours)["wind_direction"] == "N"
    assert weather.summarize([]) is None


def test_failed_request_returns_none():
    with respx.mock:
        respx.get(weather.OPEN_METEO_URL).mock(return_value=httpx.Response(500))
        assert asyncio.run(weather.get_forecast(40.0, -74.0)) is None


def test_successful_forecast_is_cached():
    with respx.mock:
        route = respx.get(weather.OPEN_METEO_URL).mock(return_value=httpx.Response(200, json=sample_response()))
        first = asyncio.run(weather.get_forecast(40.001, -74.001))
        second = asyncio.run(weather.get_forecast(40.002, -74.002))  # same ~1 km cell
        assert first is second and route.call_count == 1
        params = route.calls[0].request.url.params
        assert params["forecast_days"] == "16" and params["timezone"] == "auto"


def test_refusal_is_reported_and_backed_off(monkeypatch):
    import asyncio
    import httpx
    import weather

    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={"error": True, "reason": "Daily API request limit exceeded."})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            first = await weather.get_forecast(40.0, -74.0, client=client)
            second = await weather.get_forecast(41.0, -75.0, client=client)
        return first, second

    first, second = asyncio.run(run())
    assert first is None and second is None
    assert len(calls) == 1  # the second place waited instead of asking again
    s = weather.status()
    assert s["ok"] is False and s["backing_off"]
    assert "HTTP 429: Daily API request limit exceeded." in s["last_error"]
