"""Cache TTL eviction, atomic-write, stale-serve."""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
import pytest
import respx

from weather import cache, paths


pytestmark = pytest.mark.usefixtures("configured")


def test_max_age_drives_ttl(tmp_path: Path):
    url = "https://api.weather.gov/points/44.5646,-123.262"
    body = {"hello": "world"}

    @respx.mock
    def _run():
        respx.get(url).mock(
            return_value=httpx.Response(
                200,
                json=body,
                headers={"cache-control": "max-age=60"},
            )
        )
        first = cache.get_or_fetch(url, {"User-Agent": "x"}, default_ttl=10)
        assert first == body

    _run()
    entry = json.loads(paths.cache_file().read_text())[url]
    assert entry["ttl"] == 60


def test_alerts_endpoint_is_floored_to_30s():
    url = "https://api.weather.gov/alerts/active?point=44,-123"
    body = {"features": []}

    @respx.mock
    def _run():
        respx.get(url).mock(
            return_value=httpx.Response(
                200, json=body, headers={"cache-control": "max-age=5"}
            )
        )
        cache.get_or_fetch(url, {}, default_ttl=10)

    _run()
    entry = json.loads(paths.cache_file().read_text())[url]
    assert entry["ttl"] == 30


def test_corrupt_cache_file_is_treated_as_miss(tmp_path: Path):
    paths.cache_file().parent.mkdir(parents=True, exist_ok=True)
    paths.cache_file().write_text("not-json{")
    # Should not raise; _load swallows JSONDecodeError -> empty dict.
    assert cache.get("https://example.com/x") is None


@respx.mock
def test_stale_serve_on_network_error():
    url = "https://api.weather.gov/points/44.5646,-123.262"
    body = {"cached": True}
    # Seed cache.
    cache.put(url, body, {"cache-control": "max-age=1"}, default_ttl=1)
    # Make sure it expires.
    time.sleep(1.1)
    respx.get(url).mock(side_effect=httpx.ConnectError("boom"))
    out = cache.get_or_fetch(url, {}, default_ttl=10)
    assert out == body


def test_clear_removes_both_caches():
    paths.cache_file().parent.mkdir(parents=True, exist_ok=True)
    paths.cache_file().write_text("{}")
    paths.geocode_cache_file().write_text("{}")
    assert paths.cache_file().exists()
    assert paths.geocode_cache_file().exists()
    cache.clear()
    assert not paths.cache_file().exists()
    assert not paths.geocode_cache_file().exists()
