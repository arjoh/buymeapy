# buymeapy

[![CI](https://github.com/arjoh/buymeapy/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/arjoh/buymeapy/actions/workflows/ci.yml)

Unofficial Python client for Buy Me a Pie shopping lists. It uses Buy Me a Pie
credentials directly. The caller manages how those credentials are stored.
This project is independent of Buy Me a Pie and uses its unofficial upstream
API, which may change without notice.

## Install

Python 3.12 is the minimum supported version. Development CI tests Python
3.12; release CI also tests 3.13 and 3.14. Local development uses Python 3.14.
Install the library from PyPI with:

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

List and item IDs are opaque and case-sensitive. Both clients accept integer IDs
and preserve string IDs exactly, including leading zeros and periods. In string
IDs, the supported characters are ASCII letters, digits, underscores, hyphens,
and periods. Empty IDs, standalone `.` and `..`, slashes, percent escapes, other
URL delimiters, whitespace, and non-ASCII characters are unsupported. The client
retains its 128-character limit while the upstream maximum remains unverified.
`buymeapy.ID_PATTERN` continues to expose the supported string pattern.

Use `credentials_are_valid(credentials)` for a standalone login check. It
returns `True` for accepted credentials and `False` for rejected credentials.
Await the method with the async client. If you previously passed
`verify_login=True` to `lists()`, call the new method before fetching lists.
Transport errors and unexpected responses raise `UpstreamError`.

## Product catalog and groups

Buy Me a Pie stores a catalog of products shared across lists. The catalog is
keyed by exact, case-sensitive product names. Both clients expose:

- `catalog(credentials)`: get active `CatalogItem` records with their names,
  group IDs, usage count, permanence and timestamps.
- `set_item_group(credentials, name, group_id)`: change the account-wide
  catalog group, preserving the existing product's metadata.
- `put_catalog_item(credentials, item)`: explicitly create or replace catalog
  metadata.
- `delete_catalog_item(credentials, name)`: delete a catalog product.
  **Warning:** Buy Me a Pie may also remove the product from every list.

```python
for product in client.catalog(credentials):
    print(product.name, product.group_id)

client.set_item_group(credentials, "Tomatoes", 6)

# List items also have an independent, optional group_id.
client.add_item(credentials, list_id, "Tomatoes", "500 g", group_id=6)
```

`add_item` and `replace_item` accept an optional keyword-only `group_id`.
Omit it (or pass `None`) to leave the field out of the request; use `0`
to explicitly remove the color. Valid writable group IDs are 0–28.
Changing a catalog group does not rewrite the raw group ID of individual
list items.

For webapp-compatible display and sorting, match list items to the catalog
by exact product name, prefer the catalog's group (including 0), and fall
back to the raw list-item group or 0 when no catalog entry exists.

```python
from buymeapy import effective_group_id, item_sort_key

catalog = {p.name: p for p in client.catalog(credentials)}
items = client.items(credentials, list_id)
for item in sorted(items, key=lambda i: item_sort_key(i, catalog)):
    print(item.name, effective_group_id(item, catalog))
```

`GROUP_ORDER` contains the webapp order and `GROUP_COLORS` maps nonzero group
IDs to their colors. Outstanding items sort by group, then by name; purchased
items remain at the bottom, newest `updated_at` first (last modification,
not necessarily last checkmark). Items with an equal or missing timestamp
retain their relative input order; missing timestamps sort last. This matches
the webapp, not the iOS app's observed checkmark-time ordering.
`replace_item()` returns the updated `Item` when the upstream provides a
response body, or `None` if it does not.

## Terminal UI

![buymeapy terminal UI showing shopping lists and items side by side](https://raw.githubusercontent.com/arjoh/buymeapy/5e73380318ce4174eeb4ca73add22b80b3bb8e26/docs/tui.png)

Install the `tui` extra from PyPI, then launch the terminal UI.

```sh
python -m pip install "buymeapy[tui]"
buymeapy
```

Move between shopping lists with the arrow keys to load their items. Press Tab to move to its
items and Space to check or uncheck the selected item. Press Enter or `a`
from either table, or Down from the last item, to focus the new-item field.
Type a name and press Enter to add it. Up or Esc returns to the items without
discarding any draft text. Press `e` to edit the selected item's name, amount
and color. Press `:` in the name field to move to the amount. Outstanding
items are colored and sorted
by the effective Buy Me a Pie group. Press `c` to open the searchable product
catalog, then Down, Tab or Enter to focus the results and Enter to add the selected
product to the current list. Up from the first result returns to the search field.
Press `e` on a catalog product to edit its color.
The selected color applies across all lists. Use Tab to focus the palette,
arrow keys to navigate or click a color tile, then Save.
The crossed-out tile removes the product color. You can edit catalog colors
even if there are no shopping lists. Press `r` to refresh the list and catalog,
and `q`, Esc or Ctrl+Q to quit from the main screen. Esc closes dialogs or
leaves the new-item field. The TUI caches the catalog across shopping lists; it
refreshes explicitly or when opening the catalog after adding a new product.
Individual list reads and checkmarks do not trigger catalog requests.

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

For local development and release instructions, see [CONTRIBUTING.md](CONTRIBUTING.md).
