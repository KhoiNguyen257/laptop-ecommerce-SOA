import uuid
from decimal import Decimal

import httpx
import pytest

from app.adapters.ghn import GHNSandboxAdapter
from app.config import settings


def _sample_order(order_id: str, user_id: str, status: str = "PACKING") -> dict:
    return {
        "order_id": order_id,
        "user_id": user_id,
        "status": status,
        "total_amount": 24990000,
        "items": [
            {
                "product_id": "6742a1b2c3d4e5f678901234",
                "sku": "ASUS-TUF-F15-2026",
                "product_name": "Laptop ASUS TUF Gaming F15",
                "quantity": 1,
                "unit_price": 24990000,
            }
        ],
        "shipping_address": {
            "receiver_name": "Nguyen Van A",
            "receiver_phone": "0909123456",
            "address": "19 Nguyen Huu Tho, Quan 7, TP.HCM",
            "to_district_id": 1449,
            "to_ward_code": "20701",
        },
    }


def test_health_metrics_validation_400_and_calculate_fee_mock(client):
    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200

    bad = client.post(
        "/api/v1/deliveries/calculate-fee",
        json={"to_district_id": -1, "to_ward_code": "", "weight_gram": 0},
    )
    assert bad.status_code == 400
    assert bad.json()["error_code"] == "VALIDATION_ERROR"

    resp = client.post(
        "/api/v1/deliveries/calculate-fee",
        json={"to_district_id": 1449, "to_ward_code": "20701", "weight_gram": 2500},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["provider"] == "GHN_MOCK"
    assert data["shipping_fee"] == 34000.0


def test_create_shipment_status_rules_and_duplicate_guard(client, mock_order_client):
    order_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())

    # 1. Đơn còn PENDING_PAYMENT -> 409 ORDER_NOT_READY_FOR_SHIPMENT
    mock_order_client["get_order"].return_value = _sample_order(order_id, owner_id, status="PENDING_PAYMENT")
    blocked = client.post(
        "/api/v1/deliveries/shipments",
        json={"order_id": order_id, "weight_gram": 2500},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error_code"] == "ORDER_NOT_READY_FOR_SHIPMENT"

    # 2. Đơn PACKING -> 201 Created & đồng bộ SHIPPING kèm tracking_code về Order Service
    mock_order_client["get_order"].return_value = _sample_order(order_id, owner_id, status="PACKING")
    created = client.post(
        "/api/v1/deliveries/shipments",
        json={"order_id": order_id, "weight_gram": 2500},
    )
    assert created.status_code == 201
    ship_data = created.json()["data"]
    assert ship_data["status"] == "READY_TO_PICK"
    assert ship_data["tracking_code"].startswith("GHNMOCK")
    assert float(ship_data["shipping_fee"]) == 34000.0
    mock_order_client["update_delivery_status"].assert_awaited_once_with(
        order_id=order_id,
        status="SHIPPING",
        tracking_code=ship_data["tracking_code"],
    )

    # 3. Tạo trùng vận đơn cho cùng order_id -> 409 SHIPMENT_ALREADY_EXISTS
    dup = client.post(
        "/api/v1/deliveries/shipments",
        json={"order_id": order_id, "weight_gram": 2500},
    )
    assert dup.status_code == 409
    assert dup.json()["error_code"] == "SHIPMENT_ALREADY_EXISTS"


def test_get_shipment_access_control_staff_owner_and_stranger(client, mock_order_client):
    order_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())
    stranger_id = str(uuid.uuid4())
    mock_order_client["get_order"].return_value = _sample_order(order_id, owner_id, status="PAID")

    client.post("/api/v1/deliveries/shipments", json={"order_id": order_id, "weight_gram": 2000})

    # Order_Staff (perm = 329498 chia hết cho 29) -> xem được bất kỳ đơn nào
    staff_resp = client.get(
        f"/api/v1/deliveries/shipments/{order_id}",
        headers={"X-User-Id": stranger_id, "X-User-Perm": "329498"},
    )
    assert staff_resp.status_code == 200

    # Khách chủ đơn (perm = 60214) -> 200 OK
    owner_resp = client.get(
        f"/api/v1/deliveries/shipments/{order_id}",
        headers={"X-User-Id": owner_id, "X-User-Perm": "60214"},
    )
    assert owner_resp.status_code == 200

    # Khách khác cố soi vận đơn -> 403 SHIPMENT_ACCESS_DENIED
    stranger_resp = client.get(
        f"/api/v1/deliveries/shipments/{order_id}",
        headers={"X-User-Id": stranger_id, "X-User-Perm": "60214"},
    )
    assert stranger_resp.status_code == 403
    assert stranger_resp.json()["error_code"] == "SHIPMENT_ACCESS_DENIED"


def test_ghn_webhook_token_delivering_delivered_and_returned_idempotency(
    client,
    mock_order_client,
):
    owner_id = str(uuid.uuid4())
    webhook_headers = {"X-GHN-Token": settings.GHN_WEBHOOK_TOKEN}

    # --- Vận đơn 1: test luồng delivering -> delivered (x2) ---
    order_1 = str(uuid.uuid4())
    mock_order_client["get_order"].return_value = _sample_order(order_1, owner_id, status="PACKING")
    ship_1 = client.post(
        "/api/v1/deliveries/shipments",
        json={"order_id": order_1, "weight_gram": 2200},
    ).json()["data"]
    mock_order_client["update_delivery_status"].reset_mock()

    # 1. Sai GHN Webhook Token -> 401
    bad_token = client.post(
        "/api/v1/deliveries/ghn-webhook",
        headers={"X-GHN-Token": "wrong-token"},
        json={"OrderCode": ship_1["tracking_code"], "Status": "delivered"},
    )
    assert bad_token.status_code == 401
    assert bad_token.json()["error_code"] == "INVALID_WEBHOOK_TOKEN"

    # 2. Trạng thái trung gian delivering -> chỉ cập nhật DelivDB, KHÔNG gọi Order Service
    w_delivering = client.post(
        "/api/v1/deliveries/ghn-webhook",
        headers=webhook_headers,
        json={"OrderCode": ship_1["tracking_code"], "Status": "delivering"},
    )
    assert w_delivering.status_code == 200
    assert w_delivering.json()["data"]["status"] == "DELIVERING"
    mock_order_client["update_delivery_status"].assert_not_awaited()

    # 3. Trạng thái đích delivered -> đồng bộ DELIVERED về Order Service
    w_delivered_1 = client.post(
        "/api/v1/deliveries/ghn-webhook",
        headers=webhook_headers,
        json={"OrderCode": ship_1["tracking_code"], "Status": "delivered"},
    )
    assert w_delivered_1.status_code == 200
    assert w_delivered_1.json()["data"]["status"] == "DELIVERED"
    mock_order_client["update_delivery_status"].assert_awaited_once_with(order_1, "DELIVERED")

    # 4. Gửi lặp delivered lần 2 -> Idempotent, không gọi lại Order Service
    w_delivered_2 = client.post(
        "/api/v1/deliveries/ghn-webhook",
        headers=webhook_headers,
        json={"OrderCode": ship_1["tracking_code"], "Status": "delivered"},
    )
    assert w_delivered_2.status_code == 200
    assert mock_order_client["update_delivery_status"].await_count == 1

    # --- Vận đơn 2: test luồng returned (hoàn hàng) + chống restock 2 lần ---
    order_2 = str(uuid.uuid4())
    mock_order_client["get_order"].return_value = _sample_order(order_2, owner_id, status="PACKING")
    ship_2 = client.post(
        "/api/v1/deliveries/shipments",
        json={"order_id": order_2, "weight_gram": 2200},
    ).json()["data"]
    mock_order_client["update_delivery_status"].reset_mock()

    w_ret_1 = client.post(
        "/api/v1/deliveries/ghn-webhook",
        headers=webhook_headers,
        json={"OrderCode": ship_2["tracking_code"], "Status": "returned"},
    )
    w_ret_2 = client.post(
        "/api/v1/deliveries/ghn-webhook",
        headers=webhook_headers,
        json={"OrderCode": ship_2["tracking_code"], "Status": "returned"},
    )
    assert w_ret_1.status_code == 200 and w_ret_2.status_code == 200
    assert w_ret_1.json()["data"]["status"] == "RETURNED"
    mock_order_client["update_delivery_status"].assert_awaited_once_with(order_2, "RETURNED")


@pytest.mark.asyncio
async def test_ghn_sandbox_adapter_maps_order_items_correctly(monkeypatch):
    captured = {}

    async def fake_post(self, url, headers=None, json=None):
        captured["url"] = url
        captured["json"] = json
        return httpx.Response(
            200,
            json={"code": 200, "data": {"order_code": "GHN999888", "total_fee": 42000}},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    adapter = GHNSandboxAdapter()
    result = await adapter.create_shipment(
        order_data=_sample_order(str(uuid.uuid4()), str(uuid.uuid4())),
        weight_gram=2200,
    )
    assert result["tracking_code"] == "GHN999888"
    assert result["shipping_fee"] == Decimal("42000")
    assert captured["json"]["payment_type_id"] == 1
    assert captured["json"]["cod_amount"] == 0
    assert captured["json"]["items"][0]["name"] == "Laptop ASUS TUF Gaming F15"
    assert captured["json"]["items"][0]["price"] == 24990000
    
    
def test_get_shipment_access_control_staff_owner_and_stranger(client, mock_order_client):
    order_id = str(uuid.uuid4())
    owner_id = str(uuid.uuid4())
    stranger_id = str(uuid.uuid4())
    mock_order_client["get_order"].return_value = _sample_order(order_id, owner_id, status="PAID")

    client.post("/api/v1/deliveries/shipments", json={"order_id": order_id, "weight_gram": 2000})

    # Order_Staff (perm = 329498 chia hết cho 29) -> xem được bất kỳ đơn nào
    staff_resp = client.get(
        f"/api/v1/deliveries/shipments/{order_id}",
        headers={"X-User-Id": stranger_id, "X-User-Perm": "329498"},
    )
    assert staff_resp.status_code == 200

    # Khách chủ đơn (perm = 60214) -> 200 OK
    owner_resp = client.get(
        f"/api/v1/deliveries/shipments/{order_id}",
        headers={"X-User-Id": owner_id, "X-User-Perm": "60214"},
    )
    assert owner_resp.status_code == 200

    # Khách khác cố soi vận đơn -> 403 SHIPMENT_ACCESS_DENIED
    stranger_resp = client.get(
        f"/api/v1/deliveries/shipments/{order_id}",
        headers={"X-User-Id": stranger_id, "X-User-Perm": "60214"},
    )
    assert stranger_resp.status_code == 403
    assert stranger_resp.json()["error_code"] == "SHIPMENT_ACCESS_DENIED"

    # Giá trị biên perm = 0 không được vượt qua phép chia hết 0 % 29 == 0 -> 403
    zero_perm_resp = client.get(
        f"/api/v1/deliveries/shipments/{order_id}",
        headers={"X-User-Id": stranger_id, "X-User-Perm": "0"},
    )
    assert zero_perm_resp.status_code == 403
    assert zero_perm_resp.json()["error_code"] == "SHIPMENT_ACCESS_DENIED"