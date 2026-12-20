import asyncio
from collections.abc import Awaitable, Callable
from functools import partial

from keyring.errors import KeyringError
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import Resize
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Input, Label, Static

from . import Credentials, Item, UpstreamError
from .aio import Client


class EditItemScreen(ModalScreen[None]):
    DEFAULT_CSS = """
    EditItemScreen { align: center middle; }
    #edit-item {
        width: 52;
        max-width: 100%;
        height: auto;
        max-height: 100%;
        padding: 0 1;
        border: round $accent;
        background: $surface;
    }
    #edit-actions, #edit-message { height: auto; }
    #edit-actions Button {
        min-width: 0;
        height: 1;
        border: none;
        background: transparent;
        margin-right: 1;
    }
    #edit-actions Button:focus { text-style: reverse; }
    """
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(
        self, item: Item, save: Callable[[str, str], Awaitable[None]]
    ) -> None:
        super().__init__()
        self.item = item
        self.save_item = save
        self.saving = False

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="edit-item"):
            yield Label("Edit item")
            yield Label("Name")
            yield Input(
                value=self.item.name, id="edit-name", select_on_focus=False
            )
            yield Label("Amount")
            yield Input(
                value=self.item.amount, id="edit-amount", select_on_focus=False
            )
            yield Static(id="edit-message", markup=False)
            with Horizontal(id="edit-actions"):
                yield Button("Save", id="edit-save", compact=True, flat=True)
                yield Button(
                    "Cancel", id="edit-cancel", compact=True, flat=True
                )

    def on_mount(self) -> None:
        name = self.query_one("#edit-name", Input)
        amount = self.query_one("#edit-amount", Input)
        name.cursor_position = len(name.value)
        amount.cursor_position = len(amount.value)
        name.focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "edit-save":
            self.save()
        elif event.button.id == "edit-cancel":
            self.action_cancel()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.save()

    def action_cancel(self) -> None:
        if not self.saving:
            self.dismiss()

    @work
    async def save(self) -> None:
        if self.saving:
            return
        name = self.query_one("#edit-name", Input).value.strip()
        amount = self.query_one("#edit-amount", Input).value.strip()
        message = self.query_one("#edit-message", Static)
        if not name:
            message.update("Enter an item name.")
            self.query_one("#edit-name", Input).focus()
            return

        self.saving = True
        form = self.query_one("#edit-item", VerticalScroll)
        form.disabled = True
        message.update("Saving item…")
        try:
            await self.save_item(name, amount)
        except UpstreamError as error:
            message.update(error.detail)
        else:
            self.dismiss()
        finally:
            self.saving = False
            form.disabled = False


class ShoppingPanes(Horizontal):
    def on_resize(self, event: Resize) -> None:
        self.set_class(event.size.width < 72, "narrow")


class ShoppingApp(App):
    TITLE = "buymeapy"
    CSS = """
    #panes { height: 1fr; }
    #list-pane { width: 1fr; }
    #item-pane { width: 2fr; }
    #panes.narrow { layout: vertical; }
    #panes.narrow > #list-pane { width: 100%; height: 1fr; }
    #panes.narrow > #item-pane { width: 100%; height: 2fr; }
    DataTable { height: 1fr; }
    #status { height: auto; }
    """
    BINDINGS = [
        ("tab", "focus_next", "Focus"),
        ("space", "toggle_item", "Check item"),
        ("a", "focus_add", "Add item"),
        ("e", "edit_item", "Edit item"),
        ("r", "refresh_items", "Refresh"),
        ("ctrl+q", "quit", "Quit"),
    ]

    def __init__(
        self,
        client: Client,
        credentials: Credentials,
        *,
        remember: Callable[[], None] | None = None,
    ):
        super().__init__()
        self.client = client
        self.credentials = credentials
        self.remember = remember
        self.list_id: str | None = None
        self.selected_list_id: str | None = None
        self.items: dict[str, Item] = {}
        self.pending_checks: dict[str, bool] = {}
        self.busy = False

    def compose(self) -> ComposeResult:
        with ShoppingPanes(id="panes"):
            with Vertical(id="list-pane"):
                yield Label("Shopping lists")
                yield DataTable(id="lists", cursor_type="row")
            with Vertical(id="item-pane"):
                yield Label("Items", id="item-title")
                yield DataTable(id="items", cursor_type="row")
                yield Input(
                    placeholder="New item · Enter to add", id="new-item"
                )
        yield Static(id="status", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        lists = self.query_one("#lists", DataTable)
        lists.add_column("List", key="name")
        lists.focus()
        items = self.query_one("#items", DataTable)
        items.add_column("Done", key="purchased")
        items.add_column("Item", key="name")
        items.add_column("Amount", key="amount")
        self.load_lists()

    def status(self, message: str = "") -> None:
        self.query_one("#status", Static).update(message)

    def report_error(self, error: UpstreamError) -> None:
        if error.status_code == 422:
            self.status(
                f"{error.detail}. Restart with buymeapy --login "
                "to sign in again."
            )
        else:
            self.status(error.detail)

    @work
    async def load_lists(self) -> None:
        self.busy = True
        self.status("Loading shopping lists…")
        initial_list_id = None
        try:
            if self.remember and not await self.client.credentials_are_valid(
                self.credentials
            ):
                raise UpstreamError(
                    422, "Buy Me a Pie rejected the account credentials"
                )
            lists = await self.client.lists(self.credentials)
            initial_list_id = str(lists[0].id) if lists else None
            self.selected_list_id = initial_list_id
            table = self.query_one("#lists", DataTable)
            table.clear()
            for shopping_list in lists:
                table.add_row(
                    Text(shopping_list.name), key=str(shopping_list.id)
                )
            self.status("" if lists else "No shopping lists")
            if initial_list_id is not None:
                await self.show_items(initial_list_id)
            if self.remember:
                try:
                    await asyncio.to_thread(self.remember)
                except (KeyringError, OSError):
                    self.status(
                        "Could not save credentials. This session still works."
                    )
                self.remember = None
        except UpstreamError as error:
            self.report_error(error)
        finally:
            self.busy = False
            self.open_deferred_list(initial_list_id)

    def set_list_title(self, list_id: str) -> None:
        name = self.query_one("#lists", DataTable).get_cell(list_id, "name")
        self.query_one("#item-title", Label).update(
            Text.assemble("Items · ", name)
        )

    async def show_items(
        self, list_id: str, *, row: int | None = None
    ) -> None:
        items = await self.client.items(self.credentials, list_id)
        table = self.query_one("#items", DataTable)
        if row is None:
            row = table.cursor_row if list_id == self.list_id else 0
        self.set_list_title(list_id)
        self.list_id = list_id
        self.items = {str(item.id): item for item in items}
        table.clear()
        for key, item in self.items.items():
            table.add_row(
                "✓" if item.purchased else "",
                Text(item.name),
                Text(item.amount),
                key=key,
            )
        if items:
            table.move_cursor(row=min(row, len(items) - 1))
        self.status("" if items else "No items in this list")

    def on_data_table_row_highlighted(
        self, event: DataTable.RowHighlighted
    ) -> None:
        if event.data_table.id == "lists" and event.row_key.value is not None:
            self.select_list(event.row_key.value)

    def select_list(self, list_id: str, *, refresh: bool = False) -> None:
        if list_id == self.selected_list_id and not refresh:
            return
        self.selected_list_id = list_id
        if self.busy or self.pending_checks:
            return

        table = self.query_one("#items", DataTable)
        row = table.cursor_row if list_id == self.list_id else 0
        self.list_id = None
        self.items.clear()
        table.clear()
        self.set_list_title(list_id)
        self.status("Loading items…")
        self.load_selected_list(list_id, row)

    @work(exclusive=True, group="list-selection")
    async def load_selected_list(self, list_id: str, row: int) -> None:
        try:
            await self.show_items(list_id, row=row)
        except UpstreamError as error:
            self.report_error(error)

    def open_deferred_list(self, previous_list_id: str | None) -> None:
        if (
            self.selected_list_id is not None
            and self.selected_list_id != previous_list_id
        ):
            self.select_list(self.selected_list_id, refresh=True)

    def action_refresh_items(self) -> None:
        if self.busy or self.pending_checks:
            return
        if self.selected_list_id is None:
            self.load_lists()
        else:
            self.select_list(self.selected_list_id, refresh=True)

    def action_focus_add(self) -> None:
        self.query_one("#new-item", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "new-item" and event.value.strip():
            self.add_item(event.value.strip(), event.input)

    @work
    async def add_item(self, name: str, field: Input) -> None:
        if self.busy or self.pending_checks or self.list_id is None:
            return
        self.busy = True
        list_id = self.list_id
        self.status("Adding item…")
        try:
            await self.client.add_item(self.credentials, list_id, name, "")
            if field.value.strip() == name:
                field.clear()
            await self.show_items(list_id)
        except UpstreamError as error:
            self.report_error(error)
        finally:
            self.busy = False
            self.open_deferred_list(list_id)

    def selected_item(self) -> Item | None:
        table = self.query_one("#items", DataTable)
        if not table.has_focus or not table.row_count:
            return None
        row = table.coordinate_to_cell_key(
            table.cursor_coordinate
        ).row_key.value
        return self.items.get(row) if row is not None else None

    def action_edit_item(self) -> None:
        if self.busy or self.list_id is None:
            return
        if self.pending_checks:
            self.status(
                "Wait for the checkmarks to finish saving before editing."
            )
            return
        item = self.selected_item()
        if item is not None:
            table = self.query_one("#items", DataTable)
            save = partial(self.save_item_edit, self.list_id, item, table)
            self.push_screen(EditItemScreen(item, save))

    async def save_item_edit(
        self,
        list_id: str,
        item: Item,
        table: DataTable,
        name: str,
        amount: str,
    ) -> None:
        await self.client.replace_item(
            self.credentials, list_id, item.id, name, amount, item.purchased
        )
        item.name = name
        item.amount = amount
        row = str(item.id)
        table.update_cell(row, "name", Text(name), update_width=True)
        table.update_cell(row, "amount", Text(amount), update_width=True)

    def action_toggle_item(self) -> None:
        if self.busy or self.list_id is None:
            return
        item = self.selected_item()
        if item is None:
            return
        row = str(item.id)
        table = self.query_one("#items", DataTable)

        was_empty = not self.pending_checks
        purchased = not self.pending_checks.get(row, item.purchased)
        self.pending_checks[row] = purchased
        table.update_cell(row, "purchased", "✓" if purchased else "")
        if was_empty:
            self.status("Saving checkmarks…")
            self.save_checks(self.list_id)

    @work
    async def save_checks(self, list_id: str) -> None:
        table = self.query_one("#items", DataTable)
        last_error = None
        while self.pending_checks:
            row = next(iter(self.pending_checks))
            purchased = self.pending_checks[row]
            item = self.items[row]
            try:
                await self.client.replace_item(
                    self.credentials,
                    list_id,
                    item.id,
                    item.name,
                    item.amount,
                    purchased,
                )
            except UpstreamError as error:
                last_error = error
            else:
                item.purchased = purchased

            desired = self.pending_checks.pop(row)
            if desired != purchased:
                # A newer toggle arrived during the write. Keep it queued.
                self.pending_checks[row] = desired
            else:
                table.update_cell(
                    row, "purchased", "✓" if item.purchased else ""
                )

        if last_error:
            self.report_error(last_error)
        else:
            self.status()
        self.open_deferred_list(list_id)

    async def action_quit(self) -> None:
        if self.pending_checks:
            self.status(
                "Wait for the checkmarks to finish saving before quitting."
            )
        else:
            await super().action_quit()
