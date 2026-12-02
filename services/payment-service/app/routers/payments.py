import uuid
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.adapters import get_payment_adapter
from app.database import get_db
from app.models import Transaction
from app.order_client import get_order_internal, update_order_payment_status
from app.responses import error_response, success_response
from app.schemas import CreatePaymentRequest, TransactionResponse

router = APIRouter(prefix="/api/v1/payments", tags=["Payments"])

VALID_PAYMENT_STATUSES = {"INITIATED", "SUCCESS", "FAILED"}


@router.post("/create")
async def create_payment(
    body: CreatePaymentRequest,
    request: Request,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
    db: Session = Depends(get_db),
):
    if not x_user_id:
        return error_response(
            error_code="MISSING_USER_HEADER",
            message="Thiếu header xác thực X-User-Id từ API Gateway.",
            status_code=401,
        )

    try:
        user_uuid = UUID(x_user_id.strip())
    except ValueError:
        return error_response(
            error_code="INVALID_USER_ID",
            message="Header X-User-Id không đúng định dạng UUID.",
            status_code=400,
        )

    order_data = await get_order_internal(str(body.order_id))

    if str(order_data.get("user_id")) != str(user_uuid):
        return error_response(
            error_code="ORDER_OWNERSHIP_MISMATCH",
            message="Bạn không có quyền thanh toán đơn hàng của người khác.",
            status_code=403,
        )

    if order_data.get("status") != "PENDING_PAYMENT":
        return error_response(
            error_code="ORDER_NOT_PAYABLE",
            message=f"Đơn hàng đang ở trạng thái {order_data.get('status')}, không thể thanh toán.",
            status_code=409,
        )

    amount = Decimal(str(order_data["total_amount"]))
    txn_ref = f"PAY-{uuid.uuid4().hex[:12].upper()}"
    adapter = get_payment_adapter()

    tx = Transaction(
        order_id=body.order_id,
        user_id=user_uuid,
        amount=amount,
        provider=adapter.provider_name,
        vnp_txn_ref=txn_ref,
        status="INITIATED",
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)

    client_ip = request.client.host if request.client else "127.0.0.1"
    payment_url = adapter.create_payment_url(
        txn_ref=txn_ref,
        amount=amount,
        order_info=f"Thanh toan don hang laptop {body.order_id}",
        ip_addr=client_ip,
    )

    return success_response(
        status_code=201,
        message="Khởi tạo phiên thanh toán thành công.",
        data={
            "transaction_id": str(tx.id),
            "order_id": str(tx.order_id),
            "vnp_txn_ref": tx.vnp_txn_ref,
            "amount": float(tx.amount),
            "provider": tx.provider,
            "status": tx.status,
            "payment_url": payment_url,
        },
    )


@router.get("/vnpay-ipn")
async def vnpay_ipn_callback(
    request: Request,
    db: Session = Depends(get_db),
):
    params = dict(request.query_params)
    adapter = get_payment_adapter()

    if not adapter.verify_signature(params):
        return JSONResponse(status_code=200, content={"RspCode": "97", "Message": "Invalid Signature"})

    txn_ref = params.get("vnp_TxnRef")
    vnp_amount_raw = params.get("vnp_Amount")
    vnp_response_code = params.get("vnp_ResponseCode")
    vnp_transaction_no = params.get("vnp_TransactionNo")

    tx = (
        db.query(Transaction)
        .filter(Transaction.vnp_txn_ref == txn_ref)
        .with_for_update()
        .first()
    )
    if not tx:
        return JSONResponse(status_code=200, content={"RspCode": "01", "Message": "Order not found"})

    expected_vnp_amount = int(tx.amount * 100)
    try:
        received_amount = int(vnp_amount_raw or "")
    except ValueError:
        return JSONResponse(status_code=200, content={"RspCode": "04", "Message": "Invalid Amount"})

    if received_amount != expected_vnp_amount:
        return JSONResponse(status_code=200, content={"RspCode": "04", "Message": "Invalid Amount"})

    if tx.status != "INITIATED":
        return JSONResponse(status_code=200, content={"RspCode": "02", "Message": "Order already confirmed"})

    tx.raw_callback_payload = params
    tx.vnp_transaction_no = vnp_transaction_no

    if vnp_response_code == "00":
        tx.status = "SUCCESS"
        order_payment_status = "PAID"
    else:
        tx.status = "FAILED"
        order_payment_status = "FAILED"

    try:
        await update_order_payment_status(
            str(tx.order_id),
            order_payment_status,
            transaction_id=str(tx.id),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return JSONResponse(status_code=200, content={"RspCode": "00", "Message": "Confirm Success"})


@router.get("/vnpay-return")
async def vnpay_return_url(request: Request):
    params = dict(request.query_params)
    adapter = get_payment_adapter()

    if not adapter.verify_signature(params):
        return error_response(
            error_code="INVALID_SIGNATURE",
            message="Chữ ký phản hồi từ VNPay không hợp lệ.",
            status_code=400,
        )

    is_success = params.get("vnp_ResponseCode") == "00"
    return success_response(
        message="Thanh toán thành công." if is_success else "Thanh toán không thành công hoặc đã bị hủy.",
        data={
            "vnp_txn_ref": params.get("vnp_TxnRef"),
            "vnp_response_code": params.get("vnp_ResponseCode"),
            "vnp_transaction_no": params.get("vnp_TransactionNo"),
            "is_success": is_success,
        },
    )


@router.get("/transactions")
async def list_transactions(
    order_id: Optional[UUID] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(Transaction)
    if order_id:
        query = query.filter(Transaction.order_id == order_id)
    if status:
        normalized_status = status.strip().upper()
        if normalized_status not in VALID_PAYMENT_STATUSES:
            return error_response(
                error_code="INVALID_PAYMENT_STATUS",
                message="Trạng thái giao dịch không hợp lệ (chỉ chấp nhận: INITIATED, SUCCESS, FAILED).",
                status_code=400,
            )
        query = query.filter(Transaction.status == normalized_status)

    rows = query.order_by(Transaction.created_at.desc()).all()
    data = [TransactionResponse.model_validate(r).model_dump() for r in rows]
    return success_response(
        message="Lấy danh sách giao dịch thành công.",
        data=data,
    )