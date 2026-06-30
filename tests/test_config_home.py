"""Reader tolerance for the home-location config shape.

`config set home <x>` and hand-edits write a bare top-level string
(`home = "59875"`) rather than the canonical table (`[home] input = "..."`).
The reader must accept both so a natural hand-edit can't wedge the app with
`AttributeError: 'str' object has no attribute 'get'`.
"""

from __future__ import annotations

from weather import config


def test_home_input_table_form():
    cfg = {"home": {"input": "97330"}}
    assert config.home_input(cfg) == "97330"
    assert config.home_is_configured(cfg) is True


def test_home_input_bare_string_shorthand():
    # The shape `config set home 59875` produces — must not crash.
    cfg = {"home": "59875"}
    assert config.home_input(cfg) == "59875"
    assert config.home_is_configured(cfg) is True


def test_home_input_latlon_dict():
    cfg = {"home": {"input": {"lat": 44.56, "lon": -123.26}}}
    assert config.home_input(cfg) == {"lat": 44.56, "lon": -123.26}
    assert config.home_is_configured(cfg) is True


def test_home_input_latlon_dict_missing_lon_not_configured():
    cfg = {"home": {"input": {"lat": 44.56}}}
    assert config.home_is_configured(cfg) is False


def test_home_unset_variants_not_configured():
    assert config.home_is_configured({"home": ""}) is False
    assert config.home_is_configured({"home": "   "}) is False
    assert config.home_is_configured({"home": {"input": ""}}) is False
    assert config.home_is_configured({}) is False


def test_set_home_input_over_bare_string_shorthand():
    """`config set home.input <x>` must succeed even when the on-disk config
    holds the bare-string shorthand (`home = "59875"`), upgrading it to the
    canonical table form rather than raising "not addressable"."""
    config.save({"home": "59875", "identity": {"contact": "t@example.org"}})
    config.set("home.input", "97330")
    cfg = config.load()
    assert cfg["home"] == {"input": "97330"}
    assert config.home_input(cfg) == "97330"


def test_set_builds_missing_nested_path():
    config.save({"identity": {"contact": "t@example.org"}})
    config.set("home.input", "97330")
    assert config.load()["home"] == {"input": "97330"}


def test_set_preserves_existing_table_siblings():
    config.save({"home": {"input": "97330"}, "units": {"preset": "imperial"}})
    config.set("home.input", "10001")
    cfg = config.load()
    assert cfg["home"]["input"] == "10001"
    assert cfg["units"]["preset"] == "imperial"


def test_set_bare_home_shorthand_still_works():
    config.save({"identity": {"contact": "t@example.org"}})
    config.set("home", "59875")
    assert config.load()["home"] == "59875"
    assert config.home_is_configured() is True


def test_resolve_location_accepts_bare_string_home(monkeypatch):
    """_resolve_location must read the shorthand without raising."""
    from weather import cli
    from weather.geocode.types import Location

    captured = {}

    def fake_resolve(value):
        captured["value"] = value
        return Location(lat=0.0, lon=0.0, label=value)

    monkeypatch.setattr("weather.geocode.resolve", fake_resolve)

    loc = cli._resolve_location(None, None, None, {"home": "59875"})
    assert captured["value"] == "59875"
    assert loc is not None
