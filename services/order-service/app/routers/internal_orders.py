import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import verify_internal_key
from app.inventory_client import commit_stock, release_stock, restock_stock
from app.models import Order
from app.responses import AppException, success_response
from app.schemas import DeliveryStatusUpdateRequest, PaymentStatusUpdateRequest

RETURNED_CANCEL_REASON = "Giao hàng thất bại / Hoàn hàng từ GHN"

router = APIRouter(
    prefix="/internal/v1/orders",
    tags=["Internal Orders"],
    dependencies=[Depends(verify_internal_key)],
)


def _get_order_or_404(db: Session, order_id: str, lock: bool = False) -> Order:
    try:
        oid = uuid.UUID(order_id)
    except ValueError:
        raise AppException(
            message="Mã đơn hàng (order_id) không đúng định dạng UUID",
            error_code="INVALID_ORDER_ID",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if lock:
        stmt = select(Order).where(Order.id == oid).with_for_update()
        order = db.execute(stmt).scalar_one_or_none()
    else:
        order = db.get(Order, oid)

    if not order:
        raise AppException(
            message=f"Không tìm thấy đơn hàng '{order_id}'",
            error_code="ORDER_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return order


@router.get("/{order_id}")
async def get_order_internal(order_id: str, db: Session = Depends(get_db)):
    order = _get_order_or_404(db, order_id, lock=False)

    items_data = []
    total_weight_gram = 0
    for item in order.items:
        specs = item.specs_snapshot or {}
        unit_weight = int(specs.get("weight_gram", 2000))
        total_weight_gram += unit_weight * item.quantity
        items_data.append(
            {
                "product_id": item.product_id,
                "sku": item.sku_snapshot,
                "product_name": item.product_name_snapshot,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price_snapshot),
                "weight_gram": unit_weight,
            }
        )

    return success_response(
        data={
            "order_id": str(order.id),
            "user_id": str(order.user_id),
            "status": order.status,
            "total_amount": float(order.total_amount),
            "total_weight_gram": total_weight_gram,
            "items": items_data,
            "shipping_address": {
                "receiver_name": order.receiver_name,
                "receiver_phone": order.receiver_phone,
                "address": order.shipping_address,
                "to_district_id": order.to_district_id,
                "to_ward_code": order.to_ward_code,
            },
        },
        message="Lấy thông tin đơn hàng nội bộ thành công",
    )


@router.patch("/{order_id}/payment-status")
async def update_payment_status(
    order_id: str,
    payload: PaymentStatusUpdateRequest,
    db: Session = Depends(get_db),
):
    order = _get_order_or_404(db, order_id, lock=True)
    now = datetime.now(timezone.utc)

    if payload.status == "PAID":
        if order.status in ("PAID", "PACKING", "SHIPPING", "DELIVERED"):
            return success_response(
                data={"order_id": str(order.id), "status": order.status},
                message="Đơn hàng đã được ghi nhận thanh toán trước đó (idempotent)",
            )
        if order.status != "PENDING_PAYMENT":
            raise AppException(
                message=f"Không thể cập nhật PAID cho đơn ở trạng thái {order.status}",
                error_code="INVALID_ORDER_STATUS",
                status_code=status.HTTP_409_CONFLICT,
            )

        await commit_stock(str(order.id))
        order.status = "PAID"
        order.updated_at = now
        db.commit()
        db.refresh(order)
        return success_response(
            data={
                "order_id": str(order.id),
                "status": order.status,
                "transaction_id": payload.transaction_id,
            },
            message="Cập nhật đơn hàng PAID và chốt trừ kho thành công",
        )

    # Trường hợp payload.status == "FAILED"
    if order.status == "CANCELLED":
        return success_response(
            data={"order_id": str(order.id), "status": order.status},
            message="Đơn hàng đã ở trạng thái CANCELLED trước đó (idempotent)",
        )
    if order.status != "PENDING_PAYMENT":
        raise AppException(
            message=f"Không thể hủy do thanh toán thất bại khi đơn ở trạng thái {order.status}",
            error_code="INVALID_ORDER_STATUS",
            status_code=status.HTTP_409_CONFLICT,
        )

    await release_stock(str(order.id))
    order.status = "CANCELLED"
    order.cancel_reason = "Thanh toán thất bại hoặc quá hạn"
    order.updated_at = now
    db.commit()
    db.refresh(order)
    return success_response(
        data={
            "order_id": str(order.id),
            "status": order.status,
            "transaction_id": payload.transaction_id,
        },
        message="Đã hủy đơn do thanh toán thất bại và nhả tồn kho tạm giữ",
    )


@router.patch("/{order_id}/delivery-status")
async def update_delivery_status(
    order_id: str,
    payload: DeliveryStatusUpdateRequest,
    db: Session = Depends(get_db),
):
    order = _get_order_or_404(db, order_id, lock=True)
    now = datetime.now(timezone.utc)

    if payload.status == "SHIPPING":
        if order.status == "SHIPPING":
            if payload.tracking_code and not order.tracking_code:
                order.tracking_code = payload.tracking_code.strip()
                order.updated_at = now
                db.commit()
            return success_response(
                data={
                    "order_id": str(order.id),
                    "status": order.status,
                    "tracking_code": order.tracking_code,
                },
                message="Đơn hàng đã ở trạng thái SHIPPING trước đó (idempotent)",
            )
        if order.status not in ("PAID", "PACKING"):
            raise AppException(
                message=f"Chỉ có thể chuyển SHIPPING từ đơn PAID hoặc PACKING (hiện tại: {order.status})",
                error_code="INVALID_ORDER_STATUS",
                status_code=status.HTTP_409_CONFLICT,
            )

        order.status = "SHIPPING"
        if payload.tracking_code:
            order.tracking_code = payload.tracking_code.strip()
        order.updated_at = now
        db.commit()
        db.refresh(order)
        return success_response(
            data={
                "order_id": str(order.id),
                "status": order.status,
                "tracking_code": order.tracking_code,
            },
            message="Đồng bộ trạng thái SHIPPING thành công",
        )

    if payload.status == "DELIVERED":
        if order.status == "DELIVERED":
            return success_response(
                data={"order_id": str(order.id), "status": order.status},
                message="Đơn hàng đã hoàn tất DELIVERED trước đó (idempotent)",
            )
        if order.status != "SHIPPING":
            raise AppException(
                message=f"Chỉ có thể chốt DELIVERED từ đơn SHIPPING (hiện tại: {order.status})",
                error_code="INVALID_ORDER_STATUS",
                status_code=status.HTTP_409_CONFLICT,
            )

        order.status = "DELIVERED"
        order.updated_at = now
        db.commit()
        db.refresh(order)
        return success_response(
            data={"order_id": str(order.id), "status": order.status},
            message="Hoàn tất giao hàng (DELIVERED) thành công",
        )

    # Trường hợp payload.status == "RETURNED" -> chuyển CANCELLED & cộng trả tồn kho thực tế
    if order.status == "CANCELLED" and order.cancel_reason == RETURNED_CANCEL_REASON:
        return success_response(
            data={"order_id": str(order.id), "status": order.status},
            message="Đơn hàng đã được hoàn kho và chuyển CANCELLED trước đó (idempotent)",
        )
    if order.status != "SHIPPING":
        raise AppException(
            message=f"Chỉ có thể xử lý hoàn hàng RETURNED từ đơn SHIPPING (hiện tại: {order.status})",
            error_code="INVALID_ORDER_STATUS",
            status_code=status.HTTP_409_CONFLICT,
        )

    await restock_stock(str(order.id))
    order.status = "CANCELLED"
    order.cancel_reason = RETURNED_CANCEL_REASON
    order.updated_at = now
    db.commit()
    db.refresh(order)
    return success_response(
        data={"order_id": str(order.id), "status": order.status},
        message="Đã chuyển đơn sang CANCELLED do hoàn hàng và cộng trả tồn kho thực tế (RESTOCKED)",
    )