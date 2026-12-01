from unittest.mock import AsyncMock

import httpx

from app.main import app
from tests.conftest import make_jwt


def _mock_upstream_ok(monkeypatch, payload=None, status_code=200):
    mock_request = AsyncMock(
        return_value=httpx.Response(
            status_code=status_code,
            json=payload or {"success": True, "message": "OK", "data": {}},
        )
    )
    monkeypatch.setattr(app.state.http_client, "request", mock_request)
    return mock_request


def test_block_internal_routes_returns_403(client, monkeypatch):
    mock_req = _mock_upstream_ok(monkeypatch)

    resp = client.post("/internal/v1/inventory/reserve", json={"order_id": "abc"})
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "INTERNAL_ROUTE_FORBIDDEN"
    mock_req.assert_not_awaited()


def test_unknown_route_returns_404(client, monkeypatch):
    mock_req = _mock_upstream_ok(monkeypatch)

    resp = client.get("/api/v1/unknown-endpoint")
    assert resp.status_code == 404
    assert resp.json()["error_code"] == "ROUTE_NOT_FOUND"
    mock_req.assert_not_awaited()


def test_guest_can_view_products_without_jwt(client, monkeypatch):
    mock_req = _mock_upstream_ok(monkeypatch, payload={"success": True, "data": []})

    resp = client.get("/api/v1/products")
    assert resp.status_code == 200
    mock_req.assert_awaited_once()


def test_iam_admin_blocked_from_viewing_products_by_prime_2(client, monkeypatch):
    mock_req = _mock_upstream_ok(monkeypatch)
    # IAM_Admin có perm_product = 31 -> 31 % 2 != 0 -> Bị chặn dù là OPTIONAL_PRIME
    iam_token = make_jwt(perm_product=31, role_id=4)

    resp = client.get(
        "/api/v1/products",
        headers={"Authorization": f"Bearer {iam_token}"},
    )
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "PERMISSION_DENIED"
    mock_req.assert_not_awaited()


def test_customer_allowed_order_but_blocked_from_catalog_and_pack(client, monkeypatch):
    mock_req = _mock_upstream_ok(monkeypatch, status_code=201)
    # Customer = 60214 (chia hết cho 7, không chia hết cho 3 và 13)
    customer_token = make_jwt(perm_product=60214, role_id=1)
    headers = {"Authorization": f"Bearer {customer_token}"}

    # Được phép đặt hàng (Prime 7)
    ok_resp = client.post("/api/v1/orders", headers=headers, json={"items": []})
    assert ok_resp.status_code == 201
    mock_req.assert_awaited_once()

    # Bị chặn tạo laptop (Prime 3)
    denied_product = client.post("/api/v1/products", headers=headers, json={})
    assert denied_product.status_code == 403
    assert denied_product.json()["error_code"] == "PERMISSION_DENIED"

    # Bị chặn đóng gói đơn (Prime 13)
    denied_pack = client.patch("/api/v1/orders/ord-123/pack", headers=headers)
    assert denied_pack.status_code == 403
    assert denied_pack.json()["error_code"] == "PERMISSION_DENIED"


def test_gateway_strips_spoofed_headers_and_injects_verified_identity(client, monkeypatch):
    mock_req = _mock_upstream_ok(monkeypatch)
    real_user_id = "22222222-2222-2222-2222-222222222222"
    customer_token = make_jwt(perm_product=60214, sub=real_user_id, role_id=1)

    resp = client.get(
        "/api/v1/orders/my-orders",
        headers={
            "Authorization": f"Bearer {customer_token}",
            "X-User-Id": "hacker-spoofed-id",
            "X-Internal-Key": "fake-internal-key",
        },
    )
    assert resp.status_code == 200
    forwarded_headers = {
        k.lower(): v for k, v in mock_req.call_args.kwargs["headers"].items()
    }
    assert forwarded_headers["x-user-id"] == real_user_id
    assert forwarded_headers["x-user-perm"] == "60214"
    assert "x-internal-key" not in forwarded_headers


def test_missing_invalid_and_expired_jwt_returns_401(client, monkeypatch):
    _mock_upstream_ok(monkeypatch)

    # 1. Thiếu Authorization header
    no_auth = client.get("/api/v1/orders/my-orders")
    assert no_auth.status_code == 401
    assert no_auth.json()["error_code"] == "UNAUTHORIZED"

    # 2. Sai chữ ký bí mật
    bad_sig = make_jwt(perm_product=60214, secret="wrong_secret_key_that_is_32_chars_long")
    bad_resp = client.get(
        "/api/v1/orders/my-orders",
        headers={"Authorization": f"Bearer {bad_sig}"},
    )
    assert bad_resp.status_code == 401
    assert bad_resp.json()["error_code"] == "INVALID_TOKEN"

    # 3. Token đã hết hạn
    expired = make_jwt(perm_product=60214, expires_delta_minutes=-5)
    exp_resp = client.get(
        "/api/v1/orders/my-orders",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert exp_resp.status_code == 401
    assert exp_resp.json()["error_code"] == "TOKEN_EXPIRED"


def test_upstream_timeout_returns_504_and_connect_error_returns_502(client, monkeypatch):
    # Giả lập timeout -> 504 GATEWAY_TIMEOUT
    monkeypatch.setattr(
        app.state.http_client,
        "request",
        AsyncMock(side_effect=httpx.ReadTimeout("timeout")),
    )
    resp_504 = client.get("/api/v1/products")
    assert resp_504.status_code == 504
    assert resp_504.json()["error_code"] == "GATEWAY_TIMEOUT"

    # Giả lập service đích bị sập -> 502 SERVICE_UNAVAILABLE
    monkeypatch.setattr(
        app.state.http_client,
        "request",
        AsyncMock(side_effect=httpx.ConnectError("connection refused")),
    )
    resp_502 = client.get("/api/v1/products")
    assert resp_502.status_code == 502
    assert resp_502.json()["error_code"] == "SERVICE_UNAVAILABLE"