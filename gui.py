import asyncio
import os
import glob
import json
import string
from nicegui import ui, app
import crawl_module
import translate_module
import epub_module
from fastapi.responses import JSONResponse # Thêm dòng này

# --- FIX LỖI RÁC TRÌNH DUYỆT ---
# Tạo một đường dẫn ảo để lừa Chrome/Vivaldi
@app.get("/.well-known/appspecific/com.chrome.devtools.json")
def mute_chrome_error():
    return JSONResponse(content={}) # Trả về json rỗng để nó im lặng

# --- CONFIG & CONSTANTS ---
COMMON_PROPS = 'outlined rounded dense'
CONFIG_FILE = 'config.json'

# Auto-detect defaults (Absolute paths)
current_dir = os.path.dirname(os.path.abspath(__file__))
DEFAULT_INPUT_DIR = os.path.join(current_dir, 'input')
DEFAULT_OUTPUT_DIR = os.path.join(current_dir, 'output')

# Create defaults if not exist
os.makedirs(DEFAULT_INPUT_DIR, exist_ok=True)
os.makedirs(DEFAULT_OUTPUT_DIR, exist_ok=True)

# Serve static files
assets_dir = os.path.join(current_dir, 'assets')
app.add_static_files('/assets', assets_dir)

# --- CONFIG MANAGER ---
def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {}

def save_config(cfg):
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

# Init Config
app_config = load_config()

def get_config(key, default):
    return app_config.get(key, default)

def update_config(key, value):
    app_config[key] = value
    save_config(app_config)

# --- UTILS ---
def scan_files_in_dir(directory):
    """Scans for files in a directory and returns .md FILENAMES only."""
    if not directory or not os.path.exists(directory):
        return []
    # Chỉ lấy file .md
    files = glob.glob(os.path.join(directory, "*.md"))
    # Sort by modification time (newest first)
    files.sort(key=os.path.getmtime, reverse=True)
    return [os.path.basename(f) for f in files]

def get_drives():
    """Returns a list of available drives on Windows, or root on Unix."""
    drives = []
    if os.name == 'nt':
        for letter in string.ascii_uppercase:
            drive = f"{letter}:\\"
            if os.path.exists(drive):
                drives.append(drive)
    else:
        drives.append('/')
    return drives

DEFAULT_PROMPT = translate_module.DEFAULT_SYSTEM_PROMPT

# --- FOLDER PICKER COMPONENT ---
class FolderPicker:
    def __init__(self, on_select):
        self.on_select = on_select
        self.dialog = ui.dialog()
        self.current_path = os.getcwd()
        self.path_label = None
        self.folder_list = None
        self.drive_select = None
        
        # Fixed height card with flex layout
        with self.dialog, ui.card().classes('w-full max-w-2xl h-[80vh] flex flex-col p-0 overflow-hidden'):
            # Header
            with ui.row().classes('w-full p-4 border-b border-gray-200 items-center gap-2 bg-gray-50 flex-shrink-0'):
                ui.icon('folder_open', size='md').classes('text-blue-600')
                self.path_label = ui.label(self.current_path).classes('text-sm font-mono break-all flex-grow font-bold text-gray-700 leading-tight')
                ui.button(icon='close', on_click=self.dialog.close).props('round flat dense')
            
            # Toolbar
            with ui.row().classes('w-full p-2 bg-white border-b border-gray-100 gap-2 flex-shrink-0 items-center'):
                # Drive Selector
                drives = get_drives()
                self.drive_select = ui.select(options=drives, value=drives[0] if drives else None, on_change=self.on_drive_change)\
                    .props('dense outlined options-dense').classes('w-24')
                
                ui.separator().props('vertical')
                
                ui.button('Up', icon='arrow_upward', on_click=self.go_up).props('flat dense').classes('text-gray-600')
                ui.button('Refresh', icon='refresh', on_click=self.refresh).props('flat dense').classes('text-gray-600')
            
            # Folder List: Use ScrollArea for proper scrolling
            with ui.scroll_area().classes('w-full flex-grow p-2 bg-white'):
               self.folder_list = ui.column().classes('w-full')
            
            # Footer
            with ui.row().classes('w-full p-4 border-t border-gray-200 justify-end bg-gray-50 flex-shrink-0'):
                ui.button('Cancel', on_click=self.dialog.close).props('flat color=grey')
                ui.button('Select This Config', icon='check', on_click=self.confirm_selection).props('color=primary')

        self.refresh()

    def open(self, start_path=None):
        if start_path and os.path.exists(start_path):
            self.current_path = os.path.abspath(start_path)
            # We will update drive select in refresh()
        self.refresh()
        self.dialog.open()

    def on_drive_change(self, e):
        # When drive changes, jump to that drive root
        new_drive = e.value
        if new_drive and os.path.exists(new_drive):
            self.current_path = new_drive
            self.refresh(update_drive_select=False) # Don't re-trigger generic update loop

    def refresh(self, update_drive_select=True):
        self.path_label.set_text(self.current_path)
        
        # Sync Drive Select
        if update_drive_select and os.name == 'nt' and self.drive_select:
            current_drive = os.path.splitdrive(self.current_path)[0] + "\\"
            # Ensure format matches options (uppercase)
            current_drive = current_drive.upper()
            if current_drive in self.drive_select.options:
                 self.drive_select.set_value(current_drive)
        
        self.folder_list.clear()
        
        try:
            dirs = []
            # Robust scan with limit
            with os.scandir(self.current_path) as it:
                count = 0
                for entry in it:
                    try:
                        if entry.is_dir():
                            dirs.append(entry.name)
                            count += 1
                    except PermissionError:
                        continue
                    if count > 200: # Limit to avoid UI freeze
                        break
            
            dirs.sort(key=str.lower)
            
            with self.folder_list:
                if not dirs:
                    ui.label('No accessible subfolders found').classes('text-gray-400 italic p-4')
                
                for d_name in dirs:
                    # Capture `d_name` safely in lambda
                    full_path = os.path.join(self.current_path, d_name)
                    with ui.item(on_click=lambda p=full_path: self.enter_dir(p)).classes('w-full hover:bg-blue-50 cursor-pointer rounded min-h-[3rem]'):
                        with ui.item_section().props('avatar'):
                            ui.icon('folder', color='orange')
                        with ui.item_section():
                            ui.item_label(d_name).classes('truncate w-full block')
                
                if len(dirs) >= 200:
                    ui.label('... List truncated (Too many folders) ...').classes('text-center text-gray-500 italic mt-2')

        except Exception as e:
            with self.folder_list:
                ui.label(f"Error accessing folder: {e}").classes('text-red-500 p-4')

    def enter_dir(self, path):
        self.current_path = path
        self.refresh()

    def go_up(self):
        parent = os.path.dirname(self.current_path)
        if parent == self.current_path:
             # Already at root of drive?
             pass
        self.current_path = parent
        self.refresh()

    def confirm_selection(self):
        self.on_select(self.current_path)
        self.dialog.close()


@ui.page('/')
def main_page():
    # Link external CSS
    ui.add_head_html('<link href="/assets/style.css" rel="stylesheet">')
    
    # --- LOGGING ---
    log_view = None
    def log(msg, type="info"):
        prefix = ""
        if type == "error": prefix = "❌ "
        elif type == "warning": prefix = "⚠️ "
        elif type == "success": prefix = "✅ "
        log_view.push(f"{prefix}{msg}")

    # --- STATE VARIABLES ---
    # We use these objects to access .value in handlers
    
    # 1. Configs
    api_key_val = get_config('api_key', '')
    model_id_val = get_config('model_id', 'gemini-2.5-pro')
    input_dir_val = get_config('input_dir', DEFAULT_INPUT_DIR)
    output_dir_val = get_config('output_dir', DEFAULT_OUTPUT_DIR)

    # 2. Crawl
    sel_content_val = get_config('sel_content', "#vungdoc > div.truyen")
    sel_title_val = get_config('sel_title', "#vungdoc > div:nth-child(1) > div.chapter-title > h2")
    sel_next_val = get_config('sel_next', "#vungdoc > div.chapter_wrap.control-last > div > a.next")
    
    # --- CONFIG UI HANDLERS ---
    def on_config_change(key, value):
        update_config(key, value)
        if key in ['input_dir', 'output_dir']:
            # Refresh file lists if dirs change
            refresh_file_lists()

    # --- ACTION HANDLERS ---
    
    # Helper to resolve path
    def resolve_path(base_dir, filename):
        if os.path.isabs(filename):
            return filename # Already absolute
        return os.path.join(base_dir, filename)

    async def run_crawler():
        if not url_input.value: ui.notify('Missing URL!', type='warning'); return
        if not filename_input.value: ui.notify('Missing Filename!', type='warning'); return
        
        # Save selectors state
        update_config('sel_content', content_input.value)
        update_config('sel_title', title_input.value)
        update_config('sel_next', next_input.value)

        output_path = resolve_path(input_dir_input.value, filename_input.value) # Raw crawl goes to INPUT
        
        selectors = {
            "content": content_input.value,
            "title": title_input.value,
            "next_btn": next_input.value
        }
        
        log_view.push(f"\n{'='*20} CRAWL SESSION {'='*20}\n")
        ui.notify('Starting crawl...', type='info')
        
        result = await asyncio.to_thread(
            crawl_module.run_crawl,
            start_url=url_input.value,
            max_chapters=int(chapters_input.value),
            output_file=output_path,
            progress_callback=lambda m, t: log(m, t),
            selectors=selectors
        )
        refresh_file_lists()
        ui.notify(f"Done! {result['count']} chapters.", type='positive')

    async def run_translator():
        if not trans_input_file.value: ui.notify('Select Input!', type='negative'); return
        if not api_key_input.value: ui.notify('Missing API Key!', type='negative'); return
        
        # Save API Config
        update_config('api_key', api_key_input.value)
        update_config('model_id', model_id_input.value)

        inp_path = resolve_path(input_dir_input.value, trans_input_file.value)
        out_path = resolve_path(output_dir_input.value, trans_output_file.value)

        log_view.push(f"\n{'='*20} TRANSLATE SESSION {'='*20}\n")
        ui.notify('Translating...', type='info')

        result = await asyncio.to_thread(
            translate_module.run_translate,
            input_file=inp_path,
            output_file=out_path,
            api_key=api_key_input.value,
            system_prompt=trans_system_prompt.value,
            progress_callback=lambda m, t: log(m, t),
            model=model_id_input.value,
            max_workers=5
        )
        refresh_file_lists()
        if result['status'] == 'success': ui.notify(f"Translated {result['success']} chapters!", type='positive')
        else: ui.notify(f"Error: {result.get('msg')}", type='negative')

    async def run_scan_terms():
        if not trans_input_file.value: return
        update_config('api_key', api_key_input.value)
        
        inp_path = resolve_path(input_dir_input.value, trans_input_file.value)
        log_view.push(f"\n{'='*20} SCAN TERMS {'='*20}\n")
        log("Scanning terms...", "info")
        
        result = await asyncio.to_thread(
            translate_module.scan_new_terms,
            input_file=inp_path,
            current_glossary="",
            api_key=api_key_input.value,
            model=model_id_input.value
        )
        log("--- SCAN RESULT ---", "success")
        log(result, "custom")

    async def run_epub_convert():
        if not epub_source_file.value: return
        
        src_path = resolve_path(output_dir_input.value, epub_source_file.value) # Source is usually from OUTPUT folder (Translated)
        out_path = resolve_path(output_dir_input.value, epub_output_file.value) # Ebook also goes to OUTPUT
        
        cover_path = None
        if epub_cover.value:
            # Check if cover path is absolute or in input/output?
            # Let's look in INPUT dir for covers usually
            cover_path = resolve_path(input_dir_input.value, epub_cover.value)

        log_view.push(f"\n{'='*20} EPUB BUILD {'='*20}\n")
        log(f"Converting {src_path}...", "info")

        result = await asyncio.to_thread(
            epub_module.convert_to_epub,
            source_file=src_path,
            output_file=out_path,
            title=epub_title.value or "Untitled",
            author=epub_author.value or "Unknown",
            cover_image=cover_path,
            language='vi'
        )
        if result.get('status') == 'success': log(result['msg'], 'success'); ui.notify('Success!', type='positive')
        else: log(result.get('msg'), 'error'); ui.notify('Failed!', type='negative')

    # --- SHARED DIALOGS ---
    upload_dialog = None
    target_input_for_upload = None # (InputComponent, TargetDirectory)

    def refresh_file_lists():
        """Refreshes options based on current dir configs"""
        if trans_input_file:
            files = scan_files_in_dir(input_dir_input.value)
            trans_input_file.options = files
            trans_input_file.update()
        if epub_source_file:
            files = scan_files_in_dir(output_dir_input.value)
            epub_source_file.options = files
            epub_source_file.update()

    def open_upload_dialog(target_input, target_dir_input):
        nonlocal target_input_for_upload
        # Pass the directory component so we get its current value live
        target_input_for_upload = (target_input, target_dir_input)
        upload_dialog.open()

    def handle_upload(e):
        if not target_input_for_upload: return
        component, dir_component = target_input_for_upload
        
        target_dir = dir_component.value
        if not os.path.exists(target_dir):
            os.makedirs(target_dir, exist_ok=True)
            
        filename = e.name
        save_path = os.path.join(target_dir, filename)
        
        with open(save_path, 'wb') as f:
            f.write(e.content.read())
        
        ui.notify(f"Uploaded: {filename}", type='positive')
        upload_dialog.close()
        
        refresh_file_lists()
        component.value = filename

    # --- FOLDER PICKER INSTANCE ---
    def on_folder_picked(path):
        if target_dir_input_for_picker:
            target_dir_input_for_picker.value = path
            # Trigger config update via on_change handler of input

    folder_picker = FolderPicker(on_select=on_folder_picked)
    target_dir_input_for_picker = None

    def open_folder_picker(target_input):
        nonlocal target_dir_input_for_picker
        target_dir_input_for_picker = target_input
        folder_picker.open(start_path=target_input.value)

    # --- LAYOUT ---
    
    with ui.left_drawer(value=True).classes('sidebar'):
        ui.label('SYSTEM CONFIG').classes('header-label')
        
        # API & Model
        api_key_input = ui.input('API Key', value=api_key_val, password=True, on_change=lambda e: on_config_change('api_key', e.value)).classes('custom-input input-gap').props(COMMON_PROPS)
        model_id_input = ui.input('Model ID', value=model_id_val, on_change=lambda e: on_config_change('model_id', e.value)).classes('custom-input input-gap').props(COMMON_PROPS)
        
        ui.separator().classes('my-4')
        ui.label('FOLDERS').classes('section-title text-sm')
        
        # Directories with Folder Picker
        with ui.input('Input Directory', value=input_dir_val, on_change=lambda e: on_config_change('input_dir', e.value))\
                .classes('custom-input input-gap').props(COMMON_PROPS) as input_dir_input:
            with input_dir_input.add_slot('append'):
                ui.button(icon='folder', on_click=lambda: open_folder_picker(input_dir_input)).props('round dense flat').classes('input-icon-btn')

        with ui.input('Output Directory', value=output_dir_val, on_change=lambda e: on_config_change('output_dir', e.value))\
                .classes('custom-input input-gap').props(COMMON_PROPS) as output_dir_input:
            with output_dir_input.add_slot('append'):
                ui.button(icon='folder', on_click=lambda: open_folder_picker(output_dir_input)).props('round dense flat').classes('input-icon-btn')

        ui.link('Get Gemini Key', 'https://aistudio.google.com/app/apikey').classes('text-link mt-auto')

    with ui.column().classes('main-content'):
        with ui.tabs().classes('nav-tabs') as tabs:
            tab_crawl = ui.tab('🕷️ CRAWL')
            tab_trans = ui.tab('📝 TRANSLATE')
            tab_epub = ui.tab('📚 EPUB')

        with ui.tab_panels(tabs, value=tab_crawl).classes('tab-panels'):
            
            # --- CRAWL ---
            with ui.tab_panel(tab_crawl).classes('p-0 gap-6 flex flex-col'):
                with ui.card().classes('content-card'):
                    ui.label('Cấu hình Cào').classes('section-title')
                    with ui.grid(columns=12).classes('w-full gap-4'):
                        url_input = ui.input('URL Bắt đầu').classes('col-span-12 md:col-span-8 custom-input').props(COMMON_PROPS)
                        chapters_input = ui.input('Số chương', value='50').classes('col-span-6 md:col-span-2 custom-input').props(COMMON_PROPS)
                        # Crawl output -> Input Dir (Raw)
                        filename_input = ui.input('Output Filename', value='raw.md').classes('col-span-6 md:col-span-2 custom-input').props(COMMON_PROPS)

                    with ui.expansion('Advanced Selectors', icon='settings').classes('advanced-settings p-2'):
                        content_input = ui.input('Content', value=sel_content_val).classes('custom-input mb-2').props(COMMON_PROPS)
                        title_input = ui.input('Title', value=sel_title_val).classes('custom-input mb-2').props(COMMON_PROPS)
                        next_input = ui.input('Next Btn', value=sel_next_val).classes('custom-input').props(COMMON_PROPS)

                    with ui.row().classes('w-full justify-end mt-6'):
                        ui.button('🚀 START CRAWL', on_click=run_crawler).classes('btn-base btn-primary')

            # --- TRANSLATE ---
            with ui.tab_panel(tab_trans).classes('p-0 gap-6 flex flex-col'):
                 with ui.card().classes('content-card'):
                    ui.label('Cấu hình Dịch Thuật').classes('section-title')
                    with ui.grid(columns=2).classes('w-full gap-4'):
                        
                        # Input File (From Input Dir)
                        in_opts = scan_files_in_dir(input_dir_val)
                        # Default safety
                        def_val = 'raw.md'
                        if def_val not in in_opts: in_opts.append(def_val)
                        
                        with ui.select(options=in_opts, value=def_val, label='Input Filename', with_input=True, new_value_mode='add-unique')\
                                .classes('col-span-1 custom-input').props(f'{COMMON_PROPS} hide-dropdown-icon') as trans_input_file:
                            with trans_input_file.add_slot('append'):
                                # Upload to Input Dir
                                ui.button(icon='upload_file', on_click=lambda: open_upload_dialog(trans_input_file, input_dir_input)).props('round dense flat').classes('input-icon-btn')

                        trans_output_file = ui.input('Output Filename', value='translated.md').classes('col-span-1 custom-input').props(COMMON_PROPS)

                    trans_system_prompt = ui.textarea('System Prompt', value=DEFAULT_PROMPT).classes('custom-input custom-textarea').props(f'{COMMON_PROPS} rows=10 spellcheck="false"')

                    with ui.row().classes('w-full justify-end mt-6 gap-4'):
                        ui.button('🔍 Scan Terms', on_click=run_scan_terms).classes('btn-base btn-secondary')
                        ui.button('📝 START TRANSLATE', on_click=run_translator).classes('btn-base btn-primary')

            # --- EPUB ---
            with ui.tab_panel(tab_epub).classes('p-0 gap-6 flex flex-col'):
                with ui.card().classes('content-card'):
                    ui.label('Tạo Ebook').classes('section-title')
                    with ui.grid(columns=2).classes('w-full gap-4'):
                        
                        # Source File (From Output Dir usually)
                        out_opts = scan_files_in_dir(output_dir_val)
                        def_src = 'translated.md'
                        if def_src not in out_opts: out_opts.append(def_src)

                        with ui.select(options=out_opts, value=def_src, label='Source Filename (Markdown)', with_input=True, new_value_mode='add-unique')\
                                .classes('col-span-1 custom-input').props(f'{COMMON_PROPS} hide-dropdown-icon') as epub_source_file:
                            with epub_source_file.add_slot('append'):
                                ui.button(icon='refresh', on_click=refresh_file_lists).props('round dense flat').classes('input-icon-btn')

                        epub_output_file = ui.input('Output Filename (EPUB)', value='book.epub').classes('col-span-1 custom-input').props(COMMON_PROPS)
                    
                    ui.separator().classes('my-4')
                    with ui.grid(columns=3).classes('w-full gap-4'):
                        epub_title = ui.input('Book Title').classes('col-span-1 custom-input').props(COMMON_PROPS)
                        epub_author = ui.input('Author').classes('col-span-1 custom-input').props(COMMON_PROPS)
                        
                        # Cover (From Input Dir)
                        with ui.input('Cover Filename', placeholder='cover.jpg').classes('col-span-1 custom-input').props(COMMON_PROPS) as epub_cover:
                            with epub_cover.add_slot('append'):
                                ui.button(icon='image', on_click=lambda: open_upload_dialog(epub_cover, input_dir_input)).props('round dense flat').classes('input-icon-btn')

                    with ui.row().classes('w-full justify-end mt-6'):
                        ui.button('📘 BUILD EPUB', on_click=run_epub_convert).classes('btn-base btn-info')

        with ui.card().classes('log-card q-card'):
            ui.label('Logs').classes('log-header')
            log_view = ui.log(max_lines=1000).classes('log-window')

    # Shared Dialog
    with ui.dialog() as upload_dialog, ui.card().classes('w-full max-w-lg'):
        ui.label('Upload File').classes('text-lg font-bold mb-4')
        ui.upload(on_upload=handle_upload, auto_upload=True).classes('w-full')
        ui.button('Close', on_click=upload_dialog.close).classes('mt-4 btn-base')

ui.run(title='Storii Crawler', native=False, window_size=(1200, 950))
