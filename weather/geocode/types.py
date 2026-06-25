from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Location:
    lat: float
    lon: float
    label: str
