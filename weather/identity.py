"""Identifying User-Agent for outbound HTTP.

NWS returns 403 with an empty UA; Nominatim's policy explicitly bans stock
library UAs. The package version comes from `weather.__version__`; the
contact comes from `config.identity.contact`.
"""

from __future__ import annotations

from . import __version__, config


class MissingContactError(RuntimeError):
    """Raised when identity.contact is empty/placeholder."""


def user_agent(contact: str | None = None) -> str:
    """Build the `weather-cli/<version> (<contact>)` UA string.

    Reads contact from config when not given. Raises MissingContactError if
    the contact is empty or still a placeholder.
    """
    if contact is None:
        contact = (config.get("identity.contact") or "").strip()
    if not config.contact_is_configured({"identity": {"contact": contact}}):
        raise MissingContactError(
            "identity.contact is not configured. "
            "Run `weather` once to complete the first-run prompt, "
            "or hand-edit ~/.config/weather/config.toml."
        )
    return f"weather-cli/{__version__} ({contact})"
