try:
    import pypandoc
except ImportError:
    pypandoc = None
import os
import shutil
import zipfile
import uuid
import datetime
import mimetypes
from PIL import Image

# Ensure standard mime types are known
mimetypes.add_type('application/xhtml+xml', '.xhtml')
mimetypes.add_type('application/x-dtbncx+xml', '.ncx')
mimetypes.add_type('application/oebps-package+xml', '.opf')
mimetypes.add_type('font/ttf', '.ttf')
mimetypes.add_type('font/otf', '.otf')

def check_pandoc_installed():
    """Kiểm tra xem Pandoc đã được cài đặt chưa"""
    if pypandoc is None:
        return False, "Thiếu thư viện 'pypandoc'. Vui lòng chạy lệnh: python -m pip install pypandoc"

    try:
        version = pypandoc.get_pandoc_version()
        return True, f"Pandoc version: {version}"
    except OSError:
        return False, "Không tìm thấy Pandoc. Vui lòng cài đặt Pandoc thủ công (https://pandoc.org/installing.html) và thêm vào PATH."
    except Exception as e:
        return False, f"Lỗi kiểm tra Pandoc: {str(e)}"

def convert_to_epub(
    source_file, 
    output_file, 
    title="Untitled", 
    author="Unknown", 
    cover_image=None, 
    language="vi",
    split_level=2,
    # Typography settings
    heading_font_file=None,
    heading_font_size=24,
    heading_bold=True,
    body_font_file=None,
    body_font_size=12,
    # New settings
    book_title_font_file=None,
    book_title_font_size=32,
    author_font_file=None,
    author_font_size=18
):
    """
    Chuyển đổi file Markdown sang EPUB với cấu trúc OEBPS nghiêm ngặt.
    Chế độ phân trang theo split_level.
    TOC luôn lấy đến mức 3 (H1-H3).
    """
    if not os.path.exists(source_file):
        return {"status": "error", "msg": f"Không tìm thấy file nguồn: {source_file}"}

    # Kiểm tra Pandoc
    installed, msg = check_pandoc_installed()
    if not installed:
        return {"status": "error", "msg": msg}

    work_dir = "temp_epub_build"
    if os.path.exists(work_dir):
        try:
            shutil.rmtree(work_dir)
        except Exception as e:
            return {"status": "error", "msg": f"Không thể xóa thư mục tạm: {str(e)}"}
    
    # 1. Structure Setup
    oebps_dir = os.path.join(work_dir, "OEBPS")
    text_dir = os.path.join(oebps_dir, "Text")
    styles_dir = os.path.join(oebps_dir, "Styles")
    fonts_dir = os.path.join(oebps_dir, "Fonts")
    images_dir = os.path.join(oebps_dir, "Images")
    meta_inf_dir = os.path.join(work_dir, "META-INF")

    for d in [text_dir, styles_dir, fonts_dir, images_dir, meta_inf_dir]:
        os.makedirs(d)

    # 2. Convert Markdown to HTML
    # Ensure IDs are generated for headers
    try:
        html_content = pypandoc.convert_file(
            source_file, 
            'html', 
            extra_args=['--wrap=none', '--id-prefix=auto-'] 
        )
    except Exception as e:
        return {"status": "error", "msg": f"Lỗi convert Markdown: {str(e)}"}

    # 3. Process Content & Split Chapters
    
    chapters = []
    
    # -- Title Page --
    title_content = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head>
  <title>{title}</title>
  <link rel="stylesheet" type="text/css" href="../Styles/main.css"/>
</head>
<body>
  <div style="text-align: center; margin-top: 30%;">
    <h1 class="book-title">{title}</h1>
    <p class="author">{author}</p>
  </div>
</body>
</html>"""
    
    with open(os.path.join(text_dir, "title_page.xhtml"), "w", encoding="utf-8") as f:
        f.write(title_content)
        
    chapters.append({
        "filename": "title_page.xhtml",
        "title": "Title Page",
        "id": "title_page",
        "level": 1,
        "is_toc_item": False # Usually manual
    })

    # -- Split Implementation --
    import re
    
    # Dynamic Split Regex based on split_level
    # If split_level = 1 -> split at H1
    # If split_level = 2 -> split at H1, H2
    # Limit max split regex to H6 just in case, but usually 1-3
    safe_split_level = max(1, min(6, split_level))
    split_regex = f'(?=<h[1-{safe_split_level}]\\b)'
    
    fragments = re.split(split_regex, html_content)
    
    chapter_count = 1
    
    # Helper to find all headers in a text block for TOC
    # Returns list of {level, title, id}
    def extract_headers(html_frag, file_name):
        items = []
        # Find H1-H3
        # Match: <h[1-3] ... id="xxx">Title</h[1-3]>
        # Flexible attribute matching
        pattern = r'<(h[1-3])\b([^>]*)>(.*?)</\1>'
        matches = re.finditer(pattern, html_frag, re.DOTALL)
        
        for m in matches:
            tag = m.group(1)
            attrs = m.group(2)
            text = m.group(3).strip()
            level = int(tag[1])
            
            # extract id
            id_match = re.search(r'id=["\']([^"\']*)["\']', attrs)
            anchor_id = id_match.group(1) if id_match else ""
            
            # Only add if it has an ID (required for internal linking)
            # If no ID, we can't link to it reliably inside the file. 
            # (Pandoc usually provides one)
            if anchor_id:
                items.append({
                    "level": level,
                    "title": text,
                    "src": f"Text/{file_name}#{anchor_id}",
                    "id": anchor_id # pure id
                })
        return items

    toc_all_entries = [] # Accumulates all H1-H3 across all chapters

    for frag in fragments:
        if not frag.strip():
            continue
            
        # Determine main title of this fragment (First header)
        # Should match the split level header
        title_match = re.search(r'<(h[1-6])[^>]*>(.*?)</\1>', frag)
        
        chap_title = f"Chapter {chapter_count}"
        
        if title_match:
            # We use the first header as the Chapter Title in metadata
            chap_title = title_match.group(2).strip()
        
        filename = f"chapter_{chapter_count:03d}.xhtml"
        
        # Scan for TOC items (H1-H3) WITHIN this fragment
        frag_toc_items = extract_headers(frag, filename)
        toc_all_entries.extend(frag_toc_items)

        full_content = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head>
  <title>{chap_title}</title>
  <link rel="stylesheet" type="text/css" href="../Styles/main.css"/>
</head>
<body>
{frag}
</body>
</html>"""
        
        with open(os.path.join(text_dir, filename), "w", encoding="utf-8") as f:
            f.write(full_content)
            
        chapters.append({
            "filename": filename,
            "title": chap_title, # used for OPF only?
            "id": f"chap{chapter_count}"
        })
        chapter_count += 1

    # 4. Process Fonts & CSS
    css_content = []
    font_manifest = []

    def process_font(font_file, font_family_name):
        if not font_file:
            return None, None
            
        if font_file in ["Serif", "Sans-serif"]:
            return font_file.lower(), None

        fname = ""
        fcontent = None
        
        try:
            fname = font_file.name
            fcontent = font_file.getvalue()
        except AttributeError:
            fname = os.path.basename(font_file)
            if os.path.exists(font_file):
                with open(font_file, 'rb') as f:
                    fcontent = f.read()
            else:
                return None, None

        if not fcontent:
            return None, None

        fname = re.sub(r'[^a-zA-Z0-9._-]', '', fname)
        
        with open(os.path.join(fonts_dir, fname), "wb") as f:
            f.write(fcontent)
        
        font_manifest.append({"href": f"Fonts/{fname}", "id": f"font_{len(font_manifest)}", "media-type": mimetypes.guess_type(fname)[0] or "application/x-font-truetype"})

        rule = f"""@font-face {{
    font-family: '{font_family_name}';
    src: url('../Fonts/{fname}');
    font-weight: normal;
    font-style: normal;
}}"""
        return f"'{font_family_name}'", rule

    # --- Generate CSS ---
    base_css_path = os.path.join("assets", "css", "base_epub.css")
    if os.path.exists(base_css_path):
        with open(base_css_path, "r", encoding="utf-8") as f:
            css_content.append(f.read())

    # Font handling (Same as before)
    h_fam, h_rule = process_font(heading_font_file, 'CustomHeading')
    if h_rule: css_content.append(h_rule)
    h_css_fam = h_fam if h_fam else "sans-serif"
    css_content.append(f"h1, h2, h3, h4 {{ font-family: {h_css_fam}; font-weight: {'bold' if heading_bold else 'normal'}; }}")

    b_fam, b_rule = process_font(body_font_file, 'CustomBody')
    if b_rule: css_content.append(b_rule)
    b_css_fam = b_fam if b_fam else "serif"
    css_content.append(f"body, p {{ font-family: {b_css_fam}; font-size: {body_font_size}pt; }}")

    t_fam, t_rule = process_font(book_title_font_file, 'CustomTitle')
    if t_rule: css_content.append(t_rule)
    t_css_fam = t_fam if t_fam else "sans-serif"
    css_content.append(f"h1.book-title {{ font-family: {t_css_fam}; font-size: {book_title_font_size}pt; }}")

    a_fam, a_rule = process_font(author_font_file, 'CustomAuthor')
    if a_rule: css_content.append(a_rule)
    a_css_fam = a_fam if a_fam else "serif"
    css_content.append(f"p.author {{ font-family: {a_css_fam}; font-size: {author_font_size}pt; }}")

    with open(os.path.join(styles_dir, "main.css"), "w", encoding="utf-8") as f:
        f.write("\n".join(css_content))

    # 5. Process Cover Image
    cover_item = None
    if cover_image and os.path.exists(cover_image):
        ext = os.path.splitext(cover_image)[1]
        cover_filename = f"cover{ext}"
        shutil.copy(cover_image, os.path.join(images_dir, cover_filename))
        
        cover_html = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Cover</title></head>
<body>
  <div style="text-align: center; padding: 0pt; margin: 0pt;">
    <img src="../Images/{cover_filename}" alt="Cover Image" style="height: 100%; max-width: 100%;"/>
  </div>
</body>
</html>"""
        with open(os.path.join(text_dir, "cover.xhtml"), "w", encoding="utf-8") as f:
            f.write(cover_html)
        
        cover_item = {
            "href": f"Images/{cover_filename}",
            "id": "cover-image",
            "media-type": mimetypes.guess_type(cover_filename)[0]
        }
        chapters.insert(0, {
            "filename": "cover.xhtml",
            "title": "Cover",
            "id": "cover",
            "is_toc_item": False # Cover is special
        })

    # -- Generate Visible TOC Page --
    toc_html_items = []
    
    # Simple Flat TOC with indentation for HTML page
    for item in toc_all_entries:
        indent_px = (item['level'] - 1) * 20
        toc_html_items.append(f'<div style="margin-left: {indent_px}px; margin-bottom: 0.5em;"><a href="{item["src"].replace("Text/", "")}">{item["title"]}</a></div>')
    
    toc_content = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head>
  <title>Mục Lục</title>
  <link rel="stylesheet" type="text/css" href="../Styles/main.css"/>
</head>
<body>
  <h1>Mục Lục</h1>
  <div class="toc">
    {chr(10).join(toc_html_items)}
  </div>
</body>
</html>"""
    
    with open(os.path.join(text_dir, "toc.xhtml"), "w", encoding="utf-8") as f:
        f.write(toc_content)
    
    # Insert TOC page after title page
    tp_index = -1
    for i, c in enumerate(chapters):
        if c.get("id") == "title_page":
            tp_index = i
            break
    insert_pos = tp_index + 1 if tp_index != -1 else (1 if cover_item else 0)
    
    chapters.insert(insert_pos, {
        "filename": "toc.xhtml",
        "title": "Mục Lục",
        "id": "toc_page",
         "is_toc_item": False
    })

    # 6. Generate content.opf
    unique_id = str(uuid.uuid4())
    manifest_items = []
    
    for chap in chapters:
        manifest_items.append(f'<item id="{chap.get("id") or "item_" + chap["filename"]}" href="Text/{chap["filename"]}" media-type="application/xhtml+xml"/>')
        
    manifest_items.append('<item id="css" href="Styles/main.css" media-type="text/css"/>')
    for font in font_manifest:
        manifest_items.append(f'<item id="{font["id"]}" href="{font["href"]}" media-type="{font["media-type"]}"/>')
    if cover_item:
        manifest_items.append(f'<item id="{cover_item["id"]}" href="{cover_item["href"]}" media-type="{cover_item["media-type"]}" properties="cover-image"/>')
    manifest_items.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')

    spine_items = []
    for chap in chapters:
       spine_items.append(f'<itemref idref="{chap.get("id") or "item_" + chap["filename"]}"/>')

    guide_items = []
    if cover_item:
        guide_items.append(f'<reference type="cover" title="Cover" href="Text/cover.xhtml"/>')
    guide_items.append(f'<reference type="toc" title="Table of Contents" href="Text/toc.xhtml"/>')
    guide_items.append(f'<reference type="text" title="Start" href="Text/title_page.xhtml"/>')

    opf_content = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="BookId" version="3.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>{title}</dc:title>
    <dc:creator>{author}</dc:creator>
    <dc:language>{language}</dc:language>
    <dc:identifier id="BookId">urn:uuid:{unique_id}</dc:identifier>
    <meta property="dcterms:modified">{datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')}</meta>
    {f'<meta name="cover" content="{cover_item["id"]}"/>' if cover_item else ''}
  </metadata>
  <manifest>
    {chr(10).join(manifest_items)}
  </manifest>
  <spine toc="ncx">
    {chr(10).join(spine_items)}
  </spine>
  <guide>
    {chr(10).join(guide_items)}
  </guide>
</package>"""

    with open(os.path.join(oebps_dir, "content.opf"), "w", encoding="utf-8") as f:
        f.write(opf_content)

    # 7. Generate toc.ncx - USING FULL SCAN items
    nav_points = []
    play_order = 1
    
    toc_tree = []
    stack = [] # (level, children_list)
    stack.append((0, toc_tree))
    
    # We iterate over toc_all_entries which contains all H1-H3 extracted from body
    # We also prepend Cover/Title Page if we want them in NCX (User usually wants Title Page in NCX?)
    # Let's add Title Page to TOC manually at top
    # The scan didn't pick up Title Page XHTML because it wasn't valid markdown input
    
    # Pre-pend logic
    # Cover? (Usually implicit)
    # Title Page?
    title_node = {"id": "nav-title", "playOrder": 0, "label": "Title Page", "src": "Text/title_page.xhtml", "children": []}
    
    # Build tree from toc_all_entries
    for item in toc_all_entries:
        lvl = item['level']
        node = {
            "id": f"navPoint-{play_order}",
            "playOrder": play_order,
            "label": item['title'],
            "src": item['src'],
            "children": []
        }
        play_order += 1
        
        # Adjust stack
        while len(stack) > 1 and stack[-1][0] >= lvl:
            stack.pop()
        
        stack[-1][1].append(node)
        stack.append((lvl, node["children"]))
        
    def nodes_to_xml(nodes):
        xml_out = ""
        for n in nodes:
            xml_out += f"""<navPoint id="{n['id']}" playOrder="{n['playOrder']}">
      <navLabel><text>{n['label']}</text></navLabel>
      <content src="{n['src']}"/>"""
            if n['children']:
                xml_out += nodes_to_xml(n['children'])
            xml_out += "</navPoint>\n"
        return xml_out

    # Combine Title Page + tree
    full_tree = [title_node] + toc_tree
    nav_points_xml = nodes_to_xml(full_tree)

    ncx_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head>
    <meta name="dtb:uid" content="urn:uuid:{unique_id}"/>
    <meta name="dtb:depth" content="3"/>
    <meta name="dtb:totalPageCount" content="0"/>
    <meta name="dtb:maxPageNumber" content="0"/>
  </head>
  <docTitle><text>{title}</text></docTitle>
  <navMap>
    {nav_points_xml}
  </navMap>
</ncx>"""
    
    with open(os.path.join(oebps_dir, "toc.ncx"), "w", encoding="utf-8") as f:
        f.write(ncx_content)

    # 8. Container & Mimetype
    container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>"""
    with open(os.path.join(meta_inf_dir, "container.xml"), "w", encoding="utf-8") as f:
        f.write(container_xml)

    with open(os.path.join(work_dir, "mimetype"), "w", encoding="ascii") as f:
        f.write("application/epub+zip")

    # 10. Zip
    try:
        with zipfile.ZipFile(output_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(os.path.join(work_dir, "mimetype"), "mimetype", compress_type=zipfile.ZIP_STORED)
            for root, dirs, files in os.walk(work_dir):
                for file in files:
                    if file == "mimetype": continue
                    abs_path = os.path.join(root, file)
                    rel_path = os.path.relpath(abs_path, work_dir)
                    zf.write(abs_path, rel_path)
        
        return {"status": "success", "msg": f"Đã xuất Ebook thành công: {output_file}"}

    except Exception as e:
        return {"status": "error", "msg": f"Lỗi đóng gói EPUB: {str(e)}"}
    finally:
        try:
            shutil.rmtree(work_dir)
        except:
             pass

def get_heading_structure(file_path):
    """Phân tích cấu trúc heading của file Markdown"""
    if not os.path.exists(file_path):
        return {}, 0
    
    counts = {}
    max_depth = 0
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                match = re.search(r'^(#+)\s', line)
                if match:
                    level = len(match.group(1))
                    counts[level] = counts.get(level, 0) + 1
                    max_depth = max(max_depth, level)
    except Exception as e:
        print(f"Error analyzing headings: {e}")
        
    return counts, max_depth
