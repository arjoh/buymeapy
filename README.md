# BuyMeAPy

Unofficial Python client for Buy Me a Pie shopping lists. It uses Buy Me a Pie
credentials directly. The caller manages how those credentials are stored.

## Install

Requires Python 3.14 or newer. During development, install from GitHub.

```sh
python -m pip install git+https://github.com/arjoh/buymeapy.git@develop
```

BuyMeAPy provides two clients with the same operations. Use `buymeapy.Client`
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
`replace_item`, and `delete_item`. Enable `verify_login=True` on `lists()` to
explicitly verify the account before fetching lists. Use `replace_item()` to
update an item or mark it purchased. Request and response failures raise
`UpstreamError`.

## Development

This project uses the
[cookiecutter_pymodule template](https://github.com/arjoh/cookiecutter_pymodule).

```sh
poetry env use 3.14
poetry sync
poetry run pre-commit install
poetry run pytest
poetry build
```
