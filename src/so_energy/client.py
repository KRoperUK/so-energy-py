"""Async client for the So Energy customer API gateway.

Reverse-engineered from the So Energy Android app (``energy.so.app``), which is a
WebView over the same frontend as the web account. Login is email + password and
returns a short-lived bearer token (about an hour); data calls carry it as
``Authorization: Bearer``. Login also sets an ``auth_refresh_token`` cookie that
lasts about six months; the client keeps it and refreshes the access token with
it when the token expires, so one login lasts the whole session. See
``docs/api-reference.md``.

WARNING: repeated failed logins lock the account (``accountLocked``, 5 minutes
per the app). This client never retries ``login()``. Do not loop on
:class:`AuthError`.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import TracebackType
from typing import Any
from urllib.parse import urlencode

from aiohttp import ClientError as AiohttpClientError
from aiohttp import ClientSession

from .const import APP_VERSION, BASE_URL, ORIGIN, PLATFORM
from .exceptions import AccountLockedError, ApiError, AuthError, NotLoggedInError
from .models import Account, Agreement, Customer, Granularity, Meter, PaymentScheduleDetails, UsageSeries

LOGIN_PATH = "/api/v1/auth/login"
REFRESH_PATH = "/api/v1/auth/refresh"
LOGOUT_PATH = "/api/v1/auth/logout"
REFRESH_COOKIE = "auth_refresh_token"


class SoEnergyClient:
    """Talks to the So Energy gateway for one login.

    Pass a shared ``aiohttp.ClientSession`` (an HA integration should use
    ``async_get_clientsession(hass)``). If omitted, the client creates and owns
    one, closed by :meth:`close` or the context manager.

    Usage::

        async with SoEnergyClient(email, password) as so:
            await so.login()
            customer = await so.customer()
            account = await so.account(customer.default_account_id)
    """

    def __init__(
        self,
        email: str,
        password: str,
        *,
        session: ClientSession | None = None,
        base_url: str = BASE_URL,
    ) -> None:
        self._email = email
        self._password = password
        self._base_url = base_url.rstrip("/")
        self._session = session
        self._owns_session = session is None
        self._token: str | None = None
        self._token_expiry: datetime | None = None
        self._refresh_token: str | None = None
        self._session_expiry: datetime | None = None
        self._refresh_lock = asyncio.Lock()

    @property
    def logged_in(self) -> bool:
        """True while the access token exists and has not passed its expiry."""
        if self._token is None:
            return False
        return self._token_expiry is None or datetime.now(UTC) < self._token_expiry

    @property
    def can_refresh(self) -> bool:
        """True while a refresh token is held and the session has not passed its expiry."""
        if self._refresh_token is None:
            return False
        return self._session_expiry is None or datetime.now(UTC) < self._session_expiry

    @property
    def token_expiry(self) -> datetime | None:
        return self._token_expiry

    @property
    def session_expiry(self) -> datetime | None:
        return self._session_expiry

    async def login(self) -> None:
        """Exchange email + password for an access token and a refresh cookie.

        Raises :class:`AuthError` (or :class:`AccountLockedError`) when rejected.
        Do NOT retry.
        """
        data = await self._request(
            "POST",
            LOGIN_PATH,
            json={"email": self._email, "password": self._password, "extendedSession": True},
            authed=False,
        )
        token = data.get("accessToken")
        if not isinstance(token, str) or not token:
            raise AuthError("Login response contained no accessToken.")
        self._set_session(token, data)

    async def refresh(self) -> None:
        """Get a fresh access token with the refresh cookie from :meth:`login`.

        Raises :class:`NotLoggedInError` when there is nothing to refresh with or
        the gateway rejects it; the caller then logs in again, once. Data calls
        refresh automatically, so callers rarely need this.
        """
        refresh_token = self._refresh_token
        if refresh_token is None or not self.can_refresh:
            self._clear_session()
            raise NotLoggedInError("No usable refresh token; log in again.")
        data = await self._request(
            "POST",
            REFRESH_PATH,
            json={"extendedSession": True},
            authed=False,
            cookies={REFRESH_COOKIE: refresh_token},
        )
        token = data.get("accessToken")
        if not isinstance(token, str) or not token:
            self._clear_session()
            raise NotLoggedInError("Refresh response contained no accessToken; log in again.")
        self._set_session(token, data)

    async def logout(self) -> None:
        if self._token is None:
            return
        cookies = {REFRESH_COOKIE: self._refresh_token} if self._refresh_token else None
        try:
            # Without the refresh cookie the gateway answers logout with a 500.
            await self._send("POST", LOGOUT_PATH, cookies=cookies)
        finally:
            self._clear_session()

    async def customer(self) -> Customer:
        """The login's profile and the ids of its accounts."""
        return Customer.from_json(await self._request("GET", "/api/v1/customers/me"))

    async def account(self, account_id: int) -> Account:
        return Account.from_json(await self._request("GET", f"/api/v1/accounts/{account_id}"))

    async def agreements(self, account_id: int) -> list[Agreement]:
        """The account's tariff agreements: one per fuel, including ones that start in future."""
        return [Agreement.from_json(a) for a in await self._list(f"/api/v1/accounts/{account_id}/agreements")]

    async def payment_schedule(self, account_id: int) -> PaymentScheduleDetails:
        """The current (and any future) Direct Debit schedule."""
        return PaymentScheduleDetails.from_json(
            await self._request("GET", f"/api/v2/accounts/{account_id}/paymentScheduleDetails")
        )

    async def meters(self, account_id: int) -> list[Meter]:
        """The account's meters and their latest readings."""
        return [Meter.from_json(m) for m in await self._list(f"/api/v1/accounts/{account_id}/meters")]

    async def energy_usage(
        self, account_id: int, start: datetime, end: datetime, granularity: Granularity
    ) -> list[UsageSeries]:
        """Smart-meter consumption and cost per slot in ``[start, end)``, one series per fuel and rate.

        ``start`` and ``end`` must be timezone-aware. The gateway rejects long
        ranges with a 500 (``ApiError``): half-hourly (``HH``) works for one day
        at a time and ``DAY`` for about 60 days. Slots without data have
        ``kwh=None``; settled data lags by a day or more.
        """
        query = urlencode({"fromDate": _iso(start), "toDate": _iso(end), "granularity": granularity.value})
        data = await self._list(f"/api/v2/accounts/{account_id}/energyUsage?{query}")
        return [UsageSeries.from_json(s) for s in data]

    # -- internals -----------------------------------------------------------

    def _ensure_session(self) -> ClientSession:
        if self._session is None:
            self._session = ClientSession()
        return self._session

    def _set_session(self, token: str, data: dict[str, Any]) -> None:
        self._token = token
        self._token_expiry = _parse_datetime(data.get("accessTokenExpiry"))
        self._session_expiry = _parse_datetime(data.get("sessionExpiry"))

    def _clear_session(self) -> None:
        self._token = None
        self._token_expiry = None
        self._refresh_token = None
        self._session_expiry = None

    async def _ensure_token(self) -> None:
        """Refresh an expired access token once, shared by concurrent callers."""
        if self.logged_in:
            return
        async with self._refresh_lock:
            if self.logged_in:  # another caller refreshed while we waited
                return
            if self._token is None or not self.can_refresh:
                raise NotLoggedInError("Call login() first; the access token is missing or expired.")
            await self.refresh()

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        """Send a request whose response must be a JSON object."""
        body = await self._send(method, path, **kwargs)
        if not isinstance(body, dict):
            raise ApiError(f"Expected a JSON object from {path}")
        return body

    async def _list(self, path: str) -> list[dict[str, Any]]:
        """GET a JSON list of objects."""
        body = await self._send("GET", path)
        if not isinstance(body, list) or not all(isinstance(x, dict) for x in body):
            raise ApiError(f"Expected a JSON list from {path.split('?')[0]}")
        return body

    async def _send(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        authed: bool = True,
        cookies: dict[str, str] | None = None,
    ) -> Any:
        headers = {"x-platform": PLATFORM, "x-app-version": APP_VERSION, "Origin": ORIGIN}
        if authed:
            await self._ensure_token()
            headers["Authorization"] = f"Bearer {self._token}"

        session = self._ensure_session()
        try:
            # Request-level cookies override the session's jar, which an injected
            # (shared) session may hold for another login.
            async with session.request(
                method, f"{self._base_url}{path}", headers=headers, json=json, cookies=cookies
            ) as resp:
                if resp.status >= 400:
                    error_code = await _error_code(resp)
                    self._raise_for_status(path, resp.status, error_code)
                refresh_cookie = resp.cookies.get(REFRESH_COOKIE)
                if refresh_cookie is not None and refresh_cookie.value:
                    self._refresh_token = refresh_cookie.value
                if resp.content_length == 0:
                    return None
                return await resp.json(content_type=None)
        except AiohttpClientError as err:
            raise ApiError(f"Request to {path} failed: {err}") from err
        except ValueError as err:  # invalid JSON
            raise ApiError(f"Invalid JSON from {path}") from err

    def _raise_for_status(self, path: str, status: int, error_code: str | None) -> None:
        code = error_code or str(status)
        if path == LOGIN_PATH:
            if error_code == "accountLocked":
                raise AccountLockedError("So Energy has locked this account after too many failed logins.", code=code)
            if 400 <= status < 500:
                raise AuthError("Login rejected by So Energy (check email and password).", code=code)
        elif path == REFRESH_PATH:
            if 400 <= status < 500:
                self._clear_session()
                raise NotLoggedInError(f"Refresh rejected (HTTP {status}); log in again.", code=code)
        elif status in (401, 403):
            # Token rejected on a data call. Clear it; the caller logs in again ONCE.
            self._clear_session()
            raise NotLoggedInError(f"Access token rejected (HTTP {status}); log in again.", code=code)
        raise ApiError(f"HTTP {status} from {path}", code=code)

    async def close(self) -> None:
        if self._owns_session and self._session is not None:
            await self._session.close()
            self._session = None

    async def __aenter__(self) -> SoEnergyClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()


async def _error_code(resp: Any) -> str | None:
    """The gateway's ``errorCode`` from an error body, if it sent one."""
    try:
        body = await resp.json(content_type=None)
    except (ValueError, AiohttpClientError):
        return None
    code = body.get("errorCode") if isinstance(body, dict) else None
    return str(code) if code is not None else None


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _iso(value: datetime) -> str:
    """A UTC instant in the app's format (JavaScript ``toISOString``): ``2026-01-01T00:00:00.000Z``."""
    if value.tzinfo is None:
        raise ValueError("energy_usage needs timezone-aware datetimes")
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
