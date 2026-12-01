"""Exceptions raised by the client.

Kept free of Home Assistant so the integration can map them itself:
``AuthError`` to ``ConfigEntryAuthFailed``, anything else to ``UpdateFailed``.
"""


class SoEnergyError(Exception):
    """Base class for every error this library raises."""


class AuthError(SoEnergyError):
    """The service rejected the credentials. Never retry automatically."""


class NotLoggedInError(SoEnergyError):
    """A data call was made without a valid token, or the token expired."""
