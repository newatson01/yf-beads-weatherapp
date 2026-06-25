"""Integration test for the geocode dispatcher.

Covers all five input shapes the dispatcher must route plus the `00000`
foot-gun. Nominatim is mocked via `respx`; pgeocode runs for real against
the bundled GeoNames US.txt — its lookups are sub-ms and offline, so the
test is fast and hermetic.
"""

from __future__ import annotations

import httpx
import pytest
import respx

from weather.geocode import resolve
from weather.geocode.types import Location


pytestmark = pytest.mark.usefixtures("configured")


_NOMINATIM_CORVALLIS = [
    {
        "lat": "44.5645659",
        "lon": "-123.2620435",
        "display_name": "Corvallis, Benton County, Oregon, United States",
        "addresstype": "city",
        "class": "place",
        "type": "city",
    }
]

_NOMINATIM_EMPTY: list = []

_NOMINATIM_BUSSTOP = [
    {
        "lat": "0.0",
        "lon": "0.0",
        "display_name": "Some Bus Stop",
        "addresstype": "bus_stop",
        "class": "highway",
        "type": "bus_stop",
    }
]


def _is_corvallis(loc: Location | None) -> bool:
    if loc is None:
        return False
    return abs(loc.lat - 44.5645659) < 0.5 and abs(loc.lon - (-123.2620435)) < 0.5


def test_bare_zip_resolves_via_pgeocode():
    loc = resolve("97330")
    assert loc is not None
    assert _is_corvallis(loc)


def test_zip_plus_4_strips_to_5():
    loc = resolve("97330-1234")
    assert loc is not None
    assert _is_corvallis(loc)


@respx.mock
def test_city_state_resolves_via_nominatim_structured():
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(200, json=_NOMINATIM_CORVALLIS)
    )
    loc = resolve("Corvallis, OR")
    assert loc is not None
    assert _is_corvallis(loc)


@respx.mock
def test_city_full_state_name_resolves():
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(200, json=_NOMINATIM_CORVALLIS)
    )
    loc = resolve("Corvallis, Oregon")
    assert loc is not None
    assert _is_corvallis(loc)


@respx.mock
def test_unresolvable_input_returns_none():
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(200, json=_NOMINATIM_EMPTY)
    )
    assert resolve("zzzzzzzzzzzz, ZZ") is None


@respx.mock
def test_00000_does_not_silently_return_a_bus_stop():
    # pgeocode returns NaN for 00000; the Nominatim fallback then must filter
    # the bus-stop hit out via the addresstype allow-list, returning None.
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(200, json=_NOMINATIM_BUSSTOP)
    )
    assert resolve("00000") is None
