"""Every key in every success fixture is a field of the model that reads it.

A model ignores a key it does not know, so a forgotten contract field would otherwise
be silent.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from types import UnionType
from typing import Any, Union, get_args, get_origin, get_type_hints

import pytest

from aioecosmart import (
    Balance,
    FinalPrices,
    Forecast,
    Icp,
    Identity,
    Invoices,
    Network,
    PricesAhead,
    RateNow,
    Spend,
    Spot,
    SpotHistory,
    Usage,
    Windows,
)

FIXTURES: list[tuple[str, type]] = [
    ("me", Identity),
    ("me_no_icps", Identity),
    ("me_all_scopes_synthesized", Identity),
    ("me_prices_only_synthesized", Identity),
    ("spot", Spot),
    ("spot_history", SpotHistory),
    ("forecast", Forecast),
    ("final_prices", FinalPrices),
    ("icp", Icp),
    ("windows", Windows),
    ("rate_now", RateNow),
    ("rate_now_stale_spot", RateNow),
    ("rate_now_no_network_kwh", RateNow),
    ("prices_ahead", PricesAhead),
    ("prices_ahead_no_network_kwh", PricesAhead),
    ("prices_ahead_first_row_unpriced", PricesAhead),
    ("spend", Spend),
    ("usage_day", Usage),
    ("usage_hh", Usage),
    ("balance", Balance),
    ("invoices", Invoices),
    ("network", Network),
]


def _unknown(value: Any, hint: Any, where: str) -> list[str]:
    """The JSON keys under ``value`` that the model type ``hint`` does not declare."""
    if get_origin(hint) in (Union, UnionType):
        hint = next(arg for arg in get_args(hint) if arg is not type(None))
    if value is None:
        return []
    if get_origin(hint) is list:
        return [key for item in value for key in _unknown(item, get_args(hint)[0], f"{where}[]")]
    if not dataclasses.is_dataclass(hint):
        return [] if not isinstance(value, dict) else [f"{where} is an object, not modelled"]
    hints = get_type_hints(hint)
    declared = {f.metadata.get("alias", f.name): f.name for f in dataclasses.fields(hint)}
    missing = []
    for key, child in value.items():
        if key not in declared:
            missing.append(f"{where}.{key}")
        else:
            missing += _unknown(child, hints[declared[key]], f"{where}.{key}")
    return missing


@pytest.mark.parametrize(("name", "model"), FIXTURES, ids=[name for name, _ in FIXTURES])
def test_every_fixture_key_is_modelled(
    name: str, model: type, load_fixture: Callable[[str], Any]
) -> None:
    body = load_fixture(name)

    assert _unknown(body, model, name) == []
    model.from_dict(body)  # type: ignore[attr-defined]
