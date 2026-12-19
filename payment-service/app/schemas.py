from pydantic import BaseModel, ConfigDict, Field
from decimal import Decimal


class MoneySchema(BaseModel):
    money: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class PaymentCommand(BaseModel):
    order_id: int = Field(gt=0)
    user_id: int = Field(gt=0)
    driver_id: int = Field(gt=0)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class PaymentResponceSchema(BaseModel):
    id: int
    user_id: int
    money: Decimal = Field(alias="balance")
    model_config = ConfigDict(
                from_attributes=True,
                populate_by_name=True)
