from pathlib import Path

from platformdirs import user_cache_dir, user_config_dir

_APP = "weather"


def config_dir() -> Path:
    return Path(user_config_dir(_APP))


def cache_dir() -> Path:
    return Path(user_cache_dir(_APP))


def config_file() -> Path:
    return config_dir() / "config.toml"


def cache_file() -> Path:
    return cache_dir() / "cache.json"


def geocode_cache_file() -> Path:
    return cache_dir() / "geocode.json"


def ensure_config_dir() -> Path:
    d = config_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d


def ensure_cache_dir() -> Path:
    d = cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d
