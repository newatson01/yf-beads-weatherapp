"""7-day forecast table (day + night rows)."""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.table import Table

from .. import units as units_mod


def render(console: Console, bundle: Any, preset: str) -> None:
    forecast = getattr(bundle, "forecast", None) or {}
    props = forecast.get("properties") if isinstance(forecast, dict) else None
    periods = props.get("periods") if isinstance(props, dict) else None
    if not isinstance(periods, list) or not periods:
        return

    table = Table(title="7-day forecast", title_style="bold cyan", expand=False)
    table.add_column("Period")
    table.add_column("Temp", justify="right")
    table.add_column("Wind")
    table.add_column("Forecast")

    for p in periods[:14]:  # 7 days × 2 (day/night)
        name = p.get("name") or ""
        temp_val, temp_unit = units_mod.temperature_for_display(
            p.get("temperature"), p.get("temperatureUnit") or "F", preset
        )
        temp_cell = f"{int(round(temp_val))}{temp_unit}" if temp_val is not None else "—"
        wind_cell = units_mod.wind_for_display(p.get("windSpeed"), preset)
        if p.get("windDirection"):
            wind_cell = f"{p['windDirection']} {wind_cell}".strip()
        short = p.get("shortForecast") or ""
        style = "white" if p.get("isDaytime", True) else "bright_black"
        table.add_row(name, temp_cell, wind_cell, short, style=style)

    console.print(table)
