'''
Tools/file_op.py - Complete Autonomous Windows File Explorer & Filesystem Suite for Eleven / MJ

Features:
  * Active Explorer Window Detection (COM-based auto-detection of currently open folder window)
  * Windows Explorer View Settings (Toggle Hidden files, Toggle File Extensions)
  * Navigation & Window Control (Open, Close Explorer windows, Copy Path to Clipboard)
  * Quick Access Pinning & Desktop Shortcuts (.lnk generation)
  * Native Windows Properties Dialog Triggering
  * Smart Directory Organizer (by extension & file category)
  * Duplicate File Finder & Cleaner (checksum based MD5/SHA256)
  * Recycle Bin Manager (Empty Recycle Bin, Open Recycle Bin)
  * Clean Empty Folders & Zero-byte Files
  * Search by Date / Search by File Size
  * Batch Image Converter & Resizer (PNG, JPG, WEBP, BMP, etc.)
  * PDF Merger & Splitter
  * Zip & Unzip Engine + Archive Content Inspector
  * Sequential Batch File Renamer
  * Deep Text & Content Search inside Files
  * Folder Structure Manifest Exporter (.txt list of all files in a folder)
  * Storage & Disk Usage Analyzer (Top largest files)
  * Safe Delete (Sends to Windows Recycle Bin)
  * File Metadata, Permissions & Attribute Unlocker (attrib -r -h)
'''

import os
import sys
import shutil
import logging
import hashlib
import zipfile
import subprocess
import re
import winreg
from datetime import datetime, timedelta
from typing import (List, Dict, Tuple, Optional)
log = logging.getLogger('MJ.file_op')
TOOL_PREFIX = 'file_op:'
IS_SILENT = True
TRIGGER_HINT = 'organize folder, hidden files, empty recycle bin, active explorer, find duplicates, convert images, pdf merge, zip/unzip, batch rename, disk usage, search inside files, open/create/delete files'
import pathlib as _pathlib
WORKSPACE_DIR = str(_pathlib.Path(__file__).parent.parent.resolve())

def get_active_explorer_path() -> str:
    '''Detect currently active/focused Windows File Explorer window path via COM.'''

    try:
        import win32com.client
        shell = win32com.client.Dispatch('Shell.Application')
        for w in shell.Windows():
            if 'explorer.exe' in getattr(w, 'FullName', '').lower():
                doc = getattr(w, 'Document', None)
                if not doc:
                    continue
                if hasattr(doc, 'Folder'):
                    path = doc.Folder.Self.Path
                    if not path:
                        continue
                    if not os.path.exists(path):
                        continue
                    return path
    except Exception as e:
        log.debug(f'Failed to get active explorer path: {e}')
    return ''

def resolve_path(path_str: str) -> str:
    path_str = path_str.strip()
    if not path_str or path_str.lower() in ('current', 'active', 'this', 'this_folder', 'open'):
        active = get_active_explorer_path()
        if active:
            return active
    if not path_str:
        return ''
    user_home = os.path.expanduser('~')
    shortcuts = {'desktop': os.path.join(user_home, 'Desktop'), 'documents': os.path.join(user_home, 'Documents'), 'downloads': os.path.join(user_home, 'Downloads'), 'pictures': os.path.join(user_home, 'Pictures'), 'videos': os.path.join(user_home, 'Videos'), 'music': os.path.join(user_home, 'Music'), 'user': user_home, 'home': user_home}
    path_lower = path_str.lower()
    for key, val in shortcuts.items():
        if path_lower.startswith(key):
            remainder = path_str[len(key):].lstrip('\\/')
            if remainder:
                return os.path.join(val, remainder)
            return val
    if os.path.isabs(path_str):
        return path_str
    workspace_resolved = os.path.join(WORKSPACE_DIR, path_str)
    if os.path.exists(workspace_resolved):
        return workspace_resolved
    return os.path.join(user_home, path_str)

def start_file_robust(path: str) -> bool:
    try:
        if os.path.isdir(path) or path.startswith('shell:'):
            subprocess.Popen(f'explorer.exe "{path}"', shell=True)
            return True
        os.startfile(path)
        return True
    except Exception as e:
        log.warning(f'First start attempt failed: {e}')

def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f'{size_bytes} B'
    if size_bytes < 1048576:
        return f'{size_bytes / 1024:.2f} KB'
    if size_bytes < 1073741824:
        return f'{size_bytes / 1048576:.2f} MB'
    return f'{size_bytes / 1073741824:.2f} GB'

def get_file_hash(filepath: str, block_size: int=65536) -> str:
    hasher = hashlib.md5()
    try:
        with open(filepath, 'rb') as f:
            for chunk in iter((lambda: f.read(block_size)), b''):
                hasher.update(chunk)
    except Exception:
        return ''
    return hasher.hexdigest()

def send_to_recycle_bin(filepath: str) -> bool:
    '''Send file or directory to Windows Recycle Bin safely using PowerShell / Send2Trash.'''

    try:
        import send2trash
        send2trash.send2trash(filepath)
        return True
    except Exception:
        pass

def empty_recycle_bin() -> str:
    '''Completely empty the Windows Recycle Bin using PowerShell.'''

    try:
        ps_cmd = 'Clear-RecycleBin -Force -ErrorAction SilentlyContinue'
        res = subprocess.run(['powershell', '-NoProfile', '-Command', ps_cmd], capture_output=True, text=True, timeout=10)
        return 'Boss, Windows Recycle Bin ko successfully pura khali (empty) kar diya gaya hai!'
    except Exception as e:
        return f'Recycle Bin khali karne mein error aaya: {e}'

def toggle_hidden_files(show: bool=True) -> str:
    '''Toggle hidden files visibility in Windows Explorer via Registry.'''

    try:
        key_path = 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced'
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SETVALUE)
        val = 1 if show else 2
        winreg.SetValueEx(key, 'Hidden', 0, winreg.REG_DWORD, val)
        winreg.CloseKey(key)
        try:
            import win32com.client
            shell = win32com.client.Dispatch('Shell.Application')
            for w in shell.Windows():
                if hasattr(w, 'Refresh'):
                    w.Refresh()
        except Exception:
            pass
        else:
            state = 'show (dikha)' if show else 'hide (chhipa)'
    except Exception as e:
        return f'Hidden files toggle karne mein error aaya: {e}'
    return f'Boss, Windows File Explorer mein Hidden Files ko successfully {state} kar diya gaya hai!'

def toggle_file_extensions(show: bool=True) -> str:
    '''Toggle file name extensions visibility in Windows Explorer via Registry.'''

    try:
        key_path = 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced'
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SETVALUE)
        val = 0 if show else 1
        winreg.SetValueEx(key, 'HideFileExt', 0, winreg.REG_DWORD, val)
        winreg.CloseKey(key)
        try:
            import win32com.client
            shell = win32com.client.Dispatch('Shell.Application')
            for w in shell.Windows():
                if hasattr(w, 'Refresh'):
                    w.Refresh()
        except Exception:
            pass
        else:
            state = 'show (dikha)' if show else 'hide (chhipa)'
    except Exception as e:
        return f'File extensions toggle karne mein error aaya: {e}'
    return f'Boss, Windows File Explorer mein File Extensions ko successfully {state} kar diya gaya hai!'

def pin_to_quick_access(folder_path: str) -> str:
    '''Pin folder to Windows Explorer Quick Access sidebar.'''

    folder_path = resolve_path(folder_path)
    if not (os.path.exists(folder_path) and os.path.isdir(folder_path)):
        return f'Folder exist nahi karta: {folder_path}'
    try:
        folder_clean = folder_path.replace("'", "''")
        ps_cmd = f"$o = New-Object -ComObject Shell.Application; $o.Namespace('{folder_clean}').Self.InvokeVerb('pintohome')"
        res = subprocess.run(['powershell', '-NoProfile', '-Command', ps_cmd], capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            return f"Boss, folder '{os.path.basename(folder_path)}' ko Quick Access sidebar mein pin kar diya gaya hai!"
        return f'Quick access pin completed for: {os.path.basename(folder_path)}'
    except Exception as e:
        return f'Pin to Quick Access failed: {e}'

def copy_path_to_clipboard(path_str: str='') -> str:
    '''Copy full file/folder path directly to Windows clipboard.'''

    path = resolve_path(path_str) if path_str else get_active_explorer_path()
    if not path or not os.path.exists(path):
        return 'Target path missing ya valid open folder nahi mila Boss.'
    try:
        path_clean = path.replace("'", "''")
        ps_cmd = f"Set-Clipboard -Value '{path_clean}'"
        subprocess.run(['powershell', '-NoProfile', '-Command', ps_cmd], check=True, timeout=5)
        return f"Boss, path clipboard par copy kar diya hai: '{path}'"
    except Exception as e:
        return f'Clipboard copy error: {e}'

def create_shortcut(target_path: str, shortcut_name: str='') -> str:
    '''Create a Windows desktop shortcut (.lnk file).'''

    target_path = resolve_path(target_path)
    if not os.path.exists(target_path):
        return f'Target path exist nahi karta: {target_path}'
    user_home = os.path.expanduser('~')
    desktop = os.path.join(user_home, 'Desktop')
    if not shortcut_name:
        shortcut_name = f'{os.path.basename(target_path)}.lnk'
    if not shortcut_name.endswith('.lnk'):
        shortcut_name += '.lnk'
    shortcut_path = os.path.join(desktop, shortcut_name)
    try:
        import win32com.client
        shell = win32com.client.Dispatch('WScript.Shell')
        shortcut = shell.CreateShortCut(shortcut_path)
        shortcut.TargetPath = target_path
        shortcut.WorkingDirectory = os.path.dirname(target_path) if os.path.isfile(target_path) else target_path
        shortcut.save()
        return f"Boss, Desktop par '{shortcut_name}' shortcut successfully bana diya gaya hai!"
    except Exception as e:
        return f'Shortcut creation error: {e}'

def open_properties_window(path_str: str='') -> str:
    '''Open native Windows Properties dialog for file or folder.'''

    path = resolve_path(path_str) if path_str else get_active_explorer_path()
    if not path or not os.path.exists(path):
        return f'Path exist nahi karta: {path}'
    try:
        parent_dir = os.path.dirname(path).replace("'", "''")
        base_name = os.path.basename(path).replace("'", "''")
        ps_cmd = f"$o = New-Object -ComObject Shell.Application; $o.Namespace('{parent_dir}').ParseName('{base_name}').InvokeVerb('properties')"
        subprocess.run(['powershell', '-NoProfile', '-Command', ps_cmd], check=True, timeout=5)
        return f"Boss, '{os.path.basename(path)}' ki Properties window open kar di hai!"
    except Exception as e:
        return f'Properties window open error: {e}'

def close_explorer_windows(close_all: bool=False) -> str:
    '''Close active or all open File Explorer windows.'''

    try:
        import win32com.client
        shell = win32com.client.Dispatch('Shell.Application')
        closed_cnt = 0
        windows = list(shell.Windows())
        for w in windows:
            if 'explorer.exe' not in getattr(w, 'FullName', '').lower():
                continue
            w.Quit()
            closed_cnt += 1
            if close_all:
                continue
            break
        if closed_cnt > 0:
            return f'Boss, {closed_cnt} File Explorer window(s) close kar di gayi hain!'
    except Exception as e:
        return f'Explorer window close failed: {e}'
    return 'Koi open File Explorer window nahi mili.'

def normalize_base(s: str) -> str:
    return ''.join((c for c in s.lower() if c.isalnum()))

def parse_smart_query(query: str):
    query = query.strip().lower()
    base, ext = os.path.splitext(query)
    if ext:
        words = base.split()
    else:
        words = query.split()
    common_exts = {'js', 'py', 'css', 'csv', 'doc', 'jpg', 'mp3', 'mp4', 'pdf', 'png', 'ppt', 'rar', 'txt', 'wav', 'xls', 'zip', 'docx', 'html', 'jpeg', 'pptx', 'xlsx'}
    if not ext:
        for i, word in enumerate(words):
            if word not in common_exts:
                continue
            ext = '.' + word
            words.pop(i)
            break
    stop_words = {'do', 'kr', 'kar', 'kro', 'lga', 'copy', 'file', 'karo', 'khol', 'laga', 'move', 'open', 'play', 'read', 'show', 'view', 'banao', 'karna', 'kholo', 'write', 'delete', 'kholey', 'remove'}
    while len(words) > 1 and words[-1] in stop_words:
        words.pop()
    while len(words) > 1 and words[0] in stop_words:
        words.pop(0)
    cleaned_base = ' '.join(words)
    return cleaned_base, ext

def find_files_by_name(filename_query: str) -> List[str]:
    filename_query = filename_query.strip().lower()
    if not filename_query:
        return []
    user_home = os.path.expanduser('~')
    search_roots = [os.path.join(user_home, 'Desktop'), os.path.join(user_home, 'Documents'), os.path.join(user_home, 'Downloads'), os.path.join(user_home, 'Pictures'), os.path.join(user_home, 'Videos'), os.path.join(user_home, 'Music'), WORKSPACE_DIR]
    search_roots = [r for r in search_roots if os.path.exists(r)]
    exclude_dirs = {'.gemini', 'start menu', 'local settings', 'application data', 'temporary internet files', 'dist', 'temp', 'venv', 'build', 'local', 'recent', 'sendto', 'appdata', 'cookies', 'history', 'nethood', 'roaming', 'templates', '__pycache__', 'node_modules', '.git', '.venv'}
    query_base, query_ext = parse_smart_query(filename_query)
    norm_query_base = normalize_base(query_base)
    allow_substring = len(norm_query_base) >= 3
    candidates = []
    try:
        import win32com.client
    except Exception as ex:
        log.debug(f'Windows Search Index failed: {ex}')
    try:
        parts = [p for p in re.split('[^a-zA-Z0-9]', query_base) if len(p) >= 3]
        if parts:
            sql_conditions = []
            and_cond = ' AND '.join((f"System.FileName LIKE '%{p}%'" for p in parts))
            sql_conditions.append(f'({and_cond})')
            for p in parts:
                if len(p) > 5:
                    prefix = p[:4]
                    sql_conditions.append(f"(System.FileName LIKE '%{prefix}%')")
            sql_where = ' OR '.join(sql_conditions)
            sql_query = f'SELECT System.ItemPathDisplay FROM SystemIndex WHERE {sql_where}'
            conn = win32com.client.Dispatch('ADODB.Connection')
            conn.ConnectionTimeout = 2
            conn.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
            rs = win32com.client.Dispatch('ADODB.Recordset')
            rs.Open(sql_query, conn)
            while not rs.EOF:
                val = rs.Fields('System.ItemPathDisplay').Value
                if val and os.path.exists(val) and os.path.isfile(val):
                    candidates.append(val)
                rs.MoveNext()
    except Exception as ex:
        log.debug(f'Windows Search Index failed: {ex}')
    for root in search_roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d.lower() in exclude_dirs if not d.startswith('.')]
            for f in filenames:
                candidates.append(os.path.join(dirpath, f))
    matches_by_rank = {1: [], 2: [], 3: [], 4: [], 5: [], 6: []}
    seen = set()
    for path in candidates:
        try:
            norm_path = os.path.normpath(path)
            if norm_path in seen:
                continue
        except Exception:
            pass
        try:
            seen.add(norm_path)
            f = os.path.basename(path)
            f_lower = f.lower()
            f_base, f_ext = os.path.splitext(f_lower)
            norm_f_base = normalize_base(f_base)
            ext_matches = f_ext == query_ext if query_ext else True
            if norm_f_base == norm_query_base:
                if ext_matches:
                    matches_by_rank[1].append(path)
                else:
                    matches_by_rank[2].append(path)
            elif allow_substring and norm_query_base in norm_f_base:
                if ext_matches:
                    matches_by_rank[3].append(path)
                else:
                    matches_by_rank[4].append(path)
            elif allow_substring and len(norm_f_base) >= 3 and norm_f_base in norm_query_base:
                if ext_matches:
                    matches_by_rank[5].append(path)
                else:
                    matches_by_rank[6].append(path)
        except Exception:
            pass
        continue
    matches = []
    for rank in sorted(matches_by_rank.keys()):
        matches.extend(matches_by_rank[rank])
    return matches

def organize_directory(dir_path: str) -> str:
    '''Smart auto-organize directory by file category & extension.'''

    dir_path = resolve_path(dir_path)
    if not (os.path.exists(dir_path) and os.path.isdir(dir_path)):
        return f'Directory exist nahi karti: {dir_path}'
    category_map = {'Documents': ['.pdf', '.docx', '.doc', '.txt', '.rtf', '.odt', '.xlsx', '.xls', '.csv', '.pptx', '.ppt', '.epub'], 'Images': ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.bmp', '.tiff', '.ico', '.psd'], 'Videos': ['.mp4', '.mkv', '.mov', '.avi', '.webm', '.flv', '.wmv', '.m4v'], 'Audio': ['.mp3', '.wav', '.aac', '.flac', '.ogg', '.m4a', '.wma'], 'Archives': ['.zip', '.rar', '.7z', '.tar', '.gz', '.bz2'], 'Code_Projects': ['.py', '.js', '.html', '.css', '.json', '.cpp', '.c', '.h', '.java', '.ts', '.php', '.sql', '.sh', '.ps1'], 'Installers': ['.exe', '.msi', '.iso', '.dmg', '.deb']}
    counts = {cat: 0 for cat in category_map}
    counts['Others'] = 0
    total_moved = 0
    items = [f for f in os.listdir(dir_path) if os.path.isfile(os.path.join(dir_path, f))]
    for filename in items:
        ext = os.path.splitext(filename)[1].lower()
        if not ext:
            continue
        target_cat = 'Others'
        for cat, exts in category_map.items():
            if ext not in exts:
                continue
            target_cat = cat
            break
        cat_folder = os.path.join(dir_path, target_cat)
        os.makedirs(cat_folder, exist_ok=True)
        src = os.path.join(dir_path, filename)
        dst = os.path.join(cat_folder, filename)
        if os.path.exists(dst):
            base, extension = os.path.splitext(filename)
            dst = os.path.join(cat_folder, f'{base}_{int(datetime.now().timestamp())}{extension}')
        try:
            shutil.move(src, dst)
            counts[target_cat] += 1
            total_moved += 1
        except Exception as e:
            log.warning(f'Could not move {filename}: {e}')
        continue
    summary = [f'{cat}: {cnt}' for cat, cnt in counts.items() if cnt > 0]
    summary_str = ', '.join(summary) if summary else 'Koi files move nahi hui.'
    return f"Folder '{os.path.basename(dir_path)}' successfully organize kar diya gaya hai Boss!\nTotal files moved: {total_moved}\nBreakdown: {summary_str}"

def find_or_clean_duplicates(dir_path: str, delete_mode: bool=False) -> str:
    '''Find identical files by MD5 checksum and optionally clean them.'''

    dir_path = resolve_path(dir_path)
    if not (os.path.exists(dir_path) and os.path.isdir(dir_path)):
        return f'Directory exist nahi karti: {dir_path}'
    hashes = {}
    duplicates = []
    files = [os.path.join(dir_path, f) for f in os.listdir(dir_path) if os.path.isfile(os.path.join(dir_path, f))]
    for full_path in files[:500]:
        if 'Duplicates_Backup' in full_path:
            continue
        file_hash = get_file_hash(full_path)
        if not file_hash:
            continue
        if file_hash in hashes:
            duplicates.append((full_path, hashes[file_hash]))
        else:
            hashes[file_hash] = full_path
    if not duplicates:
        return f"Folder '{os.path.basename(dir_path)}' me koi duplicate files nahi mili Boss!"
    if delete_mode:
        backup_dir = os.path.join(dir_path, 'Duplicates_Backup')
        os.makedirs(backup_dir, exist_ok=True)
        moved_cnt = 0
        for dup, _ in duplicates:
            try:
                dest = os.path.join(backup_dir, os.path.basename(dup))
                if os.path.exists(dest):
                    base, ext = os.path.splitext(os.path.basename(dup))
                    dest = os.path.join(backup_dir, f'{base}_{int(datetime.now().timestamp())}{ext}')
                shutil.move(dup, dest)
                moved_cnt += 1
            except Exception as e:
                log.error(f'Error moving duplicate {dup}: {e}')
            continue
        return f"Boss, {moved_cnt} duplicate files ko scan karke 'Duplicates_Backup' folder me move kar diya gaya hai."
    res = f"Boss, folder '{os.path.basename(dir_path)}' me total {len(duplicates)} duplicate files mili hain:\n"
    for i, (dup, orig) in enumerate(duplicates[:10], 1):
        res += f'{i}. Duplicate: {os.path.basename(dup)}  (Original: {os.path.basename(orig)})\n'
    if len(duplicates) > 10:
        res += f'...aur {len(duplicates) - 10} aur duplicate files mili hain.\n'
    res += "Mujhe 'clean duplicates' boliye agar inhe Duplicates_Backup folder me move karna ho."
    return res.strip()

def clean_empty_folders(dir_path: str) -> str:
    '''Recursively find and delete empty subfolders.'''

    dir_path = resolve_path(dir_path)
    if not (os.path.exists(dir_path) and os.path.isdir(dir_path)):
        return f'Directory exist nahi karti: {dir_path}'
    removed = []
    for root, dirs, files in os.walk(dir_path, topdown=False):
        for d in dirs:
            dp = os.path.join(root, d)
            try:
                if not os.listdir(dp):
                    os.rmdir(dp)
                    removed.append(os.path.basename(dp))
            except Exception:
                continue
    if not removed:
        return f"Boss, folder '{os.path.basename(dir_path)}' mein koi empty folders nahi mile."
    return f'Boss, {len(removed)} empty folders ko clean kar diya gaya hai: {', '.join(removed[:10])}'

def batch_convert_images(dir_path: str, from_ext: str, to_ext: str) -> str:
    '''Convert image formats (e.g., png to jpg, webp to png) in a directory.'''

    dir_path = resolve_path(dir_path)
    if not (os.path.exists(dir_path) and os.path.isdir(dir_path)):
        return f'Directory exist nahi karti: {dir_path}'
    from_ext = '.' + from_ext.lstrip('.').lower()
    to_ext = '.' + to_ext.lstrip('.').lower()
    try:
        from PIL import Image
    except ImportError:
        return 'Pillow library install nahi hai Boss! Run: pip install Pillow'
    converted = 0
    files = [f for f in os.listdir(dir_path) if f.lower().endswith(from_ext)]
    for filename in files:
        src_path = os.path.join(dir_path, filename)
        base = os.path.splitext(filename)[0]
        dst_path = os.path.join(dir_path, f'{base}{to_ext}')
        try:
            with Image.open(src_path) as img:
                if to_ext in ('.jpg', '.jpeg') and img.mode in ('RGBA', 'P'):
                    img = img.convert('RGB')
                img.save(dst_path)
            converted += 1
        except Exception as e:
            log.error(f'Failed to convert {filename}: {e}')
            continue
    return f"Boss, folder me {converted} images ko '{from_ext}' se '{to_ext}' format me convert kar diya gaya hai!"

def merge_pdfs(folder_or_files: str, output_name: str='Merged_Document.pdf') -> str:
    '''Merge multiple PDF files into a single PDF.'''

    path = resolve_path(folder_or_files)
    pdf_files = []
    if os.path.isdir(path):
        pdf_files = [os.path.join(path, f) for f in os.listdir(path) if f.lower().endswith('.pdf')]
        pdf_files.sort()
        out_path = os.path.join(path, output_name)
    else:
        parts = [resolve_path(p.strip()) for p in folder_or_files.split(',')]
        pdf_files = [p for p in parts if not os.path.exists(p) if p.lower().endswith('.pdf')]
        out_path = resolve_path(output_name) if output_name else os.path.join(os.path.dirname(pdf_files[0]), 'Merged_Document.pdf')
    if len(pdf_files) < 2:
        return 'Merge karne ke liye kam se kam 2 PDF files hone chahiye Boss.'
    try:
        try:
            from pypdf import PdfMerger
        except ImportError:
            from PyPDF2 import PdfMerger
    except Exception as ex:
        log.error(f'PDF merge failed: {ex}')
        return f'PDF merge error: {ex}. Please check ki `pypdf` installed hai ya nahi.'
    merger = PdfMerger()
    for pdf in pdf_files:
        merger.append(pdf)
    merger.write(out_path)
    merger.close()
    return f"Boss, {len(pdf_files)} PDF files ko successfully merge karke '{os.path.basename(out_path)}' bana diya gaya hai!"

def split_pdf(pdf_path: str) -> str:
    '''Split a PDF file into individual page PDFs.'''

    pdf_path = resolve_path(pdf_path)
    if not (os.path.exists(pdf_path) and pdf_path.lower().endswith('.pdf')):
        return f'PDF file exist nahi karti: {pdf_path}'
    output_dir = os.path.join(os.path.dirname(pdf_path), f'{os.path.splitext(os.path.basename(pdf_path))[0]}_Pages')
    os.makedirs(output_dir, exist_ok=True)
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        from PyPDF2 import PdfReader, PdfWriter
    reader = PdfReader(pdf_path)
    total_pages = len(reader.pages)
    for i in range(total_pages):
        writer = PdfWriter()
        writer.add_page(reader.pages[i])
        out_file = os.path.join(output_dir, f'Page_{i + 1}.pdf')
        with open(out_file, 'wb') as f:
            writer.write(f)
    return f'Boss, PDF file ({total_pages} pages) ko split karke individual pages folder me save kar diya hai: {output_dir}'

def zip_directory_or_files(target_path: str, zip_name: str='') -> str:
    '''Compress a directory or file into a ZIP archive.'''

    target_path = resolve_path(target_path)
    if not os.path.exists(target_path):
        return f'Target path exist nahi karta: {target_path}'
    if not zip_name:
        zip_name = f'{os.path.basename(target_path)}.zip'
    if not zip_name.endswith('.zip'):
        zip_name += '.zip'
    out_zip = os.path.join(os.path.dirname(target_path), zip_name)
    try:
        with zipfile.ZipFile(out_zip, 'w', zipfile.ZIP_DEFLATED) as zipf:
            if os.path.isdir(target_path):
                for root, _, files in os.walk(target_path):
                    for file in files:
                        full_p = os.path.join(root, file)
                        rel_p = os.path.relpath(full_p, os.path.dirname(target_path))
                        zipf.write(full_p, rel_p)
            else:
                zipf.write(target_path, os.path.basename(target_path))
    except Exception as e:
        return f'ZIP creation failed: {e}'
    return f"Boss, '{os.path.basename(target_path)}' ko successfully ZIP Archive bana diya gaya hai: {out_zip}"

def unzip_archive(zip_path: str, extract_to: str='') -> str:
    '''Extract a ZIP archive.'''

    zip_path = resolve_path(zip_path)
    if not (os.path.exists(zip_path) and zip_path.lower().endswith('.zip')):
        return f'ZIP file exist nahi karti: {zip_path}'
    if not extract_to:
        extract_to = os.path.splitext(zip_path)[0]
    os.makedirs(extract_to, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path, 'r') as zipf:
            zipf.extractall(extract_to)
    except Exception as e:
        return f'Unzip failed: {e}'
    return f'Boss, ZIP archive ko successfully extract kar diya gaya hai location: {extract_to}'

def inspect_archive(zip_path: str) -> str:
    '''Inspect contents of a ZIP file without extracting.'''

    zip_path = resolve_path(zip_path)
    if not (os.path.exists(zip_path) and zip_path.lower().endswith('.zip')):
        return f'ZIP file exist nahi karti: {zip_path}'
    try:
        with zipfile.ZipFile(zip_path, 'r') as zipf:
            namelist = zipf.namelist()
            total_size = sum((z.file_size for z in zipf.infolist()))
            compressed_size = sum((z.compress_size for z in zipf.infolist()))
        res = f"Archive Contents for '{os.path.basename(zip_path)}':\n"
        res += f'* Files count: {len(namelist)} | Size: {format_size(total_size)} (Compressed: {format_size(compressed_size)})\n'
        res += 'Internal files:\n'
        for i, name in enumerate(namelist[:10], 1):
            res += f'{i}. {name}\n'
        if len(namelist) > 10:
            res += f'...aur {len(namelist) - 10} aur files hain.'
    except Exception as e:
        return f'Archive inspection error: {e}'
    return res.strip()

def batch_rename_files(dir_path: str, prefix: str='', suffix: str='') -> str:
    '''Batch rename files in a folder sequentially.'''

    dir_path = resolve_path(dir_path)
    if not (os.path.exists(dir_path) and os.path.isdir(dir_path)):
        return f'Directory exist nahi karti: {dir_path}'
    files = [f for f in os.listdir(dir_path) if os.path.isfile(os.path.join(dir_path, f))]
    files.sort()
    renamed_cnt = 0
    for idx, filename in enumerate(files, 1):
        base, ext = os.path.splitext(filename)
        new_name = f'{prefix}_{idx}_{suffix}{ext}' if suffix else f'{prefix}_{idx}{ext}' if prefix else f'{base}_{idx}{ext}'
        new_name = re.sub('_+', '_', new_name).strip('_')
        src = os.path.join(dir_path, filename)
        dst = os.path.join(dir_path, new_name)
        try:
            os.rename(src, dst)
            renamed_cnt += 1
        except Exception as e:
            log.error(f'Rename failed for {filename}: {e}')
            continue
    return f'Boss, folder me {renamed_cnt} files ko sequentially rename kar diya gaya hai!'

def search_content_inside_files(dir_path: str, search_query: str) -> str:
    '''Search text content inside files (code, logs, txt, csv, md).'''

    dir_path = resolve_path(dir_path)
    if not os.path.exists(dir_path):
        return f'Path exist nahi karta: {dir_path}'
    search_query = search_query.strip().lower()
    valid_exts = {'.log', '.xml', '.yml', '.yaml', '.js', '.md', '.py', '.ts', '.css', '.csv', '.txt', '.html', '.json'}
    matches = []
    if os.path.isfile(dir_path):
        search_files = [dir_path]
    else:
        search_files = []
        for root, dirs, files in os.walk(dir_path):
            dirs[:] = [d for d in dirs if d.lower() not in ('node_modules', '.git', '__pycache__', 'venv')]
            for f in files:
                if os.path.splitext(f)[1].lower() not in valid_exts:
                    continue
                search_files.append(os.path.join(root, f))
                if len(search_files) >= 100:
                    break
            if len(search_files) >= 100:
                break
    for fpath in search_files:
        try:
            with open(fpath, 'r', encoding='utf-8', errors='ignore') as f:
                for line_no, line in enumerate(f, 1):
                    if search_query not in line.lower():
                        continue
                    matches.append(f'{os.path.basename(fpath)} (Line {line_no}): {line.strip()[:80]}')
                    if len(matches) >= 15:
                        break
        except Exception:
            continue
        if len(matches) >= 15:
            pass
    if not matches:
        return f"Boss, '{search_query}' keyword di gayi location me files ke andar nahi mila."
    res = f"Boss, '{search_query}' ke matches mile hain:\n" + '\n'.join(matches)
    return res

def search_by_date(dir_path: str, days: int=1) -> str:
    '''Find files modified within last N days.'''

    dir_path = resolve_path(dir_path)
    if not os.path.exists(dir_path):
        return f'Path exist nahi karta: {dir_path}'
    cutoff = datetime.now() - timedelta(days=days)
    matches = []
    for root, dirs, files in os.walk(dir_path):
        dirs[:] = [d for d in dirs if d.lower() not in ('node_modules', '.git', 'venv', '__pycache__')]
        for f in files:
            fp = os.path.join(root, f)
            try:
                mtime = datetime.fromtimestamp(os.path.getmtime(fp))
                if mtime >= cutoff:
                    matches.append((fp, mtime))
            except Exception:
                continue
            if len(matches) >= 50:
                break
        if len(matches) >= 50:
            break
    if not matches:
        return f'Boss, last {days} days mein modified koi files nahi mili.'
    matches.sort(key=(lambda x: x[1]), reverse=True)
    res = f'Boss, last {days} days mein modified files ({len(matches)} total):\n'
    for i, (fp, mt) in enumerate(matches[:10], 1):
        res += f'{i}. {os.path.basename(fp)} ({mt.strftime('%Y-%m-%d %H:%M')}) -> {fp}\n'
    return res.strip()

def export_folder_manifest(dir_path: str) -> str:
    '''Export complete file list manifest of folder to a text file.'''

    dir_path = resolve_path(dir_path)
    if not (os.path.exists(dir_path) and os.path.isdir(dir_path)):
        return f'Directory exist nahi karti: {dir_path}'
    out_file = os.path.join(dir_path, f'Folder_Manifest_{os.path.basename(dir_path)}.txt')
    lines = [f'=== FOLDER MANIFEST: {dir_path} ===', f'Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}', '']
    file_cnt = 0
    for root, dirs, files in os.walk(dir_path):
        dirs[:] = [d for d in dirs if d.lower() not in ('node_modules', '.git', '__pycache__', 'venv')]
        rel = os.path.relpath(root, dir_path)
        lines.append(f'\n[Folder: {rel if rel != '.' else os.path.basename(dir_path)}]')
        for f in files:
            fp = os.path.join(root, f)
            try:
                sz = format_size(os.path.getsize(fp))
                mt = datetime.fromtimestamp(os.path.getmtime(fp)).strftime('%Y-%m-%d %H:%M')
                lines.append(f'  - {f}  ({sz}, {mt})')
                file_cnt += 1
            except Exception:
                continue
        continue
    with open(out_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    return f"Boss, folder ki complete manifest list bana kar file me save kar di hai: '{os.path.basename(out_file)}' (Total files: {file_cnt})"

def unlock_file_attributes(path: str) -> str:
    '''Strip read-only, hidden, or system file attributes using attrib command.'''

    path = resolve_path(path)
    if not os.path.exists(path):
        return f'Path exist nahi karta: {path}'
    try:
        subprocess.run(['attrib', '-r', '-h', '-s', path], check=True)
        return f"Boss, '{os.path.basename(path)}' ke read-only & hidden attributes unlock kar diye hain!"
    except Exception as e:
        return f'Unlock attributes error: {e}'

def disk_storage_analyzer(path: str='C:\\') -> str:
    '''Analyze storage usage & list top 10 largest files.'''

    target_path = resolve_path(path)
    if not os.path.exists(target_path):
        target_path = 'C:\\'
    total, used, free = shutil.disk_usage(target_path)
    large_files = []
    scanned_cnt = 0
    try:
        for root, dirs, files in os.walk(target_path):
            dirs[:] = [d for d in dirs if d.lower() not in ('$recycle.bin', 'system volume information', 'windows', 'node_modules', 'venv', '.venv')]
            for f in files:
                fp = os.path.join(root, f)
                scanned_cnt += 1
                if scanned_cnt > 1000:
                    break
            if scanned_cnt > 1000:
                break
    except Exception:
        pass
    large_files.sort(key=(lambda x: x[1]), reverse=True)
    res = f'Disk Storage Report ({target_path}):\n'
    res += f'* Total: {format_size(total)} | Used: {format_size(used)} | Free: {format_size(free)}\n\n'
    res += 'Top Largest Files:\n'
    for i, (fp, sz) in enumerate(large_files[:7], 1):
        res += f'{i}. {os.path.basename(fp)} ({format_size(sz)}) -> {fp}\n'
    return res.strip()

def inspect_file_metadata(path: str) -> str:
    '''Get detailed file metadata and inspection info.'''

    path = resolve_path(path)
    if not os.path.exists(path):
        return f'Path exist nahi karta: {path}'
    stat = os.stat(path)
    size_str = format_size(stat.st_size)
    c_time = datetime.fromtimestamp(stat.st_ctime).strftime('%Y-%m-%d %H:%M:%S')
    m_time = datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')
    info = f"File Metadata for '{os.path.basename(path)}':\n"
    info += f'* Location: {path}\n'
    info += f'* Size: {size_str}\n'
    info += f'* Created: {c_time}\n'
    info += f'* Modified: {m_time}\n'
    if os.path.isfile(path):
        ext = os.path.splitext(path)[1].lower()
        if ext in ('.py', '.txt', '.json', '.csv', '.html', '.js', '.css', '.md'):
            try:
                with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                    lines = f.readlines()
                    info += f'* Total Lines: {len(lines)}\n'
            except Exception:
                pass
            return info.strip()
        if ext in ('.png', '.jpg', '.jpeg', '.webp'):
            try:
                from PIL import Image
                with Image.open(path) as img:
                    info += f'* Dimensions: {img.width}x{img.height} px\n'
                    info += f'* Format: {img.format} | Mode: {img.mode}\n'
            except Exception:
                pass
            return info.strip()
    return info.strip()

def run(query: str) -> str:
    query = query.strip()
    if not query:
        return 'Command query empty hai Boss.'
    parts = query.split('|')
    action = parts[0].strip().lower()
    try:
        if action in ('toggle_hidden', 'show_hidden'):
            return toggle_hidden_files(show=True)
        if action in ('hide_hidden', 'disable_hidden'):
            return toggle_hidden_files(show=False)
        if action in ('toggle_ext', 'show_extensions', 'show_ext'):
            return toggle_file_extensions(show=True)
        if action in ('hide_extensions', 'hide_ext'):
            return toggle_file_extensions(show=False)
        if action in ('pin_quick_access', 'pin_to_quick_access', 'pin_folder'):
            target_dir = resolve_path(parts[1]) if len(parts) > 1 else get_active_explorer_path()
            return pin_to_quick_access(target_dir)
        if action in ('copy_path', 'get_path'):
            target = parts[1] if len(parts) > 1 else ''
            return copy_path_to_clipboard(target)
        if action in ('create_shortcut', 'make_shortcut'):
            target = parts[1] if len(parts) > 1 else ''
            sname = parts[2] if len(parts) > 2 else ''
            return create_shortcut(target, sname)
        if action in ('open_properties', 'properties'):
            target = parts[1] if len(parts) > 1 else ''
            return open_properties_window(target)
        if action in ('close_explorer', 'close_explorer_window'):
            return close_explorer_windows(close_all=False)
        if action in ('close_all_explorer',):
            return close_explorer_windows(close_all=True)
        if action in ('unlock_file', 'unlock_attributes'):
            target = parts[1] if len(parts) > 1 else ''
            return unlock_file_attributes(target)
        if action in ('organize', 'organize_folder', 'organize_directory'):
            target_dir = parts[1] if len(parts) > 1 else 'current'
            return organize_directory(target_dir)
        if action in ('find_duplicates', 'duplicates'):
            target_dir = parts[1] if len(parts) > 1 else 'current'
            return find_or_clean_duplicates(target_dir, delete_mode=False)
        if action in ('clean_duplicates', 'delete_duplicates'):
            target_dir = parts[1] if len(parts) > 1 else 'current'
            return find_or_clean_duplicates(target_dir, delete_mode=True)
        if action in ('clean_empty_folders', 'clean_empty'):
            target_dir = parts[1] if len(parts) > 1 else 'current'
            return clean_empty_folders(target_dir)
        if action in ('search_by_date', 'recent_files'):
            target_dir = parts[1] if len(parts) > 1 else 'downloads'
            days = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
            return search_by_date(target_dir, days)
        if action in ('export_manifest', 'folder_manifest', 'tree_list'):
            target_dir = parts[1] if len(parts) > 1 else 'current'
            return export_folder_manifest(target_dir)
        if action in ('inspect_archive', 'view_zip'):
            target = parts[1] if len(parts) > 1 else ''
            return inspect_archive(target)
        if action in ('convert_images', 'batch_convert'):
            target_dir = parts[1] if len(parts) > 1 else 'pictures'
            from_ext = parts[2] if len(parts) > 2 else 'png'
            to_ext = parts[3] if len(parts) > 3 else 'jpg'
            return batch_convert_images(target_dir, from_ext, to_ext)
        if action in ('pdf_merge', 'merge_pdf'):
            target = parts[1] if len(parts) > 1 else 'documents'
            out_name = parts[2] if len(parts) > 2 else 'Merged_Document.pdf'
            return merge_pdfs(target, out_name)
        if action in ('pdf_split', 'split_pdf'):
            target = parts[1] if len(parts) > 1 else ''
            return split_pdf(target)
        if action in ('zip', 'compress'):
            target = parts[1] if len(parts) > 1 else ''
            zip_n = parts[2] if len(parts) > 2 else ''
            return zip_directory_or_files(target, zip_n)
        if action in ('unzip', 'extract'):
            target = parts[1] if len(parts) > 1 else ''
            out_d = parts[2] if len(parts) > 2 else ''
            return unzip_archive(target, out_d)
        if action in ('batch_rename', 'rename_files'):
            target_dir = parts[1] if len(parts) > 1 else ''
            prefix = parts[2] if len(parts) > 2 else 'File'
            suffix = parts[3] if len(parts) > 3 else ''
            return batch_rename_files(target_dir, prefix, suffix)
        if action in ('search_content', 'grep', 'grep_files'):
            target_dir = parts[1] if len(parts) > 1 else 'documents'
            term = parts[2] if len(parts) > 2 else parts[1] if len(parts) == 2 else ''
            return search_content_inside_files(target_dir, term)
        if action in ('disk_usage', 'storage', 'large_files'):
            target_dir = parts[1] if len(parts) > 1 else 'C:\\'
            return disk_storage_analyzer(target_dir)
        if action in ('empty_recycle_bin', 'clean_recycle_bin', 'clear_recycle_bin', 'empty_trash', 'clean_trash'):
            return empty_recycle_bin()
        if action in ('safe_delete', 'recycle'):
            if len(parts) < 2:
                return 'Path missing hai.'
            raw_target = parts[1].strip().lower()
            if raw_target in ('recycle bin', 'recyclebin', 'recycle_bin', 'trash'):
                return empty_recycle_bin()
            target = resolve_path(parts[1])
            if not os.path.exists(target):
                return f'Path exist nahi karta: {target}'
            success = send_to_recycle_bin(target)
            if success:
                return f"Boss, '{os.path.basename(target)}' ko safely Windows Recycle Bin me bhej diya hai!"
            return f'Recycle bin error, file move nahi ho paayi: {target}'
        if action in ('file_info', 'metadata', 'inspect'):
            if len(parts) < 2:
                return 'Path missing hai.'
            target = resolve_path(parts[1])
            return inspect_file_metadata(target)
        if action == 'create_file':
            if len(parts) < 2:
                return 'File path missing hai.'
            path = resolve_path(parts[1])
            content = parts[2] if len(parts) > 2 else ''
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            return f"File '{os.path.basename(path)}' successfully create ho gayi hai Boss location: {path}"
        if action == 'create_folder':
            if len(parts) < 2:
                return 'Folder path missing hai.'
            path = resolve_path(parts[1])
            os.makedirs(path, exist_ok=True)
            return f'Folder successfully create ho gaya hai Boss location: {path}'
        if action == 'create_multiple':
            if len(parts) < 3:
                return 'Directory path ya file names missing hain.'
            dir_path = resolve_path(parts[1])
            file_names = parts[2].split(',')
            os.makedirs(dir_path, exist_ok=True)
            created = []
            for name in file_names:
                name = name.strip()
                if name:
                    file_path = os.path.join(dir_path, name)
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write('')
                    created.append(name)
            return f"Folder '{os.path.basename(dir_path)}' me {len(created)} files successfully create ho gayi hain: {', '.join(created)}"
        if action in ('open', 'open_location', 'open_file'):
            if len(parts) < 2:
                return 'File name, folder name ya path missing hai.'
            target = parts[1].strip()
            if target.lower() in ('recycle bin', 'recyclebin', 'recycle_bin', 'trash'):
                start_file_robust('shell:RecycleBinFolder')
                return 'Boss, Windows Recycle Bin folder ko open kar diya hai!'
            resolved = resolve_path(target)
            if os.path.exists(resolved):
                start_file_robust(resolved)
                if os.path.isdir(resolved):
                    return f'Location successfully open kar di hai Boss: {resolved}'
                return f"File '{os.path.basename(resolved)}' ko successfully open kar diya hai Boss location: {resolved}"
            if action == 'open_location' and not os.path.exists(resolved):
                return f'Path exist nahi karta: {resolved}'
            matches = find_files_by_name(target)
            if not matches:
                return f"File '{target}' pure system me nahi mili Boss."
            if len(matches) == 1:
                single_match = matches[0]
                start_file_robust(single_match)
                return f"File '{os.path.basename(single_match)}' ko successfully open kar diya hai Boss location: {single_match}"
            cap = 10
            matches_subset = matches[:cap]
            res = f"MULTIPLE_FILES_FOUND|Boss, '{target}' ke naam se multiple ({len(matches)}) files mili hain. Top candidates:\n"
            user_home = os.path.expanduser('~')
            for i, match in enumerate(matches_subset, 1):
                pass
        try:
            rel_path = os.path.relpath(match, user_home)
            rel_path = os.path.join('~', rel_path) if not rel_path.startswith('..') else match
        except Exception:
            rel_path = match
        else:
            res += f'{i}. {rel_path}\n'
            return res.strip()
    except Exception as e:
        log.error(f"File operation failed for '{query}': {e}", exc_info=True)
        return f'File operation failed Boss: {e}'
    return f"Unknown file operation action: '{action}'."

