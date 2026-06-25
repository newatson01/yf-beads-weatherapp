"""URL-keyed JSON cache with TTLs lifted from response `cache-control: max-age`.

Single JSON file at `${XDG_CACHE_HOME}/weather/cache.json`, atomic writes.
Readers tolerate a half-written / corrupt file by treating JSONDecodeError as
a miss. The alerts endpoint is clamped to a 30s floor — NWS's `max-age=5` is
too tight for a daily-use CLI.

`get_or_fetch(url, headers, default_ttl, *, fetcher=...)` is the single
public entry point. `clear()` empties both cache files atomically and backs
the `--clear-cache` flag.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from typing import Any, Callable, Optional

import httpx

from . import paths
from .geocode import cache as geocode_cache

# Per-URL floor: only the alerts endpoint right now.
_TTL_FLOOR_PATTERNS = [
    (re.compile(r"/alerts/active(\b|/|\?)"), 30),
]


# ---- Storage ---------------------------------------------------------------------

def _load() -> dict[str, Any]:
    f = paths.cache_file()
    if not f.exists():
        return {}
    try:
        with f.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return {}


def _save(data: dict[str, Any]) -> None:
    paths.ensure_cache_dir()
    f = paths.cache_file()
    fd, tmp = tempfile.mkstemp(prefix=".cache.", suffix=".tmp", dir=str(f.parent))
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


# ---- TTL helpers ----------------------------------------------------------------

_MAX_AGE_RE = re.compile(r"max-age\s*=\s*(\d+)", re.I)


def _parse_max_age(headers: dict[str, str] | httpx.Headers | None) -> Optional[int]:
    if not headers:
        return None
    cc = headers.get("cache-control") if hasattr(headers, "get") else None
    if not cc:
        return None
    m = _MAX_AGE_RE.search(cc)
    if not m:
        return None
    return int(m.group(1))


def _floor_for(url: str) -> int:
    for pat, floor in _TTL_FLOOR_PATTERNS:
        if pat.search(url):
            return floor
    return 0


def _effective_ttl(url: str, headers: dict[str, str] | httpx.Headers | None, default_ttl: int) -> int:
    server = _parse_max_age(headers)
    base = server if server is not None else default_ttl
    return max(base, _floor_for(url))


# ---- Public API ----------------------------------------------------------------

def get(url: str) -> dict[str, Any] | None:
    """Return cached payload for url if fresh, else None."""
    data = _load()
    entry = data.get(url)
    if not entry:
        return None
    age = time.time() - entry.get("fetched_at", 0)
    if age >= entry.get("ttl", 0):
        return None
    return entry.get("body")


def get_stale(url: str) -> tuple[dict[str, Any] | None, float | None]:
    """Return last cached body and its age in seconds, regardless of freshness."""
    data = _load()
    entry = data.get(url)
    if not entry:
        return (None, None)
    return (entry.get("body"), time.time() - entry.get("fetched_at", 0))


def put(url: str, body: Any, headers: dict[str, str] | httpx.Headers | None, default_ttl: int) -> None:
    data = _load()
    data[url] = {
        "fetched_at": time.time(),
        "ttl": _effective_ttl(url, headers, default_ttl),
        "body": body,
    }
    _save(data)


Fetcher = Callable[[str, dict[str, str]], httpx.Response]


def _default_fetcher(url: str, headers: dict[str, str]) -> httpx.Response:
    with httpx.Client(timeout=15.0) as client:
        return client.get(url, headers=headers)


def get_or_fetch(
    url: str,
    headers: dict[str, str],
    default_ttl: int,
    *,
    fetcher: Fetcher | None = None,
) -> dict[str, Any]:
    """Cache-aware GET.

    Order of operations:

    1. fresh cache hit → return cached body.
    2. fetch; on success → put + return.
    3. on network/error → fall back to stale cache if present; raise otherwise.
    """
    hit = get(url)
    if hit is not None:
        return hit
    fetch = fetcher or _default_fetcher
    try:
        resp = fetch(url, headers)
        if resp.status_code >= 400:
            stale = _stale_or_raise(url, resp)
            if stale is not None:
                return stale
        body = resp.json()
        put(url, body, resp.headers, default_ttl)
        return body
    except (httpx.HTTPError, json.JSONDecodeError) as exc:
        stale, _ = get_stale(url)
        if stale is not None:
            return stale
        raise NetworkUnavailable(url) from exc


class NetworkUnavailable(RuntimeError):
    def __init__(self, url: str) -> None:
        super().__init__(f"network unreachable and no cached copy of {url}")
        self.url = url


def _stale_or_raise(url: str, resp: httpx.Response) -> dict[str, Any] | None:
    """If the response is a problem+json that the caller wants to handle, re-raise.
    Otherwise (e.g. a 5xx) fall back to stale cache.
    """
    if "application/problem+json" in (resp.headers.get("content-type") or ""):
        # Surface as ProblemJsonError so the NWS client can route it.
        body = {}
        try:
            body = resp.json()
        except json.JSONDecodeError:
            pass
        raise ProblemJsonError(resp.status_code, body)
    stale, _ = get_stale(url)
    return stale


class ProblemJsonError(RuntimeError):
    def __init__(self, status_code: int, body: dict[str, Any]) -> None:
        super().__init__(f"NWS {status_code}: {body.get('title') or body.get('detail') or ''}")
        self.status_code = status_code
        self.body = body


# ---- Clear -----------------------------------------------------------------------

def clear() -> None:
    """Wipe both cache.json and geocode.json atomically."""
    f = paths.cache_file()
    if f.exists():
        try:
            f.unlink()
        except FileNotFoundError:
            pass
    geocode_cache.clear()
