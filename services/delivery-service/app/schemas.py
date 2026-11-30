from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CalculateFeeRequest(BaseModel):
    to_district_id: int = Field(..., gt=0)
    to_ward_code: str = Field(..., min_length=1)
    weight_gram: int = Field(default=2500, gt=0, le=30000)


class CreateShipmentRequest(BaseModel):
    order_id: UUID
    weight_gram: int = Field(default=2500, gt=0, le=30000)


class GHNWebhookRequest(BaseModel):
    OrderCode: str = Field(..., min_length=1)
    Status: str = Field(..., min_length=1)

    # Cho phép giữ nguyên toàn bộ các trường phụ GHN gửi kèm để lưu raw_webhook_logs
    model_config = ConfigDict(extra="allow")


class ShipmentResponse(BaseModel):
    id: UUID
    order_id: UUID
    provider: str
    tracking_code: str
    shipping_fee: Decimal
    weight_gram: int
    receiver_info: dict[str, Any]
    status: str
    raw_webhook_logs: Optional[Any] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)