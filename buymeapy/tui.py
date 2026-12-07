import asyncio
from collections.abc import Callable

from keyring.errors import KeyringError
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Footer, Input, Label, Static

from . import Credentials, Item, UpstreamError
from .aio import Client


class ShoppingApp(App):
    TITLE = "BuyMeAPy"
    CSS = """
    #panes { height: 1fr; }
    #list-pane { width: 1fr; }
    #item-pane { width: 2fr; }
    DataTable { height: 1fr; }
    #status { height: auto; }
    """
    BINDINGS = [
        ("tab", "focus_next", "Focus"),
        ("space", "toggle_item", "Check item"),
        ("a", "focus_add", "Add item"),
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
        self.items: dict[str, Item] = {}
        self.pending_checks: dict[str, bool] = {}
        self.busy = False

    def compose(self) -> ComposeResult:
        with Horizontal(id="panes"):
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
        items.add_columns("Item", "Amount")
        self.load_lists()

    def status(self, message: str = "") -> None:
        self.query_one("#status", Static).update(message)

    def report_error(self, error: UpstreamError) -> None:
        if error.status_code == 422:
            self.status(
                f"{error.detail}. Restart with --tui --login to sign in again."
            )
        else:
            self.status(error.detail)

    @work
    async def load_lists(self) -> None:
        self.busy = True
        self.status("Loading shopping lists…")
        try:
            lists = await self.client.lists(self.credentials)
            table = self.query_one("#lists", DataTable)
            table.clear()
            for shopping_list in lists:
                table.add_row(
                    Text(shopping_list.name), key=str(shopping_list.id)
                )
            self.status("" if lists else "No shopping lists")
            if lists:
                await self.show_items(str(lists[0].id))
            if self.remember:
                try:
                    await asyncio.to_thread(self.remember)
                except KeyringError, OSError:
                    self.status(
                        "Could not save credentials. This session still works."
                    )
                self.remember = None
        except UpstreamError as error:
            self.report_error(error)
        finally:
            self.busy = False

    async def show_items(self, list_id: str) -> None:
        items = await self.client.items(self.credentials, list_id)
        table = self.query_one("#items", DataTable)
        row = table.cursor_row if list_id == self.list_id else 0
        name = self.query_one("#lists", DataTable).get_cell(list_id, "name")
        self.query_one("#item-title", Label).update(
            Text.assemble("Items · ", name)
        )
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

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "lists" and event.row_key.value is not None:
            self.select_list(event.row_key.value)

    @work
    async def select_list(self, list_id: str) -> None:
        if self.busy or self.pending_checks:
            return
        self.busy = True
        self.status("Loading items…")
        try:
            await self.show_items(list_id)
        except UpstreamError as error:
            self.report_error(error)
        finally:
            self.busy = False

    def action_refresh_items(self) -> None:
        if self.busy or self.pending_checks:
            return
        if self.list_id is None:
            self.load_lists()
        else:
            self.select_list(self.list_id)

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

    def action_toggle_item(self) -> None:
        if self.busy or self.list_id is None:
            return
        table = self.query_one("#items", DataTable)
        if not table.has_focus or not table.row_count:
            return
        row = table.coordinate_to_cell_key(
            table.cursor_coordinate
        ).row_key.value
        if row is None or row not in self.items:
            return

        was_empty = not self.pending_checks
        purchased = not self.pending_checks.get(row, self.items[row].purchased)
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

    async def action_quit(self) -> None:
        if self.pending_checks:
            self.status(
                "Wait for the checkmarks to finish saving before quitting."
            )
        else:
            await super().action_quit()
