"""Happy paths, transport behaviour and session ownership."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import aiohttp
import pytest
from aioresponses import aioresponses

from aioecosmart import (
    BASE_URL,
    EcosmartClient,
    EcosmartConnectionError,
    EcosmartError,
    PriceType,
    RateLimit,
    Schedule,
    __version__,
)

from .conftest import BASE, ICP, POC, RATE_HEADERS


async def test_me_returns_identity(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(f"{BASE}/me", payload=load_fixture("me"), headers=RATE_HEADERS)
    async with EcosmartClient("ecos_live_test") as client:
        me = await client.me()

    assert me.account_ref == "ACC-000000"
    assert me.rate_limit_per_minute == 60
    assert me.gst_rate_percent == 15.0
    assert len(me.allowed_icps) == 1
    assert me.allowed_icps[0].poc == POC
    assert me.allowed_icps[0].price_category_code == "RSUC"
    assert me.created_at == datetime(2026, 8, 17, 7, 10, 41, 765114, tzinfo=UTC)
    assert me.last_used_at is not None


async def test_me_with_no_icps_is_a_valid_identity(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    """A key minted before switch-in completes carries no ICPs. Not an error."""
    mock_api.get(f"{BASE}/me", payload=load_fixture("me_no_icps"), headers=RATE_HEADERS)
    async with EcosmartClient("ecos_live_test") as client:
        me = await client.me()

    assert me.allowed_icps == []


async def test_spot(mock_api: aioresponses, load_fixture: Callable[[str], Any]) -> None:
    mock_api.get(f"{BASE}/gxps/{POC}/spot", payload=load_fixture("spot"), headers=RATE_HEADERS)
    async with EcosmartClient("ecos_live_test") as client:
        spot = await client.spot(POC)

    assert spot.poc == POC
    assert spot.is_stale is False
    assert spot.price_dollars_per_mwh == 2.0
    assert spot.price_cents_per_kwh == 0.2
    assert spot.price_cents_per_kwh_incl_gst == 0.23
    assert spot.observed_at == datetime(2026, 8, 24, 12, 20, tzinfo=UTC)
    assert spot.age_seconds == 453


async def test_spot_history(mock_api: aioresponses, load_fixture: Callable[[str], Any]) -> None:
    mock_api.get(
        f"{BASE}/gxps/{POC}/spot/history?hours=6",
        payload=load_fixture("spot_history"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        history = await client.spot_history(POC, hours=6)

    assert history.hours == 6
    assert history.count == len(history.points) == 68
    assert history.from_ < history.to
    assert history.points[0].observed_at == datetime(2026, 8, 24, 6, 30, tzinfo=UTC)
    assert history.points[0].price_dollars_per_mwh == 115.55


async def test_forecast(mock_api: aioresponses, load_fixture: Callable[[str], Any]) -> None:
    mock_api.get(
        f"{BASE}/gxps/{POC}/forecast?hours=48",
        payload=load_fixture("forecast"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        forecast = await client.forecast(POC)

    assert forecast.horizon_hours == 48
    # The point of the model docstring: what you asked for is not what you got.
    assert forecast.covered_hours == 34.0
    assert forecast.count == len(forecast.points) == 68
    assert forecast.unavailable_reason is None
    first = forecast.points[0]
    assert first.schedule is Schedule.SHORT
    assert first.starts_at == datetime(2026, 8, 24, 12, 0, tzinfo=UTC)
    assert first.trading_date == date(2026, 8, 25)
    assert first.trading_period == 1


async def test_final_prices(mock_api: aioresponses, load_fixture: Callable[[str], Any]) -> None:
    mock_api.get(
        f"{BASE}/gxps/{POC}/final-prices?from=2026-08-20&to=2026-08-22",
        payload=load_fixture("final_prices"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        prices = await client.final_prices(POC, date(2026, 8, 20), date(2026, 8, 22))

    assert prices.day_count == 3
    assert prices.count == len(prices.points) == 144
    assert prices.source == "EMI FinalEnergyPrices"
    assert prices.from_ == date(2026, 8, 20)
    assert prices.to == date(2026, 8, 22)
    assert prices.points[0].price_type is PriceType.FINAL
    assert prices.points[0].computed is False


async def test_icp(mock_api: aioresponses, load_fixture: Callable[[str], Any]) -> None:
    mock_api.get(f"{BASE}/icps/{ICP}", payload=load_fixture("icp"), headers=RATE_HEADERS)
    async with EcosmartClient("ecos_live_test") as client:
        icp = await client.icp(ICP)

    assert icp.icp == ICP
    assert icp.poc == POC
    assert icp.network == "COUP"
    assert icp.price_category_code == "RSUC"


async def test_windows(mock_api: aioresponses, load_fixture: Callable[[str], Any]) -> None:
    mock_api.get(
        f"{BASE}/windows?icp={ICP}&n=6",
        payload=load_fixture("windows"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        windows = await client.windows(ICP)

    assert windows.icp == ICP
    assert windows.trading_date == date(2026, 8, 26)
    assert windows.indicative is True
    assert len(windows.cheap) == 6
    assert len(windows.dear) == 6
    # Cheap is ranked cheapest first, dear dearest first.
    assert windows.cheap[0].price_dollars_per_mwh < windows.cheap[-1].price_dollars_per_mwh
    assert windows.dear[0].price_dollars_per_mwh > windows.dear[-1].price_dollars_per_mwh
    assert windows.network_tou is not None
    assert windows.network_tou.network == "COUP"


async def test_windows_honours_n(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(
        f"{BASE}/windows?icp={ICP}&n=3",
        payload=load_fixture("windows"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        await client.windows(ICP, n=3)


# ------------------------------------------------------------------- clamping


async def test_server_clamps_hours_and_echoes_the_clamped_value(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    """Ask for 999 hours; the server answers 168 and covers 34. Both are recorded."""
    mock_api.get(
        f"{BASE}/gxps/{POC}/forecast?hours=999",
        payload=load_fixture("forecast_clamped"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        forecast = await client.forecast(POC, hours=999)

    assert forecast.horizon_hours == 168
    assert forecast.covered_hours == 34.0


# --------------------------------------------------------------- rate budget


async def test_rate_limit_captured_from_headers(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(f"{BASE}/me", payload=load_fixture("me"), headers=RATE_HEADERS)
    async with EcosmartClient("ecos_live_test") as client:
        assert client.rate_limit is None
        await client.me()
        assert client.rate_limit == RateLimit(limit=60, remaining=59)


async def test_rate_limit_left_alone_when_headers_absent(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    """A 401 is rejected before the limiter runs, so it reports no budget."""
    mock_api.get(f"{BASE}/me", payload=load_fixture("me"), headers=RATE_HEADERS)
    mock_api.get(f"{BASE}/gxps/{POC}/spot", payload=load_fixture("spot"))
    async with EcosmartClient("ecos_live_test") as client:
        await client.me()
        await client.spot(POC)
        assert client.rate_limit == RateLimit(limit=60, remaining=59)


async def test_rate_limit_tolerates_a_non_numeric_header(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(
        f"{BASE}/me",
        payload=load_fixture("me"),
        headers={"X-RateLimit-Limit": "lots", "X-RateLimit-Remaining": "60"},
    )
    async with EcosmartClient("ecos_live_test") as client:
        await client.me()
        assert client.rate_limit == RateLimit(limit=None, remaining=60)


# ------------------------------------------------------------------ requests


async def test_sends_bearer_key_and_user_agent(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(f"{BASE}/me", payload=load_fixture("me"), headers=RATE_HEADERS)
    async with EcosmartClient("ecos_live_secret") as client:
        await client.me()

    (_key, calls), *_ = mock_api.requests.items()
    sent = calls[0].kwargs["headers"]
    assert sent["Authorization"] == "Bearer ecos_live_secret"
    assert sent["User-Agent"] == f"aioecosmart/{__version__}"
    assert sent["Accept"] == "application/json"


async def test_base_url_is_overridable(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    """A trailing slash must not produce a doubled one."""
    mock_api.get("https://staging.example/v1/me", payload=load_fixture("me"))
    async with EcosmartClient("ecos_live_test", base_url="https://staging.example/v1/") as client:
        await client.me()


async def test_default_base_url_is_production() -> None:
    assert BASE_URL == BASE


# ------------------------------------------------------------ session owning


async def test_injected_session_is_not_closed(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(f"{BASE}/me", payload=load_fixture("me"))
    async with aiohttp.ClientSession() as session:
        client = EcosmartClient("ecos_live_test", session)
        await client.me()
        await client.close()
        assert session.closed is False


async def test_owned_session_is_closed(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(f"{BASE}/me", payload=load_fixture("me"))
    client = EcosmartClient("ecos_live_test")
    await client.me()
    session = client._session
    assert session is not None
    await client.close()
    assert session.closed is True
    # Closing twice is harmless.
    await client.close()


async def test_close_without_a_session_is_harmless() -> None:
    await EcosmartClient("ecos_live_test").close()


# --------------------------------------------------------------- transport


async def test_timeout_becomes_a_connection_error(mock_api: aioresponses) -> None:
    mock_api.get(f"{BASE}/me", exception=TimeoutError())
    async with EcosmartClient("ecos_live_test", request_timeout=0.01) as client:
        with pytest.raises(EcosmartConnectionError, match="Timed out"):
            await client.me()


async def test_network_failure_becomes_a_connection_error(mock_api: aioresponses) -> None:
    mock_api.get(f"{BASE}/me", exception=aiohttp.ClientConnectionError("no route"))
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartConnectionError, match="no route"):
            await client.me()


async def test_non_json_body_becomes_a_connection_error(mock_api: aioresponses) -> None:
    """A proxy error page is a transport problem, not an API error."""
    mock_api.get(
        f"{BASE}/me", status=502, body="<html>Bad Gateway</html>", content_type="text/html"
    )
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartConnectionError, match="non-JSON"):
            await client.me()


async def test_unreadable_payload_is_reported_as_a_contract_problem(
    mock_api: aioresponses,
) -> None:
    mock_api.get(f"{BASE}/me", payload={"label": "only this"})
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartError, match="Could not read the /me response"):
            await client.me()
