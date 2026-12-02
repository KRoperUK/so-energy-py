"""Async client for the So Energy customer API gateway.

Reverse-engineered from the So Energy Android app (``energy.so.app``), which is a
WebView over the same frontend as the web account. Login is email + password and
returns a short-lived bearer token (about an hour); data calls carry it as
``Authorization: Bearer``. See ``docs/api-reference.md``.

WARNING: repeated failed logins lock the account (``accountLocked``, 5 minutes
per the app). This client never retries ``login()``. Do not loop on
:class:`AuthError`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import TracebackType
from typing import Any

from aiohttp import ClientError as AiohttpClientError
from aiohttp import ClientSession

from .const import APP_VERSION, BASE_URL, ORIGIN, PLATFORM
from .exceptions import AccountLockedError, ApiError, AuthError, NotLoggedInError
from .models import Account, Agreement, Customer, PaymentScheduleDetails

LOGIN_PATH = "/api/v1/auth/login"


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

    @property
    def logged_in(self) -> bool:
        """True while the access token exists and has not passed its expiry."""
        if self._token is None:
            return False
        return self._token_expiry is None or datetime.now(UTC) < self._token_expiry

    @property
    def token_expiry(self) -> datetime | None:
        return self._token_expiry

    async def login(self) -> None:
        """Exchange email + password for an access token.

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
        self._token = token
        expiry = data.get("accessTokenExpiry")
        try:
            self._token_expiry = datetime.fromisoformat(expiry) if isinstance(expiry, str) else None
        except ValueError:
            self._token_expiry = None

    async def logout(self) -> None:
        if self._token is None:
            return
        try:
            await self._send("POST", "/api/v1/auth/logout")
        finally:
            self._token = None
            self._token_expiry = None

    async def customer(self) -> Customer:
        """The login's profile and the ids of its accounts."""
        return Customer.from_json(await self._request("GET", "/api/v1/customers/me"))

    async def account(self, account_id: int) -> Account:
        return Account.from_json(await self._request("GET", f"/api/v1/accounts/{account_id}"))

    async def agreements(self, account_id: int) -> list[Agreement]:
        """The account's tariff agreements: one per fuel, including ones that start in future."""
        data = await self._send("GET", f"/api/v1/accounts/{account_id}/agreements")
        if not isinstance(data, list):
            raise ApiError("Expected a JSON list of agreements.")
        return [Agreement.from_json(a) for a in data]

    async def payment_schedule(self, account_id: int) -> PaymentScheduleDetails:
        """The current (and any future) Direct Debit schedule."""
        return PaymentScheduleDetails.from_json(
            await self._request("GET", f"/api/v2/accounts/{account_id}/paymentScheduleDetails")
        )

    # -- internals -----------------------------------------------------------

    def _ensure_session(self) -> ClientSession:
        if self._session is None:
            self._session = ClientSession()
        return self._session

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        """Send a request whose response must be a JSON object."""
        body = await self._send(method, path, **kwargs)
        if not isinstance(body, dict):
            raise ApiError(f"Expected a JSON object from {path}")
        return body

    async def _send(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        authed: bool = True,
    ) -> Any:
        headers = {"x-platform": PLATFORM, "x-app-version": APP_VERSION, "Origin": ORIGIN}
        if authed:
            if not self.logged_in:
                raise NotLoggedInError("Call login() first; the access token is missing or expired.")
            headers["Authorization"] = f"Bearer {self._token}"

        session = self._ensure_session()
        try:
            async with session.request(method, f"{self._base_url}{path}", headers=headers, json=json) as resp:
                if resp.status >= 400:
                    error_code = await _error_code(resp)
                    self._raise_for_status(path, resp.status, error_code)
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
        elif status in (401, 403):
            # Token rejected on a data call. Clear it; the caller logs in again ONCE.
            self._token = None
            self._token_expiry = None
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
