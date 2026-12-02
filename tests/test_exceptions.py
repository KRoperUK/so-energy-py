"""The exception hierarchy the integration relies on to tell auth failures apart."""

import pytest

from so_energy import AccountLockedError, ApiError, AuthError, NotLoggedInError, SoEnergyError


@pytest.mark.parametrize("exc", [AuthError, AccountLockedError, NotLoggedInError, ApiError])
def test_errors_share_one_base(exc: type[SoEnergyError]) -> None:
    assert issubclass(exc, SoEnergyError)


def test_auth_error_is_not_a_session_error() -> None:
    # The integration re-logs in once on NotLoggedInError but must never retry an AuthError.
    assert not issubclass(AuthError, NotLoggedInError)
    assert not issubclass(NotLoggedInError, AuthError)


def test_locked_is_an_auth_error() -> None:
    # A lock must take the same never-retry path as bad credentials.
    assert issubclass(AccountLockedError, AuthError)


def test_code_is_kept() -> None:
    assert ApiError("x", code="999").code == "999"
    assert SoEnergyError("x").code is None
