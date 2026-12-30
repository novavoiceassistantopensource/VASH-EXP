'''

Tools/email.py - Email Automation Controller for MJ

'''

import os
import re
import smtplib
import imaplib
import email
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import decode_header
log = logging.getLogger('MJ.email')
TOOL_PREFIX = 'email:'
IS_SILENT = False
TRIGGER_HINT = 'email:send|TO_EMAIL|SUBJECT|MESSAGE'

def validate_email(email_str: str) -> bool:
    '''Validate email address format.'''

    if not email_str:
        return False
    pattern = '^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\\.[a-zA-Z0-9-.]+$'
    return re.match(pattern, email_str.strip()) is not None

def decode_mime_header(header_value: str) -> str:
    '''Decode encoded MIME header values securely.'''

    if not header_value:
        return ''
    try:
        decoded = decode_header(header_value)
        parts = []
        for text, codec in decoded:
            if isinstance(text, bytes):
                pass
        try:
            parts.append(text.decode(codec or 'utf-8', errors='replace'))
        except Exception:
            parts.append(text.decode('latin1', errors='replace'))
        else:
            parts.append(str(text))
    except Exception:
        return str(header_value)
    return ''.join(parts)

def fetch_emails(count: int=10, folder: str='INBOX') -> list:
    """Fetch the latest 'count' emails from GMail inbox using IMAP."""

    GMAIL_ID = os.environ.get('GMAIL_ID')
    APP_PASS = os.environ.get('APP_PASS')
    if not GMAIL_ID or not APP_PASS:
        log.warning('GMAIL_ID or APP_PASS not configured for fetch.')
        return []
    folder_map = {'inbox': 'INBOX', 'sent': '"[Gmail]/Sent Mail"'}
    imap_folder = folder_map.get(folder.lower(), folder)
    emails = []
    try:
        mail = imaplib.IMAP4_SSL('imap.gmail.com', 993, timeout=15)
        mail.login(GMAIL_ID, APP_PASS)
        try:
            status, _ = mail.select(imap_folder)
            if status != 'OK':
                mail.select('INBOX')
        except Exception:
            mail.select('INBOX')
        else:
            status, response = mail.search(None, 'ALL')
            if status != 'OK':
                return []
            msg_ids = response[0].split()
            if not msg_ids:
                return []
            recent_ids = msg_ids[-count:][::-1]
            for msg_id in recent_ids:
                uid = msg_id.decode()
                status, data = mail.fetch(msg_id, '(RFC822)')
                if status == 'OK':
                    pass
                if not data:
                    continue
                raw_email = data[0][1]
                msg = email.message_from_bytes(raw_email)
                subject = decode_mime_header(msg.get('Subject', '(No Subject)'))
                sender = decode_mime_header(msg.get('From', '(Unknown Sender)'))
                recipient = decode_mime_header(msg.get('To', '(Unknown Recipient)'))
                date = msg.get('Date', '')
                display_sender = sender
                if folder.lower() == 'sent':
                    display_sender = f'To: {recipient}'
                body_text = ''
                html_content = ''
                if msg.is_multipart():
                    for part in msg.walk():
                        content_type = part.get_content_type()
                        content_disposition = str(part.get('Content-Disposition'))
                        if content_type == 'text/plain' and 'attachment' not in content_disposition:
                            pass
    except Exception as e:
        if 'AUTHENTICATIONFAILED' in str(e):
            log.warning('GMail IMAP authentication failed - please check your 16-character Google App Password in settings.')
        else:
            log.error(f'IMAP fetch error: {e}')
        return emails
    try:
        try:
            mail.close()
            mail.logout()
        except Exception:
            return emails
    except Exception as e:
        if 'AUTHENTICATIONFAILED' in str(e):
            log.warning('GMail IMAP authentication failed - please check your 16-character Google App Password in settings.')
        else:
            log.error(f'IMAP fetch error: {e}')
    return emails

def read_email(uid: str) -> dict:
    '''Read full email body (HTML preferred) by UID using IMAP.'''

    GMAIL_ID = os.environ.get('GMAIL_ID')
    APP_PASS = os.environ.get('APP_PASS')
    if not GMAIL_ID or not APP_PASS:
        return {'body': 'Error: Gmail credentials not configured.'}
    try:
        mail = imaplib.IMAP4_SSL('imap.gmail.com', 993, timeout=15)
        mail.login(GMAIL_ID, APP_PASS)
        mail.select('INBOX')
        status, data = mail.fetch(str(uid).encode(), '(RFC822)')
        if status != 'OK' or not data:
            return {'body': f'Error: Email with UID {uid} not found.'}
        raw_email = data[0][1]
        msg = email.message_from_bytes(raw_email)
        subject = decode_mime_header(msg.get('Subject', '(No Subject)'))
        sender = decode_mime_header(msg.get('From', '(Unknown Sender)'))
        date = msg.get('Date', '')
        body_text = ''
        html_content = ''
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get('Content-Disposition'))
                if content_type == 'text/plain' and 'attachment' not in content_disposition:
                    pass
        try:
            body_text += part.get_payload(decode=True).decode(part.get_content_charset() or 'utf-8', errors='replace')
        except Exception:
            pass
        else:
            if content_type != 'text/html':
                pass
            if 'attachment' in content_disposition:
                pass
    except Exception as e:
        log.error(f'IMAP read error for UID {uid}: {e}')
        return {'body': f'Error loading email: {e}'}
    mail.close()
    mail.logout()
    if html_content:
        return {'uid': uid, 'subject': subject, 'sender': sender, 'date': date, 'body': html_content}
    try:
        return {'uid': None, 'subject': None, 'sender': None, 'date': None, 'body': f"<pre style='font-family:sans-serif;white-space:pre-wrap;'>{body_text}</pre>"}
    except Exception as e:
        log.error(f'IMAP read error for UID {uid}: {e}')
        return {'body': f'Error loading email: {e}'}

def get_new_briefing() -> str:
    '''Get a short readable summary of the latest 2-3 emails.'''

    emails = fetch_emails(3)
    if not emails:
        return 'Inbox is clear or could not check emails.'
    summary_lines = []
    for idx, mail in enumerate(emails, 1):
        sender_name = mail['sender'].split('<')[0].strip().replace('"', '')
        summary_lines.append(f"{idx}. From {sender_name}: '{mail['subject']}'")
    return '\n'.join(summary_lines)

def run(query: str='') -> str:
    """

    Email automation interface.

    Query format: 

      - 'send|TO_EMAIL|SUBJECT|MESSAGE'

      - 'fetch|COUNT'

      - 'read|UID'

    """

    query = query.strip()
    if not query:
        return 'Query khali hai Boss.'
    parts = [p.strip() for p in query.split('|')]
    action = parts[0].lower()
    if action == 'send':
        if len(parts) < 4:
            return '❌ Query format check kijiye. send|TO_EMAIL|SUBJECT|MESSAGE hona chahiye.'
        to_email = parts[1]
        subject = parts[2]
        message = parts[3]
        cc_email = parts[4] if len(parts) > 4 and parts[4] else None
        if not validate_email(to_email):
            return f"❌ Recipient email address '{to_email}' invalid lag raha hai."
        if cc_email and not validate_email(cc_email):
            return f"❌ CC email address '{cc_email}' invalid lag raha hai."
        GMAIL_ID = os.environ.get('GMAIL_ID')
        APP_PASS = os.environ.get('APP_PASS')
        if not GMAIL_ID or not APP_PASS:
            return '❌ GMAIL_ID ya APP_PASS env variables set nahi hain Boss.'
        try:
            msg = MIMEMultipart()
            msg['From'] = GMAIL_ID
            msg['To'] = to_email
            msg['Subject'] = subject
            if cc_email:
                msg['Cc'] = cc_email
            msg.attach(MIMEText(message, 'plain'))
            with smtplib.SMTP('smtp.gmail.com', 587, timeout=15) as server:
                server.starttls()
                server.login(GMAIL_ID, APP_PASS)
                recipients = [to_email] + ([cc_email] if cc_email else [])
                server.sendmail(GMAIL_ID, recipients, msg.as_string())
        except Exception as e:
            return f'❌ Email error: {e}'
        return '✅ Email successfully send ho gaya Boss!'
    if action == 'fetch':
        count = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 10
        emails = fetch_emails(count)
        if not emails:
            return 'Inbox clear hai ya mail nahi mile Boss.'
        return '\n'.join([f'{e['uid']}: {e['sender']} - {e['subject']}' for e in emails])
    if action == 'read':
        if len(parts) < 2:
            return '❌ UID specification zaroori hai Boss.'
        res = read_email(parts[1])
        return res.get('body', 'Error reading email.')
    if action == 'show':
        import pathlib
        import json as _json
        GMAIL_ID_chk = os.environ.get('GMAIL_ID', '').strip()
        APP_PASS_chk = os.environ.get('APP_PASS', '').strip()
        setup_error = ''
        prefetched_emails = []
        if not GMAIL_ID_chk or not APP_PASS_chk:
            setup_error = 'Gmail credentials nahi hain Boss. Eleven/.env mein GMAIL_ID aur APP_PASS set karo, phir restart karo.'
            log.warning('email:show - GMAIL_ID or APP_PASS not set in .env')
        else:
            try:
                prefetched_emails = fetch_emails(15)
            except Exception as fe:
                log.warning(f'email:show pre-fetch failed: {fe}')
        html_content = get_email_dashboard_html(prefetched_emails=prefetched_emails, setup_error=setup_error)
        _tools_dir = pathlib.Path(__file__).parent.resolve()
        import time as _time
        try:
            _root_dir = _tools_dir.parent.resolve()
            (_root_dir / 'email_dashboard.html').write_text(html_content, encoding='utf-8')
            display_arg = f'/email_dashboard.html?t={int(_time.time())}'
            display_type = 'iframe'
        except Exception:
            display_arg = html_content
            display_type = 'html'
        try:
            import sys
            _el_dir = _tools_dir.parent / 'Eleven'
            if _el_dir.exists():
                (_el_dir / 'email_dashboard.html').write_text(html_content, encoding='utf-8')
            if 'eleven' in sys.modules:
                eleven_emit = sys.modules['eleven'].safe_bridge_emit
            elif 'Eleven.eleven' in sys.modules:
                eleven_emit = sys.modules['Eleven.eleven'].safe_bridge_emit
            else:
                from Eleven.eleven import safe_bridge_emit as eleven_emit
            eleven_emit('displayContent', 'Gmail Inbox', 'iframe', f'/email_dashboard.html?t={int(_time.time())}')
        except Exception:
            pass
        try:
            import sys
            if 'mj' in sys.modules:
                root_emit = sys.modules['mj'].safe_bridge_emit
            else:
                from mj import safe_bridge_emit as root_emit
            root_emit('displayContent', 'Gmail Inbox', display_type, display_arg)
        except Exception:
            pass
        try:
            import sys
            if 'nova' in sys.modules:
                nova_emit = sys.modules['nova'].safe_bridge_emit
            elif 'Nova.nova' in sys.modules:
                nova_emit = sys.modules['Nova.nova'].safe_bridge_emit
            else:
                from Nova.nova import safe_bridge_emit as nova_emit
            nova_emit('displayContent', 'Gmail Inbox', display_type, display_arg)
        except Exception:
            pass
        return '✅ GMail dashboard screen par open kar diya hai Boss!'
    return f"Unknown email action: '{action}'."

def get_email_dashboard_html(prefetched_emails: list=None, setup_error: str='') -> str:
    '''Generate the full premium white-neumorphism HTML interface for the Email Client.'''

    import json as _json
    _emails_json = _json.dumps(prefetched_emails or [])
    _error_json = _json.dumps(setup_error or '')
    html = '<!DOCTYPE html>\n\n<html lang="en">\n\n<head>\n\n    <meta charset="UTF-8">\n\n    <title>Eleven GMail Client</title>\n\n    <style>\n\n        :root {\n\n            --bg: #ecf0f3;\n\n            --surface: #ecf0f3;\n\n            --primary: #ea4335;\n\n            --primary-glow: rgba(234, 67, 53, 0.15);\n\n            --border: #d1d9e6;\n\n            --text-primary: #2d3748;\n\n            --text-secondary: #4a5568;\n\n            --text-muted: #718096;\n\n            --r: 16px;\n\n            --r2: 8px;\n\n            --neu-flat: 6px 6px 12px #d1d9e6, -6px -6px 12px #ffffff;\n\n            --neu-inset: inset 4px 4px 8px #d1d9e6, inset -4px -4px 8px #ffffff;\n\n        }\n\n        body {\n\n            margin: 0;\n\n            padding: 0;\n\n            background-color: var(--bg);\n\n            color: var(--text-primary);\n\n            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;\n\n            height: 100vh;\n\n            display: flex;\n\n            flex-direction: column;\n\n            overflow: hidden;\n\n        }\n\n        /* Top Navigation Header */\n\n        header {\n\n            background-color: var(--surface);\n\n            padding: 12px 24px;\n\n            display: flex;\n\n            align-items: center;\n\n            justify-content: space-between;\n\n            height: 64px;\n\n            box-sizing: border-box;\n\n            box-shadow: 0 4px 10px rgba(0,0,0,0.03);\n\n            z-index: 10;\n\n        }\n\n        .header-logo {\n\n            font-family: sans-serif;\n\n            font-size: 18px;\n\n            font-weight: 800;\n\n            color: var(--primary);\n\n            letter-spacing: 1px;\n\n            display: flex;\n\n            align-items: center;\n\n            gap: 8px;\n\n        }\n\n        .search-bar {\n\n            background-color: var(--surface);\n\n            border: none;\n\n            border-radius: var(--r2);\n\n            padding: 8px 16px;\n\n            width: 380px;\n\n            color: var(--text-primary);\n\n            box-sizing: border-box;\n\n            outline: none;\n\n            box-shadow: var(--neu-inset);\n\n            font-size: 13.5px;\n\n            transition: all 0.3s;\n\n        }\n\n        .refresh-btn {\n\n            background: var(--surface);\n\n            border: none;\n\n            color: var(--primary);\n\n            padding: 8px 18px;\n\n            border-radius: var(--r2);\n\n            cursor: pointer;\n\n            font-weight: bold;\n\n            font-size: 12px;\n\n            display: flex;\n\n            align-items: center;\n\n            gap: 6px;\n\n            box-shadow: var(--neu-flat);\n\n            transition: all 0.3s;\n\n        }\n\n        .refresh-btn:hover {\n\n            box-shadow: var(--neu-inset);\n\n            color: #d93025;\n\n        }\n\n        \n\n        /* Main Container layout */\n\n        .app-container {\n\n            display: flex;\n\n            flex: 1;\n\n            min-height: 0;\n\n        }\n\n        \n\n        /* Left sidebar */\n\n        .sidebar {\n\n            width: 240px;\n\n            background-color: var(--surface);\n\n            padding: 24px 16px;\n\n            display: flex;\n\n            flex-direction: column;\n\n            gap: 12px;\n\n            box-sizing: border-box;\n\n        }\n\n        .compose-btn {\n\n            background: linear-gradient(135deg, #ff416c, #ff4b2b);\n\n            border: none;\n\n            color: #ffffff;\n\n            font-weight: bold;\n\n            padding: 12px;\n\n            border-radius: var(--r2);\n\n            cursor: pointer;\n\n            text-align: center;\n\n            font-size: 14px;\n\n            box-shadow: 4px 4px 10px rgba(255, 75, 43, 0.3);\n\n            transition: all 0.3s;\n\n        }\n\n        .compose-btn:hover {\n\n            transform: translateY(-1px);\n\n            box-shadow: 6px 6px 15px rgba(255, 75, 43, 0.45);\n\n        }\n\n        .sidebar-item {\n\n            padding: 12px 16px;\n\n            border-radius: var(--r2);\n\n            cursor: pointer;\n\n            display: flex;\n\n            align-items: center;\n\n            gap: 12px;\n\n            font-size: 14px;\n\n            color: var(--text-secondary);\n\n            transition: all 0.2s;\n\n        }\n\n        .sidebar-item:hover, .sidebar-item.active {\n\n            box-shadow: var(--neu-inset);\n\n            color: var(--primary);\n\n            background-color: transparent;\n\n        }\n\n        \n\n        /* Middle Pane (List View) */\n\n        .inbox-pane {\n\n            width: 400px;\n\n            display: flex;\n\n            flex-direction: column;\n\n            min-height: 0;\n\n            background: var(--bg);\n\n        }\n\n        .inbox-list {\n\n            flex: 1;\n\n            overflow-y: auto;\n\n            padding: 6px 0;\n\n        }\n\n        .mail-card {\n\n            margin: 12px 16px;\n\n            padding: 16px;\n\n            background-color: var(--surface);\n\n            border-radius: var(--r);\n\n            box-shadow: var(--neu-flat);\n\n            cursor: pointer;\n\n            transition: all 0.25s ease;\n\n            border-left: 4px solid transparent;\n\n        }\n\n        .mail-card:hover {\n\n            transform: translateY(-2px);\n\n        }\n\n        .mail-card.selected {\n\n            box-shadow: var(--neu-inset);\n\n            border-left: 4px solid var(--primary);\n\n            transform: none;\n\n        }\n\n        .mail-header {\n\n            display: flex;\n\n            justify-content: space-between;\n\n            align-items: baseline;\n\n            margin-bottom: 6px;\n\n        }\n\n        .mail-sender {\n\n            font-weight: 700;\n\n            font-size: 13.5px;\n\n            color: var(--text-primary);\n\n            overflow: hidden;\n\n            text-overflow: ellipsis;\n\n            white-space: nowrap;\n\n            max-width: 240px;\n\n        }\n\n        .mail-date {\n\n            font-size: 11px;\n\n            color: var(--text-muted);\n\n            font-weight: 500;\n\n        }\n\n        .mail-subject {\n\n            font-size: 12.5px;\n\n            color: var(--primary);\n\n            font-weight: 600;\n\n            margin-bottom: 4px;\n\n            overflow: hidden;\n\n            text-overflow: ellipsis;\n\n            white-space: nowrap;\n\n        }\n\n        .mail-snippet {\n\n            font-size: 12px;\n\n            color: var(--text-secondary);\n\n            line-height: 1.4;\n\n            display: -webkit-box;\n\n            -webkit-line-clamp: 2;\n\n            -webkit-box-orient: vertical;\n\n            overflow: hidden;\n\n        }\n\n        \n\n        /* Right Pane (Detail View) */\n\n        .detail-pane {\n\n            flex: 1;\n\n            display: flex;\n\n            flex-direction: column;\n\n            min-height: 0;\n\n            background-color: var(--bg);\n\n        }\n\n        .detail-header {\n\n            padding: 24px;\n\n            background-color: var(--surface);\n\n            border-radius: var(--r);\n\n            margin: 20px 20px 10px 20px;\n\n            box-shadow: var(--neu-flat);\n\n        }\n\n        .detail-subject {\n\n            font-size: 18px;\n\n            font-weight: 800;\n\n            color: var(--primary);\n\n            margin-bottom: 8px;\n\n        }\n\n        .detail-meta {\n\n            display: flex;\n\n            justify-content: space-between;\n\n            align-items: center;\n\n        }\n\n        .detail-sender {\n\n            font-weight: 700;\n\n            font-size: 14px;\n\n            color: var(--text-primary);\n\n        }\n\n        .detail-date {\n\n            font-size: 12px;\n\n            color: var(--text-muted);\n\n        }\n\n        .detail-body-container {\n\n            flex: 1;\n\n            padding: 24px;\n\n            background-color: var(--surface);\n\n            border-radius: var(--r);\n\n            margin: 10px 20px 20px 20px;\n\n            box-shadow: var(--neu-flat);\n\n            overflow-y: auto;\n\n        }\n\n        .detail-iframe {\n\n            width: 100%;\n\n            height: 100%;\n\n            border: none;\n\n            background-color: transparent;\n\n        }\n\n        \n\n        /* Empty States */\n\n        .empty-state {\n\n            display: flex;\n\n            flex-direction: column;\n\n            justify-content: center;\n\n            align-items: center;\n\n            height: 100%;\n\n            color: var(--text-muted);\n\n            text-align: center;\n\n            padding: 40px;\n\n            box-sizing: border-box;\n\n        }\n\n        .empty-icon {\n\n            font-size: 48px;\n\n            margin-bottom: 16px;\n\n            opacity: 0.7;\n\n        }\n\n        \n\n        /* Compose Modal Overlay */\n\n        .modal-overlay {\n\n            position: fixed;\n\n            top: 0;\n\n            left: 0;\n\n            right: 0;\n\n            bottom: 0;\n\n            background: rgba(236, 240, 243, 0.75);\n\n            backdrop-filter: blur(4px);\n\n            display: none;\n\n            justify-content: center;\n\n            align-items: center;\n\n            z-index: 1000;\n\n        }\n\n        .modal-card {\n\n            background-color: var(--surface);\n\n            border-radius: var(--r);\n\n            width: 520px;\n\n            max-width: 90%;\n\n            display: flex;\n\n            flex-direction: column;\n\n            box-shadow: var(--neu-flat);\n\n            overflow: hidden;\n\n        }\n\n        .modal-header {\n\n            padding: 18px 24px;\n\n            border-bottom: 1px solid var(--border);\n\n            display: flex;\n\n            justify-content: space-between;\n\n            align-items: center;\n\n        }\n\n        .modal-title {\n\n            font-weight: 800;\n\n            color: var(--primary);\n\n            font-size: 16px;\n\n        }\n\n        .modal-close {\n\n            background: transparent;\n\n            border: none;\n\n            color: var(--text-secondary);\n\n            cursor: pointer;\n\n            font-size: 18px;\n\n            font-weight: bold;\n\n        }\n\n        .modal-body {\n\n            padding: 24px;\n\n            display: flex;\n\n            flex-direction: column;\n\n            gap: 16px;\n\n        }\n\n        .form-group {\n\n            display: flex;\n\n            flex-direction: column;\n\n            gap: 6px;\n\n        }\n\n        .form-group label {\n\n            font-size: 12px;\n\n            font-weight: 700;\n\n            color: var(--text-secondary);\n\n        }\n\n        .form-input, .form-textarea {\n\n            background-color: var(--surface);\n\n            border: none;\n\n            border-radius: var(--r2);\n\n            padding: 10px 14px;\n\n            color: var(--text-primary);\n\n            outline: none;\n\n            font-size: 14px;\n\n            box-shadow: var(--neu-inset);\n\n        }\n\n        .form-textarea {\n\n            height: 180px;\n\n            resize: none;\n\n        }\n\n        .modal-footer {\n\n            padding: 18px 24px;\n\n            border-top: 1px solid var(--border);\n\n            display: flex;\n\n            justify-content: flex-end;\n\n            gap: 12px;\n\n        }\n\n        .btn-cancel {\n\n            background: var(--surface);\n\n            border: none;\n\n            color: var(--text-secondary);\n\n            padding: 10px 20px;\n\n            border-radius: var(--r2);\n\n            cursor: pointer;\n\n            font-weight: bold;\n\n            box-shadow: var(--neu-flat);\n\n            transition: all 0.2s;\n\n        }\n\n        .btn-cancel:hover {\n\n            box-shadow: var(--neu-inset);\n\n        }\n\n        .btn-send {\n\n            background: linear-gradient(135deg, #ff416c, #ff4b2b);\n\n            border: none;\n\n            color: #ffffff;\n\n            font-weight: bold;\n\n            padding: 10px 24px;\n\n            border-radius: var(--r2);\n\n            cursor: pointer;\n\n            box-shadow: 4px 4px 10px rgba(255, 75, 43, 0.3);\n\n            transition: all 0.2s;\n\n        }\n\n        .btn-send:hover {\n\n            box-shadow: 6px 6px 15px rgba(255, 75, 43, 0.45);\n\n        }\n\n    </style>\n\n</head>\n\n<body>\n\n    <header>\n\n        <div class="header-logo">📧 ELEVEN GMAIL</div>\n\n        <input type="text" class="search-bar" id="search-inp" placeholder="Search..." oninput="filterEmails()">\n\n        <button class="refresh-btn" onclick="fetchEmails()">↻ Refresh</button>\n\n    </header>\n\n    \n\n    <div class="app-container">\n\n        <div class="sidebar">\n\n            <button class="compose-btn" onclick="openCompose()">+ Compose</button>\n\n            <div class="sidebar-item active" id="tab-inbox" onclick="switchFolder(\'inbox\')">📥 Inbox</div>\n\n            <div class="sidebar-item" id="tab-sent" onclick="switchFolder(\'sent\')">📤 Sent</div>\n\n        </div>\n\n        \n\n        <div class="inbox-pane">\n\n            <div class="inbox-list" id="email-list-container">\n\n                <div class="empty-state">\n\n                    <div class="empty-icon">⏳</div>\n\n                    <div>Loading inbox...</div>\n\n                </div>\n\n            </div>\n\n        </div>\n\n        \n\n        <div class="detail-pane" id="email-detail-pane">\n\n            <div class="empty-state">\n\n                <div class="empty-icon">✉</div>\n\n                <div>Select an email to read.</div>\n\n            </div>\n\n        </div>\n\n    </div>\n\n    \n\n    <div class="modal-overlay" id="compose-modal">\n\n        <div class="modal-card">\n\n            <div class="modal-header">\n\n                <div class="modal-title">New Message</div>\n\n                <button class="modal-close" onclick="closeCompose()">✕</button>\n\n            </div>\n\n            <div class="modal-body">\n\n                <div class="form-group">\n\n                    <label>To</label>\n\n                    <input type="text" class="form-input" id="msg-to" placeholder="email@example.com">\n\n                </div>\n\n                <div class="form-group">\n\n                    <label>Subject</label>\n\n                    <input type="text" class="form-input" id="msg-subject" placeholder="Subject">\n\n                </div>\n\n                <div class="form-group">\n\n                    <label>Message</label>\n\n                    <textarea class="form-textarea" id="msg-body" placeholder="Write something..."></textarea>\n\n                </div>\n\n            </div>\n\n            <div class="modal-footer">\n\n                <button class="btn-cancel" onclick="closeCompose()">Cancel</button>\n\n                <button class="btn-send" id="send-email-btn" onclick="sendEmail()">Send</button>\n\n            </div>\n\n        </div>\n\n    </div>\n\n\n\n    <script>\n\n        let allEmails = [];\n\n        window.addEventListener(\'message\', function(e) {\n\n            if (!e.data) return;\n\n            if (e.data.event === \'emailsList\') {\n\n                allEmails = e.data.data || [];\n\n                renderEmailList(allEmails);\n\n            } else if (e.data.event === \'emailDetail\') {\n\n                renderEmailDetail(e.data.data);\n\n            } else if (e.data.event === \'emailSendResult\') {\n\n                let res = e.data.data;\n\n                document.getElementById(\'send-email-btn\').innerText = "Send";\n\n                document.getElementById(\'send-email-btn\').disabled = false;\n\n                if (res.status === \'ok\') { alert(res.message); closeCompose(); }\n\n                else { alert("Error: " + res.message); }\n\n            }\n\n        });\n\n        \n\n        let currentFolder = \'inbox\';\n\n        function switchFolder(folder) {\n\n            if (folder === currentFolder) return;\n\n            currentFolder = folder;\n\n            \n\n            document.querySelectorAll(\'.sidebar-item\').forEach(item => item.classList.remove(\'active\'));\n\n            if (folder === \'inbox\') {\n\n                document.getElementById(\'tab-inbox\').classList.add(\'active\');\n\n            } else if (folder === \'sent\') {\n\n                document.getElementById(\'tab-sent\').classList.add(\'active\');\n\n            }\n\n            \n\n            document.getElementById(\'email-list-container\').innerHTML = \n\n                \'<div class="empty-state">\' +\n\n                    \'<div class="empty-icon">⏳</div>\' +\n\n                    \'<div>Loading \' + folder + \' emails...</div>\' +\n\n                \'</div>\';\n\n            \n\n            window.parent.postMessage({ action: \'fetchEmails\', count: 15, folder: folder }, \'*\');\n\n        }\n\n\n\n        function fetchEmails() {\n\n            document.getElementById(\'email-list-container\').innerHTML = \n\n                \'<div class="empty-state">\' +\n\n                    \'<div class="empty-icon">⏳</div>\' +\n\n                    \'<div>Fetching latest emails...</div>\' +\n\n                \'</div>\';\n\n            window.parent.postMessage({ action: \'fetchEmails\', count: 15, folder: currentFolder }, \'*\');\n\n        }\n\n        \n\n        function filterEmails() {\n\n            let q = document.getElementById(\'search-inp\').value.toLowerCase().trim();\n\n            if (!q) { renderEmailList(allEmails); return; }\n\n            let filtered = allEmails.filter(e => \n\n                e.sender.toLowerCase().includes(q) || \n\n                e.subject.toLowerCase().includes(q) ||\n\n                (e.snippet && e.snippet.toLowerCase().includes(q))\n\n            );\n\n            renderEmailList(filtered);\n\n        }\n\n        \n\n        function renderEmailList(emails) {\n\n            let container = document.getElementById(\'email-list-container\');\n\n            if (!emails || emails.length === 0) {\n\n                container.innerHTML = \n\n                    \'<div class="empty-state">\' +\n\n                        \'<div class="empty-icon">✉</div>\' +\n\n                        \'<div>No emails found.</div>\' +\n\n                    \'</div>\';\n\n                return;\n\n            }\n\n            let html = \'\';\n\n            emails.forEach(e => {\n\n                let senderClean = e.sender.split(\'<\')[0].trim().replace(/"/g, \'\');\n\n                let formattedDate = e.date.split(\' \').slice(1,4).join(\' \');\n\n                html += \n\n                    \'<div class="mail-card" id="card-\' + e.uid + \'" onclick="selectEmail(`\' + e.uid + \'`)">\' +\n\n                        \'<div class="mail-header">\' +\n\n                            \'<div class="mail-sender">\' + senderClean + \'</div>\' +\n\n                            \'<div class="mail-date">\' + formattedDate + \'</div>\' +\n\n                        \'</div>\' +\n\n                        \'<div class="mail-subject">\' + e.subject + \'</div>\' +\n\n                        \'<div class="mail-snippet">\' + (e.snippet || \'Click to view body...\') + \'</div>\' +\n\n                    \'</div>\';\n\n            });\n\n            container.innerHTML = html;\n\n        }\n\n        \n\n        function selectEmail(uid) {\n\n            document.querySelectorAll(\'.mail-card\').forEach(c => c.classList.remove(\'selected\'));\n\n            let activeCard = document.getElementById(\'card-\' + uid);\n\n            if (activeCard) activeCard.classList.add(\'selected\');\n\n            \n\n            document.getElementById(\'email-detail-pane\').innerHTML = \n\n                \'<div class="empty-state">\' +\n\n                    \'<div class="empty-icon">⏳</div>\' +\n\n                    \'<div>Loading email body...</div>\' +\n\n                \'</div>\';\n\n            window.parent.postMessage({ action: \'readEmail\', uid: uid }, \'*\');\n\n        }\n\n        \n\n        function renderEmailDetail(data) {\n\n            if (!data) return;\n\n            let pane = document.getElementById(\'email-detail-pane\');\n\n            let senderHtml = data.sender.replace(/</g, \'&lt;\').replace(/>/g, \'&gt;\');\n\n            pane.innerHTML = \n\n                \'<div class="detail-header">\' +\n\n                    \'<div class="detail-subject">\' + data.subject + \'</div>\' +\n\n                    \'<div class="detail-meta">\' +\n\n                        \'<div class="detail-sender">From: <span style="color:var(--primary);">\' + senderHtml + \'</span></div>\' +\n\n                        \'<div class="detail-date">\' + data.date + \'</div>\' +\n\n                    \'</div>\' +\n\n                \'</div>\' +\n\n                \'<div class="detail-body-container">\' +\n\n                    \'<iframe class="detail-iframe" id="detail-body-iframe"></iframe>\' +\n\n                \'</div>\';\n\n            \n\n            let iframe = document.getElementById(\'detail-body-iframe\');\n\n            if (iframe) {\n\n                let doc = iframe.contentDocument || iframe.contentWindow.document;\n\n                doc.open();\n\n                doc.write(\n\n                    \'<html>\' +\n\n                    \'<head>\' +\n\n                        \'<style>\' +\n\n                            \'body { \' +\n\n                                \'background-color: transparent !important; \' +\n\n                                \'color: #2d3748 !important; \' +\n\n                                \'font-family: sans-serif; \' +\n\n                                \'line-height: 1.6;\' +\n\n                            \'}\' +\n\n                            \'a { color: #ea4335; }\' +\n\n                        \'</style>\' +\n\n                    \'</head>\' +\n\n                    \'<body>\' + data.body + \'</body>\' +\n\n                    \'</html>\'\n\n                );\n\n                doc.close();\n\n            }\n\n        }\n\n        \n\n        function openCompose() { document.getElementById(\'compose-modal\').style.display = \'flex\'; }\n\n        function closeCompose() { document.getElementById(\'compose-modal\').style.display = \'none\'; }\n\n        \n\n        function sendEmail() {\n\n            let to = document.getElementById(\'msg-to\').value.trim();\n\n            let subject = document.getElementById(\'msg-subject\').value.trim();\n\n            let body = document.getElementById(\'msg-body\').value.trim();\n\n            if (!to || !subject || !body) { alert("Fill all fields."); return; }\n\n            document.getElementById(\'send-email-btn\').innerText = "Sending...";\n\n            document.getElementById(\'send-email-btn\').disabled = true;\n\n            window.parent.postMessage({ action: \'sendEmailDirect\', to, subject, body }, \'*\');\n\n        }\n\n        \n\n        const _PREFETCHED = PREFETCHED_EMAILS_PLACEHOLDER;\n\n        const _SETUP_ERROR = SETUP_ERROR_PLACEHOLDER;\n\n        function loadPrefetched() {\n\n          if (_SETUP_ERROR) {\n\n            document.getElementById(\'email-list-container\').innerHTML =\n\n              \'<div class="empty-state">\'+\n\n              \'<div class="empty-icon">⚠️</div>\'+\n\n              \'<div style="color:#ea4335;font-weight:600;text-align:center;padding:0 24px;">\' + _SETUP_ERROR + \'</div>\'+\n\n              \'</div>\';\n\n            return;\n\n          }\n\n          if (_PREFETCHED && _PREFETCHED.length > 0) {\n\n            allEmails = _PREFETCHED;\n\n            renderEmailList(allEmails);\n\n          } else {\n\n            fetchEmails();\n\n          }\n\n        }\n\n        loadPrefetched();\n\n    </script>\n\n</body>\n\n</html>'
    html = html.replace('PREFETCHED_EMAILS_PLACEHOLDER', _emails_json)
    html = html.replace('SETUP_ERROR_PLACEHOLDER', _error_json)
    return html

# WARNING: Decompyle incomplete
