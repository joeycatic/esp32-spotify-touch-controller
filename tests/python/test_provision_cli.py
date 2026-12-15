import contextlib
import io
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from spotify_provision import cli
from spotify_provision.oauth import OAuthCallbackError
from spotify_provision.pkce import REDIRECT_URI
from spotify_provision.protocol import ProvisioningData, ProvisioningError, check_port_access


class StandaloneCliTests(unittest.TestCase):
    @patch("spotify_provision.cli.check_port_access")
    def test_port_check_exits_before_asking_for_credentials(self, access):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(["--check-port", "--port", "COM4"]), 0)
        access.assert_called_once_with("COM4")
        self.assertIn("Found serial port COM4", output.getvalue())

    @patch("spotify_provision.cli.check_port_access")
    @patch("spotify_provision.cli.getpass.getpass", return_value="fixture-password")
    @patch("spotify_provision.cli.webbrowser.open", return_value=True)
    @patch("spotify_provision.cli.wait_for_callback")
    @patch("spotify_provision.cli.exchange_code")
    @patch("spotify_provision.cli.verify_access_token", return_value="Fixture User")
    @patch("spotify_provision.cli.provision_serial")
    def test_guided_flow_sends_existing_provisioning_record(
        self, serial, profile, exchange, callback, browser, _getpass, _access
    ):
        def return_callback(_state, *, on_listening):
            browser.assert_not_called()
            on_listening()
            return "fixture-code"

        callback.side_effect = return_callback
        exchange.return_value = {"access_token": "fixture-access", "refresh_token": "fixture-refresh"}
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(["--port", "COM4", "--client-id", "fixture-client", "--ssid", "Wi-Fi"]), 0)
        profile.assert_called_once_with("fixture-access")
        serial.assert_called_once_with("COM4", ProvisioningData(
            "Wi-Fi", "fixture-password", "fixture-client", "fixture-refresh"
        ))
        browser.assert_called_once()
        self.assertIn("Provisioning accepted", output.getvalue())
        for value in ("fixture-password", "fixture-client", "fixture-refresh"):
            self.assertNotIn(value, output.getvalue())

    @patch("spotify_provision.cli.check_port_access")
    @patch("spotify_provision.cli.getpass.getpass", return_value="fixture-password")
    @patch("spotify_provision.cli.wait_for_callback", side_effect=OAuthCallbackError("state did not match"))
    @patch("spotify_provision.cli.provision_serial")
    def test_callback_failure_gives_exact_settings_and_does_not_write(
        self, serial, _callback, _getpass, _access
    ):
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(cli.main(["--port", "COM4", "--client-id", "fixture-client", "--ssid", "Wi-Fi"]), 1)
        self.assertIn(REDIRECT_URI, errors.getvalue())
        serial.assert_not_called()

    def test_windows_com_ports_do_not_need_filesystem_paths(self):
        tools = SimpleNamespace(list_ports=SimpleNamespace(
            comports=lambda: [SimpleNamespace(device="COM4")]
        ))
        modules = {"serial": SimpleNamespace(tools=tools), "serial.tools": tools}
        with patch.dict("sys.modules", modules), patch("spotify_provision.protocol.sys.platform", "win32"):
            check_port_access("com4")
            with self.assertRaisesRegex(ProvisioningError, "Device Manager"):
                check_port_access("COM5")
