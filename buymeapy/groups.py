"""Buy Me a Pie group colors and webapp-compatible ordering."""

from collections.abc import Mapping

from .models import CatalogItem, Item

GROUP_ORDER = (*range(7, 0, -1), *range(8, 29), 0)
GROUP_COLORS = {
    1: "#524DCF",
    2: "#864F9E",
    3: "#BA2E38",
    4: "#E57542",
    5: "#FF5699",
    6: "#75B35A",
    7: "#26B0C7",
    8: "#C1C12F",
    9: "#20A881",
    10: "#8FAECD",
    11: "#416362",
    12: "#F4B72F",
    13: "#A19080",
    14: "#931F54",
    15: "#4CC9F5",
    16: "#FF2966",
    17: "#C4B8CE",
    18: "#9E5E59",
    19: "#4F3C6D",
    20: "#5372C5",
    21: "#A85271",
    22: "#F57F03",
    23: "#957D41",
    24: "#4F99AA",
    25: "#FD9C69",
    26: "#DE2B17",
    27: "#797D88",
    28: "#B4CC8B",
}
_GROUP_RANK = {group: rank for rank, group in enumerate(GROUP_ORDER)}


def effective_group_id(item: Item, catalog: Mapping[str, CatalogItem]) -> int:
    """Prefer the exact-name catalog match, as the webapp does."""
    product = catalog.get(item.name)
    if product is not None:
        return product.group_id
    return item.group_id if item.group_id is not None else 0


def group_sort_key(group_id: int, name: str) -> tuple[int, str]:
    """Sort by webapp group order and then case-insensitive product name."""
    return _GROUP_RANK.get(group_id, _GROUP_RANK[0]), name.casefold()


def item_sort_key(
    item: Item, catalog: Mapping[str, CatalogItem]
) -> tuple[bool, float, str]:
    """Sort outstanding items by group and purchased items by latest update."""
    if item.purchased:
        timestamp = item.updated_at
        return True, -timestamp if timestamp is not None else float("inf"), ""
    rank, name = group_sort_key(effective_group_id(item, catalog), item.name)
    return False, rank, name
