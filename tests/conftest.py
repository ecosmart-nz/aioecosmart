"""Shared test fixtures.

A JSON file under ``tests/fixtures`` is a real response recorded from
``https://api.ecosmart.co.nz/rest/v1`` (redacted), one derived from a recording, or, for
the account reads, one made locally by the gateway's own code and not recorded from a
server; ``tests/fixtures/README.md`` says which is which.
"""

from __future__ import annotations

import json
import pathlib
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from aioresponses import aioresponses

FIXTURE_DIR = pathlib.Path(__file__).parent / "fixtures"

BASE = "https://api.ecosmart.co.nz/rest/v1"
POC = "BOB1101"
ICP = "0000123456AB123"

#: Budget headers a real authenticated response carries.
RATE_HEADERS = {"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "59"}


@pytest.fixture
def load_fixture() -> Callable[[str], Any]:
    """Read one recorded response body by name."""

    def _load(name: str) -> Any:
        return json.loads((FIXTURE_DIR / f"{name}.json").read_text(encoding="utf-8"))

    return _load


@pytest.fixture
def mock_api() -> Iterator[aioresponses]:
    """Intercept aiohttp requests."""
    with aioresponses() as mocked:
        yield mocked
