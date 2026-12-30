"""Model semantics: timestamps, staleness, emptiness, negative prices."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from aioecosmart import Forecast, Identity, Schedule, Spot, Windows

NZST = timezone(timedelta(hours=12))


# ------------------------------------------------------------- timestamps


def test_z_timestamps_become_aware_utc(load_fixture: Callable[[str], Any]) -> None:
    spot = Spot.from_dict(load_fixture("spot"))
    assert spot.observed_at is not None
    assert spot.observed_at.tzinfo is not None
    assert spot.observed_at.utcoffset() == timedelta(0)
    assert spot.observed_at == datetime(2026, 8, 24, 12, 20, tzinfo=UTC)


def test_sub_second_precision_is_accepted(load_fixture: Callable[[str], Any]) -> None:
    """Recorded ``from``/``to`` on spot history carry nanoseconds."""
    identity = Identity.from_dict(load_fixture("me"))
    assert identity.created_at.microsecond == 765114


def test_a_non_utc_offset_is_converted(load_fixture: Callable[[str], Any]) -> None:
    """The API sends ``Z``; anything else valid is still read correctly."""
    body = dict(load_fixture("spot"))
    body["observedAt"] = "2026-08-25T00:20:00+12:00"
    spot = Spot.from_dict(body)
    assert spot.observed_at == datetime(2026, 8, 24, 12, 20, tzinfo=UTC)
    assert spot.observed_at == datetime(2026, 8, 25, 0, 20, tzinfo=NZST)
    # Equality alone proves nothing here -- aware datetimes compare across offsets, so
    # a client that skipped the conversion would still pass the two lines above. The
    # promise is that every datetime this library hands back is *in* UTC.
    assert spot.observed_at is not None
    assert spot.observed_at.utcoffset() == timedelta(0)
    assert spot.observed_at.hour == 12


def test_a_naive_timestamp_is_read_as_utc(load_fixture: Callable[[str], Any]) -> None:
    body = dict(load_fixture("spot"))
    body["observedAt"] = "2026-08-24T12:20:00"
    spot = Spot.from_dict(body)
    assert spot.observed_at == datetime(2026, 8, 24, 12, 20, tzinfo=UTC)


def test_a_null_timestamp_stays_none(load_fixture: Callable[[str], Any]) -> None:
    forecast = Forecast.from_dict(load_fixture("forecast_empty_synthesized"))
    assert forecast.published_at is None
    assert forecast.from_ is None
    assert forecast.to is None


# ------------------------------------------------------------------- spot


def test_a_stale_spot_is_a_valid_reading(load_fixture: Callable[[str], Any]) -> None:
    """Staleness is a flag on a 200, never an exception. The caller decides."""
    spot = Spot.from_dict(load_fixture("spot_stale_synthesized"))
    assert spot.is_stale is True
    assert spot.age_seconds == 1875
    assert spot.price_cents_per_kwh_incl_gst is not None


def test_a_spot_with_no_price_at_all(load_fixture: Callable[[str], Any]) -> None:
    spot = Spot.from_dict(load_fixture("spot_null_prices_synthesized"))
    assert spot.is_stale is True
    assert spot.price_dollars_per_mwh is None
    assert spot.price_cents_per_kwh is None
    assert spot.price_cents_per_kwh_incl_gst is None
    assert spot.observed_at is None
    assert spot.age_seconds is None
    assert spot.gst_rate_percent == 15.0


# --------------------------------------------------------------- forecast


def test_an_empty_forecast_is_a_valid_response(
    load_fixture: Callable[[str], Any],
) -> None:
    forecast = Forecast.from_dict(load_fixture("forecast_empty_synthesized"))
    assert forecast.points == []
    assert forecast.count == 0
    assert forecast.covered_hours == 0.0
    assert forecast.unavailable_reason is not None
    assert "no wits forecast" in forecast.unavailable_reason.lower()


def test_negative_prices_pass_through_untouched(
    load_fixture: Callable[[str], Any],
) -> None:
    """Overnight negatives are real. Nothing clamps them to zero."""
    forecast = Forecast.from_dict(load_fixture("forecast_negative_synthesized"))
    first = forecast.points[0]
    assert first.price_dollars_per_mwh < 0
    assert first.price_cents_per_kwh < 0
    assert first.price_cents_per_kwh_incl_gst < 0
    # A credit stays a credit once GST is added.
    assert first.price_cents_per_kwh_incl_gst < first.price_cents_per_kwh


def test_schedule_enum_reads_the_wits_letters(
    load_fixture: Callable[[str], Any],
) -> None:
    forecast = Forecast.from_dict(load_fixture("forecast"))
    schedules = {point.schedule for point in forecast.points}
    assert schedules <= {Schedule.SHORT, Schedule.LONG}
    assert Schedule.SHORT == "S"
    assert Schedule.LONG == "L"


# ---------------------------------------------------------------- windows


def test_empty_windows_are_a_valid_response(load_fixture: Callable[[str], Any]) -> None:
    windows = Windows.from_dict(load_fixture("windows_empty_synthesized"))
    assert windows.cheap == []
    assert windows.dear == []
    assert windows.unavailable_reason is not None
    assert windows.published_at is None


def test_network_tou_lists(load_fixture: Callable[[str], Any]) -> None:
    windows = Windows.from_dict(load_fixture("windows"))
    tou = windows.network_tou
    assert tou is not None
    assert isinstance(tou.peak, list)
    assert isinstance(tou.off_peak, list)
    assert isinstance(tou.shoulder, list)
    assert isinstance(tou.night, list)
    assert isinstance(tou.export_credit, list)


def test_windows_without_a_network_tou_block(load_fixture: Callable[[str], Any]) -> None:
    body = dict(load_fixture("windows"))
    body.pop("networkTou")
    assert Windows.from_dict(body).network_tou is None


# --------------------------------------------------------------- identity


def test_models_are_frozen(load_fixture: Callable[[str], Any]) -> None:
    spot = Spot.from_dict(load_fixture("spot"))
    try:
        spot.poc = "OTHER"  # type: ignore[misc]
    except AttributeError:
        return
    raise AssertionError("Spot should be immutable")


def test_a_key_minted_with_scopes_says_which(load_fixture: Callable[[str], Any]) -> None:
    identity = Identity.from_dict(load_fixture("me_all_scopes_synthesized"))

    assert identity.scopes == ["prices", "rates", "usage", "billing"]


@pytest.mark.parametrize("name", ["me", "me_prices_only_synthesized"])
def test_a_key_is_prices_only_when_the_server_names_no_other_scope(
    name: str, load_fixture: Callable[[str], Any]
) -> None:
    """Production does not send ``scopes`` yet; every key it has is a prices key."""
    assert Identity.from_dict(load_fixture(name)).scopes == ["prices"]
