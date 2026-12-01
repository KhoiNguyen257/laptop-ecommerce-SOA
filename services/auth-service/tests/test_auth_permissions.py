import jwt

from app.config import settings


def test_register_customer_assigns_prime_60214_and_blocks_duplicate(client):
    payload = {"email": "customer_test@laptopsoa.vn", "password": "Password123"}

    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["email"] == "customer_test@laptopsoa.vn"
    assert body["data"]["role_name"] == "Customer"
    assert body["data"]["perm_product"] == "60214"

    # Đăng ký trùng email phải trả về 409 EMAIL_ALREADY_EXISTS
    dup_resp = client.post("/api/v1/auth/register", json=payload)
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error_code"] == "EMAIL_ALREADY_EXISTS"


def test_register_invalid_payload_returns_400_validation_error(client):
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "khong-phai-email", "password": "123"},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert body["success"] is False
    assert body["error_code"] == "VALIDATION_ERROR"


def test_login_returns_valid_jwt_payload(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "login_test@laptopsoa.vn", "password": "Password123"},
    )

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "login_test@laptopsoa.vn", "password": "Password123"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["token_type"] == "bearer"

    decoded = jwt.decode(
        data["access_token"],
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )
    assert decoded["sub"] == data["user"]["id"]
    assert decoded["email"] == "login_test@laptopsoa.vn"
    assert decoded["role_id"] == 1
    assert int(decoded["perm_product"]) == 60214


def test_login_wrong_password_returns_401(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "wrongpw@laptopsoa.vn", "password": "Password123"},
    )

    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "wrongpw@laptopsoa.vn", "password": "SaiMatKhau"},
    )
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "INVALID_CREDENTIALS"


def test_create_staff_user_assigns_role_prime_and_checks_unknown_role(client):
    # role_id = 2 -> Catalog_Manager (perm_product = 30)
    resp = client.post(
        "/api/v1/auth/users",
        json={
            "email": "catalog_test@laptopsoa.vn",
            "password": "Password123",
            "role_id": 2,
        },
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["role_id"] == 2
    assert data["perm_product"] == "30"

    # role_id không tồn tại -> 404 ROLE_NOT_FOUND
    bad_role = client.post(
        "/api/v1/auth/users",
        json={
            "email": "unknown_role@laptopsoa.vn",
            "password": "Password123",
            "role_id": 999,
        },
    )
    assert bad_role.status_code == 404
    assert bad_role.json()["error_code"] == "ROLE_NOT_FOUND"


def test_list_permissions_returns_1000_plus_prime_mapping(client):
    resp = client.get("/api/v1/auth/permissions")
    assert resp.status_code == 200
    items = resp.json()["data"]
    assert len(items) == 11
    assert all(item["code"] >= 1000 for item in items)
    code_to_prime = {item["code"]: item["prime_value"] for item in items}
    assert code_to_prime[1001] == 2
    assert code_to_prime[2003] == 13
    assert code_to_prime[5001] == 31


def test_grant_permission_multiplies_prime_and_is_idempotent(client):
    # Tạo Catalog_Manager có perm_product gốc = 30 (2 * 3 * 5)
    create_resp = client.post(
        "/api/v1/auth/users",
        json={
            "email": "grant_test@laptopsoa.vn",
            "password": "Password123",
            "role_id": 2,
        },
    )
    user_id = create_resp.json()["data"]["id"]

    # 1. Cấp thêm quyền 2003 (Prime = 13) -> 30 * 13 = 390
    grant_new = client.patch(
        f"/api/v1/auth/users/{user_id}/permissions",
        json={"action": "GRANT", "permission_code": 2003},
    )
    assert grant_new.status_code == 200
    data = grant_new.json()["data"]
    assert data["old_perm_product"] == "30"
    assert data["new_perm_product"] == "390"

    # 2. Cấp trùng quyền 1002 (Prime = 3, vốn đã có trong 390) -> giữ nguyên 390
    grant_dup = client.patch(
        f"/api/v1/auth/users/{user_id}/permissions",
        json={"action": "GRANT", "permission_code": 1002},
    )
    assert grant_dup.status_code == 200
    dup_data = grant_dup.json()["data"]
    assert dup_data["old_perm_product"] == "390"
    assert dup_data["new_perm_product"] == "390"


def test_revoke_permission_divides_prime_and_ignores_missing_prime(client):
    # Tạo Catalog_Manager có perm_product = 30 (2 * 3 * 5)
    create_resp = client.post(
        "/api/v1/auth/users",
        json={
            "email": "revoke_test@laptopsoa.vn",
            "password": "Password123",
            "role_id": 2,
        },
    )
    user_id = create_resp.json()["data"]["id"]

    # 1. Thu hồi quyền 1003 (Prime = 5) -> 30 // 5 = 6
    revoke_ok = client.patch(
        f"/api/v1/auth/users/{user_id}/permissions",
        json={"action": "REVOKE", "permission_code": 1003},
    )
    assert revoke_ok.status_code == 200
    assert revoke_ok.json()["data"]["old_perm_product"] == "30"
    assert revoke_ok.json()["data"]["new_perm_product"] == "6"

    # 2. Thu hồi quyền 5001 (Prime = 31, chưa từng sở hữu) -> vẫn giữ nguyên 6
    revoke_noop = client.patch(
        f"/api/v1/auth/users/{user_id}/permissions",
        json={"action": "REVOKE", "permission_code": 5001},
    )
    assert revoke_noop.status_code == 200
    assert revoke_noop.json()["data"]["old_perm_product"] == "6"
    assert revoke_noop.json()["data"]["new_perm_product"] == "6"