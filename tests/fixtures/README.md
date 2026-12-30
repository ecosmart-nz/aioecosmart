# Test fixtures

Recorded from **production** (`https://api.ecosmart.co.nz/rest/v1`) on **2026-08-24 UTC**
with a real key, requests spaced five seconds apart. Bodies are byte-for-byte what the
API sent, apart from the redactions listed below.

## Redactions

Applied to every recorded file before it was committed. Grid exit point codes, network
codes, price-category codes and all prices are left exactly as recorded — those are
public market data.

| Field | Committed value |
|---|---|
| `accountRef` | `ACC-000000` (and `ACC-000001` in `me_no_icps.json`) |
| any ICP identifier | `0000123456AB123` |
| `label` | `redacted` |
| `keyPrefix` | `ecos_live_abcd1234` |

## Recorded

| File | Endpoint | Notes |
|---|---|---|
| `me.json` | `GET /me` | Key carrying one ICP |
| `me_no_icps.json` | `GET /me` | A real key whose `allowedIcps` is empty — what a key minted before switch-in completes looks like. Recorded from a **different** real account from `me.json`, and redacted to a different `accountRef` to keep it that way: the integration keys its config entry on `accountRef`, so collapsing two accounts into one identifier would quietly make any duplicate-abort test prove itself |
| `spot.json` | `GET /gxps/BOB1101/spot` | Fresh, `isStale` false |
| `spot_history.json` | `GET /gxps/BOB1101/spot/history?hours=6` | 68 points |
| `forecast.json` | `GET /gxps/BOB1101/forecast?hours=48` | `horizonHours` 48, `coveredHours` 34 |
| `forecast_clamped.json` | `GET /gxps/BOB1101/forecast?hours=999` | Server clamped to `horizonHours` 168 |
| `final_prices.json` | `GET /gxps/BOB1101/final-prices?from=2026-08-20&to=2026-08-22` | 144 settled half-hours |
| `icp.json` | `GET /icps/{icp}` | |
| `windows.json` | `GET /windows?icp={icp}&n=6` | Includes the network TOU overlay |
| `error_401_unauthorized.json` | `GET /me` with an invalid key | Carries no `X-RateLimit-*` headers — auth is rejected before the limiter |
| `error_403_icp_not_in_scope.json` | `GET /icps/0000000000AB123` | |
| `error_404_unknown_poc.json` | `GET /gxps/XXX9999/spot` | **Has `code` but no `message`**, though `openapi.yaml` marks both required |
| `error_400_invalid_range.json` | `GET /gxps/BOB1101/final-prices` with `from` after `to` | |

## Derived

Each of these starts from a recorded body and changes named fields. Nothing here is
invented from scratch, and no derived file claims to be a recording.

| File | Derived from | Change |
|---|---|---|
| `spot_stale_synthesized.json` | `spot.json` | `isStale` true, `ageSeconds` 1875 |
| `spot_null_prices_synthesized.json` | `spot.json` | Every price, `observedAt` and `ageSeconds` null |
| `forecast_empty_synthesized.json` | `forecast.json` | No points, `count` 0, `unavailableReason` set |
| `forecast_negative_synthesized.json` | `forecast.json` | First point's three prices negated — no recorded window happened to contain a negative price, and negatives are real and must be tested |
| `windows_empty_synthesized.json` | `windows.json` | Empty `cheap`/`dear`, `unavailableReason` set |
| `error_429_rate_limited_synthesized.json` | — | The body `ApiKeyAuthFilter.writeError` produces. Deliberately exhausting a live key's budget against production is not a reasonable way to obtain a fixture |

## Account reads: made up, not recorded from a server

The files below are **not recorded from a server, and stay that way**. A real answer holds
somebody's own usage and money, and this repository is public.

They were produced on 2026-12-27 by the gateway's own API-key code path, run in an in-memory test: the real key filter, controllers, GST
arithmetic, totals and key body allow-list, answering over the gateway's own test
stand-ins for the services behind it. The customer, the usage and the money are made up.

What that means for a test built on them:

- The field names and nesting are what the gateway lets through to a key.
- The figures come from the test stand-ins, so they need not be consistent with each
  other or realistic (the Hawke's Bay body carries Orion's daily charge, for instance).
- How a deployed server differs from the stand-ins is not covered here. It was checked
  before the release instead: on 2026-12-31 the library read the live server's answers for
  one home of our own, and each of the 9,615 values matched the answer itself.

Bodies are re-indented with two spaces; number text is otherwise as the gateway wrote it.

| File | Request | Upstream stand-in and what it shows |
|---|---|---|
| `rate_now.json` | `GET /icps/{icp}/rate-now` | Orion household, spot live |
| `rate_now_stale_spot.json` | same | Spot reading stale |
| `rate_now_no_network_kwh.json` | same | `status` `NO_NETWORK_KWH`: sell price, no all-in price |
| `prices_ahead.json` | `GET /icps/{icp}/prices-ahead` | Three half hours, one with a negative sell price |
| `prices_ahead_no_network_kwh.json` | same | `status` `NO_NETWORK_KWH`: sell prices only |
| `prices_ahead_first_row_unpriced.json` | same | The forecast served without the first row's half hour, as happens when the half hour turns over between the gateway's two calls |
| `usage_day.json` | `GET /icps/{icp}/usage?resolution=day` | Two days and one meter channel |
| `usage_hh.json` | `GET /icps/{icp}/usage?resolution=hh` | Two half hours and two meter channels |
| `spend.json` | `GET /icps/{icp}/spend?from&to` | A billed day, a rated day and an `UNRATED` day, account charges, demand and totals |
| `balance.json` | `GET /balance` | Two accounts, both in credit |
| `invoices.json` | `GET /invoices` | One per-ICP bill and one combined bill |
| `network.json` | `GET /networks/POCO` | The outage contacts |
| `error_403_scope_missing.json` | `usage` with a prices-only key | `403` |
| `error_404_icp_not_listed.json` | `usage` for an ICP the key does not list | `404` |

Redactions: every ICP is `0000123456AB123` and the meter serial is `EM0000000`. Account
ids, account numbers and invoice numbers were already made up. In `spend.json` the demand
line's `quantity` and `monthFigure` were replaced with round, invented numbers.

`me_all_scopes_synthesized.json` and `me_prices_only_synthesized.json` are `me.json` with
a `scopes` list added (`["prices","rates","usage","billing"]` and `["prices"]`), the shape
of the price API's identity response once scopes are deployed.
