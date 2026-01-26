import streamlit as st
import os
import sys
import asyncio

# Fix lỗi "NotImplementedError" của Playwright trên Windows
if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import json
import crawl_module
import translate_module
import epub_module # Import EPUB module
import importlib
importlib.reload(epub_module) # Force reload to ensure new functions are available
import glossary # Import glossary
import time

st.set_page_config(page_title="Tool Crawl & Convert Bựa", page_icon="🦀", layout="wide")

# --- Hàm hỗ trợ ---
def list_input_files():
    if not os.path.exists("input"):
        return []
    return [f"input/{file}" for file in os.listdir("input") if file.endswith((".txt", ".md"))]

def load_state():
    state = crawl_module.load_state()
    if state:
        return state.get("last_url", ""), state.get("downloaded_count", 0)
    return "", 0

def save_glossary(content):
    """Lưu nội dung glossary vào file glossary.py"""
    with open("glossary.py", "w", encoding="utf-8") as f:
        # Escape triple quotes just in case
        safe_content = content.replace('"""', '\\"\\"\\"')
        f.write(f'glossary_content = """\n{safe_content}\n"""')

# --- CSS Tùy chỉnh ---
st.markdown("""
<style>
    .reportview-container {
        background: #0e1117;
    }
    .stButton>button {
        width: 100%;
        background-color: #ff4b4b;
        color: white;
    }
</style>
""", unsafe_allow_html=True)

# --- Sidebar ---
st.sidebar.title("🔥 Cấu Hình")
st.sidebar.info("Tool tự động cào truyện và chuyển đổi văn phong Gen Z.")

# Global API Key
api_key = st.sidebar.text_input("🔑 Gemini API Key", type="password", help="Dùng chung cho cả Dịch và Scan từ vựng")

# Model Selection
# Model Selection
st.sidebar.caption("👉 Nhập tên model chính xác từ Google (Check nút 'Check Models' bên dưới nếu không chắc)")
selected_model = st.sidebar.text_input("🤖 Tên Model (ID)", value="gemini-2.5-pro")
rate_limit_delay = st.sidebar.number_input("⏳ Delay (giây)", min_value=0.0, value=2.0, step=0.5, help="Thời gian nghỉ giữa các lời gọi API")

# Check Model Button
if st.sidebar.button("🔍 Check Models Khả Dụng"):
    if not api_key:
        st.sidebar.error("Nhập API Key trước!")
    else:
        st.sidebar.info("Đang kiểm tra...")
        models_list = translate_module.list_available_models(api_key)
        st.sidebar.success("Danh sách model:")
        st.sidebar.code("\n".join(models_list), language="text")

# Turbo Mode Config
st.sidebar.markdown("---")
st.sidebar.subheader("🚀 Turbo Mode")
# Cho phép stress test: max_value lên 50, hoặc bỏ luôn
max_workers = st.sidebar.number_input("Số luồng xử lý (Workers)", min_value=1, max_value=100, value=5)
if max_workers > 1:
    st.sidebar.success(f"🔥 Đang chạy {max_workers} chương song song!")
else:
    st.sidebar.info("Chạy chế độ an toàn (Tuần tự).")
    
if st.sidebar.button("🔄 Refresh File List"):
    st.rerun()

# --- Main Tabs ---
tab1, tab2, tab3, tab4 = st.tabs(["🕷️ CÀO TRUYỆN (CRAWL)", "✨ BIÊN TẬP (AI)", "📚 KHO TỪ VỰNG (GLOSSARY)", "📘 XUẤT EBOOK"])

# ================= TAB 1: CRAWL =================
with tab1:
    st.header("🕷️ Cào Truyện Tự Động")
    # ... (Code cũ giữ nguyên)
    # Load State (Resume)
    saved_url, saved_count = load_state()
    
    col1, col2 = st.columns([3, 1])
    with col1:
        start_url = st.text_input("Link chương bắt đầu", value=saved_url if saved_url else "")
        if saved_url:
            st.caption(f"🔄 Đã load link từ lần chạy trước (Đã cào {saved_count} chương).")
    
    with col2:
        max_chapters = st.number_input("Số lượng chương", min_value=1, value=50, step=1)
    
    # Dynamic Selectors Config
    with st.expander("🛠️ Cấu hình CSS Selectors (Tùy chỉnh cho web khác)"):
        st.caption("Mặc định đang để của Metruyenchu. Nếu cào web khác hãy Sửa lại.")
        sel_content = st.text_input("Selector Nội Dung", value="#vungdoc > div.truyen")
        sel_title = st.text_input("Selector Tiêu Đề (Title)", value="#vungdoc > div:nth-child(1) > div.chapter-title > h2")
        sel_next = st.text_input("Selector Nút Next", value="#vungdoc > div.chapter_wrap.control-last > div > a.next")
        
        selectors = {
            "content": sel_content,
            "title": sel_title,
            "next_btn": sel_next
        }

    output_filename = st.text_input("Tên file lưu (vd: input/Truyen.txt)", value="input/KetQua.txt")
    
    start_btn = st.button("🚀 BẮT ĐẦU CÀO", type="primary")
    
    # Khu vực Log
    log_area = st.empty()
    error_expander = st.expander("❌ Log Lỗi (Error Log)", expanded=True)
    error_container = error_expander.container()
    
    if start_btn:
        if not start_url:
            st.error("Vui lòng nhập Link!")
        else:
            st.session_state.logs = []
            st.session_state.errors = []
            
            def crawl_callback(msg, type="info"):
                # Hiển thị log realtime
                if type == "error":
                    st.session_state.errors.append(msg)
                    error_container.error(msg)
                elif type == "warning":
                    log_area.warning(msg)
                else:
                    log_area.info(msg)
            
            with st.spinner("Đang khởi động trình duyệt..."):
                result = crawl_module.run_crawl(start_url, max_chapters, output_filename, crawl_callback, selectors)
            
            if result["failed_chapters"]:
                st.error(f"Đã xong nhưng có {len(result['failed_chapters'])} chương lỗi!")
            else:
                st.success(f"✅ Đã cào xong {result['count']} chương ngon lành!")

# ================= TAB 2: TRANSLATE =================
with tab2:
    st.header("✨ Biên Tập AI (Gen Z Style)")
    
    input_files = list_input_files()
    input_file = st.selectbox("Chọn file Input", input_files) if input_files else None
    
    if not input_file:
        st.warning("Chưa có file nào trong thư mục input/. Hãy cào truyện trước!")
    
    # api_key_input removed
    output_file_trans = st.text_input("File Output", value="output/KetQua_Edit.md")
    
    # Custom Prompt
    use_custom_prompt = st.checkbox("Sửa Prompt Hệ Thống?")
    if use_custom_prompt:
        system_prompt = st.text_area("System Prompt", value=translate_module.DEFAULT_SYSTEM_PROMPT, height=200)
    else:
        system_prompt = translate_module.DEFAULT_SYSTEM_PROMPT
        
    trans_btn = st.button("✨ BẮT ĐẦU BIÊN TẬP")
    
    # t_log_area = st.empty() # Removed
    # t_progress = st.progress(0) # Removed
    
    if trans_btn:
        if not api_key:
            st.error("Thiếu API Key kìa đại vương! Nhập bên menu trái ấy.")
        elif not input_file:
            st.error("Chọn file input đi đã!")
        else:
            status_container = st.status("🚀 Đang xử lý...", expanded=True)
            
            def trans_callback(msg, type="info"):
                 if type == "error":
                    status_container.error(msg)
                 elif type == "warning":
                    status_container.warning(msg)
                 elif type == "success":
                    status_container.success(msg)
                 else:
                    status_container.write(f"ℹ️ {msg}")
            
            # t_progress = st.progress(0) # Hide progress bar for now as st.status is better for detailed logs
            
            with st.spinner(f"Đang gọi AI ({selected_model}) với {max_workers} luồng..."):
                res = translate_module.run_translate(input_file, output_file_trans, api_key, system_prompt, trans_callback, model=selected_model, delay=rate_limit_delay, max_workers=max_workers)
            
            if res["status"] == "success":
                status_container.update(label="✅ Đã xong!", state="complete", expanded=False)
                st.balloons()
                st.success(f"Xong rồi đại vương ơi! (Thành công: {res['success']}/{res['total']})")
                
                if res.get("ai_failures"):
                    st.warning(f"⚠️ Các chương sau đây bị lỗi AI nên đã dùng văn bản gốc:\n- " + "\n- ".join([item["title"] for item in res["ai_failures"]]))
                
                st.write(f"📂 File: `{output_file_trans}`")
                
                # Save state for recall
                st.session_state.last_trans_result = res
                st.session_state.last_trans_input = input_file
                st.session_state.last_trans_output = output_file_trans
                st.session_state.last_failed_indices = [item['index'] for item in res.get("failed", [])] + \
                                                       [item['index'] for item in res.get("ai_failures", [])]

            else:
                status_container.update(label="❌ Có lỗi!", state="error")
                st.error(f"Toang: {res['msg']}")

    # --- RECALL FEATURE (OUTSIDE BUTTON) ---
    if st.session_state.get("last_failed_indices"):
        st.divider()
        st.subheader("🔄 Recall (Sửa các chương lỗi)")
        
        failed_indices = st.session_state.last_failed_indices
        st.warning(f"Phát hiện {len(failed_indices)} chương bị lỗi (hoặc AI fail). Bạn có muốn chạy lại riêng các chương này không?")
        
        col_r1, col_r2 = st.columns([1, 3])
        if col_r1.button("🔄 RETRY / RECALL NGAY", type="primary"):
            if not api_key:
                st.error("Nhập API Key trước đã!")
            else:
                with st.spinner(f"Đang Recall {len(failed_indices)} chương..."):
                    # Call retry function
                    retry_res = translate_module.retry_translation(
                        input_file=st.session_state.last_trans_input,
                        output_file=st.session_state.last_trans_output,
                        target_indices=failed_indices,
                        current_results=st.session_state.last_trans_result.get("results_map", {}),
                        api_key=api_key,
                        system_prompt=system_prompt, # Use current prompt
                        model=selected_model,
                        max_workers=max_workers
                    )
                
                if retry_res["status"] == "success":
                   st.success(f"✅ Đã sửa thành công {retry_res['recovered']} chương!")
                   st.balloons()
                   
                   # Update state
                   # Remove success ones from failed list logic requires re-calc, 
                   # but simplest is to clear if all good or update map.
                   # For now, clear the warning if we think we are good, or just leave it.
                   # Let's clear the failed indices to hide the button if all recovered? 
                   # Or just showing the result is enough.
                   
                   # Update results map in state
                   st.session_state.last_trans_result["results_map"] = retry_res["results_map"]
                   
                   # Recalculate failures (Real implementation would filter checked ones)
                   # For simplicity, we just clear the list to hide button, assuming user checks file.
                   st.session_state.last_failed_indices = [] 
                   st.rerun() # Rerun to refresh UI
                else:
                   st.error(f"Recall thất bại: {retry_res.get('msg')}")


# ================= TAB 3: GLOSSARY =================
with tab3:
    st.header("📚 Quản Lý Kho Từ Vựng (Entity Store)")
    st.info("Quét file raw để tìm tên nhân vật, địa danh mới và cập nhật vào kho để AI dịch chuẩn hơn.")
    
    col_g1, col_g2 = st.columns(2)
    
    # --- CỘT TRÁI: KHO TỪ CHÍNH THỨC ---
    with col_g1:
        st.subheader("📖 Kho Từ Chính Thức")
        # Load lại module để lấy nội dung mới nhất
        import importlib
        importlib.reload(glossary)
        
        current_content = glossary.glossary_content.strip()
        new_content = st.text_area("Nội dung Glossary (Sửa trực tiếp)", value=current_content, height=500)
        
        if st.button("💾 CẬP NHẬT GLOSSARY", type="primary"):
            try:
                save_glossary(new_content)
                st.success("Đã lưu cập nhật vào file glossary.py!")
                importlib.reload(glossary) # Reload lại ngay để sync
            except Exception as e:
                st.error(f"Lỗi khi lưu: {e}")

    # --- CỘT PHẢI: AI SCAN ---
    with col_g2:
        st.subheader("🤖 AI Quét Từ Mới")
        
        scan_files = list_input_files()
        scan_file = st.selectbox("Chọn file để quét", scan_files, key="scan_select")
        # scan_api_key removed
        
        # Custom Scan Prompt
        use_scan_prompt = st.checkbox("Sửa Prompt Scan?")
        if use_scan_prompt:
            scan_instruction = st.text_area("System Prompt (Scan)", value=translate_module.DEFAULT_SCAN_INSTRUCTION, height=200)
        else:
            scan_instruction = translate_module.DEFAULT_SCAN_INSTRUCTION

        if st.button("🔍 QUÉT TÌM THUẬT NGỮ MỚI"):
            if not scan_file:
                st.error("Chọn file đi fen!")
            elif not api_key:
                st.error("Nhập API Key đi fen! (Menu bên trái)")
            else:
                with st.spinner(f"Đang đọc 3 chương đầu của {scan_file} và phân tích..."):
                    scan_result = translate_module.scan_new_terms(scan_file, glossary.glossary_content, api_key, scan_instruction, model=selected_model)
                    
                st.success("Đã quét xong!")
                st.text_area("Kết quả đề xuất từ AI (Copy cái này bỏ qua bên trái)", value=scan_result, height=400)

# ================= TAB 4: EXPORT EBOOK =================
with tab4:
    st.header("📘 Xuất Bản Ebook (EPUB)")
    st.info("Chuyển đổi file Markdown sang định dạng EPUB để đọc trên Kindle/Kobo/Phone.")

    # Check Pandoc
    pandoc_ok, pandoc_msg = epub_module.check_pandoc_installed()
    if not pandoc_ok:
        st.error(f"⚠️ {pandoc_msg}")
        st.warning("Bạn cần cài đặt Pandoc để sử dụng tính năng này.")
        
        # Nút cài đặt tự động
        if st.button("⬇️ Tự động tải Pandoc (Khoảng 20MB)"):
            with st.spinner("Đang tải Pandoc... vui lòng đợi tí..."):
                ok, dl_msg = epub_module.download_pandoc_binary()
                if ok:
                    st.success(dl_msg)
                    time.sleep(1)
                    st.rerun()
                else:
                    st.error(dl_msg)

    else:
        st.success(f"✅ System Ready: {pandoc_msg}")

        col_e1, col_e2 = st.columns(2)
        
        with col_e1:
            st.subheader("1. Chọn Nội Dung")
            epub_files = list_input_files() + [f"output/{f}" for f in os.listdir("output") if f.endswith(".md")]
            source_file = st.selectbox("Chọn file Markdown nguồn", epub_files)
            
            split_level = 2
            if source_file:
                # Analyze headings
                counts, max_depth = epub_module.get_heading_structure(source_file)
                if counts:
                    st.caption(f"📊 Cấu trúc tìm thấy: {', '.join([f'H{k}: {v}' for k,v in sorted(counts.items())])}")
                    default_split = 1
                    # Intelligent default: if H1 exists and is not too many, use H1? Or user wants deep split.
                    # User said "file text has 2 levels", wants output to split all headers.
                    # If max_depth is 2, set default to 2.
                    if max_depth > 0:
                        default_split = max_depth
                    
                    split_level = st.number_input("Ngắt file tại cấp (Split Level)", min_value=1, max_value=6, value=int(default_split))
                    st.info("⚠️ **Lưu ý**: Pandoc sẽ cắt file ở **MỌI** vị trí có header cấp này (hoặc cao hơn). Ví dụ: Chọn Level 2 thì cả H1 và H2 đều sẽ bị tách thành file riêng (ngắt trang).")
                else:
                    st.caption("⚠️ Không tìm thấy Heading nào trong file.")
                    split_level = st.number_input("Ngắt file tại cấp (Split Level)", min_value=1, max_value=6, value=2)

            cover_image = st.file_uploader("Ảnh bìa (Cover Image) - Optional", type=["jpg", "png", "jpeg"])

        with col_e2:
            st.subheader("2. Thông Tin Sách (Metadata)")
            # Auto-fill title from filename
            default_title = ""
            if source_file:
                default_title = os.path.basename(source_file).replace(".md", "").replace(".txt", "").replace("_", " ")

            book_title = st.text_input("Tên Sách", value=default_title)
            book_author = st.text_input("Tác Giả", value="Unknown")
            
            # Chọn ngôn ngữ (Language)
            lang_options = {"Tiếng Việt (vi)": "vi", "English (en)": "en", "Khác (Tự nhập)": "other"}
            selected_lang_label = st.selectbox("Ngôn Ngữ (Language)", list(lang_options.keys()))
            
            if selected_lang_label == "Khác (Tự nhập)":
                book_lang = st.text_input("Nhập mã ngôn ngữ (vd: ja, fr, zh)", value="vi")
            else:
                book_lang = lang_options[selected_lang_label]
        
        # --- Typography Settings ---
        with st.expander("🛠️ Typography Settings (Tùy chỉnh Font & Giao diện)"):
            st.info("Tùy chỉnh font chữ cho file EPUB. Upload font mới hoặc chọn font có sẵn trong thư mục `assets/fonts`.")
            
            # Helper to clear/refresh fonts
            if not os.path.exists("assets/fonts"):
                os.makedirs("assets/fonts", exist_ok=True)
                
            available_fonts = ["Mặc định hệ thống", "Serif", "Sans-serif"] + [f for f in os.listdir("assets/fonts") if f.lower().endswith(('.ttf', '.otf'))]
            
            def font_selector(label, key_prefix):
                """Helper UI for selecting or uploading font"""
                col_f1, col_f2 = st.columns([1, 1])
                
                # --- Upload Logic First (Render & Process) ---
                with col_f2:
                    uploaded = st.file_uploader(f"Hoặc Upload Font {label} (ghi đè)", type=["ttf", "otf"], key=f"{key_prefix}_upload")

                if uploaded:
                    # Check if this is a new upload event
                    file_id = f"{uploaded.name}_{uploaded.size}"
                    last_id_key = f"last_upload_{key_prefix}"
                    
                    if st.session_state.get(last_id_key) != file_id:
                        # Save uploaded file
                        save_path = os.path.join("assets", "fonts", uploaded.name)
                        try:
                            with open(save_path, "wb") as f:
                                f.write(uploaded.getbuffer())
                            st.toast(f"Đã lưu font {uploaded.name} vào hệ thống!", icon="💾")
                            
                            # Mark as handled to prevent re-toasting/re-saving
                            st.session_state[last_id_key] = file_id
                            
                            # Auto-select the new font in dropdown
                            st.session_state[f"{key_prefix}_select"] = uploaded.name
                            
                            # Rerun to update available_fonts list
                            st.rerun()
                        except Exception as e:
                            st.error(f"Lỗi lưu font: {e}")

                # --- Select Logic ---
                with col_f1:
                    selected = st.selectbox(f"Chọn Font {label}", available_fonts, key=f"{key_prefix}_select")
                
                # Dropdown is now the Authority
                if selected != "Mặc định hệ thống":
                    if selected in ["Serif", "Sans-serif"]:
                        return selected
                    return os.path.join("assets", "fonts", selected)
                return None

            col_t1, col_t2 = st.columns(2)
            
            with col_t1:
                st.markdown("### Heading Style (Chương Hồi)")
                heading_font = font_selector("Tiêu đề", "h")
                heading_size = st.number_input("Cỡ chữ Tên Chương (pt)", value=24, min_value=8, max_value=72)
                heading_bold = st.checkbox("In đậm Tên Chương?", value=True)
                
                st.markdown("### Book Title Style (Tên Sách)")
                title_font = font_selector("Tên Sách", "t")
                title_size = st.number_input("Cỡ chữ Tên Sách (pt)", value=32, min_value=12, max_value=96)
                
            with col_t2:
                st.markdown("### Body Style (Nội dung truyện)")
                body_font = font_selector("Nội dung", "b")
                body_size = st.number_input("Cỡ chữ Nội dung (pt)", value=12, min_value=6, max_value=36)

                st.markdown("### Author Style (Tên Tác giả)")
                author_font = font_selector("Tác giả", "a")
                author_size = st.number_input("Cỡ chữ Tác giả (pt)", value=18, min_value=8, max_value=48)
        
        st.write("---")
        if st.button("🚀 XUẤT BẢN EPUB NGAY", type="primary", disabled=not pandoc_ok):
            if not source_file:
                st.error("Chưa chọn file nguồn!")
            elif not book_title:
                st.error("Chưa nhập tên sách!")
            else:
                # Save cover image temporarily if uploaded
                cover_path = None
                if cover_image:
                    cover_path = f"output/temp_cover_{cover_image.name}"
                    with open(cover_path, "wb") as f:
                        f.write(cover_image.getbuffer())
                
                # Output filename
                output_epub = f"output/{book_title}.epub"

                with st.spinner("Đang đóng gói Ebook..."):
                    epub_res = epub_module.convert_to_epub(
                        source_file, 
                        output_epub, 
                        book_title, 
                        book_author, 
                        cover_path,
                        language=book_lang,
                        split_level=split_level,
                        
                        # Typography args
                        heading_font_file=heading_font,
                        heading_font_size=heading_size,
                        heading_bold=heading_bold,
                        body_font_file=body_font,
                        body_font_size=body_size,
                        book_title_font_file=title_font,
                        book_title_font_size=title_size,
                        author_font_file=author_font,
                        author_font_size=author_size
                    )
                
                # Cleanup temp cover
                if cover_path and os.path.exists(cover_path):
                    os.remove(cover_path)

                if epub_res["status"] == "success":
                    st.balloons()
                    st.success(epub_res["msg"])
                    with open(output_epub, "rb") as f:
                        st.download_button("⬇️ Tải về EPUB", f, file_name=f"{book_title}.epub")
                else:
                    st.error(epub_res["msg"])

