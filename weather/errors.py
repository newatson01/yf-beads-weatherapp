"""Friendly, traceback-free error formatting for the CLI.

The NWS client and downstream layers raise typed exceptions; this module
maps them to human-friendly strings and exit codes. Anything unexpected is
caught at the CLI layer and surfaced as a generic "weather: error: ...".
"""

from __future__ import annotations


class InvalidPointError(RuntimeError):
    """NWS rejected the (lat,lon) as outside its coverage area."""


class NotFoundError(RuntimeError):
    """NWS returned 404 for a resource we expected to exist."""


class ParameterError(RuntimeError):
    """NWS rejected a parameter (e.g. malformed coordinates)."""


class AmbiguousLocationError(RuntimeError):
    """User input is missing required context (e.g. 'Springfield' with no state)."""


def format_user_error(exc: BaseException) -> str:
    name = type(exc).__name__
    msg = str(exc) or name
    if isinstance(exc, InvalidPointError):
        return (
            "weather: NWS does not cover this location.\n"
            "  NWS data is US-only. Try a US ZIP, US 'City, State', or US (lat,lon)."
        )
    if isinstance(exc, ParameterError):
        return (
            f"weather: malformed coordinates: {msg}\n"
            "  Use --lat <decimal> --lon <decimal> (e.g. --lat 44.5646 --lon -123.262)."
        )
    if isinstance(exc, AmbiguousLocationError):
        return (
            "weather: ambiguous location.\n"
            "  Include the US state, e.g. 'Springfield, IL'. ZIP is unambiguous too."
        )
    if isinstance(exc, NotFoundError):
        return f"weather: NWS returned 404: {msg}"
    # Identity / config gap
    name_lower = name.lower()
    if "contact" in name_lower or "missingcontact" in name_lower:
        return (
            "weather: identity.contact is not configured.\n"
            "  Run `weather` once and complete the first-run prompt, or hand-edit\n"
            "  ~/.config/weather/config.toml."
        )
    # Network unreachable, no stale cache to fall back on.
    if name == "NetworkUnavailable":
        return (
            "weather: network is unreachable and no cached data is available.\n"
            "  Try again when online, or rerun on a location you've fetched before."
        )
    return f"weather: error: {msg}"
