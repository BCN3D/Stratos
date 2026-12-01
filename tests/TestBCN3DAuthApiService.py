# Cura is released under the terms of the LGPLv3 or higher.

from unittest.mock import MagicMock, patch

import pytest
from requests.exceptions import ConnectTimeout, ReadTimeout, Timeout

from UM.Preferences import Preferences
from plugins.BCN3DApi.AuthApiService import AuthApiService


@pytest.fixture()
def auth_service():
    preferences = Preferences()
    application = MagicMock()
    application.getPreferences.return_value = preferences
    with patch("plugins.BCN3DApi.AuthApiService.Application.getInstance", return_value=application):
        service = AuthApiService()
    service.api_url = "https://cloud.example"
    service.client_id = "test-client"
    service.scope = "test-scope"
    service._session_manager = MagicMock()
    return service


@pytest.mark.parametrize("method", ["signIn", "refresh"])
@pytest.mark.parametrize("timeout, expected", [(None, 15), (1, 1), ("60", 60), (300, 300)])
def test_authentication_timeout(auth_service, method, timeout, expected):
    if timeout is not None:
        auth_service._preferences.setValue(AuthApiService.TIMEOUT_PREFERENCE, timeout)
    response = MagicMock(status_code=200)
    response.json.return_value = {"access_token": "test-token"}
    with patch("plugins.BCN3DApi.AuthApiService.requests.post", return_value=response) as post, \
            patch("plugins.BCN3DApi.AuthApiService.Message"), \
            patch.object(auth_service, "getCurrentUser"):
        if method == "signIn":
            assert auth_service.signIn("test@example.com", "test-password") == 200
        else:
            auth_service.refresh()
    assert post.call_args.kwargs["timeout"] == expected
    assert post.call_args.kwargs["verify"] is True
    auth_service._session_manager.setOuathToken.assert_called_once_with(response.json.return_value)


@pytest.mark.parametrize("value", [None, "", "invalid", "1.5", 0, -1, 301, float("inf")])
def test_invalid_timeout_uses_default(auth_service, value):
    auth_service._preferences.setValue(AuthApiService.TIMEOUT_PREFERENCE, value)
    assert auth_service._getTimeout() == 15


def test_timeout_changes_apply_without_recreating_service(auth_service):
    assert auth_service._getTimeout() == 15
    auth_service._preferences.setValue(AuthApiService.TIMEOUT_PREFERENCE, 60)
    assert auth_service._getTimeout() == 60
    auth_service._preferences.resetPreference(AuthApiService.TIMEOUT_PREFERENCE)
    assert auth_service._getTimeout() == 15


def test_timeout_preference_survives_restart(auth_service, tmp_path):
    path = str(tmp_path / "preferences.cfg")
    auth_service._preferences.setValue(AuthApiService.TIMEOUT_PREFERENCE, 60)
    auth_service._preferences.writeToFile(path)
    preferences = Preferences()
    preferences.readFromFile(path)
    preferences.addPreference(AuthApiService.TIMEOUT_PREFERENCE, AuthApiService.DEFAULT_TIMEOUT)
    assert int(preferences.getValue(AuthApiService.TIMEOUT_PREFERENCE)) == 60


@pytest.mark.parametrize("error", [ConnectTimeout(), ReadTimeout(), Timeout()])
def test_sign_in_timeout_explains_how_to_increase_setting(auth_service, error):
    with patch("plugins.BCN3DApi.AuthApiService.requests.post", side_effect=error), \
            patch("plugins.BCN3DApi.AuthApiService.Message") as message:
        assert auth_service.signIn("test@example.com", "test-password") == -1
    assert "Login timeout (seconds)" in message.call_args.args[0]
    assert "Preferences > General > BCN3D Cloud" in message.call_args.args[0]
    message.return_value.show.assert_called_once()
    auth_service._session_manager.setOuathToken.assert_not_called()
