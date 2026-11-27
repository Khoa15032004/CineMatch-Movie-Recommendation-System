# CineMatch — V6.0 Modern Dark

Hệ thống khám phá và gợi ý phim sử dụng Django, SQLite và TMDB API. Phát triển từ dự án https://github.com/inboxpraveen/movie-recommendation-system (giữ LICENSE gốc). Không cung cấp phát phim trực tuyến.

## Chạy trên Windows
Python 3.12, PowerShell tại thư mục chứa manage.py:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:TMDB_ACCESS_TOKEN="eyJhbGciOiJIUzI1NiJ9.eyJhdWQiOiJjNTQ0NmQzM2RlN2QxMzk0YzQ4YTk3NGNkZmJmZGYwMSIsIm5iZiI6MTc5NDYzOTY1OC44OTMsInN1YiI6IjZhZjgwNzJhYzBiMTk2NjU3NjMyODVmYSIsInNjb3BlcyI6WyJhcGlfcmVhZCJdLCJ2ZXJzaW9uIjoxfQ.opZHn3XnfBMOZDw96wCxg1uX-t5RIn701UXPHG3l4aE"
python manage.py migrate
python manage.py runserver
```

Nếu chuyển từ V5.9.2, tắt server, sao lưu db.sqlite3 rồi sao chép bản sao database vào thư mục mới trước khi chạy migrate. Có thể dùng Python của môi trường ảo cũ bằng đường dẫn tuyệt đối, không cần cài lại. Không chia sẻ database/token. Không cần migration mới cho V6.0.

Trang chủ / chuyển đến /movies/. Đăng nhập /accounts/login/, đăng ký /accounts/signup/, For You /for-you/, quản trị /admin/dashboard/, thực nghiệm /evaluation/ (staff). Dữ liệu thực nghiệm mở rộng đã lưu tại evaluation_results; không chạy lại khi mở Dashboard.

## Kiểm thử
`python manage.py verify_system --quick` (81 test), `python manage.py verify_system --full` (90 test dự kiến, cần token và mạng cho 2 live test). Ba module lịch sử tests_v52, tests_evaluation, tests_recommendation chưa rà soát, không nằm trong bộ verify. Bộ test offline model cũ đã được thay bằng tests_v60. Không tuyên bố đã kiểm toán bảo mật đầy đủ.

## Thuật toán
Giữ nguyên Multi-Interest CB, Advanced CF, Adaptive Hybrid, MMR, Cold Start, giải thích, cache và bộ lọc tuổi/chất lượng V5.9.2. Thực nghiệm là dữ liệu mô phỏng, không chứng minh ưu thế trên người dùng thật. Dashboard hiển thị trung bình và CI 95% theo seed.

## Phạm vi phát hành
Loại bỏ model offline, trang tìm kiếm cũ, endpoint autocomplete/model-status cũ và lưu yêu thích theo tên. Dữ liệu yêu thích cũ vẫn đọc/xóa được. Giữ nguyên schema và ràng buộc tên phim (hạn chế phim trùng tên chưa sửa). Giữ module đánh giá lịch sử để tương thích, Dashboard không gọi module đó. Không chứa database, token, venv, cache hoặc snapshot tương tác thật. Giao diện CineMatch là tên tạm chọn, có thể đổi. Chưa kiểm tra trực quan bằng trình duyệt Windows. Production cần cấu hình bảo mật và `collectstatic`.

This product uses the TMDB API but is not endorsed or certified by TMDB.
