import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

import httpx2

from . import aio
from .models import Credentials, Item, ShoppingList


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

    def lists(
        self, credentials: Credentials, *, verify_login: bool = False
    ) -> list[ShoppingList]:
        return _run(self._client.lists, credentials, verify_login=verify_login)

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

    def add_item(
        self,
        credentials: Credentials,
        list_id: int | str,
        name: str,
        amount: str,
    ) -> Item:
        return _run(self._client.add_item, credentials, list_id, name, amount)

    def replace_item(
        self,
        credentials: Credentials,
        list_id: int | str,
        item_id: int | str,
        name: str,
        amount: str,
        purchased: bool,
    ) -> None:
        _run(
            self._client.replace_item,
            credentials,
            list_id,
            item_id,
            name,
            amount,
            purchased,
        )

    def delete_item(
        self, credentials: Credentials, list_id: int | str, item_id: int | str
    ) -> None:
        _run(self._client.delete_item, credentials, list_id, item_id)
