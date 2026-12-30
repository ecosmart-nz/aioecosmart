"""Async Python client for the Ecosmart customer API.

Ecosmart is a New Zealand electricity retailer that passes wholesale spot prices
through to customers. This library reads the published customer API at
``https://api.ecosmart.co.nz/rest/v1``. Any key reads the wholesale prices: the live
5-minute dispatch price, its recent history, the forward WITS forecast, settled
half-hourly prices, and tomorrow's cheapest and dearest half-hours. A key made with
the matching scopes also reads the account: what a kWh costs now and ahead, usage,
spend, balance, invoices and the lines company's outage contacts.

It exists to back the Home Assistant ``ecosmart`` integration, but nothing in it
depends on Home Assistant.

    import asyncio
    from aioecosmart import EcosmartClient

    async def main() -> None:
        async with EcosmartClient("ecos_live_...") as client:
            me = await client.me()
            poc = me.allowed_icps[0].poc
            now = await client.spot(poc)
            print(now.price_cents_per_kwh_incl_gst, "c/kWh incl GST")

    asyncio.run(main())
"""

from .client import EcosmartClient
from .const import (
    BASE_URL,
    DEFAULT_FORECAST_HOURS,
    DEFAULT_HISTORY_HOURS,
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_WINDOW_COUNT,
    LIBRARY_VERSION,
)
from .exceptions import (
    EcosmartAuthError,
    EcosmartConnectionError,
    EcosmartError,
    EcosmartIcpNotInScopeError,
    EcosmartInvalidRangeError,
    EcosmartMissingScopeError,
    EcosmartNotFoundError,
    EcosmartRateLimitError,
    EcosmartUnknownPocError,
)
from .models import (
    AllInPrice,
    Balance,
    BalanceAccount,
    Band,
    BandRate,
    BandRateIncGst,
    BandRun,
    DailyCharge,
    DailyChargeIncGst,
    DemandCharge,
    DemandPeak,
    FinalPricePoint,
    FinalPrices,
    Forecast,
    ForecastPoint,
    HalfHourAllIn,
    HalfHourPrice,
    HalfHourSell,
    Icp,
    IcpScope,
    Identity,
    Invoice,
    Invoices,
    MoneyLines,
    Network,
    NetworkTou,
    NextBand,
    OutagesContact,
    PriceComponent,
    PricesAhead,
    PriceType,
    RateLimit,
    RateLine,
    RateNow,
    RateSpot,
    Schedule,
    SellPrice,
    Spend,
    SpendAccountCharge,
    SpendDay,
    SpendDayLine,
    SpendDemand,
    SpendTotals,
    Spot,
    SpotHistory,
    SpotPoint,
    Tomorrow,
    Usage,
    UsageChannel,
    UsageChannelDay,
    UsageChannelPeriod,
    UsageDay,
    UsagePeriod,
    UsageResolution,
    Window,
    Windows,
)

__version__ = LIBRARY_VERSION

__all__ = [
    "BASE_URL",
    "DEFAULT_FORECAST_HOURS",
    "DEFAULT_HISTORY_HOURS",
    "DEFAULT_REQUEST_TIMEOUT",
    "DEFAULT_WINDOW_COUNT",
    "AllInPrice",
    "Balance",
    "BalanceAccount",
    "Band",
    "BandRate",
    "BandRateIncGst",
    "BandRun",
    "DailyCharge",
    "DailyChargeIncGst",
    "DemandCharge",
    "DemandPeak",
    "EcosmartAuthError",
    "EcosmartClient",
    "EcosmartConnectionError",
    "EcosmartError",
    "EcosmartIcpNotInScopeError",
    "EcosmartInvalidRangeError",
    "EcosmartMissingScopeError",
    "EcosmartNotFoundError",
    "EcosmartRateLimitError",
    "EcosmartUnknownPocError",
    "FinalPricePoint",
    "FinalPrices",
    "Forecast",
    "ForecastPoint",
    "HalfHourAllIn",
    "HalfHourPrice",
    "HalfHourSell",
    "Icp",
    "IcpScope",
    "Identity",
    "Invoice",
    "Invoices",
    "MoneyLines",
    "Network",
    "NetworkTou",
    "NextBand",
    "OutagesContact",
    "PriceComponent",
    "PriceType",
    "PricesAhead",
    "RateLimit",
    "RateLine",
    "RateNow",
    "RateSpot",
    "Schedule",
    "SellPrice",
    "Spend",
    "SpendAccountCharge",
    "SpendDay",
    "SpendDayLine",
    "SpendDemand",
    "SpendTotals",
    "Spot",
    "SpotHistory",
    "SpotPoint",
    "Tomorrow",
    "Usage",
    "UsageChannel",
    "UsageChannelDay",
    "UsageChannelPeriod",
    "UsageDay",
    "UsagePeriod",
    "UsageResolution",
    "Window",
    "Windows",
    "__version__",
]
