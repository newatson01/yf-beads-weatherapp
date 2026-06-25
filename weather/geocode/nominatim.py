"""Nominatim (OSM) geocoder.

Honors the OSMF usage policy (https://operations.osmfoundation.org/policies/nominatim/):

* Identifying User-Agent built from `weather.identity.user_agent()`.
* ≤ 1 request per second per process (token-bucket).
* Caches positive and negative results aggressively (see `weather.geocode.cache`).
* Filters by `addresstype` allow-list so a malformed ZIP like `00000`
  doesn't silently land on a bus stop.
"""

from __future__ import annotations

import time
import threading
from typing import Any

import httpx

from .. import identity
from . import cache as geo_cache
from .types import Location

_ENDPOINT = "https://nominatim.openstreetmap.org/search"

# Anything outside this set is rejected — these are the only Nominatim
# `addresstype` values that correspond to "a place a human meant".
_ADDRESS_TYPES = frozenset({"postcode", "city", "town", "village", "hamlet", "administrative"})

# In-process throttle: ≤ 1 request/second.
_THROTTLE_LOCK = threading.Lock()
_LAST_CALL_AT: list[float] = [0.0]


def _throttle() -> None:
    with _THROTTLE_LOCK:
        now = time.monotonic()
        delta = now - _LAST_CALL_AT[0]
        if delta < 1.0:
            time.sleep(1.0 - delta)
        _LAST_CALL_AT[0] = time.monotonic()


def _headers() -> dict[str, str]:
    return {"User-Agent": identity.user_agent(), "Accept": "application/json"}


def _request(params: dict[str, Any]) -> list[dict[str, Any]]:
    _throttle()
    with httpx.Client(timeout=10.0) as client:
        resp = client.get(_ENDPOINT, params=params, headers=_headers())
        if resp.status_code == 429:
            time.sleep(float(resp.headers.get("Retry-After", "2")))
            resp = client.get(_ENDPOINT, params=params, headers=_headers())
        resp.raise_for_status()
        data = resp.json()
    return data if isinstance(data, list) else []


def _filtered(results: list[dict[str, Any]]) -> dict[str, Any] | None:
    for r in results:
        atype = r.get("addresstype") or r.get("type")
        if atype in _ADDRESS_TYPES:
            return r
    return None


def _to_location(rec: dict[str, Any], label: str | None) -> Location | None:
    try:
        lat = float(rec["lat"])
        lon = float(rec["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    return Location(lat=lat, lon=lon, label=label or rec.get("display_name", ""))


def lookup_postalcode(zip5: str) -> Location | None:
    key = f"postalcode:{zip5}"
    cached = geo_cache.get(key)
    if cached is not None:
        return _hydrate(cached)
    params = {
        "format": "json",
        "addressdetails": 1,
        "countrycodes": "us",
        "postalcode": zip5,
        "limit": 5,
    }
    try:
        results = _request(params)
    except httpx.HTTPError:
        return None
    rec = _filtered(results)
    loc = _to_location(rec, label=zip5) if rec else None
    geo_cache.set(key, _dehydrate(loc))
    return loc


def lookup_city_state(city: str, state: str) -> Location | None:
    state_norm = state.strip().upper() if len(state.strip()) == 2 else state.strip().title()
    key = f"citystate:{city.strip().title()},{state_norm}"
    cached = geo_cache.get(key)
    if cached is not None:
        return _hydrate(cached)
    params = {
        "format": "json",
        "addressdetails": 1,
        "countrycodes": "us",
        "city": city.strip(),
        "state": state.strip(),
        "limit": 5,
    }
    try:
        results = _request(params)
    except httpx.HTTPError:
        return None
    rec = _filtered(results)
    label = f"{city.strip().title()}, {state_norm}" if rec else None
    loc = _to_location(rec, label=label) if rec else None
    geo_cache.set(key, _dehydrate(loc))
    return loc


def lookup_freeform(query: str) -> Location | None:
    key = f"freeform:{query.strip().lower()}"
    cached = geo_cache.get(key)
    if cached is not None:
        return _hydrate(cached)
    params = {
        "format": "json",
        "addressdetails": 1,
        "countrycodes": "us",
        "q": query.strip(),
        "limit": 5,
    }
    try:
        results = _request(params)
    except httpx.HTTPError:
        return None
    rec = _filtered(results)
    loc = _to_location(rec, label=query.strip()) if rec else None
    geo_cache.set(key, _dehydrate(loc))
    return loc


def _dehydrate(loc: Location | None) -> dict[str, Any] | None:
    if loc is None:
        return None
    return {"lat": loc.lat, "lon": loc.lon, "label": loc.label}


def _hydrate(payload: Any) -> Location | None:
    if not isinstance(payload, dict):
        return None
    try:
        return Location(lat=float(payload["lat"]), lon=float(payload["lon"]), label=str(payload["label"]))
    except (KeyError, TypeError, ValueError):
        return None
