import argparse
import json
from getpass import getpass

from . import Credentials

KEYRING_SERVICE = "buymeapy"
KEYRING_ACCOUNT = "shopping-account"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Buy Me a Pie terminal client"
    )
    parser.add_argument(
        "--tui", action="store_true", help="Open the terminal UI"
    )
    parser.add_argument(
        "--login", action="store_true", help="Prompt for new credentials"
    )
    args = parser.parse_args()
    if not args.tui:
        if args.login:
            parser.error("--login requires --tui")
        parser.print_help()
        return

    try:
        import keyring
        from keyring.errors import KeyringError

        from .aio import Client
        from .tui import ShoppingApp
    except ModuleNotFoundError as error:
        if error.name not in {"keyring", "textual", "rich"}:
            raise
        parser.error(
            'Install the terminal UI with pip install "buymeapy[tui]"'
        )

    credentials = None
    if not args.login:
        try:
            stored = keyring.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
            if stored:
                credentials = Credentials(**json.loads(stored))
        except KeyringError, OSError, TypeError, ValueError:
            print("Could not read the system keyring. Enter your credentials.")

    def remember_credentials() -> None:
        keyring.set_password(
            KEYRING_SERVICE,
            KEYRING_ACCOUNT,
            json.dumps(
                {"username": credentials.username, "pin": credentials.pin}
            ),
        )

    remember = False
    if credentials is None:
        username = input("Buy Me a Pie username: ")
        credentials = Credentials(username, getpass("PIN: "))
        remember = input("Remember this account in the system keyring? [y/N] ")
        remember = remember.strip().lower() in {"y", "yes"}

    ShoppingApp(
        Client(),
        credentials,
        remember=remember_credentials if remember else None,
    ).run()
