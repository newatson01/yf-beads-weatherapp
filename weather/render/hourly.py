"""Hourly forecast table (next 12h, tz-aware)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from rich.console import Console
from rich.table import Table

from .. import units as units_mod


def render(console: Console, bundle: Any, preset: str) -> None:
    hourly = getattr(bundle, "forecast_hourly", None) or {}
    tz_name = getattr(bundle, "timezone", None) or "UTC"

    props = hourly.get("properties") if isinstance(hourly, dict) else None
    periods = props.get("periods") if isinstance(props, dict) else None
    if not isinstance(periods, list) or not periods:
        return

    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    now_grid = datetime.now(tz=tz)

    upcoming: list[dict[str, Any]] = []
    for p in periods:
        end_str = p.get("endTime")
        if not isinstance(end_str, str):
            continue
        try:
            end_dt = datetime.fromisoformat(end_str.replace("Z", "+00:00")).astimezone(tz)
        except ValueError:
            continue
        if end_dt > now_grid:
            upcoming.append({**p, "_endDt": end_dt, "_startDt": _start_dt(p, tz)})
        if len(upcoming) >= 12:
            break

    if not upcoming:
        return

    table = Table(title="Next 12 hours", title_style="bold cyan", expand=False)
    table.add_column("Time")
    table.add_column("Temp", justify="right")
    table.add_column("Precip", justify="right")
    table.add_column("Wind")
    table.add_column("Forecast")

    for p in upcoming:
        start_dt: datetime = p["_startDt"]
        time_cell = start_dt.strftime("%a %H:%M")
        temp_val, temp_unit = units_mod.temperature_for_display(
            p.get("temperature"), p.get("temperatureUnit") or "F", preset
        )
        temp_cell = f"{int(round(temp_val))}{temp_unit}" if temp_val is not None else "—"
        pop = ((p.get("probabilityOfPrecipitation") or {}).get("value"))
        pop_cell = f"{int(pop)}%" if isinstance(pop, (int, float)) else ""
        wind_cell = units_mod.wind_for_display(p.get("windSpeed"), preset)
        if p.get("windDirection"):
            wind_cell = f"{p['windDirection']} {wind_cell}".strip()
        short = p.get("shortForecast") or ""
        table.add_row(time_cell, temp_cell, pop_cell, wind_cell, short)

    console.print(table)


def _start_dt(period: dict[str, Any], tz) -> datetime:
    s = period.get("startTime")
    if isinstance(s, str):
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(tz)
        except ValueError:
            pass
    return datetime.now(tz=tz)
