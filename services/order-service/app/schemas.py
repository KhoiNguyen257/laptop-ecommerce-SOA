from typing import Literal

from pydantic import BaseModel, Field


class OrderItemInput(BaseModel):
    product_id: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)


class ShippingAddressInput(BaseModel):
    receiver_name: str = Field(..., min_length=1, max_length=150)
    receiver_phone: str = Field(..., min_length=8, max_length=20)
    address: str = Field(..., min_length=3)
    to_district_id: int = Field(..., gt=0)
    to_ward_code: str = Field(..., min_length=1, max_length=20)


class OrderCreateRequest(BaseModel):
    items: list[OrderItemInput] = Field(..., min_length=1)
    shipping_address: ShippingAddressInput


class OrderCancelRequest(BaseModel):
    cancel_reason: str | None = Field(default=None, max_length=500)


class PaymentStatusUpdateRequest(BaseModel):
    status: Literal["PAID", "FAILED"]
    transaction_id: str | None = None


class DeliveryStatusUpdateRequest(BaseModel):
    status: Literal["SHIPPING", "DELIVERED", "RETURNED"]
    tracking_code: str | None = Field(default=None, max_length=50)