'''
core/task_orchestrator/tool_catalog.py — Registered Tool Whitelist, Schemas, and Adapters.
Grounds Gemini in existing tool definitions, enforces argument schemas, maps aliases,
and formats commands for execution by ToolRegistry.handle_tool.
'''

from typing import (Dict, List, Optional, Any, Tuple, Callable)
import re
import logging
from pydantic import BaseModel, Field
from core.task_orchestrator.models import (RiskLevel, TaskStep, TaskPlan)
log = logging.getLogger('Core.TaskOrchestrator.ToolCatalog')

class ToolParameter(BaseModel):
    name: str
    type: str
    required: bool = False
    default: Optional[Any] = None
    description: str = ''
    allowed_values: Optional[List[str]] = None

class ToolDefinition(BaseModel):
    name: str
    aliases: List[str] = Field(default_factory=list)
    description: str
    parameters: List[ToolParameter] = Field(default_factory=list)
    expected_output: str
    risk_level: RiskLevel = RiskLevel.LOW
    is_state_changing: bool = True
    is_destructive: bool = False
    requires_confirmation: bool = False
    confirmation_prompt: Optional[str] = None

TOOL_DEFINITIONS: Dict[str, ToolDefinition] = {'show_desktop': ToolDefinition(name='show_desktop', aliases=['desktop_control', 'minimize_windows', 'desktop_view'], description='Minimizes all active windows to make the Windows desktop visible.', parameters=[ToolParameter(name='action', type='string', required=False, default='show', description="Action to perform: 'show'", allowed_values=['show'])], expected_output='Confirmation that desktop is visible.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'desktop': ToolDefinition(name='desktop', aliases=['window_control', 'window_manager'], description='Controls active desktop windows: maximize, minimize, restore, align to side, or tile side by side.', parameters=[ToolParameter(name='action', type='string', required=True, description="Action: 'maximize', 'minimize', 'restore', 'align', 'tile_side_by_side', 'show'", allowed_values=['maximize', 'minimize', 'restore', 'align', 'tile_side_by_side', 'show']), ToolParameter(name='app_name', type='string', required=False, description="Application or window title name, e.g., 'chrome', 'notepad'"), ToolParameter(name='position', type='string', required=False, description="Alignment position: 'left', 'right', 'top', 'bottom'", allowed_values=['left', 'right', 'top', 'bottom']), ToolParameter(name='app1', type='string', required=False, description='First app name for side-by-side tiling'), ToolParameter(name='app2', type='string', required=False, description='Second app name for side-by-side tiling')], expected_output='Confirmation of window state change.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'take_screenshot': ToolDefinition(name='take_screenshot', aliases=['screenshot', 'screen_short', 'capture_screen', 'screen_capture'], description='Captures a full-resolution screenshot of the Windows screen and saves it as an image file on disk.', parameters=[], expected_output='Image file URL confirming screenshot capture, e.g., [IMAGE:file:///.../screenshot_123.png]', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'open_app': ToolDefinition(name='open_app', aliases=['app', 'launch_app', 'start_app'], description="Launches an installed Windows application by name, such as 'chrome', 'notepad', 'vscode', 'spotify', 'calculator', 'cmd', 'edge'.", parameters=[ToolParameter(name='app_name', type='string', required=True, description="Name of application to launch (e.g. 'chrome', 'notepad', 'vscode')")], expected_output='Confirmation that the requested application has been launched.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'search': ToolDefinition(name='search', aliases=['edge_search', 'google_search', 'web_search'], description="Performs a web search using the user's browser.", parameters=[ToolParameter(name='query', type='string', required=True, description='Search query string')], expected_output='Browser opened with search results for the given query.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'volume': ToolDefinition(name='volume', aliases=['volume_control', 'sound'], description='Controls Windows master audio volume: set percentage level, increase, decrease, mute, unmute, or get status.', parameters=[ToolParameter(name='action', type='string', required=False, default='set', description="Action: 'set', 'up', 'down', 'mute', 'unmute', 'get'", allowed_values=['set', 'up', 'down', 'mute', 'unmute', 'get', 'status']), ToolParameter(name='level', type='integer', required=False, description='Volume level percentage (0 to 100)')], expected_output='Confirmation of new volume percentage or mute state.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'brightness': ToolDefinition(name='brightness', aliases=['screen_brightness'], description='Sets the screen display brightness level.', parameters=[ToolParameter(name='level', type='integer', required=True, description='Brightness percentage (0 to 100)')], expected_output='Confirmation of new brightness level.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'lock_pc': ToolDefinition(name='lock_pc', aliases=['lock', 'lock_workstation', 'lock_system'], description='Locks the Windows workstation instantly.', parameters=[], expected_output='Workstation locked.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'power': ToolDefinition(name='power', aliases=['system_power'], description='Performs Windows power operations: shutdown, restart, sleep, or cancel.', parameters=[ToolParameter(name='action', type='string', required=True, description="Power action: 'shutdown', 'restart', 'sleep', 'cancel'", allowed_values=['shutdown', 'restart', 'sleep', 'cancel'])], expected_output='Power operation scheduled or executed.', risk_level=RiskLevel.HIGH, is_state_changing=True, is_destructive=True, requires_confirmation=True, confirmation_prompt='Are you sure you want to shut down or restart your computer?'), 'email': ToolDefinition(name='email', aliases=['gmail', 'inbox'], description="Reads or sends emails through the user's configured email account.", parameters=[ToolParameter(name='action', type='string', required=True, description="'show' to view inbox dashboard, 'send' to dispatch email, 'read' for single email", allowed_values=['show', 'send', 'read']), ToolParameter(name='to', type='string', required=False, description='Recipient email address'), ToolParameter(name='subject', type='string', required=False, description='Subject line of the email'), ToolParameter(name='message', type='string', required=False, description='Body content of the email'), ToolParameter(name='uid', type='string', required=False, description='Email UID for reading specific email')], expected_output='Email status or message dispatch confirmation.', risk_level=RiskLevel.MEDIUM, is_state_changing=True, is_destructive=False, requires_confirmation=False), 'whatsapp': ToolDefinition(name='whatsapp', aliases=['whatsapp_messaging'], description='Interacts with WhatsApp desktop: open, search contact, open chat, send message, or call.', parameters=[ToolParameter(name='action', type='string', required=True, description="Action: 'open', 'search', 'open_chat', 'send', 'call', 'video_call', 'schedule'", allowed_values=['open', 'search', 'open_chat', 'send', 'call', 'video_call', 'schedule']), ToolParameter(name='contact', type='string', required=False, description='Contact name or phone number'), ToolParameter(name='message', type='string', required=False, description='Message text to send'), ToolParameter(name='time', type='string', required=False, description="Scheduled time expression if action is 'schedule'")], expected_output='WhatsApp action completed confirmation.', risk_level=RiskLevel.MEDIUM, is_state_changing=True, is_destructive=False), 'youtube': ToolDefinition(name='youtube', aliases=['play_youtube'], description='Searches YouTube and plays the top relevant video.', parameters=[ToolParameter(name='query', type='string', required=True, description='Search terms or song/video title')], expected_output='YouTube video playback started.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'spotify': ToolDefinition(name='spotify', aliases=['music'], description='Controls Spotify playback: play, pause, next, previous.', parameters=[ToolParameter(name='action', type='string', required=True, description="'play', 'pause', 'next', 'previous', 'status'", allowed_values=['play', 'pause', 'next', 'previous', 'status']), ToolParameter(name='query', type='string', required=False, description="Track or playlist name when action is 'play'")], expected_output='Spotify playback command executed.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'reminder': ToolDefinition(name='reminder', aliases=['remind_me'], description='Sets, lists, or cancels user reminders.', parameters=[ToolParameter(name='action', type='string', required=False, default='set', description="'set', 'list', 'delete'", allowed_values=['set', 'list', 'delete']), ToolParameter(name='time', type='string', required=False, description="Time expression, e.g. '10m', '5:00 PM', 'tomorrow at 9am'"), ToolParameter(name='task', type='string', required=False, description='Description of the task to be reminded about'), ToolParameter(name='id', type='string', required=False, description='Reminder ID to delete')], expected_output='Reminder scheduled or list of reminders.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'schedule': ToolDefinition(name='schedule', aliases=['scheduler'], description='Schedules a system command or tool execution at a future time.', parameters=[ToolParameter(name='action', type='string', required=False, default='set', description="'set', 'list', 'cancel'", allowed_values=['set', 'list', 'cancel']), ToolParameter(name='time', type='string', required=False, description="Time string, e.g. '18:00'"), ToolParameter(name='command', type='string', required=False, description='Tool command to run')], expected_output='Task scheduled.', risk_level=RiskLevel.MEDIUM, is_state_changing=True, is_destructive=False), 'write_in_notepad': ToolDefinition(name='write_in_notepad', aliases=['notepad_write', 'save_note_file'], description='Creates a new Notepad document and writes specified text content into it.', parameters=[ToolParameter(name='content', type='string', required=True, description='Text body to write into Notepad'), ToolParameter(name='title', type='string', required=False, default='Note', description='Title or file name')], expected_output='Notepad launched with content written.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'briefing': ToolDefinition(name='briefing', aliases=['daily_briefing', 'quick_briefing'], description='Fetches live daily intelligence briefing: weather, news headlines, reminders, and system diagnostics.', parameters=[ToolParameter(name='action', type='string', required=False, default='full', description="'full' or 'quick'", allowed_values=['full', 'quick'])], expected_output='Consolidated briefing data string.', risk_level=RiskLevel.LOW, is_state_changing=False, is_destructive=False), 'pdf_reader': ToolDefinition(name='pdf_reader', aliases=['read_pdf'], description='Reads and extracts text from a PDF document in Downloads or specified directory.', parameters=[ToolParameter(name='query', type='string', required=True, description='PDF file name or search query inside PDF')], expected_output='Extracted text content from the PDF.', risk_level=RiskLevel.LOW, is_state_changing=False, is_destructive=False), 'process': ToolDefinition(name='process', aliases=['process_manager', 'task_manager_tool'], description='Lists running processes or closes an application process by name.', parameters=[ToolParameter(name='action', type='string', required=True, description="'list', 'close', 'find'", allowed_values=['list', 'close', 'find']), ToolParameter(name='process_name', type='string', required=False, description="Process or application name to close, e.g. 'chrome'")], expected_output='Process list or termination status.', risk_level=RiskLevel.MEDIUM, is_state_changing=True, is_destructive=False), 'code_agent': ToolDefinition(name='code_agent', aliases=['coding_assistant'], description='Fixes code errors, explains code, or scaffolds projects.', parameters=[ToolParameter(name='action', type='string', required=True, description="'fix', 'create', 'explain'", allowed_values=['fix', 'create', 'explain']), ToolParameter(name='description', type='string', required=False, description='Context or description of the code task')], expected_output='Code fix or project creation output.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'virus_scan': ToolDefinition(name='virus_scan', aliases=['antivirus', 'security_scan'], description='Runs a Windows Defender quick scan on the computer.', parameters=[], expected_output='Scan initiation confirmation.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'user_choice': ToolDefinition(name='user_choice', aliases=['preferences', 'user_profile'], description='Reads or sets user preferences (e.g., honorific address term).', parameters=[ToolParameter(name='action', type='string', required=False, default='get', description="'get' or 'set'", allowed_values=['get', 'set']), ToolParameter(name='key', type='string', required=False, description="Preference key (e.g. 'address_term')"), ToolParameter(name='value', type='string', required=False, description='New preference value')], expected_output='Preference value confirmation.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'computer_agent': ToolDefinition(name='computer_agent', aliases=['agent'], description='General-purpose low-level computer-use agent that operates mouse and keyboard for arbitrary complex multi-step UI goals.', parameters=[ToolParameter(name='goal', type='string', required=True, description='Natural language goal to accomplish on the computer')], expected_output='Report of completed multi-step computer interaction.', risk_level=RiskLevel.MEDIUM, is_state_changing=True, is_destructive=False), 'click': ToolDefinition(name='click', aliases=['mouse_click', 'click_element', 'left_click', 'right_click', 'rightclick', 'double_click', 'doubleclick'], description='Clicks at screen coordinates (x, y) or finds and clicks visible text/buttons on screen via native OCR. Supports occurrence disambiguation (e.g. occurrence=2 for 2nd match) and spatial proximity (near_x, near_y).', parameters=[ToolParameter(name='action', type='string', required=False, default='single', description="Click action: 'single', 'double', or 'right'", allowed_values=['single', 'double', 'right']), ToolParameter(name='x', type='integer', required=False, description='Physical/logical screen X coordinate'), ToolParameter(name='y', type='integer', required=False, description='Physical/logical screen Y coordinate'), ToolParameter(name='target_text', type='string', required=False, description='Visible UI button or text label to locate and click'), ToolParameter(name='occurrence', type='integer', required=False, default=1, description='Occurrence index when multiple identical texts appear on screen (1 for first, 2 for second, -1 for last)'), ToolParameter(name='near_x', type='integer', required=False, description='Reference X coordinate to pick closest match among multiple identical texts'), ToolParameter(name='near_y', type='integer', required=False, description='Reference Y coordinate to pick closest match among multiple identical texts'), ToolParameter(name='context', type='string', required=False, description='Context word on the same line to disambiguate identical texts')], expected_output='Confirmation of mouse click at target location.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'drag': ToolDefinition(name='drag', aliases=['mouse_drag', 'drag_and_drop', 'drag_drop'], description='Drags an item or cursor from start coordinates or visible label to end coordinates or visible destination label.', parameters=[ToolParameter(name='start_x', type='integer', required=False, description='Drag start X coordinate'), ToolParameter(name='start_y', type='integer', required=False, description='Drag start Y coordinate'), ToolParameter(name='end_x', type='integer', required=False, description='Drag end X coordinate'), ToolParameter(name='end_y', type='integer', required=False, description='Drag end Y coordinate'), ToolParameter(name='start_target', type='string', required=False, description='Start UI element or text label to drag from'), ToolParameter(name='end_target', type='string', required=False, description='End UI element or text label to drop onto'), ToolParameter(name='duration', type='float', required=False, default=0.5, description='Drag motion duration in seconds')], expected_output='Confirmation that drag operation completed.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'mouse': ToolDefinition(name='mouse', aliases=['mouse_control', 'cursor'], description='Performs mouse actions: click, double_click, right_click, move, drag, or scroll. Supports occurrence disambiguation and spatial proximity for duplicate text targets.', parameters=[ToolParameter(name='operation', type='string', required=True, description="Operation: 'click', 'double_click', 'right_click', 'move', 'drag', 'scroll'", allowed_values=['click', 'double_click', 'right_click', 'move', 'drag', 'scroll']), ToolParameter(name='x', type='integer', required=False, description='Screen X coordinate'), ToolParameter(name='y', type='integer', required=False, description='Screen Y coordinate'), ToolParameter(name='start_x', type='integer', required=False, description='Drag start X coordinate'), ToolParameter(name='start_y', type='integer', required=False, description='Drag start Y coordinate'), ToolParameter(name='end_x', type='integer', required=False, description='Drag end X coordinate'), ToolParameter(name='end_y', type='integer', required=False, description='Drag end Y coordinate'), ToolParameter(name='start_target', type='string', required=False, description='Drag start element label'), ToolParameter(name='end_target', type='string', required=False, description='Drag end element label'), ToolParameter(name='direction', type='string', required=False, description="Scroll direction: 'up' or 'down'", allowed_values=['up', 'down']), ToolParameter(name='amount', type='integer', required=False, description='Scroll amount units'), ToolParameter(name='target_text', type='string', required=False, description='Visible target text to click'), ToolParameter(name='occurrence', type='integer', required=False, default=1, description='Occurrence index for duplicate text targets (1, 2, -1)'), ToolParameter(name='near_x', type='integer', required=False, description='Reference X coordinate for spatial proximity selection'), ToolParameter(name='near_y', type='integer', required=False, description='Reference Y coordinate for spatial proximity selection'), ToolParameter(name='context', type='string', required=False, description='Context word to disambiguate duplicate texts')], expected_output='Confirmation that mouse operation completed.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'press_key': ToolDefinition(name='press_key', aliases=['key', 'key_press', 'hotkey'], description="Simulates keypresses, shortcuts, or hotkeys (e.g. 'ctrl+a', 'enter', 'ctrl+x', 'ctrl+v', 'win+r', 'esc').", parameters=[ToolParameter(name='key', type='string', required=True, description="Key or key combination to press (e.g. 'ctrl+c', 'enter', 'ctrl+v', 'win+r')"), ToolParameter(name='repeat', type='integer', required=False, default=1, description='Number of times to repeat the keypress')], expected_output='Confirmation that keypress was simulated.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'keyboard': ToolDefinition(name='keyboard', aliases=['keyboard_control'], description='Performs keyboard actions: type text, press key, or trigger hotkey combinations.', parameters=[ToolParameter(name='operation', type='string', required=True, description="Operation: 'type', 'press_key', or 'hotkey'", allowed_values=['type', 'press_key', 'hotkey']), ToolParameter(name='text', type='string', required=False, description='Text string to type'), ToolParameter(name='key', type='string', required=False, description='Key or key combination to press'), ToolParameter(name='repeat', type='integer', required=False, default=1, description='Repeat count for keypress')], expected_output='Confirmation that keyboard operation completed.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'type': ToolDefinition(name='type', aliases=['type_text', 'keyboard_type'], description='Types text into the active focused field or window using clipboard simulation.', parameters=[ToolParameter(name='text', type='string', required=True, description='Text string to type'), ToolParameter(name='use_clipboard', type='boolean', required=False, default=True, description='Whether to use clipboard paste for fast reliable entry')], expected_output='Confirmation that text was typed.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'scroll': ToolDefinition(name='scroll', aliases=['mouse_scroll', 'scroll_window'], description='Scrolls mouse wheel up or down on the active window.', parameters=[ToolParameter(name='direction', type='string', required=True, description="Scroll direction: 'up' or 'down'", allowed_values=['up', 'down']), ToolParameter(name='amount', type='integer', required=False, description='Scroll distance amount')], expected_output='Confirmation of mouse scroll.', risk_level=RiskLevel.LOW, is_state_changing=True, is_destructive=False), 'read_screen': ToolDefinition(name='read_screen', aliases=['screen_read', 'analyze_screen'], description='Reads visible text and elements from the active screen or window using OCR.', parameters=[ToolParameter(name='query', type='string', required=False, default='all', description='Specific text or element to inspect')], expected_output='Extracted text and visual summary of screen content.', risk_level=RiskLevel.LOW, is_state_changing=False, is_destructive=False), 'file_op': ToolDefinition(name='file_op', aliases=['file_operation', 'manage_file'], description='Performs safe filesystem operations: list, check existence, copy, move/cut, or delete files.', parameters=[ToolParameter(name='action', type='string', required=True, description="Action: 'list', 'exists', 'move', 'copy', 'delete', 'create_dir', 'cut'", allowed_values=['list', 'exists', 'move', 'copy', 'delete', 'create_dir', 'cut']), ToolParameter(name='path', type='string', required=False, description='Source file or directory path'), ToolParameter(name='destination', type='string', required=False, description='Destination file or directory path')], expected_output='Confirmation of file operation.', risk_level=RiskLevel.MEDIUM, is_state_changing=True, is_destructive=False), 'list_windows': ToolDefinition(name='list_windows', aliases=['active_windows', 'get_windows', 'window_list', 'windows'], description='Inspects and lists all currently open, active, and visible desktop windows and applications. Returns total window count, active/foreground window, process names (.exe), and screen bounds.', parameters=[ToolParameter(name='query', type='string', required=False, default='all', description="Filter query: 'all', 'active' (for foreground window), 'count', or application name to search (e.g. 'capcut', 'chrome')")], expected_output='List of active windows with count, titles, process names, and foreground status.', risk_level=RiskLevel.LOW, is_state_changing=False, is_destructive=False)}
_ALIAS_TO_CANONICAL: Dict[str, str] = {}
for canonical_name, defn in TOOL_DEFINITIONS.items():
    _ALIAS_TO_CANONICAL[canonical_name.lower()] = canonical_name
    for alias in defn.aliases:
        _ALIAS_TO_CANONICAL[alias.lower()] = canonical_name

def resolve_canonical_tool_name(name_or_alias: str) -> Optional[str]:
    '''Resolves tool name or alias to its canonical registered tool name.'''

    clean = str(name_or_alias or '').strip().lower()
    if clean in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[clean]
    for delim in (':', '|'):
        if delim in clean:
            pfx = clean.split(delim, 1)[0].strip()
            if pfx in _ALIAS_TO_CANONICAL:
                return _ALIAS_TO_CANONICAL[pfx]

def is_tool_registered(name_or_alias: str) -> bool:
    '''Checks if a tool name or alias exists in the registered tool whitelist.'''

    return resolve_canonical_tool_name(name_or_alias) is not None

def get_tool_definition(name_or_alias: str) -> Optional[ToolDefinition]:
    '''Retrieves the ToolDefinition for a tool name or alias.'''

    c_name = resolve_canonical_tool_name(name_or_alias)
    if c_name:
        return TOOL_DEFINITIONS.get(c_name)

def format_tool_command(tool_name: str, arguments: Dict[str, Any]) -> str:
    '''
    Adapts structured tool name and dictionary arguments into the exact string
    format required by ToolRegistry.handle_tool.
    '''

    canonical = resolve_canonical_tool_name(tool_name) or tool_name
    args = arguments or {}
    if canonical == 'show_desktop':
        return 'show_desktop'
    if canonical == 'desktop':
        action = str(args.get('action', 'show')).strip().lower()
        if action == 'show':
            return 'show_desktop'
        if action in ('maximize', 'minimize', 'restore'):
            app = str(args.get('app_name', '')).strip()
            return f'desktop:{action}|{app}'
        if action == 'align':
            app = str(args.get('app_name', '')).strip()
            pos = str(args.get('position', 'left')).strip()
            return f'desktop:align|{app}|{pos}'
        if action == 'tile_side_by_side':
            app1 = str(args.get('app1', '')).strip()
            app2 = str(args.get('app2', '')).strip()
            return f'desktop:tile_side_by_side|{app1}|{app2}'
        return f'desktop:{action}'
    if canonical == 'take_screenshot':
        return 'take_screenshot'
    if canonical == 'open_app':
        app = str(args.get('app_name', '')).strip()
        return f'open_app:{app}'
    if canonical == 'search':
        query = str(args.get('query', '')).strip()
        return f'edge_search:{query}'
    if canonical == 'volume':
        action = str(args.get('action', '')).strip().lower()
        level = args.get('level')
        if level is not None:
            return f'volume:set|{level}'
        if action:
            return f'volume:{action}'
        return 'volume:get'
    if canonical == 'brightness':
        level = args.get('level', 50)
        return f'brightness:{level}'
    if canonical == 'lock_pc':
        return 'lock_pc'
    if canonical == 'power':
        action = str(args.get('action', 'sleep')).strip().lower()
        return f'power:{action}'
    if canonical == 'email':
        action = str(args.get('action', 'show')).strip().lower()
        if action == 'show':
            return 'email:show'
        if action == 'send':
            to = str(args.get('to', '')).strip()
            subj = str(args.get('subject', '')).strip()
            msg = str(args.get('message', '')).strip()
            return f'email:send|{to}|{subj}|{msg}'
        if action == 'read':
            uid = str(args.get('uid', '')).strip()
            return f'email:read|{uid}'
        return f'email:{action}'
    if canonical == 'whatsapp':
        action = str(args.get('action', 'open')).strip().lower()
        contact = str(args.get('contact', '')).strip()
        msg = str(args.get('message', '')).strip()
        tm = str(args.get('time', '')).strip()
        if msg and action in ('open', 'open_chat', ''):
            action = 'send'
        if action == 'open':
            if contact:
                return f'whatsapp:{contact}|open'
            return 'whatsapp'
        if action in ('search', 'open_chat'):
            return f'whatsapp:{contact}|open'
        if action in ('call', 'voice_call'):
            return f'whatsapp:{contact}|voice'
        if action in ('video', 'video_call'):
            return f'whatsapp:{contact}|video'
        if action == 'send':
            return f'whatsapp:{contact}|{msg}'
        if action == 'schedule':
            return f'whatsapp:schedule|{contact}|{tm}|{msg}'
        return f'whatsapp:{action}'
    if canonical == 'youtube':
        query = str(args.get('query', '')).strip()
        return f'youtube:{query}'
    if canonical == 'spotify':
        action = str(args.get('action', 'play')).strip().lower()
        query = str(args.get('query', '')).strip()
        if query and action == 'play':
            return f'spotify:play|{query}'
        return f'spotify:{action}'
    if canonical == 'reminder':
        action = str(args.get('action', 'set')).strip().lower()
        tm = str(args.get('time', '')).strip()
        task = str(args.get('task', '')).strip()
        if action == 'set':
            return f'reminder:set|{tm}|{task}'
        if action == 'list':
            return 'reminder:list'
        if action == 'delete':
            rem_id = str(args.get('id', '')).strip()
            return f'reminder:delete|{rem_id}'
        return f'reminder:{action}'
    if canonical == 'schedule':
        action = str(args.get('action', 'set')).strip().lower()
        tm = str(args.get('time', '')).strip()
        cmd = str(args.get('command', '')).strip()
        return f'schedule:{action}|{tm}|{cmd}'
    if canonical == 'write_in_notepad':
        title = str(args.get('title', 'Note')).strip()
        content = str(args.get('content', '')).strip()
        return f'write_in_notepad:{title}|{content}'
    if canonical == 'briefing':
        action = str(args.get('action', 'full')).strip().lower()
        if action == 'quick':
            return 'briefing:quick'
        return 'briefing'
    if canonical == 'pdf_reader':
        q = str(args.get('query', '') or args.get('file_path', '')).strip()
        return f'pdf_reader:{q}'
    if canonical == 'process':
        action = str(args.get('action', 'list')).strip().lower()
        p_name = str(args.get('process_name', '')).strip()
        if p_name:
            return f'process:{action}|{p_name}'
        return f'process:{action}'
    if canonical == 'code_agent':
        action = str(args.get('action', 'fix')).strip().lower()
        desc = str(args.get('description', '')).strip()
        if desc:
            return f'code_agent:{action}|{desc}'
        return f'code_agent:{action}'
    if canonical == 'virus_scan':
        return 'virus_scan:'
    if canonical == 'user_choice':
        action = str(args.get('action', 'get')).strip().lower()
        k = str(args.get('key', '')).strip()
        v = str(args.get('value', '')).strip()
        if action == 'set':
            return f'user_choice:set|{k}|{v}'
        return 'user_choice:get'
    if canonical == 'computer_agent':
        goal = str(args.get('goal', '')).strip()
        return f'agent:{goal}'
    if canonical == 'click':
        act = str(args.get('action', 'single')).strip().lower()
        pfx = 'double|' if act == 'double' else 'right|' if act in ('right', 'right_click') else ''
        if 'x' in args and 'y' in args:
            return f'click:{pfx}{args['x']},{args['y']}'
        if 'target_text' in args and args['target_text']:
            target = str(args['target_text']).strip()
            occ = args.get('occurrence') or args.get('index')
            if occ is not None and not re.search('(?:#|\\|)(?:occurrence|index|\\d+)', target, re.IGNORECASE):
                target += f'#occurrence={occ}'
            if 'near_x' in args and 'near_y' in args and '|near=' not in target:
                target += f'|near={args['near_x']},{args['near_y']}'
            elif 'near' in args and '|near=' not in target:
                target += f'|near={args['near']}'
            if 'context' in args and args['context'] and '|context=' not in target:
                target += f'|context={args['context']}'
            return f'click:{pfx}{target}'
        if pfx:
            return f'click:{pfx.rstrip('|')}'
        return 'click:now'
    if canonical == 'mouse':
        op = str(args.get('operation', 'scroll' if 'direction' in args else 'click')).strip().lower()
        if op in ('click', 'double_click', 'right_click', 'right'):
            pfx = 'double|' if op == 'double_click' else 'right|' if op in ('right_click', 'right') else ''
            if 'x' in args and 'y' in args:
                return f'click:{pfx}{args['x']},{args['y']}'
            if 'target_text' in args and args['target_text']:
                target = str(args['target_text']).strip()
                occ = args.get('occurrence') or args.get('index')
                if occ is not None and not re.search('(?:#|\\|)(?:occurrence|index|\\d+)', target, re.IGNORECASE):
                    target += f'#occurrence={occ}'
                if 'near_x' in args and 'near_y' in args and '|near=' not in target:
                    target += f'|near={args['near_x']},{args['near_y']}'
                elif 'near' in args and '|near=' not in target:
                    target += f'|near={args['near']}'
                if 'context' in args and args['context'] and '|context=' not in target:
                    target += f'|context={args['context']}'
                return f'click:{pfx}{target}'
            if pfx:
                return f'click:{pfx.rstrip('|')}'
            return 'click:now'
        if op == 'drag':
            if 'start_x' in args and 'start_y' in args and 'end_x' in args and 'end_y' in args:
                return f'drag:{args['start_x']},{args['start_y']}|{args['end_x']},{args['end_y']}'
            if 'start_target' in args and 'end_target' in args:
                return f'drag:{args['start_target']}|{args['end_target']}'
            if 'target_text' in args:
                return f'drag:{args['target_text']}'
            return 'drag:now'
        if op == 'scroll':
            dir_str = str(args.get('direction', 'down')).strip().lower()
            amt = args.get('amount')
            if amt:
                return f'scroll:{dir_str}|{amt}'
            return f'scroll:{dir_str}'
        if op == 'move' and 'x' in args and 'y' in args:
            return f'mouse:move|{args['x']},{args['y']}'
        return 'click:now'
    if canonical == 'drag':
        if 'start_x' in args and 'start_y' in args and 'end_x' in args and 'end_y' in args:
            return f'drag:{args['start_x']},{args['start_y']}|{args['end_x']},{args['end_y']}'
        if 'start_target' in args and 'end_target' in args:
            return f'drag:{args['start_target']}|{args['end_target']}'
        if 'target_text' in args:
            return f'drag:{args['target_text']}'
        return 'drag:now'
    if canonical == 'press_key':
        key = str(args.get('key', args.get('keys', 'enter'))).strip()
        rep = args.get('repeat', 1)
        try:
            r_int = int(rep)
        except Exception:
            r_int = 1
        if r_int > 1:
            return f'key:press|{key}|{r_int}'
        return f'key:press|{key}'
    if canonical == 'keyboard':
        op = str(args.get('operation', 'type' if 'text' in args else 'press_key')).strip().lower()
        if op == 'type' or 'text' in args:
            txt = str(args.get('text', '')).strip()
            return f'type:{txt}'
        key = str(args.get('key', args.get('keys', 'enter'))).strip()
        rep = args.get('repeat', 1)
        try:
            r_int = int(rep)
        except Exception:
            r_int = 1
        if r_int > 1:
            return f'key:press|{key}|{r_int}'
        return f'key:press|{key}'
    if canonical == 'type':
        txt = str(args.get('text', '')).strip()
        return f'type:{txt}'
    if canonical == 'scroll':
        dir_str = str(args.get('direction', 'down')).strip().lower()
        amt = args.get('amount')
        if amt:
            return f'scroll:{dir_str}|{amt}'
        return f'scroll:{dir_str}'
    if canonical == 'read_screen':
        q = str(args.get('query', 'all')).strip()
        return f'read_screen:{q}'
    if canonical == 'list_windows':
        q = str(args.get('query', args.get('filter', 'all'))).strip()
        if q and q != 'all':
            return f'list_windows:{q}'
        return 'list_windows'
    if canonical == 'file_op':
        action = str(args.get('action', 'list')).strip().lower()
        p = str(args.get('path', '')).strip()
        dest = str(args.get('destination', '')).strip()
        if dest:
            return f'file_op:{action}|{p}|{dest}'
        if p:
            return f'file_op:{action}|{p}'
        return f'file_op:{action}'
    return canonical

def raw_tool_to_task_step(raw_cmd: str, step_id: str='step_1', depends_on: Optional[List[str]]=None) -> TaskStep:
    """
    Converts a legacy raw tool command string (e.g., 'open_app:notepad', 'take_screenshot', 'click|MJ')
    into a structured, schema-compliant TaskStep.
    """

    clean_cmd = (raw_cmd or '').strip()
    if ':' in clean_cmd:
        prefix, body = clean_cmd.split(':', 1)
    elif '|' in clean_cmd:
        prefix, body = clean_cmd.split('|', 1)
    else:
        prefix, body = clean_cmd, ''
    prefix = prefix.strip()
    body = body.strip()
    canonical = resolve_canonical_tool_name(prefix) or prefix
    args = {}
    purpose = f'Execute {canonical}'
    expected_result = f'{canonical} completed successfully'
    if canonical == 'show_desktop':
        args = {'action': 'show'}
        purpose = 'Make Windows desktop visible'
        expected_result = 'Desktop is visible'
    elif canonical == 'desktop':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        action = parts[0].lower() if parts else 'show'
        if action == 'align':
            args = {'action': 'align', 'app_name': parts[1] if len(parts) > 1 else '', 'position': parts[2] if len(parts) > 2 else 'left'}
        elif action == 'tile_side_by_side':
            args = {'action': 'tile_side_by_side', 'app1': parts[1] if len(parts) > 1 else '', 'app2': parts[2] if len(parts) > 2 else ''}
        elif action in ('maximize', 'minimize', 'restore'):
            args = {'action': action, 'app_name': parts[1] if len(parts) > 1 else ''}
        else:
            args = {'action': action}
        purpose = f'Window control: {action}'
        expected_result = f'Window {action} executed'
    elif canonical == 'take_screenshot':
        args = {}
        purpose = 'Capture screen screenshot'
        expected_result = 'Screenshot captured and verified'
    elif canonical == 'open_app':
        app_name = body.strip()
        args = {'app_name': app_name}
        purpose = f"Launch application '{app_name}'"
        expected_result = f"Application '{app_name}' opened"
    elif canonical == 'search':
        args = {'query': body.strip()}
        purpose = f"Search web for '{body}'"
        expected_result = 'Web search performed'
    elif canonical == 'volume':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        action = parts[0].lower() if parts else 'get'
        if action == 'set' and len(parts) > 1:
            try:
                args = {'action': 'set', 'level': int(parts[1])}
            except ValueError:
                args = {'action': 'set', 'level': 50}
        else:
            args = {'action': action}
        purpose = f'Adjust system volume ({action})'
        expected_result = 'Volume adjusted'
    elif canonical == 'brightness':
        try:
            level = int(body) if body else 50
        except ValueError:
            level = 50
        args = {'level': level}
        purpose = f'Set display brightness to {level}%'
        expected_result = 'Brightness updated'
    elif canonical == 'lock_pc':
        args = {}
        purpose = 'Lock workstation'
        expected_result = 'Workstation locked'
    elif canonical == 'write_in_notepad':
        parts = body.split('|', 1)
        title = parts[0].strip() if parts else 'Note'
        content = parts[1].strip() if len(parts) > 1 else ''
        args = {'title': title, 'content': content}
        purpose = f"Write note '{title}' in Notepad"
        expected_result = 'Notepad note created'
    elif canonical == 'email':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        action = parts[0].lower() if parts else 'show'
        if action == 'send':
            args = {'action': 'send', 'to': parts[1] if len(parts) > 1 else '', 'subject': parts[2] if len(parts) > 2 else '', 'message': parts[3] if len(parts) > 3 else ''}
        elif action == 'read':
            args = {'action': 'read', 'uid': parts[1] if len(parts) > 1 else ''}
        else:
            args = {'action': action}
        purpose = f'Email action: {action}'
        expected_result = f'Email {action} completed'
    elif canonical == 'whatsapp':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        first_low = parts[0].lower() if parts else 'open'
        if first_low in ('send', 'msg', 'message') and len(parts) >= 3:
            args = {'action': 'send', 'contact': parts[1], 'message': '|'.join(parts[2:])}
            purpose = f"Send WhatsApp message to '{parts[1]}'"
        elif first_low in ('schedule', 'schedule_message') and len(parts) >= 4:
            args = {'action': 'schedule', 'contact': parts[1], 'time': parts[2], 'message': '|'.join(parts[3:])}
            purpose = f"Schedule WhatsApp message for '{parts[1]}'"
        elif first_low in ('call', 'voice', 'voice_call') and len(parts) >= 2:
            args = {'action': 'call', 'contact': parts[1]}
            purpose = f"WhatsApp voice call to '{parts[1]}'"
        elif first_low in ('video', 'video_call') and len(parts) >= 2:
            args = {'action': 'video_call', 'contact': parts[1]}
            purpose = f"WhatsApp video call to '{parts[1]}'"
        elif len(parts) >= 2:
            contact = parts[0]
            second_part = '|'.join(parts[1:])
            if second_part.lower() in ('voice', 'call', 'voice_call'):
                args = {'action': 'call', 'contact': contact}
                purpose = f"WhatsApp call to '{contact}'"
            elif second_part.lower() in ('video', 'video_call'):
                args = {'action': 'video_call', 'contact': contact}
                purpose = f"WhatsApp video call to '{contact}'"
            elif second_part.lower() in ('open', 'open_chat'):
                args = {'action': 'open_chat', 'contact': contact}
                purpose = f"Open WhatsApp chat for '{contact}'"
            else:
                args = {'action': 'send', 'contact': contact, 'message': second_part}
                purpose = f"Send WhatsApp message to '{contact}': '{second_part}'"
        elif len(parts) == 1 and first_low not in ('open', ''):
            args = {'action': 'open_chat', 'contact': parts[0]}
            purpose = f"Open WhatsApp chat for '{parts[0]}'"
        else:
            args = {'action': 'open'}
            purpose = 'Open WhatsApp'
        expected_result = 'WhatsApp action completed'
    elif canonical in ('press_key', 'key', 'hotkey'):
        parts = [p.strip() for p in body.split('|') if p.strip()]
        if parts:
            if parts[0].lower() == 'press' and len(parts) > 1:
                key = parts[1]
                rep = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
            else:
                key = parts[0]
                rep = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
        else:
            key = body.strip() or 'enter'
            rep = 1
        args = {'key': key, 'repeat': rep}
        purpose = f"Simulate keypress '{key}'"
        expected_result = f"Key '{key}' pressed"
    elif canonical == 'keyboard':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        op = parts[0].lower() if parts else 'press_key'
        if op == 'type':
            txt = parts[1] if len(parts) > 1 else body
            args = {'operation': 'type', 'text': txt}
            purpose = f"Type '{txt}'"
            expected_result = 'Text typed'
        elif op in ('press_key', 'hotkey', 'press'):
            key = parts[1] if len(parts) > 1 else body
            rep = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
            args = {'operation': 'press_key', 'key': key, 'repeat': rep}
            purpose = f"Press key '{key}'"
            expected_result = f"Key '{key}' pressed"
        else:
            args = {'operation': 'press_key', 'key': body or 'enter', 'repeat': 1}
            purpose = f"Keyboard action '{body}'"
            expected_result = 'Keyboard action completed'
    elif canonical == 'type':
        args = {'text': body.strip(), 'use_clipboard': True}
        purpose = f"Type text '{body.strip()}'"
        expected_result = 'Text entered successfully'
    elif canonical == 'click':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        action = 'single'
        if prefix.lower() not in ('double_click', 'doubleclick', 'double'):
            if any((p.lower() in ('double', 'double_click', 'doubleclick') for p in parts)):
                action = 'double'
            elif prefix.lower() not in ('right_click', 'rightclick', 'right'):
                if any((p.lower() in ('right', 'right_click', 'rightclick') for p in parts)):
                    action = 'right'
        coords_str = [p for p in parts if p.lower() not in ('single', 'double', 'double_click', 'doubleclick', 'right', 'right_click', 'rightclick')]
        target = coords_str[0] if coords_str else ''
        occ = 1
        occ_m = re.search('(?:[#|](?:occurrence|index)[=:]\\s*(-?\\d+)|#\\s*(-?\\d+)|\\[(-?\\d+)\\])', target, re.IGNORECASE)
        if occ_m:
            try:
                occ = int(occ_m.group(1) or occ_m.group(2) or occ_m.group(3))
            except ValueError:
                occ = 1
            target = target[:occ_m.start()] + target[occ_m.end():]
            target = target.strip()
        if ',' in target:
            try:
                x_str, y_str = target.split(',', 1)
                args = {'action': action, 'x': int(x_str.strip()), 'y': int(y_str.strip())}
            except ValueError:
                args = {'action': action, 'target_text': target, 'occurrence': occ}
        elif target and target != 'now':
            args = {'action': action, 'target_text': target, 'occurrence': occ}
        else:
            args = {'action': action}
        purpose = f'Click mouse ({action}) at {target or 'current position'}'
        expected_result = 'Mouse click registered'
    elif canonical in ('drag', 'mouse_drag'):
        parts = [p.strip() for p in body.split('|') if p.strip()]
        args = {}
        if len(parts) >= 2:
            p1, p2 = parts[0], parts[1]
            if ',' in p1 and ',' in p2:
                try:
                    pass
                except ValueError:
                    args = {'start_target': p1, 'end_target': p2}
                try:
                    sx, sy = [int(v.strip()) for v in p1.split(',', 1)]
                except ValueError:
                    args = {'start_target': p1, 'end_target': p2}
                try:
                    ex, ey = [int(v.strip()) for v in p2.split(',', 1)]
                    args = {'start_x': sx, 'start_y': sy, 'end_x': ex, 'end_y': ey}
                except ValueError:
                    args = {'start_target': p1, 'end_target': p2}
            else:
                args = {'start_target': p1, 'end_target': p2}
        elif parts:
            nums = re.findall('\\d+', parts[0])
            if len(nums) >= 4:
                args = {'start_x': int(nums[0]), 'start_y': int(nums[1]), 'end_x': int(nums[2]), 'end_y': int(nums[3])}
            elif len(nums) == 2:
                args = {'end_x': int(nums[0]), 'end_y': int(nums[1])}
            else:
                args = {'target_text': parts[0]}
        purpose = f'Drag mouse ({body})'
        expected_result = 'Mouse drag completed'
    elif canonical == 'mouse':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        op = parts[0].lower() if parts else 'click'
        if op in ('right', 'rightclick'):
            op = 'right_click'
        elif op in ('double', 'doubleclick'):
            op = 'double_click'
        if op in ('click', 'double_click', 'right_click'):
            target = parts[1] if len(parts) > 1 else ''
            occ = 1
            occ_m = re.search('(?:[#|](?:occurrence|index)[=:]\\s*(-?\\d+)|#\\s*(-?\\d+)|\\[(-?\\d+)\\])', target, re.IGNORECASE)
            if occ_m:
                try:
                    occ = int(occ_m.group(1) or occ_m.group(2) or occ_m.group(3))
                except ValueError:
                    occ = 1
                target = target[:occ_m.start()] + target[occ_m.end():]
                target = target.strip()
            if ',' in target:
                try:
                    xs, ys = target.split(',', 1)
                    args = {'operation': op, 'x': int(xs.strip()), 'y': int(ys.strip())}
                except ValueError:
                    args = {'operation': op, 'target_text': target, 'occurrence': occ}
                else:
                    args = None
                    if target:
                        args = {'operation': op, 'target_text': target, 'occurrence': occ}
                    else:
                        args = {'operation': op}
                    if op == 'drag':
                        rem = parts[1:]
                        if len(rem) >= 2:
                            p1, p2 = rem[0], rem[1]
                            if ',' in p1 and ',' in p2:
                                try:
                                    pass
                                except ValueError:
                                    args = {'operation': 'drag', 'start_target': p1, 'end_target': p2}
                                try:
                                    sx, sy = [int(v.strip()) for v in p1.split(',', 1)]
                                except ValueError:
                                    args = {'operation': 'drag', 'start_target': p1, 'end_target': p2}
                                try:
                                    ex, ey = [int(v.strip()) for v in p2.split(',', 1)]
                                    args = {'operation': 'drag', 'start_x': sx, 'start_y': sy, 'end_x': ex, 'end_y': ey}
                                except ValueError:
                                    args = {'operation': 'drag', 'start_target': p1, 'end_target': p2}
                            else:
                                args = {'operation': 'drag', 'start_target': p1, 'end_target': p2}
                        elif rem:
                            nums = re.findall('\\d+', rem[0])
                            if len(nums) >= 4:
                                args = {'operation': 'drag', 'start_x': int(nums[0]), 'start_y': int(nums[1]), 'end_x': int(nums[2]), 'end_y': int(nums[3])}
                            elif len(nums) == 2:
                                args = {'operation': 'drag', 'end_x': int(nums[0]), 'end_y': int(nums[1])}
                            else:
                                args = {'operation': 'drag', 'target_text': rem[0]}
                        else:
                            args = {'operation': 'drag'}
                    elif op == 'scroll':
                        dir_str = parts[1].lower() if len(parts) > 1 else 'down'
                        amt = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 5
                        args = {'operation': 'scroll', 'direction': dir_str, 'amount': amt}
                    else:
                        args = {'operation': op}
        purpose = f'Mouse action: {op}'
        expected_result = f'Mouse {op} completed'
    elif canonical == 'scroll':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        dir_str = 'up' if 'up' in body.lower() else 'down'
        amt = 5
        for p in parts:
            if p.isdigit():
                amt = int(p)
        args = {'direction': dir_str, 'amount': amt}
        purpose = f'Scroll screen {dir_str}'
        expected_result = 'Scroll completed'
    elif canonical == 'read_screen':
        args = {'query': body.strip() or 'all'}
        purpose = f'Read screen UI ({args['query']})'
        expected_result = 'Screen content read'
    elif canonical in ('list_windows', 'active_windows', 'get_windows', 'window_list'):
        q = body.strip() or 'all'
        args = {'query': q}
        purpose = f'List active desktop windows ({q})'
        expected_result = 'Active windows listed and verified'
    elif canonical == 'file_op':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        action = parts[0].lower() if parts else 'list'
        path = parts[1] if len(parts) > 1 else ''
        dest = parts[2] if len(parts) > 2 else ''
        args = {'action': action, 'path': path, 'destination': dest}
        purpose = f'File operation: {action} {path}'
        expected_result = f'File {action} completed'
    elif canonical in ('computer_agent', 'agent'):
        args = {'goal': body.strip()}
        purpose = f'Computer agent goal: {body.strip()}'
        expected_result = 'Computer interaction completed'
    elif canonical == 'power':
        action = body.strip().lower() if body else 'sleep'
        args = {'action': action}
        purpose = f'Power action: {action}'
        expected_result = f'Power {action} initiated'
    elif canonical == 'spotify':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        action = parts[0].lower() if parts else 'play'
        query = parts[1] if len(parts) > 1 else ''
        args = {'action': action}
        if query:
            args['query'] = query
        purpose = f'Spotify {action} {query}'.strip()
        expected_result = f'Spotify {action} completed'
    elif canonical == 'youtube':
        args = {'query': body.strip()}
        purpose = f"Play YouTube '{body}'"
        expected_result = 'YouTube playback started'
    elif canonical == 'reminder':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        action = parts[0].lower() if parts else 'set'
        if action == 'set':
            args = {'action': 'set', 'time': parts[1] if len(parts) > 1 else '10m', 'task': parts[2] if len(parts) > 2 else ''}
        elif action == 'delete':
            args = {'action': 'delete', 'id': parts[1] if len(parts) > 1 else ''}
        else:
            args = {'action': 'list'}
        purpose = f'Reminder {action}'
        expected_result = f'Reminder {action} processed'
    elif canonical == 'process':
        parts = [p.strip() for p in body.split('|') if p.strip()]
        action = parts[0].lower() if parts else 'list'
        p_name = parts[1] if len(parts) > 1 else ''
        args = {'action': action, 'process_name': p_name}
        purpose = f'Process {action} {p_name}'.strip()
        expected_result = f'Process {action} completed'
    else:
        args = {}
        purpose = f'Execute {canonical}'
        expected_result = f'{canonical} result'
    return TaskStep(step_id=step_id, tool=canonical, arguments=args, depends_on=depends_on or [], purpose=purpose, expected_result=expected_result, success_criteria=[f'{canonical} operation confirmed'])

def raw_tools_to_task_plan(tools: List[str], goal: str='Execute requested operations') -> TaskPlan:
    '''
    Constructs a sequential TaskPlan from a list of tool command strings,
    wiring sequential dependencies step_1 -> step_2 -> step_3.
    '''

    import uuid
    from core.task_orchestrator.models import FinalVerification, TaskStatus
    steps = []
    prev_id = None
    goal_low = (goal or '').lower()
    open_intent = any((w in goal_low for w in ('open', 'kholo', 'launch', 'chalao', 'start', 'run')))
    for i, t in enumerate(tools, start=1):
        step_id = f'step_{i}'
        deps = [prev_id] if prev_id else []
        step = raw_tool_to_task_step(t, step_id=step_id, depends_on=deps)
        if step.tool == 'click' and open_intent:
            tgt = str(step.arguments.get('target_text') or '').strip().lower()
            if tgt and tgt not in ('submit', 'ok', 'cancel', 'next', 'close', 'apply', 'save', 'yes', 'no') and step.arguments.get('action') in ('single', None):
                step.arguments['action'] = 'double'
                step.purpose = f'Click mouse (double) at {step.arguments.get('target_text')}'
        steps.append(step)
        prev_id = step_id
    return TaskPlan(task_id=f'plan_{uuid.uuid4().hex[:8]}', goal=goal, status=TaskStatus.PLANNED, steps=steps, final_verification=FinalVerification(required=True, criteria=['All sequential operations verified']))

def verify_tool_output(tool_name: str, step: TaskStep, raw_output: str) -> Tuple[bool, str]:
    """
    Verifies that the raw output of a tool indicates actual successful completion
    and satisfies the step's criteria. Returns (passed: bool, evidence: str).
    """

    output = (raw_output or '').strip()
    if not output:
        return (False, 'Tool returned empty output.')
    low_out = output.lower()
    canonical = resolve_canonical_tool_name(tool_name) or tool_name
    hard_error_indicators = ['error:', 'exception:', 'traceback', 'failed to', 'nahi mila', 'nahi khula', 'nahi ho payi', 'timed out', 'timed_out', 'permission denied', 'command not found']
    for ind in hard_error_indicators:
        if ind in low_out:
            return False, f"Output indicates error: '{output}'"
    if canonical in ('show_desktop', 'desktop'):
        if 'desktop' in low_out or 'window' in low_out or 'kar diya' in low_out or 'minimize' in low_out:
            return True, f'Desktop window operation verified: {output}'
    if canonical == 'take_screenshot':
        if '[image:' in low_out or 'screenshot' in low_out or '.png' in low_out:
            return True, f'Screenshot capture confirmed: {output}'
    if canonical == 'open_app':
        app_name = str(step.arguments.get('app_name', '')).lower()
        if 'open kar diya' in low_out or 'launched' in low_out or app_name in low_out:
            return True, f'App launch confirmed: {output}'
    if canonical == 'volume':
        if 'volume' in low_out or '%' in low_out or 'mute' in low_out:
            return True, f'Volume adjustment confirmed: {output}'
    if canonical == 'brightness':
        if 'brightness' in low_out or '%' in low_out:
            return True, f'Brightness adjustment confirmed: {output}'
        else:
            if canonical == 'lock_pc':
                if 'lock' in low_out:
                    return True, f'Workstation lock confirmed: {output}'
            if canonical == 'search':
                if 'search' in low_out or 'opened' in low_out or 'kar diya' in low_out:
                    return True, f'Web search confirmed: {output}'
            if canonical == 'email':
                if 'email' in low_out or 'sent' in low_out or 'inbox' in low_out or 'bhej' in low_out:
                    return True, f'Email operation confirmed: {output}'
            if canonical in ('click', 'mouse'):
                if 'click' in low_out or 'clicked' in low_out or 'kar diya' in low_out or 'scrolled' in low_out or 'success' in low_out:
                    return True, f'Mouse action confirmed: {output}'
            if canonical in ('press_key', 'keyboard'):
                if 'emulated keypress' in low_out or 'pressed' in low_out or 'typed' in low_out or 'pasted' in low_out or 'key' in low_out or 'success' in low_out:
                    return True, f'Keyboard action confirmed: {output}'
            if canonical == 'type':
                if 'type' in low_out or 'typed' in low_out or 'kar diya' in low_out or 'written' in low_out or 'success' in low_out:
                    return True, f'Text typing confirmed: {output}'
            if canonical == 'scroll':
                if 'scroll' in low_out or 'scrolled' in low_out:
                    return True, f'Scroll action confirmed: {output}'
                else:
                    if canonical == 'read_screen':
                        return True, f'Screen perception extracted: {output[:100]}'
                    if canonical == 'list_windows':
                        if 'window' in low_out or 'active' in low_out or 'total' in low_out or 'process' in low_out or 'desktop' in low_out:
                            return True, f'Active windows inspected: {output[:100]}'
                    if canonical == 'file_op' and ('file' in low_out or 'moved' in low_out or 'copied' in low_out or 'created' in low_out or 'exists' in low_out or 'list' in low_out):
                        return True, f'File operation confirmed: {output}'
    return True, f'Tool executed with result: {output}'

def generate_tool_catalog_prompt() -> str:
    '''
    Generates formatted tool catalog string for Gemini Planner system prompt.
    Restricted strictly to the 3 human computer-interaction capabilities:
    Screen Analysis, Mouse Control, Keyboard Control.
    All external programmatic tools (open_app, volume, search, file_op, etc.) are commented out / excluded.
    '''

    return generate_computer_interaction_catalog_prompt()

COMPUTER_INTERACTION_TOOL_NAMES = {'drag', 'type', 'click', 'mouse', 'scroll', 'keyboard', 'press_key', 'read_screen', 'list_windows', 'take_screenshot'}
COMPUTER_INTERACTION_TOOL_DEFINITIONS: Dict[str, ToolDefinition] = {name: defn for name, defn in TOOL_DEFINITIONS.items()
     if name in COMPUTER_INTERACTION_TOOL_NAMES}

def is_computer_interaction_tool(name_or_alias: str) -> bool:
    '''Checks if a tool is strictly one of the 3 permitted computer-interaction capabilities.'''

    canonical = resolve_canonical_tool_name(name_or_alias)
    return canonical in COMPUTER_INTERACTION_TOOL_NAMES

def generate_computer_interaction_catalog_prompt() -> str:
    '''
    Generates strict tool catalog documentation containing ONLY the three permitted
    computer-interaction capabilities: Screen Analysis, Mouse Control, Keyboard Control.
    All application-specific automation, filesystem, shell, and other tools are excluded.
    '''

    lines = ['# PERMITTED COMPUTER INTERACTION CAPABILITIES (STRICT WHITELIST)', 'You have access to EXACTLY THREE computer interaction capabilities to achieve the goal.', 'ALL other tool definitions are strictly excluded from this workflow.', 'Do NOT invent application-specific commands, shell scripts, or direct filesystem operations.', 'Interact with applications, websites, documents, and settings EXCLUSIVELY via mouse, keyboard, and screen observations.', '', '## 1. SCREEN ANALYSIS & WINDOW AWARENESS (Observe current screen state & active windows)', "• 'list_windows': Lists all active, open, and visible desktop windows and applications.", "    Arguments: 'query' (string, optional, default: 'all'): 'all', 'active' (for focused window), 'count', or app name filter (e.g. 'capcut', 'chrome').", "• 'read_screen': Reads visible text and UI elements from active screen/window using OCR.", "    Arguments: 'query' (string, optional, default: 'all'): Text or UI element to search for.", "• 'take_screenshot': Captures full-resolution screenshot and saves to disk.", '    Arguments: None (empty object {})', '', '## 2. MOUSE CONTROL (Move, click, scroll, drag)', "• 'mouse': Performs mouse operations.", "    Arguments: 'operation' (string, required: 'click'|'double_click'|'right_click'|'move'|'drag'|'scroll'),", "               'x' (integer, optional): Screen X coordinate,", "               'y' (integer, optional): Screen Y coordinate,", "               'target_text' (string, optional): Text label to click,", "               'occurrence' (integer, optional, default: 1): 1 for first match, 2 for second, -1 for last match,", "               'near_x' (integer, optional), 'near_y' (integer, optional): Disambiguate duplicate text by closest screen coordinate,", "               'start_x' (integer, optional), 'start_y' (integer, optional),", "               'end_x' (integer, optional), 'end_y' (integer, optional),", "               'direction' (string, optional: 'up'|'down'), 'amount' (integer, optional).", "• 'click': Clicks at coordinates (x, y) or text label.", "    Arguments: 'action' (string, optional: 'single'|'double'|'right'), 'x' (integer, optional), 'y' (integer, optional),", "               'target_text' (string, optional): Text label to click,", "               'occurrence' (integer, optional, default: 1): 1 for first match, 2 for second, -1 for last match (e.g. Open#2),", "               'near_x' (integer, optional), 'near_y' (integer, optional): Disambiguate duplicate text by proximity.", "• 'drag': Drags an item or cursor from start coordinates or visible label to end coordinates or visible label.", "    Arguments: 'start_x' (integer, optional), 'start_y' (integer, optional), 'end_x' (integer, optional), 'end_y' (integer, optional),", "               'start_target' (string, optional), 'end_target' (string, optional), 'duration' (float, optional, default: 0.5).", "• 'scroll': Scrolls mouse wheel.", "    Arguments: 'direction' (string, required: 'up'|'down'), 'amount' (integer, optional).", '', '## 3. KEYBOARD CONTROL (Type text, press keys, hotkeys)', "• 'keyboard': Performs keyboard operations.", "    Arguments: 'operation' (string, required: 'type'|'press_key'|'hotkey'),", "               'text' (string, optional): Text string to type,", "               'key' (string, optional): Key or shortcut to press (e.g. 'enter', 'ctrl+c', 'ctrl+v', 'win+r', 'ctrl+a', 'esc'),", "               'repeat' (integer, optional, default: 1).", "• 'press_key': Simulates keypresses, shortcuts, or hotkeys.", "    Arguments: 'key' (string, required: e.g. 'enter', 'ctrl+c', 'ctrl+v', 'win+r', 'esc'), 'repeat' (integer, optional).", "• 'type': Types text into the active focused field.", "    Arguments: 'text' (string, required): Text to type, 'use_clipboard' (boolean, optional, default: true).", '']
    return '\n'.join(lines)

# WARNING: Decompyle incomplete
