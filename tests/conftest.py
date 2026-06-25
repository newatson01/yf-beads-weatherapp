from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_xdg(tmp_path: Path, monkeypatch):
    """Point XDG dirs at a clean tmp_path so tests never touch the real config/cache."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    (tmp_path / "config").mkdir()
    (tmp_path / "cache").mkdir()
    yield tmp_path


@pytest.fixture
def configured(monkeypatch):
    """Pre-populate identity.contact so identity.user_agent() doesn't raise."""
    from weather import config as cfg

    cfg.save({
        "home": {"input": "97330"},
        "identity": {"contact": "test@example.org"},
        "units": {"preset": "imperial"},
    })
    yield
