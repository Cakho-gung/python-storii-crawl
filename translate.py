from google import genai
from google.genai import types
import time
import re
import os

# --- CẤU HÌNH ---
API_KEY = "AIzaSyA0JlI9zm4j0SWHAZPk9lzf_ddmvJd2c84"  # <--- Nhớ dán lại Key nha
INPUT_FILE = "input/ToiCuongPhanSaoLo_123.txt"
OUTPUT_FILE = "output/ToiCuong_123_BanBua.txt"

# Khởi tạo Client (Code chuẩn mới 2026)
client = genai.Client(api_key=API_KEY)

SYSTEM_PROMPT = """
Bạn là một biên tập viên truyện tiên hiệp siêu hài hước, lầy lội và bắt trend Gen Z.
Nhiệm vụ: Viết lại (edit) văn bản để **CHUYÊN DÙNG CHO ỨNG DỤNG ĐỌC TRUYỆN (Text-to-Speech)**.

YÊU CẦU BẮT BUỘC:
1. **Văn phong:**
   1. "Khử" từ Hán Việt sượng trân (vô sỉ -> mặt dày, trang bức -> làm màu...).
   2. Dùng từ ngữ "bựa", tiếng lóng Internet, hài hước.
   3. Giữ nguyên cốt truyện, chỉ thay đổi vỏ bọc ngôn từ.
   4. Chỉ trả về nội dung truyện đã edit, không giải thích.
   5. Tiêu đề chương phải có dấu # ở đầu (Ví dụ: # Chương 1: Tên chương).

2. **Xử lý Ký tự đặc biệt (QUAN TRỌNG CHO TTS):**
   - TUYỆT ĐỐI KHÔNG dùng các ký tự: "...", "---", "~", "_", "[]", "()" hay emoji. Máy đọc sẽ bị vấp hoặc đọc tên ký tự làm tụt cảm xúc.
   - Thay hết các dấu câu lạ bằng dấu phẩy (,) hoặc dấu chấm (.)

3. **Xử lý sự im lặng (Dấu "..."):**
   - Không bao giờ để "..." trong hội thoại. Hãy thay bằng từ ngữ miêu tả trạng thái "cạn lời" của nhân vật.
   - Ví dụ:
     + Gốc: "Từ Khuyết: '...'"
     + Sửa thành: "Từ Khuyết câm nín." hoặc "Từ Khuyết đứng hình toàn tập." hoặc "Từ Khuyết: 'Á khẩu luôn!'"
     + Gốc: "Thanh niên: 'Ngươi...'"
     + Sửa thành: "Thanh niên ấp úng: 'Ngươi... à mà thôi.'"

4. **Chính tả:** Không viết tắt (ko -> không, dc -> được, r -> rồi) để máy đọc tròn vành rõ chữ.

5. **Định dạng:** Trả về văn bản trơn, mỗi đoạn xuống dòng rõ ràng.
"""

def read_and_split_chapters(filepath):
    if not os.path.exists(filepath):
        print(f"Lỗi: Không tìm thấy file {filepath}")
        return []
    
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    chapters = re.split(r'(=== LINK:.*?===)', content)
    parsed_chapters = []
    current_title = ""
    
    for part in chapters:
        if "=== LINK:" in part:
            current_title = part.strip()
        elif current_title and part.strip():
            parsed_chapters.append({
                "title": current_title,
                "content": part.strip()
            })
            current_title = ""
            
    return parsed_chapters

def translate_chapters():
    chapters = read_and_split_chapters(INPUT_FILE)
    print(f"Đã tìm thấy {len(chapters)} chương.")

    with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
        for i, chap in enumerate(chapters):
            print(f"Đang xử lý chương {i+1}/{len(chapters)}...")
            
            try:
                # Gọi hàm theo thư viện mới
                response = client.models.generate_content(
                    model="gemini-2.5-pro",
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT
                    ),
                    contents=chap['content']
                )
                
                if response.text:
                    # f.write(f"\n\n{chap['title']}\n") # Bỏ dòng link theo yêu cầu
                    f.write(response.text)
                    f.write("\n" + "."*30 + "\n")
                    print(f"--> Xong chương {i+1}. Ngủ 4s...")
                else:
                    print(f"Lỗi: API trả về rỗng ở chương {i+1}")

                time.sleep(4) 
                
            except Exception as e:
                print(f"Lỗi ở chương {i+1}: {e}")
                time.sleep(10)

    print("\nHOÀN TẤT!")

if __name__ == "__main__":
    translate_chapters()