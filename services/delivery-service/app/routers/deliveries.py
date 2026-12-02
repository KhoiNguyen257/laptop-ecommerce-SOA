import hmac
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.adapters import get_shipping_adapter
from app.config import settings
from app.database import get_db
from app.models import Shipment
from app.order_client import get_order_internal, update_order_delivery_status
from app.responses import error_response, success_response
from app.schemas import (
    CalculateFeeRequest,
    CreateShipmentRequest,
    GHNWebhookRequest,
    ShipmentResponse,
)

router = APIRouter(prefix="/api/v1/deliveries", tags=["Deliveries"])

ORDER_STAFF_DELIVERY_PRIME = 29


@router.post("/calculate-fee")
async def calculate_shipping_fee(body: CalculateFeeRequest):
    adapter = get_shipping_adapter()
    fee = await adapter.calculate_fee(
        to_district_id=body.to_district_id,
        to_ward_code=body.to_ward_code,
        weight_gram=body.weight_gram,
    )
    return success_response(
        message="Tính cước vận chuyển thành công.",
        data={
            "provider": adapter.provider_name,
            "shipping_fee": float(fee),
            "currency": "VND",
            "note": "Chi phí vận hành cửa hàng đối soát với đơn vị vận chuyển (Khách hàng được Freeship).",
        },
    )


@router.post("/shipments")
async def create_shipment(
    body: CreateShipmentRequest,
    db: Session = Depends(get_db),
):
    existing = db.query(Shipment).filter(Shipment.order_id == body.order_id).first()
    if existing:
        return error_response(
            error_code="SHIPMENT_ALREADY_EXISTS",
            message="Đơn hàng này đã được tạo vận đơn trước đó.",
            status_code=409,
        )

    order_data = await get_order_internal(str(body.order_id))
    if order_data.get("status") not in ("PAID", "PACKING"):
        return error_response(
            error_code="ORDER_NOT_READY_FOR_SHIPMENT",
            message=f"Chỉ được tạo vận đơn cho đơn PAID/PACKING (hiện tại: {order_data.get('status')}).",
            status_code=409,
        )

    adapter = get_shipping_adapter()
    ghn_result = await adapter.create_shipment(order_data=order_data, weight_gram=body.weight_gram)

    shipment = Shipment(
        order_id=body.order_id,
        provider=adapter.provider_name,
        tracking_code=ghn_result["tracking_code"],
        shipping_fee=ghn_result["shipping_fee"],
        weight_gram=body.weight_gram,
        receiver_info=order_data.get("shipping_address") or {},
        status="READY_TO_PICK",
        raw_webhook_logs=[],
    )
    db.add(shipment)
    try:
        db.flush()
        await update_order_delivery_status(
            order_id=str(shipment.order_id),
            status="SHIPPING",
            tracking_code=shipment.tracking_code,
        )
        db.commit()
        db.refresh(shipment)
    except Exception:
        db.rollback()
        raise

    return success_response(
        status_code=201,
        message="Tạo vận đơn giao hàng thành công.",
        data=ShipmentResponse.model_validate(shipment).model_dump(),
    )


@router.get("/shipments/{order_id}")
async def get_shipment_by_order(
    order_id: UUID,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    x_user_perm: Optional[str] = Header(default=None, alias="X-User-Perm"),
    db: Session = Depends(get_db),
):
    shipment = db.query(Shipment).filter(Shipment.order_id == order_id).first()
    if not shipment:
        return error_response(
            error_code="SHIPMENT_NOT_FOUND",
            message="Chưa tìm thấy vận đơn cho đơn hàng này.",
            status_code=404,
        )

    is_staff = False
    if x_user_perm:
        try:
            perm_val = int(x_user_perm)
            is_staff = perm_val >= 1 and (perm_val % ORDER_STAFF_DELIVERY_PRIME == 0)
        except ValueError:
            is_staff = False

    if not is_staff:
        order_data = await get_order_internal(str(order_id))
        if not x_user_id or str(order_data.get("user_id")) != str(x_user_id):
            return error_response(
                error_code="SHIPMENT_ACCESS_DENIED",
                message="Bạn không có quyền xem vận đơn của người khác.",
                status_code=403,
            )

    return success_response(
        message="Tra cứu vận đơn thành công.",
        data=ShipmentResponse.model_validate(shipment).model_dump(),
    )


@router.post("/ghn-webhook")
async def ghn_webhook(
    body: GHNWebhookRequest,
    x_ghn_token: Optional[str] = Header(default=None, alias="X-GHN-Token"),
    token: Optional[str] = Header(default=None, alias="Token"),
    db: Session = Depends(get_db),
):
    received_token = x_ghn_token or token or ""
    if not hmac.compare_digest(received_token, settings.GHN_WEBHOOK_TOKEN):
        return error_response(
            error_code="INVALID_WEBHOOK_TOKEN",
            message="Token xác thực GHN Webhook không hợp lệ.",
            status_code=401,
        )

    shipment = (
        db.query(Shipment)
        .filter(Shipment.tracking_code == body.OrderCode)
        .with_for_update()
        .first()
    )
    if not shipment:
        return error_response(
            error_code="SHIPMENT_NOT_FOUND",
            message=f"Không tìm thấy vận đơn với mã {body.OrderCode}.",
            status_code=404,
        )

    if shipment.status in ("DELIVERED", "RETURNED"):
        return success_response(
            message=f"Vận đơn đã chốt ở trạng thái {shipment.status}, bỏ qua webhook lặp.",
            data={"tracking_code": shipment.tracking_code, "status": shipment.status},
        )

    logs = list(shipment.raw_webhook_logs) if isinstance(shipment.raw_webhook_logs, list) else []
    logs.append(
        {
            "received_at": datetime.now(timezone.utc).isoformat(),
            "payload": body.model_dump(),
        }
    )
    shipment.raw_webhook_logs = logs

    incoming_status = body.Status.strip().lower()

    if incoming_status == "delivering":
        shipment.status = "DELIVERING"
        db.commit()
        return success_response(
            message="Đã cập nhật trạng thái đang giao hàng (DELIVERING).",
            data={"tracking_code": shipment.tracking_code, "status": shipment.status},
        )

    if incoming_status == "delivered":
        shipment.status = "DELIVERED"
        try:
            await update_order_delivery_status(str(shipment.order_id), "DELIVERED")
            db.commit()
        except Exception:
            db.rollback()
            raise
        return success_response(
            message="Giao hàng thành công và đã đồng bộ DELIVERED về Order Service.",
            data={"tracking_code": shipment.tracking_code, "status": shipment.status},
        )

    if incoming_status == "returned":
        shipment.status = "RETURNED"
        try:
            await update_order_delivery_status(str(shipment.order_id), "RETURNED")
            db.commit()
        except Exception:
            db.rollback()
            raise
        return success_response(
            message="Hoàn hàng thành công và đã kích hoạt hoàn kho (RETURNED -> RESTOCKED).",
            data={"tracking_code": shipment.tracking_code, "status": shipment.status},
        )

    db.commit()
    return success_response(
        message=f"Đã ghi nhận log trạng thái trung gian '{incoming_status}'.",
        data={"tracking_code": shipment.tracking_code, "status": shipment.status},
    )