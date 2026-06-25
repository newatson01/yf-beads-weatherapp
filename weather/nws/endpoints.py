"""Canonical NWS URL builders + retrievers.

The `/points/{lat,lon}` call returns URLs for `forecast`, `forecastHourly`,
and `observationStations`. We follow those URLs verbatim rather than building
them locally — NWS reserves the right to change them.
"""

from __future__ import annotations

from typing import Any

from . import client as nws_client


_BASE = "https://api.weather.gov"


def points(lat: float, lon: float) -> dict[str, Any]:
    """`GET /points/{lat,lon}`. Returns the points feature with grid metadata."""
    # NWS is strict about precision — clamp to 4 decimals (the documented limit).
    url = f"{_BASE}/points/{round(lat, 4)},{round(lon, 4)}"
    return nws_client.get_json(url, nws_client.DEFAULT_TTL_POINTS)


def forecast(points_body: dict[str, Any]) -> dict[str, Any]:
    url = _required_url(points_body, "forecast")
    return nws_client.get_json(url, nws_client.DEFAULT_TTL_FORECAST)


def forecast_hourly(points_body: dict[str, Any]) -> dict[str, Any]:
    url = _required_url(points_body, "forecastHourly")
    return nws_client.get_json(url, nws_client.DEFAULT_TTL_HOURLY)


def stations(points_body: dict[str, Any]) -> dict[str, Any]:
    url = _required_url(points_body, "observationStations")
    return nws_client.get_json(url, nws_client.DEFAULT_TTL_STATIONS)


def observations_latest(station_id: str) -> dict[str, Any]:
    url = f"{_BASE}/stations/{station_id}/observations/latest"
    return nws_client.get_json(url, nws_client.DEFAULT_TTL_OBSERVATIONS)


def alerts_active(lat: float, lon: float) -> dict[str, Any]:
    url = f"{_BASE}/alerts/active?point={round(lat, 4)},{round(lon, 4)}"
    return nws_client.get_json(url, nws_client.DEFAULT_TTL_ALERTS)


def _required_url(points_body: dict[str, Any], key: str) -> str:
    props = points_body.get("properties") or {}
    url = props.get(key)
    if not isinstance(url, str) or not url:
        raise RuntimeError(f"NWS points response missing '{key}'")
    return url
