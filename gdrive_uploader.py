"""Google Drive uploader (Pixora GAS Webhook + OAuth API) and QR Code generator for Christmas Photobooth."""
import base64
import io
import json
import os
import sys
import traceback

import qrcode


ROOT = os.path.dirname(os.path.abspath(__file__))
OAUTH_CLIENT_FILE = os.path.join(ROOT, 'client_secret.json')
TOKEN_FILE = os.path.join(ROOT, 'token.json')
CONFIG_FILE = os.path.join(ROOT, 'gdrive_config.json')
DEFAULT_PIXORA_FOLDER_ID = '1UGrNGDPlzmXrKb9IHTIW5jhSZ_G0kbUC'
SCOPES = ['https://www.googleapis.com/auth/drive']


def get_parent_folder_id():
    """Read Drive folder ID from env, gdrive_config.json, or Pixora default."""
    env_folder = os.environ.get('GDRIVE_FOLDER_ID', '').strip()
    if env_folder:
        return env_folder
    if not os.path.isfile(CONFIG_FILE):
        return DEFAULT_PIXORA_FOLDER_ID
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8-sig') as config_file:
            data = json.load(config_file)
        folder_id = data.get('folder_id') or data.get('parent_folder_id')
        return folder_id.strip() if isinstance(folder_id, str) and folder_id.strip() else DEFAULT_PIXORA_FOLDER_ID
    except Exception as exc:
        print(f'[Google Drive] Gagal membaca {CONFIG_FILE}: {exc}', file=sys.stderr)
        return DEFAULT_PIXORA_FOLDER_ID


def get_drive_status():
    """Inspect current Google Drive configuration mode (OAuth Fast-Stream or GAS Webhook)."""
    gas_url = os.environ.get('GAS_WEBHOOK_URL', '').strip()
    folder_id = get_parent_folder_id()
    has_token = os.path.isfile(TOKEN_FILE) or bool(os.environ.get('GDRIVE_TOKEN_JSON', '').strip())
    has_client = os.path.isfile(OAUTH_CLIENT_FILE)
    if folder_id and has_token:
        return {
            'configured': True,
            'mode': 'oauth_fast',
            'label': 'Google Drive Aktif (Instant QR + Background Upload)',
            'folder_id': folder_id,
        }
    if gas_url:
        return {
            'configured': True,
            'mode': 'gas_webhook',
            'label': 'Google Drive Aktif (Pixora GAS Webhook)',
            'folder_id': folder_id,
        }
    if folder_id and has_client:
        return {
            'configured': True,
            'mode': 'oauth',
            'label': 'Google Drive Aktif (OAuth API)',
            'folder_id': folder_id,
        }
    return {
        'configured': False,
        'mode': 'none',
        'label': 'Google Drive Belum Aktif (Mode QR Lokal)',
        'folder_id': folder_id,
    }


def generate_qr_base64(url, fill_color='#7f1d1d', back_color='#ffffff'):
    """Return a high-contrast festive Christmas QR code as a PNG data URL."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    image = qr.make_image(fill_color=fill_color, back_color=back_color)
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii')


def _get_oauth_credentials():
    """Load saved OAuth credentials (from Pixora token.json / env) or run local OAuth flow."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    credentials = None
    tmp_token_file = '/tmp/token.json' if os.environ.get('VERCEL') else TOKEN_FILE
    token_env = os.environ.get('GDRIVE_TOKEN_JSON', '').strip()

    if os.path.isfile(tmp_token_file):
        credentials = Credentials.from_authorized_user_file(tmp_token_file, SCOPES)
    elif os.path.isfile(TOKEN_FILE):
        credentials = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    elif token_env:
        cleaned = token_env.strip().strip('"').strip("'")
        if not cleaned.startswith('{'):
            try:
                cleaned = base64.b64decode(cleaned).decode('utf-8')
            except Exception:
                pass
        credentials = Credentials.from_authorized_user_info(json.loads(cleaned), SCOPES)

    if credentials and (credentials.expired or not credentials.valid) and credentials.refresh_token:
        credentials.refresh(Request())

    if not credentials or not credentials.valid:
        if os.environ.get('VERCEL'):
            if not token_env:
                raise RuntimeError('GDRIVE_TOKEN_JSON belum diisi di Vercel Environment Variables.')
            raise RuntimeError('Token OAuth Google Drive di GDRIVE_TOKEN_JSON tidak valid atau sudah dicabut.')
        if not os.path.isfile(OAUTH_CLIENT_FILE):
            raise FileNotFoundError(
                'File client_secret.json atau token.json belum ada, dan GAS_WEBHOOK_URL belum terisi.'
            )
        flow = InstalledAppFlow.from_client_secrets_file(OAUTH_CLIENT_FILE, SCOPES)
        credentials = flow.run_local_server(host='127.0.0.1', port=0, open_browser=True)

    try:
        with open(tmp_token_file, 'w', encoding='utf-8') as token_file:
            token_file.write(credentials.to_json())
    except OSError:
        pass
    return credentials


def _google_api_error(exc):
    status = getattr(getattr(exc, 'resp', None), 'status', None)
    content = getattr(exc, 'content', None)
    if isinstance(content, bytes):
        content = content.decode('utf-8', errors='replace')
    detail = str(content).strip() if content else str(exc)
    if status:
        return f'Google Drive API HTTP {status}: {detail}'
    return detail


def _build_christmas_email(guest_name, drive_url=''):
    subject = f'Selamat Natal, {guest_name}! Hasil Christmas Photobooth Kamu Sudah Siap'
    link_block = f'\n{drive_url}\n' if drive_url else ''
    body = (
        f'Halo {guest_name}, Selamat Hari Natal!\n\n'
        f'Terima kasih telah merayakan momen Natal bersama Christmas Photobooth!\n'
        f'Photostrip Natal, GIF animasi salju, dan Story 1080x1920 kamu sudah siap diunduh.\n\n'
        f'Buka dan simpan semua hasil fotomu melalui Google Drive berikut:{link_block}\n'
        f'Semoga damai, kasih, dan sukacita Natal selalu menyertai!\n\n'
        f'Salam hangat,\n'
        f'Christmas Photobooth'
    )
    return subject, body


def send_smtp_email(recipient_email, guest_name, drive_url):
    smtp_user = os.environ.get('SMTP_USER', '').strip()
    smtp_password = os.environ.get('SMTP_PASSWORD', '').strip()
    if not smtp_user or not smtp_password or not recipient_email:
        return False
    smtp_host = os.environ.get('SMTP_HOST', 'smtp.gmail.com').strip()
    smtp_port = int(os.environ.get('SMTP_PORT', '465'))
    try:
        import smtplib
        from email.message import EmailMessage

        subject, body = _build_christmas_email(guest_name, drive_url)
        msg = EmailMessage()
        msg['Subject'] = subject
        msg['From'] = smtp_user
        msg['To'] = recipient_email
        msg.set_content(body)
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        return True
    except Exception as exc:
        print(f'[Email SMTP] Gagal mengirim email ke {recipient_email}: {exc}', file=sys.stderr)
        return False


def send_drive_link_email(recipient_email, guest_name, drive_url, job_id='', job_path=None):
    clean_email = (recipient_email or '').strip()
    if not clean_email or '@' not in clean_email:
        return {'success': False, 'error': 'Format email tidak valid.'}

    if drive_url and send_smtp_email(clean_email, guest_name or 'Tamu Natal', drive_url):
        return {'success': True, 'email_sent': True, 'email_sent_to': clean_email, 'drive_url': drive_url}

    gas_url = os.environ.get('GAS_WEBHOOK_URL', '').strip()
    if gas_url and job_path and os.path.isdir(job_path) and not drive_url:
        res = upload_job_to_drive(job_id or 'late', job_path, guest_name or 'Tamu Natal', guest_email=clean_email)
        if res.get('success'):
            return {
                'success': True,
                'email_sent': True,
                'email_sent_to': clean_email,
                'drive_url': res.get('drive_url') or drive_url,
                'qr_base64': res.get('qr_base64'),
            }

    if gas_url and drive_url:
        try:
            import requests
            subject, body = _build_christmas_email(guest_name or 'Tamu Natal', drive_url)
            resp = requests.post(
                gas_url,
                json={
                    'action': 'send_email',
                    'job_id': job_id,
                    'guest_name': guest_name or 'Tamu Natal',
                    'guest_email': clean_email,
                    'drive_url': drive_url,
                    'email_subject': subject,
                    'email_body': body,
                },
                timeout=30,
            )
            if resp.ok:
                return {'success': True, 'email_sent': True, 'email_sent_to': clean_email, 'drive_url': drive_url}
        except Exception as exc:
            return {'success': False, 'error': f'Gagal mengirim email lewat Google Apps Script: {exc}'}

    return {'success': False, 'error': 'Server email belum dikonfigurasi (GAS_WEBHOOK_URL atau SMTP).'}


def _upload_via_gas_webhook(webhook_url, job_id, job_path, guest_name, guest_email=None):
    """Send Base64 rendered files via POST to Pixora's Google Apps Script Web App webhook."""
    import requests

    parent_id = get_parent_folder_id()
    files_payload = []
    files_to_send = [
        ('christmas-frame.jpg', 'image/jpeg'),
        ('christmas-frame-original.jpg', 'image/jpeg'),
        ('christmas-story.jpg', 'image/jpeg'),
        ('christmas-loop.gif', 'image/gif'),
        ('christmas-video.mp4', 'video/mp4'),
    ]
    for filename, mimetype in files_to_send:
        file_path = os.path.join(job_path, filename)
        if not os.path.isfile(file_path):
            continue
        with open(file_path, 'rb') as f:
            b64_content = base64.b64encode(f.read()).decode('ascii')
        files_payload.append({
            'filename': filename,
            'mimeType': mimetype,
            'base64': b64_content,
        })

    if not files_payload:
        raise RuntimeError('Tidak ada file hasil foto untuk dikirim ke Google Drive.')

    primary = files_payload[0]
    primary_data_url = f"data:{primary['mimeType']};base64,{primary['base64']}"
    ts_filename = f'christmas_photobooth_{int(os.path.getmtime(os.path.join(job_path, primary["filename"])))}.jpg'
    email_subject, email_body = _build_christmas_email(guest_name)
    payload = {
        'job_id': job_id,
        'guest_name': guest_name,
        'guest_email': (guest_email or '').strip(),
        'email_subject': email_subject,
        'email_body': email_body,
        'folder_id': parent_id,
        'filename': ts_filename,
        'mimeType': primary['mimeType'],
        'imageBase64': primary_data_url,
        'image_base64': primary['base64'],
        'base64': primary['base64'],
        'files': files_payload,
    }
    response = requests.post(webhook_url, json=payload, timeout=90)
    response.raise_for_status()
    data = response.json()
    drive_url = (
        data.get('viewUrl')
        or data.get('drive_url')
        or data.get('url')
        or data.get('fileUrl')
        or data.get('folderUrl')
        or data.get('webViewLink')
    )
    if not drive_url:
        raise RuntimeError(f'Google Apps Script tidak mengembalikan drive_url: {data}')
    clean_email = (guest_email or '').strip()
    return {
        'success': True,
        'needs_setup': False,
        'drive_url': drive_url,
        'qr_base64': generate_qr_base64(drive_url),
        'email_sent': bool(data.get('email_sent', bool(clean_email))),
        'email_sent_to': clean_email or None,
    }


def create_session_folder_and_upload_primary(job_id, job_path, guest_name):
    """
    Phase 1 (Fast QR): Create public Drive folder + upload ONLY primary photostrip first,
    returning drive_url & qr_base64 immediately so user can scan QR without waiting for GIF/Story/ZIP!
    """
    parent_id = get_parent_folder_id()
    has_token = os.path.isfile(TOKEN_FILE) or bool(os.environ.get('GDRIVE_TOKEN_JSON', '').strip())
    if not (parent_id and has_token):
        return None

    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        service = build('drive', 'v3', credentials=_get_oauth_credentials())
        folder_metadata = {
            'name': f'Christmas Booth - {guest_name} ({job_id[:8]})',
            'mimeType': 'application/vnd.google-apps.folder',
            'parents': [parent_id],
        }
        folder = service.files().create(body=folder_metadata, fields='id').execute()
        folder_id = folder['id']

        service.permissions().create(
            fileId=folder_id,
            body={'type': 'anyone', 'role': 'reader'},
        ).execute()

        # Upload primary photostrip immediately (~200KB, <1s) so folder already has the strip when QR is scanned
        primary_path = os.path.join(job_path, 'christmas-frame.jpg')
        uploaded_names = []
        if os.path.isfile(primary_path):
            metadata = {'name': 'christmas-frame.jpg', 'parents': [folder_id]}
            media = MediaFileUpload(primary_path, mimetype='image/jpeg', resumable=False)
            service.files().create(body=metadata, media_body=media, fields='id').execute()
            uploaded_names.append('christmas-frame.jpg')

        drive_url = f'https://drive.google.com/drive/folders/{folder_id}?usp=sharing'
        return {
            'success': True,
            'needs_setup': False,
            'mode': 'oauth_fast',
            'folder_id': folder_id,
            'drive_url': drive_url,
            'qr_base64': generate_qr_base64(drive_url),
            'uploaded_files': uploaded_names,
        }
    except Exception as exc:
        print(f'[Google Drive Fast-Phase1] Fallback needed: {_google_api_error(exc)}', file=sys.stderr)
        return None


def upload_remaining_files_to_folder(folder_id, job_path, on_progress=None):
    """
    Phase 2 (Background): Upload remaining deliverables (GIF, Story, Original, ZIP)
    into the already-created Google Drive folder while the guest is already scanning the QR!
    """
    remaining_files = [
        ('christmas-loop.gif', 'image/gif', 'GIF Natal'),
        ('christmas-story.jpg', 'image/jpeg', 'Story 1080x1920'),
        ('christmas-frame-original.jpg', 'image/jpeg', 'Frame Original'),
        ('christmas-semua-foto.zip', 'application/zip', 'Paket ZIP'),
    ]
    existing = [item for item in remaining_files if os.path.isfile(os.path.join(job_path, item[0]))]
    total = len(existing) + 1  # +1 for already-uploaded christmas-frame.jpg
    done = 1
    if on_progress:
        on_progress(done, total, 'QR siap di-scan! Mengunggah GIF & Story di latar belakang...')

    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        service = build('drive', 'v3', credentials=_get_oauth_credentials())
        for filename, mimetype, label in existing:
            file_path = os.path.join(job_path, filename)
            if not os.path.isfile(file_path):
                continue
            if on_progress:
                on_progress(done, total, f'Mengunggah {label} di latar belakang ({done}/{total})...')
            metadata = {'name': filename, 'parents': [folder_id]}
            media = MediaFileUpload(file_path, mimetype=mimetype, resumable=True)
            service.files().create(body=metadata, media_body=media, fields='id').execute()
            done += 1
            if on_progress:
                on_progress(done, total, f'{label} tersimpan ({done}/{total})...')

        if on_progress:
            on_progress(total, total, 'Semua foto (Photostrip, GIF, Story & ZIP) sudah lengkap di Google Drive!')
        return {'success': True, 'uploaded_count': done, 'total_count': total}
    except Exception as exc:
        detail = _google_api_error(exc)
        print(f'[Google Drive Fast-Phase2] Gagal mengunggah file sisa: {detail}', file=sys.stderr)
        return {'success': False, 'error': detail}


def upload_job_to_drive(job_id, job_path, guest_name, guest_email=None):
    """Upload via Pixora's GAS Webhook first (if set), then fallback to Google Drive OAuth API."""
    gas_webhook_url = os.environ.get('GAS_WEBHOOK_URL', '').strip()
    if gas_webhook_url:
        try:
            return _upload_via_gas_webhook(gas_webhook_url, job_id, job_path, guest_name, guest_email=guest_email)
        except Exception as exc:
            detail = str(exc)
            print(f'[Google Apps Script] Upload gagal untuk job {job_id}: {detail}', file=sys.stderr)
            # If OAuth token also exists locally, fall through to OAuth instead of failing immediately
            if not (os.path.isfile(TOKEN_FILE) or os.environ.get('GDRIVE_TOKEN_JSON', '').strip()):
                return {
                    'success': False,
                    'needs_setup': False,
                    'error': detail,
                    'message': f'Upload Google Apps Script gagal: {detail}',
                }

    parent_id = get_parent_folder_id()
    if not parent_id:
        return {
            'success': False,
            'needs_setup': True,
            'message': 'Folder Google Drive belum diatur. Periksa GDRIVE_FOLDER_ID atau GAS_WEBHOOK_URL.',
        }

    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        service = build('drive', 'v3', credentials=_get_oauth_credentials())
        service.files().get(fileId=parent_id, fields='id,name,mimeType').execute()

        folder_metadata = {
            'name': f'Christmas Booth - {guest_name} ({job_id[:8]})',
            'mimeType': 'application/vnd.google-apps.folder',
            'parents': [parent_id],
        }
        folder = service.files().create(body=folder_metadata, fields='id').execute()
        folder_id = folder['id']

        service.permissions().create(
            fileId=folder_id,
            body={'type': 'anyone', 'role': 'reader'},
        ).execute()

        files_to_upload = [
            ('christmas-frame.jpg', 'image/jpeg'),
            ('christmas-frame-original.jpg', 'image/jpeg'),
            ('christmas-story.jpg', 'image/jpeg'),
            ('christmas-loop.gif', 'image/gif'),
            ('christmas-video.mp4', 'video/mp4'),
            ('christmas-semua-foto.zip', 'application/zip'),
        ]
        for filename, mimetype in files_to_upload:
            file_path = os.path.join(job_path, filename)
            if not os.path.isfile(file_path):
                continue
            metadata = {'name': filename, 'parents': [folder_id]}
            media = MediaFileUpload(file_path, mimetype=mimetype, resumable=True)
            service.files().create(body=metadata, media_body=media, fields='id').execute()

        drive_url = f'https://drive.google.com/drive/folders/{folder_id}?usp=sharing'
        email_sent = False
        clean_email = (guest_email or '').strip()
        if clean_email and '@' in clean_email:
            email_sent = send_smtp_email(clean_email, guest_name, drive_url)
            try:
                service.permissions().create(
                    fileId=folder_id,
                    body={'type': 'user', 'role': 'reader', 'emailAddress': clean_email},
                    sendNotificationEmail=True,
                    emailMessage=(
                        f'Selamat Natal {guest_name}! Foto Christmas Photobooth kamu sudah siap. '
                        f'Unduh di sini: {drive_url}'
                    ),
                ).execute()
                email_sent = True
            except Exception as share_exc:
                print(f'[Google Drive] Notifikasi email Drive ke {clean_email} gagal: {share_exc}', file=sys.stderr)

        return {
            'success': True,
            'needs_setup': False,
            'drive_url': drive_url,
            'qr_base64': generate_qr_base64(drive_url),
            'email_sent': email_sent,
            'email_sent_to': clean_email if email_sent else None,
        }
    except Exception as exc:
        detail = _google_api_error(exc)
        print(f'[Google Drive] Upload gagal untuk job {job_id}: {detail}', file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return {
            'success': False,
            'needs_setup': isinstance(exc, FileNotFoundError),
            'error': detail,
            'message': f'Upload Google Drive gagal: {detail}',
        }
