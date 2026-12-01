from typing import Any

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def _sample_laptop_payload(
    sku: str = "ASUS-ROG-G14-2026",
    name: str = "Laptop ASUS ROG Zephyrus G14",
    brand: str = "ASUS",
    price: float = 34990000,
    total_stock: int = 10,
    image_url: str | None = "https://placehold.co/600x400?text=ASUS+ROG+G14",
    cpu: str = "AMD Ryzen 9 8945HS",
    gpu: str = "NVIDIA GeForce RTX 4070 8GB",
) -> dict[str, Any]:
    return {
        "sku": sku,
        "name": name,
        "brand": brand,
        "price": price,
        "image_url": image_url,
        "specs": {
            "cpu": cpu,
            "ram": "16GB LPDDR5x",
            "storage": "1TB NVMe SSD",
            "gpu": gpu,
            "display": "14 inch 3K OLED 120Hz",
            "weight_gram": 1500,
        },
        "total_stock": total_stock,
        "is_active": True,
    }


def _create_laptop(client: TestClient, **overrides: Any) -> dict[str, Any]:
    resp = client.post("/api/v1/products", json=_sample_laptop_payload(**overrides))
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


def test_health_check(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["service"] == "product-service"
    assert body["data"]["database"] == "mongodb"
    assert body["data"]["status"] == "ok"


def test_auto_seed_eight_laptops_idempotent(mongo_sync_client):
    test_db = mongo_sync_client["product_db_test"]
    test_db["laptops"].delete_many({})

    original_db_name = settings.PRODUCT_DB_NAME
    original_auto_seed = settings.AUTO_SEED_LAPTOPS
    settings.PRODUCT_DB_NAME = "product_db_test"
    settings.AUTO_SEED_LAPTOPS = True

    try:
        with TestClient(app) as seeded_client:
            resp = seeded_client.get("/api/v1/products")
            assert resp.status_code == 200
            data = resp.json()["data"]
            assert data["total"] == 8
            assert all(item["image_url"] for item in data["items"])

        # Restart lifespan with AUTO_SEED_LAPTOPS=True must not duplicate seeded laptops
        with TestClient(app) as second_client:
            resp2 = second_client.get("/api/v1/products")
            assert resp2.status_code == 200
            assert resp2.json()["data"]["total"] == 8
    finally:
        settings.PRODUCT_DB_NAME = original_db_name
        settings.AUTO_SEED_LAPTOPS = original_auto_seed
        test_db["laptops"].delete_many({})


def test_crud_laptop_with_image_url_and_filters(client: TestClient):
    asus = _create_laptop(
        client,
        sku="ASUS-TUF-TEST-01",
        name="Laptop ASUS TUF Gaming F15",
        brand="ASUS",
        price=24990000,
        total_stock=12,
        image_url="https://placehold.co/600x400?text=ASUS+TUF",
        cpu="Intel Core i7-13620H",
        gpu="RTX 4060 8GB",
    )
    assert asus["image_url"] == "https://placehold.co/600x400?text=ASUS+TUF"
    assert asus["available_stock"] == 12

    dell = _create_laptop(
        client,
        sku="DELL-XPS-TEST-02",
        name="Laptop Dell XPS 13 OLED",
        brand="Dell",
        price=39990000,
        total_stock=6,
        image_url="https://placehold.co/600x400?text=Dell+XPS",
        cpu="Intel Core Ultra 7",
        gpu="Intel Arc",
    )

    # Get detail
    detail_resp = client.get(f"/api/v1/products/{asus['id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["data"]["sku"] == "ASUS-TUF-TEST-01"
    assert detail_resp.json()["data"]["image_url"] == "https://placehold.co/600x400?text=ASUS+TUF"

    # Update price and image_url
    update_resp = client.put(
        f"/api/v1/products/{asus['id']}",
        json={
            "price": 23990000,
            "image_url": "https://placehold.co/600x400?text=ASUS+TUF+Updated",
        },
    )
    assert update_resp.status_code == 200
    updated_data = update_resp.json()["data"]
    assert updated_data["price"] == 23990000
    assert updated_data["image_url"] == "https://placehold.co/600x400?text=ASUS+TUF+Updated"

    # Update stock
    stock_resp = client.patch(f"/api/v1/products/{dell['id']}/stock", json={"total_stock": 20})
    assert stock_resp.status_code == 200
    assert stock_resp.json()["data"]["total_stock"] == 20
    assert stock_resp.json()["data"]["available_stock"] == 20

    # Filter by brand
    by_brand = client.get("/api/v1/products", params={"brand": "dell"})
    assert by_brand.status_code == 200
    assert by_brand.json()["data"]["total"] == 1
    assert by_brand.json()["data"]["items"][0]["sku"] == "DELL-XPS-TEST-02"

    # Filter by min_price & max_price
    by_price = client.get("/api/v1/products", params={"min_price": 20000000, "max_price": 30000000})
    assert by_price.status_code == 200
    assert by_price.json()["data"]["total"] == 1
    assert by_price.json()["data"]["items"][0]["sku"] == "ASUS-TUF-TEST-01"

    # Filter by keyword (GPU / name)
    by_keyword = client.get("/api/v1/products", params={"keyword": "RTX 4060"})
    assert by_keyword.status_code == 200
    assert by_keyword.json()["data"]["total"] == 1
    assert by_keyword.json()["data"]["items"][0]["id"] == asus["id"]


def test_block_duplicate_sku_and_invalid_stock_level(
    client: TestClient,
    internal_headers: dict[str, str],
):
    laptop = _create_laptop(client, sku="DUP-SKU-001", total_stock=5)

    # Duplicate SKU on POST -> 409 DUPLICATE_SKU
    dup_resp = client.post("/api/v1/products", json=_sample_laptop_payload(sku="DUP-SKU-001"))
    assert dup_resp.status_code == 409
    assert dup_resp.json()["success"] is False
    assert dup_resp.json()["error_code"] == "DUPLICATE_SKU"

    # Reserve 3 units -> reserved_stock == 3
    res = client.post(
        "/internal/v1/inventory/reserve",
        headers=internal_headers,
        json={
            "order_id": "order-stock-check-001",
            "items": [{"product_id": laptop["id"], "quantity": 3}],
        },
    )
    assert res.status_code == 200

    # Updating total_stock < reserved_stock (2 < 3) must fail with 409
    bad_stock = client.patch(f"/api/v1/products/{laptop['id']}/stock", json={"total_stock": 2})
    assert bad_stock.status_code == 409
    assert bad_stock.json()["success"] is False
    assert bad_stock.json()["error_code"] == "INVALID_STOCK_LEVEL"


def test_internal_inventory_blocks_missing_or_wrong_key(client: TestClient):
    payload = {"order_id": "order-auth-001"}

    for path in (
        "/internal/v1/inventory/commit",
        "/internal/v1/inventory/release",
        "/internal/v1/inventory/restock",
    ):
        missing_resp = client.post(path, json=payload)
        assert missing_resp.status_code == 403
        assert missing_resp.json()["error_code"] == "INVALID_INTERNAL_KEY"

        wrong_resp = client.post(path, headers={"X-Internal-Key": "wrong-key"}, json=payload)
        assert wrong_resp.status_code == 403
        assert wrong_resp.json()["error_code"] == "INVALID_INTERNAL_KEY"

    reserve_missing = client.post(
        "/internal/v1/inventory/reserve",
        json={"order_id": "order-auth-001", "items": [{"product_id": "abc", "quantity": 1}]},
    )
    assert reserve_missing.status_code == 403
    assert reserve_missing.json()["error_code"] == "INVALID_INTERNAL_KEY"


def test_batch_reserve_success_and_rollback_on_second_item_insufficient(
    client: TestClient,
    internal_headers: dict[str, str],
):
    item_a = _create_laptop(client, sku="BATCH-A-01", total_stock=5, price=20000000)
    item_b = _create_laptop(client, sku="BATCH-B-02", total_stock=2, price=30000000)

    # 1. Fail batch when second item exceeds available_stock -> first item must roll back to 0
    # Ensure item_a is processed before item_b by picking sorted product_ids
    first_item, second_item = sorted([item_a, item_b], key=lambda x: x["id"])
    # Adjust stocks so first_item has 5 and second_item has 2
    client.patch(f"/api/v1/products/{first_item['id']}/stock", json={"total_stock": 5})
    client.patch(f"/api/v1/products/{second_item['id']}/stock", json={"total_stock": 2})

    fail_resp = client.post(
        "/internal/v1/inventory/reserve",
        headers=internal_headers,
        json={
            "order_id": "order-batch-rollback-001",
            "items": [
                {"product_id": first_item["id"], "quantity": 2},
                {"product_id": second_item["id"], "quantity": 3},
            ],
        },
    )
    assert fail_resp.status_code == 409
    assert fail_resp.json()["success"] is False
    assert fail_resp.json()["error_code"] == "INSUFFICIENT_STOCK"

    # Verify first_item reserved_stock rolled back to 0
    check_first = client.get(f"/api/v1/products/{first_item['id']}").json()["data"]
    check_second = client.get(f"/api/v1/products/{second_item['id']}").json()["data"]
    assert check_first["reserved_stock"] == 0
    assert check_first["available_stock"] == 5
    assert check_second["reserved_stock"] == 0
    assert check_second["available_stock"] == 2

    # 2. Successful batch reserve of 2 distinct laptops
    ok_resp = client.post(
        "/internal/v1/inventory/reserve",
        headers=internal_headers,
        json={
            "order_id": "order-batch-ok-001",
            "items": [
                {"product_id": first_item["id"], "quantity": 2},
                {"product_id": second_item["id"], "quantity": 1},
            ],
        },
    )
    assert ok_resp.status_code == 200
    assert len(ok_resp.json()["data"]["items"]) == 2

    after_first = client.get(f"/api/v1/products/{first_item['id']}").json()["data"]
    after_second = client.get(f"/api/v1/products/{second_item['id']}").json()["data"]
    assert after_first["reserved_stock"] == 2
    assert after_first["available_stock"] == 3
    assert after_second["reserved_stock"] == 1
    assert after_second["available_stock"] == 1


def test_inventory_idempotency_all_four_states_and_invalid_transitions(
    client: TestClient,
    internal_headers: dict[str, str],
):
    laptop = _create_laptop(client, sku="IDEMP-SKU-01", total_stock=10)
    pid = laptop["id"]

    # --- Flow A: RESERVE (x2) -> COMMIT (x2) -> RESTOCK (x2) ---
    order_a = "order-idemp-flow-a"
    r1 = client.post(
        "/internal/v1/inventory/reserve",
        headers=internal_headers,
        json={"order_id": order_a, "items": [{"product_id": pid, "quantity": 3}]},
    )
    r2 = client.post(
        "/internal/v1/inventory/reserve",
        headers=internal_headers,
        json={"order_id": order_a, "items": [{"product_id": pid, "quantity": 3}]},
    )
    assert r1.status_code == 200 and r2.status_code == 200
    state = client.get(f"/api/v1/products/{pid}").json()["data"]
    assert state["total_stock"] == 10 and state["reserved_stock"] == 3

    # Cannot restock directly from RESERVED -> 409
    bad_restock = client.post(
        "/internal/v1/inventory/restock",
        headers=internal_headers,
        json={"order_id": order_a},
    )
    assert bad_restock.status_code == 409
    assert bad_restock.json()["error_code"] == "INVALID_RESERVATION_STATE"

    # Commit x2 (idempotent)
    c1 = client.post("/internal/v1/inventory/commit", headers=internal_headers, json={"order_id": order_a})
    c2 = client.post("/internal/v1/inventory/commit", headers=internal_headers, json={"order_id": order_a})
    assert c1.status_code == 200 and c2.status_code == 200
    state = client.get(f"/api/v1/products/{pid}").json()["data"]
    assert state["total_stock"] == 7 and state["reserved_stock"] == 0

    # Cannot release after COMMITTED -> 409
    bad_release = client.post(
        "/internal/v1/inventory/release",
        headers=internal_headers,
        json={"order_id": order_a},
    )
    assert bad_release.status_code == 409
    assert bad_release.json()["error_code"] == "INVALID_RESERVATION_STATE"

    # Cannot re-reserve after COMMITTED -> 409
    bad_rereserve = client.post(
        "/internal/v1/inventory/reserve",
        headers=internal_headers,
        json={"order_id": order_a, "items": [{"product_id": pid, "quantity": 3}]},
    )
    assert bad_rereserve.status_code == 409

    # Restock x2 (idempotent)
    rs1 = client.post("/internal/v1/inventory/restock", headers=internal_headers, json={"order_id": order_a})
    rs2 = client.post("/internal/v1/inventory/restock", headers=internal_headers, json={"order_id": order_a})
    assert rs1.status_code == 200 and rs2.status_code == 200
    state = client.get(f"/api/v1/products/{pid}").json()["data"]
    assert state["total_stock"] == 10 and state["reserved_stock"] == 0

    # Cannot commit after RESTOCKED -> 409
    bad_commit_after_restock = client.post(
        "/internal/v1/inventory/commit",
        headers=internal_headers,
        json={"order_id": order_a},
    )
    assert bad_commit_after_restock.status_code == 409

    # --- Flow B: RESERVE -> RELEASE (x2) -> block commit/restock ---
    order_b = "order-idemp-flow-b"
    rb = client.post(
        "/internal/v1/inventory/reserve",
        headers=internal_headers,
        json={"order_id": order_b, "items": [{"product_id": pid, "quantity": 4}]},
    )
    assert rb.status_code == 200
    assert client.get(f"/api/v1/products/{pid}").json()["data"]["reserved_stock"] == 4

    rel1 = client.post("/internal/v1/inventory/release", headers=internal_headers, json={"order_id": order_b})
    rel2 = client.post("/internal/v1/inventory/release", headers=internal_headers, json={"order_id": order_b})
    assert rel1.status_code == 200 and rel2.status_code == 200
    state = client.get(f"/api/v1/products/{pid}").json()["data"]
    assert state["total_stock"] == 10 and state["reserved_stock"] == 0

    # Cannot commit or restock after RELEASED -> 409
    bad_commit = client.post("/internal/v1/inventory/commit", headers=internal_headers, json={"order_id": order_b})
    bad_restock2 = client.post("/internal/v1/inventory/restock", headers=internal_headers, json={"order_id": order_b})
    assert bad_commit.status_code == 409
    assert bad_restock2.status_code == 409
