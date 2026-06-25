"""NWS HTTP client: mandatory identifying UA, problem+json error routing.

Anything that talks to `api.weather.gov` goes through `get_json(url, ttl)`.
The Configuration Gate guarantees `identity.contact` is non-empty before
this module is exercised in production; in dev/test, `identity.user_agent()`
raises `MissingContactError` for clarity.
"""

from __future__ import annotations

from typing import Any

import httpx

from .. import cache, identity
from ..errors import InvalidPointError, NotFoundError, ParameterError


# Default TTLs by endpoint family. The cache layer prefers the response's
# own `cache-control: max-age` and falls back to these if missing.
DEFAULT_TTL_POINTS = 24 * 3600
DEFAULT_TTL_FORECAST = 3600
DEFAULT_TTL_HOURLY = 3600
DEFAULT_TTL_STATIONS = 24 * 3600
DEFAULT_TTL_OBSERVATIONS = 5 * 60
DEFAULT_TTL_ALERTS = 30


def _headers() -> dict[str, str]:
    return {
        "User-Agent": identity.user_agent(),
        "Accept": "application/geo+json",
    }


def _fetcher(url: str, headers: dict[str, str]) -> httpx.Response:
    with httpx.Client(timeout=15.0) as client:
        return client.get(url, headers=headers)


def get_json(url: str, default_ttl: int) -> dict[str, Any]:
    """Cached GET. Routes 4xx problem+json into typed errors."""
    try:
        return cache.get_or_fetch(url, _headers(), default_ttl, fetcher=_fetcher)
    except cache.ProblemJsonError as exc:
        _route_problem(exc.status_code, exc.body)
        raise


def _route_problem(status: int, body: dict[str, Any]) -> None:
    title = (body.get("title") or "").lower()
    detail = body.get("detail") or ""
    param_err = body.get("parameterErrors") or []
    if status == 404 and "invalid point" in title:
        raise InvalidPointError(detail or "Point is outside NWS coverage.")
    if status == 404:
        raise NotFoundError(detail or "NWS resource not found.")
    if status == 400 and param_err:
        first = param_err[0] if param_err else {}
        param = first.get("parameter") or ""
        msg = first.get("message") or detail
        raise ParameterError(f"{param}: {msg}".strip(": "))
    if status == 400:
        raise ParameterError(detail or "NWS rejected request parameters.")
    raise RuntimeError(f"NWS {status}: {title} {detail}".strip())
