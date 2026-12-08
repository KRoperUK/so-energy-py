"""Meters and energy usage."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web
from aresponses import ResponsesMockServer

from so_energy import ApiError, Granularity, SoEnergyClient

FIXTURES = Path(__file__).parent / "fixtures"
HOST = "so.test"
FUTURE = "2099-01-01T00:00:00Z"


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


@pytest.fixture
async def client() -> AsyncIterator[SoEnergyClient]:
    async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar()) as session:
        yield SoEnergyClient("user@example.com", "pw", session=session, base_url=f"https://{HOST}")


@pytest.fixture
async def logged_in(client: SoEnergyClient, aresponses: ResponsesMockServer) -> SoEnergyClient:
    aresponses.add(
        HOST,
        "/api/v1/auth/login",
        "POST",
        web.json_response({"accessToken": "tok", "accessTokenExpiry": FUTURE, "sessionExpiry": FUTURE}),
    )
    await client.login()
    return client


async def test_meters(logged_in: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    aresponses.add(HOST, "/api/v1/accounts/7/meters", "GET", web.json_response(_fixture("meters.json")))
    gas, elec = await logged_in.meters(7)

    assert (gas.is_gas, gas.unit, gas.read_frequency, gas.is_smart_meter) == (True, "m3", "HALF_HOURLY", True)
    assert gas.supply_start_date == date(2026, 1, 1)
    (register,) = gas.registers
    assert register.rate_name == "standard"
    assert register.last_smart_reading is not None
    assert register.last_smart_reading.value == 1234.5
    assert register.last_smart_reading.reading_date == datetime(2026, 1, 2, tzinfo=UTC)
    assert register.last_smart_reading.submitted_date is None
    assert elec.is_electricity and elec.unit == "kWh"
    assert elec.registers[0].last_smart_reading is None
    # Identifiers the API returns are not kept at all.
    for secret in ("0000000000", "G0000000000000", "00X0000000", "E000000"):
        assert secret not in repr(gas) + repr(elec)


async def test_energy_usage_query_and_parsing(logged_in: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    seen: dict[str, Any] = {}

    async def handler(request: web.Request) -> web.Response:
        seen["query"] = dict(request.query)
        seen["auth"] = request.headers["Authorization"]
        return web.json_response(_fixture("energy_usage_hh.json"))

    aresponses.add(HOST, "/api/v2/accounts/7/energyUsage", "GET", handler, match_querystring=False)
    london = timezone(timedelta(hours=1))  # a BST-style offset, to prove the UTC conversion
    gas, elec = await logged_in.energy_usage(
        7, datetime(2026, 6, 1, tzinfo=london), datetime(2026, 6, 2, tzinfo=london), Granularity.HH
    )

    assert seen["query"] == {
        "fromDate": "2026-05-31T23:00:00.000Z",
        "toDate": "2026-06-01T23:00:00.000Z",
        "granularity": "HH",
    }
    assert seen["auth"] == "Bearer tok"
    assert (gas.fuel_type, gas.rate_name, gas.meterpoint_id, gas.register_id) == ("GAS", "Standard", 400002, 500002)
    assert [v.kwh for v in gas.values] == [None, None]
    assert elec.fuel_type == "ELECTRICITY"
    slot = elec.values[1]
    assert (slot.start, slot.end) == (datetime(2026, 1, 5, 0, 30, tzinfo=UTC), datetime(2026, 1, 5, 1, tzinfo=UTC))
    assert (slot.kwh, slot.cost_pence) == (0.5, 12.5)


async def test_energy_usage_needs_aware_datetimes(logged_in: SoEnergyClient) -> None:
    with pytest.raises(ValueError):
        await logged_in.energy_usage(7, datetime(2026, 1, 1), datetime(2026, 1, 2), Granularity.DAY)


async def test_energy_usage_range_rejected(logged_in: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    # What the gateway does with an HH range over a day.
    aresponses.add(
        HOST,
        "/api/v2/accounts/7/energyUsage",
        "GET",
        web.json_response({"errorCode": "999", "message": "x"}, status=500),
        match_querystring=False,
    )
    start = datetime(2026, 1, 1, tzinfo=UTC)
    with pytest.raises(ApiError) as err:
        await logged_in.energy_usage(7, start, start + timedelta(days=3), Granularity.HH)
    assert err.value.code == "999"


@pytest.mark.parametrize(
    "payload",
    [
        {"not": "a list"},
        [1, 2],
        [{"fuelType": "GAS", "values": [{"startDate": None, "endDate": "2026-01-01T00:30:00Z", "kwh": 1}]}],
    ],
)
async def test_energy_usage_bad_shape(logged_in: SoEnergyClient, aresponses: ResponsesMockServer, payload: Any) -> None:
    aresponses.add(HOST, "/api/v2/accounts/7/energyUsage", "GET", web.json_response(payload), match_querystring=False)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    with pytest.raises(ApiError):
        await logged_in.energy_usage(7, start, start + timedelta(days=1), Granularity.DAY)
