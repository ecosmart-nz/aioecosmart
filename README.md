# aioecosmart

Async Python client for the **Ecosmart customer API** — live New Zealand wholesale
electricity spot prices, forecasts and settled prices for the connection points an
API key carries and, for a key with the scopes for it, the customer's own rates, usage,
spend, balance and invoices.

[Ecosmart](https://www.ecosmart.co.nz/) is a New Zealand electricity retailer that
passes wholesale spot prices through to customers. Account holders mint their own API
key in the Ecosmart app under **More → Settings → Advanced → API keys**. The account
reads need a key made with those scopes ticked in the app; every key reads the prices.

This library backs the Home Assistant `ecosmart` integration. Nothing in it depends on
Home Assistant, so it is equally usable from a script, a battery controller, or a
dashboard.

## Install

```bash
pip install aioecosmart
```

Requires Python 3.13 or newer.

## Usage

```python
import asyncio
from aioecosmart import EcosmartClient


async def main() -> None:
    async with EcosmartClient("ecos_live_your_key_here") as client:
        me = await client.me()
        poc = me.allowed_icps[0].poc  # the grid exit point for your ICP
        now = await client.spot(poc)
        if not now.is_stale and now.price_cents_per_kwh_incl_gst is not None:
            print(f"{now.price_cents_per_kwh_incl_gst:.2f} c/kWh incl GST")
        ahead = await client.forecast(poc, hours=48)
        print(f"{ahead.count} half-hours, covering {ahead.covered_hours} h")


asyncio.run(main())
```

Pass your own `aiohttp.ClientSession` as the second argument and the client will use
it without ever closing it; omit it and the client makes and closes its own.

## What it covers

| Method | Endpoint | Scope | Returns |
|---|---|---|---|
| `me()` | `GET /me` | `prices` | `Identity` — the key, its ICPs, scopes and rate limit |
| `spot(poc)` | `GET /gxps/{poc}/spot` | `prices` | `Spot` — current 5-minute dispatch price |
| `spot_history(poc, hours=24)` | `GET /gxps/{poc}/spot/history` | `prices` | `SpotHistory` |
| `forecast(poc, hours=48)` | `GET /gxps/{poc}/forecast` | `prices` | `Forecast` — forward WITS prices |
| `final_prices(poc, from_date, to_date)` | `GET /gxps/{poc}/final-prices` | `prices` | `FinalPrices` — settled half-hours |
| `icp(icp)` | `GET /icps/{icp}` | `prices` | `Icp` |
| `windows(icp, n=6)` | `GET /windows` | `prices` | `Windows` — tomorrow's cheapest and dearest half-hours |
| `rate_now(icp)` | `GET /icps/{icp}/rate-now` | `rates` | `RateNow` — what a kWh costs and earns now |
| `prices_ahead(icp)` | `GET /icps/{icp}/prices-ahead` | `rates` | `PricesAhead` — each half hour to the end of tomorrow |
| `network(code)` | `GET /networks/{code}` | `rates` | `Network` — the lines company's outage contacts |
| `usage(icp, from_date, to_date, resolution=UsageResolution.DAY)` | `GET /icps/{icp}/usage` | `usage` | `Usage` — by day (up to 400) or half hour (up to 31 days) |
| `spend(icp, from_date=None, to_date=None)` | `GET /icps/{icp}/spend` | `billing` | `Spend` — dollars by day; this month to date by default |
| `balance()` | `GET /balance` | `billing` | `Balance` — issued bills only: positive is owed, negative is in credit |
| `invoices()` | `GET /invoices` | `billing` | `Invoices` — totals of the latest invoices, about a year |

`Identity.scopes` says what a key may read.

## Account reads

- **An unrated day has no figures.** The API sends 0 kWh and 0 dollars for a day it has
  not priced yet (`billing_status` `UNRATED`). This library gives `None` for that day's
  `import_kwh`, `export_kwh`, `ex_gst` and `inc_gst`, and `is_unrated` is true. A 0 on
  any other day is a real 0. Unrated days are not in `Spend.totals`, and
  `totals.unrated_days` says how many there are. When every day is unrated, as on the
  first days of a month, the totals are `None` too.
- **Give `spend` both dates or neither.** The API refuses one alone.
- **`PricesAhead.should_retry`.** If the half hour turns over while the server is
  answering, the first row has no price and `covered_to` is `None` although later rows
  are priced. Ask again shortly rather than treating it as no cover, and avoid polling
  exactly on :00 and :30. A lasting gap looks the same, so limit the attempts.
- **`all_in` is not always there.** `RateNow.all_in` needs `status` `OK` and a live spot
  price; `sell` needs only the spot price. `NO_NETWORK_KWH` means sell prices only.
- **Codes are plain strings**, so a value added later does not break a read.

## Things worth knowing before you build on it

- **The `/gxps/` prices and `windows` are wholesale energy at the grid exit point, not a
  retail rate.** Lines charges, metering, levies and retailer margin are not included.
- **`all_in` is the cost of one more kWh, not the whole bill.** It is spot, losses and
  every per-kWh charge. Daily charges (the lines company's, Ecosmart's and metering) are
  not in it; `RateNow.per_day_inc_gst` lists them. Nor are charges for measured peak
  demand.
- **GST.** Everything the market publishes is GST-exclusive. Use
  `price_cents_per_kwh_incl_gst` to compare with a power bill.
- **Negative prices are real**, especially overnight in the South Island. They pass
  through untouched.
- **Stale is not an error.** A `Spot` with `is_stale` true, or with null prices, is a
  valid `200`. Treat it as unavailable rather than as a failure — a price more than
  about 15 minutes old must never drive a battery.
- **Empty is not an error either.** A `Forecast` with no points, or `Windows` with
  empty `cheap`/`dear`, is a valid `200` with `unavailable_reason` set.
- **Read `covered_hours`, not `horizon_hours`.** The latter is only your request
  echoed back after clamping; the former is how far the published schedules reach.
- **Use `trading_date` and `trading_period` verbatim.** Two days a year have 46 or 50
  trading periods instead of 48; never recompute half-hours locally.
- **Timestamps are UTC** (`Z`) and arrive as timezone-aware `datetime` objects.
- **The library never retries and never throttles.** The API allows a documented
  minimum of 12 requests per minute per key, with `X-RateLimit-*` on every response
  and `Retry-After` on a `429`; scheduling and backoff belong to the caller. The most
  recent budget is on the `rate_limit` property.
- **Minting a new key revokes the previous one.** A rotated key shows up as
  `EcosmartAuthError`, indistinguishable from an unknown or revoked one.

## Errors

Everything inherits `EcosmartError`.

| Exception | Cause |
|---|---|
| `EcosmartConnectionError` | Network failure, timeout, or a non-JSON body |
| `EcosmartAuthError` | `401` — key missing, unknown, or revoked |
| `EcosmartMissingScopeError` | `403` — the key was not made with the scope; `.scope` names it |
| `EcosmartIcpNotInScopeError` | any other `403` — this key does not carry that ICP |
| `EcosmartNotFoundError` | `404` — on an account read, an ICP the key does not list, or an unknown one |
| `EcosmartUnknownPocError` | `404` — no such grid exit point; a subclass of `EcosmartNotFoundError` |
| `EcosmartInvalidRangeError` | `400` — the dates or parameters were refused |
| `EcosmartRateLimitError` | `429` — budget spent; `.retry_after` holds the seconds |
| `EcosmartError` | anything else, including `502`/`503` when a service behind the API is unavailable; `.status` is set |

## Documentation

- Human documentation: <https://www.ecosmart.co.nz/electricity/api/>
- Machine contract: <https://www.ecosmart.co.nz/electricity/openapi.yaml>

## Licence

MIT. See [LICENSE](LICENSE).
