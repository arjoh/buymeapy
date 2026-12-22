from dataclasses import dataclass
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from ._resource_ids import validate_resource_id

ResourceId = Annotated[int | str, BeforeValidator(validate_resource_id)]


@dataclass(frozen=True, repr=False)
class Credentials:
    username: str
    pin: str


class ShoppingList(BaseModel):
    id: ResourceId
    name: str
    items_purchased: int = 0
    items_not_purchased: int = 0


class Item(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: ResourceId
    name: str = Field(validation_alias="title")
    amount: str = ""
    purchased: bool = Field(False, validation_alias="is_purchased")
    group_id: int | None = None
    updated_at: float | None = None


class CatalogItem(BaseModel):
    """Account-wide product, keyed by its case-sensitive name."""

    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(validation_alias="title")
    group_id: int = 0
    use_count: int = 0
    permanent: bool = False
    last_use: float | None = None
    updated_at: float | None = None


class UpstreamError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
