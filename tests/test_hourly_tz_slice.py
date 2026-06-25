"""Hourly renderer's tz-aware filter never returns past hours."""

from __future__ import annotations

from datetime import datetime
from io import StringIO
from zoneinfo import ZoneInfo

from rich.console import Console

from weather.render import hourly as hourly_render
from weather.nws.fetch import WeatherBundle


def _bundle_with_periods(periods):
    points = {"properties": {"timeZone": "America/Los_Angeles"}}
    return WeatherBundle(
        points=points,
        forecast=None,
        forecast_hourly={"properties": {"periods": periods}},
        stations=None,
        observation=None,
        alerts=None,
    )


def _period(start_iso: str, end_iso: str, temp: int) -> dict:
    return {
        "startTime": start_iso,
        "endTime": end_iso,
        "isDaytime": True,
        "temperature": temp,
        "temperatureUnit": "F",
        "windSpeed": "5 mph",
        "windDirection": "NW",
        "shortForecast": "Sunny",
        "probabilityOfPrecipitation": {"unitCode": "wmoUnit:percent", "value": 0},
    }


def test_past_periods_are_filtered_out(monkeypatch):
    tz = ZoneInfo("America/Los_Angeles")
    fake_now = datetime(2026, 6, 25, 12, 0, 0, tzinfo=tz)

    class _FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[override]
            return fake_now.astimezone(tz) if tz else fake_now

    monkeypatch.setattr(hourly_render, "datetime", _FakeDatetime)

    periods = [
        _period("2026-06-25T10:00:00-07:00", "2026-06-25T11:00:00-07:00", 66),  # past
        _period("2026-06-25T11:00:00-07:00", "2026-06-25T12:00:00-07:00", 70),  # ends == now, filtered
        _period("2026-06-25T12:00:00-07:00", "2026-06-25T13:00:00-07:00", 74),  # upcoming
        _period("2026-06-25T13:00:00-07:00", "2026-06-25T14:00:00-07:00", 76),  # upcoming
    ]
    bundle = _bundle_with_periods(periods)
    buf = StringIO()
    console = Console(file=buf, width=120, record=True)
    hourly_render.render(console, bundle, "imperial")
    out = console.export_text()
    assert "74°F" in out
    assert "76°F" in out
    assert "66°F" not in out
    assert "70°F" not in out
