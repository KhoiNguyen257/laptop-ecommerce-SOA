from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING

from app.config import settings

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


async def connect_db() -> None:
    global _client, _db
    _client = AsyncIOMotorClient(settings.PRODUCT_DB_URL, serverSelectionTimeoutMS=5000)
    _db = _client[settings.PRODUCT_DB_NAME]
    await _db.command("ping")
    await init_indexes(_db)


async def init_indexes(db: AsyncIOMotorDatabase) -> None:
    await db["laptops"].create_index([("sku", ASCENDING)], unique=True, name="idx_laptops_sku_unique")
    await db["laptops"].create_index(
        [("brand", ASCENDING), ("price", ASCENDING)],
        name="idx_laptops_brand_price",
    )
    await db["stock_reservations"].create_index(
        [("order_id", ASCENDING)],
        unique=True,
        name="idx_reservations_order_id_unique",
    )


async def close_db() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("MongoDB chưa được khởi tạo")
    return _db