"""Bounded station fallback.

Walk `stations.features[i]` until an observation has non-null core fields
(temp + wind), **capped at 5 stations**. If none yield valid temp+wind in
those 5, return the best-available with a degraded flag set.
"""

from __future__ import annotations

from typing import Any

from . import endpoints

MAX_STATIONS = 5


def pick_first_usable_station(stations_body: Any) -> tuple[str | None, dict[str, Any] | None, bool]:
    """Return (station_id, observation, degraded).

    `degraded` is True when no station within MAX_STATIONS had non-null
    temp+wind; the returned observation is the best we found, or None.
    """
    if not isinstance(stations_body, dict):
        return (None, None, False)
    feats = stations_body.get("features") or []
    if not isinstance(feats, list):
        return (None, None, False)

    best: tuple[str, dict[str, Any]] | None = None
    for idx, feat in enumerate(feats[:MAX_STATIONS]):
        sid = _station_id(feat)
        if not sid:
            continue
        try:
            obs = endpoints.observations_latest(sid)
        except Exception:
            continue
        if _has_core_fields(obs):
            return (sid, obs, False)
        if best is None:
            best = (sid, obs)
    if best is not None:
        return (best[0], best[1], True)
    return (None, None, False)


def _station_id(feat: Any) -> str | None:
    props = feat.get("properties") if isinstance(feat, dict) else None
    sid = props.get("stationIdentifier") if isinstance(props, dict) else None
    return sid if isinstance(sid, str) and sid else None


def _has_core_fields(obs: Any) -> bool:
    if not isinstance(obs, dict):
        return False
    props = obs.get("properties") if isinstance(obs, dict) else None
    if not isinstance(props, dict):
        return False
    temp = (props.get("temperature") or {}).get("value")
    wind = (props.get("windSpeed") or {}).get("value")
    return temp is not None and wind is not None
