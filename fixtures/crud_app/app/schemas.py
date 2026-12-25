from pydantic import BaseModel, Field


class ItemIn(BaseModel):
    title: str = Field(min_length=1)
    price: float = Field(gt=0)


class ItemOut(ItemIn):
    id: int


class UserIn(BaseModel):
    name: str
