"""Geocode result cache.

Separate from the URL cache because the keys are normalized inputs
(`postalcode:97330`, `citystate:Corvallis,OR`) and the TTLs differ:
30 d positive, 1 d negative. Atomic writes via tempfile + os.replace.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from typing import Any

from .. import paths

_POSITIVE_TTL = 30 * 24 * 3600
_NEGATIVE_TTL = 1 * 24 * 3600


def _load() -> dict[str, Any]:
    f = paths.geocode_cache_file()
    if not f.exists():
        return {}
    try:
        with f.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return {}


def _save(data: dict[str, Any]) -> None:
    paths.ensure_cache_dir()
    f = paths.geocode_cache_file()
    fd, tmp = tempfile.mkstemp(prefix=".geocode.", suffix=".tmp", dir=str(f.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, f)
    except Exception:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def get(key: str) -> Any:
    data = _load()
    entry = data.get(key)
    if not entry:
        return None
    age = time.time() - entry.get("fetched_at", 0)
    ttl = entry.get("ttl", 0)
    if age >= ttl:
        return None
    return entry.get("payload")


def set(key: str, payload: Any) -> None:
    data = _load()
    ttl = _POSITIVE_TTL if payload is not None else _NEGATIVE_TTL
    data[key] = {"fetched_at": time.time(), "ttl": ttl, "payload": payload}
    _save(data)


def clear() -> None:
    f = paths.geocode_cache_file()
    if f.exists():
        try:
            f.unlink()
        except FileNotFoundError:
            pass
