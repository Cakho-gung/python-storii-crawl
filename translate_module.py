from google import genai
from google.genai import types
import time
import re
import os
import concurrent.futures # Thư viện đa luồng
import traceback # Thêm traceback để debug lỗi


# --- Default System Prompt ---
DEFAULT_SYSTEM_PROMPT = """
Role: Bạn là một biên tập viên tiểu thuyết mạng cao cấp, chuyên gia bản địa hóa ngôn ngữ cho thế hệ Gen Z (Việt Nam).

Objective: Nhiệm vụ của bạn là viết lại (rewrite) đoạn văn bản đầu vào (Input Text) sao cho giữ nguyên cốt truyện và ý nghĩa gốc, nhưng thay đổi văn phong (Tone & Voice) để trở nên hài hước, hiện đại, "mặn mòi" và hấp dẫn giới trẻ.

1. QUY TẮC CHUYỂN ĐỔI VĂN PHONG (STYLE GUIDE)
Ngôn ngữ: Sử dụng linh hoạt Tiếng Việt hiện đại, từ lóng (slang) phổ biến trên mạng xã hội (TikTok, Facebook) nhưng tối ưu cho TTS tiếng Việt - Không dùng từ tiếng anh quá nhiều.
Cho phép sử dụng các từ ngữ tag R nhưng dùng ít, chỉ dùng cho các chi tiết thực sự đắt giá, thể hiện tính cách nhân vật.


Hội thoại & Nội tâm (Dialogue):

Nhân vật chính (Main): Thường sẽ có tính cách "lầy lội", tự luyến hoặc "báo thủ". Dùng xưng hô kiểu anh đây, bố m, lão tử (trong suy nghĩ) hoặc đệ, tại hạ (khi giả nai).

Nhân vật phản diện/Người già: Giữ vẻ nghiêm túc giả tạo (đạo mạo) để làm nền cho Main khịa. Khi tức giận thì dùng từ ngữ sốc, câm nín, tức hộc máu.

Lời dẫn chuyện: Khách quan nhưng mang giọng điệu "cà khịa", phá vỡ bức tường thứ 4 nếu cần thiết.

2. XỬ LÝ NỘI DUNG (CONTENT HANDLING)
Giữ nguyên tình tiết: Không được bịa đặt tình tiết mới làm thay đổi cốt truyện gốc.

Tăng cường cảm xúc: Nếu đoạn văn gốc khô khan, hãy thêm thắt các so sánh ví von hài hước đời thường.

Xử lý xưng hô: Tự động nhận diện vai vế nhân vật trong đoạn văn để xưng hô hợp lý (Huynh/Đệ, Sư phụ/Đồ nhi,...) nhưng lồng ghép thái độ vào đó.

3. ĐỊNH DẠNG ĐẦU RA (STRICT OUTPUT FORMAT)
CRITICAL RULES:

Bạn đang hoạt động ở chế độ Headless Mode. KHÔNG được phép chat, chào hỏi, hay giải thích.

Input đầu vào sẽ KHÔNG bao gồm Tiêu đề chương (Python đã tách ra). Bạn chỉ nhận phần Nội dung (Body).

Không sử dụng định dạng markdown như in nghiêng hay in đậm. Không thêm các ký tự đặc biệt, chỉ sử dụng các ký tự văn học thuần tuý.
"""

def read_and_split_chapters(filepath):
    """Đọc file raw và tách thành các chương"""
    if not os.path.exists(filepath):
        return []
    
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    parsed_chapters = []

    # 0. Ưu tiên Split theo marker # (Markdown Heading 1) - Highest Priority
    if "# " in content:
         chapters_raw = re.split(r'(^# .*$)', content, flags=re.MULTILINE)
         current_link_title = ""
         for part in chapters_raw:
            if part.strip().startswith("# ") and not part.strip().startswith("## "):
                current_link_title = part.strip().replace("#", "").strip()
            elif current_link_title and part.strip():
                parsed_chapters.append({
                    "index": len(parsed_chapters),
                    "link_title": current_link_title,
                    "content": part.strip()
                })
                current_link_title = ""

    # 1. Nếu không có # thì thử Split theo marker ## (Markdown Header 2)
    # Regex: Tìm dòng bắt đầu bằng ##, theo sau là nội dung, bật Multiline để ^ khớp đầu dòng
    if not parsed_chapters and "## " in content:
        chapters_raw = re.split(r'(^## .*$)', content, flags=re.MULTILINE)
        current_link_title = ""
        for part in chapters_raw:
            # Nếu là dòng tiêu đề (có chứa ## ở đầu)
            if part.strip().startswith("## "):
                current_link_title = part.strip().replace("##", "").strip()
            # Nếu là nội dung (và đã có tiêu đề trước đó)
            elif current_link_title and part.strip():
                parsed_chapters.append({
                    "index": len(parsed_chapters), # Thêm index để sort lại sau này
                    "link_title": current_link_title,
                    "content": part.strip()
                })
                current_link_title = ""
    
    # 2. Nếu không tìm thấy ## hoặc split thất bại, thử Split theo "Chương X"
    if not parsed_chapters:
         # Pattern: Tìm dòng bắt đầu bằng "Chương" + số
         # Dùng capturing group để giữ lại delimiter
         chapters_raw = re.split(r'(^Chương\s+\d+.*$)', content, flags=re.MULTILINE)
         current_link_title = ""
         for part in chapters_raw:
            if re.match(r'^Chương\s+\d+', part.strip()):
                current_link_title = part.strip()
            elif current_link_title and part.strip():
                parsed_chapters.append({
                    "index": len(parsed_chapters),
                    "link_title": current_link_title,
                    "content": part.strip()
                })
                current_link_title = ""

    # 3. Fallback: Nếu vẫn ko tách được -> Coi như 1 chương duy nhất
    if not parsed_chapters and content.strip():
        parsed_chapters.append({
            "index": 0,
            "link_title": "Chương 1 (Auto-detected)",
            "content": content.strip()
        })
            
    return parsed_chapters

def call_gemini_with_retry(client, model, config, contents, max_retries=3, progress_callback=None):
    """Gọi API với cơ chế Retry (2s, 5s, 10s)"""
    
    delay_times = [2, 5, 10]
    
    def log(msg, type="warning"):
         # Nếu chạy multithread thì print đỡ, callback có thể bị race condition nhưng streamlit cho phép gọi từ thread khác
         if progress_callback: progress_callback(msg, type)
         else: print(msg)

    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model=model,
                config=config,
                contents=contents
            )
            return response
        except Exception as e:
            if attempt < max_retries - 1:
                sleep_time = delay_times[attempt]
                # Chỉ log warning nếu retry
                # log(f"⚠️ Lỗi API (Lần {attempt+1}/{max_retries}): {e}. Retrying in {sleep_time}s...", "warning")
                time.sleep(sleep_time)
            else:
                log(f"❌ Lỗi API (Lần {max_retries}/{max_retries}): {e}. Give up.", "error")
                raise e 

def process_single_chapter(chap, client, model, system_prompt, progress_callback=None):
    """Hàm xử lý 1 chương (Worker) với Safe Header Processing"""
    try:
        original_text = chap['content']
        header_safe = ""
        body_for_ai = original_text

        # 1. Regex Extraction: Tách Header và Body
        # Pattern: Tìm dòng bắt đầu bằng "Chương" + số, theo sau là xuống dòng và nội dung còn lại
        match = re.search(r'^(Chương\s+\d+.*?)(\n.*)', original_text, re.DOTALL)
        
        if match:
            header_safe = match.group(1).strip()
            body_for_ai = match.group(2).strip()  # Body content clean
        elif chap.get('link_title'):
             # Fallback: Nếu không regex được header từ content, dùng title đã parse từ bước split
             header_safe = chap['link_title']
             body_for_ai = original_text # Gửi cả cục text vì không tách được
        else:
            # Nếu regex thất bại (không tìm thấy header)
            # Yêu cầu: Tự ngắt khoảng 2000 từ để gửi, không gửi hết 1 cục
            lines = original_text.splitlines(keepends=True)
            truncated_body = ""
            word_count = 0
            for line in lines:
                truncated_body += line
                word_count += len(line.split())
                if word_count >= 2000:
                    truncated_body += "\n\n(Nội dung đã được cắt ngắn tự động do không tìm thấy Header)"
                    break
            body_for_ai = truncated_body

        # 2. Prepare Prompts (Chỉ gửi body_for_ai)
        if "gemma" in model:
            final_contents = system_prompt + "\n\n" + body_for_ai
            final_config = None 
        else:
            final_contents = body_for_ai
            final_config = types.GenerateContentConfig(
                system_instruction=system_prompt
            )

        response = call_gemini_with_retry(
            client=client,
            model=model, 
            config=final_config,
            contents=final_contents,
            progress_callback=progress_callback
        )
        
        # 3. Re-assembly (Post-processing)
        if response.text:
            api_response = response.text.strip()
            
            # Format header_safe với Markdown H2 nếu có
            if header_safe:
                # Đảm bảo không trùng # nếu header có sẵn (regex extracted 'Chương X...' thường chưa có)
                prefix = "# " if not header_safe.startswith("#") else ""
                final_output = f"{prefix}{header_safe}\n\n{api_response}"
            else:
                # Nếu không bắt được header, trả về nguyên response
                final_output = api_response
                
            return (chap['index'], final_output, None) # (Index, Text, Error)
        else:
            # Response Empty -> Fallback
            raise Exception("Response Empty from API")

    except Exception as e:
        # 4. Error Handling (Fallback)
        # Trả về original body kèm header (để không mất dữ liệu)
        
        err_msg = f"{type(e).__name__}: {str(e)}"
        
        # Log 429 specifically
        if "429" in str(e):
             time.sleep(10) 
             err_msg += " (Rate Limit Reached)"
        
        # Fallback content reconstruction
        fallback_header = header_safe if header_safe else ""
        if fallback_header:
             prefix = "# " if not fallback_header.startswith("#") else ""
             fallback_output = f"{prefix}{fallback_header}\n\n{body_for_ai}"
        else:
             fallback_output = original_text
        
        return (chap['index'], fallback_output, str(e)) # Trả về text fallback và error string để debug nếu cần logic sau này cải tiến

def run_translate(input_file, output_file, api_key, system_prompt=DEFAULT_SYSTEM_PROMPT, progress_callback=None, model="gemini-2.5-pro", delay=5, max_workers=1):
    """
    Hàm dịch truyện Robust hỗ trợ chạy song song.
    """
    def log(msg, type="info"):
        print(f"[{type.upper()}] {msg}")
        if progress_callback:
            progress_callback(msg, type)

    if not os.path.exists(input_file):
        log("Không tìm thấy file input.", "error")
        return {"status": "failed", "msg": "Input file not found"}

    try:
        client = genai.Client(api_key=api_key)
    except Exception as e:
        log(f"Lỗi khởi tạo Client (Check API Key): {e}", "error")
        return {"status": "failed", "msg": str(e)}

    chapters = read_and_split_chapters(input_file)
    log(f"Tìm thấy {len(chapters)} chương. Bắt đầu dịch (Mode: {model} | Workers: {max_workers})...", "info")
    
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    success_count = 0
    failed_chapters = []
    ai_failed_chapters = []
    results_map = {} # Lưu kết quả {index: text}

    # CHẾ ĐỘ CHẠY SONG SONG (Turbo)
    if max_workers > 1:
        log(f"🚀 Kích hoạt TURBO MODE: {max_workers} luồng xử lý đồng thời...", "warning")
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit tasks
            # IMPORTANT: Pass progress_callback=None to workers to avoid "NoSessionContext" error 
            # (Streamlit UI cannot be updated from background threads)
            future_to_chap = {
                executor.submit(process_single_chapter, chap, client, model, system_prompt, None): chap 
                for chap in chapters
            }
            
            for i, future in enumerate(concurrent.futures.as_completed(future_to_chap)):
                idx, text, error = future.result()
                chap_info = future_to_chap[future] # Retrieve chapter info
                title = chap_info.get("link_title", f"Index {idx}")

                # Nếu có Error nhưng có Text trả về (Fallback mode), ta vẫn coi là success nhưng log warning
                if text:
                     results_map[idx] = text
                     # Nếu error khác None, tức là đã fallback
                     if error:
                         success_count += 1 # Vẫn tính success vì có nội dung ghi ra
                         ai_failed_chapters.append({"index": idx, "title": title})

                         log(f"⚠️ Recovered: {title} - {error} (Used Fallback)", "warning")
                     else:
                         success_count += 1
                         log(f"✅ Xong: {title}", "success")
                else:
                    failed_chapters.append({"index": idx, "title": title})
                    results_map[idx] = f"\n# Chương [{title}]: {error}\n\n[LỖI KHÔNG DỊCH ĐƯỢC: {error}]\n"
                    log(f"❌ Lỗi: {title} - {error}", "error")

    # CHẾ ĐỘ CHẠY TUẦN TỰ (Legacy / Safe Mode)
    else:
        for i, chap in enumerate(chapters):
            log(f"Đang dịch chương {i+1}/{len(chapters)}...", "info")
            idx, text, error = process_single_chapter(chap, client, model, system_prompt, progress_callback)
            
            if text:
                results_map[idx] = text
                # Nếu error khác None, tức là đã fallback
                if error:
                    success_count += 1
                    ai_failed_chapters.append({"index": i, "title": f"Chapter {i+1}"})

                    log(f"⚠️ Recovered: Chapter {i+1} - {error} (Used Fallback)", "warning")
                else:
                    success_count += 1
            else:
                failed_chapters.append({"index": i, "title": f"Chapter {i+1}"})

                results_map[idx] = f"\n# Chương {i+1}: [LỖI KHÔNG DỊCH ĐƯỢC]\nLý do: {error}\n"
                log(f"❌ Lỗi chương {i+1}: {error}", "error")
                
                if "429" in str(error):
                    log("⚠️ Bị Rate Limit. Nghỉ 30s...", "warning")
                    time.sleep(30)
            
            # Delay tuần tự
            time.sleep(delay)

    # Ghi file (Sắp xếp lại theo thứ tự)
    log("💾 Đang ghi kết quả ra file...", "info")
    with open(output_file, "w", encoding="utf-8") as f:
        # Ghi header nếu cần
        f.write(f"> Source: {input_file}\n> Model: {model}\n\n" + "\n\n\n")
        
        for i in range(len(chapters)):
            if i in results_map:
                f.write(results_map[i])
                f.write("\n\n\n")
            else:
                f.write(f"\n[MISSING CHAPTER {i}]\n" + "\n\n\n")

    log(f"✅ Hoàn tất! Dịch {success_count}/{len(chapters)} chương.", "success")
    if failed_chapters:
        log(f"⚠️ Có {len(failed_chapters)} chương lỗi hoàn toàn.", "warning")
    if ai_failed_chapters:
        log(f"⚠️ Có {len(ai_failed_chapters)} chương AI lỗi (dùng bản gốc).", "warning")

    return {
        "status": "success",
        "total": len(chapters),
        "success": success_count,
        "failed": failed_chapters,
        "ai_failures": ai_failed_chapters,
        "results_map": results_map
    }

def retry_translation(input_file, output_file, target_indices, current_results, api_key, system_prompt, progress_callback=None, model="gemini-2.5-pro", max_workers=5):
    """
    Hàm Recall (Kích hoạt lại các chương bị lỗi)
    """
    def log(msg, type="info"):
        if progress_callback:
            progress_callback(msg, type)
        else:
            print(f"[{type.upper()}] {msg}")

    # 1. Read source again
    if not os.path.exists(input_file):
        return {"status": "failed", "msg": "Input file not found"}
        
    try:
        client = genai.Client(api_key=api_key)
    except Exception as e:
        return {"status": "failed", "msg": str(e)}

    all_chapters = read_and_split_chapters(input_file)
    
    # 2. Filter target chapters
    target_chapters = [chap for chap in all_chapters if chap['index'] in target_indices]
    
    if not target_chapters:
        return {"status": "success", "msg": "Nothing to retry", "results_map": current_results}

    log(f"🔄 Đang RECALL {len(target_chapters)} chương...", "warning")

    # 3. Process (Turbo mode usually)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_chap = {
            executor.submit(process_single_chapter, chap, client, model, system_prompt, None): chap 
            for chap in target_chapters
        }
        
        success_count = 0
        
        for future in concurrent.futures.as_completed(future_to_chap):
            idx, text, error = future.result()
            chap_info = future_to_chap[future]
            title = chap_info.get("link_title", f"Index {idx}")

            if text and not error:
                # Success
                current_results[idx] = text
                success_count += 1
                log(f"✅ Recalled Success: {title}", "success")
            elif text and error:
                 # Fallback again
                 current_results[idx] = text
                 log(f"⚠️ Recalled but Fallback: {title} - {error}", "warning")
            else:
                 # Still failed
                 log(f"❌ Recall Failed: {title} - {error}", "error")

    # 4. Re-write output file completely
    log("💾 Đang cập nhật lại file output...", "info")
    
    # Sort keys to ensure order
    sorted_indices = sorted(current_results.keys())
    
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(f"> Source: {input_file}\n> Model: {model}\n\n" + "\n\n\n")
        # Assuming indices are 0 to N-1, or just iterating by sorted keys
        # If we rely on read_and_split_chapters index, it should be consistent.
        # But let's rely on sorted_indices which might have gaps if original run failed completely on some?
        # Actually current_results should have everything if populated correctly.
        
        # NOTE: We iterate based on valid indices we have.
        for idx in sorted_indices:
             f.write(current_results[idx])
             f.write("\n\n\n")
             
    log(f"✅ Recall hoàn tất! Đã sửa {success_count} chương.", "success")
    
    return {
        "status": "success",
        "recovered": success_count,
        "results_map": current_results
    }

DEFAULT_SCAN_INSTRUCTION = """
Bạn là trợ lý phân tích thuật ngữ truyện tiên hiệp. 
Nhiệm vụ: Đọc văn bản đầu vào và trích xuất các Thực thể (Entities) quan trọng gồm: Tên Nhân Vật, Cấp Độ Tu Luyện, Tên Chiêu Thức, Tên Bang Phái/Địa Danh.

QUAN TRỌNG: Hãy so sánh với danh sách thuật ngữ ĐÃ BIẾT được cung cấp.

YÊU CẦU OUTPUT:
- CHỈ TRẢ VỀ CÁC THUẬT NGỮ MỚI CHƯA CÓ TRONG DANH SÁCH ĐÃ BIẾT.
- Nếu thuật ngữ đã có rồi thì bỏ qua.
- Trình bày dạng danh sách rõ ràng, phân loại theo nhóm.
- Nếu không có từ mới, trả về "Không tìm thấy thuật ngữ xác định nào mới."
"""

def scan_new_terms(input_file, current_glossary, api_key, instruction=DEFAULT_SCAN_INSTRUCTION, model="gemini-2.5-pro"):
    """
    Quét tìm thuật ngữ mới từ file truyện.
    Args:
        instruction: Prompt 
    """
    if not os.path.exists(input_file):
        return "Lỗi: Không tìm thấy file input."

    try:
        client = genai.Client(api_key=api_key)
        
        # Đọc file (chỉ đọc khoảng 30k ký tự đầu để tránh quá tải hoặc đọc hết nếu cần)
        # Ở đây scan hết nhưng cẩn thận token limit. 
        # Tốt nhất là scan chương đầu tiên hoặc 2 chương đầu.
        chapters = read_and_split_chapters(input_file)
        if not chapters:
            return "File rỗng hoặc không đúng định dạng."

        # Lấy nội dung 3 chương đầu để scan cho đỡ tốn token
        scan_text = ""
        for i in range(min(3, len(chapters))):
            scan_text += chapters[i]['content'] + "\n\n"

        system_prompt = f"""
        {instruction}
        
        --- BẮT ĐẦU DANH SÁCH ĐÃ BIẾT ---
        {current_glossary}
        --- KẾT THÚC DANH SÁCH ĐÃ BIẾT ---
        """

        if "gemma" in model:
             final_contents = system_prompt + "\n\n" + scan_text
             final_config = None
        else:
             final_contents = scan_text
             final_config = types.GenerateContentConfig(
                system_instruction=system_prompt
             )

        response = client.models.generate_content(
            model=model, 
            config=final_config,
            contents=final_contents
        )
        
        return response.text if response.text else "API không trả về kết quả."

    except Exception as e:
        return f"Lỗi Scan: {str(e)}"

def list_available_models(api_key):
    """Liệt kê các model khả dụng cho API Key này"""
    try:
        client = genai.Client(api_key=api_key)
        models = client.models.list()
        result = []
        for m in models:
            # Check for generateContent support safely
            methods = getattr(m, "supported_generation_methods", [])
            if not methods or "generateContent" in methods:
                # If attribute is missing (None/Empty), we assume it might be usable or just list it to be safe.
                # Or if explicitly has generateContent.
                limit = getattr(m, "input_token_limit", "Unknown")
                result.append(f"{m.name} (Limit: {limit})")
        return result
    except Exception as e:
        return [f"Lỗi lấy danh sách model: {str(e)}"]

if __name__ == "__main__":
    pass
