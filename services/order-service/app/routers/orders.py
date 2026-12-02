import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user_id
from app.inventory_client import release_stock, reserve_stock
from app.models import Order, OrderItem
from app.responses import AppException, success_response
from app.schemas import OrderCancelRequest, OrderCreateRequest

router = APIRouter(prefix="/api/v1/orders", tags=["Orders"])

OrderStatusLiteral = Literal[
    "PENDING_PAYMENT",
    "PAID",
    "PACKING",
    "SHIPPING",
    "DELIVERED",
    "CANCELLED",
]


def _serialize_order(order: Order) -> dict[str, Any]:
    return {
        "order_id": str(order.id),
        "user_id": str(order.user_id),
        "status": order.status,
        "subtotal_amount": float(order.subtotal_amount),
        "shipping_fee": float(order.shipping_fee),
        "total_amount": float(order.total_amount),
        "shipping_address": {
            "receiver_name": order.receiver_name,
            "receiver_phone": order.receiver_phone,
            "address": order.shipping_address,
            "to_district_id": order.to_district_id,
            "to_ward_code": order.to_ward_code,
        },
        "tracking_code": order.tracking_code,
        "cancel_reason": order.cancel_reason,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        "items": [
            {
                "product_id": item.product_id,
                "sku_snapshot": item.sku_snapshot,
                "product_name_snapshot": item.product_name_snapshot,
                "specs_snapshot": item.specs_snapshot,
                "unit_price_snapshot": float(item.unit_price_snapshot),
                "quantity": item.quantity,
            }
            for item in order.items
        ],
    }


def _parse_order_uuid(order_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(order_id)
    except ValueError:
        raise AppException(
            message="Mã đơn hàng (order_id) không đúng định dạng UUID",
            error_code="INVALID_ORDER_ID",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreateRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    # 1. Sinh trước UUIDv4 cho đơn hàng
    order_id = uuid.uuid4()

    # 2. Gọi Product Service giữ chỗ tồn kho & lấy snapshot giá/cấu hình
    reserve_data = await reserve_stock(
        order_id=str(order_id),
        items=[item.model_dump() for item in payload.items],
    )
    snapshot_items = reserve_data.get("items", [])
    if not snapshot_items:
        raise AppException(
            message="Product Service không trả về danh sách sản phẩm đã giữ chỗ",
            error_code="INVALID_INVENTORY_RESPONSE",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    # 3. Tính tiền theo chính sách Freeship (shipping_fee = 0)
    subtotal_amount = sum(
        (Decimal(str(it["unit_price"])) * int(it["quantity"]) for it in snapshot_items),
        Decimal("0.00"),
    )
    shipping_fee = Decimal("0.00")
    total_amount = subtotal_amount
    now = datetime.now(timezone.utc)

    # 4. Lưu Order + OrderItems trong 1 transaction; lỗi DB -> Saga Rollback nhả kho
    try:
        order = Order(
            id=order_id,
            user_id=user_id,
            status="PENDING_PAYMENT",
            subtotal_amount=subtotal_amount,
            shipping_fee=shipping_fee,
            total_amount=total_amount,
            receiver_name=payload.shipping_address.receiver_name.strip(),
            receiver_phone=payload.shipping_address.receiver_phone.strip(),
            shipping_address=payload.shipping_address.address.strip(),
            to_district_id=payload.shipping_address.to_district_id,
            to_ward_code=payload.shipping_address.to_ward_code.strip(),
            created_at=now,
            updated_at=now,
        )

        for it in snapshot_items:
            order.items.append(
                OrderItem(
                    product_id=str(it["product_id"]),
                    sku_snapshot=str(it["sku"]),
                    product_name_snapshot=str(it["name"]),
                    specs_snapshot=it["specs"],
                    unit_price_snapshot=Decimal(str(it["unit_price"])),
                    quantity=int(it["quantity"]),
                )
            )

        db.add(order)
        db.commit()
        db.refresh(order)
    except Exception:
        db.rollback()
        try:
            await release_stock(str(order_id))
        except Exception:
            pass
        raise AppException(
            message="Không thể lưu đơn hàng vào cơ sở dữ liệu; đã tự động hoàn tác giữ kho",
            error_code="ORDER_DB_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    return success_response(
        data=_serialize_order(order),
        message="Tạo đơn hàng thành công, vui lòng thanh toán",
        status_code=status.HTTP_201_CREATED,
    )


@router.get("/my-orders")
async def get_my_orders(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Order)
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
    )
    orders = db.scalars(stmt).all()
    items = [_serialize_order(o) for o in orders]
    return success_response(
        data={"items": items, "total": len(items)},
        message="Lấy danh sách đơn hàng cá nhân thành công",
    )


@router.get("")
async def list_all_orders(
    status_filter: OrderStatusLiteral | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    stmt = select(Order).order_by(Order.created_at.desc())
    if status_filter is not None:
        stmt = stmt.where(Order.status == status_filter)
    orders = db.scalars(stmt).all()
    items = [_serialize_order(o) for o in orders]
    return success_response(
        data={"items": items, "total": len(items)},
        message="Lấy danh sách toàn bộ đơn hàng thành công",
    )


@router.post("/{order_id}/cancel")
async def cancel_order(
    order_id: str,
    payload: OrderCancelRequest | None = Body(default=None),
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    oid = _parse_order_uuid(order_id)
    order = db.execute(
    select(Order).where(Order.id == oid).with_for_update()
    ).scalar_one_or_none()
    if not order:
        raise AppException(
            message="Không tìm thấy đơn hàng",
            error_code="ORDER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if order.user_id != user_id:
        raise AppException(
            message="Bạn không có quyền hủy đơn hàng của người khác",
            error_code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if order.status != "PENDING_PAYMENT":
        raise AppException(
            message="Chỉ được phép hủy đơn hàng khi đang ở trạng thái PENDING_PAYMENT",
            error_code="ORDER_CANNOT_BE_CANCELLED",
            status_code=status.HTTP_409_CONFLICT,
        )

    await release_stock(str(order.id))
    order.status = "CANCELLED"
    order.cancel_reason = (
        payload.cancel_reason.strip()
        if payload and payload.cancel_reason and payload.cancel_reason.strip()
        else "Khách hàng chủ động hủy đơn"
    )
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(order)

    return success_response(
        data=_serialize_order(order),
        message="Hủy đơn hàng và nhả tồn kho thành công",
    )


@router.patch("/{order_id}/pack")
async def pack_order(
    order_id: str,
    db: Session = Depends(get_db),
):
    oid = _parse_order_uuid(order_id)
    order = db.execute(
    select(Order).where(Order.id == oid).with_for_update()
    ).scalar_one_or_none()
    if not order:
        raise AppException(
            message="Không tìm thấy đơn hàng",
            error_code="ORDER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if order.status != "PAID":
        raise AppException(
            message=f"Chỉ có thể đóng gói đơn đã thanh toán PAID (hiện tại: {order.status})",
            error_code="INVALID_ORDER_STATUS",
            status_code=status.HTTP_409_CONFLICT,
        )

    order.status = "PACKING"
    order.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(order)

    return success_response(
        data=_serialize_order(order),
        message="Xác nhận đóng gói đơn hàng (PACKING) thành công",
    )