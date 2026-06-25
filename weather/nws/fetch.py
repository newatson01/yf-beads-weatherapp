"""Bundle the four follow-up calls into one `fetch_bundle(lat, lon)`.

Uses `httpx`'s thread executor (via `concurrent.futures.ThreadPoolExecutor`)
because `httpx.Client` is sync; the parallel fan-out is small enough that
asyncio adds no real win. Failures in any single call are caught — the
bundle still renders the other three with a missing-section indicator.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Iterable

from . import endpoints
from .stations import pick_first_usable_station


@dataclass
class WeatherBundle:
    points: dict[str, Any]
    forecast: dict[str, Any] | None
    forecast_hourly: dict[str, Any] | None
    stations: dict[str, Any] | None
    observation: dict[str, Any] | None
    alerts: dict[str, Any] | None
    station_id: str | None = None
    observation_degraded: bool = False
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def timezone(self) -> str:
        props = self.points.get("properties") if isinstance(self.points, dict) else None
        if isinstance(props, dict):
            tz = props.get("timeZone")
            if isinstance(tz, str) and tz:
                return tz
        return "UTC"

    def to_jsonable(self, preset: str, location: Any = None) -> dict[str, Any]:
        return {
            "location": {"lat": location.lat, "lon": location.lon, "label": location.label} if location else None,
            "units": preset,
            "timezone": self.timezone,
            "points": self.points,
            "forecast": self.forecast,
            "forecast_hourly": self.forecast_hourly,
            "station_id": self.station_id,
            "observation": self.observation,
            "observation_degraded": self.observation_degraded,
            "alerts": self.alerts,
            "errors": self.errors,
        }


def fetch_bundle(lat: float, lon: float) -> WeatherBundle:
    points_body = endpoints.points(lat, lon)
    tasks = {
        "forecast": lambda: endpoints.forecast(points_body),
        "forecast_hourly": lambda: endpoints.forecast_hourly(points_body),
        "stations": lambda: endpoints.stations(points_body),
        "alerts": lambda: endpoints.alerts_active(lat, lon),
    }
    results: dict[str, Any] = {}
    errors: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {key: pool.submit(fn) for key, fn in tasks.items()}
        for key, fut in futures.items():
            try:
                results[key] = fut.result()
            except Exception as exc:
                errors[key] = f"{type(exc).__name__}: {exc}"
                results[key] = None

    station_id, obs, degraded = pick_first_usable_station(results.get("stations"))
    if obs is None and station_id is None:
        errors.setdefault("observation", "no usable station within 5-station cap")

    return WeatherBundle(
        points=points_body,
        forecast=results.get("forecast"),
        forecast_hourly=results.get("forecast_hourly"),
        stations=results.get("stations"),
        observation=obs,
        alerts=results.get("alerts"),
        station_id=station_id,
        observation_degraded=degraded,
        errors=errors,
    )


def _station_ids(stations_body: Any) -> Iterable[str]:
    if not isinstance(stations_body, dict):
        return ()
    feats = stations_body.get("features")
    if not isinstance(feats, list):
        return ()
    out: list[str] = []
    for f in feats:
        props = f.get("properties") if isinstance(f, dict) else None
        sid = props.get("stationIdentifier") if isinstance(props, dict) else None
        if isinstance(sid, str) and sid:
            out.append(sid)
    return out
