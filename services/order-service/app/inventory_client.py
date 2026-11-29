from typing import Any

import httpx
from fastapi import status

from app.config import settings
from app.responses import AppException


async def _post_inventory(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    url = f"{settings.PRODUCT_SERVICE_URL.rstrip('/')}{path}"
    headers = {"X-Internal-Key": settings.INTERNAL_API_KEY}

    try:
        async with httpx.AsyncClient(timeout=settings.INTERNAL_HTTP_TIMEOUT) as client:
            resp = await client.post(url, json=payload, headers=headers)
    except httpx.TimeoutException:
        raise AppException(
            message="Product Service phản hồi quá thời gian quy định",
            error_code="PRODUCT_SERVICE_TIMEOUT",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
    except httpx.RequestError:
        raise AppException(
            message="Không thể kết nối tới Product Service",
            error_code="PRODUCT_SERVICE_UNAVAILABLE",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    try:
        body = resp.json()
    except ValueError:
        body = {}

    if resp.status_code >= 400:
        raise AppException(
            message=body.get("message", "Lỗi nghiệp vụ khi đồng bộ tồn kho với Product Service"),
            error_code=body.get("error_code", "INVENTORY_SYNC_ERROR"),
            status_code=resp.status_code if resp.status_code < 500 else status.HTTP_502_BAD_GATEWAY,
            details=body.get("details"),
        )

    return body.get("data", {})


async def reserve_stock(order_id: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    return await _post_inventory(
        "/internal/v1/inventory/reserve",
        {"order_id": order_id, "items": items},
    )


async def commit_stock(order_id: str) -> dict[str, Any]:
    return await _post_inventory(
        "/internal/v1/inventory/commit",
        {"order_id": order_id},
    )


async def release_stock(order_id: str) -> dict[str, Any]:
    return await _post_inventory(
        "/internal/v1/inventory/release",
        {"order_id": order_id},
    )


async def restock_stock(order_id: str) -> dict[str, Any]:
    return await _post_inventory(
        "/internal/v1/inventory/restock",
        {"order_id": order_id},
    )