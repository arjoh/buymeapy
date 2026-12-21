import asyncio
from collections.abc import Awaitable, Callable
from functools import partial

from keyring.errors import KeyringError
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.color import Color
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.events import Key, Resize
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Input,
    Label,
    Static,
)

from . import (
    GROUP_COLORS,
    GROUP_ORDER,
    CatalogItem,
    Credentials,
    Item,
    UpstreamError,
    effective_group_id,
    group_sort_key,
    item_sort_key,
)
from .aio import Client


class EditNameInput(Input):
    BINDINGS = [
        Binding("colon", "focus_amount", show=False, priority=True),
    ]

    def action_focus_amount(self) -> None:
        self.screen.query_one("#edit-amount", Input).focus()


class EditFields(Horizontal):
    DEFAULT_CSS = """
    EditFields { height: auto; }
    EditFields > Vertical { height: auto; }
    EditFields > #edit-name-field { width: 2fr; margin-right: 1; }
    EditFields > #edit-amount-field { width: 1fr; }
    EditFields Input {
        height: 1; background: $surface-lighten-1;
        padding: 0 1; border: none !important;
    }
    EditFields Input:focus { background: $surface-lighten-2; }
    EditFields.narrow { layout: vertical; }
    EditFields.narrow > Vertical { width: 100%; margin-right: 0; }
    """

    def on_resize(self, event: Resize) -> None:
        self.set_class(event.size.width < 40, "narrow")


class EditItemScreen(ModalScreen[None]):
    DEFAULT_CSS = """
    EditItemScreen { align: center middle; }
    #edit-item {
        width: 44;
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
        self,
        item: Item,
        save: Callable[[str, str, int | None], Awaitable[None]],
        color_for_name: Callable[[str], int],
    ) -> None:
        super().__init__()
        self.item = item
        self.save_item = save
        self.color_for_name = color_for_name
        self.saving = False

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="edit-item"):
            yield Label("Edit item")
            with EditFields():
                with Vertical(id="edit-name-field"):
                    yield Label("Name")
                    yield EditNameInput(
                        value=self.item.name,
                        id="edit-name",
                        compact=True,
                        select_on_focus=False,
                    )
                with Vertical(id="edit-amount-field"):
                    yield Label("Amount")
                    yield Input(
                        value=self.item.amount,
                        id="edit-amount",
                        compact=True,
                        select_on_focus=False,
                    )
            yield Label("Color")
            yield ColorPalette(self.color_for_name(self.item.name))
            yield ColorLegend()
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

    def on_input_changed(self, event: Input.Changed) -> None:
        palette = self.query_one(ColorPalette)
        if event.input.id == "edit-name" and not palette.explicit:
            palette.choose_color(self.color_for_name(event.value.strip()))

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
            palette = self.query_one(ColorPalette)
            await self.save_item(
                name, amount, palette.group_id if palette.explicit else None
            )
        except UpstreamError as error:
            message.update(error.detail)
        else:
            self.dismiss()
        finally:
            self.saving = False
            form.disabled = False


class CatalogSearchInput(Input):
    BINDINGS = [
        Binding("down", "focus_results", show=False, priority=True),
    ]

    def action_focus_results(self) -> None:
        table = self.screen.query_one("#catalog-items", DataTable)
        if table.row_count:
            table.move_cursor(row=0)
            table.focus()


class CatalogResultsTable(DataTable):
    def action_cursor_up(self) -> None:
        if self.cursor_row == 0:
            self.screen.query_one("#catalog-search", Input).focus()
        else:
            super().action_cursor_up()


class CatalogScreen(ModalScreen[str | None]):
    DEFAULT_CSS = """
    CatalogScreen { align: center middle; }
    #catalog-panel {
        width: 68; max-width: 100%; height: 85%; max-height: 100%;
        padding: 0 1; border: round $accent; background: $surface;
    }
    #catalog-search {
        height: 1; background: $surface-lighten-1;
        padding: 0 1; border: none !important;
    }
    #catalog-search:focus { background: $surface-lighten-2; }
    #catalog-items { height: 1fr; margin-top: 1; }
    #catalog-message { height: auto; }
    """
    BINDINGS = [
        ("escape", "cancel", "Cancel"),
        ("e", "edit_color", "Edit color"),
    ]

    def __init__(
        self,
        products: list[CatalogItem],
        save_color: Callable[[str, int], Awaitable[CatalogItem]],
        *,
        can_add: bool = True,
    ) -> None:
        super().__init__()
        self.products = sorted(
            products, key=lambda p: group_sort_key(p.group_id, p.name)
        )
        self.results: dict[str, CatalogItem] = {}
        self.save_color = save_color
        self.can_add = can_add
        self.saving = False

    def compose(self) -> ComposeResult:
        with Vertical(id="catalog-panel"):
            instructions = "Product catalog · e Edit color"
            if self.can_add:
                instructions += " · Enter to add"
            yield Label(instructions)
            yield CatalogSearchInput(
                placeholder="Search products",
                id="catalog-search",
                compact=True,
            )
            yield CatalogResultsTable(
                id="catalog-items", cursor_type="row", show_header=False
            )
            yield Static(id="catalog-message", markup=False)

    def on_mount(self) -> None:
        self.query_one("#catalog-items", DataTable).add_column("Product")
        self.show_results("")
        self.query_one("#catalog-search", Input).focus()

    def show_results(
        self, query: str, *, selected_name: str | None = None
    ) -> None:
        table = self.query_one("#catalog-items", DataTable)
        table.clear()
        self.results = {}
        for index, product in enumerate(self.products):
            if query.casefold() not in product.name.casefold():
                continue
            key = str(index)
            self.results[key] = product
            table.add_row(
                Text(
                    product.name, style=GROUP_COLORS.get(product.group_id, "")
                ),
                key=key,
            )
            if product.name == selected_name:
                table.move_cursor(row=table.row_count - 1)

    def on_input_changed(self, event: Input.Changed) -> None:
        self.show_results(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        table = self.query_one("#catalog-items", DataTable)
        if table.row_count:
            table.focus()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        product = self.results.get(event.row_key.value)
        if self.can_add and not self.saving and product is not None:
            self.dismiss(product.name)

    def action_edit_color(self) -> None:
        table = self.query_one("#catalog-items", DataTable)
        if self.saving or not table.has_focus or not table.row_count:
            return
        key = table.coordinate_to_cell_key(
            table.cursor_coordinate
        ).row_key.value
        product = self.results.get(key)
        if product is not None:
            self.app.push_screen(
                ColorPickerScreen(product.name, product.group_id),
                partial(self.color_selected, product),
            )

    def color_selected(
        self, product: CatalogItem, group_id: int | None
    ) -> None:
        if group_id is not None and group_id != product.group_id:
            self.save_product_color(product, group_id)

    @work
    async def save_product_color(
        self, product: CatalogItem, group_id: int
    ) -> None:
        if self.saving:
            return
        self.saving = True
        panel = self.query_one("#catalog-panel", Vertical)
        message = self.query_one("#catalog-message", Static)
        panel.disabled = True
        message.update("Saving color…")
        try:
            changed = await self.save_color(product.name, group_id)
        except UpstreamError as error:
            message.update(error.detail)
        else:
            self.products = sorted(
                [
                    changed if entry.name == product.name else entry
                    for entry in self.products
                ],
                key=lambda entry: group_sort_key(entry.group_id, entry.name),
            )
            query = self.query_one("#catalog-search", Input).value
            self.show_results(query, selected_name=changed.name)
            message.update("")
        finally:
            self.saving = False
            panel.disabled = False
            self.query_one("#catalog-items", DataTable).focus()

    def action_cancel(self) -> None:
        if not self.saving:
            self.dismiss(None)


class ColorLegend(Static):
    DEFAULT_CSS = "ColorLegend { height: auto; }"

    def __init__(self) -> None:
        super().__init__(
            "× No color · [✓] Selected", markup=False, id="color-hint"
        )


class ColorTile(Button):
    def __init__(self, group_id: int, selected: bool) -> None:
        super().__init__("", id=f"color-{group_id}", compact=True)
        self.group_id = group_id
        self.selected = selected
        self.tooltip = GROUP_COLORS.get(group_id, "No color")
        background = Color.parse(GROUP_COLORS.get(group_id, "#3a3a3a"))
        self.styles.background = background
        self.styles.color = background.get_contrast_text(alpha=1)
        self.styles.background_tint = "transparent"
        self.styles.tint = "transparent"
        self.styles.text_style = "bold"
        self.styles.line_pad = 0
        self.update_mark()

    def update_mark(self) -> None:
        if self.selected:
            self.label = "✓" if 0 < self.size.width < 3 else "[✓]"
        else:
            self.label = "×" if self.group_id == 0 else " "

    def on_resize(self, event: Resize) -> None:
        self.update_mark()


class ColorPalette(Grid):
    DEFAULT_CSS = """
    ColorPalette {
        grid-size: 10;
        grid-columns: 3;
        grid-rows: 1;
        grid-gutter: 0 1;
        height: 3;
    }
    ColorPalette.narrow { grid-size: 7; height: 5; }
    ColorPalette.very-narrow { grid-columns: 1fr; }
    ColorPalette ColorTile {
        width: 100%; min-width: 0; height: 1;
        padding: 0; border: none; color: auto;
    }
    """
    COLUMNS = 10
    NARROW_COLUMNS = 7

    def on_resize(self, event: Resize) -> None:
        self.set_class(event.size.width < 39, "narrow")
        self.set_class(event.size.width < 27, "very-narrow")

    def __init__(self, group_id: int) -> None:
        super().__init__(id="color-palette")
        self.group_id = group_id if group_id in GROUP_ORDER else 0
        self.explicit = False

    def compose(self) -> ComposeResult:
        for group in GROUP_ORDER:
            tile = ColorTile(group, group == self.group_id)
            tile.can_focus = tile.selected
            yield tile

    def choose_color(self, group_id: int, *, explicit: bool = False) -> None:
        self.group_id = group_id if group_id in GROUP_ORDER else 0
        self.explicit = self.explicit or explicit
        for tile in self.query(ColorTile):
            tile.selected = tile.group_id == self.group_id
            tile.can_focus = tile.selected
            tile.update_mark()
        if explicit:
            self.query_one(f"#color-{self.group_id}", ColorTile).focus()

    def on_key(self, event: Key) -> None:
        focused = self.screen.focused
        if not isinstance(focused, ColorTile):
            return
        columns = (
            self.NARROW_COLUMNS if self.has_class("narrow") else self.COLUMNS
        )
        offsets = {
            "left": -1,
            "right": 1,
            "up": -columns,
            "down": columns,
        }
        if event.key in offsets:
            index = GROUP_ORDER.index(focused.group_id) + offsets[event.key]
            if 0 <= index < len(GROUP_ORDER):
                self.choose_color(GROUP_ORDER[index], explicit=True)
            event.prevent_default()
            event.stop()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if isinstance(event.button, ColorTile):
            self.choose_color(event.button.group_id, explicit=True)
            event.stop()


class ColorPickerScreen(ModalScreen[int | None]):
    DEFAULT_CSS = """
    ColorPickerScreen { align: center middle; }
    #color-panel {
        width: 44; max-width: 100%; height: auto; max-height: 100%;
        padding: 0 1; border: round $accent; background: $surface;
    }
    #color-actions { height: auto; }
    #color-actions Button {
        min-width: 0; height: 1; border: none; background: transparent;
        margin-right: 1;
    }
    #color-actions Button:focus { text-style: reverse; }
    """
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, name: str, group_id: int) -> None:
        super().__init__()
        self.product_name = name
        self.group_id = group_id if group_id in GROUP_ORDER else 0

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="color-panel"):
            yield Label(Text(f"Color · {self.product_name}"))
            yield ColorPalette(self.group_id)
            yield ColorLegend()
            with Horizontal(id="color-actions"):
                yield Button("Save", id="color-save", compact=True, flat=True)
                yield Button(
                    "Cancel", id="color-cancel", compact=True, flat=True
                )

    def on_mount(self) -> None:
        self.query_one(f"#color-{self.group_id}", ColorTile).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "color-save":
            self.dismiss(self.query_one(ColorPalette).group_id)
        elif event.button.id == "color-cancel":
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ShoppingTable(DataTable):
    BINDINGS = [
        Binding("enter", "focus_add", "Add item", show=False),
    ]

    def action_focus_add(self) -> None:
        self.screen.query_one("#new-item", Input).focus()

    def action_cursor_down(self) -> None:
        if self.id == "items" and self.cursor_row >= self.row_count - 1:
            self.action_focus_add()
        else:
            super().action_cursor_down()


class NewItemInput(Input):
    BINDINGS = [
        Binding("up,escape", "focus_items", show=False, priority=True),
    ]

    def action_focus_items(self) -> None:
        self.screen.query_one("#items", DataTable).focus()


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
        ("c", "open_catalog", "Catalog"),
        ("r", "refresh_items", "Refresh"),
        ("q", "quit", "Quit"),
        Binding("escape,ctrl+q", "quit", "Quit", show=False),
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
        self.catalog: dict[str, CatalogItem] = {}
        self.catalog_error = ""
        self.catalog_dirty = True
        self.pending_checks: dict[str, bool] = {}
        self.busy = False

    def compose(self) -> ComposeResult:
        with ShoppingPanes(id="panes"):
            with Vertical(id="list-pane"):
                yield Label("Shopping lists")
                yield ShoppingTable(id="lists", cursor_type="row")
            with Vertical(id="item-pane"):
                yield Label("Items", id="item-title")
                yield ShoppingTable(id="items", cursor_type="row")
                yield NewItemInput(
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
            await self.load_catalog()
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

    async def load_catalog(self) -> None:
        try:
            products = await self.client.catalog(self.credentials)
        except UpstreamError as error:
            self.catalog = {}
            self.catalog_error = f"Catalog unavailable: {error.detail}"
            self.catalog_dirty = True
        else:
            self.catalog = {product.name: product for product in products}
            self.catalog_error = ""
            self.catalog_dirty = False

    def render_items(
        self, table: DataTable, *, row: int = 0, selected_id: str | None = None
    ) -> None:
        ordered = sorted(
            self.items.values(),
            key=lambda item: item_sort_key(item, self.catalog),
        )
        table.clear()
        for index, item in enumerate(ordered):
            key = str(item.id)
            group_id = effective_group_id(item, self.catalog)
            table.add_row(
                "✓" if item.purchased else "",
                Text(item.name, style=GROUP_COLORS.get(group_id, "")),
                Text(item.amount),
                key=key,
            )
            if key == selected_id:
                row = index
        if ordered:
            table.move_cursor(row=min(row, len(ordered) - 1))

    def current_row_id(self, table: DataTable) -> str | None:
        if not table.row_count:
            return None
        return table.coordinate_to_cell_key(
            table.cursor_coordinate
        ).row_key.value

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
        self.render_items(table, row=row)
        self.status(
            self.catalog_error or ("" if items else "No items in this list")
        )

    def on_data_table_row_highlighted(
        self, event: DataTable.RowHighlighted
    ) -> None:
        if event.data_table.id == "lists" and event.row_key.value is not None:
            self.select_list(event.row_key.value)

    def select_list(
        self,
        list_id: str,
        *,
        refresh: bool = False,
        refresh_catalog: bool = False,
    ) -> None:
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
        self.load_selected_list(list_id, row, refresh_catalog=refresh_catalog)

    @work(exclusive=True, group="list-selection")
    async def load_selected_list(
        self, list_id: str, row: int, *, refresh_catalog: bool = False
    ) -> None:
        try:
            if refresh_catalog:
                await self.load_catalog()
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
            self.select_list(
                self.selected_list_id, refresh=True, refresh_catalog=True
            )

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
            if name not in self.catalog:
                self.catalog_dirty = True
            await self.show_items(list_id)
        except UpstreamError as error:
            self.report_error(error)
        finally:
            self.busy = False
            self.open_deferred_list(list_id)

    def action_open_catalog(self) -> None:
        if (
            self.busy
            or self.pending_checks
            or (self.list_id is None and self.selected_list_id is not None)
        ):
            return
        if self.catalog_dirty:
            self.refresh_and_open_catalog()
        else:
            self.open_catalog_screen()

    def open_catalog_screen(self) -> None:
        table = self.query_one("#items", DataTable)
        self.push_screen(
            CatalogScreen(
                list(self.catalog.values()),
                partial(self.update_catalog_color, table),
                can_add=self.list_id is not None,
            ),
            self.catalog_selected,
        )

    @work
    async def refresh_and_open_catalog(self) -> None:
        if (
            self.busy
            or self.pending_checks
            or (self.list_id is None and self.selected_list_id is not None)
        ):
            return
        self.busy = True
        list_id = self.list_id
        self.status("Loading product catalog…")
        try:
            await self.load_catalog()
            self.render_items(
                self.query_one("#items", DataTable),
                selected_id=self.current_row_id(
                    self.query_one("#items", DataTable)
                ),
            )
            self.status(self.catalog_error)
            if not self.catalog_error and self.selected_list_id == list_id:
                self.open_catalog_screen()
        finally:
            self.busy = False
            self.open_deferred_list(list_id)

    def catalog_selected(self, name: str | None) -> None:
        if name is not None:
            field = self.query_one("#new-item", Input)
            self.add_item(name, field)

    async def update_catalog_color(
        self, table: DataTable, name: str, group_id: int
    ) -> CatalogItem:
        product = await self.client.set_item_group(
            self.credentials, name, group_id
        )
        self.catalog[product.name] = product
        self.render_items(table, selected_id=self.current_row_id(table))
        return product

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

            def color_for_name(name: str) -> int:
                if name == item.name:
                    return effective_group_id(item, self.catalog)
                product = self.catalog.get(name)
                return product.group_id if product is not None else 0

            self.push_screen(EditItemScreen(item, save, color_for_name))

    async def save_item_edit(
        self,
        list_id: str,
        item: Item,
        table: DataTable,
        name: str,
        amount: str,
        group_id: int | None,
    ) -> None:
        item_changed = name != item.name or amount != item.amount
        if item_changed:
            updated = await self.client.replace_item(
                self.credentials,
                list_id,
                item.id,
                name,
                amount,
                item.purchased,
            )
            if updated is not None and updated.updated_at is not None:
                item.updated_at = updated.updated_at
            if name != item.name and name not in self.catalog:
                self.catalog_dirty = True
            item.name = name
            item.amount = amount
            self.render_items(table, selected_id=str(item.id))
        product = self.catalog.get(name)
        if group_id is not None and (
            product is None or group_id != product.group_id
        ):
            try:
                await self.update_catalog_color(table, name, group_id)
            except UpstreamError as error:
                if item_changed:
                    raise UpstreamError(
                        error.status_code, f"Item saved; color: {error.detail}"
                    ) from error
                raise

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
                updated = await self.client.replace_item(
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
                if updated is not None and updated.updated_at is not None:
                    item.updated_at = updated.updated_at

            desired = self.pending_checks.pop(row)
            if desired != purchased:
                # A newer toggle arrived during the write. Keep it queued.
                self.pending_checks[row] = desired
            else:
                table.update_cell(
                    row, "purchased", "✓" if item.purchased else ""
                )

        # Do not move rows until the entire optimistic check queue is settled.
        self.render_items(table, selected_id=self.current_row_id(table))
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
