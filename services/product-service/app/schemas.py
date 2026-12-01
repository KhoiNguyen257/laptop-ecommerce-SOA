from pydantic import BaseModel, ConfigDict, Field


class LaptopSpecs(BaseModel):
    model_config = ConfigDict(extra="allow")

    cpu: str = Field(..., min_length=1)
    ram: str = Field(..., min_length=1)
    storage: str = Field(..., min_length=1)
    gpu: str = Field(..., min_length=1)
    display: str = Field(..., min_length=1)
    weight_gram: int = Field(..., gt=0)


class LaptopCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=100)
    name: str = Field(..., min_length=2, max_length=255)
    brand: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., gt=0)
    image_url: str | None = Field(default=None, max_length=1000)
    specs: LaptopSpecs
    total_stock: int = Field(default=0, ge=0)
    is_active: bool = True


class LaptopUpdate(BaseModel):
    sku: str | None = Field(default=None, min_length=2, max_length=100)
    name: str | None = Field(default=None, min_length=2, max_length=255)
    brand: str | None = Field(default=None, min_length=1, max_length=100)
    price: float | None = Field(default=None, gt=0)
    image_url: str | None = Field(default=None, max_length=1000)
    specs: LaptopSpecs | None = None
    is_active: bool | None = None


class StockUpdate(BaseModel):
    total_stock: int = Field(..., ge=0)


class ReserveItem(BaseModel):
    product_id: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)


class InventoryReserveRequest(BaseModel):
    order_id: str = Field(..., min_length=1)
    items: list[ReserveItem] = Field(..., min_length=1)


class InventoryOrderActionRequest(BaseModel):
    order_id: str = Field(..., min_length=1)