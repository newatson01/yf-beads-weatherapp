"""Geocoding dispatcher.

Strategy (per exp-002):

* `--lat,--lon` is handled in the CLI (no geocode call).
* Pure ZIP (with optional ZIP+4): `pgeocode` first; on `NaN` fall back to
  Nominatim `postalcode=`.
* `"City, ST"`: Nominatim **structured** (`city=&state=&countrycodes=us`)
  first; on no match, free-form `q=` as a last resort.
* All Nominatim results are filtered by `addresstype` allow-list to avoid
  the silent `00000` → bus-stop foot-gun.
"""

from __future__ import annotations

import re

from .types import Location

# Bare ZIP (`97330`) or ZIP+4 (`97330-1234`). Leading-zero ZIPs are
# permitted; the shell may strip them, but we accept what we are given.
_ZIP_RE = re.compile(r"^\s*(\d{5})(?:-\d{4})?\s*$")

# "City, ST" — state can be a 2-letter postal code OR a full name. The
# state grammar is tolerant; the geocoder does the actual validation.
_CITY_STATE_RE = re.compile(r"^\s*([^,]+?)\s*,\s*([A-Za-z ]+?)\s*$")


def resolve(input_text: str) -> Location | None:
    """Resolve a user-supplied location string to (lat, lon, label).

    Returns None when the input cannot be resolved. Never raises on bad
    input shape (e.g. a free-form string with no comma is treated as a
    Nominatim free-form query).
    """
    if not input_text or not input_text.strip():
        return None

    m = _ZIP_RE.match(input_text)
    if m:
        return _resolve_zip(m.group(1))

    m = _CITY_STATE_RE.match(input_text)
    if m:
        return _resolve_city_state(m.group(1), m.group(2))

    return _resolve_freeform(input_text.strip())


def _resolve_zip(zip5: str) -> Location | None:
    from . import nominatim, zip_local

    local = zip_local.lookup(zip5)
    if local is not None:
        return local
    return nominatim.lookup_postalcode(zip5)


def _resolve_city_state(city: str, state: str) -> Location | None:
    from . import nominatim

    loc = nominatim.lookup_city_state(city, state)
    if loc is not None:
        return loc
    return nominatim.lookup_freeform(f"{city}, {state}")


def _resolve_freeform(text: str) -> Location | None:
    from . import nominatim

    return nominatim.lookup_freeform(text)
