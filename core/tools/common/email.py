'''
core/tools/common/email.py - Universal Email Automation & Interactive Dashboard Controller for Eleven, MJ, and Nova.
'''

import os
import re
import smtplib
import imaplib
import email
import json
import time
import logging
import pathlib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import decode_header
from typing import (List, Dict, Any, Optional)
from core.config import ROOT_DIR
from core.bridge.emitters import safe_bridge_emit
log = logging.getLogger('Core.Tools.Email')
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

def fetch_emails(count: int=10, folder: str='INBOX') -> List[Dict[str, Any]]:
    """Fetch the latest 'count' emails from GMail inbox using IMAP."""

    GMAIL_ID = os.environ.get('GMAIL_ID', '').strip()
    APP_PASS = os.environ.get('APP_PASS', '').strip()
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
            log.warning('GMail IMAP authentication failed - check 16-character Google App Password.')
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
            log.warning('GMail IMAP authentication failed - check 16-character Google App Password.')
        else:
            log.error(f'IMAP fetch error: {e}')
    return emails

def read_email(uid: str) -> Dict[str, Any]:
    '''Read full email body (HTML preferred) by UID using IMAP.'''

    GMAIL_ID = os.environ.get('GMAIL_ID', '').strip()
    APP_PASS = os.environ.get('APP_PASS', '').strip()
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

def send_email_direct(to_email: str, subject: str, message: str, cc_email: Optional[str]=None) -> Dict[str, Any]:
    '''Send an email directly via SMTP.'''

    if not validate_email(to_email):
        return {'status': 'error', 'message': f"Recipient email '{to_email}' is invalid."}
    if cc_email and not validate_email(cc_email):
        return {'status': 'error', 'message': f"CC email '{cc_email}' is invalid."}
    GMAIL_ID = os.environ.get('GMAIL_ID', '').strip()
    APP_PASS = os.environ.get('APP_PASS', '').strip()
    if not GMAIL_ID or not APP_PASS:
        return {'status': 'error', 'message': 'GMAIL_ID or APP_PASS environment variables not configured.'}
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
        log.error(f'SMTP send error: {e}')
        return {'status': 'error', 'message': str(e)}
    return {'status': 'ok', 'message': f'Email successfully sent to {to_email}!'}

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

def get_email_dashboard_html(prefetched_emails: Optional[List[Dict[str, Any]]]=None, setup_error: str='') -> str:
    '''Generate the full premium white-neumorphism HTML interface for the Email Client.'''

    _emails_json = json.dumps(prefetched_emails or [])
    _error_json = json.dumps(setup_error or '')
    html = '<!DOCTYPE html>\n<html lang="en">\n<head>\n    <meta charset="UTF-8">\n    <title>GMail Client</title>\n    <style>\n        :root {\n            --bg: #ecf0f3;\n            --surface: #ecf0f3;\n            --primary: #ea4335;\n            --primary-glow: rgba(234, 67, 53, 0.15);\n            --border: #d1d9e6;\n            --text-primary: #2d3748;\n            --text-secondary: #4a5568;\n            --text-muted: #718096;\n            --r: 16px;\n            --r2: 8px;\n            --neu-flat: 6px 6px 12px #d1d9e6, -6px -6px 12px #ffffff;\n            --neu-inset: inset 4px 4px 8px #d1d9e6, inset -4px -4px 8px #ffffff;\n        }\n        body {\n            margin: 0;\n            padding: 0;\n            background-color: var(--bg);\n            color: var(--text-primary);\n            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;\n            height: 100vh;\n            display: flex;\n            flex-direction: column;\n            overflow: hidden;\n        }\n        /* Top Navigation Header */\n        header {\n            background-color: var(--surface);\n            padding: 12px 24px;\n            display: flex;\n            align-items: center;\n            justify-content: space-between;\n            height: 64px;\n            box-sizing: border-box;\n            box-shadow: 0 4px 10px rgba(0,0,0,0.03);\n            z-index: 10;\n        }\n        .header-logo {\n            font-family: sans-serif;\n            font-size: 18px;\n            font-weight: 800;\n            color: var(--primary);\n            letter-spacing: 1px;\n            display: flex;\n            align-items: center;\n            gap: 8px;\n        }\n        .search-bar {\n            background-color: var(--surface);\n            border: none;\n            border-radius: var(--r2);\n            padding: 8px 16px;\n            width: 380px;\n            color: var(--text-primary);\n            box-sizing: border-box;\n            outline: none;\n            box-shadow: var(--neu-inset);\n            font-size: 13.5px;\n            transition: all 0.3s;\n        }\n        .refresh-btn {\n            background: var(--surface);\n            border: none;\n            color: var(--primary);\n            padding: 8px 18px;\n            border-radius: var(--r2);\n            cursor: pointer;\n            font-weight: bold;\n            font-size: 12px;\n            display: flex;\n            align-items: center;\n            gap: 6px;\n            box-shadow: var(--neu-flat);\n            transition: all 0.3s;\n        }\n        .refresh-btn:hover {\n            box-shadow: var(--neu-inset);\n            color: #d93025;\n        }\n        \n        /* Main Container layout */\n        .app-container {\n            display: flex;\n            flex: 1;\n            min-height: 0;\n        }\n        \n        /* Left sidebar */\n        .sidebar {\n            width: 240px;\n            background-color: var(--surface);\n            padding: 24px 16px;\n            display: flex;\n            flex-direction: column;\n            gap: 12px;\n            box-sizing: border-box;\n        }\n        .compose-btn {\n            background: linear-gradient(135deg, #ff416c, #ff4b2b);\n            border: none;\n            color: #ffffff;\n            font-weight: bold;\n            padding: 12px;\n            border-radius: var(--r2);\n            cursor: pointer;\n            text-align: center;\n            font-size: 14px;\n            box-shadow: 4px 4px 10px rgba(255, 75, 43, 0.3);\n            transition: all 0.3s;\n        }\n        .compose-btn:hover {\n            transform: translateY(-1px);\n            box-shadow: 6px 6px 15px rgba(255, 75, 43, 0.45);\n        }\n        .sidebar-item {\n            padding: 12px 16px;\n            border-radius: var(--r2);\n            cursor: pointer;\n            display: flex;\n            align-items: center;\n            gap: 12px;\n            font-size: 14px;\n            color: var(--text-secondary);\n            transition: all 0.2s;\n        }\n        .sidebar-item:hover, .sidebar-item.active {\n            box-shadow: var(--neu-inset);\n            color: var(--primary);\n            background-color: transparent;\n        }\n        \n        /* Middle Pane (List View) */\n        .inbox-pane {\n            width: 400px;\n            display: flex;\n            flex-direction: column;\n            min-height: 0;\n            background: var(--bg);\n        }\n        .inbox-list {\n            flex: 1;\n            overflow-y: auto;\n            padding: 6px 0;\n        }\n        .mail-card {\n            margin: 12px 16px;\n            padding: 16px;\n            background-color: var(--surface);\n            border-radius: var(--r);\n            box-shadow: var(--neu-flat);\n            cursor: pointer;\n            transition: all 0.25s ease;\n            border-left: 4px solid transparent;\n        }\n        .mail-card:hover {\n            transform: translateY(-2px);\n        }\n        .mail-card.selected {\n            box-shadow: var(--neu-inset);\n            border-left: 4px solid var(--primary);\n            transform: none;\n        }\n        .mail-header {\n            display: flex;\n            justify-content: space-between;\n            align-items: baseline;\n            margin-bottom: 6px;\n        }\n        .mail-sender {\n            font-weight: 700;\n            font-size: 13.5px;\n            color: var(--text-primary);\n            overflow: hidden;\n            text-overflow: ellipsis;\n            white-space: nowrap;\n            max-width: 240px;\n        }\n        .mail-date {\n            font-size: 11px;\n            color: var(--text-muted);\n            font-weight: 500;\n        }\n        .mail-subject {\n            font-size: 12.5px;\n            color: var(--primary);\n            font-weight: 600;\n            margin-bottom: 4px;\n            overflow: hidden;\n            text-overflow: ellipsis;\n            white-space: nowrap;\n        }\n        .mail-snippet {\n            font-size: 12px;\n            color: var(--text-secondary);\n            line-height: 1.4;\n            display: -webkit-box;\n            -webkit-line-clamp: 2;\n            -webkit-box-orient: vertical;\n            overflow: hidden;\n        }\n        \n        /* Right Pane (Detail View) */\n        .detail-pane {\n            flex: 1;\n            display: flex;\n            flex-direction: column;\n            min-height: 0;\n            background-color: var(--bg);\n        }\n        .detail-header {\n            padding: 24px;\n            background-color: var(--surface);\n            border-radius: var(--r);\n            margin: 20px 20px 10px 20px;\n            box-shadow: var(--neu-flat);\n        }\n        .detail-subject {\n            font-size: 18px;\n            font-weight: 800;\n            color: var(--primary);\n            margin-bottom: 8px;\n        }\n        .detail-meta {\n            display: flex;\n            justify-content: space-between;\n            align-items: center;\n        }\n        .detail-sender {\n            font-weight: 700;\n            font-size: 14px;\n            color: var(--text-primary);\n        }\n        .detail-date {\n            font-size: 12px;\n            color: var(--text-muted);\n        }\n        .detail-body-container {\n            flex: 1;\n            padding: 24px;\n            background-color: var(--surface);\n            border-radius: var(--r);\n            margin: 10px 20px 20px 20px;\n            box-shadow: var(--neu-flat);\n            overflow-y: auto;\n        }\n        .detail-iframe {\n            width: 100%;\n            height: 100%;\n            border: none;\n            background-color: transparent;\n        }\n        \n        /* Empty States */\n        .empty-state {\n            display: flex;\n            flex-direction: column;\n            justify-content: center;\n            align-items: center;\n            height: 100%;\n            color: var(--text-muted);\n            text-align: center;\n            padding: 40px;\n            box-sizing: border-box;\n        }\n        .empty-icon {\n            font-size: 48px;\n            margin-bottom: 16px;\n            opacity: 0.7;\n        }\n        \n        /* Compose Modal Overlay */\n        .modal-overlay {\n            position: fixed;\n            top: 0;\n            left: 0;\n            right: 0;\n            bottom: 0;\n            background: rgba(236, 240, 243, 0.75);\n            backdrop-filter: blur(4px);\n            display: none;\n            justify-content: center;\n            align-items: center;\n            z-index: 1000;\n        }\n        .modal-card {\n            background-color: var(--surface);\n            border-radius: var(--r);\n            width: 520px;\n            max-width: 90%;\n            display: flex;\n            flex-direction: column;\n            box-shadow: var(--neu-flat);\n            overflow: hidden;\n        }\n        .modal-header {\n            padding: 18px 24px;\n            border-bottom: 1px solid var(--border);\n            display: flex;\n            justify-content: space-between;\n            align-items: center;\n        }\n        .modal-title {\n            font-weight: 800;\n            color: var(--primary);\n            font-size: 16px;\n        }\n        .modal-close {\n            background: transparent;\n            border: none;\n            color: var(--text-secondary);\n            cursor: pointer;\n            font-size: 18px;\n            font-weight: bold;\n        }\n        .modal-body {\n            padding: 24px;\n            display: flex;\n            flex-direction: column;\n            gap: 16px;\n        }\n        .form-group {\n            display: flex;\n            flex-direction: column;\n            gap: 6px;\n        }\n        .form-group label {\n            font-size: 12px;\n            font-weight: 700;\n            color: var(--text-secondary);\n        }\n        .form-input, .form-textarea {\n            background-color: var(--surface);\n            border: none;\n            border-radius: var(--r2);\n            padding: 10px 14px;\n            color: var(--text-primary);\n            outline: none;\n            font-size: 14px;\n            box-shadow: var(--neu-inset);\n        }\n        .form-textarea {\n            height: 180px;\n            resize: none;\n        }\n        .modal-footer {\n            padding: 18px 24px;\n            border-top: 1px solid var(--border);\n            display: flex;\n            justify-content: flex-end;\n            gap: 12px;\n        }\n        .btn-cancel {\n            background: var(--surface);\n            border: none;\n            color: var(--text-secondary);\n            padding: 10px 20px;\n            border-radius: var(--r2);\n            cursor: pointer;\n            font-weight: bold;\n            box-shadow: var(--neu-flat);\n            transition: all 0.2s;\n        }\n        .btn-cancel:hover {\n            box-shadow: var(--neu-inset);\n        }\n        .btn-send {\n            background: linear-gradient(135deg, #ff416c, #ff4b2b);\n            border: none;\n            color: #ffffff;\n            font-weight: bold;\n            padding: 10px 24px;\n            border-radius: var(--r2);\n            cursor: pointer;\n            box-shadow: 4px 4px 10px rgba(255, 75, 43, 0.3);\n            transition: all 0.2s;\n        }\n        .btn-send:hover {\n            box-shadow: 6px 6px 15px rgba(255, 75, 43, 0.45);\n        }\n    </style>\n</head>\n<body>\n    <header>\n        <div class="header-logo">📧 GMAIL WORKSPACE</div>\n        <input type="text" class="search-bar" id="search-inp" placeholder="Search emails..." oninput="filterEmails()">\n        <button class="refresh-btn" onclick="fetchEmails()">↻ Refresh</button>\n    </header>\n    \n    <div class="app-container">\n        <div class="sidebar">\n            <button class="compose-btn" onclick="openCompose()">+ Compose</button>\n            <div class="sidebar-item active" id="tab-inbox" onclick="switchFolder(\'inbox\')">📥 Inbox</div>\n            <div class="sidebar-item" id="tab-sent" onclick="switchFolder(\'sent\')">📤 Sent</div>\n        </div>\n        \n        <div class="inbox-pane">\n            <div class="inbox-list" id="email-list-container">\n                <div class="empty-state">\n                    <div class="empty-icon">⏳</div>\n                    <div>Loading inbox...</div>\n                </div>\n            </div>\n        </div>\n        \n        <div class="detail-pane" id="email-detail-pane">\n            <div class="empty-state">\n                <div class="empty-icon">✉</div>\n                <div>Select an email to read.</div>\n            </div>\n        </div>\n    </div>\n    \n    <div class="modal-overlay" id="compose-modal">\n        <div class="modal-card">\n            <div class="modal-header">\n                <div class="modal-title">New Message</div>\n                <button class="modal-close" onclick="closeCompose()">✕</button>\n            </div>\n            <div class="modal-body">\n                <div class="form-group">\n                    <label>To</label>\n                    <input type="text" class="form-input" id="msg-to" placeholder="email@example.com">\n                </div>\n                <div class="form-group">\n                    <label>Subject</label>\n                    <input type="text" class="form-input" id="msg-subject" placeholder="Subject">\n                </div>\n                <div class="form-group">\n                    <label>Message</label>\n                    <textarea class="form-textarea" id="msg-body" placeholder="Write something..."></textarea>\n                </div>\n            </div>\n            <div class="modal-footer">\n                <button class="btn-cancel" onclick="closeCompose()">Cancel</button>\n                <button class="btn-send" id="send-email-btn" onclick="sendEmail()">Send</button>\n            </div>\n        </div>\n    </div>\n\n    <script>\n        let allEmails = [];\n        window.addEventListener(\'message\', function(e) {\n            if (!e.data) return;\n            if (e.data.event === \'emailsList\') {\n                allEmails = e.data.data || [];\n                renderEmailList(allEmails);\n            } else if (e.data.event === \'emailDetail\') {\n                renderEmailDetail(e.data.data);\n            } else if (e.data.event === \'emailSendResult\') {\n                let res = e.data.data;\n                document.getElementById(\'send-email-btn\').innerText = "Send";\n                document.getElementById(\'send-email-btn\').disabled = false;\n                if (res.status === \'ok\') { alert(res.message); closeCompose(); }\n                else { alert("Error: " + res.message); }\n            }\n        });\n        \n        let currentFolder = \'inbox\';\n        function switchFolder(folder) {\n            if (folder === currentFolder) return;\n            currentFolder = folder;\n            \n            document.querySelectorAll(\'.sidebar-item\').forEach(item => item.classList.remove(\'active\'));\n            if (folder === \'inbox\') {\n                document.getElementById(\'tab-inbox\').classList.add(\'active\');\n            } else if (folder === \'sent\') {\n                document.getElementById(\'tab-sent\').classList.add(\'active\');\n            }\n            \n            document.getElementById(\'email-list-container\').innerHTML = \n                \'<div class="empty-state">\' +\n                    \'<div class="empty-icon">⏳</div>\' +\n                    \'<div>Loading \' + folder + \' emails...</div>\' +\n                \'</div>\';\n            \n            window.parent.postMessage({ action: \'fetchEmails\', count: 15, folder: folder }, \'*\');\n        }\n\n        function fetchEmails() {\n            document.getElementById(\'email-list-container\').innerHTML = \n                \'<div class="empty-state">\' +\n                    \'<div class="empty-icon">⏳</div>\' +\n                    \'<div>Fetching latest emails...</div>\' +\n                \'</div>\';\n            window.parent.postMessage({ action: \'fetchEmails\', count: 15, folder: currentFolder }, \'*\');\n        }\n        \n        function filterEmails() {\n            let q = document.getElementById(\'search-inp\').value.toLowerCase().trim();\n            if (!q) { renderEmailList(allEmails); return; }\n            let filtered = allEmails.filter(e => \n                e.sender.toLowerCase().includes(q) || \n                e.subject.toLowerCase().includes(q) ||\n                (e.snippet && e.snippet.toLowerCase().includes(q))\n            );\n            renderEmailList(filtered);\n        }\n        \n        function renderEmailList(emails) {\n            let container = document.getElementById(\'email-list-container\');\n            if (!emails || emails.length === 0) {\n                container.innerHTML = \n                    \'<div class="empty-state">\' +\n                        \'<div class="empty-icon">✉</div>\' +\n                        \'<div>No emails found.</div>\' +\n                    \'</div>\';\n                return;\n            }\n            let html = \'\';\n            emails.forEach(e => {\n                let senderClean = e.sender.split(\'<\')[0].trim().replace(/"/g, \'\');\n                let formattedDate = e.date.split(\' \').slice(1,4).join(\' \');\n                html += \n                    \'<div class="mail-card" id="card-\' + e.uid + \'" onclick="selectEmail(`\' + e.uid + \'`)">\' +\n                        \'<div class="mail-header">\' +\n                            \'<div class="mail-sender">\' + senderClean + \'</div>\' +\n                            \'<div class="mail-date">\' + formattedDate + \'</div>\' +\n                        \'</div>\' +\n                        \'<div class="mail-subject">\' + e.subject + \'</div>\' +\n                        \'<div class="mail-snippet">\' + (e.snippet || \'Click to view body...\') + \'</div>\' +\n                    \'</div>\';\n            });\n            container.innerHTML = html;\n        }\n        \n        function selectEmail(uid) {\n            document.querySelectorAll(\'.mail-card\').forEach(c => c.classList.remove(\'selected\'));\n            let activeCard = document.getElementById(\'card-\' + uid);\n            if (activeCard) activeCard.classList.add(\'selected\');\n            \n            document.getElementById(\'email-detail-pane\').innerHTML = \n                \'<div class="empty-state">\' +\n                    \'<div class="empty-icon">⏳</div>\' +\n                    \'<div>Loading email body...</div>\' +\n                \'</div>\';\n            window.parent.postMessage({ action: \'readEmail\', uid: uid }, \'*\');\n        }\n        \n        function renderEmailDetail(data) {\n            if (!data) return;\n            let pane = document.getElementById(\'email-detail-pane\');\n            let senderHtml = data.sender.replace(/</g, \'&lt;\').replace(/>/g, \'&gt;\');\n            pane.innerHTML = \n                \'<div class="detail-header">\' +\n                    \'<div class="detail-subject">\' + data.subject + \'</div>\' +\n                    \'<div class="detail-meta">\' +\n                        \'<div class="detail-sender">From: <span style="color:var(--primary);">\' + senderHtml + \'</span></div>\' +\n                        \'<div class="detail-date">\' + data.date + \'</div>\' +\n                    \'</div>\' +\n                \'</div>\' +\n                \'<div class="detail-body-container">\' +\n                    \'<iframe class="detail-iframe" id="detail-body-iframe"></iframe>\' +\n                \'</div>\';\n            \n            let iframe = document.getElementById(\'detail-body-iframe\');\n            if (iframe) {\n                let doc = iframe.contentDocument || iframe.contentWindow.document;\n                doc.open();\n                doc.write(\n                    \'<html>\' +\n                    \'<head>\' +\n                        \'<style>\' +\n                            \'body { \' +\n                                \'background-color: transparent !important; \' +\n                                \'color: #2d3748 !important; \' +\n                                \'font-family: sans-serif; \' +\n                                \'line-height: 1.6;\' +\n                            \'}\' +\n                            \'a { color: #ea4335; }\' +\n                        \'</style>\' +\n                    \'</head>\' +\n                    \'<body>\' + (data.body || \'\') + \'</body>\' +\n                    \'</html>\'\n                );\n                doc.close();\n            }\n        }\n        \n        function openCompose() { document.getElementById(\'compose-modal\').style.display = \'flex\'; }\n        function closeCompose() { document.getElementById(\'compose-modal\').style.display = \'none\'; }\n        \n        function sendEmail() {\n            let to = document.getElementById(\'msg-to\').value.trim();\n            let subject = document.getElementById(\'msg-subject\').value.trim();\n            let body = document.getElementById(\'msg-body\').value.trim();\n            if (!to || !subject || !body) { alert("Please fill all required fields."); return; }\n            document.getElementById(\'send-email-btn\').innerText = "Sending...";\n            document.getElementById(\'send-email-btn\').disabled = true;\n            window.parent.postMessage({ action: \'sendEmailDirect\', to: to, subject: subject, body: body }, \'*\');\n        }\n        \n        const _PREFETCHED = PREFETCHED_EMAILS_PLACEHOLDER;\n        const _SETUP_ERROR = SETUP_ERROR_PLACEHOLDER;\n        function loadPrefetched() {\n          if (_SETUP_ERROR) {\n            document.getElementById(\'email-list-container\').innerHTML =\n              \'<div class="empty-state">\'+\n              \'<div class="empty-icon">⚠️</div>\'+\n              \'<div style="color:#ea4335;font-weight:600;text-align:center;padding:0 24px;">\' + _SETUP_ERROR + \'</div>\'+\n              \'</div>\';\n            return;\n          }\n          if (_PREFETCHED && _PREFETCHED.length > 0) {\n            allEmails = _PREFETCHED;\n            renderEmailList(allEmails);\n          } else {\n            fetchEmails();\n          }\n        }\n        loadPrefetched();\n    </script>\n</body>\n</html>'
    html = html.replace('PREFETCHED_EMAILS_PLACEHOLDER', _emails_json)
    html = html.replace('SETUP_ERROR_PLACEHOLDER', _error_json)
    return html

def run(query: str='') -> str:
    """
    Universal email automation & dashboard interface.
    Accepts:
      - '' or 'show' or 'inbox' or 'dashboard' or 'open' or 'view' -> Opens Email Dashboard
      - 'send|TO|SUBJECT|BODY[|CC]'
      - 'fetch|COUNT'
      - 'read|UID'
    """

    query = (query or '').strip()
    if query.startswith(TOOL_PREFIX):
        query = query[len(TOOL_PREFIX):].strip()
    if not query or query.lower() in ('show', 'inbox', 'dashboard', 'open', 'view', 'display', 'gui'):
        action = 'show'
        parts = ['show']
    else:
        parts = [p.strip() for p in query.split('|')]
        action = parts[0].lower()
    if action == 'send':
        if len(parts) < 4:
            return '❌ Query format error: send|TO_EMAIL|SUBJECT|MESSAGE [|CC]'
        to_email = parts[1]
        subject = parts[2]
        message = parts[3]
        cc_email = parts[4] if len(parts) > 4 and parts[4] else None
        res = send_email_direct(to_email, subject, message, cc_email)
        if res.get('status') == 'ok':
            return f'✅ Email successfully send ho gaya Boss! ({to_email})'
        return f'❌ Email error: {res.get('message', 'Unknown error')}'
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
        GMAIL_ID_chk = os.environ.get('GMAIL_ID', '').strip()
        APP_PASS_chk = os.environ.get('APP_PASS', '').strip()
        setup_error = ''
        prefetched_emails = []
        if not GMAIL_ID_chk or not APP_PASS_chk:
            setup_error = 'Gmail credentials set nahi hain Boss. Settings mein GMAIL_ID aur Google App Password set kijiye.'
            log.warning('email:show - GMAIL_ID or APP_PASS not set in environment.')
        else:
            try:
                prefetched_emails = fetch_emails(15)
            except Exception as fe:
                log.warning(f'email:show pre-fetch failed: {fe}')
        html_content = get_email_dashboard_html(prefetched_emails=prefetched_emails, setup_error=setup_error)
        target_paths = [ROOT_DIR / 'email_dashboard.html', ROOT_DIR / 'Eleven' / 'email_dashboard.html', ROOT_DIR / 'MJ' / 'email_dashboard.html', ROOT_DIR / 'Nova' / 'email_dashboard.html', ROOT_DIR / 'products' / 'eleven' / 'ui' / 'email_dashboard.html', ROOT_DIR / 'products' / 'mj' / 'ui' / 'email_dashboard.html', ROOT_DIR / 'products' / 'nova' / 'ui' / 'email_dashboard.html']
        for p in target_paths:
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(html_content, encoding='utf-8')
            except Exception as ex:
                log.warning(f'Could not write email dashboard to {p}: {ex}')
                continue
        dash_url = f'/email_dashboard.html?t={int(time.time())}'
        safe_bridge_emit('displayContent', 'Gmail Inbox', 'iframe', dash_url)
        try:
            import sys
            for mod_name, var_name in (('eleven', 'safe_bridge_emit'), ('mj', 'safe_bridge_emit'), ('nova', 'safe_bridge_emit')):
                if mod_name not in sys.modules:
                    continue
                if hasattr(sys.modules[mod_name], var_name):
                    getattr(sys.modules[mod_name], var_name)('displayContent', 'Gmail Inbox', 'iframe', dash_url)
        except Exception:
            pass
        return '✅ GMail dashboard screen par open kar diya hai Boss!'
    return f"Unknown email action: '{action}'."

# WARNING: Decompyle incomplete
