"""Offline ZIP lookup via the bundled `pgeocode` (GeoNames US.txt)."""

from __future__ import annotations

import math
from functools import lru_cache

from .types import Location


@lru_cache(maxsize=1)
def _nomi():
    import pgeocode

    return pgeocode.Nominatim("US")


def lookup(zip5: str) -> Location | None:
    """Look up a 5-digit US ZIP. Returns None on NaN (unknown ZIP)."""
    rec = _nomi().query_postal_code(zip5)
    lat = rec.get("latitude")
    lon = rec.get("longitude")
    if lat is None or lon is None:
        return None
    if isinstance(lat, float) and math.isnan(lat):
        return None
    if isinstance(lon, float) and math.isnan(lon):
        return None
    place = rec.get("place_name") or ""
    state = rec.get("state_code") or ""
    parts = [zip5]
    if place:
        parts.append(str(place))
    if state:
        parts.append(str(state))
    label = " ".join(parts)
    return Location(lat=float(lat), lon=float(lon), label=label)
