# so-energy-py

> **Unofficial.** Not affiliated with or endorsed by So Energy. The API is
> reverse-engineered from the So Energy app and may change without notice.

Async Python client for the So Energy customer API, written for the
[So Energy Home Assistant integration](https://github.com/KRoperUK/so-energy-hass).

**Status: pre-alpha.** Login, the customer profile, account balance, tariff
agreements, the Direct Debit schedule, meters with their latest readings, and
half-hourly and daily usage all work against the live API (`docs/api-reference.md`).

## Install

```bash
pip install so-energy
```

## Usage

```python
import asyncio

from so_energy import SoEnergyClient


async def main() -> None:
    async with SoEnergyClient("you@example.com", "password") as so:
        await so.login()  # never retried: repeated failures lock the account
        customer = await so.customer()
        account_id = customer.default_account_id
        account = await so.account(account_id)  # balance in £, negative = in credit
        agreements = await so.agreements(account_id)  # per fuel: p/kWh and p/day, VAT included
        schedule = await so.payment_schedule(account_id)  # next Direct Debit
        await so.logout()


asyncio.run(main())
```

| Method | Returns |
| --- | --- |
| `customer()` | `Customer`: customer id, account ids, name, email |
| `account(id)` | `Account`: balance, supply start date, on-supply and closed flags |
| `agreements(id)` | `list[Agreement]`: tariff name, unit rates, standing charge, VAT rate, dates |
| `payment_schedule(id)` | `PaymentScheduleDetails`: current and future Direct Debit amounts and dates |
| `meters(id)` | `list[Meter]`: fuel, smart meter, read frequency, reading unit, registers with their latest readings |
| `energy_usage(id, start, end, granularity)` | `list[UsageSeries]`: one series per fuel and register, each with per-slot `kwh` and `cost_pence` |

`energy_usage` takes timezone-aware datetimes. So Energy's days are UK days, so
pass Europe/London midnights. The gateway rejects long ranges: `Granularity.HH`
works one day at a time and `Granularity.DAY` for about 60 days. Gas usage is in
kWh. Cost is unit rate × kWh with VAT included, and excludes the standing charge.

Errors: `AuthError` (and its subclass `AccountLockedError`) when the login is rejected,
which you must not retry. `NotLoggedInError` when the token is missing, expired or
rejected; log in again once. `ApiError` for anything else.

The access token lasts about an hour. Login also keeps the session's refresh cookie,
and data calls refresh an expired token automatically, so one login lasts the
session (about six months). When the refresh is rejected you get `NotLoggedInError`;
log in again.

Personal fields (name, email, account number) are excluded from the models' `repr`.
Don't log them.

`demo.py` runs a live check using `SO_ENERGY_EMAIL` and `SO_ENERGY_PASSWORD` from
the environment.

## Development

```bash
uv venv
uv pip install -e ".[dev]"
pre-commit install
pre-commit run --all-files
pytest --cov=src/so_energy
```

## License

MIT
