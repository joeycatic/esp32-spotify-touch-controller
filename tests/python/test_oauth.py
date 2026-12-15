import io
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from spotify_provision.oauth import (
    OAuthCallbackError,
    exchange_code,
    parse_callback_path,
    verify_access_token,
    wait_for_callback,
)
from spotify_provision.pkce import REDIRECT_URI


class OAuthCallbackTests(unittest.TestCase):
    def test_valid_callback_returns_authorization_code(self):
        code = parse_callback_path(
            "/callback?code=auth-code-123&state=expected", "expected"
        )
        self.assertEqual(code, "auth-code-123")

    def test_callback_rejects_mismatched_state(self):
        with self.assertRaisesRegex(OAuthCallbackError, "state"):
            parse_callback_path(
                "/callback?code=auth-code-123&state=attacker", "expected"
            )

    def test_callback_reports_spotify_denial(self):
        with self.assertRaisesRegex(OAuthCallbackError, "access_denied"):
            parse_callback_path(
                "/callback?error=access_denied&state=expected", "expected"
            )

    def test_callback_rejects_missing_code(self):
        with self.assertRaisesRegex(OAuthCallbackError, "code"):
            parse_callback_path("/callback?state=expected", "expected")

    @patch("spotify_provision.oauth.HTTPServer")
    def test_reports_occupied_loopback_port_before_opening_browser(self, server):
        server.side_effect = OSError("Port already in use")

        def unexpected_browser():
            self.fail("Browser opened before the callback listener was ready")

        with self.assertRaisesRegex(OAuthCallbackError, REDIRECT_URI):
            wait_for_callback("expected", on_listening=unexpected_browser)

    @patch("spotify_provision.oauth.urlopen")
    def test_exchanges_code_with_pkce_and_no_client_secret(self, urlopen):
        tokens = {"access_token": "fixture-access", "refresh_token": "fixture-refresh"}
        urlopen.return_value = io.BytesIO(json.dumps(tokens).encode())
        self.assertEqual(exchange_code("fixture-id", "fixture-code", "fixture-verifier"), tokens)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://accounts.spotify.com/api/token")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(parse_qs(request.data.decode()), {
            "client_id": ["fixture-id"], "code": ["fixture-code"],
            "grant_type": ["authorization_code"], "redirect_uri": [REDIRECT_URI],
            "code_verifier": ["fixture-verifier"],
        })

    @patch("spotify_provision.oauth.urlopen")
    def test_incomplete_exchange_response_does_not_provision(self, urlopen):
        urlopen.return_value = io.BytesIO(b'{"access_token":"fixture-access"}')
        with self.assertRaisesRegex(OAuthCallbackError, "incomplete"):
            exchange_code("fixture-id", "fixture-code", "fixture-verifier")

    @patch("spotify_provision.oauth.urlopen")
    def test_checks_spotify_profile_with_access_token(self, urlopen):
        urlopen.return_value = io.BytesIO(b'{"display_name":"Fixture User"}')
        self.assertEqual(verify_access_token("fixture-access"), "Fixture User")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.spotify.com/v1/me")
        self.assertEqual(request.get_header("Authorization"), "Bearer fixture-access")


if __name__ == "__main__":
    unittest.main()

