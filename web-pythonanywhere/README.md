# Website thư viện (bản chạy trên tranngoc.pythonanywhere.com)

Flask + SQLite, làm theo `SRS_Website_Thu_vien_v2` (UC-01 đến UC-17).

- Chạy thử: `pip install -r requirements.txt`, `ADMIN_PASSWORD=... python app.py`, mở http://localhost:8000
- Tài khoản thủ thư: `ADMIN_EMAIL` (mặc định `admin@thuvien.vn`) và `ADMIN_PASSWORD`, tạo ở lần chạy đầu.
- Nút "Tài khoản Demo" cho mọi người vào quyền Admin; đặt biến môi trường `DEMO_LOGIN=0` để tắt khi dùng thật.
- Dữ liệu nằm ở `data/thuvien_v2.db`. Lần chạy đầu tự chép tài khoản, sách, phiếu từ `data/thuvien.db` của bản cũ nếu có.
