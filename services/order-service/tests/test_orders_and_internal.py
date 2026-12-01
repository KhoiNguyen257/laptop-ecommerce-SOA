import uuid
from typing import Any

from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app


def _sample_order_payload(items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "items": items
        or [
            {"product_id": "6742a1b2c3d4e5f678901234", "quantity": 2},
        ],
        "shipping_address": {
            "receiver_name": "Nguyen Van A",
            "receiver_phone": "0909123456",
            "address": "227 Nguyen Van Cu, Quan 5, TP.HCM",
            "to_district_id": 1447,
            "to_ward_code": "20511",
        },
    }


def _create_order(client: TestClient, user_id: str, items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/orders",
        headers={"X-User-Id": user_id},
        json=_sample_order_payload(items=items),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def test_health_check(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["service"] == "order-service"
    assert body["data"]["database"] == "postgresql"
    assert body["data"]["status"] == "ok"


def test_create_order_freeship_and_snapshots(client: TestClient, mock_inventory):
    user_id = str(uuid.uuid4())
    resp = client.post(
        "/api/v1/orders",
        headers={"X-User-Id": user_id},
        json=_sample_order_payload(
            items=[
                {"product_id": "6742a1b2c3d4e5f678900001", "quantity": 1},
                {"product_id": "6742a1b2c3d4e5f678900002", "quantity": 2},
            ]
        ),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["success"] is True
    data = body["data"]

    assert data["status"] == "PENDING_PAYMENT"
    assert data["shipping_fee"] == 0
    assert data["subtotal_amount"] == 20000000 * 1 + 40000000 * 2
    assert data["total_amount"] == data["subtotal_amount"]
    assert len(data["items"]) == 2
    assert data["items"][0]["sku_snapshot"] == "MOCK-SKU-1"
    assert data["items"][0]["product_name_snapshot"] == "Mock Laptop 1"
    assert data["items"][0]["unit_price_snapshot"] == 20000000
    assert data["items"][1]["quantity"] == 2
    assert mock_inventory["reserve"].await_count == 1


def test_saga_rollback_releases_stock_when_db_commit_fails(
    db_session_factory,
    mock_inventory,
):
    class FailingCommitSession:
        def __init__(self, inner):
            self._inner = inner

        def add(self, obj):
            return self._inner.add(obj)

        def commit(self):
            raise RuntimeError("Simulated Order DB failure")

        def rollback(self):
            return self._inner.rollback()

        def close(self):
            return self._inner.close()

    def override_failing_db():
        raw_db = db_session_factory()
        wrapped = FailingCommitSession(raw_db)
        try:
            yield wrapped
        finally:
            wrapped.close()

    app.dependency_overrides[get_db] = override_failing_db
    try:
        with TestClient(app) as failing_client:
            user_id = str(uuid.uuid4())
            resp = failing_client.post(
                "/api/v1/orders",
                headers={"X-User-Id": user_id},
                json=_sample_order_payload(),
            )
            assert resp.status_code == 500
            assert resp.json()["success"] is False
            assert resp.json()["error_code"] == "ORDER_DB_ERROR"

            # Verify reserve was called and Saga Rollback called release_stock with exact order_id
            assert mock_inventory["reserve"].await_count == 1
            reserved_order_id = mock_inventory["reserve"].await_args.kwargs["order_id"]
            mock_inventory["release"].assert_awaited_once_with(reserved_order_id)
    finally:
        app.dependency_overrides.clear()


def test_my_orders_and_cancel_rules(
    client: TestClient,
    mock_inventory,
    internal_headers: dict[str, str],
):
    user_a = str(uuid.uuid4())
    user_b = str(uuid.uuid4())

    order_a1 = _create_order(client, user_a)
    order_a2 = _create_order(client, user_a)
    order_b1 = _create_order(client, user_b)

    # Customer sees only their own orders
    my_a = client.get("/api/v1/orders/my-orders", headers={"X-User-Id": user_a})
    assert my_a.status_code == 200
    ids_a = {o["order_id"] for o in my_a.json()["data"]["items"]}
    assert ids_a == {order_a1["order_id"], order_a2["order_id"]}
    assert order_b1["order_id"] not in ids_a

    # Other user cannot cancel someone else's order -> 403
    forbidden = client.post(
        f"/api/v1/orders/{order_a1['order_id']}/cancel",
        headers={"X-User-Id": user_b},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error_code"] == "FORBIDDEN"

    # Owner cancels PENDING_PAYMENT order -> CANCELLED + release_stock
    cancelled = client.post(
        f"/api/v1/orders/{order_a1['order_id']}/cancel",
        headers={"X-User-Id": user_a},
        json={"cancel_reason": "Doi cau hinh may"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["data"]["status"] == "CANCELLED"
    mock_inventory["release"].assert_awaited_once_with(order_a1["order_id"])

    # Mark order_a2 as PAID -> customer cancel must fail with 409 ORDER_CANNOT_BE_CANCELLED
    paid_resp = client.patch(
        f"/internal/v1/orders/{order_a2['order_id']}/payment-status",
        headers=internal_headers,
        json={"status": "PAID", "transaction_id": "tx-paid-001"},
    )
    assert paid_resp.status_code == 200

    blocked_cancel = client.post(
        f"/api/v1/orders/{order_a2['order_id']}/cancel",
        headers={"X-User-Id": user_a},
    )
    assert blocked_cancel.status_code == 409
    assert blocked_cancel.json()["success"] is False
    assert blocked_cancel.json()["error_code"] == "ORDER_CANNOT_BE_CANCELLED"


def test_order_staff_list_filter_and_pack(
    client: TestClient,
    mock_inventory,
    internal_headers: dict[str, str],
):
    user_id = str(uuid.uuid4())
    pending_order = _create_order(client, user_id)
    paid_order = _create_order(client, user_id)

    client.patch(
        f"/internal/v1/orders/{paid_order['order_id']}/payment-status",
        headers=internal_headers,
        json={"status": "PAID", "transaction_id": "tx-002"},
    )

    # Filter list by status
    all_orders = client.get("/api/v1/orders")
    assert all_orders.status_code == 200
    assert all_orders.json()["data"]["total"] == 2

    paid_list = client.get("/api/v1/orders", params={"status": "PAID"})
    assert paid_list.status_code == 200
    assert paid_list.json()["data"]["total"] == 1
    assert paid_list.json()["data"]["items"][0]["order_id"] == paid_order["order_id"]

    # Pack PAID -> PACKING
    pack_ok = client.patch(f"/api/v1/orders/{paid_order['order_id']}/pack")
    assert pack_ok.status_code == 200
    assert pack_ok.json()["data"]["status"] == "PACKING"

    # Pack non-PAID (PENDING_PAYMENT and already PACKING) -> 409
    pack_pending = client.patch(f"/api/v1/orders/{pending_order['order_id']}/pack")
    assert pack_pending.status_code == 409
    assert pack_pending.json()["error_code"] == "INVALID_ORDER_STATUS"

    pack_again = client.patch(f"/api/v1/orders/{paid_order['order_id']}/pack")
    assert pack_again.status_code == 409


def test_internal_endpoints_auth_payment_and_delivery_idempotency(
    client: TestClient,
    mock_inventory,
    internal_headers: dict[str, str],
):
    user_id = str(uuid.uuid4())
    order_delivered = _create_order(client, user_id)
    order_returned = _create_order(client, user_id)
    order_failed = _create_order(client, user_id)

    # Block missing/wrong internal key -> 403
    no_key = client.get(f"/internal/v1/orders/{order_delivered['order_id']}")
    assert no_key.status_code == 403
    assert no_key.json()["error_code"] == "INVALID_INTERNAL_KEY"

    # 1. GET /internal/v1/orders/{id} matches shipping_address contract
    info = client.get(f"/internal/v1/orders/{order_delivered['order_id']}", headers=internal_headers)
    assert info.status_code == 200
    info_data = info.json()["data"]
    assert info_data["order_id"] == order_delivered["order_id"]
    assert info_data["user_id"] == user_id
    assert info_data["status"] == "PENDING_PAYMENT"
    assert info_data["total_amount"] == order_delivered["total_amount"]
    assert info_data["shipping_address"] == {
        "receiver_name": "Nguyen Van A",
        "receiver_phone": "0909123456",
        "address": "227 Nguyen Van Cu, Quan 5, TP.HCM",
        "to_district_id": 1447,
        "to_ward_code": "20511",
    }

    # 2. PATCH /payment-status PAID + Idempotency
    p1 = client.patch(
        f"/internal/v1/orders/{order_delivered['order_id']}/payment-status",
        headers=internal_headers,
        json={"status": "PAID", "transaction_id": "tx-deliv-1"},
    )
    p2 = client.patch(
        f"/internal/v1/orders/{order_delivered['order_id']}/payment-status",
        headers=internal_headers,
        json={"status": "PAID", "transaction_id": "tx-deliv-1"},
    )
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["data"]["status"] == "PAID"
    assert mock_inventory["commit"].await_count == 1

    # 3. PATCH /payment-status FAILED -> CANCELLED + release_stock + Idempotency
    f1 = client.patch(
        f"/internal/v1/orders/{order_failed['order_id']}/payment-status",
        headers=internal_headers,
        json={"status": "FAILED", "transaction_id": "tx-fail-1"},
    )
    f2 = client.patch(
        f"/internal/v1/orders/{order_failed['order_id']}/payment-status",
        headers=internal_headers,
        json={"status": "FAILED", "transaction_id": "tx-fail-1"},
    )
    assert f1.status_code == 200 and f2.status_code == 200
    assert f1.json()["data"]["status"] == "CANCELLED"
    assert mock_inventory["release"].await_count == 1

    # 4. PATCH /delivery-status SHIPPING (+ tracking_code) -> DELIVERED + Idempotency
    s1 = client.patch(
        f"/internal/v1/orders/{order_delivered['order_id']}/delivery-status",
        headers=internal_headers,
        json={"status": "SHIPPING", "tracking_code": "GHN-TRACK-01"},
    )
    s2 = client.patch(
        f"/internal/v1/orders/{order_delivered['order_id']}/delivery-status",
        headers=internal_headers,
        json={"status": "SHIPPING", "tracking_code": "GHN-TRACK-01"},
    )
    assert s1.status_code == 200 and s2.status_code == 200
    assert s1.json()["data"]["status"] == "SHIPPING"
    assert s1.json()["data"]["tracking_code"] == "GHN-TRACK-01"

    d1 = client.patch(
        f"/internal/v1/orders/{order_delivered['order_id']}/delivery-status",
        headers=internal_headers,
        json={"status": "DELIVERED"},
    )
    d2 = client.patch(
        f"/internal/v1/orders/{order_delivered['order_id']}/delivery-status",
        headers=internal_headers,
        json={"status": "DELIVERED"},
    )
    assert d1.status_code == 200 and d2.status_code == 200
    assert d1.json()["data"]["status"] == "DELIVERED"

    # 5. PATCH /delivery-status RETURNED -> CANCELLED + restock_stock + Idempotency
    client.patch(
        f"/internal/v1/orders/{order_returned['order_id']}/payment-status",
        headers=internal_headers,
        json={"status": "PAID", "transaction_id": "tx-ret-1"},
    )
    client.patch(
        f"/internal/v1/orders/{order_returned['order_id']}/delivery-status",
        headers=internal_headers,
        json={"status": "SHIPPING", "tracking_code": "GHN-RET-02"},
    )

    ret1 = client.patch(
        f"/internal/v1/orders/{order_returned['order_id']}/delivery-status",
        headers=internal_headers,
        json={"status": "RETURNED"},
    )
    ret2 = client.patch(
        f"/internal/v1/orders/{order_returned['order_id']}/delivery-status",
        headers=internal_headers,
        json={"status": "RETURNED"},
    )
    assert ret1.status_code == 200 and ret2.status_code == 200
    assert ret1.json()["data"]["status"] == "CANCELLED"
    assert ret2.json()["data"]["status"] == "CANCELLED"
    mock_inventory["restock"].assert_awaited_once_with(order_returned["order_id"])

    # Cannot mark a customer/payment-failed CANCELLED order as RETURNED -> 409
    invalid_ret = client.patch(
        f"/internal/v1/orders/{order_failed['order_id']}/delivery-status",
        headers=internal_headers,
        json={"status": "RETURNED"},
    )
    assert invalid_ret.status_code == 409
    assert invalid_ret.json()["error_code"] == "INVALID_ORDER_STATUS"
