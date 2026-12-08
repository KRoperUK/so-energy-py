"""Async client for the So Energy customer API (unofficial, reverse-engineered)."""

from .client import SoEnergyClient
from .const import BASE_URL
from .exceptions import AccountLockedError, ApiError, AuthError, NotLoggedInError, SoEnergyError
from .models import (
    Account,
    Agreement,
    Customer,
    Granularity,
    Meter,
    MeterReading,
    PaymentSchedule,
    PaymentScheduleDetails,
    Register,
    TariffRate,
    UsageSeries,
    UsageValue,
)

__all__ = [
    "BASE_URL",
    "Account",
    "AccountLockedError",
    "Agreement",
    "ApiError",
    "AuthError",
    "Customer",
    "Granularity",
    "Meter",
    "MeterReading",
    "NotLoggedInError",
    "PaymentSchedule",
    "PaymentScheduleDetails",
    "Register",
    "SoEnergyClient",
    "SoEnergyError",
    "TariffRate",
    "UsageSeries",
    "UsageValue",
]
