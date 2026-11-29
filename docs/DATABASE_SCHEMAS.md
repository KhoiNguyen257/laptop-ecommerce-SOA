# Thiết kế Cơ sở Dữ liệu Độc lập: Hệ thống Bán Laptop Trực tuyến (SOA)

## 1. Product Database (MongoDB - `product_db`) — Phụ trách: Tuấn

**Lý do chọn MongoDB:** Mỗi dòng laptop (Gaming, Văn phòng, Workstation) có tập thông số kỹ thuật (`specs`) khác nhau. Lưu dạng Document giúp mở rộng thuộc tính cấu hình trong tương lai mà không cần thay đổi cấu trúc bảng (Schema Migration).

### 1.1. Collection: `laptops`
Lưu trữ thông tin danh mục sản phẩm và trạng thái tồn kho 2 lớp (`total_stock` và `reserved_stock`) để phục vụ quy trình giữ chỗ 2 bước.

* **Công thức tồn kho khả dụng:** `available_stock = total_stock - reserved_stock`
* **Chỉ mục (Indexes):**
  * `sku`: Unique Index
  * `brand`, `price`: Compound Index phục vụ tìm kiếm & lọc

```json
{
  "_id": "ObjectId('6742a1b2c3d4e5f678901234')",
  "sku": "ASUS-TUF-F15-2026",
  "name": "Laptop ASUS TUF Gaming F15 FX507",
  "brand": "ASUS",
  "price": 24990000,
  "specs": {
    "cpu": "Intel Core i7-13620H",
    "ram": "16GB DDR5 4800MHz",
    "storage": "512GB NVMe PCIe Gen4 SSD",
    "gpu": "NVIDIA GeForce RTX 4060 8GB",
    "display": "15.6 inch FHD 144Hz IPS",
    "weight_gram": 2200
  },
  "total_stock": 15,
  "reserved_stock": 2,
  "is_active": true,
  "created_at": "2026-11-24T04:00:00Z",
  "updated_at": "2026-11-24T04:00:00Z"
}
```

### 1.2. Collection: `stock_reservations`
Lưu vết các phiên tạm giữ và biến động tồn kho theo từng `order_id` để đảm bảo tính **lũy đẳng (idempotent)** — tránh trừ kho 2 lần, nhả kho 2 lần hoặc hoàn kho 2 lần nếu nhận trùng yêu cầu từ các service khác.

* **Chỉ mục (Indexes):** `order_id` (Unique Index)

```json
{
  "_id": "ObjectId('6742a999c3d4e5f678909999')",
  "order_id": "550e8400-e29b-41d4-a716-446655440000",
  "items": [
    {
      "product_id": "6742a1b2c3d4e5f678901234",
      "sku": "ASUS-TUF-F15-2026",
      "quantity": 1
    }
  ],
  "status": "RESERVED",
  "created_at": "2026-11-24T04:10:00Z",
  "expires_at": "2026-11-24T04:25:00Z"
}
```
* **Các giá trị hợp lệ của `status`:**
  * `RESERVED`: Đã tạm giữ tồn kho ở Bước 1 (`reserved_stock += qty`).
  * `COMMITTED`: Đã trừ kho vĩnh viễn sau khi thanh toán thành công (`total_stock -= qty`, `reserved_stock -= qty`).
  * `RELEASED`: Đã nhả tồn kho tạm giữ khi hủy đơn `PENDING_PAYMENT`, thanh toán thất bại hoặc bù trừ lỗi lưu DB (`reserved_stock -= qty`).
  * `RESTOCKED`: Đã cộng trả lại tồn kho thực tế khi đơn hàng giao thất bại / hoàn hàng từ GHN (`total_stock += qty`).

---

## 2. Order Database (PostgreSQL - `order_db`) — Phụ trách: Tuấn

**Lý do chọn PostgreSQL:** Quản lý đơn hàng và tổng tiền đòi hỏi tính nhất quán ACID chặt chẽ.

**Nguyên tắc độc lập dữ liệu & Quy tắc nghiệp vụ:**
* Cột `user_id` chỉ lưu giá trị UUID tham chiếu sang `Auth DB`, **không đặt khóa ngoại (Foreign Key)**.
* Cột `product_id` chỉ lưu chuỗi ObjectId tham chiếu sang `Product DB`, **không đặt khóa ngoại**.
* Các cột `*_snapshot` đóng băng tên, SKU, cấu hình tóm tắt và đơn giá laptop tại thời điểm đặt hàng.
* **Chính sách Freeship:** `shipping_fee` mặc định bằng `0` (`total_amount = subtotal_amount`). Cước phí vận chuyển thực tế từ GHN được lưu bên `Delivery DB` để đối soát chi phí vận hành.
* **Cột `tracking_code`:** Lưu mã vận đơn GHN do `Delivery Service` đồng bộ ngược về khi đơn chuyển sang trạng thái `SHIPPING`.

### Script SQL Khởi tạo Bảng (DDL)

```sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TYPE order_status_enum AS ENUM (
    'PENDING_PAYMENT',
    'PAID',
    'PACKING',
    'SHIPPING',
    'DELIVERED',
    'CANCELLED'
);

CREATE TABLE orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL,
    status order_status_enum NOT NULL DEFAULT 'PENDING_PAYMENT',
    subtotal_amount NUMERIC(15, 2) NOT NULL CHECK (subtotal_amount >= 0),
    shipping_fee NUMERIC(15, 2) NOT NULL DEFAULT 0 CHECK (shipping_fee >= 0),
    total_amount NUMERIC(15, 2) NOT NULL CHECK (total_amount >= 0),
    receiver_name VARCHAR(150) NOT NULL,
    receiver_phone VARCHAR(20) NOT NULL,
    shipping_address TEXT NOT NULL,
    to_district_id INT NOT NULL,
    to_ward_code VARCHAR(20) NOT NULL,
    tracking_code VARCHAR(100) NULL,
    cancel_reason TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE order_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id VARCHAR(50) NOT NULL,
    sku_snapshot VARCHAR(100) NOT NULL,
    product_name_snapshot VARCHAR(255) NOT NULL,
    specs_snapshot JSONB NOT NULL,
    unit_price_snapshot NUMERIC(15, 2) NOT NULL CHECK (unit_price_snapshot >= 0),
    quantity INT NOT NULL CHECK (quantity > 0)
);

CREATE INDEX idx_orders_user_id ON orders(user_id);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_tracking_code ON orders(tracking_code);
CREATE INDEX idx_order_items_order_id ON order_items(order_id);
```