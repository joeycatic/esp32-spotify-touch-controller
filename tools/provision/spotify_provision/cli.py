"""Command-line entry point for one-time controller provisioning."""

from __future__ import annotations

import argparse
import getpass
import os
import secrets
import sys
import webbrowser

from .oauth import OAuthCallbackError, exchange_code, verify_access_token, wait_for_callback
from .pkce import REDIRECT_URI, authorization_url, code_challenge, generate_verifier
from .protocol import (
    ProvisioningData,
    ProvisioningError,
    check_port_access,
    provision_serial,
)
from .ports import UART1_HINT, PortResolutionError, detected_port


def detect_port() -> str:
    try:
        return detected_port()
    except ModuleNotFoundError as error:
        if error.name != "serial":
            raise
        raise ProvisioningError("pyserial is missing. Run make bootstrap or use the standalone provisioner.") from error
    except PortResolutionError as error:
        raise ProvisioningError(str(error)) from error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Authorize Spotify and provision the ESP32 controller over USB.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "1. Create a Spotify developer app with Web API access and Premium.\n"
            f"   Add this exact redirect URI: {REDIRECT_URI}\n"
            "   Allowlist the account you will use and copy the app's Client ID.\n"
            "2. Connect UART1 / USB TO UART with a data cable. Route the CH343 DIP switch\n"
            "   to ESP32 and leave the controller on its setup screen.\n"
            "3. Run this command without options. Enter the Client ID and 2.4 GHz Wi-Fi\n"
            "   details, then approve Spotify access in the browser.\n"
            "   On Linux, serial access may require membership in dialout."
        ),
    )
    parser.add_argument("--port", help="UART1 port, for example COM4 or /dev/ttyACM0")
    parser.add_argument("--check-port", action="store_true", help="Check the serial port and exit before setup")
    parser.add_argument("--client-id", help="Spotify application Client ID")
    parser.add_argument("--ssid", help="Wi-Fi network name")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Print the Spotify authorization URL instead of opening it",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        # Fail before prompting for credentials or starting browser OAuth.
        port = args.port or os.environ.get("PORT") or detect_port()
        check_port_access(port)
        if args.check_port:
            print(f"Found serial port {port}. Connect via UART1 and keep the board on its setup screen.")
            return 0

        client_id = (args.client_id or input("Spotify Client ID: ")).strip()
        ssid = args.ssid or input("Wi-Fi SSID: ")
        wifi_password = getpass.getpass("Wi-Fi password (empty for open network): ")

        verifier = generate_verifier()
        state = secrets.token_urlsafe(32)
        url = authorization_url(client_id, code_challenge(verifier), state)

        def open_authorization() -> None:
            if args.no_browser or not webbrowser.open(url):
                print(f"Open this URL in your browser:\n{url}")
            else:
                print("Spotify authorization opened in your browser.")

        code = wait_for_callback(state, on_listening=open_authorization)
        tokens = exchange_code(client_id, code, verifier)
        account_name = verify_access_token(str(tokens["access_token"]))
        print(f"Authorized as {account_name}.")

        data = ProvisioningData(
            wifi_ssid=ssid,
            wifi_password=wifi_password,
            client_id=client_id,
            refresh_token=str(tokens["refresh_token"]),
        )
        provision_serial(port, data)
        print("Provisioning accepted. The ESP32 is restarting.")
        return 0
    except OAuthCallbackError as error:
        print(f"Spotify authorization failed: {error}", file=sys.stderr)
        print(f"In the Spotify Developer Dashboard, check that {REDIRECT_URI} is saved exactly "
              "and that your Premium account is allowlisted.", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Serial connection failed: {error}\n{UART1_HINT}", file=sys.stderr)
        return 1
    except (ProvisioningError, RuntimeError, EOFError, KeyboardInterrupt) as error:
        print(f"Setup failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
