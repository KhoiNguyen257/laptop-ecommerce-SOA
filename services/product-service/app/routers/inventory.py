from datetime import datetime, timedelta, timezone
from typing import Any, Callable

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

IN_PROGRESS_STALE_SECONDS = 30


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


async def _transition_and_apply_stock(
    order_id: str,
    from_status: str,
    in_progress_status: str,
    target_status: str,
    inc_builder: Callable[[int], dict[str, int]],
    idempotent_message: str,
    success_message: str,
):
    db = get_db()
    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(seconds=IN_PROGRESS_STALE_SECONDS)

    # 1. Chiếm quyền xử lý nguyên tử sang trạng thái trung gian
    # Cho phép tiếp quản lại nếu tiến trình trước đó bị treo quá 30 giây
    reservation = await db["stock_reservations"].find_one_and_update(
        {
            "order_id": order_id,
            "$or": [
                {"status": from_status},
                {"status": in_progress_status, "updated_at": {"$lt": stale_before}},
            ],
        },
        {"$set": {"status": in_progress_status, "updated_at": now}},
        return_document=ReturnDocument.AFTER,
    )

    if not reservation:
        existing = await db["stock_reservations"].find_one({"order_id": order_id})
        if not existing:
            raise AppException(
                message=f"Không tìm thấy phiên giữ kho cho đơn hàng '{order_id}'",
                error_code="RESERVATION_NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if existing["status"] == target_status:
            return success_response(
                data={"order_id": order_id, "status": target_status},
                message=idempotent_message,
            )
        if existing["status"] == in_progress_status:
            raise AppException(
                message="Phiên giữ kho đang được xử lý bởi yêu cầu khác, vui lòng thử lại",
                error_code="RESERVATION_IN_PROGRESS",
                status_code=status.HTTP_409_CONFLICT,
            )
        raise AppException(
            message=f"Không thể chuyển sang {target_status} từ trạng thái hiện tại: {existing['status']}",
            error_code="INVALID_RESERVATION_STATE",
            status_code=status.HTTP_409_CONFLICT,
        )

    # 2. Chỉ cập nhật các sản phẩm chưa được áp dụng trong applied_actions
    applied_ids = set((reservation.get("applied_actions") or {}).get(target_status, []))

    for item in reservation["items"]:
        pid = item["product_id"]
        if pid in applied_ids:
            continue

        oid = ObjectId(pid)
        qty = int(item["quantity"])
        step_time = datetime.now(timezone.utc)

        await db["laptops"].update_one(
            {"_id": oid},
            {
                "$inc": inc_builder(qty),
                "$set": {"updated_at": step_time},
            },
        )
        await db["stock_reservations"].update_one(
            {"_id": reservation["_id"]},
            {
                "$addToSet": {f"applied_actions.{target_status}": pid},
                "$set": {"updated_at": step_time},
            },
        )

    # 3. Chốt trạng thái cuối cùng sau khi toàn bộ sản phẩm đã cập nhật xong
    await db["stock_reservations"].update_one(
        {"_id": reservation["_id"]},
        {"$set": {"status": target_status, "updated_at": datetime.now(timezone.utc)}},
    )

    return success_response(
        data={"order_id": order_id, "status": target_status},
        message=success_message,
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

    # 2. Gộp số lượng và sắp xếp theo product_id tăng dần để tránh Livelock
    merged_qty: dict[str, int] = {}
    for item in payload.items:
        merged_qty[item.product_id] = merged_qty.get(item.product_id, 0) + item.quantity

    parsed_items: list[tuple[str, ObjectId, int]] = [
        (pid, _to_object_id(pid), qty) for pid, qty in sorted(merged_qty.items())
    ]

    # 3. Kiểm tra tồn tại toàn bộ sản phẩm bằng 1 truy vấn $in duy nhất
    oids = [oid for _, oid, _ in parsed_items]
    found_docs = await db["laptops"].find(
        {"_id": {"$in": oids}, "is_active": True},
        {"_id": 1},
    ).to_list(length=len(oids))
    found_ids = {str(doc["_id"]) for doc in found_docs}

    missing_ids = [pid for pid, _, _ in parsed_items if pid not in found_ids]
    if missing_ids:
        raise AppException(
            message=f"Không tìm thấy sản phẩm đang bán với mã '{missing_ids[0]}'",
            error_code="PRODUCT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
            details={"missing_product_ids": missing_ids},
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
        "applied_actions": {},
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
    return await _transition_and_apply_stock(
        order_id=payload.order_id,
        from_status="RESERVED",
        in_progress_status="COMMITTING",
        target_status="COMMITTED",
        inc_builder=lambda qty: {"total_stock": -qty, "reserved_stock": -qty},
        idempotent_message="Đơn hàng đã được chốt trừ kho trước đó (idempotent)",
        success_message="Chốt trừ tồn kho vĩnh viễn thành công",
    )


@router.post("/release")
async def release_inventory(payload: InventoryOrderActionRequest):
    return await _transition_and_apply_stock(
        order_id=payload.order_id,
        from_status="RESERVED",
        in_progress_status="RELEASING",
        target_status="RELEASED",
        inc_builder=lambda qty: {"reserved_stock": -qty},
        idempotent_message="Đơn hàng đã được nhả tồn kho trước đó (idempotent)",
        success_message="Nhả tồn kho tạm giữ thành công",
    )


@router.post("/restock")
async def restock_inventory(payload: InventoryOrderActionRequest):
    return await _transition_and_apply_stock(
        order_id=payload.order_id,
        from_status="COMMITTED",
        in_progress_status="RESTOCKING",
        target_status="RESTOCKED",
        inc_builder=lambda qty: {"total_stock": qty},
        idempotent_message="Đơn hàng đã được hoàn kho trước đó (idempotent)",
        success_message="Cộng trả tồn kho thực tế thành công",
    )