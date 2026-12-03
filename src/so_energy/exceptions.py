"""Exceptions raised by the client.

Kept free of Home Assistant so the integration can map them itself:
``AuthError`` to ``ConfigEntryAuthFailed``, anything else to ``UpdateFailed``.
"""

from __future__ import annotations


class SoEnergyError(Exception):
    """Base class for every error this library raises.

    ``code`` is the gateway's ``errorCode`` when it sent one, else the HTTP status.
    """

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


class AuthError(SoEnergyError):
    """The service rejected the credentials. Never retry automatically."""


class AccountLockedError(AuthError):
    """Too many failed logins (``accountLocked``). The app says the lock lasts 5 minutes."""


class NotLoggedInError(SoEnergyError):
    """A data call was made without a valid token, or the token expired."""


class ApiError(SoEnergyError):
    """Any other failure: an HTTP error, a transport error or an unexpected response shape."""
