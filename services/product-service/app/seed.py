from datetime import datetime, timezone
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

INITIAL_LAPTOPS: list[dict[str, Any]] = [
    {
        "sku": "LENOVO-TP-X1C-G12",
        "name": "Laptop Lenovo ThinkPad X1 Carbon Gen 12",
        "brand": "Lenovo",
        "price": 42990000,
        "image_url": "https://placehold.co/600x400/f8fafc/0f172a?text=ThinkPad+X1+Carbon+Gen+12",
        "specs": {
            "cpu": "Intel Core Ultra 7 155U",
            "ram": "16GB LPDDR5x 6400MHz",
            "storage": "512GB NVMe PCIe Gen4 SSD",
            "gpu": "Intel Graphics tích hợp",
            "display": "14 inch 2.8K OLED 120Hz",
            "weight_gram": 1090,
        },
        "total_stock": 8,
    },
    {
        "sku": "LENOVO-LEGION-5-2026",
        "name": "Laptop Lenovo Legion 5 Pro 16IRX9",
        "brand": "Lenovo",
        "price": 36490000,
        "image_url": "https://placehold.co/600x400/f8fafc/0f172a?text=Lenovo+Legion+5+Pro",
        "specs": {
            "cpu": "Intel Core i7-14700HX",
            "ram": "16GB DDR5 5600MHz",
            "storage": "1TB NVMe PCIe Gen4 SSD",
            "gpu": "NVIDIA GeForce RTX 4060 8GB",
            "display": "16 inch WQXGA 240Hz IPS",
            "weight_gram": 2500,
        },
        "total_stock": 10,
    },
    {
        "sku": "ASUS-TUF-F15-2026",
        "name": "Laptop ASUS TUF Gaming F15 FX507",
        "brand": "ASUS",
        "price": 24990000,
        "image_url": "https://placehold.co/600x400/f8fafc/0f172a?text=ASUS+TUF+Gaming+F15",
        "specs": {
            "cpu": "Intel Core i7-13620H",
            "ram": "16GB DDR5 4800MHz",
            "storage": "512GB NVMe PCIe Gen4 SSD",
            "gpu": "NVIDIA GeForce RTX 4060 8GB",
            "display": "15.6 inch FHD 144Hz IPS",
            "weight_gram": 2200,
        },
        "total_stock": 15,
    },
    {
        "sku": "DELL-XPS-13-9340",
        "name": "Laptop Dell XPS 13 9340 OLED",
        "brand": "Dell",
        "price": 39990000,
        "image_url": "https://placehold.co/600x400/f8fafc/0f172a?text=Dell+XPS+13+9340",
        "specs": {
            "cpu": "Intel Core Ultra 7 155H",
            "ram": "16GB LPDDR5x 7467MHz",
            "storage": "512GB NVMe PCIe Gen4 SSD",
            "gpu": "Intel Arc Graphics",
            "display": "13.4 inch 3K OLED Cảm ứng",
            "weight_gram": 1190,
        },
        "total_stock": 7,
    },
    {
        "sku": "APPLE-MBA-M3-13",
        "name": "MacBook Air 13 inch M3 (16GB / 512GB)",
        "brand": "Apple",
        "price": 31990000,
        "image_url": "https://placehold.co/600x400/f8fafc/0f172a?text=MacBook+Air+13+M3",
        "specs": {
            "cpu": "Apple M3 8-Core",
            "ram": "16GB Unified Memory",
            "storage": "512GB SSD",
            "gpu": "Apple 10-Core GPU",
            "display": "13.6 inch Liquid Retina",
            "weight_gram": 1240,
        },
        "total_stock": 12,
    },
    {
        "sku": "HP-VICTUS-16-R02",
        "name": "Laptop HP Victus 16 Gaming",
        "brand": "HP",
        "price": 21490000,
        "image_url": "https://placehold.co/600x400/f8fafc/0f172a?text=HP+Victus+16+Gaming",
        "specs": {
            "cpu": "AMD Ryzen 5 8645HS",
            "ram": "16GB DDR5 5600MHz",
            "storage": "512GB NVMe PCIe Gen4 SSD",
            "gpu": "NVIDIA GeForce RTX 4050 6GB",
            "display": "16.1 inch FHD 144Hz IPS",
            "weight_gram": 2330,
        },
        "total_stock": 14,
    },
    {
        "sku": "MSI-PRESTIGE-14-AI",
        "name": "Laptop MSI Prestige 14 AI Evo",
        "brand": "MSI",
        "price": 27990000,
        "image_url": "https://placehold.co/600x400/f8fafc/0f172a?text=MSI+Prestige+14+AI",
        "specs": {
            "cpu": "Intel Core Ultra 7 155H",
            "ram": "16GB DDR5 5600MHz",
            "storage": "1TB NVMe PCIe Gen4 SSD",
            "gpu": "Intel Arc Graphics",
            "display": "14 inch FHD+ 100% sRGB",
            "weight_gram": 1700,
        },
        "total_stock": 9,
    },
    {
        "sku": "ACER-SWIFT-GO-14",
        "name": "Laptop Acer Swift Go 14 OLED",
        "brand": "Acer",
        "price": 18490000,
        "image_url": "https://placehold.co/600x400/f8fafc/0f172a?text=Acer+Swift+Go+14+OLED",
        "specs": {
            "cpu": "Intel Core Ultra 5 125H",
            "ram": "16GB LPDDR5x",
            "storage": "512GB NVMe PCIe Gen4 SSD",
            "gpu": "Intel Arc Graphics",
            "display": "14 inch 2.8K OLED 90Hz",
            "weight_gram": 1320,
        },
        "total_stock": 16,
    },
]


async def seed_initial_laptops(db: AsyncIOMotorDatabase) -> int:
    """Chỉ tự động nạp 8 mẫu laptop khi collection laptops đang hoàn toàn trống."""
    existing_count = await db["laptops"].count_documents({})
    if existing_count > 0:
        return 0

    now = datetime.now(timezone.utc)
    docs = [
        {
            **item,
            "reserved_stock": 0,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        for item in INITIAL_LAPTOPS
    ]
    result = await db["laptops"].insert_many(docs)
    return len(result.inserted_ids)