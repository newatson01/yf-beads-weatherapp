"""Unit conversion edge cases."""

from __future__ import annotations

import pytest

from weather import units


def test_observation_null_value_returns_em_dash():
    q = units.from_observation({"unitCode": "wmoUnit:degC", "value": None}, "imperial")
    assert q.value is None
    assert q.as_text() == "—"


def test_celsius_to_fahrenheit_imperial():
    q = units.from_observation({"unitCode": "wmoUnit:degC", "value": 0.0}, "imperial")
    assert q.value == pytest.approx(32.0, abs=1e-6)
    assert q.unit == "°F"


def test_celsius_stays_celsius_metric():
    q = units.from_observation({"unitCode": "wmoUnit:degC", "value": 100.0}, "metric")
    assert q.value == pytest.approx(100.0, abs=1e-6)
    assert q.unit == "°C"


def test_qc_flag_is_passed_through():
    q = units.from_observation({"unitCode": "wmoUnit:degC", "value": 12.0, "qualityControl": "Z"}, "imperial")
    assert q.qc == "Z"


def test_forecast_imperial_to_metric_round_trip():
    v, u = units.temperature_for_display(72, "F", "metric")
    assert v == pytest.approx((72 - 32) * 5 / 9, abs=1e-6)
    assert u == "°C"


def test_forecast_metric_passthrough():
    v, u = units.temperature_for_display(20, "C", "metric")
    assert v == 20
    assert u == "°C"


def test_wind_string_imperial_to_metric():
    out = units.wind_for_display("5 to 10 mph", "metric")
    assert out == "8 to 16 km/h"


def test_wind_string_passes_through_unparseable():
    assert units.wind_for_display("variable", "metric") == "variable"


def test_relative_minutes_ago():
    now = 1_000_000
    assert units.relative_minutes_ago(now - 30, now) == "just now"
    assert units.relative_minutes_ago(now - 60 * 5, now) == "5 min ago"
    assert "h" in units.relative_minutes_ago(now - 60 * 60 * 3, now)
