import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

SERVICE_ROOT = Path(__file__).resolve().parent.parent
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.config import settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import internal_orders, orders  # noqa: E402


@pytest.fixture
def db_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    yield TestingSessionLocal
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def client(db_session_factory):
    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def mock_inventory(monkeypatch):
    mocks = {
        "reserve": AsyncMock(),
        "commit": AsyncMock(return_value={"status": "COMMITTED"}),
        "release": AsyncMock(return_value={"status": "RELEASED"}),
        "restock": AsyncMock(return_value={"status": "RESTOCKED"}),
    }

    async def default_reserve(order_id: str, items: list[dict]):
        snapshot_items = []
        for idx, item in enumerate(items, start=1):
            snapshot_items.append(
                {
                    "product_id": item["product_id"],
                    "sku": f"MOCK-SKU-{idx}",
                    "name": f"Mock Laptop {idx}",
                    "specs": {
                        "cpu": "Intel Core i7-13620H",
                        "ram": "16GB DDR5",
                        "storage": "512GB NVMe SSD",
                        "gpu": "RTX 4060 8GB",
                        "display": "15.6 inch FHD 144Hz",
                        "weight_gram": 2200,
                    },
                    "unit_price": 20000000 * idx,
                    "quantity": item["quantity"],
                }
            )
        return {"order_id": order_id, "items": snapshot_items}

    mocks["reserve"].side_effect = default_reserve

    monkeypatch.setattr(orders, "reserve_stock", mocks["reserve"])
    monkeypatch.setattr(orders, "release_stock", mocks["release"])
    monkeypatch.setattr(internal_orders, "commit_stock", mocks["commit"])
    monkeypatch.setattr(internal_orders, "release_stock", mocks["release"])
    monkeypatch.setattr(internal_orders, "restock_stock", mocks["restock"])
    return mocks


@pytest.fixture
def internal_headers() -> dict[str, str]:
    return {"X-Internal-Key": settings.INTERNAL_API_KEY}
