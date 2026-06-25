"""Bounded station fallback at the 5-station cap."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from weather.nws import stations as stations_mod


pytestmark = pytest.mark.usefixtures("configured")

FIXTURES = Path(__file__).parent / "fixtures"


def _obs_url(sid: str) -> str:
    return f"https://api.weather.gov/stations/{sid}/observations/latest"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


@respx.mock
def test_first_usable_station_is_returned_immediately():
    stations_body = _load("stations_corvallis.json")
    obs_ok = _load("obs_corvallis.json")
    respx.get(_obs_url("KCVO")).mock(return_value=httpx.Response(200, json=obs_ok))
    sid, obs, degraded = stations_mod.pick_first_usable_station(stations_body)
    assert sid == "KCVO"
    assert obs == obs_ok
    assert degraded is False


@respx.mock
def test_falls_through_to_second_station_when_first_is_null():
    stations_body = _load("stations_corvallis.json")
    obs_null = _load("obs_null_temp.json")
    obs_ok = _load("obs_corvallis.json")
    respx.get(_obs_url("KCVO")).mock(return_value=httpx.Response(200, json=obs_null))
    respx.get(_obs_url("KEUG")).mock(return_value=httpx.Response(200, json=obs_ok))
    sid, obs, degraded = stations_mod.pick_first_usable_station(stations_body)
    assert sid == "KEUG"
    assert degraded is False


@respx.mock
def test_returns_degraded_when_all_within_cap_are_null():
    stations_body = _load("stations_corvallis.json")
    obs_null = _load("obs_null_temp.json")
    respx.get(_obs_url("KCVO")).mock(return_value=httpx.Response(200, json=obs_null))
    respx.get(_obs_url("KEUG")).mock(return_value=httpx.Response(200, json=obs_null))
    sid, obs, degraded = stations_mod.pick_first_usable_station(stations_body)
    assert sid in ("KCVO", "KEUG")
    assert obs is not None
    assert degraded is True


def test_max_stations_is_five():
    assert stations_mod.MAX_STATIONS == 5
