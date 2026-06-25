"""problem+json error routing for the NWS client."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from weather import errors
from weather.nws import client as nws_client


pytestmark = pytest.mark.usefixtures("configured")

FIXTURES = Path(__file__).parent / "fixtures"


def _problem(name: str, status: int) -> httpx.Response:
    return httpx.Response(
        status,
        content=(FIXTURES / name).read_text(),
        headers={"content-type": "application/problem+json"},
    )


@respx.mock
def test_invalid_point_raises_typed_error():
    url = "https://api.weather.gov/points/25.7617,-80.1918"
    respx.get(url).mock(return_value=_problem("problem_invalid_point.json", 404))
    with pytest.raises(errors.InvalidPointError):
        nws_client.get_json(url, default_ttl=60)


@respx.mock
def test_parameter_error_raises_typed_error():
    url = "https://api.weather.gov/points/9999,9999"
    respx.get(url).mock(return_value=_problem("problem_parameter_error.json", 400))
    with pytest.raises(errors.ParameterError):
        nws_client.get_json(url, default_ttl=60)
