"""Routing behavior of the `_DefaultGroup` used by the CLI.

`weather --current` (an option-first invocation) must reroute to the `show`
subcommand. The earlier `resolve_command`-based fallback could not do this:
click rejects an unknown group option during arg *parsing*, before command
resolution, so the reroute must happen in `parse_args`. These tests pin that
behavior plus the cases that must NOT reroute (group options, real
subcommands).
"""

from __future__ import annotations

import click
from click.testing import CliRunner

from weather.cli import _DefaultGroup


def _build_group():
    @click.group(cls=_DefaultGroup, default_cmd="show", invoke_without_command=True)
    @click.version_option("9.9.9", prog_name="weather")
    def grp():
        pass

    @grp.command("show")
    @click.argument("location", required=False)
    @click.option("--current", is_flag=True)
    def show(location, current):
        click.echo(f"show loc={location} current={current}")

    @grp.group("config")
    def config_grp():
        pass

    @config_grp.command("get")
    @click.argument("key")
    def config_get(key):
        click.echo(f"config-get {key}")

    return grp


def test_option_first_reroutes_to_default():
    result = CliRunner().invoke(_build_group(), ["--current"])
    assert result.exit_code == 0, result.output
    assert "show loc=None current=True" in result.output


def test_positional_reroutes_to_default():
    result = CliRunner().invoke(_build_group(), ["97330"])
    assert result.exit_code == 0, result.output
    assert "show loc=97330 current=False" in result.output


def test_explicit_subcommand_not_rerouted():
    result = CliRunner().invoke(_build_group(), ["config", "get", "home"])
    assert result.exit_code == 0, result.output
    assert "config-get home" in result.output


def test_group_help_not_rerouted():
    result = CliRunner().invoke(_build_group(), ["--help"])
    assert result.exit_code == 0
    assert "Commands:" in result.output  # group help, not `show` help


def test_group_version_not_rerouted():
    result = CliRunner().invoke(_build_group(), ["--version"])
    assert result.exit_code == 0
    assert "9.9.9" in result.output


def test_unknown_option_routed_to_show_errors_there():
    result = CliRunner().invoke(_build_group(), ["--bogus"])
    assert result.exit_code != 0
    assert "No such option" in result.output
