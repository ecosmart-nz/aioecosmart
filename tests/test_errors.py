"""Every documented API error maps to its own exception.

The price-route bodies here are real: each was recorded by asking production for the
failure. The scope and unlisted-ICP bodies were made locally (see the fixtures README).
The 429 is derived -- deliberately exhausting a live key's budget is not a
reasonable thing to do to a production service, so its body is built from the shape
``ApiKeyAuthFilter.writeError`` produces.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from aioresponses import aioresponses

from aioecosmart import (
    EcosmartAuthError,
    EcosmartClient,
    EcosmartError,
    EcosmartIcpNotInScopeError,
    EcosmartInvalidRangeError,
    EcosmartMissingScopeError,
    EcosmartNotFoundError,
    EcosmartRateLimitError,
    EcosmartUnknownPocError,
)

from .conftest import BASE, ICP, POC, RATE_HEADERS


async def test_401_unauthorized(mock_api: aioresponses, load_fixture: Callable[[str], Any]) -> None:
    mock_api.get(f"{BASE}/me", status=401, payload=load_fixture("error_401_unauthorized"))
    async with EcosmartClient("ecos_live_invalid") as client:
        with pytest.raises(EcosmartAuthError) as caught:
            await client.me()

    assert caught.value.status == 401
    assert caught.value.code == "UNAUTHORIZED"
    assert "valid key" in caught.value.message


async def test_403_icp_not_in_scope(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(
        f"{BASE}/icps/0000000000AB123",
        status=403,
        payload=load_fixture("error_403_icp_not_in_scope"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartIcpNotInScopeError) as caught:
            await client.icp("0000000000AB123")

    assert caught.value.status == 403
    assert caught.value.code == "ICP_NOT_IN_SCOPE"


async def test_404_unknown_poc_has_no_message(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    """Recorded divergence: this body carries ``code`` and no ``message``.

    ``openapi.yaml`` declares both required on the Error schema. Production sends only
    the code, so ``message`` is optional here and the exception falls back to a
    generic sentence.
    """
    body = load_fixture("error_404_unknown_poc")
    assert "message" not in body
    mock_api.get(f"{BASE}/gxps/XXX9999/spot", status=404, payload=body, headers=RATE_HEADERS)
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartUnknownPocError) as caught:
            await client.spot("XXX9999")

    assert caught.value.status == 404
    assert caught.value.code == "UNKNOWN_POC"
    assert caught.value.message == "HTTP 404 from the Ecosmart API"


async def test_400_invalid_range(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(
        f"{BASE}/gxps/{POC}/final-prices?from=2026-08-22&to=2026-08-20",
        status=400,
        payload=load_fixture("error_400_invalid_range"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartInvalidRangeError) as caught:
            await client.final_prices(POC, date(2026, 8, 22), date(2026, 8, 20))

    assert caught.value.status == 400
    assert caught.value.code == "INVALID_RANGE"
    assert "must not be after" in caught.value.message


async def test_429_with_retry_after(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(
        f"{BASE}/windows?icp={ICP}&n=6",
        status=429,
        payload=load_fixture("error_429_rate_limited_synthesized"),
        headers={**RATE_HEADERS, "X-RateLimit-Remaining": "0", "Retry-After": "4"},
    )
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartRateLimitError) as caught:
            await client.windows(ICP)

    assert caught.value.status == 429
    assert caught.value.code == "RATE_LIMITED"
    assert caught.value.retry_after == 4
    # The budget headers still arrive on a 429.
    assert client.rate_limit is not None
    assert client.rate_limit.remaining == 0


async def test_429_without_retry_after(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    """No header, or an HTTP-date instead of seconds: back off on your own schedule."""
    mock_api.get(
        f"{BASE}/gxps/{POC}/spot",
        status=429,
        payload=load_fixture("error_429_rate_limited_synthesized"),
    )
    mock_api.get(
        f"{BASE}/gxps/{POC}/spot",
        status=429,
        payload=load_fixture("error_429_rate_limited_synthesized"),
        headers={"Retry-After": "Wed, 26 Aug 2026 01:00:00 GMT"},
    )
    async with EcosmartClient("ecos_live_test") as client:
        for _ in range(2):
            with pytest.raises(EcosmartRateLimitError) as caught:
                await client.spot(POC)
            assert caught.value.retry_after is None


async def test_unknown_status_falls_back_to_the_body_code(mock_api: aioresponses) -> None:
    """An edge proxy can reshape the status; the body's code still identifies it."""
    mock_api.get(
        f"{BASE}/me", status=503, payload={"code": "RATE_LIMITED", "message": "Slow down."}
    )
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartRateLimitError) as caught:
            await client.me()

    assert caught.value.status == 503
    assert caught.value.retry_after is None


async def test_unknown_status_and_unknown_code_is_the_base_error(
    mock_api: aioresponses,
) -> None:
    mock_api.get(f"{BASE}/me", status=500, payload={"code": "BOOM", "message": "Kaput."})
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartError) as caught:
            await client.me()

    assert type(caught.value) is EcosmartError
    assert caught.value.message == "Kaput."
    assert caught.value.code == "BOOM"


async def test_error_body_that_is_not_an_object(mock_api: aioresponses) -> None:
    mock_api.get(f"{BASE}/me", status=500, payload=["unexpected"])
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartError) as caught:
            await client.me()

    assert caught.value.code is None
    assert caught.value.message == "HTTP 500 from the Ecosmart API"


async def test_error_body_with_non_string_fields(mock_api: aioresponses) -> None:
    mock_api.get(f"{BASE}/me", status=500, payload={"code": 42, "message": None})
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartError) as caught:
            await client.me()

    assert caught.value.code is None
    assert caught.value.message == "HTTP 500 from the Ecosmart API"


def test_every_exception_inherits_the_base() -> None:
    for error_type in (
        EcosmartAuthError,
        EcosmartIcpNotInScopeError,
        EcosmartUnknownPocError,
        EcosmartInvalidRangeError,
        EcosmartRateLimitError,
    ):
        assert issubclass(error_type, EcosmartError)


async def test_403_scope_missing_names_the_scope_and_is_not_an_icp_error(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(
        f"{BASE}/balance",
        status=403,
        payload=load_fixture("error_403_scope_missing"),
        headers=RATE_HEADERS,
    )
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartMissingScopeError) as caught:
            await client.balance()

    assert caught.value.scope == "usage"
    assert caught.value.status == 403
    assert caught.value.code == "SCOPE_MISSING"
    assert "'usage' scope" in caught.value.message
    assert not isinstance(caught.value, EcosmartIcpNotInScopeError)


@pytest.mark.parametrize("body", [{"code": "SCOPE_MISSING"}, {"code": "SCOPE_MISSING", "scope": 1}])
async def test_403_scope_missing_without_a_scope_name(
    mock_api: aioresponses, body: dict[str, Any]
) -> None:
    mock_api.get(f"{BASE}/balance", status=403, payload=body)
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartMissingScopeError) as caught:
            await client.balance()

    assert caught.value.scope is None
    assert "scope" in caught.value.message


async def test_any_other_403_is_still_an_icp_error(mock_api: aioresponses) -> None:
    mock_api.get(f"{BASE}/balance", status=403, payload={"code": "SOMETHING_ELSE"})
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartIcpNotInScopeError):
            await client.balance()


@pytest.mark.parametrize(
    "body",
    [{"error": "not_found"}, {"code": "NOT_FOUND", "message": "No such route."}],
    ids=["from the gateway's ICP check", "from the gateway's route list"],
)
async def test_404_on_an_account_route_is_not_an_unknown_grid_exit_point(
    mock_api: aioresponses, body: dict[str, str]
) -> None:
    mock_api.get(f"{BASE}/icps/{ICP}/rate-now", status=404, payload=body)
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartNotFoundError) as caught:
            await client.rate_now(ICP)

    assert caught.value.status == 404
    assert not isinstance(caught.value, EcosmartUnknownPocError)


async def test_the_recorded_404_for_an_unlisted_icp(
    mock_api: aioresponses, load_fixture: Callable[[str], Any]
) -> None:
    mock_api.get(
        f"{BASE}/icps/{ICP}/prices-ahead",
        status=404,
        payload=load_fixture("error_404_icp_not_listed"),
    )
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartNotFoundError) as caught:
            await client.prices_ahead(ICP)

    assert type(caught.value) is EcosmartNotFoundError


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/gxps/XXX9999/spot", {"error": "not_found"}),
        (f"/icps/{ICP}/rate-now", {"code": "UNKNOWN_POC"}),
    ],
    ids=["a grid exit point path", "the UNKNOWN_POC code"],
)
async def test_404_that_is_about_a_grid_exit_point(
    mock_api: aioresponses, path: str, body: dict[str, str]
) -> None:
    mock_api.get(f"{BASE}{path}", status=404, payload=body)
    async with EcosmartClient("ecos_live_test") as client:
        call = client.spot("XXX9999") if path.startswith("/gxps/") else client.rate_now(ICP)
        with pytest.raises(EcosmartUnknownPocError) as caught:
            await call

    assert isinstance(caught.value, EcosmartNotFoundError), "one except catches both"


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (502, {"status": "UNAVAILABLE"}),
        (503, {"code": "KEYS_UNAVAILABLE", "message": "Try again."}),
        (502, {"code": "UPSTREAM", "message": "The account service did not answer."}),
    ],
)
async def test_an_unavailable_service_is_the_base_error_with_its_status(
    mock_api: aioresponses, status: int, body: dict[str, str]
) -> None:
    mock_api.get(f"{BASE}/invoices", status=status, payload=body)
    async with EcosmartClient("ecos_live_test") as client:
        with pytest.raises(EcosmartError) as caught:
            await client.invoices()

    assert type(caught.value) is EcosmartError
    assert caught.value.status == status
