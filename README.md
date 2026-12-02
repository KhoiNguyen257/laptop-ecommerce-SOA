# Hệ thống Thương mại Điện tử Bán Laptop Trực tuyến (Laptop E-Commerce SOA)

Đồ án cuối kỳ môn **Kiến trúc hướng dịch vụ (Service-Oriented Architecture)** — thiết kế và triển khai hệ thống bán laptop trực tuyến theo kiến trúc **Microservices** bằng **Python (FastAPI)**, đóng gói trọn bộ **14 containers** trên **Docker Compose**, tích hợp dịch vụ bên thứ ba (**VNPay Sandbox** & **GHN API**) và giám sát thời gian thực với **Prometheus & Grafana**.

---

## 1. Bốn Nghiệp vụ Cốt lõi & Quy trình 2 Bước – 2 Chiều

Hệ thống tập trung giải quyết bài toán giao dịch phân tán thực tế (vượt khỏi ứng dụng CRUD đơn thuần):

1. **Quản lý Danh mục & Tồn kho Giữ chỗ (`product-service`):** Lưu trữ thông số cấu hình laptop linh hoạt trên MongoDB; hỗ trợ Batch Reserve giữ chỗ 2 lớp (`total_stock`, `reserved_stock`), sắp xếp `product_id` tăng dần chống Livelock và quản lý trạng thái trung gian (`COMMITTING`, `RELEASING`, `RESTOCKING`) chống trừ/cộng kho trùng lặp.
2. **Quản lý Đơn hàng & Đóng băng Giá (`order-service`):** Khóa cứng thông số cấu hình và đơn giá (`*_snapshot`) tại thời điểm đặt hàng; áp dụng chính sách **Freeship** cho khách (`shipping_fee = 0`), chỉ cho phép hủy đơn khi ở trạng thái `PENDING_PAYMENT`, áp dụng khóa dòng `SELECT ... FOR UPDATE` và tự động **Saga Rollback** nhả kho khi xảy ra lỗi cơ sở dữ liệu.
3. **Thanh toán Ủy thác 2 chiều (`payment-service`):** Tích hợp **VNPay Sandbox** qua **Adapter Pattern (`sandbox | mock`)**; tự truy vấn `total_amount` gốc từ `order-service` chống sửa giá từ client; tách bạch `vnpay-return` (hiển thị) với `vnpay-ipn` (đối soát chữ ký HMAC-SHA512, kiểm tra `vnp_Amount == amount * 100`, khóa dòng `FOR UPDATE` và Idempotency).
4. **Điều phối Giao vận & Hoàn hàng (`delivery-service`):** Tích hợp **GHN API** qua **Adapter Pattern** để tính cước đối soát vận hành, tạo vận đơn cho đơn `PAID`/`PACKING` và tiếp nhận **Webhook** xác thực bằng `hmac.compare_digest` (xử lý `delivering`, `delivered`, và `returned` tự động kích hoạt `/restock` hoàn kho không cộng lặp).

**Điểm nhấn Phân quyền & Bảo mật:** Không dùng chuỗi hay phân cấp chồng lớp; ánh xạ mã quyền theo phân vùng dịch vụ (`1000+`) sang **tích các số nguyên tố**, kiểm tra quyền $O(1)$ tại **API Gateway** kèm chốt chặn biên `perm_product >= 1`, chặn tuyệt đối `/internal/*` và lọc bỏ toàn bộ header giả mạo (`STRIP_REQUEST_HEADERS`).

---

## 2. Kiến trúc Tổng thể & Danh mục 14 Containers

![System Architecture](docs/diagrams/system_architecture.png)

| Nhóm | Container | Công nghệ | Cổng Local | Ghi chú truy cập |
| :--- | :--- | :--- | :---: | :--- |
| **Giao diện & Cổng** | `laptop_frontend` | Nginx + HTML/Tailwind/JS | `3000` | Web Demo: `http://localhost:3000` |
| | `laptop_api_gateway` | FastAPI + httpx | `8000` | Cổng vào duy nhất, chặn `/internal/*` |
| **5 Microservices** | `laptop_auth_service` | FastAPI | `8001` | Swagger: `http://localhost:8001/docs` |
| | `laptop_product_service` | FastAPI | `8002` | Swagger: `http://localhost:8002/docs` |
| | `laptop_order_service` | FastAPI | `8003` | Swagger: `http://localhost:8003/docs` |
| | `laptop_payment_service` | FastAPI | `8004` | Swagger: `http://localhost:8004/docs` |
| | `laptop_delivery_service` | FastAPI | `8005` | Swagger: `http://localhost:8005/docs` |
| **5 Databases Độc lập** | `laptop_auth_db` | PostgreSQL 16 | `5431` | User, Role, ánh xạ mã `1000+` $\leftrightarrow$ Số nguyên tố |
| | `laptop_payment_db` | PostgreSQL 16 | `5433` | Giao dịch thanh toán & raw IPN payload |
| | `laptop_delivery_db` | PostgreSQL 16 | `5434` | Vận đơn, cước đối soát & webhook logs |
| | `laptop_order_db` | PostgreSQL 16 | `5435` | Đơn hàng & snapshot sản phẩm |
| | `laptop_product_db` | MongoDB 7 | `27017` | Danh mục laptop & `stock_reservations` |
| **Giám sát** | `laptop_prometheus` | Prometheus | `9090` | Targets: `http://localhost:9090/targets` |
| | `laptop_grafana` | Grafana | `3001` | Dashboard: `http://localhost:3001` (`admin`/`admin`) |

---

## 3. Cấu trúc Thư mục Monorepo

```text
laptop-ecommerce-SOA/
├── api-gateway/                 # Reverse proxy, xác thực JWT, phép chia số nguyên tố & chặn /internal/*
├── services/
│   ├── auth-service/            # Quản lý User, Role, phân quyền tích số nguyên tố (PostgreSQL)
│   ├── product-service/         # Quản lý Laptop, dữ liệu mồi (seed.py) & Batch Reserve (MongoDB)
│   ├── order-service/           # Quản lý Đơn hàng, Snapshot giá & Saga Rollback (PostgreSQL)
│   ├── payment-service/         # Adapter VNPay (sandbox|mock) & đối soát IPN Callback (PostgreSQL)
│   └── delivery-service/        # Adapter GHN (sandbox|mock) & đồng bộ Webhook vận đơn (PostgreSQL)
├── frontend/                    # Web Demo mỏng (Nginx + HTML/Tailwind/Vanilla JS)
├── monitoring/                  # Cấu hình scrape Prometheus & Provisioning Dashboard Grafana
├── scripts/db-init/             # Script khởi tạo schema & dữ liệu mồi cho các cơ sở dữ liệu
├── docs/
│   ├── diagrams/                # Trọn bộ 6 cặp sơ đồ Kiến trúc, Use Case, Activity & Sequence (.puml/.png)
│   ├── postman/                 # Bộ Postman Collection & Environment cho 4 luồng E2E
│   ├── PERMISSION_MATRIX.md     # Ma trận phân quyền mã 1000+, số nguyên tố & phòng thủ toán học
│   ├── API_CONTRACTS.md         # Hợp đồng REST API Public, Protected, Internal & Webhook
│   └── DATABASE_SCHEMAS.md      # Thiết kế 5 cơ sở dữ liệu độc lập (không khóa ngoại chéo)
├── docker-compose.yml           # Triển khai toàn bộ 14 containers trên mạng soa_network
├── docker-compose.db.yml        # Chạy riêng 5 cơ sở dữ liệu phục vụ phát triển cục bộ
├── .env.example                 # Mẫu biến môi trường dùng chung
└── README.md
```

---

## 4. Hướng dẫn Cài đặt & Khởi chạy (Quickstart)

Yêu cầu máy đã cài sẵn **Docker Desktop** và **Git**.

```bash
# 1. Tải mã nguồn về máy
git clone [https://github.com/KhoiNguyen257/laptop-ecommerce-SOA.git](https://github.com/KhoiNguyen257/laptop-ecommerce-SOA.git)
cd laptop-ecommerce-SOA

# 2. Tạo tệp biến môi trường từ mẫu (Bắt buộc trước khi chạy Docker)
cp .env.example .env

# 3. Build và khởi chạy toàn bộ 14 containers
docker compose up --build -d

# 4. Kiểm tra trạng thái 14 containers (5 DB đạt Healthy, 9 app/monitoring Up)
docker compose ps
```

Sau khi khởi chạy thành công, truy cập trực tiếp tại:
- **Trang Web Demo bán Laptop:** `http://localhost:3000`
- **Prometheus Targets (xác nhận `6/6 UP`):** `http://localhost:9090/targets`
- **Grafana Monitoring:** `http://localhost:3001` (đăng nhập mặc định `admin` / `admin` $\rightarrow$ mở dashboard **Laptop SOA - Microservices Overview**)

---

## 5. Tài khoản Demo & Khởi tạo 4 Primary Actors

Khi khởi chạy Docker Compose, `01_auth_init.sql` tự động nạp 11 mã quyền (`1001`–`5001`) cùng 4 vai trò gốc, đồng thời `auth-service` (`app/seed.py`) tự động khởi tạo sẵn tài khoản **IAM_Admin** mặc định:

1. **Tài khoản `IAM_Admin` có sẵn ngay khi khởi động:** Dùng để đăng nhập Cổng IAM trên Web (`http://localhost:3000`) hoặc gọi `POST /api/v1/auth/users` tạo nhanh 2 tài khoản nhân viên nội bộ (`Catalog_Manager` và `Order_Staff`).
2. **Tài khoản `Customer`:** Đăng ký trực tiếp trên Web hoặc qua `POST /api/v1/auth/register` (mặc định nhận vai trò `Customer` với `perm_product = 60214`).

| Vai trò (Primary Actor) | Email Demo | Mật khẩu | Tích quyền (`perm_product`) | Phạm vi thao tác chính |
| :--- | :--- | :--- | :---: | :--- |
| **IAM_Admin** *(Tự động seed)* | *(điền email từ `.env.example`)* | *(điền pass từ `.env.example`)* | `31` | Quản lý tài khoản nhân sự & cấp/thu hồi quyền (bị chặn `403` ở kho & đơn) |
| **Catalog_Manager** *(Tạo từ IAM)* | `manager@laptopsoa.vn` | `Manager123@` | `30` | Xem, thêm mới, cập nhật thông số laptop và nhập tồn kho |
| **Order_Staff** *(Tạo từ IAM)* | `staff@laptopsoa.vn` | `Staff123@` | `329498` | Xem toàn bộ đơn hàng, đóng gói, đối soát giao dịch, tạo/xem vận đơn GHN |
| **Customer** *(Tự đăng ký)* | `customer@laptopsoa.vn` | `Customer123@` | `60214` | Xem sản phẩm, đặt/hủy đơn, thanh toán VNPay, theo dõi vận đơn cá nhân |
---

## 6. Kiểm thử Tự động (`pytest`) & Tài liệu Kỹ thuật

### Chạy kiểm thử đơn vị & tích hợp (`pytest`)
Mỗi dịch vụ có bộ kiểm thử độc lập trong thư mục `tests/`. Cài đặt phụ thuộc kiểm thử (`pytest`, `pytest-asyncio`, `prometheus-fastapi-instrumentator`) trong `.venv` và chạy từng dịch vụ:

```bash
(cd api-gateway && pytest -v)
(cd services/auth-service && pytest -v)
(cd services/product-service && pytest -v)
(cd services/order-service && pytest -v)
(cd services/payment-service && pytest -v)
(cd services/delivery-service && pytest -v)
```

### Danh mục Tài liệu Thiết kế & Kiểm thử
- [Ma trận Phân quyền Số nguyên tố](docs/PERMISSION_MATRIX.md)
- [Hợp đồng API (API Contracts v1)](docs/API_CONTRACTS.md)
- [Thiết kế 5 Cơ sở dữ liệu Độc lập](docs/DATABASE_SCHEMAS.md)
- [Bộ Postman Collection & Environment (4 luồng E2E)](docs/postman/)
- [Thư mục Sơ đồ Hệ thống & UML](docs/diagrams/)

---

## 7. Phân công Thành viên Nhóm

| Thành viên | Vai trò & Phạm vi phụ trách chính |
| :--- | :--- |
| **Nguyên (Alex)** | Trưởng nhóm, Kiến trúc tổng thể, `API Gateway`, `Auth / IAM Service` (Phân quyền số nguyên tố), Docker Compose & Tài liệu Kiến trúc SAD (Phần 1) |
| **Tuấn** | Phân tích Use Case/Activity, `Product & Inventory Service` (MongoDB, Batch Reserve), `Order Service` (Snapshot, Saga Rollback), Postman Collection & Tài liệu SAD (Phần 2) |
| **Khang** | `Payment Service` (VNPay Adapter/IPN), `Delivery Service` (GHN Adapter/Webhook), Web Frontend, Monitoring (Prometheus/Grafana), Video Demo & Slide bảo vệ |