import time
import json
import os
from playwright.sync_api import sync_playwright

# --- CẤU HÌNH ---
STATE_FILE = "crawl_state.json"

def save_state(url, downloaded_count):
    """Lưu tạng thái để resume nếu crash"""
    state = {
        "last_url": url,
        "downloaded_count": downloaded_count
    }
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)

def load_state():
    """Load trạng thái cũ"""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return None
    return None

def run_crawl(start_url, max_chapters, output_file, progress_callback=None, selectors=None):
    """
    Hàm cào truyện Robustness (Không chết giữa chừng).
    Args:
        selectors: Dict chứa các key: 'content', 'title', 'next_btn'
    """
    
    # Default selectors if not provided
    if not selectors:
        selectors = {
            "content": "#vungdoc > div.truyen",
            "title": "#vungdoc > div:nth-child(1) > div.chapter-title > h2",
            "next_btn": "#vungdoc > div.chapter_wrap.control-last > div > a.next"
        }

    # Hàm log nội bộ
    def log(msg, type="info"):
        print(f"[{type.upper()}] {msg}")
        if progress_callback:
            progress_callback(msg, type)

    failed_chapters = []
    current_url = start_url
    count = 0
    
    # Đảm bảo thư mục tồn tại
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    log(f"🚀 Bắt đầu cào {max_chapters} chương từ: {start_url}")

    with sync_playwright() as p:
        # Launch browser
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        
        # Mở file mode append
        with open(output_file, "a", encoding="utf-8") as f:
            
            while current_url and count < max_chapters:
                try:
                    log(f"dang xu ly: {current_url}")
                    
                    # 1. Truy cập trang (Timeout 45s)
                    try:
                        page.goto(current_url, timeout=45000)
                        # Wait for content selector
                        page.wait_for_selector("body", timeout=10000) 
                    except Exception as e:
                        log(f"Lỗi load trang: {e}", type="error")
                        failed_chapters.append(current_url)
                        f.write(f"\n\n# Chương Lỗi Load\n\n")
                        f.write(f"[Link Gốc]({current_url})\n\n")
                        f.write(f"> Lỗi: Không tải được trang web\n")
                        f.write("\n\n---\n")
                        pass 

                    # 2. Lấy nội dung (Try-Except chặt)
                    title = "Unknown Title"
                    content = ""
                    error_content = False

                    try:
                        # Lấy Title
                        try:
                            title_elem = page.query_selector(selectors["title"])
                            if title_elem:
                                title = title_elem.inner_text()
                            else:
                                title = "Không tìm thấy tiêu đề (Check Selector Title)"
                        except:
                            title = "Lỗi lấy tiêu đề"

                        # Lấy Content
                        content_elem = page.query_selector(selectors["content"])
                        if content_elem:
                            content = content_elem.inner_text()
                        else:
                            # Thử fallback một chút hoặc raise lỗi
                            raise Exception(f"Không tìm thấy selector nội dung: {selectors['content']}")

                    except Exception as e:
                        log(f"Lỗi lấy nội dung: {e}", type="error")
                        error_content = True
                        failed_chapters.append(current_url)
                        
                        f.write(f"\n\n# Chương {count+1} (LỖI CONTENT)\n\n")
                        f.write(f"[Link Gốc]({current_url})\n\n")
                        f.write(f"> Lỗi: Không lấy được nội dung - Cần check tay\n")
                        f.write("\n\n---\n")

                    # 3. Ghi file nếu thành công
                    if not error_content:
                        # Format Markdown:
                        # # Title
                        # [Link](url)
                        # Content
                        # ---
                        f.write(f"\n\n# {title}\n\n")
                        f.write(f"[Link Gốc]({current_url})\n\n")
                        f.write(content)
                        f.write("\n\n---\n") # Separator page break safe
                        count += 1
                        
                        # Lưu state
                        save_state(current_url, count)
                    
                    # 4. Tìm nút Next (Critical - Circuit Breaker)
                    next_url = None
                    try:
                        next_btn = page.query_selector(selectors["next_btn"])
                        if next_btn:
                            href = next_btn.get_attribute("href")
                            if href:
                                if not href.startswith("http"):
                                    # Logic ghép link này có thể sai nếu site khác base url không phải metruyenchu
                                    # Tạm thời cứ để đơn giản, fix sau nếu cần
                                    base_url = "/".join(start_url.split("/")[:3]) # Lấy domain gốc
                                    if href.startswith("/"):
                                        next_url = base_url + href
                                    else:
                                        # Relative path phức tạp hơn, tạm fallback
                                        next_url = base_url + "/" + href 
                                else:
                                    next_url = href
                    except Exception as e:
                         log(f"Lỗi tìm nút Next: {e}", type="error")
                    
                    if next_url:
                        current_url = next_url
                        time.sleep(1) # Nghỉ 1s
                    else:
                        log("⚠️ Không thấy nút Next hoặc đã hết truyện. Dừng lại.", type="warning")
                        break

                except Exception as e_outer:
                     log(f"🔥 Lỗi nghiêm trọng (Crash Loop): {e_outer}", type="error")
                     failed_chapters.append(current_url)
                     break
        
        browser.close()

    log(f"✅ Hoàn tất! Cào được {count}/{max_chapters} chương.")
    if failed_chapters:
        log(f"❌ Có {len(failed_chapters)} chương bị lỗi. Check log.", type="error")

    return {
        "count": count,
        "failed_chapters": failed_chapters,
        "last_url": current_url
    }

if __name__ == "__main__":
    # Test chạy độc lập
    run_crawl(
        "https://metruyenchu.com.vn/toi-cuong-phan-sao-lo-he-thong/chuong-1-eKyoOFqHZS9g",
        2,
        "input/test_robust.txt"
    )
