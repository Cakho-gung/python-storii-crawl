# Hướng Dẫn Chạy Ứng Dụng (Run Guide)

## 1. Yêu Cầu Hệ Thống
- Đã cài đặt [Python](https://www.python.org/downloads/) (khuyến nghị 3.10 trở lên).
- Có API Key của Google Gemini (lấy tại [Google AI Studio](https://aistudio.google.com/)).

## 2. Cài Đặt (Lần đầu tiên)
Mở terminal tại thư mục dự án và chạy dòng lệnh sau để cài các thư viện cần thiết:

```bash
pip install -r requirements.txt
playwright install
```

## 3. Cách Chạy Ứng Dụng
Có 2 cách để chạy app:

### Cách 1: Chạy file `.bat` (Dễ nhất - Windows)
- Bấm đúp vào file `run_app.bat` trong thư mục.

### Cách 2: Chạy bằng dòng lệnh
Mở terminal tại thư mục dự án và gõ:

```bash
python -m streamlit run app.py
```

## 4. Hướng Dẫn Sử Dụng Nhanh
1.  **Tab "Crawl"**: Dán link truyện (TruyenFull, Metruyenchu...) để tải chương về.
2.  **Tab "Dịch (Translate)"**:
    -   Nhập **Gemini API Key**.
    -   Chọn file `.txt` nguồn (đã crawl hoặc có sẵn).
    -   **Lưu ý định dạng file input**: Các chương phải được tách bằng `## Tiêu Đề Chương`.
    -   Bấm "Bắt đầu Dịch".

## 5. Xử Lý Lỗi Thường Gặp
- **Lỗi `ModuleNotFoundError`**: Chạy lại bước cài đặt `pip install`.
- **Lỗi `NoSessionContext`**: Thường do Streamlit bị ngắt kết nối khi chạy đa luồng, hãy refresh lại trang (F5).
