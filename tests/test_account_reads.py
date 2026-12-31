"""The account reads: what a key with the rates, usage and billing scopes can ask.

The bodies were made by the gateway's own API-key path over made-up upstream data, not
recorded from a server; see ``tests/fixtures/README.md``.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from aioresponses import aioresponses

from aioecosmart import (
    EcosmartClient,
    EcosmartError,
    PricesAhead,
    Spend,
    SpendDay,
    UsageResolution,
)

from .conftest import BASE, ICP, RATE_HEADERS

ICP_URL = f"{BASE}/icps/{ICP}"

Loader = Callable[[str], Any]


def _sent(mocked: aioresponses) -> list[tuple[str, str, dict[str, str]]]:
    """Every request made, as method, full URL with query, and the query parameters."""
    return [
        (method, str(url), dict(call.kwargs.get("params") or {}))
        for (method, url), calls in mocked.requests.items()
        for call in calls
    ]


async def _call(mocked: aioresponses, url: str, payload: Any, method: str, *args: Any) -> Any:
    mocked.get(url, payload=payload, headers=RATE_HEADERS)
    async with EcosmartClient("ecos_live_test") as client:
        return await getattr(client, method)(*args)


# ------------------------------------------------------------------ rate now


async def test_rate_now(mock_api: aioresponses, load_fixture: Loader) -> None:
    now = await _call(mock_api, f"{ICP_URL}/rate-now", load_fixture("rate_now"), "rate_now", ICP)

    assert [(m, u) for m, u, _ in _sent(mock_api)] == [("GET", f"{ICP_URL}/rate-now")]
    assert now.icp == ICP
    assert now.as_of == datetime(2026, 11, 9, 6, 40, tzinfo=UTC)
    assert now.trading_date == date(2026, 11, 9)
    assert (now.period, now.periods_in_day) == (40, 48)
    assert (now.network, now.network_name) == ("ORON", "Orion")
    assert (now.gxp, now.icp_poc) == ("ISL0661", "ISL0661")
    assert (now.price_category, now.price_category_known) == ("URES", True)
    assert now.status == "OK"
    assert now.loss_factor == 1.05
    assert now.gst_rate_percent == 15.0
    assert now.band_part_cents_ex_gst == 21.501
    assert now.unavailable_reason is None
    assert now.band is not None
    assert (now.band.bucket, now.band.label) == ("PEAK", "Peak")
    assert now.band.from_ == datetime(2026, 11, 9, 4, tzinfo=UTC)
    assert now.band.until == datetime(2026, 11, 9, 9, tzinfo=UTC)
    assert now.band.next is not None
    assert now.band.next.bucket == "OFF_PEAK"
    assert now.band.next.label == "Off-peak"
    assert now.band.next.from_ == datetime(2026, 11, 9, 9, tzinfo=UTC)
    assert now.per_kwh[0].code == "NET_VARIABLE"
    assert now.per_kwh[0].cents_ex_gst == 17.251
    assert now.per_kwh[0].moves_with_band is True
    assert now.per_day[0].dollars_ex_gst == 0.9
    assert now.schedule[0].network_cents_ex_gst == 0.829
    assert now.schedule[0].from_ == datetime(2026, 11, 8, 11, tzinfo=UTC)
    assert now.schedule[0].to == datetime(2026, 11, 8, 14, tzinfo=UTC)
    assert now.tomorrow is not None
    assert now.tomorrow.trading_date == date(2026, 11, 10)
    assert now.tomorrow.periods_in_day == 48
    assert now.tomorrow.schedule[0].network_cents_ex_gst is None
    assert now.bands[0].network_cents_ex_gst == 17.251
    assert now.bands[0].hours_text == "7\u201311 am and 5\u201310 pm, weekdays"
    assert now.spot is not None
    assert (now.spot.cents_ex_gst, now.spot.cents_inc_gst) == (12.348, 14.2)
    assert now.spot.observed_at == datetime(2026, 11, 9, 6, 38, tzinfo=UTC)
    assert (now.spot.age_seconds, now.spot.is_stale) == (120, False)
    assert now.components[0].code == "SPOT"
    assert now.components[0].moves_with_spot is True
    assert now.components[0].cents_inc_gst == 14.2
    assert now.all_in is not None
    assert now.all_in.cents_ex_gst == 34.47
    assert now.all_in.cents_inc_gst == 39.64
    assert now.all_in.gst_cents == 5.17
    assert now.sell is not None
    assert now.sell.cents_per_kwh == 12.35
    assert now.per_day_inc_gst[0].dollars_inc_gst == 1.04
    assert now.bands_inc_gst[0].cents_inc_gst == 19.84
    assert now.bands_inc_gst[0].hours_reason is None


async def test_rate_now_with_a_stale_spot_has_no_all_in_and_no_sell(
    mock_api: aioresponses, load_fixture: Loader
) -> None:
    now = await _call(
        mock_api, f"{ICP_URL}/rate-now", load_fixture("rate_now_stale_spot"), "rate_now", ICP
    )

    assert now.status == "OK"
    assert now.spot is not None
    assert now.spot.is_stale is True
    assert now.all_in is None
    assert now.sell is None


async def test_rate_now_without_a_per_kwh_network_charge_sells_but_has_no_all_in(
    mock_api: aioresponses, load_fixture: Loader
) -> None:
    now = await _call(
        mock_api,
        f"{ICP_URL}/rate-now",
        load_fixture("rate_now_no_network_kwh"),
        "rate_now",
        ICP,
    )

    assert now.status == "NO_NETWORK_KWH"
    assert now.all_in is None
    assert now.sell is not None
    assert now.sell.cents_per_kwh == 12.35
    assert now.band is None
    assert now.band_part_cents_ex_gst == 4.25
    assert now.tomorrow is None
    assert now.schedule == []


async def test_rate_now_passes_negative_prices_through_and_takes_new_values(
    mock_api: aioresponses, load_fixture: Loader
) -> None:
    body = load_fixture("rate_now")
    body["spot"]["centsExGst"] = -3.335
    body["sell"]["centsPerKwh"] = -3.34
    body["allIn"]["centsIncGst"] = -0.5
    body["status"] = "SOMETHING_NEW"
    body["aFieldAddedLater"] = {"nested": 1}
    body["spot"]["aFieldAddedLater"] = 1

    now = await _call(mock_api, f"{ICP_URL}/rate-now", body, "rate_now", ICP)

    assert now.status == "SOMETHING_NEW"
    assert now.spot is not None
    assert now.spot.cents_ex_gst == -3.335
    assert now.sell is not None
    assert now.sell.cents_per_kwh == -3.34
    assert now.all_in is not None
    assert now.all_in.cents_inc_gst == -0.5


async def test_a_body_without_a_required_field_is_an_ecosmart_error(
    mock_api: aioresponses, load_fixture: Loader
) -> None:
    body = load_fixture("rate_now")
    del body["status"]

    with pytest.raises(EcosmartError, match="rate-now"):
        await _call(mock_api, f"{ICP_URL}/rate-now", body, "rate_now", ICP)


# -------------------------------------------------------------- prices ahead


async def test_prices_ahead(mock_api: aioresponses, load_fixture: Loader) -> None:
    ahead = await _call(
        mock_api, f"{ICP_URL}/prices-ahead", load_fixture("prices_ahead"), "prices_ahead", ICP
    )

    assert [(m, u) for m, u, _ in _sent(mock_api)] == [("GET", f"{ICP_URL}/prices-ahead")]
    assert ahead.icp == ICP
    assert ahead.gxp == "ISL0661"
    assert ahead.as_of == datetime(2026, 11, 9, 6, 40, tzinfo=UTC)
    assert ahead.status == "OK"
    assert ahead.covered_to == datetime(2026, 11, 9, 8, tzinfo=UTC)
    assert ahead.unavailable_reason is None
    assert len(ahead.half_hours) == 3
    first, _, last = ahead.half_hours
    assert first.starts_at == datetime(2026, 11, 9, 6, 30, tzinfo=UTC)
    assert first.bucket == "PEAK"
    assert first.all_in is not None
    assert (first.all_in.cents_ex_gst, first.all_in.cents_inc_gst) == (34.47, 39.64)
    assert first.sell is not None
    assert first.sell.cents_per_kwh == 12.35
    assert last.sell is not None
    assert last.sell.cents_per_kwh == -1.24
    assert ahead.should_retry is False


async def test_prices_ahead_without_a_per_kwh_network_charge_has_sell_prices_only(
    mock_api: aioresponses, load_fixture: Loader
) -> None:
    ahead = await _call(
        mock_api,
        f"{ICP_URL}/prices-ahead",
        load_fixture("prices_ahead_no_network_kwh"),
        "prices_ahead",
        ICP,
    )

    assert ahead.status == "NO_NETWORK_KWH"
    assert [row.all_in for row in ahead.half_hours] == [None, None, None]
    assert [row.sell.cents_per_kwh for row in ahead.half_hours if row.sell] == [11.5, 9.25, 8.0]
    assert [row.bucket for row in ahead.half_hours] == [None, None, None]
    assert ahead.should_retry is False


async def test_prices_ahead_says_to_retry_when_only_the_first_row_lacks_a_price(
    mock_api: aioresponses, load_fixture: Loader
) -> None:
    ahead = await _call(
        mock_api,
        f"{ICP_URL}/prices-ahead",
        load_fixture("prices_ahead_first_row_unpriced"),
        "prices_ahead",
        ICP,
    )

    assert ahead.covered_to is None
    assert ahead.half_hours[0].sell is None
    assert ahead.half_hours[1].sell is not None
    assert ahead.should_retry is True
    assert len(_sent(mock_api)) == 1, "the library itself does not ask again"


@pytest.mark.parametrize("case", ["no forecast", "no rows", "covered", "first row priced"])
def test_prices_ahead_does_not_say_to_retry_otherwise(case: str, load_fixture: Loader) -> None:
    body = load_fixture("prices_ahead_first_row_unpriced")
    if case == "no forecast":
        for row in body["halfHours"]:
            row["sell"] = row["allIn"] = None
    elif case == "no rows":
        body["halfHours"] = []
    elif case == "covered":
        body["coveredTo"] = "2026-11-09T07:00:00Z"
    else:
        body["halfHours"][0]["sell"] = {"centsPerKwh": 0.0}

    assert PricesAhead.from_dict(body).should_retry is False


# --------------------------------------------------------------------- spend


async def test_spend(mock_api: aioresponses, load_fixture: Loader) -> None:
    url = f"{ICP_URL}/spend?from=2026-12-01&to=2026-12-03"
    spend = await _call(
        mock_api,
        url,
        load_fixture("spend"),
        "spend",
        ICP,
        date(2026, 12, 1),
        date(2026, 12, 3),
    )

    assert [(m, p) for m, _, p in _sent(mock_api)] == [
        ("GET", {"from": "2026-12-01", "to": "2026-12-03"})
    ]
    assert spend.icp == ICP
    assert (spend.from_, spend.to) == (date(2026, 12, 1), date(2026, 12, 3))
    assert spend.gst_rate_percent == 15.0

    billed, rated, unrated = spend.days
    assert billed.day == date(2026, 12, 1)
    assert billed.status == "BILLED"
    assert billed.invoice_number == "INV-0042"
    assert billed.estimated is False
    assert (billed.import_kwh, billed.export_kwh) == (12.5, 2.5)
    assert billed.ex_gst is not None
    assert billed.ex_gst.energy == 10.0
    assert billed.ex_gst.export == -1.0
    assert billed.ex_gst.network == 3.0
    assert billed.ex_gst.levies == 0.2
    assert billed.ex_gst.metering == 0.5
    assert billed.ex_gst.fee == 1.0
    assert billed.ex_gst.other == 0.0
    assert billed.ex_gst.total == 13.7
    assert billed.inc_gst is not None
    assert billed.inc_gst.total == 15.76
    assert billed.billing_status == "INVOICED"
    assert billed.unrated_reason is None
    assert billed.provisional is False
    assert billed.is_unrated is False
    line = billed.lines[1]
    assert (line.entry_type, line.kind, line.bucket) == ("USAGE", "NETWORK", "network")
    assert (line.charge_code, line.component_code) == ("V05S-CTRL", "DEMAND")
    assert line.description == "V05S-CTRL"
    assert line.display_name == "Network controlled (V05S-CTRL)"
    assert (line.quantity, line.unit, line.rate) == (1.0, "kW", 3.0)
    assert line.rate_source == "CARD"
    assert line.flow_direction is None
    assert (line.ex_gst, line.gst, line.inc_gst) == (3.0, 0.45, 3.45)
    assert line.estimated is False
    assert (line.month_figure, line.month_days) == (30.0, 30)

    assert rated.billing_status == "RATED"
    assert rated.invoice_number is None
    assert rated.provisional is True
    assert rated.export_kwh == 0.0

    assert unrated.is_unrated is True
    assert unrated.import_kwh is None
    assert unrated.export_kwh is None
    assert unrated.ex_gst is None
    assert unrated.inc_gst is None

    fee, credit = spend.account_charges
    assert fee.date_ == date(2026, 12, 1)
    assert (fee.account_number, fee.charge_code, fee.kind) == ("10001", "RECONNECT", "FEE")
    assert fee.description == "Remote reconnection"
    assert (fee.ex_gst, fee.gst, fee.inc_gst) == (25.0, 3.75, 28.75)
    assert (fee.status, fee.invoice_number) == ("BILLED", "INV-0042")
    assert credit.inc_gst == -11.5
    assert credit.account_number is None

    demand = spend.demand
    assert demand is not None
    assert (demand.month, demand.unit) == ("2026-12", "kVA")
    assert demand.data_through == date(2026, 12, 1)
    assert demand.complete is False
    assert demand.missing_days == []
    assert demand.provisional is True
    assert (demand.capacity, demand.headroom) == (15.0, 5.6)
    assert demand.peak_anytime is not None
    assert demand.peak_anytime.value == 9.4
    assert demand.peak_anytime.day == date(2026, 12, 1)
    assert demand.peak_anytime.start == "18:30"
    charge = demand.charges[0]
    assert (charge.charge_code, charge.name) == ("DEMAND_PEAK", "Peak-time demand")
    assert charge.measured == "highest half hour in peak times"
    assert (charge.quantity, charge.rate, charge.rate_basis) == (9.4, 1.2, "PER_MONTH")
    assert (charge.days_held, charge.days_in_month) == (1, 31)
    assert (charge.month_ex_gst, charge.month_inc_gst) == (11.28, 12.97)
    assert charge.per_unit_over_month_ex_gst is None
    assert charge.per_unit_over_month_inc_gst is None
    assert charge.set_by[0].value == 9.4

    totals = spend.totals
    assert totals is not None
    assert (totals.days, totals.estimated_days, totals.billed_days, totals.unrated_days) == (
        3,
        2,
        1,
        1,
    )
    assert (totals.import_kwh, totals.export_kwh) == (22.75, 2.5)
    assert totals.ex_gst is not None
    assert totals.ex_gst.export == -1.0
    assert totals.inc_gst is not None
    assert totals.inc_gst.total == 30.37


@pytest.mark.parametrize(
    ("args", "query"),
    [
        ((), {}),
        ((date(2026, 12, 1),), {"from": "2026-12-01"}),
        ((None, date(2026, 12, 3)), {"to": "2026-12-03"}),
    ],
)
async def test_spend_sends_only_the_dates_given(
    mock_api: aioresponses,
    load_fixture: Loader,
    args: tuple[date | None, ...],
    query: dict[str, str],
) -> None:
    suffix = "".join(f"?{k}={v}" for k, v in query.items())
    await _call(mock_api, f"{ICP_URL}/spend{suffix}", load_fixture("spend"), "spend", ICP, *args)

    [(_, url, params)] = _sent(mock_api)
    assert params == query
    assert url == f"{ICP_URL}/spend{suffix}"
    assert "account" not in url


@pytest.mark.parametrize("billing_status", ["RATED", "SOMETHING_NEW", None])
def test_a_day_that_is_really_zero_stays_zero(
    billing_status: str | None, load_fixture: Loader
) -> None:
    wire = load_fixture("spend")["days"][2]
    if billing_status is None:
        del wire["billingStatus"]
    else:
        wire["billingStatus"] = billing_status

    day = SpendDay.from_dict(wire)

    assert day.is_unrated is False
    assert (day.import_kwh, day.export_kwh) == (0.0, 0.0)
    assert day.ex_gst is not None
    assert day.ex_gst.total == 0.0
    assert day.inc_gst is not None
    assert day.inc_gst.total == 0.0


def test_reading_an_unrated_day_leaves_the_callers_body_alone(load_fixture: Loader) -> None:
    body = load_fixture("spend")
    before = copy.deepcopy(body)

    spend = Spend.from_dict(body)

    assert spend.days[2].inc_gst is None
    assert body == before


def test_totals_of_only_unrated_days_are_unknown_not_zero(load_fixture: Loader) -> None:
    """The first of the month: one day, not priced yet. $0.00 so far would be false."""
    body = load_fixture("spend")
    zero = dict.fromkeys(body["totals"]["incGst"], 0)
    figures = {"importKwh": 0, "exportKwh": 0, "exGst": zero, "incGst": zero}
    body["totals"] = {**body["totals"], **figures, "days": 1, "unratedDays": 1}
    totals = Spend.from_dict(body).totals
    assert totals is not None
    assert (totals.days, totals.unrated_days) == (1, 1)
    assert (totals.import_kwh, totals.export_kwh) == (None, None)
    assert (totals.ex_gst, totals.inc_gst) == (None, None)
    assert body["totals"]["importKwh"] == 0

    # No days at all, or one priced day among them: the server's 0 is a real 0.
    for days, unrated in ((0, 0), (2, 1)):
        body["totals"] = {**body["totals"], "days": days, "unratedDays": unrated}
        kept = Spend.from_dict(body).totals
        assert kept is not None
        assert kept.import_kwh == 0
        assert kept.inc_gst is not None


def test_totals_with_a_figure_the_server_could_not_give_are_none(load_fixture: Loader) -> None:
    body = load_fixture("spend")
    body["totals"] = {**body["totals"], "importKwh": None, "incGst": None, "unratedDays": None}

    totals = Spend.from_dict(body).totals

    assert totals is not None
    assert totals.import_kwh is None
    assert totals.inc_gst is None
    assert totals.unrated_days is None


# --------------------------------------------------------------------- usage


async def test_usage_by_day_is_the_default(mock_api: aioresponses, load_fixture: Loader) -> None:
    url = f"{ICP_URL}/usage?from=2026-12-01&resolution=day&to=2026-12-02"
    usage = await _call(
        mock_api,
        url,
        load_fixture("usage_day"),
        "usage",
        ICP,
        date(2026, 12, 1),
        date(2026, 12, 2),
    )

    assert [p for _, _, p in _sent(mock_api)] == [
        {"from": "2026-12-01", "to": "2026-12-02", "resolution": "day"}
    ]
    assert usage.icp == ICP
    assert usage.resolution == "day"
    assert (usage.from_, usage.to) == (date(2026, 12, 1), date(2026, 12, 2))
    assert usage.periods == []
    second = usage.days[1]
    assert second.day == date(2026, 12, 2)
    assert (second.import_kwh, second.export_kwh) == (10.25, 0.0)
    assert (second.estimated, second.quality) == (True, "ESTIMATE")
    channel = usage.channels[0]
    assert (channel.meter_serial, channel.channel) == ("EM0000000", 1)
    assert (channel.register_content_code, channel.flow_direction) == ("UN", "X")
    assert channel.periods == []
    assert channel.days[0].day == date(2026, 12, 1)
    assert channel.days[0].kwh == 12.5
    assert (channel.days[0].estimated, channel.days[0].quality) == (False, "ACTUAL")


async def test_usage_by_half_hour(mock_api: aioresponses, load_fixture: Loader) -> None:
    url = f"{ICP_URL}/usage?from=2026-12-01&resolution=hh&to=2026-12-01"
    usage = await _call(
        mock_api,
        url,
        load_fixture("usage_hh"),
        "usage",
        ICP,
        date(2026, 12, 1),
        date(2026, 12, 1),
        UsageResolution.HALF_HOUR,
    )

    assert [p["resolution"] for _, _, p in _sent(mock_api)] == ["hh"]
    assert usage.days == []
    second = usage.periods[1]
    assert (second.day, second.trading_period) == (date(2026, 12, 1), 2)
    assert (second.import_kwh, second.export_kwh) == (0.0, 0.25)
    assert (second.estimated, second.quality) == (True, "ESTIMATE")
    bare = usage.channels[1]
    assert (bare.channel, bare.register_content_code, bare.flow_direction) == (2, None, None)
    assert bare.periods[0].trading_period == 2
    assert bare.periods[0].kwh == 0.25
    assert bare.days == []


async def test_usage_takes_a_negative_figure_a_new_quality_and_no_channels(
    mock_api: aioresponses, load_fixture: Loader
) -> None:
    body = load_fixture("usage_day")
    del body["channels"]
    body["days"][0] = {**body["days"][0], "importKwh": -0.5, "quality": "NEW", "extra": 1}

    url = f"{ICP_URL}/usage?from=2026-12-01&resolution=day&to=2026-12-02"
    usage = await _call(mock_api, url, body, "usage", ICP, date(2026, 12, 1), date(2026, 12, 2))

    assert (usage.days[0].import_kwh, usage.days[0].quality) == (-0.5, "NEW")
    assert usage.channels == []


# ------------------------------------------------- balance, invoices, network


async def test_balance(mock_api: aioresponses, load_fixture: Loader) -> None:
    balance = await _call(mock_api, f"{BASE}/balance", load_fixture("balance"), "balance")

    assert _sent(mock_api) == [("GET", f"{BASE}/balance", {})]
    assert balance.as_at == date(2026, 12, 11)
    assert balance.amount == -42.1, "negative is credit"
    second = balance.accounts[1]
    assert second.account_id == "33333333-3333-3333-3333-333333333333"
    assert second.account_number == "10002"
    assert second.amount == -12.1
    assert second.as_at == date(2026, 12, 11)


async def test_invoices(mock_api: aioresponses, load_fixture: Loader) -> None:
    invoices = await _call(mock_api, f"{BASE}/invoices", load_fixture("invoices"), "invoices")

    assert _sent(mock_api) == [("GET", f"{BASE}/invoices", {})]
    per_icp, combined = invoices.invoices
    assert per_icp.invoice_number == "INV-0042"
    assert per_icp.account_number == "10001"
    assert per_icp.issue_date == date(2026, 12, 1)
    assert per_icp.period_start == date(2026, 11, 1)
    assert per_icp.period_end == date(2026, 11, 30)
    assert per_icp.due_date == date(2026, 12, 20)
    assert (per_icp.charges_ex_gst, per_icp.gst, per_icp.charges_inc_gst) == (120.0, 18.0, 138.0)
    assert per_icp.icp == ICP
    assert combined.icp is None


async def test_invoices_takes_a_credit(mock_api: aioresponses, load_fixture: Loader) -> None:
    body = load_fixture("invoices")
    body["invoices"][0]["chargesIncGst"] = -11.5

    invoices = await _call(mock_api, f"{BASE}/invoices", body, "invoices")

    assert invoices.invoices[0].charges_inc_gst == -11.5


async def test_network(mock_api: aioresponses, load_fixture: Loader) -> None:
    network = await _call(
        mock_api, f"{BASE}/networks/POCO", load_fixture("network"), "network", "POCO"
    )

    assert _sent(mock_api) == [("GET", f"{BASE}/networks/POCO", {})]
    assert (network.code, network.name) == ("POCO", "Powerco")
    assert network.outages_contact.phone == "0800 27 27 27"
    assert network.outages_contact.email is None
    assert network.outages_contact.website == "https://outages.powerco.co.nz/"


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("rate_now", f"{BASE}/icps/a%2Fb%3Fc/rate-now"),
        ("prices_ahead", f"{BASE}/icps/a%2Fb%3Fc/prices-ahead"),
        ("spend", f"{BASE}/icps/a%2Fb%3Fc/spend"),
        ("usage", f"{BASE}/icps/a%2Fb%3Fc/usage"),
        ("network", f"{BASE}/networks/a%2Fb%3Fc"),
    ],
)
async def test_path_segments_are_quoted(method: str, url: str) -> None:
    """A segment can never add a path part or a query, so never an ``account``."""
    seen: list[str] = []

    class Spy(EcosmartClient):
        async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
            seen.append(f"{BASE}{path}")
            raise EcosmartError("stop")

    args: tuple[Any, ...] = ("a/b?c",)
    if method == "usage":
        args += (date(2026, 12, 1), date(2026, 12, 2))
    async with Spy("ecos_live_test") as client:
        with pytest.raises(EcosmartError, match="stop"):
            await getattr(client, method)(*args)

    assert seen == [url]
