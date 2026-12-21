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
        assert request.url.host == "api.buymeapie.com"
        assert (
            request.headers["authorization"]
            == "Basic dGVzdC1hY2NvdW50OjAwMDA="
        )
        assert "cookie" not in request.headers
        if (request.method, path) == ("GET", "/lists"):
            return httpx2.Response(200, json=[{"id": 42, "name": "Groceries"}])
        if path == "/lists":
            return httpx2.Response(201, json={"id": 42, "name": "Groceries"})
        if path == "/lists/42/items" and request.method == "GET":
            return httpx2.Response(
                200,
                json=[
                    {"id": 7, "title": "Coffee", "updated_at": 123},
                    {"id": 8, "title": "Tea", "deleted": True},
                ],
            )
        if path == "/lists/42/items" and request.method == "POST":
            return httpx2.Response(201, json={"id": 7, **body})
        return httpx2.Response(204)

    client = Client(httpx2.MockTransport(respond))
    assert client.lists(CREDENTIALS) == [ShoppingList(id=42, name="Groceries")]
    shopping_list = client.create_list(CREDENTIALS, "Groceries")
    item = client.add_item(CREDENTIALS, shopping_list.id, "Coffee", "1")
    assert item.id == 7
    items = client.items(CREDENTIALS, shopping_list.id)
    assert [entry.id for entry in items] == [item.id]
    assert items[0].updated_at == 123
    assert (
        client.replace_item(
            CREDENTIALS, shopping_list.id, item.id, "Coffee", "2", True
        )
        is None
    )
    client.delete_item(CREDENTIALS, shopping_list.id, item.id)
    client.delete_list(CREDENTIALS, shopping_list.id)

    assert requests == [
        ("GET", "/lists", None),
        (
            "POST",
            "/lists",
            {
                "name": "Groceries",
                "items_purchased": 0,
                "items_not_purchased": 0,
            },
        ),
        (
            "POST",
            "/lists/42/items",
            {"title": "Coffee", "amount": "1", "is_purchased": False},
        ),
        ("GET", "/lists/42/items", None),
        (
            "PUT",
            "/lists/42/items/7",
            {"title": "Coffee", "amount": "2", "is_purchased": True},
        ),
        ("DELETE", "/lists/42/items/7", None),
        ("DELETE", "/lists/42", None),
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


def test_invalid_resource_id_is_rejected_before_request():
    def respond(request):
        pytest.fail("Invalid IDs must be rejected before making a request")

    client = Client(httpx2.MockTransport(respond))
    with pytest.raises(ValueError, match="Invalid Buy Me a Pie resource ID"):
        client.items(CREDENTIALS, "bad/id")
