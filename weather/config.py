"""Config file load/save + first-run prompts.

TOML schema:

    [home]
    input = "97330"        # ZIP, "City, ST", or {lat=..., lon=...}

    [identity]
    contact = "you@example.com"

    [units]
    preset = "imperial"    # imperial | metric
"""

from __future__ import annotations

import os
import tempfile
import tomllib
from pathlib import Path
from typing import Any

import tomli_w

from . import paths

_DEFAULTS: dict[str, Any] = {
    "home": {"input": ""},
    "identity": {"contact": ""},
    "units": {"preset": "imperial"},
}

_PLACEHOLDER_CONTACTS = {
    "",
    "you@example.com",
    "your-email@example.com",
    "example@example.com",
}


def load() -> dict[str, Any]:
    path = paths.config_file()
    if not path.exists():
        return _deep_copy_defaults()
    with path.open("rb") as fh:
        loaded = tomllib.load(fh)
    return _merge_defaults(loaded)


def save(cfg: dict[str, Any]) -> None:
    paths.ensure_config_dir()
    path = paths.config_file()
    fd, tmp_path = tempfile.mkstemp(
        prefix=".config.toml.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as fh:
            tomli_w.dump(cfg, fh)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except FileNotFoundError:
            pass
        raise


def get(key: str) -> Any:
    cfg = load()
    cur: Any = cfg
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def set(key: str, value: Any) -> None:
    cfg = load()
    parts = key.split(".")
    cur: dict[str, Any] = cfg
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            # Build (or rebuild) the intermediate table. This also upgrades a
            # scalar shorthand into its canonical table form — e.g. setting
            # `home.input` over an existing bare `home = "59875"`.
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value
    save(cfg)


def contact_is_configured(cfg: dict[str, Any] | None = None) -> bool:
    cfg = cfg if cfg is not None else load()
    contact = (cfg.get("identity", {}).get("contact") or "").strip()
    return contact not in _PLACEHOLDER_CONTACTS


def home_input(cfg: dict[str, Any] | None = None) -> Any:
    """Return the effective home input value.

    Accepts both the canonical table form (`[home] input = "..."`) and the
    bare-string shorthand a hand-edit or `config set home <x>` produces
    (`home = "..."`). Returns the inner value in either case (a string, a
    `{lat, lon}` dict, or None/"" when unset).
    """
    cfg = cfg if cfg is not None else load()
    home = cfg.get("home")
    if isinstance(home, dict):
        return home.get("input")
    return home


def home_is_configured(cfg: dict[str, Any] | None = None) -> bool:
    cfg = cfg if cfg is not None else load()
    home = home_input(cfg)
    if isinstance(home, dict):
        return "lat" in home and "lon" in home
    return bool(home and str(home).strip())


def first_run_prompts(cfg: dict[str, Any] | None = None, *, input_fn=input) -> dict[str, Any]:
    """Interactively populate missing required keys, then persist.

    `input_fn` is injectable for tests.
    """
    cfg = cfg if cfg is not None else load()
    if not home_is_configured(cfg):
        prompt = (
            "Set a default home location.\n"
            "  Examples: 97330  |  Corvallis, OR  |  44.5646,-123.262\n"
            "home> "
        )
        cfg.setdefault("home", {})["input"] = input_fn(prompt).strip()
    if not contact_is_configured(cfg):
        prompt = (
            "An identifying email or URL is REQUIRED.\n"
            "  - NWS returns 403 with an empty User-Agent.\n"
            "  - Nominatim bans stock library UAs.\n"
            "contact> "
        )
        cfg.setdefault("identity", {})["contact"] = input_fn(prompt).strip()
    save(cfg)
    return cfg


def _deep_copy_defaults() -> dict[str, Any]:
    return {k: dict(v) if isinstance(v, dict) else v for k, v in _DEFAULTS.items()}


def _merge_defaults(loaded: dict[str, Any]) -> dict[str, Any]:
    merged = _deep_copy_defaults()
    for section, val in loaded.items():
        if isinstance(val, dict) and isinstance(merged.get(section), dict):
            merged[section].update(val)
        else:
            merged[section] = val
    return merged
