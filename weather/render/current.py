"""Current-conditions panel."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .. import units as units_mod


def render(console: Console, bundle: Any, location: Any, preset: str) -> None:
    obs = getattr(bundle, "observation", None) or {}
    tz_name = getattr(bundle, "timezone", None) or "UTC"
    station_id = getattr(bundle, "station_id", None) or ""
    degraded = getattr(bundle, "observation_degraded", False)

    props = obs.get("properties") if isinstance(obs, dict) else None
    if not isinstance(props, dict):
        console.print(Panel("No current observation available.", title=str(location.label), border_style="white"))
        return

    text_desc = props.get("textDescription") or "—"
    temp = units_mod.from_observation(props.get("temperature"), preset)
    feels = units_mod.from_observation(props.get("heatIndex") if props.get("heatIndex", {}).get("value") is not None else props.get("windChill"), preset)
    dewpt = units_mod.from_observation(props.get("dewpoint"), preset)
    humidity = units_mod.from_observation(props.get("relativeHumidity"), preset)
    wind_speed = units_mod.from_observation(props.get("windSpeed"), preset)
    pressure = units_mod.from_observation(props.get("barometricPressure"), preset)
    visibility = units_mod.from_observation(props.get("visibility"), preset)

    ts_str = props.get("timestamp")
    age = _age_text(ts_str, tz_name)

    table = Table.grid(padding=(0, 1))
    table.add_column(justify="right", style="bold")
    table.add_column()
    table.add_row("Conditions", text_desc)
    table.add_row("Temp", temp.as_text())
    if feels.value is not None:
        table.add_row("Feels like", feels.as_text())
    table.add_row("Dewpoint", dewpt.as_text())
    table.add_row("Humidity", humidity.as_text())
    table.add_row("Wind", wind_speed.as_text())
    table.add_row("Pressure", pressure.as_text())
    table.add_row("Visibility", visibility.as_text())
    if station_id:
        suffix = " (degraded observation)" if degraded else ""
        table.add_row("Station", f"{station_id}{suffix}")
    if age:
        table.add_row("Observed", age)

    title = Text(location.label or "Current conditions", style="bold cyan")
    console.print(Panel(table, title=title, border_style="cyan", expand=False))


def _age_text(ts_str: Any, tz_name: str) -> str:
    if not isinstance(ts_str, str):
        return ""
    try:
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    except ValueError:
        return ""
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    local = ts.astimezone(tz)
    now = datetime.now(tz=tz)
    rel = units_mod.relative_minutes_ago(ts.timestamp(), now.timestamp())
    return f"{local.strftime('%H:%M %Z')} ({rel})"
