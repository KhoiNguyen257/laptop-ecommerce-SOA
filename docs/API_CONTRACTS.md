# Hợp đồng API Hệ thống Bán Laptop Trực tuyến (API Contracts - v1)

## 1. Quy ước Chung (Global Conventions)
- **Base URL (qua API Gateway):** `http://localhost:8000`
- **Định dạng dữ liệu:** JSON, toàn bộ tên trường bắt buộc dùng `snake_case` (VD: `order_id`, `unit_price_snapshot`).
- **Định danh & Bảo mật Header:**
  - `Authorization: Bearer <JWT_TOKEN>` — Bắt buộc với các Route `Protected`. API Gateway sẽ giải mã JWT, kiểm tra phép chia hết số nguyên tố (`perm_product % required_prime == 0`), sau đó gắn thêm Header `X-User-Id` trước khi chuyển tiếp xuống service con.
  - `X-Internal-Key: <INTERNAL_API_KEY>` — Bắt buộc với các Route `Internal` (`/internal/v1/*`). **API Gateway chặn tuyệt đối mọi truy cập từ bên ngoài vào đường dẫn `/internal/*`.**

## 2. Khung Phản hồi & Mã lỗi Chuẩn
### Thành công (`200 OK`, `201 Created`)
```json
{
  "success": true,
  "message": "Mô tả ngắn gọn kết quả",
  "data": {}
}
```

### Thất bại (`400`, `401`, `403`, `404`, `409`, `502`)
```json
{
  "success": false,
  "error_code": "MA_LOI_VIET_HOA",
  "message": "Thông báo lỗi rõ ràng cho người dùng/client",
  "details": {}
}
```
*Quy ước HTTP Status Code:* `400` (Sai dữ liệu đầu vào / Pydantic validation), `401` (Chưa đăng nhập / Token hết hạn), `403` (Không chia hết cho số nguyên tố yêu cầu), `404` (Không tìm thấy tài nguyên), `409` (Xung đột nghiệp vụ — VD: hết tồn kho khả dụng, đơn đã hủy), `502` (Lỗi kết nối dịch vụ nội bộ hoặc VNPay/GHN).

---

## 3. Chi tiết Hợp đồng 5 Microservices

### 3.1. Auth / IAM Service (`:8001`) — Phụ trách: Alex
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `POST /api/v1/auth/register` | Public | - | Đăng ký tài khoản Khách mua hàng (mặc định `perm_product = 60214`) |
| `POST /api/v1/auth/login` | Public | - | Đăng nhập, trả về JWT chứa `sub`, `role_id`, `perm_product` |
| `PATCH /api/v1/auth/users/{id}/permissions` | Protected | `31` | IAM Admin cấp thêm (nhân) hoặc thu hồi (chia) số nguyên tố |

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

---

### 3.2. Product & Inventory Service (`:8002`) — Phụ trách: Tuấn
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `GET /api/v1/products` | Public | - | Xem danh sách & lọc cấu hình laptop |
| `GET /api/v1/products/{id}` | Public | - | Xem chi tiết thông số & tồn kho khả dụng (`total - reserved`) |
| `POST /api/v1/products` | Protected | `3` | NV Kho thêm mới mẫu laptop |
| `PATCH /api/v1/products/{id}/stock` | Protected | `5` | NV Kho nhập/điều chỉnh `total_stock` |
| `POST /internal/v1/products/{id}/reserve` | Internal | Key | **[Bước 1]** Tạm giữ tồn kho khi tạo đơn (`reserved_stock += qty`) |
| `POST /internal/v1/products/{id}/commit` | Internal | Key | **[Bước 2 - Thành công]** Trừ kho vĩnh viễn (`total -= qty`, `reserved -= qty`) |
| `POST /internal/v1/products/{id}/release` | Internal | Key | **[Bước 2 / Chiều về]** Nhả tồn kho khi hủy đơn/thất bại (`reserved -= qty`) |

**Mẫu `POST /internal/v1/products/{id}/reserve` Request & Response:**
```json
// Request
{
  "order_id": "ord-998877",
  "quantity": 1
}

// Response (200 OK)
{
  "success": true,
  "message": "Tạm giữ tồn kho thành công",
  "data": {
    "product_id": "65f1a2b3c4d5e6f7a8b9c0d1",
    "name": "ThinkPad X1 Carbon Gen 12",
    "unit_price": 38500000,
    "available_stock_remaining": 4
  }
}
```
*(Nếu không đủ hàng, trả về `409 Conflict` với `error_code: "INSUFFICIENT_STOCK"`).*

---

### 3.3. Order Service (`:8003`) — Phụ trách: Tuấn
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `POST /api/v1/orders` | Protected | `7` | **[Bước 1]** Tạo đơn `PENDING_PAYMENT`, gọi Product giữ kho & lưu snapshot giá |
| `GET /api/v1/orders/my-orders` | Protected | `11` | Khách xem lịch sử đơn hàng của mình (lọc theo `X-User-Id`) |
| `POST /api/v1/orders/{id}/cancel` | Protected | `11` | **[Chiều về]** Khách hủy đơn chưa giao -> gọi Product `release` nhả kho |
| `PATCH /api/v1/orders/{id}/pack` | Protected | `13` | NV Điều phối xác nhận đóng gói đơn đã `PAID` -> chuyển sang `PACKING` |
| `GET /internal/v1/orders/{id}` | Internal | Key | **[Mới]** Trả về `order_id`, `user_id`, `status`, `total_amount`, `shipping_address` để Payment và Delivery xác thực |
| `PATCH /internal/v1/orders/{id}/payment-status` | Internal | Key | **[Bước 2 - Chiều về]** Payment báo `PAID` (-> gọi Product `commit`) hoặc `FAILED` (-> gọi `release`) |
| `PATCH /internal/v1/orders/{id}/delivery-status` | Internal | Key | **[Chiều về]** Delivery đồng bộ `SHIPPING`, `DELIVERED` hoặc `RETURNED` (-> gọi Product hoàn kho) |

**Mẫu `GET /internal/v1/orders/{id}` Response (`200 OK`):**
```json
{
  "success": true,
  "message": "Lấy thông tin đơn hàng nội bộ thành công",
  "data": {
    "order_id": "ord-998877",
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "status": "PENDING_PAYMENT",
    "total_amount": 38500000,
    "shipping_address": {
      "receiver_name": "Nguyễn Văn A",
      "phone": "0909123456",
      "address": "227 Nguyễn Văn Cừ, Quận 5, TP.HCM",
      "to_district_id": 1447,
      "to_ward_code": "20511"
    }
  }
}
```

**Mẫu `POST /api/v1/orders` Request & Response (`201 Created`):**
```json
// Request
{
  "items": [
    { "product_id": "65f1a2b3c4d5e6f7a8b9c0d1", "quantity": 1 }
  ],
  "shipping_address": {
    "receiver_name": "Nguyễn Văn A",
    "phone": "0909123456",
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
    "order_id": "ord-998877",
    "status": "PENDING_PAYMENT",
    "total_amount": 38500000,
    "items": [
      {
        "product_id": "65f1a2b3c4d5e6f7a8b9c0d1",
        "product_name_snapshot": "ThinkPad X1 Carbon Gen 12",
        "unit_price_snapshot": 38500000,
        "quantity": 1
      }
    ]
  }
}
```

---

### 3.4. Payment Service (`:8004`) — Phụ trách: Khang
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `POST /api/v1/payments/create` | Protected | `17` | **[Bước 1]** Gọi `GET /internal/v1/orders/{id}` kiểm tra đúng `user_id` & `PENDING_PAYMENT`, lấy `total_amount` gốc, tạo giao dịch `INITIATED` và sinh URL VNPay |
| `GET /api/v1/payments/vnpay-ipn` | Webhook | Checksum | **[Bước 2 - Chiều về]** VNPay gọi xác thực `vnp_SecureHash`, cập nhật `SUCCESS/FAILED` và gọi ngược về Order |
| `GET /api/v1/payments/transactions` | Protected | `19` | NV Điều phối / Đối soát xem lịch sử giao dịch |

**Mẫu `POST /api/v1/payments/create` Request & Response:**
```json
// Request (Tuyệt đối không nhận amount từ Client để chống sửa giá)
{
  "order_id": "ord-998877"
}

// Response (200 OK)
{
  "success": true,
  "message": "Khởi tạo liên kết thanh toán VNPay thành công",
  "data": {
    "transaction_id": "tx-112233",
    "amount": 38500000,
    "payment_url": "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?vnp_Amount=..."
  }
}
```

---

### 3.5. Delivery Service (`:8005`) — Phụ trách: Khang
| Method & Path | Loại | Prime | Chức năng |
| :--- | :---: | :---: | :--- |
| `POST /api/v1/deliveries/calculate-fee` | Protected | `23` | Gọi GHN API tính cước vận chuyển thực tế |
| `POST /api/v1/deliveries/shipments` | Protected | `29` | NV Điều phối tạo vận đơn GHN: gọi `GET /internal/v1/orders/{id}` kiểm tra `PAID`/`PACKING` & lấy địa chỉ nhận hàng -> gọi GHN -> gọi `PATCH` cập nhật Order sang `SHIPPING` |
| `GET /api/v1/deliveries/shipments/{order_id}` | Protected | `23` | Khách / NV tra cứu mã vận đơn & trạng thái giao hàng |
| `POST /api/v1/deliveries/ghn-webhook` | Webhook | Token | **[Chiều về]** GHN đẩy trạng thái hành trình -> gọi `PATCH` đồng bộ `SHIPPING` / `DELIVERED` / `RETURNED` về Order |

**Mẫu `POST /api/v1/deliveries/shipments` Request & Response:**
```json
// Request (Địa chỉ nhận hàng lấy chuẩn từ Order Service qua API nội bộ)
{
  "order_id": "ord-998877",
  "weight_gram": 2500
}

// Response (201 Created)
{
  "success": true,
  "message": "Tạo vận đơn GHN thành công",
  "data": {
    "shipment_id": "ship-445566",
    "order_id": "ord-998877",
    "tracking_code": "L3A89X",
    "shipping_fee": 35000,
    "status": "READY_TO_PICK"
  }
}
```