# buymeapy

[![CI](https://github.com/arjoh/buymeapy/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/arjoh/buymeapy/actions/workflows/ci.yml)

Unofficial Python client for Buy Me a Pie shopping lists. It uses Buy Me a Pie
credentials directly. The caller manages how those credentials are stored.
This project is independent of Buy Me a Pie and uses its unofficial upstream
API, which may change without notice.

## Install

Python 3.12 is the minimum supported version. Development CI tests Python
3.12; release CI also tests 3.13 and 3.14. Local development uses Python 3.14.
Once the first release is available on PyPI, install the library with:

```sh
python -m pip install buymeapy
```

The `buymeapy` package provides two clients with the same operations. Use `buymeapy.Client`
for synchronous Python code or `buymeapy.aio.Client` with `await` in asynchronous
Python code.

## Synchronous client

```python
from getpass import getpass

from buymeapy import Client, Credentials

credentials = Credentials(input("Buy Me a Pie username: "), getpass("PIN: "))
client = Client()

for shopping_list in client.lists(credentials):
    print(shopping_list.id, shopping_list.name)
```

## Asynchronous client

```python
import asyncio
from getpass import getpass

from buymeapy import Credentials
from buymeapy.aio import Client


async def main(credentials: Credentials) -> None:
    client = Client()
    for shopping_list in await client.lists(credentials):
        print(shopping_list.id, shopping_list.name)


credentials = Credentials(input("Buy Me a Pie username: "), getpass("PIN: "))
asyncio.run(main(credentials))
```

Both clients expose `lists`, `create_list`, `delete_list`, `items`, `add_item`,
`replace_item`, and `delete_item`. Each list or item operation sends Basic
Auth directly to `api.buymeapie.com`. Use `replace_item()` to update an item
or mark it purchased.

Use `credentials_are_valid(credentials)` for a standalone login check. It
returns `True` for accepted credentials and `False` for rejected credentials.
Await the method with the async client. If you previously passed
`verify_login=True` to `lists()`, call the new method before fetching lists.
Transport errors and unexpected responses raise `UpstreamError`.

## Terminal UI

![buymeapy terminal UI showing shopping lists and items side by side](https://raw.githubusercontent.com/arjoh/buymeapy/5e73380318ce4174eeb4ca73add22b80b3bb8e26/docs/tui.png)

Install the `tui` extra from PyPI once the first release is available, then
launch the terminal UI.

```sh
python -m pip install "buymeapy[tui]"
buymeapy
```

Move between shopping lists with the arrow keys to load their items. Press Tab to move to its
items and Space to check or uncheck the selected item. Press `a` to add an item
or `e` to edit the selected item's name and amount. Press `r` to refresh and
Ctrl+Q to quit.

The TUI validates new credentials before saving the username and PIN in your
system keyring. If the keyring is unavailable, you can still use the app for
the current session.
Run `buymeapy --login` to enter credentials again and open the terminal UI.

## Development

To try the current development branch, install it directly from GitHub.

```sh
python -m pip install git+https://github.com/arjoh/buymeapy.git@develop
# Include the optional terminal UI.
python -m pip install "buymeapy[tui] @ git+https://github.com/arjoh/buymeapy.git@develop"
```

This project uses the
[cookiecutter_pymodule template](https://github.com/arjoh/cookiecutter_pymodule).

```sh
poetry env use 3.14
poetry sync --extras tui
poetry run pre-commit install
poetry run pytest
poetry build
poetry run twine check --strict dist/*
```
