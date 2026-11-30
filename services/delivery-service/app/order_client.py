from typing import Optional
import httpx
from fastapi import HTTPException

from app.config import settings


def _internal_headers() -> dict[str, str]:
    return {"X-Internal-Key": settings.INTERNAL_API_KEY}


async def get_order_internal(order_id: str) -> dict:
    """Lấy thông tin đơn hàng (user_id, status, shipping_address, items) từ Order Service."""
    url = f"{settings.ORDER_SERVICE_URL}/internal/v1/orders/{order_id}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, headers=_internal_headers())
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "error_code": "ORDER_SERVICE_UNAVAILABLE",
                "message": f"Không thể kết nối tới Order Service: {exc}",
            },
        )

    if resp.status_code == 404:
        raise HTTPException(
            status_code=404,
            detail={"error_code": "ORDER_NOT_FOUND", "message": "Không tìm thấy đơn hàng."},
        )

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail={
                "error_code": "ORDER_SERVICE_ERROR",
                "message": f"Order Service trả về lỗi {resp.status_code}",
            },
        )

    payload = resp.json()
    return payload.get("data", payload) if isinstance(payload, dict) else payload


async def update_order_delivery_status(
    order_id: str,
    status: str,
    tracking_code: Optional[str] = None,
) -> None:
    """Đồng bộ trạng thái SHIPPING / DELIVERED / RETURNED về Order Service."""
    url = f"{settings.ORDER_SERVICE_URL}/internal/v1/orders/{order_id}/delivery-status"
    body: dict[str, str] = {"status": status}
    if tracking_code:
        body["tracking_code"] = tracking_code

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.patch(url, headers=_internal_headers(), json=body)
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "error_code": "ORDER_SERVICE_UNAVAILABLE",
                "message": f"Không thể đồng bộ delivery-status về Order Service: {exc}",
            },
        )

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail={
                "error_code": "ORDER_SYNC_FAILED",
                "message": f"Order Service từ chối cập nhật delivery-status: {resp.text}",
            },
        )