# VJU Library – hệ thống thư viện trực tuyến

Dự án full-stack gồm giao diện web, API Node.js/Express và MySQL 8. Không dùng `file:///`; chạy qua HTTP/HTTPS để đăng nhập và lưu dữ liệu dùng chung.

## Chức năng hiện có
- Đăng nhập chung một form bằng email hoặc mã đăng nhập; nút Tài khoản Demo (Admin, Sinh viên) bật/tắt bằng `DEMO_LOGIN`; mã sinh viên và mật khẩu được Admin cấp.
- Mật khẩu băm bằng bcrypt; JWT hết hạn sau 8 giờ; giới hạn thử đăng nhập.
- Admin: dashboard; thêm/sửa/xóa sách; mô tả, danh mục, ảnh bìa, số lượng, vị trí, link ebook; cấp tài khoản sinh viên; xem các lượt mượn, duyệt/từ chối, xác nhận trả; theo dõi quá hạn; tải chương trình đào tạo PDF/EPUB.
- Sinh viên: tìm kiếm sách; xem tình trạng; gửi yêu cầu mượn; theo dõi lịch sử và hạn trả; xem chương trình đào tạo; dịch vụ ebook/mượn trực tiếp.
- Cập nhật số bản sách trong transaction có khóa hàng để tránh cho mượn vượt số lượng.

## Chạy thử trên máy
Yêu cầu Docker Desktop hoặc Node.js 20+ và MySQL 8. Nếu dùng Docker:

1. Sao chép `.env.example` thành `.env`.
2. Đặt `JWT_SECRET` thành chuỗi ngẫu nhiên dài tối thiểu 32 ký tự; đặt `DB_PASSWORD`, `MYSQL_ROOT_PASSWORD`, `ADMIN_PASSWORD` mạnh và riêng biệt.
3. Chạy:

```bash
docker compose up -d --build
```

4. Tạo tài khoản quản trị:

```bash
docker compose exec web npm run create-admin
```

5. Mở `http://localhost:3000`. Đăng nhập bằng `ADMIN_CODE` và `ADMIN_PASSWORD` trong `.env`, hoặc bấm nút Demo khi `DEMO_LOGIN=true`.

Quên mật khẩu admin: đổi `ADMIN_PASSWORD` trong `.env`, chạy `docker compose up -d` rồi chạy lại lệnh ở bước 4.

Tạo tài khoản sinh viên trong mục **Sinh viên**. Gửi mã sinh viên và mật khẩu tạm thời cho sinh viên qua kênh riêng; khuyến nghị sinh viên đổi mật khẩu sau lần đăng nhập đầu (chức năng đổi mật khẩu chưa có trong bản đầu).

## Triển khai Internet
Cần một VPS/hosting hỗ trợ Docker, một tên miền (hoặc domain do nền tảng cấp), HTTPS và lưu trữ bền vững. Có thể dùng VPS Ubuntu:

1. Trỏ bản ghi DNS `A` của tên miền về IP VPS.
2. Cài Docker Engine + Docker Compose trên VPS.
3. Đưa toàn bộ thư mục dự án lên VPS; tạo `.env` production với mật khẩu mạnh, `BASE_URL=https://ten-mien-cua-ban`, `PORT=3000`, thông tin DB và JWT secret.
4. Mở firewall cho SSH và 80/443; không công khai cổng MySQL 3306.
5. Chạy `docker compose up -d --build`, sau đó `docker compose exec web npm run create-admin`.
6. Đặt reverse proxy Caddy/Nginx trước cổng 3000 và bật TLS/HTTPS. Ví dụ Caddyfile:

```
ten-mien-cua-ban {
  reverse_proxy 127.0.0.1:3000
}
```

7. Kiểm tra `https://ten-mien-cua-ban/api/health`, sao lưu volume `mysql_data` và thư mục `uploads` định kỳ.

Không đưa file `.env` lên Git hoặc chia sẻ mật khẩu admin. Dùng MySQL managed nếu nền tảng không hỗ trợ volume bền vững.

## Trước khi dùng chính thức tại trường
Đây là bản nền chạy được, cần cấu hình môi trường và kiểm thử nghiệp vụ thực tế trước khi mở cho toàn trường. Các mục nên hoàn thiện tiếp: đổi/quên mật khẩu; nhập danh sách sinh viên hàng loạt; import/export Excel; quy định số ngày mượn và số sách tối đa theo trường; phân quyền nhân sự thư viện; log thao tác; gửi email nhắc hạn; upload ảnh bìa/ebook trực tiếp; kiểm soát bản quyền ebook; sao lưu/khôi phục và kiểm thử bảo mật.

## API health
`GET /api/health` kiểm tra kết nối MySQL.
