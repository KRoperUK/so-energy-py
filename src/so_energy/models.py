"""Typed models for So Energy API responses.

Field coverage is deliberately partial. Every field here was seen in a live
response (see ``docs/api-reference.md``). Fields holding personal data are kept
out of ``repr`` so they don't end up in logs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any


def _date(value: Any) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


@dataclass(frozen=True)
class Customer:
    """``GET /api/v1/customers/me``: the login's profile and its accounts."""

    customer_id: int
    account_ids: list[int]
    account_id_last_visited: int | None
    first_name: str | None = field(repr=False)
    last_name: str | None = field(repr=False)
    email: str | None = field(repr=False)

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Customer:
        return cls(
            customer_id=d["customerID"],
            account_ids=list(d.get("accountIDs") or []),
            account_id_last_visited=d.get("accountIDLastVisited"),
            first_name=d.get("firstName"),
            last_name=d.get("lastName"),
            email=d.get("email"),
        )

    @property
    def default_account_id(self) -> int | None:
        """The account the app opens on: the last visited one, else the first."""
        if self.account_id_last_visited:
            return self.account_id_last_visited
        return self.account_ids[0] if self.account_ids else None


@dataclass(frozen=True)
class Account:
    """``GET /api/v1/accounts/{id}``."""

    account_id: int
    account_number: str | None = field(repr=False)
    # Pounds. Negative means in credit (the app shows "in credit" when < 0).
    balance: float | None
    start_date: date | None
    close_date: date | None
    is_on_supply: bool | None
    is_closed: bool | None
    is_terminating: bool | None

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Account:
        return cls(
            account_id=d["accountID"],
            account_number=d.get("accountNumber"),
            balance=d.get("balance"),
            start_date=_date(d.get("startDate")),
            close_date=_date(d.get("closeDate")),
            is_on_supply=d.get("isOnSupply"),
            is_closed=d.get("isClosed"),
            is_terminating=d.get("isTerminating"),
        )


@dataclass(frozen=True)
class TariffRate:
    name: str | None  # e.g. "standard"
    rate_pence: float | None  # p/kWh, VAT included
    start_hour: int | None
    end_hour: int | None

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> TariffRate:
        return cls(
            name=d.get("name"),
            rate_pence=d.get("rateInPence"),
            start_hour=d.get("startHour"),
            end_hour=d.get("endHour"),
        )


@dataclass(frozen=True)
class Agreement:
    """One entry of ``GET /api/v1/accounts/{id}/agreements``: a fuel's tariff."""

    agreement_id: int
    meterpoint_id: int | None
    fuel_type: str | None  # "Electricity" or "Gas"
    display_name: str | None
    tariff_name: str | None
    product_code: str | None
    is_active: bool | None  # False until the supply starts
    starts_in_future: bool | None
    start_date: datetime | None
    end_date: datetime | None  # None = monthly rolling
    vat_rate: float | None  # fraction, 0.05 = 5%
    standing_charge_pence: float | None  # p/day, VAT included
    rates: list[TariffRate]
    is_variable: bool | None
    duration_months: int | None
    early_termination_charge_pounds: float | None
    cost_per_year_pounds: float | None
    cost_per_month_pounds: float | None

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Agreement:
        return cls(
            agreement_id=d["agreementID"],
            meterpoint_id=d.get("meterpointID"),
            fuel_type=d.get("fuelType"),
            display_name=d.get("displayName"),
            tariff_name=d.get("tariffName"),
            product_code=d.get("productCode"),
            is_active=d.get("isActive"),
            starts_in_future=d.get("startsInFuture"),
            start_date=_datetime(d.get("startDate")),
            end_date=_datetime(d.get("endDate")),
            vat_rate=d.get("vatRate"),
            standing_charge_pence=d.get("tariffStandingRateInPence"),
            rates=[TariffRate.from_json(r) for r in d.get("tariffRates") or []],
            is_variable=d.get("isTariffVariable"),
            duration_months=d.get("tariffDurationInMonths"),
            early_termination_charge_pounds=d.get("tariffEarlyTerminationChargeInPounds"),
            cost_per_year_pounds=d.get("costPerYearInPounds"),
            cost_per_month_pounds=d.get("costPerMonthInPounds"),
        )


@dataclass(frozen=True)
class PaymentSchedule:
    """A Direct Debit schedule (``currentSchedule`` / ``futureSchedule``)."""

    start_date: date | None
    end_date: date | None
    is_seasonal: bool | None
    payment_day_of_month: int | None
    next_payment_amount_pounds: float | None
    next_payment_date: date | None
    equal_payment_amount_pounds: float | None
    summer_payment_amount_pounds: float | None
    winter_payment_amount_pounds: float | None

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> PaymentSchedule:
        amounts = d.get("paymentAmount") or {}
        return cls(
            start_date=_date(d.get("startDate")),
            end_date=_date(d.get("endDate")),
            is_seasonal=d.get("isSeasonal"),
            payment_day_of_month=d.get("paymentDayOfTheMonth"),
            next_payment_amount_pounds=d.get("nextPaymentAmountInPounds"),
            next_payment_date=_date(d.get("nextPaymentDate")),
            equal_payment_amount_pounds=amounts.get("equalPaymentAmountInPounds"),
            summer_payment_amount_pounds=amounts.get("summerPaymentAmountInPounds"),
            winter_payment_amount_pounds=amounts.get("winterPaymentAmountInPounds"),
        )


@dataclass(frozen=True)
class PaymentScheduleDetails:
    """``GET /api/v2/accounts/{id}/paymentScheduleDetails``."""

    current: PaymentSchedule | None
    future: PaymentSchedule | None

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> PaymentScheduleDetails:
        current, future = d.get("currentSchedule"), d.get("futureSchedule")
        return cls(
            current=PaymentSchedule.from_json(current) if current else None,
            future=PaymentSchedule.from_json(future) if future else None,
        )
