import asyncio

import pytest

from buymeapy import Credentials, Item, ShoppingList

pytest.importorskip("textual")
pytest.importorskip("keyring")


class ShoppingClient:
    def __init__(self):
        self.items_by_list = {"1": [Item(id=5, name="[red]Coffee")], "2": []}

    async def lists(self, credentials):
        return [
            ShoppingList(id=1, name="Groceries"),
            ShoppingList(id=2, name="Tea"),
        ]

    async def items(self, credentials, list_id):
        return list(self.items_by_list[list_id])

    async def add_item(self, credentials, list_id, name, amount):
        item = Item(id=6, name=name, amount=amount)
        self.items_by_list[list_id].append(item)
        return item

    async def replace_item(
        self, credentials, list_id, item_id, name, amount, purchased
    ):
        items = self.items_by_list[list_id]
        for item in items:
            if item.id == item_id:
                item.purchased = purchased


def test_select_add_and_check_items_with_keyboard():
    from textual.widgets import DataTable, Input

    from buymeapy.tui import ShoppingApp

    async def run():
        client = ShoppingClient()
        saved = []
        app = ShoppingApp(
            client,
            Credentials("test", "0000"),
            remember=lambda: saved.append(True),
        )
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            assert app.list_id == "1"
            assert saved == [True]

            await pilot.press("down", "enter")
            await app.workers.wait_for_complete()
            assert app.list_id == "2"

            await pilot.press("a")
            assert app.query_one("#new-item", Input).has_focus
            await pilot.press("t", "e", "a", "enter")
            await app.workers.wait_for_complete()
            assert [item.name for item in client.items_by_list["2"]] == ["tea"]

            app.query_one("#items", DataTable).focus()
            await pilot.press("space")
            await app.workers.wait_for_complete()
            assert client.items_by_list["2"][0].purchased

    asyncio.run(run())
