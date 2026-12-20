from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True, repr=False)
class Credentials:
    username: str
    pin: str


class ShoppingList(BaseModel):
    id: int | str
    name: str
    items_purchased: int = 0
    items_not_purchased: int = 0


class Item(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int | str
    name: str = Field(validation_alias="title")
    amount: str = ""
    purchased: bool = Field(False, validation_alias="is_purchased")


class UpstreamError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
