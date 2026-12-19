import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import lightpollution
import main
import weather
from conftest import make_forecast

LOCATION = {"latitude": 40.7128, "longitude": -74.0060, "name": "New York"}
HHMM = re.compile(r"^\d{2}:\d{2}$")


@pytest.fixture
def client(monkeypatch):
    main.limiter.reset()
    async def fake_bortle(lat, lon):
        return 9, False
    monkeypatch.setattr(main, "get_bortle", fake_bortle)
    return TestClient(main.app)


@pytest.fixture
def clear_skies(monkeypatch):
    forecast = make_forecast(datetime.now(timezone.utc) - timedelta(days=1), 18 * 24)
    async def fake(lat, lon, client=None):
        return forecast
    monkeypatch.setattr(weather, "get_forecast", fake)


@pytest.fixture
def no_forecast(monkeypatch):
    async def fake(lat, lon, client=None):
        return None
    monkeypatch.setattr(weather, "get_forecast", fake)


def test_recommendations_are_sorted_and_use_local_times(client, clear_skies):
    response = client.post("/stargazing-recommendations?days=14", json=LOCATION)
    assert response.status_code == 200
    recs = response.json()["recommendations"]
    assert len(recs) == 14
    scores = [r["conditions"]["night_score"] for r in recs]
    assert scores == sorted(scores, reverse=True)

    dates = sorted(r["date"] for r in recs)
    assert len(set(dates)) == 14
    for r in recs:
        c = r["conditions"]
        assert c["timezone"] == "America/New_York"
        assert c["timezone_abbreviation"] in ("EST", "EDT")
        assert c["weather_available"] and c["weather"]["weather_score"] == 100
        for key in ("darkness_start", "darkness_end", "sunset_time", "sunrise_time"):
            assert HHMM.match(c[key])
        assert c["bortle_scale_source"].startswith("Dark Sky Zone:")
        assert c["hourly"]


def test_thirty_nights_with_forecast_nights_first(client, clear_skies):
    # The fake forecast covers ~17 days from yesterday, so later nights have no weather.
    recs = client.post("/stargazing-recommendations?days=30", json=LOCATION).json()["recommendations"]
    assert len(recs) == 30
    flags = [r["conditions"]["weather_available"] for r in recs]
    assert flags == sorted(flags, reverse=True)  # all forecast nights before the outlook
    assert 10 <= flags.count(True) < 30
    outlook = [r for r in recs if not r["conditions"]["weather_available"]]
    assert all(r["conditions"]["weather"] is None for r in outlook)
    assert all(any("Beyond the 16-day" in n for n in r["conditions"]["notes"]) for r in outlook)
    for group in (True, False):
        scores = [r["conditions"]["night_score"] for r in recs if r["conditions"]["weather_available"] is group]
        assert scores == sorted(scores, reverse=True)
    assert client.post("/stargazing-recommendations?days=45", json=LOCATION).json()["recommendations"].__len__() == 30


def test_missing_forecast_is_reported_not_faked(client, no_forecast):
    recs = client.post("/stargazing-recommendations?days=3", json=LOCATION).json()["recommendations"]
    for r in recs:
        c = r["conditions"]
        assert c["weather"] is None and c["weather_available"] is False
        assert any("Weather forecast unavailable" in n for n in c["notes"])


def test_specific_zone_and_unknown_zone(client, clear_skies):
    zone = client.post("/find-dark-sky-zones?limit=2", json=LOCATION).json()["dark_sky_zones"][1]
    recs = client.post("/stargazing-recommendations", params={"zone_name": zone["name"], "days": 2},
                       json=LOCATION).json()["recommendations"]
    assert recs[0]["conditions"]["bortle_scale_source"] == f"Dark Sky Zone: {zone['name']}"
    assert client.post("/stargazing-recommendations", params={"zone_name": "Nowhere"},
                       json=LOCATION).status_code == 404


def test_current_location_conditions(client, clear_skies):
    body = client.post("/current-location-conditions", json=LOCATION).json()
    assert body["conditions"]["bortle_scale"] == 9
    assert body["conditions"]["night_score"] <= 20  # inner-city sky caps the score


def test_weather_forecast_covers_requested_nights(client, clear_skies):
    body = client.get("/weather-forecast/40.71/-74.0", params={"days": 10}).json()
    assert len(body["forecasts"]) == 10
    assert client.get("/weather-forecast/40.71/-74.0", params={"days": 31}).status_code == 400


def test_rate_limit_returns_json_429(client, clear_skies):
    for _ in range(20):
        client.post("/stargazing-recommendations?days=1", json=LOCATION)
    response = client.post("/stargazing-recommendations?days=1", json=LOCATION)
    assert response.status_code == 429
    assert response.json()["detail"]["retry_after"] == 60


def test_scanner_user_agent_is_forbidden_not_500(client):
    response = client.get("/health", headers={"User-Agent": "sqlmap/1.7"})
    assert response.status_code == 403


def test_bad_coordinates_are_rejected(client):
    assert client.post("/find-dark-sky-zones", json={"latitude": 95, "longitude": 0}).status_code == 422
    assert client.get("/bortle-scale/95/0").status_code == 400


def test_outlook_ranks_place_and_night_together(client, clear_skies):
    response = client.post("/outlook?places=4&days=30", json=LOCATION)
    assert response.status_code == 200
    data = response.json()
    assert data["home"] == {"bortle_scale": 9, "estimated": False, "description": "Inner-city sky"}
    places = data["places"]
    assert len(places) == 4
    assert [p["distance_miles"] for p in places] == sorted(p["distance_miles"] for p in places)

    nights = data["nights"]
    assert len(nights) == 30
    assert [n["date"] for n in nights] == sorted(n["date"] for n in nights)
    for n in nights:
        assert len(n["places"]) == 4
        scores = [c["night_score"] for c in n["places"] if c]
        assert n["places"][n["best_place"]]["night_score"] == max(scores)
    flags = [n["weather_available"] for n in nights]
    assert flags[0] and not flags[-1]


def test_outlook_limits_and_accepts_any_place_name(client, clear_skies):
    data = client.post("/outlook?places=50&days=90", json={**LOCATION, "name": "São Paulo"}).json()
    assert len(data["places"]) == 10
    assert len(data["nights"]) == 30


def test_outlook_is_compressed(client, clear_skies):
    response = client.post("/outlook?places=2&days=3", json=LOCATION, headers={"Accept-Encoding": "gzip"})
    assert response.headers.get("content-encoding") == "gzip"
