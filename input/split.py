import os
import re
import sys
import argparse

def split_markdown_chunk(source_file, level=1, chunk_size=100):
    # Marker để nhận diện Heading (VD: "## ")
    split_marker = "#" * level + " " 
    
    base_name = os.path.splitext(os.path.basename(source_file))[0]
    # Tên folder output
    output_folder = f"{base_name}_SPLIT_BATCH_{chunk_size}"

    if not os.path.exists(output_folder):
        os.makedirs(output_folder)
        print(f"📁 Đã tạo folder: {output_folder}")

    # Khởi tạo
    file_index = 1          # Số thứ tự file (Part 1, Part 2...)
    headings_in_current_file = 0 # Đếm số chương trong file hiện tại
    current_file = None
    
    # Tạo tên file đầu tiên ngay lập tức
    def get_filename(idx):
        return os.path.join(output_folder, f"Phan_{idx:02d}.md")

    try:
        # Mở file đầu tiên luôn để chứa Intro hoặc chương 1
        current_file_path = get_filename(file_index)
        current_file = open(current_file_path, 'w', encoding='utf-8')
        print(f"🚀 Bắt đầu gom nhóm: {chunk_size} chương/file")
        print(f"  -> 📝 Tạo file: Phan_{file_index:02d}.md")

        with open(source_file, 'r', encoding='utf-8') as f:
            for line in f:
                # Nếu gặp Heading mục tiêu
                if line.startswith(split_marker):
                    # Tăng biến đếm lên
                    headings_in_current_file += 1
                    
                    # Kiểm tra: Nếu số chương trong file này đã vượt quá giới hạn
                    # VÀ không phải là chương đầu tiên của file (tránh ngắt ngay dòng đầu)
                    if headings_in_current_file > chunk_size:
                        # 1. Đóng file cũ
                        current_file.close()
                        
                        # 2. Reset biến đếm và tăng số thứ tự file
                        file_index += 1
                        headings_in_current_file = 1 
                        
                        # 3. Mở file mới
                        current_file_path = get_filename(file_index)
                        current_file = open(current_file_path, 'w', encoding='utf-8')
                        print(f"  -> 📝 Tạo file: Phan_{file_index:02d}.md (Đã đủ {chunk_size} chương cũ)")
                
                # Ghi dòng hiện tại vào file đang mở
                current_file.write(line)

        # Đóng file cuối cùng
        if current_file:
            current_file.close()

        print(f"\n✅ XONG PHIM! Tổng cộng: {file_index} phần.")
        print(f"📂 Kiểm tra folder: {output_folder}")

    except FileNotFoundError:
        print(f"❌ Lỗi: Không tìm thấy file '{source_file}'!")
    except Exception as e:
        print(f"❌ Lỗi: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Tool cắt file Markdown theo số lượng chương.')
    
    parser.add_argument('file', help='File Markdown cần cắt')
    parser.add_argument('--level', type=int, default=1, 
                        help='Level Heading để đếm (Mặc định 1)')
    parser.add_argument('--count', type=int, default=100, 
                        help='Số lượng chương trong 1 file (Mặc định 100)')

    args = parser.parse_args()
    
    # Chạy logic
    split_markdown_chunk(args.file, args.level, args.count)