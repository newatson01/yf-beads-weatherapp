"""End-to-end smoke test against the live NWS + Nominatim.

Gated by `WEATHER_E2E=1` so it does not run by default. It exercises the
full data path with no respx mocking: `weather 97330` should fetch real
data and exit 0. The test still uses an isolated XDG via the `isolated_xdg`
autouse fixture, so it never touches the operator's real cache.
"""

from __future__ import annotations

import os
import sys
import subprocess
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    os.environ.get("WEATHER_E2E") != "1",
    reason="set WEATHER_E2E=1 to run the live smoke test",
)


def test_weather_97330_live(configured, tmp_path: Path):
    env = os.environ.copy()
    env["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    env["XDG_CACHE_HOME"] = str(tmp_path / "cache")

    # `configured` fixture wrote the config; ensure the contact survived.
    # Re-read into the live env (it is process-scoped via XDG paths above).
    from weather import config as cfg

    cfg.save({
        "home": {"input": "97330"},
        "identity": {"contact": "weather-cli-e2e@example.org"},
        "units": {"preset": "imperial"},
    })

    result = subprocess.run(
        [sys.executable, "-m", "weather", "97330"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, f"stderr=\n{result.stderr}"
    out = result.stdout
    assert "Corvallis" in out or "97330" in out
