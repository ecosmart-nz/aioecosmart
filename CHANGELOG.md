# Changelog

All notable changes to `aioecosmart` are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- The description of `Band` in 0.2.0 named the bands `OFFPEAK` and `SUPEROFFPEAK`, which the API never
  sends. It sends `PEAK`, `SHOULDER`, `OFF_PEAK`, `NIGHT`, `DAY`, `WEEKEND` and `ALL_DAY`, and may add
  more. If your code compares with `OFFPEAK`, use `OFF_PEAK`. The library itself works as before.

## [0.2.0] - 2026-12-31

The account reads, for a key made with the scopes they need.

### Added

- `rate_now`, `prices_ahead`, `spend`, `usage`, `balance`, `invoices` and `network`, with
  their typed models, and the `UsageResolution` enum.
- `Identity.scopes`. A server that does not send it has only prices keys, so it defaults
  to `["prices"]`.
- `PricesAhead.should_retry` and `SpendDay.is_unrated`.
- `EcosmartMissingScopeError` (403 `SCOPE_MISSING`, with `.scope`) and
  `EcosmartNotFoundError` (404).

### Changed

- `EcosmartUnknownPocError` is now a subclass of `EcosmartNotFoundError`. A 404 raises it
  only on a `/gxps/` path or with the code `UNKNOWN_POC`; any other 404 raises
  `EcosmartNotFoundError`.
- A day the server has not priced yet (`UNRATED`) has `None`, not the 0 on the wire, for
  its kWh and dollars, and so have totals made only of such days.

## [0.1.0] - 2026-08-25

First release. Covers the whole published Ecosmart price API (`/rest/v1`).

### Added

- `EcosmartClient` — an async client over `aiohttp` with an injected-or-owned session,
  a per-request timeout, and all seven endpoints: `me`, `spot`, `spot_history`,
  `forecast`, `final_prices`, `icp`, `windows`.
- Typed, frozen models parsed with `mashumaro`: `Identity`, `IcpScope`, `Spot`,
  `SpotHistory`, `SpotPoint`, `Forecast`, `ForecastPoint`, `FinalPrices`,
  `FinalPricePoint`, `Icp`, `Windows`, `Window`, `NetworkTou`, plus `RateLimit`.
- Exceptions mapping every documented API error: `EcosmartAuthError` (401),
  `EcosmartIcpNotInScopeError` (403), `EcosmartUnknownPocError` (404),
  `EcosmartInvalidRangeError` (400), `EcosmartRateLimitError` (429, carrying
  `retry_after`), and `EcosmartConnectionError` for network, timeout and
  non-JSON failures.
- `rate_limit` property carrying the `X-RateLimit-Limit` / `X-RateLimit-Remaining`
  budget from the most recent response that reported one.

[Unreleased]: https://github.com/ecosmart-nz/aioecosmart/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/ecosmart-nz/aioecosmart/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/ecosmart-nz/aioecosmart/releases/tag/v0.1.0
