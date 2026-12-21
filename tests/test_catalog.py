import asyncio
import json

import httpx2
import pytest

from buymeapy import (
    GROUP_ORDER,
    CatalogItem,
    Client,
    Credentials,
    Item,
    UpstreamError,
    effective_group_id,
    group_sort_key,
    item_sort_key,
)
from buymeapy.aio import Client as AsyncClient

CREDENTIALS = Credentials("test-account", "0000")


def test_catalog_read_write_preserves_metadata_and_encodes_titles():
    calls = []
    product = {
        "title": "Café / thé ?",
        "group_id": 6,
        "permanent": True,
        "use_count": 175,
        "last_use": 12.5,
        "updated_at": 13,
        "deleted": False,
    }

    def respond(request):
        payload = json.loads(request.content) if request.content else None
        calls.append((request.method, request.url.raw_path, payload))
        assert request.url.host == "api.buymeapie.com"
        assert request.headers["authorization"].startswith("Basic ")
        if request.method == "GET":
            return httpx2.Response(
                200, json=[product, {"title": "Deleted", "deleted": True}]
            )
        if request.method == "PUT":
            return httpx2.Response(200, json={**product, **payload})
        return httpx2.Response(204)

    client = Client(httpx2.MockTransport(respond))
    catalog = client.catalog(CREDENTIALS)
    assert catalog == [
        CatalogItem(
            name=product["title"],
            group_id=6,
            permanent=True,
            use_count=175,
            last_use=12.5,
            updated_at=13,
        )
    ]
    changed = client.set_item_group(CREDENTIALS, product["title"], 0)
    assert changed.group_id == 0
    assert changed.use_count == 175
    assert changed.permanent is True
    client.delete_catalog_item(CREDENTIALS, product["title"])
    path = b"/unique_items/Caf%C3%A9%20%2F%20th%C3%A9%20%3F"
    assert calls == [
        ("GET", b"/unique_items", None),
        ("GET", b"/unique_items", None),
        ("PUT", path, {"group_id": 0, "permanent": True, "use_count": 175}),
        ("DELETE", path, None),
    ]


def test_new_catalog_item_matches_name_case_sensitively():
    async def run():
        def respond(request):
            if request.method == "GET":
                return httpx2.Response(
                    200,
                    json=[{"title": "milk", "group_id": 6, "use_count": 11}],
                )
            assert request.url.raw_path == b"/unique_items/Milk"
            payload = json.loads(request.content)
            assert payload == {
                "group_id": 7,
                "use_count": 0,
                "permanent": False,
            }
            return httpx2.Response(200, json={"title": "Milk", **payload})

        client = AsyncClient(httpx2.MockTransport(respond))
        result = await client.set_item_group(CREDENTIALS, "Milk", 7)
        assert result == CatalogItem(name="Milk", group_id=7)

    asyncio.run(run())


@pytest.mark.parametrize("group_id", [None, 0, 3, 28])
def test_item_group_is_optional_in_both_write_payloads(group_id):
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        return httpx2.Response(200, json={"id": 5, "updated_at": 42, **body})

    client = Client(httpx2.MockTransport(respond))
    item = client.add_item(CREDENTIALS, 1, "Tea", "1", group_id=group_id)
    assert item.group_id == group_id
    updated = client.replace_item(
        CREDENTIALS, 1, 5, "Tea", "2", True, group_id=group_id
    )
    assert updated is not None
    assert updated.updated_at == 42
    assert updated.purchased
    assert updated.group_id == group_id
    for payload in requests:
        assert ("group_id" in payload) == (group_id is not None)
        if group_id is not None:
            assert payload["group_id"] == group_id


@pytest.mark.parametrize("group_id", [-1, 29, True, 1.5, "6"])
def test_invalid_group_ids_are_rejected_without_requests(group_id):
    def respond(request):
        pytest.fail("invalid group must not reach upstream")

    client = Client(httpx2.MockTransport(respond))
    with pytest.raises(ValueError):
        client.add_item(CREDENTIALS, 1, "Tea", "1", group_id=group_id)
    with pytest.raises(ValueError):
        client.replace_item(
            CREDENTIALS, 1, 5, "Tea", "2", False, group_id=group_id
        )
    with pytest.raises(ValueError):
        client.set_item_group(CREDENTIALS, "Tea", group_id)


@pytest.mark.parametrize("name", ["", " ", ".", ".."])
def test_invalid_catalog_title_cannot_target_another_resource(name):
    client = Client(
        httpx2.MockTransport(lambda r: pytest.fail("unexpected request"))
    )
    with pytest.raises(ValueError):
        client.delete_catalog_item(CREDENTIALS, name)


def test_catalog_invalid_response_becomes_upstream_error():
    client = Client(
        httpx2.MockTransport(
            lambda r: httpx2.Response(200, json=[{"group_id": 6}])
        )
    )
    with pytest.raises(UpstreamError) as error:
        client.catalog(CREDENTIALS)
    assert error.value.status_code == 502


def test_raw_groups_and_effective_groups_remain_separate():
    catalog = {
        "Apple": CatalogItem(name="Apple", group_id=7),
        "Tea": CatalogItem(name="Tea", group_id=0),
    }
    items = [
        Item(id=1, name="Tea", group_id=7),
        Item(id=2, name="Apple", group_id=3),
        Item(id=3, name="apple", group_id=6),
        Item(id=4, name="Bananas", group_id=6),
        Item(id=5, name="Pear"),
        Item(id=6, name="Bought", group_id=7, purchased=True),
    ]
    assert [effective_group_id(i, catalog) for i in items] == [
        0,
        7,
        6,
        6,
        0,
        7,
    ]
    assert [
        i.id for i in sorted(items, key=lambda i: item_sort_key(i, catalog))
    ] == [2, 3, 4, 5, 1, 6]
    assert items[1].group_id == 3
    assert (
        tuple(sorted(range(29), key=lambda g: group_sort_key(g, "")))
        == GROUP_ORDER
    )


def test_purchased_items_sort_by_latest_update_not_group_or_name():
    items = [
        Item(id=1, name="C", purchased=True, group_id=7, updated_at=15),
        Item(id=2, name="B", purchased=True, group_id=0, updated_at=20),
        Item(id=3, name="A", purchased=True, group_id=6, updated_at=12),
        Item(id=4, name="Unknown", purchased=True),
        Item(id=5, name="Same timestamp", purchased=True, updated_at=15),
        Item(id=6, name="Unknown again", purchased=True),
        Item(id=7, name="Outstanding", group_id=0, updated_at=1),
    ]
    assert [
        item.id for item in sorted(items, key=lambda i: item_sort_key(i, {}))
    ] == [7, 2, 1, 5, 3, 4, 6]
