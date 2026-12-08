"""Quick manual check against a real account.

Reads credentials from the environment so nothing is committed:

    SO_ENERGY_EMAIL=you@example.com SO_ENERGY_PASSWORD=... python demo.py

Logs in once. Repeated failed logins lock the account for 5 minutes.
Prints no personal data (names, emails, account numbers, addresses).
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from so_energy import Granularity, SoEnergyClient

UK = ZoneInfo("Europe/London")


async def main() -> None:
    email = os.environ["SO_ENERGY_EMAIL"]
    password = os.environ["SO_ENERGY_PASSWORD"]

    async with SoEnergyClient(email, password) as so:
        await so.login()
        try:
            customer = await so.customer()
            print(f"accounts: {len(customer.account_ids)}")
            account_id = customer.default_account_id
            if account_id is None:
                return
            account = await so.account(account_id)
            print(f"balance: £{account.balance} (negative = in credit), on supply: {account.is_on_supply}")
            for agreement in await so.agreements(account_id):
                rates = ", ".join(f"{r.name} {r.rate_pence}p/kWh" for r in agreement.rates)
                print(
                    f"{agreement.fuel_type}: {agreement.display_name}, {rates}, "
                    f"standing {agreement.standing_charge_pence}p/day, active: {agreement.is_active}"
                )
            schedule = await so.payment_schedule(account_id)
            if schedule.current:
                print(
                    f"next payment: £{schedule.current.next_payment_amount_pounds} "
                    f"on {schedule.current.next_payment_date}"
                )
            # Yesterday, by UK day boundaries. Settled data can lag a day or more.
            today = datetime.now(UK).replace(hour=0, minute=0, second=0, microsecond=0)
            for series in await so.energy_usage(account_id, today - timedelta(days=1), today, Granularity.DAY):
                for value in series.values:
                    print(f"{series.fuel_type} {value.start.date()}: {value.kwh} kWh, {value.cost_pence}p")
        finally:
            await so.logout()


if __name__ == "__main__":
    asyncio.run(main())
