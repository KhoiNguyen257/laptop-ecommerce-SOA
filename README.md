# Hệ thống Thương mại Điện tử Bán Laptop Trực tuyến (SOA - Microservices)

Đồ án môn học **Kiến trúc hướng dịch vụ (Service-Oriented Architecture)** xây dựng hệ thống thương mại điện tử bán laptop theo kiến trúc Microservices độc lập bằng **Python (FastAPI)**, triển khai bằng **Docker Compose** và tích hợp dịch vụ bên thứ ba (**VNPay Sandbox** & **GHN API**).

---

## 1. Phạm vi 4 Nghiệp vụ Cốt lõi & Quy trình 2 Bước – 2 Chiều

1. **Quản lý Danh mục & Tồn kho giữ chỗ (`Product Service`):** Lưu cấu hình laptop linh hoạt trên MongoDB; hỗ trợ cơ chế giữ chỗ 2 lớp (`total_stock`, `reserved_stock`) theo batch và chống trùng lặp (idempotency).
2. **Quản lý Đơn hàng & Đóng băng Giá (`Order Service`):** Khóa cứng thông số cấu hình và đơn giá (`*_snapshot`) tại thời điểm đặt hàng; áp dụng chính sách **Freeship** cho khách mua laptop và chỉ cho phép hủy đơn khi ở trạng thái `PENDING_PAYMENT`.
3. **Thanh toán Ủy thác & Đối soát Chữ ký (`Payment Service`):** Ủy thác thanh toán sang **VNPay Sandbox** qua lớp Adapter; chống sửa giá bằng cách tự truy vấn `total_amount` gốc từ `Order Service`; xác thực chữ ký HMAC-SHA512 và chốt đơn qua **IPN Callback** (Server-to-Server).
4. **Điều phối Giao vận & Hoàn hàng (`Delivery Service`):** Tích hợp **GHN API** tính cước thực tế (phục vụ đối soát chi phí vận hành), tạo vận đơn cho đơn đã `PAID`/`PACKING` và nhận **Webhook** đồng bộ ngược trạng thái (`SHIPPING`, `DELIVERED`, `RETURNED` kèm hoàn kho `/restock`).

**Điểm nhấn Phân quyền:** Không sử dụng chuỗi hay phân cấp chồng lớp; áp dụng ánh xạ mã quyền theo phân vùng dịch vụ (`1000+`) sang **tích các số nguyên tố**, kiểm tra quyền $O(1)$ tại **API Gateway** bằng phép chia lấy dư.

---

## 2. Sơ đồ Kiến trúc Hệ thống

![System Architecture](docs/diagrams/system_architecture.png)

---

## 3. Cấu trúc Thư mục Monorepo

```text
laptop-ecommerce-SOA/
├── api-gateway/                 # Định tuyến /api/v1/*, xác thực JWT & phép chia hết số nguyên tố
├── services/
│   ├── auth-service/            # Quản lý User, Role, ánh xạ mã quyền 1000+ <-> Số nguyên tố (PostgreSQL)
│   ├── product-service/         # Quản lý Laptop & Tồn kho 2 bước (MongoDB)
│   ├── order-service/           # Quản lý Đơn hàng & Snapshot giá (PostgreSQL)
│   ├── payment-service/         # Adapter VNPay Sandbox & xử lý IPN Callback (PostgreSQL)
│   └── delivery-service/        # Adapter GHN API & đồng bộ Webhook vận đơn (PostgreSQL)
├── docs/
│   ├── diagrams/                # Toàn bộ sơ đồ UML (.puml & .png)
│   ├── PERMISSION_MATRIX.md     # Ma trận phân quyền mã 1000+ & Tích số nguyên tố
│   ├── API_CONTRACTS.md         # Hợp đồng REST API Public, Protected, Internal & Webhook
│   └── DATABASE_SCHEMAS.md      # Thiết kế 5 cơ sở dữ liệu độc lập
├── .env.example                 # Mẫu biến môi trường dùng chung
└── README.md
```

---

## 4. Phân công Thành viên

| Thành viên | Vai trò & Phạm vi phụ trách |
| :--- | :--- |
| **Alex (Nguyên)** | Kiến trúc hệ thống, `API Gateway`, `Auth / IAM Service`, Phân quyền số nguyên tố & Docker Compose |
| **Tuấn** | Phân tích Use Case/Activity, `Product & Inventory Service` (MongoDB) & `Order Service` (PostgreSQL) |
| **Khang** | Tích hợp `Payment Service` (VNPay Sandbox), `Delivery Service` (GHN API) & thiết kế Auth/Payment/Delivery DB |

---

## 5. Tài liệu Thiết kế (Tuần 1 - Design Freeze)
- [Ma trận Phân quyền Số nguyên tố](docs/PERMISSION_MATRIX.md)
- [Hợp đồng API (API Contracts v1)](docs/API_CONTRACTS.md)
- [Thiết kế 5 Cơ sở dữ liệu Độc lập](docs/DATABASE_SCHEMAS.md)
- [Thư mục Sơ đồ Hệ thống & UML](docs/diagrams/)

---

## 6. Hướng dẫn Khởi chạy (Cập nhật từ Tuần 2–3)
```bash
cp .env.example .env
# Điền các thông số cấu hình VNPay Sandbox & GHN API vào file .env
docker-compose up --build
```