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

-- Seed Data: 11 Ma quyen 1000+ <-> So nguyen to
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

-- Seed Data: 4 Vai tro Primary Actors
INSERT INTO roles (id, name, permission_product, description) VALUES
    (1, 'Customer',        60214,  '2 * 7 * 11 * 17 * 23'),
    (2, 'Catalog_Manager', 30,     '2 * 3 * 5'),
    (3, 'Order_Staff',     329498, '2 * 13 * 19 * 23 * 29'),
    (4, 'IAM_Admin',       31,     '31 (Tách bạch hoàn toàn khỏi nghiệp vụ bán hàng)');

SELECT setval(pg_get_serial_sequence('roles', 'id'), (SELECT MAX(id) FROM roles));