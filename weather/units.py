"""Unit conversions for observation (WMO codes) and forecast (imperial strings).

Two unit-paths are normalized to a common output:

- Observation values arrive as `{"unitCode": "wmoUnit:degC", "value": 12.3}`.
  We support `degC`, `degF`, `km_h-1`, `m_s-1`, `m`, `Pa`, `percent`,
  `wmoUnit:` prefix optional.
- Forecast values are imperial strings: temperatures as `{ "temperature": 72,
  "temperatureUnit": "F" }` and wind as `"7 mph"` or `"5 to 10 mph"`.

QC flags (`V`, `Z`, `C`) on observations: `Z` (suspect) and `C` (questionable)
are tolerated but the renderer may dim them; this module surfaces the flag but
does not gate conversion.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Quantity:
    value: float | None
    unit: str
    qc: str | None = None  # observation quality control flag

    def as_text(self) -> str:
        if self.value is None:
            return "—"
        return f"{round(self.value)} {self.unit}"


def _strip_prefix(code: str) -> str:
    return code.replace("wmoUnit:", "")


def from_observation(rec: dict[str, Any] | None, preset: str) -> Quantity:
    """Convert one observation field to the active unit preset.

    `rec` is the `{"unitCode", "value", "qualityControl"?}` block; may be None.
    """
    if not isinstance(rec, dict):
        return Quantity(value=None, unit="")
    code = _strip_prefix(str(rec.get("unitCode") or ""))
    value = rec.get("value")
    qc = rec.get("qualityControl")
    if value is None:
        return Quantity(value=None, unit=_display_unit(code, preset), qc=qc)
    val = float(value)
    converted, unit = _convert_observation(val, code, preset)
    return Quantity(value=converted, unit=unit, qc=qc)


def _convert_observation(val: float, code: str, preset: str) -> tuple[float, str]:
    if code in ("degC", "wmoUnit:degC"):
        if preset == "imperial":
            return (val * 9 / 5 + 32, "°F")
        return (val, "°C")
    if code in ("degF",):
        if preset == "metric":
            return ((val - 32) * 5 / 9, "°C")
        return (val, "°F")
    if code in ("km_h-1",):
        if preset == "imperial":
            return (val * 0.621371, "mph")
        return (val, "km/h")
    if code in ("m_s-1",):
        if preset == "imperial":
            return (val * 2.23694, "mph")
        return (val * 3.6, "km/h")
    if code in ("Pa",):
        # display as inHg (imperial) or hPa (metric)
        if preset == "imperial":
            return (val / 3386.389, "inHg")
        return (val / 100.0, "hPa")
    if code in ("m",):
        if preset == "imperial":
            return (val * 3.28084, "ft")
        return (val, "m")
    if code in ("percent",):
        return (val, "%")
    if code in ("degree_(angle)",):
        return (val, "°")
    return (val, code or "")


def _display_unit(code: str, preset: str) -> str:
    code = _strip_prefix(code)
    return {
        "degC": "°F" if preset == "imperial" else "°C",
        "degF": "°C" if preset == "metric" else "°F",
        "km_h-1": "mph" if preset == "imperial" else "km/h",
        "m_s-1": "mph" if preset == "imperial" else "km/h",
        "Pa": "inHg" if preset == "imperial" else "hPa",
        "m": "ft" if preset == "imperial" else "m",
        "percent": "%",
        "degree_(angle)": "°",
    }.get(code, code or "")


# ---- Forecast (imperial strings) -------------------------------------------------

def temperature_for_display(value: Any, unit_letter: str, preset: str) -> tuple[float | None, str]:
    """Convert a forecast temperature pair to the active preset.

    Inputs: `{"temperature": 72, "temperatureUnit": "F"}` -> (value, "F"|"C").
    """
    if value is None:
        return (None, "°" + unit_letter)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return (None, "°" + unit_letter)
    u = (unit_letter or "F").upper()
    if preset == "metric" and u == "F":
        return ((v - 32) * 5 / 9, "°C")
    if preset == "imperial" and u == "C":
        return (v * 9 / 5 + 32, "°F")
    return (v, "°" + u)


_WIND_PAIR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:to\s*(\d+(?:\.\d+)?))?\s*(mph|km/h|kph|m/s)?", re.I)


def wind_for_display(text: str | None, preset: str) -> str:
    """Convert a forecast wind string for display.

    NWS forecast wind strings are imperial ("7 mph" or "5 to 10 mph"). When
    `preset == "metric"`, convert to km/h. Anything we can't parse comes through
    untouched.
    """
    if not text:
        return ""
    m = _WIND_PAIR_RE.search(text)
    if not m:
        return text
    lo = float(m.group(1))
    hi = float(m.group(2)) if m.group(2) else None
    unit = (m.group(3) or "mph").lower()
    if preset == "metric":
        if unit in ("mph",):
            lo_out, unit_out = lo * 1.609344, "km/h"
            hi_out = hi * 1.609344 if hi is not None else None
        elif unit in ("m/s",):
            lo_out, unit_out = lo * 3.6, "km/h"
            hi_out = hi * 3.6 if hi is not None else None
        else:
            lo_out, unit_out, hi_out = lo, unit, hi
    else:
        if unit in ("km/h", "kph"):
            lo_out, unit_out = lo * 0.621371, "mph"
            hi_out = hi * 0.621371 if hi is not None else None
        elif unit == "m/s":
            lo_out, unit_out = lo * 2.23694, "mph"
            hi_out = hi * 2.23694 if hi is not None else None
        else:
            lo_out, unit_out, hi_out = lo, unit, hi
    if hi_out is not None:
        return f"{round(lo_out)} to {round(hi_out)} {unit_out}"
    return f"{round(lo_out)} {unit_out}"


def relative_minutes_ago(then_ts: float, now_ts: float) -> str:
    delta = max(0, int((now_ts - then_ts) // 60))
    if delta < 1:
        return "just now"
    if delta < 60:
        return f"{delta} min ago"
    hours = delta // 60
    mins = delta % 60
    if hours < 24:
        return f"{hours}h {mins}m ago"
    days = hours // 24
    return f"{days}d ago"
