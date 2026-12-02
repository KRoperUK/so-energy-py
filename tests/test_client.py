from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web
from aresponses import ResponsesMockServer

from so_energy import (
    AccountLockedError,
    ApiError,
    AuthError,
    NotLoggedInError,
    SoEnergyClient,
)
from so_energy.client import REFRESH_COOKIE
from so_energy.const import APP_VERSION, ORIGIN, PLATFORM

FIXTURES = Path(__file__).parent / "fixtures"
TEST_HOST = "so.test"
TEST_BASE_URL = f"https://{TEST_HOST}"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
PAST = "2000-01-01T00:00:00Z"
FUTURE = "2099-01-01T00:00:00Z"

Handler = Callable[[web.Request], Awaitable[web.Response]]


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def _json(payload: Any, status: int = 200) -> web.Response:
    return web.json_response(payload, status=status)


def _error(code: str, status: int) -> web.Response:
    return _json({"message": "x", "errorCode": code, "fields": [], "causes": []}, status)


def _capture(captured: dict[str, Any], payload: Any, status: int = 200) -> Handler:
    async def handler(request: web.Request) -> web.Response:
        captured["headers"] = dict(request.headers)
        captured["body"] = await request.text()
        return _json(payload, status)

    return handler


@pytest.fixture
async def session() -> AsyncIterator[aiohttp.ClientSession]:
    # No cookie jar: the client must send the refresh cookie explicitly.
    async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar()) as client_session:
        yield client_session


@pytest.fixture
def client(session: aiohttp.ClientSession) -> SoEnergyClient:
    return SoEnergyClient("user@example.com", "pw", session=session, base_url=TEST_BASE_URL)


def _session_response(token: str, expiry: str, refresh_token: str | None) -> web.Response:
    resp = _json({"accessToken": token, "accessTokenExpiry": expiry, "sessionExpiry": FUTURE})
    if refresh_token is not None:
        resp.set_cookie(REFRESH_COOKIE, refresh_token, domain="so.test", httponly=True, secure=True)
    return resp


def _add_login(aresponses: ResponsesMockServer, expiry: str = FUTURE, refresh_token: str | None = "rt1") -> None:
    aresponses.add(TEST_HOST, LOGIN, "POST", _session_response("tok", expiry, refresh_token))


async def test_login_sends_app_headers_and_body(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    captured: dict[str, Any] = {}
    aresponses.add(
        TEST_HOST,
        LOGIN,
        "POST",
        _capture(captured, {"accessToken": "tok", "accessTokenExpiry": FUTURE, "sessionExpiry": FUTURE}),
    )
    await client.login()

    assert client.logged_in
    assert client.token_expiry == datetime(2099, 1, 1, tzinfo=UTC)
    assert captured["headers"]["x-platform"] == PLATFORM
    assert captured["headers"]["x-app-version"] == APP_VERSION
    assert captured["headers"]["Origin"] == ORIGIN
    assert "Authorization" not in captured["headers"]
    assert json.loads(captured["body"]) == {"email": "user@example.com", "password": "pw", "extendedSession": True}


async def test_login_rejected_raises_auth_error(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    aresponses.add(TEST_HOST, LOGIN, "POST", _error("invalidCredentials", 401))
    with pytest.raises(AuthError) as err:
        await client.login()
    assert not isinstance(err.value, AccountLockedError)
    assert err.value.code == "invalidCredentials"
    assert not client.logged_in


async def test_login_locked_raises_account_locked(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    aresponses.add(TEST_HOST, LOGIN, "POST", _error("accountLocked", 403))
    with pytest.raises(AccountLockedError):
        await client.login()


async def test_login_server_error_is_not_an_auth_error(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    aresponses.add(TEST_HOST, LOGIN, "POST", _error("999", 500))
    with pytest.raises(ApiError) as err:
        await client.login()
    assert err.value.code == "999"


async def test_login_without_token_raises(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    aresponses.add(TEST_HOST, LOGIN, "POST", _json({"accessTokenExpiry": FUTURE}))
    with pytest.raises(AuthError):
        await client.login()


async def test_data_call_before_login_raises(client: SoEnergyClient) -> None:
    with pytest.raises(NotLoggedInError):
        await client.customer()


async def test_expired_token_without_refresh_cookie_needs_login(
    client: SoEnergyClient, aresponses: ResponsesMockServer
) -> None:
    _add_login(aresponses, expiry=PAST, refresh_token=None)
    await client.login()
    assert not client.logged_in
    assert not client.can_refresh
    with pytest.raises(NotLoggedInError):
        await client.customer()


async def test_unparseable_expiry_trusts_the_token(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses, expiry="soon")
    await client.login()
    assert client.logged_in
    assert client.token_expiry is None


async def test_customer(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    captured: dict[str, Any] = {}
    aresponses.add(TEST_HOST, "/api/v1/customers/me", "GET", _capture(captured, _fixture("customer.json")))
    await client.login()
    customer = await client.customer()

    assert captured["headers"]["Authorization"] == "Bearer tok"
    assert customer.customer_id == 100001
    assert customer.account_ids == [200001, 200002]
    assert customer.default_account_id == 200002
    assert customer.first_name == "Alex"
    assert customer.email == "alex@example.com"
    # Personal data stays out of repr (and so out of logs).
    assert "Alex" not in repr(customer)
    assert "example.com" not in repr(customer)


@pytest.mark.parametrize(
    ("last_visited", "ids", "expected"),
    [(None, [7, 8], 7), (0, [7], 7), (None, [], None)],
)
def test_default_account_falls_back(last_visited: int | None, ids: list[int], expected: int | None) -> None:
    from so_energy import Customer

    customer = Customer.from_json({"customerID": 1, "accountIDs": ids, "accountIDLastVisited": last_visited})
    assert customer.default_account_id == expected


async def test_account(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, "/api/v1/accounts/200002", "GET", _json(_fixture("account.json")))
    await client.login()
    account = await client.account(200002)

    assert account.account_id == 200002
    assert account.balance == -12.34
    assert account.start_date == date(2026, 1, 1)
    assert account.close_date is None
    assert account.is_on_supply is True
    assert "S0000000" not in repr(account)


async def test_agreements(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, "/api/v1/accounts/200002/agreements", "GET", _json(_fixture("agreements.json")))
    await client.login()
    elec, gas = await client.agreements(200002)

    assert elec.fuel_type == "Electricity"
    assert elec.is_active is True
    assert elec.standing_charge_pence == 50.0
    assert elec.vat_rate == 0.05
    assert elec.start_date == datetime(2026, 1, 1, tzinfo=UTC)
    assert [(r.name, r.rate_pence, r.start_hour) for r in elec.rates] == [("standard", 25.0, None)]
    assert gas.fuel_type == "Gas"
    assert gas.starts_in_future is True
    assert gas.end_date is None


async def test_agreements_wrong_shape_raises(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, "/api/v1/accounts/1/agreements", "GET", _json({"not": "a list"}))
    await client.login()
    with pytest.raises(ApiError):
        await client.agreements(1)


async def test_payment_schedule(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(
        TEST_HOST, "/api/v2/accounts/200002/paymentScheduleDetails", "GET", _json(_fixture("payment_schedule.json"))
    )
    await client.login()
    schedule = await client.payment_schedule(200002)

    assert schedule.future is None
    assert schedule.current is not None
    assert schedule.current.next_payment_amount_pounds == 100.0
    assert schedule.current.next_payment_date == date(2026, 2, 1)
    assert schedule.current.payment_day_of_month == 1
    assert schedule.current.end_date is None


@pytest.mark.parametrize("status", [401, 403])
async def test_rejected_token_clears_session(
    client: SoEnergyClient, aresponses: ResponsesMockServer, status: int
) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, "/api/v1/customers/me", "GET", aresponses.Response(status=status))
    await client.login()
    with pytest.raises(NotLoggedInError) as err:
        await client.customer()
    assert err.value.code == str(status)
    assert not client.logged_in


async def test_server_error_raises_api_error(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, "/api/v1/accounts/1", "GET", _error("999", 500))
    await client.login()
    with pytest.raises(ApiError) as err:
        await client.account(1)
    assert err.value.code == "999"
    assert client.logged_in


async def test_non_object_response_raises(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, "/api/v1/customers/me", "GET", _json([1, 2]))
    await client.login()
    with pytest.raises(ApiError):
        await client.customer()


async def test_invalid_json_raises(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, "/api/v1/customers/me", "GET", aresponses.Response(text="<html>", status=200))
    await client.login()
    with pytest.raises(ApiError):
        await client.customer()


async def test_transport_error_raises_api_error(
    client: SoEnergyClient, session: aiohttp.ClientSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: Any, **kwargs: Any) -> Any:
        raise aiohttp.ClientConnectionError("down")

    monkeypatch.setattr(session, "request", boom)
    with pytest.raises(ApiError):
        await client.login()


async def test_logout_clears_token(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    captured: dict[str, Any] = {}
    aresponses.add(TEST_HOST, "/api/v1/auth/logout", "POST", _capture(captured, None))
    await client.login()
    await client.logout()

    assert captured["headers"]["Authorization"] == "Bearer tok"
    assert f"{REFRESH_COOKIE}=rt1" in captured["headers"]["Cookie"]
    assert not client.logged_in
    assert not client.can_refresh
    await client.logout()  # no-op once logged out


async def test_login_keeps_refresh_cookie(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    await client.login()
    assert client.can_refresh
    assert client.session_expiry == datetime(2099, 1, 1, tzinfo=UTC)


async def test_expired_token_is_refreshed_before_the_call(
    client: SoEnergyClient, aresponses: ResponsesMockServer
) -> None:
    _add_login(aresponses, expiry=PAST)
    refresh: dict[str, Any] = {}

    async def refresh_handler(request: web.Request) -> web.Response:
        refresh["headers"] = dict(request.headers)
        refresh["body"] = await request.text()
        return _session_response("tok2", FUTURE, "rt2")

    data_call: dict[str, Any] = {}
    aresponses.add(TEST_HOST, REFRESH, "POST", refresh_handler)
    aresponses.add(TEST_HOST, "/api/v1/customers/me", "GET", _capture(data_call, _fixture("customer.json")))
    await client.login()
    await client.customer()

    assert refresh["headers"]["Cookie"] == f"{REFRESH_COOKIE}=rt1"
    assert "Authorization" not in refresh["headers"]
    assert json.loads(refresh["body"]) == {"extendedSession": True}
    assert data_call["headers"]["Authorization"] == "Bearer tok2"
    assert client.logged_in
    # A rotated refresh cookie replaces the old one.
    assert client._refresh_token == "rt2"


async def test_refresh_keeps_cookie_when_not_rotated(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, REFRESH, "POST", _session_response("tok2", FUTURE, None))
    await client.login()
    await client.refresh()
    assert client._refresh_token == "rt1"


async def test_concurrent_calls_refresh_once(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses, expiry=PAST)
    aresponses.add(TEST_HOST, REFRESH, "POST", _session_response("tok2", FUTURE, "rt2"))
    for _ in range(2):
        aresponses.add(TEST_HOST, "/api/v1/customers/me", "GET", _json(_fixture("customer.json")))
    await client.login()
    await asyncio.gather(client.customer(), client.customer())
    aresponses.assert_plan_strictly_followed()


async def test_rejected_refresh_needs_login(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses, expiry=PAST)
    aresponses.add(TEST_HOST, REFRESH, "POST", _error("x", 401))
    await client.login()
    with pytest.raises(NotLoggedInError):
        await client.customer()
    assert not client.can_refresh


async def test_refresh_without_token_in_response_needs_login(
    client: SoEnergyClient, aresponses: ResponsesMockServer
) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, REFRESH, "POST", _json({}))
    await client.login()
    with pytest.raises(NotLoggedInError):
        await client.refresh()
    assert not client.logged_in


async def test_refresh_before_login_raises(client: SoEnergyClient) -> None:
    with pytest.raises(NotLoggedInError):
        await client.refresh()


async def test_refresh_server_error_keeps_session(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    _add_login(aresponses)
    aresponses.add(TEST_HOST, REFRESH, "POST", _error("999", 500))
    await client.login()
    with pytest.raises(ApiError):
        await client.refresh()
    assert client.can_refresh


async def test_expired_session_cannot_refresh(client: SoEnergyClient, aresponses: ResponsesMockServer) -> None:
    aresponses.add(
        TEST_HOST,
        LOGIN,
        "POST",
        _json({"accessToken": "tok", "accessTokenExpiry": PAST, "sessionExpiry": PAST}),
    )
    await client.login()
    client._refresh_token = "rt1"
    assert not client.can_refresh
    with pytest.raises(NotLoggedInError):
        await client.customer()


async def test_owned_session_is_closed() -> None:
    async with SoEnergyClient("a", "b", base_url=TEST_BASE_URL) as client:
        session = client._ensure_session()
    assert session.closed


async def test_injected_session_is_left_open(session: aiohttp.ClientSession) -> None:
    async with SoEnergyClient("a", "b", session=session):
        pass
    assert not session.closed
