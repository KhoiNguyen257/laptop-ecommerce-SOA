from decimal import Decimal
import httpx
from fastapi import HTTPException

from app.adapters.base import IShippingProvider
from app.config import settings


class GHNSandboxAdapter(IShippingProvider):
    provider_name = "GHN"

    def _headers(self) -> dict[str, str]:
        return {
            "Token": settings.GHN_TOKEN,
            "ShopId": str(settings.GHN_SHOP_ID),
            "Content-Type": "application/json",
        }

    async def calculate_fee(
        self,
        to_district_id: int,
        to_ward_code: str,
        weight_gram: int,
    ) -> Decimal:
        url = f"{settings.GHN_API_URL}/v2/shipping-order/fee"
        payload = {
            "service_type_id": 2,  # Hàng nhẹ / chuẩn thương mại điện tử
            "from_district_id": settings.GHN_FROM_DISTRICT_ID,
            "to_district_id": to_district_id,
            "to_ward_code": str(to_ward_code),
            "weight": weight_gram,
            "length": 40,
            "width": 30,
            "height": 10,
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, headers=self._headers(), json=payload)
        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=502,
                detail={"error_code": "GHN_UNAVAILABLE", "message": f"Lỗi kết nối GHN: {exc}"},
            )

        body = resp.json()
        if resp.status_code >= 400 or body.get("code") != 200:
            raise HTTPException(
                status_code=502,
                detail={
                    "error_code": "GHN_FEE_ERROR",
                    "message": body.get("message", "GHN không thể tính phí vận chuyển."),
                },
            )

        return Decimal(str(body["data"]["total"]))

    async def create_shipment(self, order_data: dict, weight_gram: int) -> dict:
        url = f"{settings.GHN_API_URL}/v2/shipping-order/create"
        addr = order_data.get("shipping_address") or {}

        # payment_type_id = 1: Shop trả phí ship (khớp chính sách Freeship cho khách)
        payload = {
            "payment_type_id": 1,
            "note": "Hàng điện tử giá trị cao - Laptop dễ vỡ",
            "required_note": "CHOXEMHANGKHONGTHU",
            "to_name": addr.get("receiver_name", "Khách hàng"),
            "to_phone": addr.get("receiver_phone", ""),
            "to_address": addr.get("address", ""),
            "to_ward_code": str(addr.get("to_ward_code", "")),
            "to_district_id": int(addr.get("to_district_id", 0)),
            "weight": weight_gram,
            "length": 40,
            "width": 30,
            "height": 10,
            "service_type_id": 2,
            "cod_amount": 0,  # Đã thanh toán trước qua VNPay
            "items": [
                {
                    "name": item.get("product_name") or item.get("product_name_snapshot", "Laptop"),
                    "quantity": int(item.get("quantity", 1)),
                    "price": int(float(item.get("unit_price", item.get("unit_price_snapshot", 0)))),
                }
                for item in order_data.get("items", [])
            ]
            or [{"name": "Laptop", "quantity": 1, "price": 0}],
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, headers=self._headers(), json=payload)
        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=502,
                detail={"error_code": "GHN_UNAVAILABLE", "message": f"Lỗi kết nối GHN: {exc}"},
            )

        body = resp.json()
        if resp.status_code >= 400 or body.get("code") != 200:
            raise HTTPException(
                status_code=502,
                detail={
                    "error_code": "GHN_CREATE_ERROR",
                    "message": body.get("message", "GHN từ chối tạo vận đơn."),
                },
            )

        data = body["data"]
        return {
            "tracking_code": data["order_code"],
            "shipping_fee": Decimal(str(data.get("total_fee", 0))),
        }