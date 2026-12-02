# Ma trận Phân quyền Hệ thống (Mã nghiệp vụ 1000+ & Tích Số nguyên tố)

## 1. Nguyên tắc Thiết kế Phân quyền
- **Không dùng chuỗi (String-based):** Tránh kiểm tra cứng `role == "ADMIN"` gây vi phạm nguyên lý Mở/Đóng (Open-Closed Principle) khi mở rộng vai trò mới.
- **Không dùng cấu trúc chồng lớp (Stack/Hierarchy):** Quyền của các tác nhân được tách bạch theo đúng nghiệp vụ thực tế, không có vai trò "toàn năng" bao trùm toàn bộ hệ thống.
- **Cơ chế ánh xạ 2 tầng:**
  1. **Mã quyền (`1000+`):** Quy hoạch theo phân vùng từng Microservice (`1xxx`: Product, `2xxx`: Order, `3xxx`: Payment, `4xxx`: Delivery, `5xxx`: Auth/IAM) để dễ dàng chèn thêm quyền mới mà không phá vỡ mã cũ.
  2. **Số nguyên tố ($p_i$):** Mỗi mã quyền ánh xạ 1-1 với một số nguyên tố duy nhất. Quyền của người dùng được lưu bằng tích $P = \prod p_i$. API Gateway kiểm tra quyền tại thời điểm gọi API bằng phép chia lấy dư $O(1)$ kèm chốt chặn biên: `user_perm >= 1 and (user_perm % required_prime == 0)`.

## 2. Bảng Ánh xạ Mã quyền & Số nguyên tố

| Dải Service | Mã quyền (`1000+`) | Số nguyên tố ($p_i$) | Mô tả hành động nghiệp vụ |
| :--- | :---: | :---: | :--- |
| **Product (`1000`)** | `1001` | `2` | Xem danh sách, tìm kiếm và xem chi tiết cấu hình laptop |
| | `1002` | `3` | Thêm mới, cập nhật thông số kỹ thuật và giá bán laptop |
| | `1003` | `5` | Nhập kho, điều chỉnh số lượng tồn kho thực tế |
| **Order (`2000`)** | `2001` | `7` | Tạo đơn đặt mua laptop (kích hoạt giữ chỗ tồn kho) |
| | `2002` | `11` | Xem lịch sử đơn hàng cá nhân và gửi yêu cầu hủy đơn |
| | `2003` | `13` | Xem toàn bộ đơn hệ thống và xác nhận đóng gói đơn |
| **Payment (`3000`)** | `3001` | `17` | Khởi tạo giao dịch thanh toán VNPay cho đơn hàng |
| | `3002` | `19` | Tra cứu lịch sử giao dịch và đối soát thanh toán |
| **Delivery (`4000`)** | `4001` | `23` | Tính cước vận chuyển và theo dõi hành trình giao hàng |
| | `4002` | `29` | Tạo vận đơn GHN và xử lý trạng thái hoàn hàng |
| **Auth/IAM (`5000`)** | `5001` | `31` | Quản lý tài khoản nhân sự và cấu hình gán quyền/vai trò |

> **Quy tắc áp dụng Prime `2` (`1001`) cho `GET /api/v1/products` và `GET /api/v1/products/{id}` (`OPTIONAL_PRIME`):**
> - Nếu request **không có JWT** (Khách vãng lai chưa đăng nhập): API Gateway cho phép truy cập Public để xem danh mục laptop.
> - Nếu request **có đính kèm JWT**: API Gateway bắt buộc giải mã và kiểm tra `perm_product >= 1` và `perm_product % 2 == 0`. Cơ chế này đảm bảo **IAM_Admin** (`perm_product = 31`, không chia hết cho `2`) bị chặn `403 Forbidden`, giữ đúng nguyên tắc tách bạch vai trò quản trị tài khoản khỏi nghiệp vụ bán hàng.

## 3. Tích quyền Khởi tạo của 4 Primary Actors

| Vai trò (Role) | Tập mã quyền (`1000+`) | Công thức tích số nguyên tố | Giá trị $P_{\text{role}}$ |
| :--- | :--- | :--- | :---: |
| **Customer** (Khách mua hàng) | `1001, 2001, 2002, 3001, 4001` | $2 \times 7 \times 11 \times 17 \times 23$ | `60214` |
| **Catalog_Manager** (NV Kho & Sản phẩm) | `1001, 1002, 1003` | $2 \times 3 \times 5$ | `30` |
| **Order_Staff** (NV Điều phối Đơn hàng) | `1001, 2003, 3002, 4001, 4002` | $2 \times 13 \times 19 \times 23 \times 29$ | `329498` |
| **IAM_Admin** (Quản trị Phân quyền) | `5001` | $31$ | `31` |

## 4. Cấu trúc JWT Payload & Chuẩn Truyền Tải JSON
API Gateway giải mã JWT, ép kiểu sang số nguyên Python không giới hạn bit và kiểm tra tích số nguyên tố từ trường `perm_product`:

```json
{
  "sub": "550e8400-e29b-41d4-a716-446655440000",
  "email": "user@example.com",
  "role_id": 1,
  "perm_product": "60214",
  "exp": 1795780000
}
```

## 5. Khả năng Mở rộng & Phòng thủ Toán học

1. **Chống tràn số nguyên (Integer Overflow & Độ chính xác Frontend):**
   - Tầng lưu trữ (`auth_db` PostgreSQL) sử dụng kiểu `NUMERIC` (không giới hạn 64-bit) và tầng xử lý Backend (Python `int` độ chính xác tùy ý) bảo đảm không bị tràn số khi tích số nguyên tố tăng lớn.
   - Các API phản hồi JSON của `auth-service` tuần tự hóa trường `perm_product` dưới dạng **chuỗi (`string`)** để tránh mất độ chính xác trên Frontend JavaScript khi giá trị vượt quá ngưỡng `Number.MAX_SAFE_INTEGER` ($2^{53} - 1$).
   - Khi hệ thống mở rộng hàng trăm quyền trong tương lai, kiến trúc cho phép tách tích số nguyên tố theo từng dải dịch vụ (VD: `"perm_map": {"1000": "30", "2000": "77"}`) mà vẫn giữ nguyên phép kiểm tra chia hết $O(1)$ tại API Gateway.

2. **Chặn lỗ hổng biên toán học ($0 \bmod p = 0$):**
   - Về mặt toán học, số `0` chia hết cho mọi số nguyên tố. Do đó, API Gateway (`api-gateway/app/proxy.py`) bắt buộc kiểm tra `if user_perm < 1:` và từ chối ngay với mã `401 INVALID_TOKEN_PAYLOAD` trước khi chia lấy dư.
   - Các kiểm tra phân quyền phụ trợ tại dịch vụ con (như `get_shipment_by_order` ở `delivery-service`) cũng áp dụng cùng nguyên tắc `perm_val >= 1 and (perm_val % 29 == 0)`.

3. **Chống giả mạo Header từ bên ngoài (Header Spoofing Defense):**
   - API Gateway luôn loại bỏ toàn bộ các header `X-User-Id`, `X-User-Perm`, `X-User-Role`, `X-Internal-Key` do client gửi lên (`STRIP_REQUEST_HEADERS`) và chỉ tự điền lại sau khi xác thực chữ ký JWT thành công.