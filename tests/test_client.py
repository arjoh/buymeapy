import asyncio
import json
import re

import httpx2
import pytest
from pydantic import ValidationError

from buymeapy import (
    ID_PATTERN,
    Client,
    Credentials,
    Item,
    ShoppingList,
    UpstreamError,
)
from buymeapy.aio import Client as AsyncClient

CREDENTIALS = Credentials("test-account", "0000")


@pytest.mark.parametrize("client_class", [Client, AsyncClient])
@pytest.mark.parametrize(
    ("list_id", "item_id"),
    [
        (42, 7),
        ("0042", "0007"),
        ("List-AbC_42", "Item-XyZ_7"),
        ("List.42", "00.Item.7"),
        (".L", "I."),
        ("L" * 128, "I" * 128),
    ],
)
def test_both_clients_support_list_and_item_ids(
    client_class, list_id, item_id
):
    requests = []
    list_path = f"/lists/{list_id}".encode()
    items_path = list_path + b"/items"
    item_path = items_path + f"/{item_id}".encode()

    def respond(request):
        path = request.url.raw_path
        body = json.loads(request.content) if request.content else None
        requests.append((request.method, path, body))
        assert request.url.host == "api.buymeapie.com"
        assert (
            request.headers["authorization"]
            == "Basic dGVzdC1hY2NvdW50OjAwMDA="
        )
        assert "cookie" not in request.headers
        if (request.method, path) == ("GET", b"/lists"):
            return httpx2.Response(
                200, json=[{"id": list_id, "name": "Groceries"}]
            )
        if path == b"/lists":
            return httpx2.Response(
                201, json={"id": list_id, "name": "Groceries"}
            )
        if path == items_path and request.method == "GET":
            return httpx2.Response(
                200,
                json=[
                    {"id": item_id, "title": "Coffee", "updated_at": 123},
                    {"id": 8, "title": "Tea", "deleted": True},
                ],
            )
        if path == items_path and request.method == "POST":
            return httpx2.Response(201, json={"id": item_id, **body})
        return httpx2.Response(204)

    client = client_class(httpx2.MockTransport(respond))

    def call(method, *args):
        result = method(CREDENTIALS, *args)
        return asyncio.run(result) if client_class is AsyncClient else result

    assert re.fullmatch(ID_PATTERN, str(list_id))
    assert re.fullmatch(ID_PATTERN, str(item_id))
    lists = call(client.lists)
    assert lists[0].id == list_id
    shopping_list = call(client.create_list, "Groceries")
    assert shopping_list.id == list_id
    item = call(client.add_item, shopping_list.id, "Coffee", "1")
    assert item.id == item_id
    items = call(client.items, shopping_list.id)
    assert [entry.id for entry in items] == [item.id]
    assert items[0].updated_at == 123
    assert (
        call(
            client.replace_item, shopping_list.id, item.id, "Coffee", "2", True
        )
        is None
    )
    call(client.delete_item, shopping_list.id, item.id)
    call(client.delete_list, shopping_list.id)

    assert requests == [
        ("GET", b"/lists", None),
        (
            "POST",
            b"/lists",
            {
                "name": "Groceries",
                "items_purchased": 0,
                "items_not_purchased": 0,
            },
        ),
        (
            "POST",
            items_path,
            {"title": "Coffee", "amount": "1", "is_purchased": False},
        ),
        ("GET", items_path, None),
        (
            "PUT",
            item_path,
            {"title": "Coffee", "amount": "2", "is_purchased": True},
        ),
        ("DELETE", item_path, None),
        ("DELETE", list_path, None),
    ]


@pytest.mark.parametrize(
    ("status", "expected"), [(200, True), (401, False), (403, False)]
)
def test_both_clients_validate_credentials_with_one_request(status, expected):
    calls = []

    def respond(request):
        calls.append((request.method, str(request.url)))
        assert request.headers["authorization"].startswith("Basic ")
        assert "cookie" not in request.headers
        return httpx2.Response(status)

    transport = httpx2.MockTransport(respond)
    assert Client(transport).credentials_are_valid(CREDENTIALS) is expected
    assert (
        asyncio.run(AsyncClient(transport).credentials_are_valid(CREDENTIALS))
        is expected
    )
    assert calls == [("GET", "https://app.buymeapie.com/bauth")] * 2


@pytest.mark.parametrize(
    ("upstream", "expected"),
    [
        (204, 502),
        (302, 502),
        (404, 502),
        (503, 502),
        ("network", 502),
        ("timeout", 504),
    ],
)
def test_validation_distinguishes_upstream_failures(upstream, expected):
    def respond(request):
        if upstream == "timeout":
            raise httpx2.ReadTimeout("timeout", request=request)
        if upstream == "network":
            raise httpx2.ConnectError("unavailable", request=request)
        return httpx2.Response(upstream)

    transport = httpx2.MockTransport(respond)
    with pytest.raises(UpstreamError) as sync_error:
        Client(transport).credentials_are_valid(CREDENTIALS)
    with pytest.raises(UpstreamError) as async_error:
        asyncio.run(AsyncClient(transport).credentials_are_valid(CREDENTIALS))
    assert (
        sync_error.value.status_code
        == async_error.value.status_code
        == expected
    )


def test_sync_client_points_running_event_loop_to_async_client():
    async def run():
        with pytest.raises(RuntimeError, match=r"buymeapy\.aio\.Client"):
            Client().lists(CREDENTIALS)

    asyncio.run(run())


@pytest.mark.parametrize(
    ("operation", "args", "upstream", "expected"),
    [
        ("lists", (), 401, 422),
        ("lists", (), 403, 422),
        ("items", (42,), 401, 422),
        ("items", (42,), 403, 404),
        ("items", (42,), 404, 404),
        ("delete_item", (42, 7), 401, 422),
        ("delete_item", (42, 7), 404, 404),
    ],
)
def test_both_clients_map_direct_request_errors(
    operation, args, upstream, expected
):
    transport = httpx2.MockTransport(lambda request: httpx2.Response(upstream))

    with pytest.raises(UpstreamError) as sync_error:
        getattr(Client(transport), operation)(CREDENTIALS, *args)
    with pytest.raises(UpstreamError) as async_error:
        asyncio.run(
            getattr(AsyncClient(transport), operation)(CREDENTIALS, *args)
        )
    assert (
        sync_error.value.status_code
        == async_error.value.status_code
        == expected
    )


@pytest.mark.parametrize(
    "value",
    [
        "",
        ".",
        "..",
        "bad/id",
        "bad\\id",
        "bad?id",
        "bad#id",
        "bad%2Fid",
        "bad%252fid",
        "%2E",
        "bad id",
        "café",
        "id\n",
        "a" * 129,
    ],
)
def test_invalid_resource_id_is_rejected_by_both_clients_and_models(value):
    def respond(request):
        pytest.fail("Invalid IDs must be rejected before making a request")

    transport = httpx2.MockTransport(respond)
    assert not re.fullmatch(ID_PATTERN, value)
    with pytest.raises(ValueError, match="Invalid Buy Me a Pie resource ID"):
        Client(transport).items(CREDENTIALS, value)
    with pytest.raises(ValueError, match="Invalid Buy Me a Pie resource ID"):
        asyncio.run(AsyncClient(transport).delete_item(CREDENTIALS, 42, value))
    with pytest.raises(
        ValidationError, match="Invalid Buy Me a Pie resource ID"
    ):
        ShoppingList(id=value, name="Groceries")
    with pytest.raises(
        ValidationError, match="Invalid Buy Me a Pie resource ID"
    ):
        Item(id=value, title="Coffee")
