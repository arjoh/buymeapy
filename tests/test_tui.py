import asyncio

import pytest

from buymeapy import (
    CatalogItem,
    Credentials,
    Item,
    ShoppingList,
    UpstreamError,
)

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

    async def catalog(self, credentials):
        return []

    async def items(self, credentials, list_id):
        return [item.model_copy() for item in self.items_by_list[list_id]]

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
                item.name = name
                item.amount = amount
                item.purchased = purchased


def test_select_add_and_check_items_with_keyboard():
    from textual.widgets import DataTable, Input

    from buymeapy.tui import ShoppingApp

    async def run():
        validated = []
        saved = []

        class ValidatingClient(ShoppingClient):
            async def credentials_are_valid(self, credentials):
                validated.append(credentials)
                return True

        client = ValidatingClient()

        def save():
            assert validated == [credentials]
            saved.append(True)

        credentials = Credentials("test", "0000")
        app = ShoppingApp(
            client,
            credentials,
            remember=save,
        )
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            assert app.list_id == "1"
            assert saved == [True]

            await pilot.press("down")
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


def test_new_item_keyboard_navigation():
    from textual.widgets import DataTable, Input

    from buymeapy.tui import ShoppingApp

    async def run():
        client = ShoppingClient()
        client.items_by_list["1"].append(Item(id=7, name="Tea"))
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            lists = app.query_one("#lists", DataTable)
            items = app.query_one("#items", DataTable)
            field = app.query_one("#new-item", Input)

            # Enter opens the field even when the shopping lists have focus.
            await pilot.press("enter")
            assert field.has_focus
            await pilot.press("a", "escape")
            assert items.has_focus
            assert field.value == "a"

            # Down navigates through the rows and into the add field.
            await pilot.press("down")
            assert items.has_focus
            assert items.cursor_row == 1
            await pilot.press("down")
            assert field.has_focus
            await pilot.press("up")
            assert items.has_focus
            assert items.cursor_row == 1
            assert field.value == "a"

            # Enter from the table focuses the field, then submits its text.
            await pilot.press("enter")
            assert field.has_focus
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert field.value == ""
            assert field.has_focus
            assert client.items_by_list["1"][-1].name == "a"

            # Empty lists also support the arrow-key navigation.
            lists.focus()
            await pilot.press("down")
            await app.workers.wait_for_complete()
            assert items.row_count == 0
            items.focus()
            await pilot.press("down")
            assert field.has_focus
            await pilot.press("up")
            assert items.has_focus
            await pilot.press("enter")
            assert field.has_focus

    asyncio.run(run())


@pytest.mark.parametrize("unavailable", [False, True])
def test_tui_does_not_save_unverified_credentials(unavailable):
    from textual.widgets import Static

    from buymeapy.tui import ShoppingApp

    class RejectingClient:
        async def credentials_are_valid(self, credentials):
            if unavailable:
                raise UpstreamError(504, "Buy Me a Pie timed out")
            return False

        async def lists(self, credentials):
            pytest.fail("The TUI must stop when credential validation fails")

    async def run():
        saved = []
        app = ShoppingApp(
            RejectingClient(),
            Credentials("test", "0000"),
            remember=lambda: saved.append(True),
        )
        async with app.run_test():
            await app.workers.wait_for_complete()
            assert not saved
            status = app.query_one("#status", Static)
            expected = "timed out" if unavailable else "rejected"
            assert expected in str(status.content)

    asyncio.run(run())


@pytest.mark.parametrize("fails", [False, True])
def test_toggle_updates_before_response_without_reloading_items(fails):
    from textual.widgets import DataTable

    from buymeapy.tui import ShoppingApp

    async def run():
        save_started = asyncio.Event()
        finish_save = asyncio.Event()
        item_reads = []

        class DelayedClient(ShoppingClient):
            async def items(self, credentials, list_id):
                item_reads.append(list_id)
                return await super().items(credentials, list_id)

            async def replace_item(self, *args):
                save_started.set()
                await finish_save.wait()
                if fails:
                    raise UpstreamError(504, "Buy Me a Pie timed out")
                await super().replace_item(*args)

        app = ShoppingApp(DelayedClient(), Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            table.focus()
            await pilot.press("space")
            await asyncio.wait_for(save_started.wait(), timeout=1)
            assert table.get_cell("5", "purchased") == "✓"
            assert not app.items["5"].purchased

            finish_save.set()
            await app.workers.wait_for_complete()
            assert table.get_cell("5", "purchased") == ("" if fails else "✓")
            assert app.items["5"].purchased is not fails
            assert item_reads == ["1"]

    asyncio.run(run())


@pytest.mark.parametrize("undo_first", [False, True])
def test_checkmarks_queue_while_the_first_write_is_pending(undo_first):
    from textual.widgets import DataTable

    from buymeapy.tui import ShoppingApp

    async def run():
        save_started = asyncio.Event()
        finish_first_save = asyncio.Event()
        next_list_requested = asyncio.Event()
        writes = []

        class DelayedClient(ShoppingClient):
            async def items(self, credentials, list_id):
                if list_id == "2":
                    next_list_requested.set()
                return await super().items(credentials, list_id)

            async def replace_item(
                self, credentials, list_id, item_id, name, amount, purchased
            ):
                writes.append((item_id, purchased))
                if len(writes) == 1:
                    save_started.set()
                    await finish_first_save.wait()
                await super().replace_item(
                    credentials, list_id, item_id, name, amount, purchased
                )

        client = DelayedClient()
        client.items_by_list["1"].append(Item(id=6, name="Tea"))
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            table.focus()

            await pilot.press("space")
            await asyncio.wait_for(save_started.wait(), timeout=1)
            await pilot.press("down", "space")
            if undo_first:
                await pilot.press("up", "space")

            assert table.get_cell("5", "purchased") == (
                "" if undo_first else "✓"
            )
            assert table.get_cell("6", "purchased") == "✓"
            assert writes == [(5, True)]

            app.query_one("#lists", DataTable).focus()
            await pilot.press("down")
            assert not next_list_requested.is_set()

            finish_first_save.set()
            await asyncio.wait_for(next_list_requested.wait(), timeout=1)
            await app.workers.wait_for_complete()
            assert app.list_id == "2"
            assert writes == [(5, True), (6, True)] + (
                [(5, False)] if undo_first else []
            )
            assert [item.purchased for item in client.items_by_list["1"]] == [
                not undo_first,
                True,
            ]

    asyncio.run(run())


@pytest.mark.parametrize("fails", [False, True])
def test_edit_item_preserves_checkmark_and_keeps_form_on_failure(fails):
    from textual.widgets import DataTable, Input

    from buymeapy.tui import EditItemScreen, ShoppingApp

    async def run():
        writes = []

        class EditingClient(ShoppingClient):
            async def replace_item(
                self, credentials, list_id, item_id, name, amount, purchased
            ):
                writes.append((list_id, item_id, name, amount, purchased))
                if fails:
                    raise UpstreamError(504, "Buy Me a Pie timed out")
                await super().replace_item(
                    credentials, list_id, item_id, name, amount, purchased
                )

        client = EditingClient()
        client.items_by_list["1"][0].purchased = True
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            table.focus()
            await pilot.press("e")
            assert isinstance(app.screen, EditItemScreen)
            name = app.screen.query_one("#edit-name", Input)
            amount = app.screen.query_one("#edit-amount", Input)
            assert name.value == "[red]Coffee"
            await pilot.press("backspace")
            assert name.value == "[red]Coffe"

            amount.value = "2 bags"
            await pilot.press("tab", "end", "backspace")
            assert amount.value == "2 bag"
            await pilot.press("shift+tab")

            name.value = " "
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert writes == []

            name.value = "Espresso"
            amount.value = "2 bags"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert writes == [("1", 5, "Espresso", "2 bags", True)]
            assert table.get_cell("5", "purchased") == "✓"
            if fails:
                assert isinstance(app.screen, EditItemScreen)
                assert name.value == "Espresso"
                assert amount.value == "2 bags"
                assert table.get_cell("5", "name").plain == "[red]Coffee"
                await pilot.press("escape")
            else:
                assert table.get_cell("5", "name").plain == "Espresso"
                assert table.get_cell("5", "amount").plain == "2 bags"
            assert not isinstance(app.screen, EditItemScreen)

    asyncio.run(run())


def test_rapid_list_navigation_displays_the_latest_list():
    from textual.widgets import DataTable, Label

    from buymeapy.tui import ShoppingApp

    async def run():
        second_started = asyncio.Event()
        second_cancelled = asyncio.Event()

        class DelayedClient(ShoppingClient):
            async def lists(self, credentials):
                return [
                    *await super().lists(credentials),
                    ShoppingList(id=3, name="Fruit"),
                ]

            async def items(self, credentials, list_id):
                if list_id == "2":
                    second_started.set()
                    try:
                        await asyncio.Future()
                    finally:
                        second_cancelled.set()
                if list_id == "3":
                    return [Item(id=7, name="Apples")]
                return await super().items(credentials, list_id)

        app = ShoppingApp(DelayedClient(), Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            title = app.query_one("#item-title", Label)
            assert table.get_cell("5", "name").plain == "[red]Coffee"

            await pilot.press("down")
            await asyncio.wait_for(second_started.wait(), timeout=1)
            assert "Tea" in str(title.content)
            assert table.row_count == 0

            await pilot.press("down")
            await asyncio.wait_for(second_cancelled.wait(), timeout=1)
            await app.workers.wait_for_complete()
            assert app.list_id == "3"
            assert table.get_cell("7", "name").plain == "Apples"

    asyncio.run(run())


def test_terminal_resize_reflows_panes_and_keeps_unsaved_editor_input():
    from textual.containers import Vertical
    from textual.widgets import Button, DataTable, Input

    from buymeapy.tui import ShoppingApp

    async def run():
        app = ShoppingApp(ShoppingClient(), Credentials("test", "0000"))
        async with app.run_test(size=(100, 26)) as pilot:
            await app.workers.wait_for_complete()
            lists = app.query_one("#list-pane", Vertical)
            items = app.query_one("#item-pane", Vertical)
            assert lists.region.y == items.region.y
            assert lists.region.x < items.region.x

            await pilot.resize_terminal(56, 20)
            # Resize schedules another layout after the container receives its
            # resize event. Wait for the observable layout, not a CPU-idle guess.
            async with asyncio.timeout(3):
                while lists.region.x != items.region.x:
                    await pilot.pause(0.05)
            assert lists.region.x == items.region.x
            assert lists.region.y < items.region.y
            assert app.list_id == "1"
            table = app.query_one("#items", DataTable)
            table.focus()
            await pilot.press("e")
            name = app.screen.query_one("#edit-name", Input)
            amount = app.screen.query_one("#edit-amount", Input)
            assert name.region.y == amount.region.y
            assert name.region.height == amount.region.height == 1
            assert name.region.width > amount.region.width
            name.value = "Unsaved name"
            await pilot.press(":")
            assert amount.has_focus
            assert name.value == "Unsaved name"
            await pilot.press("shift+tab")
            await pilot.resize_terminal(42, 12)
            async with asyncio.timeout(3):
                while name.region.y >= amount.region.y:
                    await pilot.pause(0.05)
            assert name.region.x == amount.region.x
            assert name.value == "Unsaved name"
            assert name.has_focus
            assert (
                app.screen.query_one("#edit-save", Button).region.height == 1
            )
            assert (
                app.screen.query_one("#edit-cancel", Button).region.height == 1
            )

            await pilot.press("escape")
            await pilot.resize_terminal(100, 26)
            async with asyncio.timeout(3):
                while lists.region.y != items.region.y:
                    await pilot.pause(0.05)
            assert lists.region.y == items.region.y
            assert lists.region.x < items.region.x
            assert table.get_cell("5", "name").plain == "[red]Coffee"

    asyncio.run(run())


def test_catalog_search_add_colors_and_order():
    from textual.widgets import DataTable, Input

    from buymeapy import GROUP_COLORS
    from buymeapy.tui import CatalogScreen, ShoppingApp

    async def run():
        class CatalogClient(ShoppingClient):
            async def catalog(self, credentials):
                return [
                    CatalogItem(name="Zucchini", group_id=7),
                    CatalogItem(name="Apple", group_id=6),
                    CatalogItem(name="Milk", group_id=3),
                ]

        client = CatalogClient()
        client.items_by_list["1"] = [
            Item(id=1, name="Apple", group_id=7),
            Item(id=2, name="Zucchini", group_id=1),
            Item(id=3, name="Other"),
        ]
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            assert table.get_row_at(0)[1].plain == "Zucchini"
            assert table.get_cell("1", "name").style == GROUP_COLORS[6]
            assert table.get_row_at(2)[1].plain == "Other"
            assert app.items["1"].group_id == 7

            await pilot.press("c")
            assert isinstance(app.screen, CatalogScreen)
            search = app.screen.query_one("#catalog-search", Input)
            results = app.screen.query_one("#catalog-items", DataTable)
            assert search.region.height == 1
            assert not results.show_header
            assert (
                results.region.y == search.region.y + search.region.height + 1
            )
            search.value = "not found"
            await pilot.pause()
            assert results.row_count == 0
            await pilot.press("down")
            assert search.has_focus

            search.value = "i"
            await pilot.pause()
            assert results.row_count == 2
            await pilot.press("down")
            assert results.has_focus
            assert results.cursor_row == 0
            assert results.get_row_at(0)[0].plain == "Zucchini"
            await pilot.press("down")
            assert results.cursor_row == 1
            await pilot.press("up")
            assert results.has_focus
            assert results.cursor_row == 0
            await pilot.press("up")
            assert search.has_focus
            assert search.value == "i"
            await pilot.press("down", "down")
            assert results.has_focus
            assert results.cursor_row == 1
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert not isinstance(app.screen, CatalogScreen)
            assert client.items_by_list["1"][-1].name == "Milk"
            assert table.get_cell("6", "name").style == GROUP_COLORS[3]

    asyncio.run(run())


def test_tui_group_edit_updates_catalog_and_resorts():
    from textual.widgets import DataTable

    from buymeapy import GROUP_COLORS
    from buymeapy.tui import ColorPalette, EditItemScreen, ShoppingApp

    async def run():
        class CatalogClient(ShoppingClient):
            async def catalog(self, credentials):
                return [
                    CatalogItem(name="Apple", group_id=6),
                    CatalogItem(name="Tea", group_id=7),
                ]

            async def replace_item(self, *args):
                pytest.fail("A color-only edit must not change the list item")

            async def set_item_group(self, credentials, name, group_id):
                assert name == "Tea"
                assert group_id == 0
                return CatalogItem(name=name, group_id=group_id)

        client = CatalogClient()
        client.items_by_list["1"] = [
            Item(id=1, name="Apple", group_id=7),
            Item(id=2, name="Tea", group_id=3),
        ]
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            table.focus()
            assert table.get_row_at(0)[1].plain == "Tea"
            await pilot.press("e")
            assert isinstance(app.screen, EditItemScreen)
            assert str(app.screen.query_one("#color-hint").content) == (
                "× No color · [✓] Selected"
            )
            palette = app.screen.query_one(ColorPalette)
            assert palette.group_id == 7
            from textual.color import Color

            selected = palette.query_one("#color-7")
            neutral = palette.query_one("#color-0")
            assert selected.region.width == 3
            assert neutral.region.width == 3
            assert selected.styles.background == Color.parse(GROUP_COLORS[7])
            assert neutral.styles.background == Color.parse("#3a3a3a")
            assert (
                selected.styles.color
                == selected.styles.background.get_contrast_text(alpha=1)
            )
            assert (
                neutral.styles.color
                == neutral.styles.background.get_contrast_text(alpha=1)
            )
            assert str(selected.label) == "[✓]"
            assert str(neutral.label) == "×"
            await pilot.click("#color-0")
            assert palette.group_id == 0
            assert neutral.has_focus
            assert not neutral.styles.text_style.reverse
            assert neutral.styles.background_tint.a == 0
            assert neutral.styles.tint.a == 0
            assert str(selected.label) == " "
            assert str(neutral.label) == "[✓]"
            await pilot.click("#edit-save")
            await app.workers.wait_for_complete()
            assert not isinstance(app.screen, EditItemScreen)
            assert table.get_row_at(0)[1].plain == "Apple"
            assert table.get_cell("1", "name").style == GROUP_COLORS[6]
            assert table.get_cell("2", "name").style == ""
            assert app.items["2"].group_id == 3

    asyncio.run(run())


def test_tui_catalog_error_falls_back_to_raw_item_groups():
    from textual.widgets import DataTable, Static

    from buymeapy import GROUP_COLORS
    from buymeapy.tui import ShoppingApp

    async def run():
        class CatalogClient(ShoppingClient):
            async def catalog(self, credentials):
                raise UpstreamError(504, "Buy Me a Pie timed out")

        client = CatalogClient()
        client.items_by_list["1"] = [Item(id=5, name="Coffee", group_id=7)]
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test():
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            assert table.get_cell("5", "name").style == GROUP_COLORS[7]
            assert "Catalog unavailable" in str(
                app.query_one("#status", Static).content
            )

    asyncio.run(run())


def test_catalog_is_cached_across_lists_and_refreshed_when_needed():
    from textual.widgets import DataTable

    from buymeapy.tui import CatalogScreen, ShoppingApp

    async def run():
        reads = []

        class CatalogClient(ShoppingClient):
            async def catalog(self, credentials):
                reads.append(True)
                return [
                    CatalogItem(name=item.name, group_id=6)
                    for items in self.items_by_list.values()
                    for item in items
                ]

        client = CatalogClient()
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            assert reads == [True]
            await pilot.press("down")
            await app.workers.wait_for_complete()
            assert reads == [True]
            await pilot.press("a", "t", "e", "a", "enter")
            await app.workers.wait_for_complete()
            assert reads == [True]
            assert app.catalog_dirty
            app.query_one("#items", DataTable).focus()
            await pilot.press("c")
            await app.workers.wait_for_complete()
            assert reads == [True, True]
            assert isinstance(app.screen, CatalogScreen)
            assert "tea" in app.catalog
            await pilot.press("escape", "r")
            await app.workers.wait_for_complete()
            assert reads == [True, True, True]

    asyncio.run(run())


@pytest.mark.parametrize("fails", [False, True])
def test_color_can_be_changed_in_catalog_without_adding_item(fails):
    from textual.widgets import DataTable, Input, Static

    from buymeapy import GROUP_COLORS
    from buymeapy.tui import (
        CatalogScreen,
        ColorPalette,
        ColorPickerScreen,
        ShoppingApp,
    )

    async def run():
        writes = []

        class CatalogClient(ShoppingClient):
            async def lists(self, credentials):
                # The catalog is usable even without shopping lists.
                return []

            async def catalog(self, credentials):
                return [
                    CatalogItem(name="Apple", group_id=6),
                    CatalogItem(name="Tea", group_id=7),
                ]

            async def add_item(self, *args):
                pytest.fail("Changing a catalog color must not add an item")

            async def set_item_group(self, credentials, name, group_id):
                writes.append((name, group_id))
                if fails:
                    raise UpstreamError(504, "Buy Me a Pie timed out")
                return CatalogItem(name=name, group_id=group_id)

        client = CatalogClient()
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            assert app.list_id is None
            await pilot.press("c")
            assert isinstance(app.screen, CatalogScreen)
            catalog = app.screen
            search = catalog.query_one("#catalog-search", Input)
            search.value = "tea"
            await pilot.pause()
            await pilot.press("enter", "e")
            assert isinstance(app.screen, ColorPickerScreen)
            assert str(app.screen.query_one("#color-hint").content) == (
                "× No color · [✓] Selected"
            )
            palette = app.screen.query_one(ColorPalette)
            assert palette.group_id == 7
            # Navigate the palette from turquoise to green.
            await pilot.press("right")
            assert palette.group_id == 6
            await pilot.click("#color-save")
            await app.workers.wait_for_complete()
            assert app.screen is catalog
            assert writes == [("Tea", 6)]
            assert search.value == "tea"
            assert app.catalog["Tea"].group_id == (7 if fails else 6)
            table = catalog.query_one("#catalog-items", DataTable)
            assert (
                table.get_row_at(0)[0].style == GROUP_COLORS[7 if fails else 6]
            )
            status = catalog.query_one("#catalog-message", Static)
            assert ("timed out" in str(status.content)) == fails
            await pilot.press("escape")

    asyncio.run(run())


def test_catalog_color_change_updates_current_list_without_add():
    from textual.widgets import DataTable

    from buymeapy import GROUP_COLORS
    from buymeapy.tui import CatalogScreen, ColorPickerScreen, ShoppingApp

    async def run():
        class CatalogClient(ShoppingClient):
            async def catalog(self, credentials):
                return [
                    CatalogItem(name="Apple", group_id=6),
                    CatalogItem(name="Tea", group_id=7),
                ]

            async def add_item(self, *args):
                pytest.fail("Changing a catalog color must not add an item")

            async def set_item_group(self, credentials, name, group_id):
                assert name == "Tea"
                assert group_id == 0
                return CatalogItem(name=name, group_id=group_id)

        client = CatalogClient()
        client.items_by_list["1"] = [
            Item(id=1, name="Apple"),
            Item(id=2, name="Tea", group_id=3),
        ]
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            items = app.query_one("#items", DataTable)
            assert items.get_row_at(0)[1].plain == "Tea"
            await pilot.press("c", "enter", "e")
            assert isinstance(app.screen, ColorPickerScreen)
            await pilot.click("#color-0")
            await pilot.click("#color-save")
            await app.workers.wait_for_complete()
            assert isinstance(app.screen, CatalogScreen)
            results = app.screen.query_one("#catalog-items", DataTable)
            assert results.get_row_at(0)[0].plain == "Apple"
            assert results.get_row_at(results.cursor_row)[0].plain == "Tea"
            assert results.get_row_at(1)[0].style == ""
            await pilot.press("escape")
            assert items.get_row_at(0)[1].plain == "Apple"
            assert items.get_cell("1", "name").style == GROUP_COLORS[6]
            assert items.get_cell("2", "name").style == ""
            assert app.items["2"].group_id == 3

    asyncio.run(run())


def test_purchased_items_resort_after_check_and_edit_using_server_timestamp():
    from textual.widgets import DataTable, Input

    from buymeapy.tui import ShoppingApp

    async def run():
        reads = []

        class TimestampClient(ShoppingClient):
            timestamp = 20

            async def items(self, credentials, list_id):
                reads.append(list_id)
                return await super().items(credentials, list_id)

            async def replace_item(
                self, credentials, list_id, item_id, name, amount, purchased
            ):
                await super().replace_item(
                    credentials, list_id, item_id, name, amount, purchased
                )
                self.timestamp += 1
                item = next(
                    i for i in self.items_by_list[list_id] if i.id == item_id
                )
                item.updated_at = self.timestamp
                return item.model_copy()

        client = TimestampClient()
        client.items_by_list["1"] = [
            Item(id=1, name="C", purchased=True, updated_at=15),
            Item(id=2, name="B", purchased=True, updated_at=10),
            Item(id=3, name="A", purchased=True, updated_at=12),
            Item(id=4, name="New"),
        ]
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            table.focus()

            def order():
                return [
                    table.get_row_at(i)[1].plain
                    for i in range(table.row_count)
                ]

            assert order() == ["New", "C", "A", "B"]
            await pilot.press("space")
            await app.workers.wait_for_complete()
            assert order() == ["New", "C", "A", "B"]
            assert app.items["4"].updated_at == 21

            await pilot.press("down", "down", "down", "e")
            app.screen.query_one("#edit-amount", Input).value = "2"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert order() == ["B", "New", "C", "A"]
            assert app.items["2"].updated_at == 22
            assert reads == ["1"]

            await pilot.press("r")
            await app.workers.wait_for_complete()
            assert order() == ["B", "New", "C", "A"]

    asyncio.run(run())


def test_edit_rename_and_color_targets_new_product_and_retries_only_color():
    from textual.widgets import Button, DataTable, Input, Static

    from buymeapy.tui import ColorPalette, EditItemScreen, ShoppingApp

    async def run():
        writes = []

        class CatalogClient(ShoppingClient):
            async def catalog(self, credentials):
                return [
                    CatalogItem(name="Coffee", group_id=7),
                    CatalogItem(name="Tea", group_id=6),
                ]

            async def replace_item(self, *args):
                writes.append(("item", args[3], args[4]))
                return await super().replace_item(*args)

            async def set_item_group(self, credentials, name, group_id):
                writes.append(("color", name, group_id))
                if len(writes) == 2:
                    raise UpstreamError(504, "Timed out")
                return CatalogItem(name=name, group_id=group_id)

        client = CatalogClient()
        client.items_by_list["1"] = [Item(id=5, name="Coffee")]
        app = ShoppingApp(client, Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            table = app.query_one("#items", DataTable)
            table.focus()
            await pilot.press("e")
            name = app.screen.query_one("#edit-name", Input)
            amount = app.screen.query_one("#edit-amount", Input)
            palette = app.screen.query_one(ColorPalette)
            assert palette.group_id == 7
            assert palette.region.height == 3
            name.value = "Tea"
            await pilot.pause()
            assert palette.group_id == 6
            assert not palette.explicit
            await pilot.press(":")
            assert amount.has_focus
            amount.value = "2"
            await pilot.press("tab", "right")
            assert palette.group_id == 5
            assert palette.explicit
            await pilot.press("tab", "enter")
            await app.workers.wait_for_complete()
            assert isinstance(app.screen, EditItemScreen)
            assert "Item saved; color: Timed out" in str(
                app.screen.query_one("#edit-message", Static).content
            )
            assert app.items["5"].name == "Tea"
            assert app.catalog["Coffee"].group_id == 7
            assert app.catalog["Tea"].group_id == 6
            save = app.screen.query_one("#edit-save", Button)
            # Textual ignores clicks while the previous press is animated.
            async with asyncio.timeout(2):
                while save.has_class("-active"):
                    await pilot.pause(0.01)
            await pilot.click("#edit-save")
            await app.workers.wait_for_complete()
            assert not isinstance(app.screen, EditItemScreen)
            assert app.catalog["Coffee"].group_id == 7
            assert app.catalog["Tea"].group_id == 5
            assert writes == [
                ("item", "Tea", "2"),
                ("color", "Tea", 5),
                ("color", "Tea", 5),
            ]

    asyncio.run(run())


def test_quit_keys_and_escape_cancel_in_dialogs():
    from textual.widgets import DataTable, Input

    from buymeapy.tui import ShoppingApp

    async def run():
        quits = []

        class QuitTrackingApp(ShoppingApp):
            async def action_quit(self):
                quits.append(True)

        app = QuitTrackingApp(ShoppingClient(), Credentials("test", "0000"))
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            await pilot.press("a", "q")
            assert app.query_one("#new-item", Input).value == "q"
            assert not quits
            app.query_one("#items", DataTable).focus()
            await pilot.press("e", "q")
            assert app.screen.query_one("#edit-name", Input).value.endswith(
                "q"
            )
            assert not quits
            await pilot.press("escape")
            assert not quits
            await pilot.press("c", "escape")
            assert not quits
            await pilot.press("q")
            assert quits == [True]
            await pilot.press("escape")
            assert quits == [True, True]
            await pilot.press("ctrl+q")
            assert quits == [True, True, True]

    asyncio.run(run())
