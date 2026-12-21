import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

import httpx2

from . import aio
from .models import CatalogItem, Credentials, Item, ShoppingList


def _run[**P, T](
    operation: Callable[P, Coroutine[Any, Any, T]],
    *args: P.args,
    **kwargs: P.kwargs,
) -> T:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError(
            "Use buymeapy.aio.Client inside a running event loop"
        )
    return asyncio.run(operation(*args, **kwargs))


class Client:
    """Synchronous Buy Me a Pie client."""

    def __init__(self, transport: httpx2.AsyncBaseTransport | None = None):
        self._client = aio.Client(transport)

    def credentials_are_valid(self, credentials: Credentials) -> bool:
        """Check credentials explicitly without fetching any shopping data."""
        return _run(self._client.credentials_are_valid, credentials)

    def lists(self, credentials: Credentials) -> list[ShoppingList]:
        return _run(self._client.lists, credentials)

    def create_list(self, credentials: Credentials, name: str) -> ShoppingList:
        return _run(self._client.create_list, credentials, name)

    def delete_list(
        self, credentials: Credentials, list_id: int | str
    ) -> None:
        _run(self._client.delete_list, credentials, list_id)

    def items(
        self, credentials: Credentials, list_id: int | str
    ) -> list[Item]:
        return _run(self._client.items, credentials, list_id)

    def catalog(self, credentials: Credentials) -> list[CatalogItem]:
        return _run(self._client.catalog, credentials)

    def put_catalog_item(
        self, credentials: Credentials, item: CatalogItem
    ) -> CatalogItem:
        return _run(self._client.put_catalog_item, credentials, item)

    def set_item_group(
        self, credentials: Credentials, name: str, group_id: int
    ) -> CatalogItem:
        return _run(self._client.set_item_group, credentials, name, group_id)

    def delete_catalog_item(self, credentials: Credentials, name: str) -> None:
        _run(self._client.delete_catalog_item, credentials, name)

    def add_item(
        self,
        credentials: Credentials,
        list_id: int | str,
        name: str,
        amount: str,
        *,
        group_id: int | None = None,
    ) -> Item:
        return _run(
            self._client.add_item,
            credentials,
            list_id,
            name,
            amount,
            group_id=group_id,
        )

    def replace_item(
        self,
        credentials: Credentials,
        list_id: int | str,
        item_id: int | str,
        name: str,
        amount: str,
        purchased: bool,
        *,
        group_id: int | None = None,
    ) -> Item | None:
        return _run(
            self._client.replace_item,
            credentials,
            list_id,
            item_id,
            name,
            amount,
            purchased,
            group_id=group_id,
        )

    def delete_item(
        self, credentials: Credentials, list_id: int | str, item_id: int | str
    ) -> None:
        _run(self._client.delete_item, credentials, list_id, item_id)
