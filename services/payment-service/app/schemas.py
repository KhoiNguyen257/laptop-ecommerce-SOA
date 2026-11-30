from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CreatePaymentRequest(BaseModel):
    # Tuyệt đối chỉ nhận order_id, không nhận amount từ Client để chống sửa giá
    order_id: UUID


class TransactionResponse(BaseModel):
    id: UUID
    order_id: UUID
    user_id: UUID
    amount: Decimal
    provider: str
    vnp_txn_ref: str
    vnp_transaction_no: Optional[str] = None
    status: str
    raw_callback_payload: Optional[dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)