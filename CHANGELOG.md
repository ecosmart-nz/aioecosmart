# Changelog

All notable changes to `aioecosmart` are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/ecosmart-nz/aioecosmart/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ecosmart-nz/aioecosmart/releases/tag/v0.1.0
