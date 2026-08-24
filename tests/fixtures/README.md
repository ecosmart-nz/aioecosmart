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
