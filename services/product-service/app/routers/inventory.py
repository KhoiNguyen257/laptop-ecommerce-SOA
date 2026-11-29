from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, status
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.config import settings
from app.database import get_db
from app.dependencies import verify_internal_key
from app.responses import AppException, success_response
from app.schemas import InventoryOrderActionRequest, InventoryReserveRequest

router = APIRouter(
    prefix="/internal/v1/inventory",
    tags=["Internal Inventory"],
    dependencies=[Depends(verify_internal_key)],
)


def _to_object_id(product_id: str) -> ObjectId:
    try:
        return ObjectId(product_id)
    except (InvalidId, TypeError):
        raise AppException(
            message=f"Mã sản phẩm '{product_id}' không hợp lệ",
            error_code="INVALID_PRODUCT_ID",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


async def _rollback_reserved_items(db, reserved_ops: list[tuple[ObjectId, int]]) -> None:
    now = datetime.now(timezone.utc)
    for oid, qty in reserved_ops:
        await db["laptops"].update_one(
            {"_id": oid},
            {"$inc": {"reserved_stock": -qty}, "$set": {"updated_at": now}},
        )


@router.post("/reserve")
async def reserve_inventory(payload: InventoryReserveRequest):
    db = get_db()

    # 1. Kiểm tra Idempotency theo order_id
    existing_res = await db["stock_reservations"].find_one({"order_id": payload.order_id})
    if existing_res:
        if existing_res["status"] == "RESERVED":
            return success_response(
                data={
                    "order_id": existing_res["order_id"],
                    "items": existing_res["items"],
                },
                message="Tạm giữ tồn kho thành công (idempotent)",
            )
        raise AppException(
            message=f"Đơn hàng '{payload.order_id}' đã tồn tại phiên giữ kho ở trạng thái {existing_res['status']}",
            error_code="RESERVATION_STATE_CONFLICT",
            status_code=status.HTTP_409_CONFLICT,
        )

    # 2. Gộp số lượng nếu cùng một product_id xuất hiện nhiều lần trong giỏ
    merged_qty: dict[str, int] = {}
    for item in payload.items:
        merged_qty[item.product_id] = merged_qty.get(item.product_id, 0) + item.quantity

    parsed_items: list[tuple[str, ObjectId, int]] = [
        (pid, _to_object_id(pid), qty) for pid, qty in merged_qty.items()
    ]

    # 3. Kiểm tra tồn tại của tất cả sản phẩm trước khi giữ chỗ
    for pid, oid, _ in parsed_items:
        exists = await db["laptops"].find_one({"_id": oid, "is_active": True})
        if not exists:
            raise AppException(
                message=f"Không tìm thấy sản phẩm đang bán với mã '{pid}'",
                error_code="PRODUCT_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    # 4. Giữ chỗ nguyên tử từng sản phẩm; thiếu 1 món thì hoàn tác toàn bộ các món trước đó
    now = datetime.now(timezone.utc)
    reserved_ops: list[tuple[ObjectId, int]] = []
    snapshot_items: list[dict[str, Any]] = []

    for pid, oid, qty in parsed_items:
        updated_laptop = await db["laptops"].find_one_and_update(
            {
                "_id": oid,
                "is_active": True,
                "$expr": {
                    "$gte": [
                        {"$subtract": ["$total_stock", "$reserved_stock"]},
                        qty,
                    ]
                },
            },
            {
                "$inc": {"reserved_stock": qty},
                "$set": {"updated_at": now},
            },
            return_document=ReturnDocument.AFTER,
        )

        if not updated_laptop:
            await _rollback_reserved_items(db, reserved_ops)
            raise AppException(
                message=f"Sản phẩm '{pid}' không đủ tồn kho khả dụng (cần {qty})",
                error_code="INSUFFICIENT_STOCK",
                status_code=status.HTTP_409_CONFLICT,
                details={"product_id": pid, "requested_quantity": qty},
            )

        reserved_ops.append((oid, qty))
        snapshot_items.append(
            {
                "product_id": str(updated_laptop["_id"]),
                "sku": updated_laptop["sku"],
                "name": updated_laptop["name"],
                "specs": updated_laptop["specs"],
                "unit_price": updated_laptop["price"],
                "quantity": qty,
            }
        )

    # 5. Lưu phiếu giữ chỗ stock_reservations
    reservation_doc = {
        "order_id": payload.order_id,
        "items": snapshot_items,
        "status": "RESERVED",
        "created_at": now,
        "updated_at": now,
        "expires_at": now + timedelta(minutes=settings.RESERVATION_EXPIRE_MINUTES),
    }

    try:
        await db["stock_reservations"].insert_one(reservation_doc)
    except DuplicateKeyError:
        await _rollback_reserved_items(db, reserved_ops)
        existing_res = await db["stock_reservations"].find_one({"order_id": payload.order_id})
        if existing_res and existing_res["status"] == "RESERVED":
            return success_response(
                data={"order_id": existing_res["order_id"], "items": existing_res["items"]},
                message="Tạm giữ tồn kho thành công (idempotent)",
            )
        raise AppException(
            message="Xung đột phiên giữ kho đồng thời",
            error_code="RESERVATION_CONFLICT",
            status_code=status.HTTP_409_CONFLICT,
        )
    except Exception:
        await _rollback_reserved_items(db, reserved_ops)
        raise

    return success_response(
        data={"order_id": payload.order_id, "items": snapshot_items},
        message="Tạm giữ tồn kho thành công",
    )


@router.post("/commit")
async def commit_inventory(payload: InventoryOrderActionRequest):
    db = get_db()
    now = datetime.now(timezone.utc)

    # Chuyển trạng thái nguyên tử RESERVED -> COMMITTED trước để chống trừ kho 2 lần
    reservation = await db["stock_reservations"].find_one_and_update(
        {"order_id": payload.order_id, "status": "RESERVED"},
        {"$set": {"status": "COMMITTED", "updated_at": now}},
        return_document=ReturnDocument.AFTER,
    )

    if not reservation:
        existing = await db["stock_reservations"].find_one({"order_id": payload.order_id})
        if not existing:
            raise AppException(
                message=f"Không tìm thấy phiên giữ kho cho đơn hàng '{payload.order_id}'",
                error_code="RESERVATION_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if existing["status"] == "COMMITTED":
            return success_response(
                data={"order_id": payload.order_id, "status": "COMMITTED"},
                message="Đơn hàng đã được chốt trừ kho trước đó (idempotent)",
            )
        raise AppException(
            message=f"Không thể chốt kho từ trạng thái hiện tại: {existing['status']}",
            error_code="INVALID_RESERVATION_STATE",
            status_code=status.HTTP_409_CONFLICT,
        )

    for item in reservation["items"]:
        oid = ObjectId(item["product_id"])
        qty = int(item["quantity"])
        await db["laptops"].update_one(
            {"_id": oid},
            {
                "$inc": {"total_stock": -qty, "reserved_stock": -qty},
                "$set": {"updated_at": now},
            },
        )

    return success_response(
        data={"order_id": payload.order_id, "status": "COMMITTED"},
        message="Chốt trừ tồn kho vĩnh viễn thành công",
    )


@router.post("/release")
async def release_inventory(payload: InventoryOrderActionRequest):
    db = get_db()
    now = datetime.now(timezone.utc)

    reservation = await db["stock_reservations"].find_one_and_update(
        {"order_id": payload.order_id, "status": "RESERVED"},
        {"$set": {"status": "RELEASED", "updated_at": now}},
        return_document=ReturnDocument.AFTER,
    )

    if not reservation:
        existing = await db["stock_reservations"].find_one({"order_id": payload.order_id})
        if not existing:
            raise AppException(
                message=f"Không tìm thấy phiên giữ kho cho đơn hàng '{payload.order_id}'",
                error_code="RESERVATION_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if existing["status"] == "RELEASED":
            return success_response(
                data={"order_id": payload.order_id, "status": "RELEASED"},
                message="Đơn hàng đã được nhả tồn kho trước đó (idempotent)",
            )
        raise AppException(
            message=f"Không thể nhả kho từ trạng thái hiện tại: {existing['status']}",
            error_code="INVALID_RESERVATION_STATE",
            status_code=status.HTTP_409_CONFLICT,
        )

    for item in reservation["items"]:
        oid = ObjectId(item["product_id"])
        qty = int(item["quantity"])
        await db["laptops"].update_one(
            {"_id": oid},
            {
                "$inc": {"reserved_stock": -qty},
                "$set": {"updated_at": now},
            },
        )

    return success_response(
        data={"order_id": payload.order_id, "status": "RELEASED"},
        message="Nhả tồn kho tạm giữ thành công",
    )


@router.post("/restock")
async def restock_inventory(payload: InventoryOrderActionRequest):
    db = get_db()
    now = datetime.now(timezone.utc)

    reservation = await db["stock_reservations"].find_one_and_update(
        {"order_id": payload.order_id, "status": "COMMITTED"},
        {"$set": {"status": "RESTOCKED", "updated_at": now}},
        return_document=ReturnDocument.AFTER,
    )

    if not reservation:
        existing = await db["stock_reservations"].find_one({"order_id": payload.order_id})
        if not existing:
            raise AppException(
                message=f"Không tìm thấy phiên giữ kho cho đơn hàng '{payload.order_id}'",
                error_code="RESERVATION_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if existing["status"] == "RESTOCKED":
            return success_response(
                data={"order_id": payload.order_id, "status": "RESTOCKED"},
                message="Đơn hàng đã được hoàn kho trước đó (idempotent)",
            )
        raise AppException(
            message=f"Chỉ có thể hoàn kho cho đơn đã COMMITTED (hiện tại: {existing['status']})",
            error_code="INVALID_RESERVATION_STATE",
            status_code=status.HTTP_409_CONFLICT,
        )

    for item in reservation["items"]:
        oid = ObjectId(item["product_id"])
        qty = int(item["quantity"])
        await db["laptops"].update_one(
            {"_id": oid},
            {
                "$inc": {"total_stock": qty},
                "$set": {"updated_at": now},
            },
        )

    return success_response(
        data={"order_id": payload.order_id, "status": "RESTOCKED"},
        message="Cộng trả tồn kho thực tế thành công",
    )