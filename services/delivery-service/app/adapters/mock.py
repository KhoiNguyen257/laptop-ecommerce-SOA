import uuid
from decimal import Decimal

from app.adapters.base import IShippingProvider


class MockShippingAdapter(IShippingProvider):
    """Chế độ dự phòng (DELIVERY_MODE=mock): không phụ thuộc mạng GHN Sandbox khi demo."""

    provider_name = "GHN_MOCK"

    async def calculate_fee(
        self,
        to_district_id: int,
        to_ward_code: str,
        weight_gram: int,
    ) -> Decimal:
        base_fee = 25000
        extra_steps = max(0, (weight_gram - 1000) // 500)
        return Decimal(base_fee + extra_steps * 3000)

    async def create_shipment(self, order_data: dict, weight_gram: int) -> dict:
        addr = order_data.get("shipping_address") or {}
        fee = await self.calculate_fee(
            to_district_id=int(addr.get("to_district_id", 1442)),
            to_ward_code=str(addr.get("to_ward_code", "21211")),
            weight_gram=weight_gram,
        )
        tracking_code = f"GHNMOCK{uuid.uuid4().hex[:8].upper()}"
        return {
            "tracking_code": tracking_code,
            "shipping_fee": fee,
        }