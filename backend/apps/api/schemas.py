"""Input schemas. Output shapes are defined by cards/schema/card-data.schema.json
(the shared contract) and verified by tests, so they are not duplicated here."""

from ninja import Field, Schema


class SignatureIn(Schema):
    author_name: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=500)


class SelectionIn(Schema):
    product_id: int
    full_name: str = Field(min_length=3, max_length=150)
    street: str = Field(min_length=3, max_length=200)
    postal_code: str = Field(pattern=r"^\d{2}-\d{3}$")
    city: str = Field(min_length=2, max_length=100)
    phone: str = Field(default="", max_length=20)


class ErrorOut(Schema):
    detail: str
