"""The exception hierarchy the integration relies on to tell auth failures apart."""

import pytest

from so_energy import AuthError, NotLoggedInError, SoEnergyError


@pytest.mark.parametrize("exc", [AuthError, NotLoggedInError])
def test_errors_share_one_base(exc: type[SoEnergyError]) -> None:
    assert issubclass(exc, SoEnergyError)


def test_auth_error_is_not_a_session_error() -> None:
    # The integration re-logs in once on NotLoggedInError but must never retry an AuthError.
    assert not issubclass(AuthError, NotLoggedInError)
    assert not issubclass(NotLoggedInError, AuthError)
