"""Typed models for the Ecosmart customer API.

Every model is a frozen, keyword-only dataclass whose field names are the snake_case
form of the JSON's camelCase. Field sets follow ``openapi.yaml`` exactly.

Three conventions run through all of them.

**Units and GST.** ``price_dollars_per_mwh`` is the raw market number, GST-exclusive.
``price_cents_per_kwh`` is that divided by ten, still GST-exclusive.
``price_cents_per_kwh_incl_gst`` is the one to compare with a power bill. Negative
prices are real -- common overnight in the South Island -- and pass through untouched;
GST on a credit is still a credit.

**Timestamps.** The API emits ISO-8601 UTC with a ``Z`` suffix. Every ``datetime``
here is timezone-aware and normalised to UTC. ``trading_date`` and ``trading_period``
are New Zealand trading-calendar fields: use them rather than recomputing half-hours
locally, because two days a year have 46 or 50 trading periods instead of 48.

**Emptiness is not failure.** A stale :class:`Spot`, a :class:`Forecast` with no
points, or :class:`Windows` with empty ``cheap``/``dear`` lists are all valid 200
responses. Check ``is_stale``, ``count`` and ``unavailable_reason``.

The account reads (rate now, prices ahead, spend, usage, balance, invoices and
networks) add two more.

**A figure that is not there is ``None``, never 0.** A field the contract does not
require, or lets be null, defaults to ``None`` or an empty list.

**Codes are plain strings.** ``status``, ``billing_status``, ``quality``,
``hours_reason``, ``rate_basis`` and ``bucket`` may gain values, and a new one must not
stop a response being read. The values known today are listed on each model. A key
the model does not know is ignored.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from mashumaro import field_options
from mashumaro.mixins.dict import DataClassDictMixin

from .const import BILLING_STATUS_UNRATED, SCOPE_PRICES


def _parse_datetime(value: str) -> datetime:
    """Parse an ISO-8601 timestamp into an aware UTC :class:`~datetime.datetime`.

    The API sends UTC with a ``Z`` suffix. Any other valid ISO-8601 offset is accepted
    and converted to UTC; a timestamp with no offset at all is read as UTC, because
    that is what this API means when it omits one.
    """
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _parse_optional_datetime(value: str | None) -> datetime | None:
    """Same as :func:`_parse_datetime`, but ``None`` passes through."""
    return None if value is None else _parse_datetime(value)


def _parse_date(value: str) -> date:
    """Parse an ISO-8601 calendar date (a New Zealand trading date)."""
    return date.fromisoformat(value)


def _parse_optional_date(value: str | None) -> date | None:
    """Same as :func:`_parse_date`, but ``None`` passes through."""
    return None if value is None else _parse_date(value)


def _dt(alias: str) -> dict[str, Any]:
    """Field options for a required timestamp."""
    return field_options(alias=alias, deserialize=_parse_datetime)


def _opt_dt(alias: str) -> dict[str, Any]:
    """Field options for a nullable timestamp."""
    return field_options(alias=alias, deserialize=_parse_optional_datetime)


def _d(alias: str) -> dict[str, Any]:
    """Field options for a required calendar date."""
    return field_options(alias=alias, deserialize=_parse_date)


def _opt_d(alias: str) -> dict[str, Any]:
    """Field options for a nullable calendar date."""
    return field_options(alias=alias, deserialize=_parse_optional_date)


class Schedule(StrEnum):
    """Which WITS schedule a forecast point came from.

    ``SHORT`` (PRSS) is republished about every 30 minutes and covers roughly the next
    eight trading periods; ``LONG`` (NRSS/NRSL) reaches further out. Where both cover a
    half-hour, the short schedule wins.
    """

    SHORT = "S"
    LONG = "L"


class UsageResolution(StrEnum):
    """What :meth:`~aioecosmart.client.EcosmartClient.usage` is asked to add up by."""

    HALF_HOUR = "hh"
    DAY = "day"


class PriceType(StrEnum):
    """How settled a final price is.

    ``FINAL`` is the settled figure, ``INTERIM`` a market price not yet final, and
    ``DISPATCH`` a 5-minute dispatch price averaged up to fill a half-hour that has no
    published market price yet.
    """

    FINAL = "FINAL"
    INTERIM = "INTERIM"
    DISPATCH = "DISPATCH"


@dataclass(frozen=True, kw_only=True, slots=True)
class RateLimit:
    """The per-key request budget reported by the most recent response.

    Not part of the API's JSON -- these come from the ``X-RateLimit-*`` headers, which
    every authenticated response carries.
    """

    limit: int | None = None
    remaining: int | None = None


@dataclass(frozen=True, kw_only=True)
class IcpScope(DataClassDictMixin):
    """One connection point a key is allowed to ask about."""

    icp: str
    poc: str
    network: str
    price_category_code: str = field(metadata=field_options(alias="priceCategoryCode"))


@dataclass(frozen=True, kw_only=True)
class Identity(DataClassDictMixin):
    """What an API key is and what it may reach -- the ``GET /me`` response.

    ``account_ref`` is the stable identifier for the customer account. It survives key
    rotation, unlike ``key_prefix``, which makes it the right thing to key a stored
    configuration on.

    ``allowed_icps`` can legitimately be empty: a key may be minted before the
    customer's switch-in completes. That is not an error, but there is nothing to poll
    for until an ICP appears.

    ``scopes`` is what the key may read: ``prices``, ``rates``, ``usage``,
    ``billing``. A server that does not send it has only prices keys, so that is the
    default.
    """

    key_prefix: str = field(metadata=field_options(alias="keyPrefix"))
    label: str
    account_ref: str = field(metadata=field_options(alias="accountRef"))
    allowed_icps: list[IcpScope] = field(metadata=field_options(alias="allowedIcps"))
    rate_limit_per_minute: int = field(metadata=field_options(alias="rateLimitPerMinute"))
    created_at: datetime = field(metadata=_dt("createdAt"))
    last_used_at: datetime | None = field(default=None, metadata=_opt_dt("lastUsedAt"))
    gst_rate_percent: float = field(default=0.0, metadata=field_options(alias="gstRatePercent"))
    prices_are: str = field(default="", metadata=field_options(alias="pricesAre"))
    scopes: list[str] = field(default_factory=lambda: [SCOPE_PRICES])


@dataclass(frozen=True, kw_only=True)
class Spot(DataClassDictMixin):
    """The current 5-minute dispatch price at a grid exit point.

    Missing or old data is still a ``200``. When ``is_stale`` is true, or a price field
    is ``None``, the figure must not be treated as current -- a price more than about
    15 minutes old should never drive a battery or a hot-water switch.
    """

    poc: str
    is_stale: bool = field(metadata=field_options(alias="isStale"))
    price_dollars_per_mwh: float | None = field(
        default=None, metadata=field_options(alias="priceDollarsPerMwh")
    )
    price_cents_per_kwh: float | None = field(
        default=None, metadata=field_options(alias="priceCentsPerKwh")
    )
    price_cents_per_kwh_incl_gst: float | None = field(
        default=None, metadata=field_options(alias="priceCentsPerKwhInclGst")
    )
    observed_at: datetime | None = field(default=None, metadata=_opt_dt("observedAt"))
    age_seconds: int | None = field(default=None, metadata=field_options(alias="ageSeconds"))
    gst_rate_percent: float = field(default=0.0, metadata=field_options(alias="gstRatePercent"))


@dataclass(frozen=True, kw_only=True)
class SpotPoint(DataClassDictMixin):
    """One observed 5-minute dispatch price."""

    observed_at: datetime = field(metadata=_dt("observedAt"))
    price_dollars_per_mwh: float = field(metadata=field_options(alias="priceDollarsPerMwh"))
    price_cents_per_kwh: float = field(metadata=field_options(alias="priceCentsPerKwh"))
    price_cents_per_kwh_incl_gst: float = field(
        metadata=field_options(alias="priceCentsPerKwhInclGst")
    )


@dataclass(frozen=True, kw_only=True)
class SpotHistory(DataClassDictMixin):
    """5-minute dispatch history over a window.

    ``hours`` echoes what the server actually used after clamping the request to the
    1-72 hour retention window, so read it rather than assuming you got what you asked
    for. ``from_`` is spelled with a trailing underscore because ``from`` is a Python
    keyword; the JSON field is ``from``.
    """

    poc: str
    hours: int
    from_: datetime = field(metadata=_dt("from"))
    to: datetime = field(metadata=_dt("to"))
    count: int
    points: list[SpotPoint]
    gst_rate_percent: float = field(default=0.0, metadata=field_options(alias="gstRatePercent"))


@dataclass(frozen=True, kw_only=True)
class ForecastPoint(DataClassDictMixin):
    """One forecast half-hour."""

    starts_at: datetime = field(metadata=_dt("startsAt"))
    trading_date: date = field(metadata=_d("tradingDate"))
    trading_period: int = field(metadata=field_options(alias="tradingPeriod"))
    schedule: Schedule
    price_dollars_per_mwh: float = field(metadata=field_options(alias="priceDollarsPerMwh"))
    price_cents_per_kwh: float = field(metadata=field_options(alias="priceCentsPerKwh"))
    price_cents_per_kwh_incl_gst: float = field(
        metadata=field_options(alias="priceCentsPerKwhInclGst")
    )


@dataclass(frozen=True, kw_only=True)
class Forecast(DataClassDictMixin):
    """Forward wholesale prices from WITS.

    **Read ``covered_hours``, not ``horizon_hours``.** ``horizon_hours`` is only the
    request echoed back after clamping to 1-168; ``covered_hours`` is how far the
    published schedules actually reach, which is usually far less.

    An empty forecast is a valid ``200``: ``points`` is empty, ``count`` is zero, and
    ``unavailable_reason`` says why.
    """

    poc: str
    horizon_hours: int = field(metadata=field_options(alias="horizonHours"))
    covered_hours: float = field(metadata=field_options(alias="coveredHours"))
    count: int
    points: list[ForecastPoint]
    from_: datetime | None = field(default=None, metadata=_opt_dt("from"))
    to: datetime | None = field(default=None, metadata=_opt_dt("to"))
    published_at: datetime | None = field(default=None, metadata=_opt_dt("publishedAt"))
    unavailable_reason: str | None = field(
        default=None, metadata=field_options(alias="unavailableReason")
    )
    gst_rate_percent: float = field(default=0.0, metadata=field_options(alias="gstRatePercent"))


@dataclass(frozen=True, kw_only=True)
class FinalPricePoint(DataClassDictMixin):
    """One settled half-hourly price.

    ``computed`` is true when the figure was derived (a dispatch average standing in
    for a half-hour with no published market price) rather than taken from the market's
    own final-price file.
    """

    trading_date: date = field(metadata=_d("tradingDate"))
    trading_period: int = field(metadata=field_options(alias="tradingPeriod"))
    starts_at: datetime = field(metadata=_dt("startsAt"))
    price_dollars_per_mwh: float = field(metadata=field_options(alias="priceDollarsPerMwh"))
    price_cents_per_kwh: float = field(metadata=field_options(alias="priceCentsPerKwh"))
    price_cents_per_kwh_incl_gst: float = field(
        metadata=field_options(alias="priceCentsPerKwhInclGst")
    )
    price_type: PriceType = field(metadata=field_options(alias="priceType"))
    computed: bool


@dataclass(frozen=True, kw_only=True)
class FinalPrices(DataClassDictMixin):
    """Settled half-hourly prices over a date range.

    Half-hours with no settled price are omitted from ``points``, not returned as
    nulls, so ``count`` can be less than 48 times ``day_count``.
    """

    poc: str
    from_: date = field(metadata=_d("from"))
    to: date = field(metadata=_d("to"))
    day_count: int = field(metadata=field_options(alias="dayCount"))
    count: int
    source: str
    points: list[FinalPricePoint]
    gst_rate_percent: float = field(default=0.0, metadata=field_options(alias="gstRatePercent"))


@dataclass(frozen=True, kw_only=True)
class Icp(DataClassDictMixin):
    """One of this key's connection points.

    Recorded on the key when it was minted -- the API does not query the registry, so
    these values are as fresh as the key.
    """

    icp: str
    poc: str
    network: str
    price_category_code: str = field(metadata=field_options(alias="priceCategoryCode"))
    source: str = ""


@dataclass(frozen=True, kw_only=True)
class Window(DataClassDictMixin):
    """One ranked half-hour."""

    starts_at: datetime = field(metadata=_dt("startsAt"))
    ends_at: datetime = field(metadata=_dt("endsAt"))
    trading_period: int = field(metadata=field_options(alias="tradingPeriod"))
    price_dollars_per_mwh: float = field(metadata=field_options(alias="priceDollarsPerMwh"))
    price_cents_per_kwh: float = field(metadata=field_options(alias="priceCentsPerKwh"))
    price_cents_per_kwh_incl_gst: float = field(
        metadata=field_options(alias="priceCentsPerKwhInclGst")
    )


@dataclass(frozen=True, kw_only=True)
class NetworkTou(DataClassDictMixin):
    """The distributor's time-of-use overlay for this ICP's price category.

    Each list holds human-readable period descriptions as the distributor publishes
    them. A network with no time-of-use structure returns empty lists rather than
    nulls.
    """

    category: str | None = None
    network: str | None = None
    pricing_year: int | None = field(default=None, metadata=field_options(alias="pricingYear"))
    peak: list[str] = field(default_factory=list)
    off_peak: list[str] = field(default_factory=list, metadata=field_options(alias="offPeak"))
    shoulder: list[str] = field(default_factory=list)
    night: list[str] = field(default_factory=list)
    export_credit: list[str] = field(
        default_factory=list, metadata=field_options(alias="exportCredit")
    )


@dataclass(frozen=True, kw_only=True)
class Windows(DataClassDictMixin):
    """Tomorrow's cheapest and dearest half-hours for one ICP, plus network TOU.

    Always indicative: the ranking comes from the WITS wholesale forecast, which is not
    a promise and is not a retail rate. Empty ``cheap``/``dear`` lists are a valid
    ``200`` with ``unavailable_reason`` set -- usually because tomorrow's schedule has
    not been published yet.
    """

    icp: str
    poc: str
    trading_date: date = field(metadata=_d("tradingDate"))
    indicative: bool
    source: str
    cheap: list[Window]
    dear: list[Window]
    advisory: str = ""
    published_at: datetime | None = field(default=None, metadata=_opt_dt("publishedAt"))
    unavailable_reason: str | None = field(
        default=None, metadata=field_options(alias="unavailableReason")
    )
    network_tou: NetworkTou | None = field(default=None, metadata=field_options(alias="networkTou"))


# ------------------------------------------------------------------- rate now


@dataclass(frozen=True, kw_only=True)
class NextBand(DataClassDictMixin):
    """The network time-of-use band after this one."""

    bucket: str | None = None
    label: str | None = None
    from_: datetime | None = field(default=None, metadata=_opt_dt("from"))


@dataclass(frozen=True, kw_only=True)
class Band(DataClassDictMixin):
    """The network time-of-use band now.

    ``bucket`` is ``PEAK``, ``SHOULDER``, ``OFF_PEAK``, ``NIGHT``, ``DAY``,
    ``WEEKEND`` or ``ALL_DAY``. New ones can be added, so treat any other value as a
    band you do not know. ``until`` is ``None`` when the band does not change today
    or tomorrow.
    """

    bucket: str | None = None
    label: str | None = None
    from_: datetime | None = field(default=None, metadata=_opt_dt("from"))
    until: datetime | None = field(default=None, metadata=_opt_dt("until"))
    next: NextBand | None = None


@dataclass(frozen=True, kw_only=True)
class RateLine(DataClassDictMixin):
    """One per-kWh line other than spot and losses, c/kWh ex GST."""

    code: str | None = None
    label: str | None = None
    bucket: str | None = None
    cents_ex_gst: float | None = field(default=None, metadata=field_options(alias="centsExGst"))
    moves_with_band: bool | None = field(
        default=None, metadata=field_options(alias="movesWithBand")
    )


@dataclass(frozen=True, kw_only=True)
class DailyCharge(DataClassDictMixin):
    """One per-day line, dollars ex GST."""

    code: str | None = None
    label: str | None = None
    dollars_ex_gst: float | None = field(default=None, metadata=field_options(alias="dollarsExGst"))


@dataclass(frozen=True, kw_only=True)
class DailyChargeIncGst(DataClassDictMixin):
    """One per-day line, dollars including GST."""

    code: str | None = None
    label: str | None = None
    dollars_inc_gst: float | None = field(
        default=None, metadata=field_options(alias="dollarsIncGst")
    )


@dataclass(frozen=True, kw_only=True)
class BandRun(DataClassDictMixin):
    """A run of half hours in one band, as instants."""

    bucket: str | None = None
    label: str | None = None
    from_: datetime | None = field(default=None, metadata=_opt_dt("from"))
    to: datetime | None = field(default=None, metadata=_opt_dt("to"))
    network_cents_ex_gst: float | None = field(
        default=None, metadata=field_options(alias="networkCentsExGst")
    )


@dataclass(frozen=True, kw_only=True)
class Tomorrow(DataClassDictMixin):
    """The next trading day's bands, to draw the 24 hours ahead."""

    trading_date: date | None = field(default=None, metadata=_opt_d("tradingDate"))
    periods_in_day: int | None = field(default=None, metadata=field_options(alias="periodsInDay"))
    schedule: list[BandRun] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class BandRate(DataClassDictMixin):
    """One band's network rate ex GST. :class:`BandRateIncGst` is the one to show."""

    bucket: str | None = None
    label: str | None = None
    network_cents_ex_gst: float | None = field(
        default=None, metadata=field_options(alias="networkCentsExGst")
    )
    hours_text: str | None = field(default=None, metadata=field_options(alias="hoursText"))


@dataclass(frozen=True, kw_only=True)
class BandRateIncGst(DataClassDictMixin):
    """One band's network rate including GST.

    ``hours_reason`` is set when ``hours_text`` is ``None``. Known value:
    ``NO_WINDOW``, the approved timetable gives this band no hours today.
    """

    bucket: str | None = None
    label: str | None = None
    cents_inc_gst: float | None = field(default=None, metadata=field_options(alias="centsIncGst"))
    hours_text: str | None = field(default=None, metadata=field_options(alias="hoursText"))
    hours_reason: str | None = field(default=None, metadata=field_options(alias="hoursReason"))


@dataclass(frozen=True, kw_only=True)
class RateSpot(DataClassDictMixin):
    """The wholesale spot price a rate was worked from, c/kWh."""

    cents_ex_gst: float | None = field(default=None, metadata=field_options(alias="centsExGst"))
    cents_inc_gst: float | None = field(default=None, metadata=field_options(alias="centsIncGst"))
    observed_at: datetime | None = field(default=None, metadata=_opt_dt("observedAt"))
    age_seconds: int | None = field(default=None, metadata=field_options(alias="ageSeconds"))
    is_stale: bool | None = field(default=None, metadata=field_options(alias="isStale"))


@dataclass(frozen=True, kw_only=True)
class PriceComponent(DataClassDictMixin):
    """One part of the all-in price, c/kWh."""

    code: str | None = None
    label: str | None = None
    bucket: str | None = None
    cents_ex_gst: float | None = field(default=None, metadata=field_options(alias="centsExGst"))
    cents_inc_gst: float | None = field(default=None, metadata=field_options(alias="centsIncGst"))
    moves_with_spot: bool | None = field(
        default=None, metadata=field_options(alias="movesWithSpot")
    )


@dataclass(frozen=True, kw_only=True)
class AllInPrice(DataClassDictMixin):
    """What one more kWh bought now costs: spot, losses and every per-kWh line, c/kWh.

    Daily charges (the lines company's, Ecosmart's and metering) are not in it: see
    :attr:`RateNow.per_day_inc_gst`. Nor are charges for measured peak demand.
    """

    cents_ex_gst: float | None = field(default=None, metadata=field_options(alias="centsExGst"))
    cents_inc_gst: float | None = field(default=None, metadata=field_options(alias="centsIncGst"))
    gst_cents: float | None = field(default=None, metadata=field_options(alias="gstCents"))


@dataclass(frozen=True, kw_only=True)
class SellPrice(DataClassDictMixin):
    """What a kWh sent to the grid earns now: the wholesale price, c/kWh.

    No GST, losses, fee or levy, and no network export credit or charge.
    """

    cents_per_kwh: float | None = field(default=None, metadata=field_options(alias="centsPerKwh"))


@dataclass(frozen=True, kw_only=True)
class RateNow(DataClassDictMixin):
    """What one ICP pays and earns per kWh right now.

    ``status`` says how much could be priced. Known values: ``OK``,
    ``CATEGORY_UNKNOWN``, ``NO_APPROVED_CARD``, ``NO_WINDOW``, ``NO_LOSS_FACTOR``,
    ``NO_NETWORK_KWH``, ``NOT_SUPPLIED`` and ``EXPORT_ONLY``.

    ``all_in`` is ``None`` unless ``status`` is ``OK`` and the spot price is live.
    ``sell`` is ``None`` unless the spot price is present and live, and does not depend
    on ``status``. ``NO_NETWORK_KWH`` (the network charge has no per-kWh part, or is by
    measured demand) therefore has a sell price and no all-in price.
    """

    status: str
    components: list[PriceComponent]
    per_day_inc_gst: list[DailyChargeIncGst] = field(metadata=field_options(alias="perDayIncGst"))
    bands_inc_gst: list[BandRateIncGst] = field(metadata=field_options(alias="bandsIncGst"))
    spot: RateSpot | None = None
    all_in: AllInPrice | None = field(default=None, metadata=field_options(alias="allIn"))
    sell: SellPrice | None = None
    icp: str | None = None
    as_of: datetime | None = field(default=None, metadata=_opt_dt("asOf"))
    trading_date: date | None = field(default=None, metadata=_opt_d("tradingDate"))
    period: int | None = None
    periods_in_day: int | None = field(default=None, metadata=field_options(alias="periodsInDay"))
    network: str | None = None
    network_name: str | None = field(default=None, metadata=field_options(alias="networkName"))
    gxp: str | None = None
    icp_poc: str | None = field(default=None, metadata=field_options(alias="icpPoc"))
    price_category: str | None = field(default=None, metadata=field_options(alias="priceCategory"))
    price_category_known: bool | None = field(
        default=None, metadata=field_options(alias="priceCategoryKnown")
    )
    band: Band | None = None
    loss_factor: float | None = field(default=None, metadata=field_options(alias="lossFactor"))
    gst_rate_percent: float | None = field(
        default=None, metadata=field_options(alias="gstRatePercent")
    )
    per_kwh: list[RateLine] = field(default_factory=list, metadata=field_options(alias="perKwh"))
    band_part_cents_ex_gst: float | None = field(
        default=None, metadata=field_options(alias="bandPartCentsExGst")
    )
    per_day: list[DailyCharge] = field(default_factory=list, metadata=field_options(alias="perDay"))
    schedule: list[BandRun] = field(default_factory=list)
    tomorrow: Tomorrow | None = None
    bands: list[BandRate] = field(default_factory=list)
    unavailable_reason: str | None = field(
        default=None, metadata=field_options(alias="unavailableReason")
    )


# --------------------------------------------------------------- prices ahead


@dataclass(frozen=True, kw_only=True)
class HalfHourAllIn(DataClassDictMixin):
    """The all-in price of one forecast half hour, c/kWh."""

    cents_ex_gst: float = field(metadata=field_options(alias="centsExGst"))
    cents_inc_gst: float = field(metadata=field_options(alias="centsIncGst"))


@dataclass(frozen=True, kw_only=True)
class HalfHourSell(DataClassDictMixin):
    """The forecast wholesale price of one half hour, c/kWh, no GST."""

    cents_per_kwh: float = field(metadata=field_options(alias="centsPerKwh"))


@dataclass(frozen=True, kw_only=True)
class HalfHourPrice(DataClassDictMixin):
    """One half hour ahead.

    ``all_in`` is ``None`` unless the half hour can be priced in full and there is a
    forecast for it. ``sell`` is ``None`` only when there is no forecast; it does not
    depend on the status.
    """

    starts_at: datetime = field(metadata=_dt("startsAt"))
    bucket: str | None = None
    all_in: HalfHourAllIn | None = field(default=None, metadata=field_options(alias="allIn"))
    sell: HalfHourSell | None = None


@dataclass(frozen=True, kw_only=True)
class PricesAhead(DataClassDictMixin):
    """All-in and sell prices for each half hour to the end of tomorrow.

    The forecast is indicative, and daily charges are in none of these prices.
    ``status`` is the half hour in progress: one of
    :class:`RateNow`'s values, or ``NO_FORECAST``. ``NO_NETWORK_KWH`` has sell prices
    and no all-in price. ``covered_to`` ends the unbroken run of priced half hours from
    the first row, and is ``None`` when the first row has no price. See
    :attr:`should_retry` before reading that as no forecast. A clock-change day has 46
    or 50 half hours.
    """

    icp: str
    as_of: datetime = field(metadata=_dt("asOf"))
    status: str
    half_hours: list[HalfHourPrice] = field(metadata=field_options(alias="halfHours"))
    gxp: str | None = None
    covered_to: datetime | None = field(default=None, metadata=_opt_dt("coveredTo"))
    unavailable_reason: str | None = field(
        default=None, metadata=field_options(alias="unavailableReason")
    )

    @property
    def should_retry(self) -> bool:
        """Whether only the first row is missing because the half hour just turned over.

        The server asks two services in turn. When a half hour ends between the two,
        the first row has no price and ``covered_to`` is ``None`` although later rows
        are priced. Ask again shortly rather than treating it as no cover, and avoid
        polling exactly on :00 and :30. A lasting gap in the forecast looks the same, so
        limit the attempts. The library does not retry by itself.
        """
        return (
            self.covered_to is None
            and bool(self.half_hours)
            and self.half_hours[0].sell is None
            and any(row.sell is not None for row in self.half_hours[1:])
        )


# ---------------------------------------------------------------------- spend


@dataclass(frozen=True, kw_only=True)
class MoneyLines(DataClassDictMixin):
    """Ledger dollars by line type. ``total`` is the service's own sum.

    A credit is negative.
    """

    energy: float
    export: float
    network: float
    levies: float
    metering: float
    fee: float
    other: float
    total: float


@dataclass(frozen=True, kw_only=True)
class SpendDayLine(DataClassDictMixin):
    """One ledger row of a day.

    ``bucket`` names the :class:`MoneyLines` field it is summed into. ``rate`` is ex
    GST per unit. ``month_figure`` and ``month_days`` are set only on a metered demand
    charge priced per month.
    """

    bucket: str
    ex_gst: float = field(metadata=field_options(alias="exGst"))
    gst: float
    inc_gst: float = field(metadata=field_options(alias="incGst"))
    estimated: bool
    entry_type: str | None = field(default=None, metadata=field_options(alias="entryType"))
    kind: str | None = None
    charge_code: str | None = field(default=None, metadata=field_options(alias="chargeCode"))
    component_code: str | None = field(default=None, metadata=field_options(alias="componentCode"))
    description: str | None = None
    quantity: float | None = None
    unit: str | None = None
    rate: float | None = None
    rate_source: str | None = field(default=None, metadata=field_options(alias="rateSource"))
    flow_direction: str | None = field(default=None, metadata=field_options(alias="flowDirection"))
    display_name: str | None = field(default=None, metadata=field_options(alias="displayName"))
    month_figure: float | None = field(default=None, metadata=field_options(alias="monthFigure"))
    month_days: int | None = field(default=None, metadata=field_options(alias="monthDays"))


@dataclass(frozen=True, kw_only=True)
class SpendDay(DataClassDictMixin):
    """One day of one ICP's ledger.

    **An unrated day has no figures.** The server sends 0 kWh and 0 dollars for a day
    it has not priced yet (``billing_status`` ``UNRATED``). That means "not known yet",
    not "none used", so ``import_kwh``, ``export_kwh``, ``ex_gst`` and ``inc_gst`` are
    ``None`` on such a day. This departs from the wire on purpose. A 0 on any other day
    is a real 0.

    Known values: ``status`` is ``ESTIMATE`` or ``BILLED``; ``billing_status`` is
    ``RATED``, ``ON_DRAFT``, ``UNRATED`` or ``INVOICED``; ``unrated_reason`` is
    ``SWITCHED_AWAY`` or ``None``.
    """

    day: date = field(metadata=_d("day"))
    status: str
    estimated: bool
    import_kwh: float | None = field(metadata=field_options(alias="importKwh"))
    export_kwh: float | None = field(metadata=field_options(alias="exportKwh"))
    ex_gst: MoneyLines | None = field(metadata=field_options(alias="exGst"))
    inc_gst: MoneyLines | None = field(metadata=field_options(alias="incGst"))
    invoice_number: str | None = field(default=None, metadata=field_options(alias="invoiceNumber"))
    billing_status: str | None = field(default=None, metadata=field_options(alias="billingStatus"))
    unrated_reason: str | None = field(default=None, metadata=field_options(alias="unratedReason"))
    provisional: bool | None = None
    lines: list[SpendDayLine] = field(default_factory=list)

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Blank an unrated day's zeros, on a copy so the caller's body is untouched."""
        if d.get("billingStatus") != BILLING_STATUS_UNRATED:
            return d
        return {**d, "importKwh": None, "exportKwh": None, "exGst": None, "incGst": None}

    @property
    def is_unrated(self) -> bool:
        """Whether this day has not been priced yet."""
        return self.billing_status == BILLING_STATUS_UNRATED


@dataclass(frozen=True, kw_only=True)
class SpendAccountCharge(DataClassDictMixin):
    """A charge on the account that belongs to no day. A credit is negative.

    The same charge appears under every ICP of the account: show it once, and never add
    it into a day or into the totals. ``date_`` is the JSON's ``date``.
    """

    date_: date = field(metadata=_d("date"))
    ex_gst: float = field(metadata=field_options(alias="exGst"))
    gst: float
    inc_gst: float = field(metadata=field_options(alias="incGst"))
    status: str
    account_number: str | None = field(default=None, metadata=field_options(alias="accountNumber"))
    charge_code: str | None = field(default=None, metadata=field_options(alias="chargeCode"))
    kind: str | None = None
    description: str | None = None
    invoice_number: str | None = field(default=None, metadata=field_options(alias="invoiceNumber"))


@dataclass(frozen=True, kw_only=True)
class DemandPeak(DataClassDictMixin):
    """One half hour of demand. ``start`` is New Zealand local time, ``HH:mm``."""

    value: float
    day: date = field(metadata=_d("day"))
    start: str


@dataclass(frozen=True, kw_only=True)
class DemandCharge(DataClassDictMixin):
    """One network demand charge for the month.

    ``month_ex_gst`` and ``month_inc_gst`` are what the charge comes to for the whole
    month if the peak stays where it is, not the cost so far. ``rate`` is ex GST and
    ``rate_basis`` is ``PER_MONTH`` or ``PER_DAY``.
    """

    charge_code: str = field(metadata=field_options(alias="chargeCode"))
    name: str
    rate: float
    rate_basis: str = field(metadata=field_options(alias="rateBasis"))
    days_held: int = field(metadata=field_options(alias="daysHeld"))
    days_in_month: int = field(metadata=field_options(alias="daysInMonth"))
    month_ex_gst: float = field(metadata=field_options(alias="monthExGst"))
    month_inc_gst: float = field(metadata=field_options(alias="monthIncGst"))
    set_by: list[DemandPeak] = field(metadata=field_options(alias="setBy"))
    measured: str | None = None
    quantity: float | None = None
    per_unit_over_month_ex_gst: float | None = field(
        default=None, metadata=field_options(alias="perUnitOverMonthExGst")
    )
    per_unit_over_month_inc_gst: float | None = field(
        default=None, metadata=field_options(alias="perUnitOverMonthIncGst")
    )


@dataclass(frozen=True, kw_only=True)
class SpendDemand(DataClassDictMixin):
    """Network demand charges for a month, from the peak so far. ``unit`` is ``kVA`` or ``kW``.

    ``month`` is ``yyyy-MM``. While ``missing_days`` lists any day, the peak may be
    understated. ``provisional`` means the figures are not on an invoice yet.
    """

    month: str
    unit: str
    complete: bool
    provisional: bool
    charges: list[DemandCharge]
    data_through: date | None = field(default=None, metadata=_opt_d("dataThrough"))
    missing_days: list[date] = field(
        default_factory=list, metadata=field_options(alias="missingDays")
    )
    capacity: float | None = None
    peak_anytime: DemandPeak | None = field(
        default=None, metadata=field_options(alias="peakAnytime")
    )
    headroom: float | None = None


@dataclass(frozen=True, kw_only=True)
class SpendTotals(DataClassDictMixin):
    """The sum of the day rows shown. Not a bill.

    **Unrated days are not in these figures**, and ``unrated_days`` says how many there
    are: the kWh and dollars cover priced days only. When every day is unrated, as on the
    first days of a month, the server sends 0; nothing is known yet, so the kWh and
    dollars are ``None`` here. A figure is also ``None`` when any row could not give it.
    Account charges are not included.
    """

    days: int
    estimated_days: int | None = field(default=None, metadata=field_options(alias="estimatedDays"))
    billed_days: int | None = field(default=None, metadata=field_options(alias="billedDays"))
    unrated_days: int | None = field(default=None, metadata=field_options(alias="unratedDays"))
    import_kwh: float | None = field(default=None, metadata=field_options(alias="importKwh"))
    export_kwh: float | None = field(default=None, metadata=field_options(alias="exportKwh"))
    ex_gst: MoneyLines | None = field(default=None, metadata=field_options(alias="exGst"))
    inc_gst: MoneyLines | None = field(default=None, metadata=field_options(alias="incGst"))

    @classmethod
    def __pre_deserialize__(cls, d: dict[Any, Any]) -> dict[Any, Any]:
        """Blank the zeros of a total with no priced day in it, on a copy."""
        if not d.get("days") or d.get("unratedDays") != d["days"]:
            return d
        return {**d, "importKwh": None, "exportKwh": None, "exGst": None, "incGst": None}


@dataclass(frozen=True, kw_only=True)
class Spend(DataClassDictMixin):
    """One ICP's money by day.

    ``demand`` is present only for a connection with a demand charge. ``from_`` is the
    JSON's ``from``.
    """

    icp: str
    from_: date = field(metadata=_d("from"))
    to: date = field(metadata=_d("to"))
    days: list[SpendDay]
    demand: SpendDemand | None = None
    gst_rate_percent: float | None = field(
        default=None, metadata=field_options(alias="gstRatePercent")
    )
    account_charges: list[SpendAccountCharge] = field(
        default_factory=list, metadata=field_options(alias="accountCharges")
    )
    totals: SpendTotals | None = None


# ---------------------------------------------------------------------- usage


@dataclass(frozen=True, kw_only=True)
class UsagePeriod(DataClassDictMixin):
    """One half hour of energy.

    ``day`` is a New Zealand date and ``trading_period`` counts half hours from its
    midnight: 1 to 48, or to 46 or 50 on the days the clocks change. For the instant it
    starts, take New Zealand midnight of ``day`` *as an instant* and add 30 minutes x
    (``trading_period`` - 1). Adding wall-clock hours is wrong on a clock-change day.

    Known ``quality`` values include ``ACTUAL`` and ``ESTIMATE``.
    """

    day: date = field(metadata=_d("day"))
    trading_period: int = field(metadata=field_options(alias="tradingPeriod"))
    import_kwh: float = field(metadata=field_options(alias="importKwh"))
    export_kwh: float = field(metadata=field_options(alias="exportKwh"))
    estimated: bool
    quality: str


@dataclass(frozen=True, kw_only=True)
class UsageDay(DataClassDictMixin):
    """One New Zealand day of energy."""

    day: date = field(metadata=_d("day"))
    import_kwh: float = field(metadata=field_options(alias="importKwh"))
    export_kwh: float = field(metadata=field_options(alias="exportKwh"))
    estimated: bool
    quality: str


@dataclass(frozen=True, kw_only=True)
class UsageChannelPeriod(DataClassDictMixin):
    """One half hour of one meter channel. See :class:`UsagePeriod` for the time."""

    day: date = field(metadata=_d("day"))
    trading_period: int = field(metadata=field_options(alias="tradingPeriod"))
    kwh: float
    estimated: bool
    quality: str


@dataclass(frozen=True, kw_only=True)
class UsageChannelDay(DataClassDictMixin):
    """One day of one meter channel."""

    day: date = field(metadata=_d("day"))
    kwh: float
    estimated: bool
    quality: str


@dataclass(frozen=True, kw_only=True)
class UsageChannel(DataClassDictMixin):
    """One meter channel's energy. ``flow_direction`` ``X`` is import, ``I`` export."""

    channel: int
    periods: list[UsageChannelPeriod]
    days: list[UsageChannelDay]
    meter_serial: str | None = field(default=None, metadata=field_options(alias="meterSerial"))
    register_content_code: str | None = field(
        default=None, metadata=field_options(alias="registerContentCode")
    )
    flow_direction: str | None = field(default=None, metadata=field_options(alias="flowDirection"))


@dataclass(frozen=True, kw_only=True)
class Usage(DataClassDictMixin):
    """One ICP's energy over a date range.

    By half hour, ``periods`` is filled and ``days`` is empty; by day, the other way
    round. A register-only ICP returns both empty. ``from_`` is the JSON's ``from``.
    """

    icp: str
    resolution: str
    from_: date = field(metadata=_d("from"))
    to: date = field(metadata=_d("to"))
    periods: list[UsagePeriod]
    days: list[UsageDay]
    channels: list[UsageChannel] = field(default_factory=list)


# ------------------------------------------------- balance, invoices, network


@dataclass(frozen=True, kw_only=True)
class BalanceAccount(DataClassDictMixin):
    """One account's balance, in dollars. Positive is owed, negative is in credit."""

    account_id: str = field(metadata=field_options(alias="accountId"))
    account_number: str = field(metadata=field_options(alias="accountNumber"))
    amount: float
    as_at: date = field(metadata=_d("asAt"))


@dataclass(frozen=True, kw_only=True)
class Balance(DataClassDictMixin):
    """What the customer owes on issued bills, in New Zealand dollars.

    Energy not yet billed is not in it.

    ``amount`` is positive when the customer owes money and negative when they are in
    credit. ``accounts`` may be empty.
    """

    as_at: date = field(metadata=_d("asAt"))
    amount: float
    accounts: list[BalanceAccount]


@dataclass(frozen=True, kw_only=True)
class Invoice(DataClassDictMixin):
    """The totals of one issued invoice.

    ``icp`` is set on a bill for one ICP and ``None`` on a combined bill.
    """

    invoice_number: str = field(metadata=field_options(alias="invoiceNumber"))
    account_number: str = field(metadata=field_options(alias="accountNumber"))
    issue_date: date = field(metadata=_d("issueDate"))
    period_start: date = field(metadata=_d("periodStart"))
    period_end: date = field(metadata=_d("periodEnd"))
    due_date: date = field(metadata=_d("dueDate"))
    charges_ex_gst: float = field(metadata=field_options(alias="chargesExGst"))
    gst: float
    charges_inc_gst: float = field(metadata=field_options(alias="chargesIncGst"))
    icp: str | None = None


@dataclass(frozen=True, kw_only=True)
class Invoices(DataClassDictMixin):
    """The latest issued invoices of the key owner's accounts, newest first.

    About a year of them, not the full history.
    """

    invoices: list[Invoice]


@dataclass(frozen=True, kw_only=True)
class OutagesContact(DataClassDictMixin):
    """Where a lines company takes outage reports. Any of these may be ``None``."""

    phone: str | None = None
    email: str | None = None
    website: str | None = None


@dataclass(frozen=True, kw_only=True)
class Network(DataClassDictMixin):
    """A lines company and its outage contacts."""

    code: str
    outages_contact: OutagesContact = field(metadata=field_options(alias="outagesContact"))
    name: str | None = None
