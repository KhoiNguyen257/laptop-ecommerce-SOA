import re
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Query, status
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.responses import AppException, success_response
from app.schemas import LaptopCreate, LaptopUpdate, StockUpdate

router = APIRouter(prefix="/api/v1/products", tags=["Products"])


def _parse_object_id(product_id: str) -> ObjectId:
    try:
        return ObjectId(product_id)
    except (InvalidId, TypeError):
        raise AppException(
            message="Mã sản phẩm (product_id) không đúng định dạng ObjectId",
            error_code="INVALID_PRODUCT_ID",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


def _clean_optional_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _serialize_laptop(doc: dict[str, Any]) -> dict[str, Any]:
    total_stock = int(doc.get("total_stock", 0))
    reserved_stock = int(doc.get("reserved_stock", 0))
    created_at = doc.get("created_at")
    updated_at = doc.get("updated_at")

    return {
        "id": str(doc["_id"]),
        "sku": doc["sku"],
        "name": doc["name"],
        "brand": doc["brand"],
        "price": doc["price"],
        "image_url": doc.get("image_url"),
        "specs": doc["specs"],
        "total_stock": total_stock,
        "reserved_stock": reserved_stock,
        "available_stock": total_stock - reserved_stock,
        "is_active": doc.get("is_active", True),
        "created_at": created_at.isoformat() if isinstance(created_at, datetime) else created_at,
        "updated_at": updated_at.isoformat() if isinstance(updated_at, datetime) else updated_at,
    }


@router.get("")
async def list_products(
    brand: str | None = Query(default=None),
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    keyword: str | None = Query(default=None),
    is_active: bool | None = Query(default=True),
):
    db = get_db()
    query: dict[str, Any] = {}

    if is_active is not None:
        query["is_active"] = is_active

    if brand:
        query["brand"] = {"$regex": f"^{re.escape(brand.strip())}$", "$options": "i"}

    if min_price is not None or max_price is not None:
        price_filter: dict[str, Any] = {}
        if min_price is not None:
            price_filter["$gte"] = min_price
        if max_price is not None:
            price_filter["$lte"] = max_price
        query["price"] = price_filter

    if keyword and keyword.strip():
        pattern = re.escape(keyword.strip())
        query["$or"] = [
            {"name": {"$regex": pattern, "$options": "i"}},
            {"sku": {"$regex": pattern, "$options": "i"}},
            {"brand": {"$regex": pattern, "$options": "i"}},
            {"specs.cpu": {"$regex": pattern, "$options": "i"}},
            {"specs.gpu": {"$regex": pattern, "$options": "i"}},
        ]

    cursor = db["laptops"].find(query).sort("created_at", -1)
    items = [_serialize_laptop(doc) async for doc in cursor]
    return success_response(
        data={"items": items, "total": len(items)},
        message="Lấy danh sách laptop thành công",
    )


@router.get("/{product_id}")
async def get_product_detail(product_id: str):
    db = get_db()
    oid = _parse_object_id(product_id)
    doc = await db["laptops"].find_one({"_id": oid})
    if not doc:
        raise AppException(
            message="Không tìm thấy sản phẩm laptop",
            error_code="PRODUCT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return success_response(
        data=_serialize_laptop(doc),
        message="Lấy chi tiết laptop thành công",
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_product(payload: LaptopCreate):
    db = get_db()
    now = datetime.now(timezone.utc)
    doc = {
        "sku": payload.sku.strip(),
        "name": payload.name.strip(),
        "brand": payload.brand.strip(),
        "price": payload.price,
        "image_url": _clean_optional_url(payload.image_url),
        "specs": payload.specs.model_dump(),
        "total_stock": payload.total_stock,
        "reserved_stock": 0,
        "is_active": payload.is_active,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = await db["laptops"].insert_one(doc)
    except DuplicateKeyError:
        raise AppException(
            message=f"Mã SKU '{payload.sku}' đã tồn tại trong hệ thống",
            error_code="DUPLICATE_SKU",
            status_code=status.HTTP_409_CONFLICT,
        )

    doc["_id"] = result.inserted_id
    return success_response(
        data=_serialize_laptop(doc),
        message="Thêm mới laptop thành công",
        status_code=status.HTTP_201_CREATED,
    )


@router.put("/{product_id}")
async def update_product(product_id: str, payload: LaptopUpdate):
    db = get_db()
    oid = _parse_object_id(product_id)

    update_fields: dict[str, Any] = {}
    if payload.sku is not None:
        update_fields["sku"] = payload.sku.strip()
    if payload.name is not None:
        update_fields["name"] = payload.name.strip()
    if payload.brand is not None:
        update_fields["brand"] = payload.brand.strip()
    if payload.price is not None:
        update_fields["price"] = payload.price
    if "image_url" in payload.model_fields_set:
        update_fields["image_url"] = _clean_optional_url(payload.image_url)
    if payload.specs is not None:
        update_fields["specs"] = payload.specs.model_dump()
    if payload.is_active is not None:
        update_fields["is_active"] = payload.is_active

    if not update_fields:
        raise AppException(
            message="Không có dữ liệu nào để cập nhật",
            error_code="EMPTY_UPDATE_PAYLOAD",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    update_fields["updated_at"] = datetime.now(timezone.utc)

    try:
        updated = await db["laptops"].find_one_and_update(
            {"_id": oid},
            {"$set": update_fields},
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        raise AppException(
            message=f"Mã SKU '{payload.sku}' đã tồn tại trong hệ thống",
            error_code="DUPLICATE_SKU",
            status_code=status.HTTP_409_CONFLICT,
        )

    if not updated:
        raise AppException(
            message="Không tìm thấy sản phẩm laptop để cập nhật",
            error_code="PRODUCT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    return success_response(
        data=_serialize_laptop(updated),
        message="Cập nhật thông tin laptop thành công",
    )


@router.patch("/{product_id}/stock")
async def update_product_stock(product_id: str, payload: StockUpdate):
    db = get_db()
    oid = _parse_object_id(product_id)

    existing = await db["laptops"].find_one({"_id": oid})
    if not existing:
        raise AppException(
            message="Không tìm thấy sản phẩm laptop",
            error_code="PRODUCT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    updated = await db["laptops"].find_one_and_update(
        {"_id": oid, "reserved_stock": {"$lte": payload.total_stock}},
        {
            "$set": {
                "total_stock": payload.total_stock,
                "updated_at": datetime.now(timezone.utc),
            }
        },
        return_document=ReturnDocument.AFTER,
    )

    if not updated:
        raise AppException(
            message=(
                f"Tồn kho mới ({payload.total_stock}) không được nhỏ hơn số lượng đang tạm giữ "
                f"({existing.get('reserved_stock', 0)})"
            ),
            error_code="INVALID_STOCK_LEVEL",
            status_code=status.HTTP_409_CONFLICT,
        )

    return success_response(
        data=_serialize_laptop(updated),
        message="Cập nhật tồn kho thành công",
    )