import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from pydantic import TypeAdapter, ValidationError

from .models import Credentials, Item, ShoppingList, UpstreamError

BASE_URL = "https://api.buymeapie.com"
WEB_ORIGIN = "https://app.buymeapie.com"
LOGIN_URL = f"{WEB_ORIGIN}/bauth"
ID_PATTERN = r"^[A-Za-z0-9_-]{1,128}$"


def _resource_id(value: int | str) -> str:
    resource_id = str(value)
    if not re.fullmatch(ID_PATTERN, resource_id):
        raise ValueError(f"Invalid Buy Me a Pie resource ID: {resource_id!r}")
    return resource_id


class Client:
    def __init__(self, transport: httpx2.AsyncBaseTransport | None = None):
        self.transport = transport

    @asynccontextmanager
    async def session(
        self, credentials: Credentials
    ) -> AsyncIterator[httpx2.AsyncClient]:
        async with httpx2.AsyncClient(
            base_url=BASE_URL,
            auth=(credentials.username, credentials.pin),
            headers={"Accept": "application/json", "Origin": WEB_ORIGIN},
            timeout=10,
            transport=self.transport,
        ) as client:
            yield client

    @staticmethod
    async def request(
        client: httpx2.AsyncClient, method: str, path: str, **kwargs
    ):
        try:
            response = await client.request(method, path, **kwargs)
            response.raise_for_status()
        except httpx2.TimeoutException:
            raise UpstreamError(504, "Buy Me a Pie timed out") from None
        except httpx2.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401 or (
                status == 403 and path in {LOGIN_URL, "/lists"}
            ):
                raise UpstreamError(
                    422, "Buy Me a Pie rejected the account credentials"
                ) from None
            if status in {403, 404} and path != LOGIN_URL:
                raise UpstreamError(
                    404, "Buy Me a Pie resource not found"
                ) from None
            raise UpstreamError(502, "Buy Me a Pie request failed") from None
        except httpx2.HTTPError:
            raise UpstreamError(502, "Buy Me a Pie is unavailable") from None
        return response

    @staticmethod
    def parse(response: httpx2.Response, schema):
        try:
            return TypeAdapter(schema).validate_json(response.content)
        except ValidationError:
            raise UpstreamError(
                502, "Unexpected Buy Me a Pie response"
            ) from None

    async def credentials_are_valid(self, credentials: Credentials) -> bool:
        """Check credentials explicitly without fetching any shopping data."""
        async with self.session(credentials) as client:
            try:
                response = await self.request(client, "GET", LOGIN_URL)
            except UpstreamError as error:
                if error.status_code == 422:
                    return False
                raise
            if response.status_code != 200:
                raise UpstreamError(502, "Unexpected Buy Me a Pie response")
            return True

    async def lists(self, credentials: Credentials) -> list[ShoppingList]:
        async with self.session(credentials) as client:
            return self.parse(
                await self.request(client, "GET", "/lists"), list[ShoppingList]
            )

    async def create_list(
        self, credentials: Credentials, name: str
    ) -> ShoppingList:
        async with self.session(credentials) as client:
            response = await self.request(
                client,
                "POST",
                "/lists",
                json={
                    "name": name,
                    "items_purchased": 0,
                    "items_not_purchased": 0,
                },
            )
            return self.parse(response, ShoppingList)

    async def delete_list(
        self, credentials: Credentials, list_id: int | str
    ) -> None:
        list_id = _resource_id(list_id)
        async with self.session(credentials) as client:
            await self.request(client, "DELETE", f"/lists/{list_id}")

    async def items(
        self, credentials: Credentials, list_id: int | str
    ) -> list[Item]:
        list_id = _resource_id(list_id)
        async with self.session(credentials) as client:
            response = await self.request(
                client, "GET", f"/lists/{list_id}/items"
            )
            try:
                items = TypeAdapter(list[dict]).validate_json(response.content)
                return [
                    Item.model_validate(item)
                    for item in items
                    if not item.get("deleted")
                ]
            except ValidationError:
                raise UpstreamError(
                    502, "Unexpected Buy Me a Pie response"
                ) from None

    async def add_item(
        self,
        credentials: Credentials,
        list_id: int | str,
        name: str,
        amount: str,
    ) -> Item:
        list_id = _resource_id(list_id)
        async with self.session(credentials) as client:
            response = await self.request(
                client,
                "POST",
                f"/lists/{list_id}/items",
                json={"title": name, "amount": amount, "is_purchased": False},
            )
            return self.parse(response, Item)

    async def replace_item(
        self,
        credentials: Credentials,
        list_id: int | str,
        item_id: int | str,
        name: str,
        amount: str,
        purchased: bool,
    ) -> None:
        list_id = _resource_id(list_id)
        item_id = _resource_id(item_id)
        async with self.session(credentials) as client:
            await self.request(
                client,
                "PUT",
                f"/lists/{list_id}/items/{item_id}",
                json={
                    "title": name,
                    "amount": amount,
                    "is_purchased": purchased,
                },
            )

    async def delete_item(
        self, credentials: Credentials, list_id: int | str, item_id: int | str
    ) -> None:
        list_id = _resource_id(list_id)
        item_id = _resource_id(item_id)
        async with self.session(credentials) as client:
            await self.request(
                client, "DELETE", f"/lists/{list_id}/items/{item_id}"
            )
