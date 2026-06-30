"""Click-based CLI entrypoint.

The top-level command (no subcommand) is the daily-use weather invocation:
location resolution → NWS fetch → rich rendering. Subcommands (`config`,
`about`) cover ancillary verbs.
"""

from __future__ import annotations

import json
import sys

import click
from rich.console import Console

from . import __version__, config


CONSOLE = Console()


class _DefaultGroup(click.Group):
    """A click.Group that falls back to a default subcommand when the first
    arg belongs to that subcommand rather than the group.

    This lets `weather 97330` and `weather --current` route to the `show`
    subcommand while `weather config get X` still resolves `config` and
    `weather --help` / `--version` stay on the group.

    The rerouting happens in `parse_args` (not `resolve_command`): click parses
    the group's own options *before* command resolution, so an unknown option
    like `--current` raises "No such option" during parsing — too early for a
    `resolve_command` fallback to catch. Injecting the default command name at
    the front of the arg list before parsing sends those tokens to `show`.
    """

    def __init__(self, *args, default_cmd: str = "show", **kwargs):
        super().__init__(*args, **kwargs)
        self.default_cmd = default_cmd

    def parse_args(self, ctx, args):
        if args and args[0] not in self.commands:
            first = args[0]
            # Leave the group's own options (`--help`, `-h`, `--version`)
            # alone; route everything else (positionals and show's options)
            # to the default subcommand.
            is_group_option = first.startswith("-") and any(
                first in param.opts or first in param.secondary_opts
                for param in self.get_params(ctx)
            )
            if not is_group_option:
                args = [self.default_cmd, *args]
        return super().parse_args(ctx, args)


def _print_about() -> None:
    body = (
        f"weather-cli {__version__}\n\n"
        "Data sources:\n"
        "  - National Weather Service (api.weather.gov)  — public domain, US.gov\n"
        "  - OpenStreetMap / Nominatim                    — © OpenStreetMap contributors (ODbL)\n"
        "    Usage policy: https://operations.osmfoundation.org/policies/nominatim/\n"
        "  - GeoNames postal data (pgeocode)              — CC-BY 4.0 GeoNames\n\n"
        "Not affiliated with NWS, OSM, or GeoNames."
    )
    click.echo(body)


@click.group(
    cls=_DefaultGroup,
    default_cmd="show",
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(__version__, prog_name="weather")
@click.pass_context
def main(ctx: click.Context) -> None:
    """Interactive weather for the terminal, backed by api.weather.gov.

    With no arguments, renders the saved home location. Positional args
    (`weather 97330`, `weather "Corvallis, OR"`) are routed to `show`.
    """
    if ctx.invoked_subcommand is None:
        # `weather` with no args → invoke `show` with no location.
        ctx.invoke(show)


@main.command("show", context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("location", required=False)
@click.option("--lat", type=float, help="Latitude (use with --lon).")
@click.option("--lon", type=float, help="Longitude (use with --lat).")
@click.option(
    "--units",
    type=click.Choice(["imperial", "metric"], case_sensitive=False),
    help="Override config units preset for one run.",
)
@click.option("--current", is_flag=True, help="Show current conditions only.")
@click.option("--hourly", is_flag=True, help="Show hourly forecast only.")
@click.option("--7day", "seven_day", is_flag=True, help="Show 7-day forecast only.")
@click.option("--alerts", is_flag=True, help="Show active alerts only.")
@click.option("-j", "--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
@click.option("--clear-cache", is_flag=True, help="Wipe cache.json and geocode.json.")
def show(
    location: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    units: str | None = None,
    current: bool = False,
    hourly: bool = False,
    seven_day: bool = False,
    alerts: bool = False,
    as_json: bool = False,
    clear_cache: bool = False,
) -> None:
    """Render the weather for LOCATION (or the saved home location)."""
    if clear_cache:
        from . import cache as cache_mod

        cache_mod.clear()
        click.echo("cache cleared.")
        return

    cfg = config.load()
    if not config.home_is_configured(cfg) or not config.contact_is_configured(cfg):
        cfg = config.first_run_prompts(cfg)

    sections = _select_sections(current, hourly, seven_day, alerts)

    try:
        from .nws.fetch import fetch_bundle  # noqa: F401  (import side-effects)
        from .geocode import resolve  # noqa: F401
    except Exception as exc:
        raise click.ClickException(f"weather is not fully built yet: {exc}") from exc

    loc = _resolve_location(location, lat, lon, cfg)
    if loc is None:
        raise click.ClickException(
            "Could not resolve location. "
            "Try a US ZIP, 'City, ST', or --lat <x> --lon <y>."
        )

    units_preset = (units or cfg.get("units", {}).get("preset") or "imperial").lower()

    try:
        bundle = fetch_bundle(loc.lat, loc.lon)
    except Exception as exc:
        from .errors import format_user_error

        click.echo(format_user_error(exc), err=True)
        sys.exit(1)

    if as_json:
        click.echo(json.dumps(bundle.to_jsonable(units_preset, location=loc), indent=2))
        return

    _render_bundle(bundle, loc, units_preset, sections)


def _select_sections(current: bool, hourly: bool, seven_day: bool, alerts: bool) -> set[str]:
    requested = {
        "current": current,
        "hourly": hourly,
        "7day": seven_day,
        "alerts": alerts,
    }
    chosen = {name for name, on in requested.items() if on}
    return chosen or {"current", "hourly", "7day", "alerts"}


def _resolve_location(location, lat, lon, cfg):
    from .geocode import resolve

    if lat is not None and lon is not None:
        from .geocode.types import Location

        return Location(lat=float(lat), lon=float(lon), label=f"{lat:.4f},{lon:.4f}")
    if location:
        return resolve(location)
    home_input = config.home_input(cfg)
    if isinstance(home_input, dict) and "lat" in home_input and "lon" in home_input:
        from .geocode.types import Location

        return Location(
            lat=float(home_input["lat"]),
            lon=float(home_input["lon"]),
            label="home",
        )
    if isinstance(home_input, str) and home_input.strip():
        return resolve(home_input)
    return None


def _render_bundle(bundle, loc, units_preset, sections) -> None:
    from .render import alerts as alerts_render
    from .render import current as current_render
    from .render import forecast as forecast_render
    from .render import hourly as hourly_render

    if "current" in sections:
        current_render.render(CONSOLE, bundle, loc, units_preset)
    if "hourly" in sections:
        hourly_render.render(CONSOLE, bundle, units_preset)
    if "7day" in sections:
        forecast_render.render(CONSOLE, bundle, units_preset)
    if "alerts" in sections:
        alerts_render.render(CONSOLE, bundle)


@main.group(name="config")
def config_cmd() -> None:
    """Read/write configuration values."""


@config_cmd.command("get")
@click.argument("key")
def config_get(key: str) -> None:
    value = config.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        sys.exit(1)
    click.echo(value if isinstance(value, str) else json.dumps(value))


@config_cmd.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str) -> None:
    config.set(key, value)
    click.echo(f"set {key} = {value}")


@main.command("about")
def about_cmd() -> None:
    """Show version + data-source attribution."""
    _print_about()


if __name__ == "__main__":
    main()
