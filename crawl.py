import time
from playwright.sync_api import sync_playwright

# --- CẤU HÌNH ---
# Dán link chương bắt đầu vào đây
START_URL = "https://metruyenchu.com.vn/toi-cuong-phan-sao-lo-he-thong/chuong-1-eKyoOFqHZS9g"

# Tên file lưu (Để mode 'a' - append để nó viết nối tiếp vào, không bị mất cái cũ)
# Tên file lưu (Để mode 'a' - append để nó viết nối tiếp vào, không bị mất cái cũ)
OUTPUT_FILE = "input/ToiCuongPhanSaoLo_123.md" 

# --- CẤU HÌNH SỐ LƯỢNG ---
MAX_CHAPTERS = 3  # Muốn chạy bao nhiêu chương 1 lần thì sửa số này

# Selector (Check lại nếu web thay đổi)
CONTENT_SELECTOR = "#vungdoc > div.truyen"
TITLE_SELECTOR = "#vungdoc > div:nth-child(1) > div.chapter-title > h2" # <--- Thêm cái này (Thường tên chương nằm trong thẻ h2)
NEXT_BTN_SELECTOR = "#vungdoc > div.chapter_wrap.control-last > div > a.next" 

def crawl_truyen():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False) 
        page = browser.new_page()
        
        current_url = START_URL
        count = 0 # Đếm số chương đã cào trong lần chạy này
        
        # Mở file với mode 'a' (append) để viết tiếp vào đuôi file cũ
        with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
            print(f"--- Bắt đầu cào {MAX_CHAPTERS} chương ---")
            
            while current_url and count < MAX_CHAPTERS:
                try:
                    print(f"Đang xử lý: {current_url}")
                    
                    page.goto(current_url, timeout=60000)
                    # Chờ nội dung hiện ra
                    try:
                        page.wait_for_selector(CONTENT_SELECTOR, timeout=5000)
                    except:
                        print("Lỗi: Không tìm thấy nội dung (hoặc mạng lag).")
                        break

                    # Lấy nội dung
                    content = page.inner_text(CONTENT_SELECTOR)
                    
                    # Lấy tiêu đề
                    try:
                        title = page.inner_text(TITLE_SELECTOR)
                    except:
                        title = "Không tìm thấy tiêu đề"

                    # Ghi vào file
                    # Tự động lấy số chương từ URL hoặc đếm tạm
                    f.write(f"\n\n# {title}\n\n")
                    f.write(f"[Link Gốc]({current_url})\n\n")
                    f.write(content)
                    f.write("\n\n---\n")
                    
                    count += 1
                    
                    # Tìm link chương sau
                    next_btn = page.query_selector(NEXT_BTN_SELECTOR)
                    
                    if next_btn:
                        next_link = next_btn.get_attribute("href")
                        if next_link and not next_link.startswith("http"):
                            current_url = "https://metruyenchu.com.vn" + next_link
                        else:
                            current_url = next_link
                        
                        # Nghỉ tí cho đỡ bị chặn
                        time.sleep(1) 
                    else:
                        print("Đã hết truyện hoặc không thấy nút Next.")
                        current_url = None # Để thoát vòng lặp
                        break
                        
                except Exception as e:
                    print(f"Có biến ở link {current_url}: {e}")
                    break

        browser.close()
        
        print("\n" + "="*40)
        print(f"Đã hoàn thành đợt chạy này! (Đã cào {count} chương)")
        if current_url:
            print("LINK ĐỂ CHẠY LẦN SAU (Copy dòng dưới thay vào START_URL):")
            print(current_url)
        else:
            print("Đã hết truyện rồi ông giáo ạ!")
        print("="*40 + "\n")

if __name__ == "__main__":
    crawl_truyen()