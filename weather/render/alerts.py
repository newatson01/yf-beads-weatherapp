"""Active-alerts renderer.

`/alerts/active?point=lat,lon` returns a GeoJSON FeatureCollection. When
`features == []`, this renders nothing — silently absent is the correct UX
for a daily-use CLI. Otherwise, one `rich.Panel` per active alert with a
severity-mapped border color.
"""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.text import Text


_SEVERITY_STYLES = {
    "Extreme": "bold white on red",
    "Severe": "bold white on red",
    "Moderate": "bold black on yellow",
    "Minor": "bold black on cyan",
}

_SEVERITY_BORDERS = {
    "Extreme": "red",
    "Severe": "red",
    "Moderate": "yellow",
    "Minor": "cyan",
}


def render(console: Console, bundle: Any) -> None:
    """Render active alerts from a WeatherBundle. Silent on empty."""
    alerts = _features(bundle)
    if not alerts:
        return
    for alert in alerts:
        props = alert.get("properties") or {}
        event = props.get("event") or "Weather Alert"
        severity = props.get("severity") or "Minor"
        headline = props.get("headline") or event
        description = (props.get("description") or "").strip()
        body = Text()
        title_style = _SEVERITY_STYLES.get(severity, "bold")
        body.append(f" {event} ", style=title_style)
        body.append(f"  ({severity})\n", style="bold")
        body.append(headline + "\n", style="bold")
        if description:
            body.append("\n")
            body.append(description)
        border = _SEVERITY_BORDERS.get(severity, "white")
        console.print(Panel(body, border_style=border, expand=True))


def _features(bundle: Any) -> list[dict[str, Any]]:
    alerts = getattr(bundle, "alerts", None)
    if alerts is None and isinstance(bundle, dict):
        alerts = bundle.get("alerts")
    if not isinstance(alerts, dict):
        return []
    feats = alerts.get("features")
    return feats if isinstance(feats, list) else []
