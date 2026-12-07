import asyncio
import json

import httpx2
import pytest

from buymeapy import Client, Credentials, ShoppingList, UpstreamError
from buymeapy.aio import Client as AsyncClient

CREDENTIALS = Credentials("test-account", "0000")


def test_sync_client_supports_all_operations():
    requests = []

    def respond(request):
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        requests.append((request.method, path, body))
        if path == "/bauth":
            return httpx2.Response(200, headers={"set-cookie": "session=test"})
        assert request.headers["authorization"].startswith("Basic ")
        if (request.method, path) == ("GET", "/lists"):
            return httpx2.Response(200, json=[{"id": 42, "name": "Groceries"}])
        assert request.headers["cookie"] == "session=test"
        if path == "/lists":
            return httpx2.Response(201, json={"id": 42, "name": "Groceries"})
        if path == "/lists/42/items" and request.method == "GET":
            return httpx2.Response(
                200,
                json=[
                    {"id": 7, "title": "Coffee"},
                    {"id": 8, "title": "Tea", "deleted": True},
                ],
            )
        if path == "/lists/42/items" and request.method == "POST":
            return httpx2.Response(201, json={"id": 7, **body})
        return httpx2.Response(204)

    client = Client(httpx2.MockTransport(respond))
    assert client.lists(CREDENTIALS) == [ShoppingList(id=42, name="Groceries")]
    assert client.lists(CREDENTIALS, verify_login=True)[0].id == 42
    shopping_list = client.create_list(CREDENTIALS, "Groceries")
    item = client.add_item(CREDENTIALS, shopping_list.id, "Coffee", "1")
    assert item.id == 7
    assert [
        entry.id for entry in client.items(CREDENTIALS, shopping_list.id)
    ] == [item.id]
    client.replace_item(
        CREDENTIALS, shopping_list.id, item.id, "Coffee", "2", True
    )
    client.delete_item(CREDENTIALS, shopping_list.id, item.id)
    client.delete_list(CREDENTIALS, shopping_list.id)

    assert requests[0:3] == [
        ("GET", "/lists", None),
        ("GET", "/bauth", None),
        ("GET", "/lists", None),
    ]
    assert (
        "PUT",
        "/lists/42/items/7",
        {"title": "Coffee", "amount": "2", "is_purchased": True},
    ) in requests
    assert requests[-4:] == [
        ("GET", "/bauth", None),
        ("DELETE", "/lists/42/items/7", None),
        ("GET", "/bauth", None),
        ("DELETE", "/lists/42", None),
    ]


def test_sync_client_points_running_event_loop_to_async_client():
    async def run():
        with pytest.raises(RuntimeError, match=r"buymeapy\.aio\.Client"):
            Client().lists(CREDENTIALS)

    asyncio.run(run())


def test_both_clients_expose_same_upstream_error():
    transport = httpx2.MockTransport(lambda request: httpx2.Response(401))

    with pytest.raises(UpstreamError) as sync_error:
        Client(transport).lists(CREDENTIALS)
    with pytest.raises(UpstreamError) as async_error:
        asyncio.run(AsyncClient(transport).lists(CREDENTIALS))
    assert sync_error.value.status_code == async_error.value.status_code == 422


def test_invalid_resource_id_is_rejected_before_request():
    def respond(request):
        pytest.fail("Invalid IDs must be rejected before making a request")

    client = Client(httpx2.MockTransport(respond))
    with pytest.raises(ValueError, match="Invalid Buy Me a Pie resource ID"):
        client.items(CREDENTIALS, "bad/id")
