# Thiết kế Cơ sở Dữ liệu Độc lập: Hệ thống Bán Laptop Trực tuyến (SOA)

## 1. Product Database (MongoDB - `product_db`) — Phụ trách: Tuấn

**Lý do chọn MongoDB:** Mỗi dòng laptop (Gaming, Văn phòng, Workstation) có tập thông số kỹ thuật (`specs`) khác nhau. Lưu dạng Document giúp mở rộng thuộc tính cấu hình trong tương lai mà không cần thay đổi cấu trúc bảng (Schema Migration).

### 1.1. Collection: `laptops`
Lưu trữ thông tin danh mục sản phẩm, ảnh đại diện (`image_url`) và trạng thái tồn kho 2 lớp (`total_stock` và `reserved_stock`) để phục vụ quy trình giữ chỗ 2 bước. Khi khởi động dịch vụ (`lifespan`), nếu collection đang trống và `AUTO_SEED_LAPTOPS=true`, hệ thống tự động nạp sẵn 8 mẫu laptop phổ biến phủ 7 thương hiệu.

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
  "image_url": "[https://placehold.co/600x400/f8fafc/0f172a?text=ASUS+TUF+Gaming+F15](https://placehold.co/600x400/f8fafc/0f172a?text=ASUS+TUF+Gaming+F15)",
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
Lưu vết các phiên tạm giữ và biến động tồn kho theo từng `order_id` để đảm bảo tính **lũy đẳng (idempotent)** và **khả năng phục hồi sau sự cố (crash recovery)** — tránh trừ kho 2 lần, nhả kho 2 lần hoặc hoàn kho 2 lần khi nhận yêu cầu lặp hoặc yêu cầu đồng thời từ các service khác.

* **Chỉ mục (Indexes):** `order_id` (Unique Index)
* **Chống Livelock khi giữ chỗ nhiều món (Batch Reserve):** Trước khi cập nhật nguyên tử từng sản phẩm, mảng `items` được gộp số lượng theo `product_id` và sắp xếp tăng dần theo `product_id`. Nếu bất kỳ món nào không đủ tồn kho khả dụng, toàn bộ các món đã giữ chỗ trước đó trong cùng phiên sẽ được hoàn tác (`reserved_stock -= qty`) và trả `409 INSUFFICIENT_STOCK`.
* **Chống xử lý trùng & phục hồi tiến trình treo:** Khi thực hiện `commit`, `release` hoặc `restock`, service dùng `find_one_and_update` chiếm quyền nguyên tử sang trạng thái trung gian (`COMMITTING`, `RELEASING`, `RESTOCKING`). Yêu cầu đồng thời đến trong lúc đang xử lý sẽ nhận `409 RESERVATION_IN_PROGRESS`; nếu tiến trình trước bị treo quá `30` giây (`IN_PROGRESS_STALE_SECONDS = 30`, căn cứ theo `updated_at`), yêu cầu mới được phép tiếp quản lại.
* **Trường `applied_actions`:** Lưu đối tượng ánh xạ `<TARGET_STATUS>: [product_id, ...]` (ví dụ `applied_actions.COMMITTED`), cập nhật bằng `$addToSet` sau mỗi sản phẩm thành công. Khi một yêu cầu tiếp quản lại phiên bị treo dở dang, service chỉ áp dụng biến động tồn kho cho các `product_id` chưa có trong `applied_actions.<TARGET_STATUS>`, đảm bảo không bao giờ trừ hoặc cộng kho hai lần.

```json
{
  "_id": "ObjectId('6742a999c3d4e5f678909999')",
  "order_id": "550e8400-e29b-41d4-a716-446655440000",
  "items": [
    {
      "product_id": "6742a1b2c3d4e5f678901234",
      "sku": "ASUS-TUF-F15-2026",
      "name": "Laptop ASUS TUF Gaming F15 FX507",
      "specs": {
        "cpu": "Intel Core i7-13620H",
        "ram": "16GB DDR5 4800MHz",
        "storage": "512GB NVMe PCIe Gen4 SSD",
        "gpu": "NVIDIA GeForce RTX 4060 8GB",
        "display": "15.6 inch FHD 144Hz IPS",
        "weight_gram": 2200
      },
      "unit_price": 24990000,
      "quantity": 1
    }
  ],
  "status": "COMMITTED",
  "applied_actions": {
    "COMMITTED": [
      "6742a1b2c3d4e5f678901234"
    ]
  },
  "created_at": "2026-11-24T04:10:00Z",
  "updated_at": "2026-11-24T04:12:05Z",
  "expires_at": "2026-11-24T04:25:00Z"
}
```

* **Các giá trị hợp lệ của `status` (4 trạng thái chốt + 3 trạng thái trung gian):**
  * `RESERVED`: Đã tạm giữ tồn kho ở Bước 1 (`reserved_stock += qty`).
  * `COMMITTING`: Trạng thái trung gian đang thực hiện chốt trừ kho vĩnh viễn (`RESERVED -> COMMITTING -> COMMITTED`).
  * `COMMITTED`: Đã trừ kho vĩnh viễn sau khi thanh toán thành công (`total_stock -= qty`, `reserved_stock -= qty`).
  * `RELEASING`: Trạng thái trung gian đang nhả tồn kho tạm giữ (`RESERVED -> RELEASING -> RELEASED`).
  * `RELEASED`: Đã nhả tồn kho tạm giữ khi hủy đơn `PENDING_PAYMENT`, thanh toán thất bại hoặc bù trừ lỗi lưu DB (`reserved_stock -= qty`).
  * `RESTOCKING`: Trạng thái trung gian đang cộng trả tồn kho thực tế (`COMMITTED -> RESTOCKING -> RESTOCKED`).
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
    tracking_code VARCHAR(50) NULL,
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

---

## 3. Auth / IAM Database (PostgreSQL - `auth_db`)

**Lý do chọn PostgreSQL:** Đảm bảo tính toàn vẹn dữ liệu người dùng và hỗ trợ kiểu dữ liệu `NUMERIC` độ chính xác tùy ý (không giới hạn số chữ số) để lưu trữ an toàn **tích các số nguyên tố**, tránh tràn số nguyên 64-bit khi hệ thống mở rộng thêm nhiều quyền mới.

### Script SQL Khởi tạo Bảng & Dữ liệu Khởi tạo (DDL + Seed Data)

```sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE permissions (
    id SERIAL PRIMARY KEY,
    code INT UNIQUE NOT NULL CHECK (code >= 1000),
    prime_value INT UNIQUE NOT NULL CHECK (prime_value >= 2),
    service_domain VARCHAR(50) NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE roles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) UNIQUE NOT NULL,
    permission_product NUMERIC NOT NULL CHECK (permission_product >= 1),
    description TEXT NULL
);

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role_id INT NOT NULL REFERENCES roles(id),
    custom_permission_product NUMERIC NOT NULL CHECK (custom_permission_product >= 1),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_role_id ON users(role_id);

-- Dữ liệu khởi tạo (Seed Data): 11 Mã quyền 1000+ <-> Số nguyên tố
INSERT INTO permissions (code, prime_value, service_domain, description) VALUES
    (1001, 2,  'PRODUCT',  'Xem danh sách, tìm kiếm và chi tiết cấu hình laptop'),
    (1002, 3,  'PRODUCT',  'Thêm mới, cập nhật thông số kỹ thuật và giá bán laptop'),
    (1003, 5,  'PRODUCT',  'Nhập kho, điều chỉnh số lượng tồn kho thực tế'),
    (2001, 7,  'ORDER',    'Tạo đơn đặt mua laptop (kích hoạt giữ chỗ tồn kho)'),
    (2002, 11, 'ORDER',    'Xem lịch sử đơn hàng cá nhân và hủy đơn PENDING_PAYMENT'),
    (2003, 13, 'ORDER',    'Xem toàn bộ đơn hệ thống và xác nhận đóng gói đơn'),
    (3001, 17, 'PAYMENT',  'Khởi tạo giao dịch thanh toán VNPay cho đơn hàng'),
    (3002, 19, 'PAYMENT',  'Tra cứu lịch sử giao dịch và đối soát thanh toán'),
    (4001, 23, 'DELIVERY', 'Tính cước vận chuyển và theo dõi hành trình giao hàng'),
    (4002, 29, 'DELIVERY', 'Tạo vận đơn GHN và xử lý trạng thái hoàn hàng'),
    (5001, 31, 'AUTH',     'Quản lý tài khoản nhân sự và cấu hình gán quyền/vai trò');

-- Dữ liệu khởi tạo (Seed Data): 4 Vai trò Primary Actors
INSERT INTO roles (id, name, permission_product, description) VALUES
    (1, 'Customer',        60214,  '2 * 7 * 11 * 17 * 23'),
    (2, 'Catalog_Manager', 30,     '2 * 3 * 5'),
    (3, 'Order_Staff',     329498, '2 * 13 * 19 * 23 * 29'),
    (4, 'IAM_Admin',       31,     '31 (Tách bạch hoàn toàn khỏi nghiệp vụ bán hàng)');
    SELECT setval(pg_get_serial_sequence('roles', 'id'), (SELECT MAX(id) FROM roles));
```

---

## 4. Payment Database (PostgreSQL - `payment_db`)

**Nguyên tắc độc lập dữ liệu:** Các cột `order_id` và `user_id` chỉ lưu UUID tham chiếu logic, **tuyệt đối không đặt khóa ngoại** sang `Order DB` hay `Auth DB`. Cột `raw_callback_payload (JSONB)` lưu nguyên bản gói tin IPN từ VNPay phục vụ đối soát kế toán.

### Script SQL Khởi tạo Bảng (DDL)

```sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TYPE payment_status_enum AS ENUM (
    'INITIATED',
    'SUCCESS',
    'FAILED'
);

CREATE TABLE transactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID NOT NULL,
    user_id UUID NOT NULL,
    amount NUMERIC(15, 2) NOT NULL CHECK (amount > 0),
    provider VARCHAR(30) NOT NULL DEFAULT 'VNPAY',
    vnp_txn_ref VARCHAR(100) UNIQUE NOT NULL,
    vnp_transaction_no VARCHAR(100) NULL,
    status payment_status_enum NOT NULL DEFAULT 'INITIATED',
    raw_callback_payload JSONB NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_transactions_order_id ON transactions(order_id);
CREATE INDEX idx_transactions_vnp_txn_ref ON transactions(vnp_txn_ref);
```

---

## 5. Delivery Database (PostgreSQL - `delivery_db`)

**Nguyên tắc độc lập dữ liệu:** Cột `order_id` có ràng buộc `UNIQUE` (mỗi đơn hàng tương ứng tối đa một vận đơn hoạt động) nhưng **không đặt khóa ngoại** sang `Order DB`. Cột `shipping_fee` lưu cước phí thực tế do GHN trả về phục vụ **đối soát chi phí vận hành của cửa hàng** (do khách hàng được hưởng chính sách Freeship laptop).

### Script SQL Khởi tạo Bảng (DDL)

```sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TYPE shipment_status_enum AS ENUM (
    'READY_TO_PICK',
    'DELIVERING',
    'DELIVERED',
    'RETURNED'
);

CREATE TABLE shipments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID UNIQUE NOT NULL,
    provider VARCHAR(30) NOT NULL DEFAULT 'GHN',
    tracking_code VARCHAR(50) UNIQUE NOT NULL,
    shipping_fee NUMERIC(15, 2) NOT NULL CHECK (shipping_fee >= 0),
    weight_gram INT NOT NULL CHECK (weight_gram > 0),
    receiver_info JSONB NOT NULL,
    status shipment_status_enum NOT NULL DEFAULT 'READY_TO_PICK',
    raw_webhook_logs JSONB NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_shipments_order_id ON shipments(order_id);
CREATE INDEX idx_shipments_tracking_code ON shipments(tracking_code);
```