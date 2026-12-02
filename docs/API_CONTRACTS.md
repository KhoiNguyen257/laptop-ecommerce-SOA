# Hợp đồng API Hệ thống Bán Laptop Trực tuyến (API Contracts - v1)

## 1. Quy ước Chung (Global Conventions)
- **Base URL (qua API Gateway):** `http://localhost:8000`
- **Định dạng dữ liệu:** JSON, toàn bộ tên trường bắt buộc dùng `snake_case` (VD: `order_id`, `receiver_phone`, `unit_price_snapshot`).
- **Định danh & Bảo mật Header:**
  - `Authorization: Bearer <JWT_TOKEN>` — Bắt buộc với các Route `Protected`. API Gateway giải mã JWT, kiểm tra phép chia hết số nguyên tố (`perm_product % required_prime == 0`), sau đó gắn Header `X-User-Id` trước khi chuyển tiếp xuống service con.
  - `X-Internal-Key: <INTERNAL_API_KEY>` — Bắt buộc với các Route `Internal` (`/internal/v1/*`). **API Gateway chặn tuyệt đối mọi truy cập từ bên ngoài vào đường dẫn `/internal/*`.**
- **Quy tắc Kiểm tra Prime `2` (`1001`) trên Route xem sản phẩm:** Hai endpoint `GET /api/v1/products` và `GET /api/v1/products/{id}` mở Public cho khách vãng lai (không có JWT). Nếu request có đính kèm JWT, API Gateway bắt buộc kiểm tra `perm_product % 2 == 0` (chặn `IAM_Admin` có `perm_product = 31` truy cập nghiệp vụ sản phẩm).

## 2. Khung Phản hồi & Quy tắc Nghiệp vụ Cốt lõi

### Khung Phản hồi Thành công (`200 OK`, `201 Created`)
```json
{
  "success": true,
  "message": "Mô tả ngắn gọn kết quả",
  "data": {}
}
```

### Khung Phản hồi Thất bại (`400`, `401`, `403`, `404`, `409`, `502`)
```json
{
  "success": false,
  "error_code": "MA_LOI_VIET_HOA",
  "message": "Thông báo lỗi rõ ràng cho người dùng/client",
  "details": {}
}
```
*Quy ước HTTP Status Code:* `400` (Sai dữ liệu đầu vào / Pydantic validation), `401` (Chưa đăng nhập / Token hết hạn), `403` (Không chia hết cho số nguyên tố yêu cầu hoặc không phải chủ sở hữu tài nguyên), `404` (Không tìm thấy tài nguyên), `409` (Xung đột nghiệp vụ — hết tồn kho, sai trạng thái đơn), `502` (Lỗi kết nối dịch vụ nội bộ hoặc VNPay/GHN).

### Hai Quy tắc Nghiệp vụ Bắt buộc
1. **Quy tắc Hủy đơn (`POST /api/v1/orders/{id}/cancel`):** Khách hàng chỉ được phép hủy đơn khi trạng thái đơn đang là `PENDING_PAYMENT`. Nếu đơn đã chuyển sang `PAID`, `PACKING`, `SHIPPING`, `DELIVERED` hoặc `CANCELLED`, hệ thống từ chối với mã `409 Conflict` và `error_code: "ORDER_CANNOT_BE_CANCELLED"`.
2. **Quy tắc Phí vận chuyển (Chính sách Freeship Laptop):** Toàn bộ đơn hàng mua laptop áp dụng chính sách miễn phí giao hàng cho khách (`orders.shipping_fee = 0`, `total_amount = subtotal_amount`), khách thanh toán đúng tiền máy qua VNPay. Cước phí vận chuyển thực tế tính từ GHN API được lưu tại `Delivery DB` (`shipments.shipping_fee`) phục vụ đối soát chi phí vận hành của cửa hàng.

---

## 3. Chi tiết Hợp đồng 5 Microservices

### 3.1. Auth / IAM Service (`:8001`) — Phụ trách: Alex
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `POST /api/v1/auth/register` | Public | - | Đăng ký tài khoản Khách mua hàng (mặc định `perm_product = 60214`) |
| `POST /api/v1/auth/login` | Public | - | Đăng nhập, trả về JWT chứa `sub`, `email`, `role_id`, `perm_product` |
| `POST /api/v1/auth/users` | Protected | `31` | IAM Admin tạo tài khoản cho nhân viên nội bộ (`Catalog_Manager`, `Order_Staff`) |
| `GET /api/v1/auth/permissions` | Protected | `31` | IAM Admin xem danh sách bảng ánh xạ mã quyền `1000+` và số nguyên tố |
| `PATCH /api/v1/auth/users/{id}/permissions` | Protected | `31` | IAM Admin cấp thêm (`GRANT` - nhân) hoặc thu hồi (`REVOKE` - chia) quyền theo mã `1000+` |

**Mẫu `POST /api/v1/auth/login` Response (`200 OK`):**
```json
{
  "success": true,
  "message": "Đăng nhập thành công",
  "data": {
    "access_token": "eyJhbGciOiJIUzI1NiIs...",
    "token_type": "bearer",
    "user": {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "email": "khachhang@example.com",
      "role_id": 1,
      "perm_product": 60214
    }
  }
}
```

**Mẫu `PATCH /api/v1/auth/users/{id}/permissions` Request & Response:**
```json
// Request (action: "GRANT" hoặc "REVOKE"; Auth Service tự tra số nguyên tố từ permission_code)
{
  "action": "GRANT",
  "permission_code": 1003
}

// Response (200 OK)
{
  "success": true,
  "message": "Cập nhật quyền người dùng thành công",
  "data": {
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "permission_code": 1003,
    "prime_value": 5,
    "new_perm_product": 301070
  }
}
```

---

### 3.2. Product & Inventory Service (`:8002`) — Phụ trách: Tuấn
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `GET /api/v1/products` | Public / Opt-JWT | `2`* | Xem danh sách & lọc cấu hình laptop (*kiểm tra Prime `2` nếu có JWT) |
| `GET /api/v1/products/{id}` | Public / Opt-JWT | `2`* | Xem chi tiết thông số & tồn kho khả dụng (`total - reserved`) |
| `POST /api/v1/products` | Protected | `3` | NV Kho thêm mới mẫu laptop |
| `PUT /api/v1/products/{id}` | Protected | `3` | NV Kho cập nhật thông số kỹ thuật và giá bán laptop |
| `PATCH /api/v1/products/{id}/stock` | Protected | `5` | NV Kho nhập/điều chỉnh `total_stock` |
| `POST /internal/v1/inventory/reserve` | Internal | Key | **[Bước 1 - Batch]** Tạm giữ tồn kho toàn bộ `items` của đơn hàng (`reserved_stock += qty`) |
| `POST /internal/v1/inventory/commit` | Internal | Key | **[Bước 2 - Thành công]** Trừ kho vĩnh viễn theo `order_id` (`total -= qty`, `reserved -= qty`) |
| `POST /internal/v1/inventory/release` | Internal | Key | **[Bước 2 / Rollback]** Nhả tồn kho tạm giữ theo `order_id` (`reserved -= qty`) |
| `POST /internal/v1/inventory/restock` | Internal | Key | **[Chiều về - Hoàn hàng]** Cộng trả `total_stock` theo `order_id` khi GHN báo `RETURNED` |

**Mẫu `POST /internal/v1/inventory/reserve` Request & Response:**
```json
// Request
{
  "order_id": "550e8400-e29b-41d4-a716-446655440000",
  "items": [
    {
      "product_id": "6742a1b2c3d4e5f678901234",
      "quantity": 1
    }
  ]
}

// Response (200 OK)
{
  "success": true,
  "message": "Tạm giữ tồn kho thành công",
  "data": {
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
    ]
  }
}
```
*(Nếu bất kỳ sản phẩm nào không đủ hàng, toàn bộ yêu cầu giữ kho bị hủy và trả về `409 Conflict` với `error_code: "INSUFFICIENT_STOCK"`).*

**Mẫu Request cho `commit`, `release` và `restock` (`/internal/v1/inventory/{action}`):**
```json
{
  "order_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

---

### 3.3. Order Service (`:8003`) — Phụ trách: Tuấn
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `POST /api/v1/orders` | Protected | `7` | **[Bước 1]** Sinh trước `order_id`, gọi `/internal/v1/inventory/reserve`, lưu đơn `PENDING_PAYMENT` (`shipping_fee = 0`) & snapshot giá |
| `GET /api/v1/orders/my-orders` | Protected | `11` | Khách xem lịch sử đơn hàng cá nhân (lọc theo `X-User-Id`) |
| `POST /api/v1/orders/{id}/cancel` | Protected | `11` | **[Chiều về]** Khách hủy đơn (chỉ cho phép khi `PENDING_PAYMENT`) -> gọi `/internal/v1/inventory/release` |
| `GET /api/v1/orders` | Protected | `13` | NV Điều phối xem toàn bộ danh sách đơn hàng hệ thống (hỗ trợ query `?status=...`) |
| `PATCH /api/v1/orders/{id}/pack` | Protected | `13` | NV Điều phối xác nhận đóng gói đơn đã `PAID` -> chuyển sang `PACKING` |
| `GET /internal/v1/orders/{id}` | Internal | Key | Trả về `order_id`, `user_id`, `status`, `total_amount`, `shipping_address` để Payment và Delivery xác thực |
| `PATCH /internal/v1/orders/{id}/payment-status` | Internal | Key | **[Bước 2 - Chiều về]** Payment báo `PAID` (-> gọi `commit`) hoặc `FAILED` (-> đổi sang `CANCELLED` & gọi `release`) |
| `PATCH /internal/v1/orders/{id}/delivery-status` | Internal | Key | **[Chiều về]** Delivery đồng bộ `SHIPPING` (kèm `tracking_code`), `DELIVERED` hoặc `RETURNED` (-> đổi sang `CANCELLED` & gọi `restock`) |

**Mẫu `POST /api/v1/orders` Request & Response (`201 Created`):**
```json
// Request
{
  "items": [
    { "product_id": "6742a1b2c3d4e5f678901234", "quantity": 1 }
  ],
  "shipping_address": {
    "receiver_name": "Nguyễn Văn A",
    "receiver_phone": "0909123456",
    "address": "227 Nguyễn Văn Cừ, Quận 5, TP.HCM",
    "to_district_id": 1447,
    "to_ward_code": "20511"
  }
}

// Response (201 Created)
{
  "success": true,
  "message": "Tạo đơn hàng thành công, vui lòng thanh toán",
  "data": {
    "order_id": "550e8400-e29b-41d4-a716-446655440000",
    "status": "PENDING_PAYMENT",
    "subtotal_amount": 24990000,
    "shipping_fee": 0,
    "total_amount": 24990000,
    "items": [
      {
        "product_id": "6742a1b2c3d4e5f678901234",
        "sku_snapshot": "ASUS-TUF-F15-2026",
        "product_name_snapshot": "Laptop ASUS TUF Gaming F15 FX507",
        "unit_price_snapshot": 24990000,
        "quantity": 1
      }
    ]
  }
}
```

**Mẫu `GET /internal/v1/orders/{id}` Response (`200 OK`):**
```json
{
  "success": true,
  "message": "Lấy thông tin đơn hàng nội bộ thành công",
  "data": {
    "order_id": "550e8400-e29b-41d4-a716-446655440000",
    "user_id": "11111111-2222-3333-4444-555555555555",
    "status": "PENDING_PAYMENT",
    "total_amount": 24990000,
    "shipping_address": {
      "receiver_name": "Nguyễn Văn A",
      "receiver_phone": "0909123456",
      "address": "227 Nguyễn Văn Cừ, Quận 5, TP.HCM",
      "to_district_id": 1447,
      "to_ward_code": "20511"
    }
  }
}
```

**Mẫu Request cho 2 API `PATCH` nội bộ của Order Service:**
```json
// PATCH /internal/v1/orders/{id}/payment-status (status: "PAID" hoặc "FAILED")
{
  "status": "PAID",
  "transaction_id": "tx-112233"
}

// PATCH /internal/v1/orders/{id}/delivery-status (status: "SHIPPING", "DELIVERED", "RETURNED"; tracking_code tùy chọn)
{
  "status": "SHIPPING",
  "tracking_code": "L3A89X"
}
```

---

### 3.4. Payment Service (`:8004`) — Phụ trách: Khang
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `POST /api/v1/payments/create` | Protected | `17` | **[Bước 1]** Gọi `GET /internal/v1/orders/{id}` kiểm tra `order.user_id == X-User-Id` & `PENDING_PAYMENT`, lấy `total_amount` gốc, tạo giao dịch `INITIATED` và sinh URL VNPay |
| `GET /api/v1/payments/vnpay-ipn` | Webhook | Checksum | **[Bước 2 - Chiều về]** VNPay gọi Server-to-Server: xác thực `vnp_SecureHash`, `vnp_Amount == amount * 100` & Idempotency (khóa dòng `FOR UPDATE`) -> cập nhật `SUCCESS/FAILED` và gọi ngược về Order |
| `GET /api/v1/payments/vnpay-return` | Public | - | Nhận chuyển hướng trình duyệt của khách sau khi thanh toán để trả thông báo giao diện (**tuyệt đối không chốt trạng thái đơn tại đây**, chỉ chốt tại `vnpay-ipn`) |
| `GET /api/v1/payments/transactions` | Protected | `19` | NV Điều phối / Đối soát xem lịch sử giao dịch thanh toán (hỗ trợ lọc `?order_id=...&status=INITIATED|SUCCESS|FAILED`; trả `400 INVALID_PAYMENT_STATUS` nếu `status` không hợp lệ) |

**Mẫu `POST /api/v1/payments/create` Request & Response (`201 Created`):**
```json
// Request (Tuyệt đối không nhận amount từ Client để chống sửa giá)
{
  "order_id": "550e8400-e29b-41d4-a716-446655440000"
}

// Response (201 Created)
{
  "success": true,
  "message": "Khởi tạo phiên thanh toán thành công.",
  "data": {
    "transaction_id": "tx-112233",
    "order_id": "550e8400-e29b-41d4-a716-446655440000",
    "vnp_txn_ref": "PAY-A1B2C3D4E5F6",
    "amount": 24990000,
    "provider": "VNPAY",
    "status": "INITIATED",
    "payment_url": "[https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?vnp_Amount=2499000000](https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?vnp_Amount=2499000000)&..."
  }
}
```

---

### 3.5. Delivery Service (`:8005`) — Phụ trách: Khang
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `POST /api/v1/deliveries/calculate-fee` | Protected | `23` | Gọi GHN API tính cước vận chuyển thực tế (phục vụ ước tính/đối soát vận hành) |
| `POST /api/v1/deliveries/shipments` | Protected | `29` | NV Điều phối tạo vận đơn GHN: gọi `GET /internal/v1/orders/{id}` kiểm tra `PAID`/`PACKING` & lấy `shipping_address` -> gọi GHN -> gọi `PATCH` đồng bộ `SHIPPING` (kèm `tracking_code`) |
| `GET /api/v1/deliveries/shipments/{order_id}` | Protected | `23` | Khách / NV tra cứu mã vận đơn & trạng thái giao hàng (khách chỉ xem được vận đơn của chính mình; nhân sự có `perm >= 1` chia hết cho `29` xem được mọi vận đơn) |
| `POST /api/v1/deliveries/ghn-webhook` | Webhook | Token | **[Chiều về]** GHN đẩy `OrderCode` & `Status` -> tra `order_id` từ `DelivDB`, kiểm tra Idempotency (khóa dòng `FOR UPDATE`) -> cập nhật `DELIVERING` hoặc gọi `PATCH` đồng bộ `DELIVERED` / `RETURNED` về Order |

**Mẫu `POST /api/v1/deliveries/shipments` Request & Response (`201 Created`):**
```json
// Request (Địa chỉ người nhận lấy chuẩn từ Order Service qua GET /internal/v1/orders/{id})
{
  "order_id": "550e8400-e29b-41d4-a716-446655440000",
  "weight_gram": 2500
}

// Response (201 Created)
{
  "success": true,
  "message": "Tạo vận đơn giao hàng thành công.",
  "data": {
    "id": "ship-445566",
    "order_id": "550e8400-e29b-41d4-a716-446655440000",
    "provider": "GHN",
    "tracking_code": "L3A89X",
    "shipping_fee": 35000,
    "weight_gram": 2500,
    "receiver_info": {
      "receiver_name": "Nguyễn Văn A",
      "receiver_phone": "0909123456",
      "address": "227 Nguyễn Văn Cừ, Quận 5, TP.HCM",
      "to_district_id": 1447,
      "to_ward_code": "20511"
    },
    "status": "READY_TO_PICK",
    "raw_webhook_logs": [],
    "created_at": "2026-12-02T01:15:00Z",
    "updated_at": "2026-12-02T01:15:00Z"
  }
}
```