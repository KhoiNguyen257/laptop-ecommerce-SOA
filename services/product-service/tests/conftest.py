import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient

SERVICE_ROOT = Path(__file__).resolve().parent.parent
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

TEST_DB_NAME = os.getenv("PRODUCT_TEST_DB_NAME", "product_db_test")

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def mongo_sync_client():
    client = MongoClient(settings.PRODUCT_DB_URL, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    client.drop_database(TEST_DB_NAME)
    yield client
    client.drop_database(TEST_DB_NAME)
    client.close()


@pytest.fixture
def client(mongo_sync_client):
    original_db_name = settings.PRODUCT_DB_NAME
    original_auto_seed = settings.AUTO_SEED_LAPTOPS

    settings.PRODUCT_DB_NAME = TEST_DB_NAME
    settings.AUTO_SEED_LAPTOPS = False

    with TestClient(app) as test_client:
        yield test_client

    settings.PRODUCT_DB_NAME = original_db_name
    settings.AUTO_SEED_LAPTOPS = original_auto_seed


@pytest.fixture(autouse=True)
def clean_test_collections(mongo_sync_client):
    test_db = mongo_sync_client[TEST_DB_NAME]
    test_db["laptops"].delete_many({})
    test_db["stock_reservations"].delete_many({})
    yield
    test_db["laptops"].delete_many({})
    test_db["stock_reservations"].delete_many({})


@pytest.fixture
def internal_headers() -> dict[str, str]:
    return {"X-Internal-Key": settings.INTERNAL_API_KEY}
