import urllib.parse
import uuid
from decimal import Decimal

from app.adapters.vnpay import VNPaySandboxAdapter, build_vnpay_hash
from app.config import settings
from app.models import Transaction


def _signed_ipn_params(
    txn_ref: str,
    amount_vnd: int,
    response_code: str = "00",
    transaction_no: str = "VNP12345678",
) -> dict[str, str]:
    params = {
        "vnp_TmnCode": settings.VNPAY_TMN_CODE,
        "vnp_Amount": str(amount_vnd * 100),
        "vnp_TxnRef": txn_ref,
        "vnp_OrderInfo": "Thanh toan don hang laptop",
        "vnp_TransactionNo": transaction_no,
        "vnp_ResponseCode": response_code,
        "vnp_TransactionStatus": response_code,
    }
    _, secure_hash = build_vnpay_hash(params, settings.VNPAY_HASH_SECRET)
    params["vnp_SecureHash"] = secure_hash
    return params


def test_health_metrics_and_validation_error_returns_400(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["data"]["service"] == "payment-service"

    metrics_resp = client.get("/metrics")
    assert metrics_resp.status_code == 200

    bad_payload = client.post(
        "/api/v1/payments/create",
        headers={"X-User-Id": str(uuid.uuid4())},
        json={"order_id": "khong-phai-uuid"},
    )
    assert bad_payload.status_code == 400
    assert bad_payload.json()["error_code"] == "VALIDATION_ERROR"


def test_create_payment_validates_header_ownership_and_order_status(client, mock_order_client):
    order_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())
    stranger_id = str(uuid.uuid4())

    # 1. Thiếu X-User-Id -> 401
    no_header = client.post("/api/v1/payments/create", json={"order_id": order_id})
    assert no_header.status_code == 401
    assert no_header.json()["error_code"] == "MISSING_USER_HEADER"

    # 2. Sai định dạng UUID -> 400
    bad_uuid = client.post(
        "/api/v1/payments/create",
        headers={"X-User-Id": "not-a-uuid"},
        json={"order_id": order_id},
    )
    assert bad_uuid.status_code == 400
    assert bad_uuid.json()["error_code"] == "INVALID_USER_ID"

    # 3. Không phải chủ đơn -> 403 ORDER_OWNERSHIP_MISMATCH
    mock_order_client["get_order"].return_value = {
        "order_id": order_id,
        "user_id": owner_id,
        "status": "PENDING_PAYMENT",
        "total_amount": 24990000,
    }
    forbidden = client.post(
        "/api/v1/payments/create",
        headers={"X-User-Id": stranger_id},
        json={"order_id": order_id},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error_code"] == "ORDER_OWNERSHIP_MISMATCH"

    # 4. Đơn không còn ở PENDING_PAYMENT -> 409 ORDER_NOT_PAYABLE
    mock_order_client["get_order"].return_value = {
        "order_id": order_id,
        "user_id": owner_id,
        "status": "PAID",
        "total_amount": 24990000,
    }
    not_payable = client.post(
        "/api/v1/payments/create",
        headers={"X-User-Id": owner_id},
        json={"order_id": order_id},
    )
    assert not_payable.status_code == 409
    assert not_payable.json()["error_code"] == "ORDER_NOT_PAYABLE"


def test_create_payment_uses_order_amount_and_ipn_all_branches(
    client,
    mock_order_client,
    db_session_factory,
):
    order_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())
    amount_vnd = 24990000

    mock_order_client["get_order"].return_value = {
        "order_id": order_id,
        "user_id": owner_id,
        "status": "PENDING_PAYMENT",
        "total_amount": amount_vnd,
    }

    create_resp = client.post(
        "/api/v1/payments/create",
        headers={"X-User-Id": owner_id},
        json={"order_id": order_id},
    )
    assert create_resp.status_code == 201
    tx_data = create_resp.json()["data"]
    assert tx_data["amount"] == amount_vnd
    assert tx_data["status"] == "INITIATED"
    assert tx_data["payment_url"].startswith("/api/v1/payments/vnpay-ipn?")
    txn_ref = tx_data["vnp_txn_ref"]

    # Nhánh 1: Sai chữ ký vnp_SecureHash -> RspCode "97"
    tampered_sig = _signed_ipn_params(txn_ref, amount_vnd)
    tampered_sig["vnp_SecureHash"] = "0" * 128
    resp_97 = client.get("/api/v1/payments/vnpay-ipn", params=tampered_sig)
    assert resp_97.status_code == 200
    assert resp_97.json()["RspCode"] == "97"

    # Nhánh 2: Không tìm thấy vnp_TxnRef -> RspCode "01"
    unknown_ref = _signed_ipn_params("PAY-NOT-EXIST", amount_vnd)
    resp_01 = client.get("/api/v1/payments/vnpay-ipn", params=unknown_ref)
    assert resp_01.status_code == 200
    assert resp_01.json()["RspCode"] == "01"

    # Nhánh 3: Chữ ký hợp lệ nhưng lệch số tiền -> RspCode "04"
    wrong_amount = _signed_ipn_params(txn_ref, 100000)
    resp_04 = client.get("/api/v1/payments/vnpay-ipn", params=wrong_amount)
    assert resp_04.status_code == 200
    assert resp_04.json()["RspCode"] == "04"
    mock_order_client["update_payment_status"].assert_not_awaited()

    # Nhánh 4: Hợp lệ & thành công (vnp_ResponseCode == "00") -> RspCode "00" & đồng bộ PAID
    valid_ipn = _signed_ipn_params(txn_ref, amount_vnd, response_code="00")
    resp_00 = client.get("/api/v1/payments/vnpay-ipn", params=valid_ipn)
    assert resp_00.status_code == 200
    assert resp_00.json()["RspCode"] == "00"
    mock_order_client["update_payment_status"].assert_awaited_once_with(
        order_id,
        "PAID",
        transaction_id=tx_data["transaction_id"],
    )

    # Nhánh 5: Idempotency — gửi lặp IPN lần 2 -> RspCode "02", KHÔNG gọi lại Order Service
    resp_02 = client.get("/api/v1/payments/vnpay-ipn", params=valid_ipn)
    assert resp_02.status_code == 200
    assert resp_02.json()["RspCode"] == "02"
    assert mock_order_client["update_payment_status"].await_count == 1

    db = db_session_factory()
    try:
        tx = db.query(Transaction).filter(Transaction.vnp_txn_ref == txn_ref).first()
        assert tx.status == "SUCCESS"
        assert tx.raw_callback_payload["vnp_ResponseCode"] == "00"
    finally:
        db.close()


def test_ipn_failed_payment_updates_failed_and_syncs_order(client, mock_order_client):
    order_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())
    mock_order_client["get_order"].return_value = {
        "order_id": order_id,
        "user_id": owner_id,
        "status": "PENDING_PAYMENT",
        "total_amount": 31990000,
    }

    create_resp = client.post(
        "/api/v1/payments/create",
        headers={"X-User-Id": owner_id},
        json={"order_id": order_id},
    )
    tx_data = create_resp.json()["data"]

    failed_ipn = _signed_ipn_params(tx_data["vnp_txn_ref"], 31990000, response_code="24")
    resp = client.get("/api/v1/payments/vnpay-ipn", params=failed_ipn)
    assert resp.status_code == 200
    assert resp.json()["RspCode"] == "00"
    mock_order_client["update_payment_status"].assert_awaited_once_with(
        order_id,
        "FAILED",
        transaction_id=tx_data["transaction_id"],
    )


def test_vnpay_return_verifies_signature_and_never_mutates_db(
    client,
    mock_order_client,
    db_session_factory,
):
    order_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())
    mock_order_client["get_order"].return_value = {
        "order_id": order_id,
        "user_id": owner_id,
        "status": "PENDING_PAYMENT",
        "total_amount": 18490000,
    }

    tx_data = client.post(
        "/api/v1/payments/create",
        headers={"X-User-Id": owner_id},
        json={"order_id": order_id},
    ).json()["data"]

    # 1. Sai chữ ký -> 400 INVALID_SIGNATURE
    bad_params = _signed_ipn_params(tx_data["vnp_txn_ref"], 18490000)
    bad_params["vnp_SecureHash"] = "invalid_hash"
    bad_resp = client.get("/api/v1/payments/vnpay-return", params=bad_params)
    assert bad_resp.status_code == 400
    assert bad_resp.json()["error_code"] == "INVALID_SIGNATURE"

    # 2. Hợp lệ -> trả 200 is_success=True nhưng tuyệt đối KHÔNG đổi trạng thái DB hay gọi Order
    good_params = _signed_ipn_params(tx_data["vnp_txn_ref"], 18490000, response_code="00")
    ok_resp = client.get("/api/v1/payments/vnpay-return", params=good_params)
    assert ok_resp.status_code == 200
    assert ok_resp.json()["data"]["is_success"] is True
    mock_order_client["update_payment_status"].assert_not_awaited()

    db = db_session_factory()
    try:
        tx = db.query(Transaction).filter(Transaction.vnp_txn_ref == tx_data["vnp_txn_ref"]).first()
        assert tx.status == "INITIATED"
    finally:
        db.close()


def test_list_transactions_and_sandbox_adapter_signature(client, mock_order_client):
    order_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())
    mock_order_client["get_order"].return_value = {
        "order_id": order_id,
        "user_id": owner_id,
        "status": "PENDING_PAYMENT",
        "total_amount": 27990000,
    }

    client.post(
        "/api/v1/payments/create",
        headers={"X-User-Id": owner_id},
        json={"order_id": order_id},
    )

    resp = client.get("/api/v1/payments/transactions", params={"order_id": order_id, "status": "initiated"})
    assert resp.status_code == 200
    rows = resp.json()["data"]
    assert len(rows) == 1
    assert rows[0]["order_id"] == order_id

    sandbox = VNPaySandboxAdapter()
    url = sandbox.create_payment_url("PAY-SANDBOX-01", Decimal("15000000"), "Test Laptop", "127.0.0.1")
    parsed_qs = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
    assert parsed_qs["vnp_Amount"] == "1500000000"
    assert sandbox.verify_signature(parsed_qs) is True

def test_list_transactions_rejects_invalid_status_with_400(client):
    resp = client.get("/api/v1/payments/transactions", params={"status": "abc"})
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "INVALID_PAYMENT_STATUS"