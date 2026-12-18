"""Google Drive uploader (Pixora GAS Webhook + OAuth API) and QR Code generator for Christmas Photobooth."""
import base64
import contextlib
import io
import json
import os
import queue
import random
import socket
import sys
import threading
import time
import traceback

import qrcode


ROOT = os.path.dirname(os.path.abspath(__file__))
OAUTH_CLIENT_FILE = os.path.join(ROOT, 'client_secret.json')
TOKEN_FILE = os.path.join(ROOT, 'token.json')
CONFIG_FILE = os.path.join(ROOT, 'gdrive_config.json')
DEFAULT_PIXORA_FOLDER_ID = '1UGrNGDPlzmXrKb9IHTIW5jhSZ_G0kbUC'
SCOPES = ['https://www.googleapis.com/auth/drive']

# Concurrency, pacing, OAuth serialization, and FIFO upload queue controls
GDRIVE_MAX_CONCURRENT = max(1, int(os.environ.get('GDRIVE_MAX_CONCURRENT', '2')))
GDRIVE_STAGGER_SECONDS = float(os.environ.get('GDRIVE_STAGGER_SECONDS', '0.2'))

_OAUTH_LOCK = threading.Lock()
_DRIVE_SEMAPHORE = threading.BoundedSemaphore(GDRIVE_MAX_CONCURRENT)
_DRIVE_PACE_LOCK = threading.Lock()
_LAST_DRIVE_START = 0.0
_DRIVE_SLOT_LOCAL = threading.local()

_RETRY_STATS_LOCK = threading.Lock()
_RETRY_TOTAL_COUNT = 0


def _record_retry():
    global _RETRY_TOTAL_COUNT
    with _RETRY_STATS_LOCK:
        _RETRY_TOTAL_COUNT += 1


def _get_retry_count():
    with _RETRY_STATS_LOCK:
        return _RETRY_TOTAL_COUNT


def _pace_drive_start():
    """Enforce gentle spacing between consecutive Google Drive write bursts."""
    global _LAST_DRIVE_START
    stagger = max(0.0, float(GDRIVE_STAGGER_SECONDS))
    if stagger <= 0.0:
        return
    with _DRIVE_PACE_LOCK:
        now = time.monotonic()
        wait = (_LAST_DRIVE_START + stagger) - now
        if wait > 0.0:
            time.sleep(wait)
        _LAST_DRIVE_START = time.monotonic()


@contextlib.contextmanager
def _drive_write_slot():
    """Bounded concurrency gate + stagger pacing for Google Drive write pipelines."""
    depth = getattr(_DRIVE_SLOT_LOCAL, 'depth', 0)
    if depth > 0:
        _DRIVE_SLOT_LOCAL.depth = depth + 1
        try:
            yield
        finally:
            _DRIVE_SLOT_LOCAL.depth = depth
        return

    _DRIVE_SEMAPHORE.acquire()
    _DRIVE_SLOT_LOCAL.depth = 1
    try:
        _pace_drive_start()
        yield
    finally:
        _DRIVE_SLOT_LOCAL.depth = 0
        _DRIVE_SEMAPHORE.release()


def _extract_http_status(exc):
    status = getattr(getattr(exc, 'resp', None), 'status', None)
    if status is None:
        status = getattr(getattr(exc, 'response', None), 'status_code', None)
    if status is None:
        status = getattr(exc, 'status_code', None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _is_retryable_drive_error(exc):
    """Return True if exc represents a transient rate-limit, server, or network error."""
    if isinstance(exc, (TimeoutError, ConnectionError, socket.timeout)):
        return True
    exc_name = type(exc).__name__
    if exc_name in (
        'Timeout',
        'ReadTimeout',
        'ConnectTimeout',
        'ConnectionError',
        'ChunkedEncodingError',
        'SSLError',
    ):
        return True

    status = _extract_http_status(exc)
    if status in (429, 500, 502, 503, 504):
        return True
    if status == 403:
        content = getattr(exc, 'content', None)
        if isinstance(content, bytes):
            content = content.decode('utf-8', errors='replace')
        elif content is None:
            resp = getattr(exc, 'response', None)
            content = getattr(resp, 'text', '') if resp is not None else ''
        text = f'{content or ""} {exc}'.lower()
        if any(
            marker in text
            for marker in (
                'ratelimitexceeded',
                'userratelimitexceeded',
                'sharingratelimitexceeded',
                'rate limit',
            )
        ):
            return True
    return False


def _execute_with_retry(fn, *, max_attempts=4, base_delay=0.8):
    """Execute a Google Drive API call with exponential backoff + jitter on transient errors."""
    attempts = max(1, int(max_attempts))
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:
            if attempt >= attempts or not _is_retryable_drive_error(exc):
                raise
            _record_retry()
            delay = max(0.0, float(base_delay)) * (2 ** (attempt - 1))
            jitter = random.uniform(0.0, max(0.01, float(base_delay) * 0.5)) if base_delay > 0 else 0.0
            sleep_for = delay + jitter
            resp = getattr(exc, 'resp', None)
            if isinstance(resp, dict) or hasattr(resp, 'get'):
                retry_after = resp.get('retry-after') or resp.get('Retry-After')
                if retry_after is not None:
                    try:
                        sleep_for = max(sleep_for, min(30.0, float(retry_after)))
                    except (TypeError, ValueError):
                        pass
            print(
                f'[Google Drive Retry] Attempt {attempt}/{attempts} failed ({_google_api_error(exc)}); '
                f'retrying in {sleep_for:.2f}s...',
                file=sys.stderr,
            )
            if sleep_for > 0:
                time.sleep(sleep_for)


class DriveUploadQueue:
    """FIFO background upload queue with bounded daemon workers started lazily on first enqueue."""

    def __init__(self, max_concurrent=None):
        self._explicit_max_concurrent = max_concurrent
        self._queue = queue.Queue()
        self._lock = threading.Lock()
        self._workers = []
        self._started = False
        self._queued = 0
        self._active = 0
        self._completed = 0
        self._failed = 0

    @property
    def max_concurrent(self):
        val = self._explicit_max_concurrent if self._explicit_max_concurrent is not None else GDRIVE_MAX_CONCURRENT
        return max(1, int(val))

    def _ensure_workers_locked(self):
        if self._started:
            return
        self._started = True
        worker_count = self.max_concurrent
        for idx in range(worker_count):
            t = threading.Thread(
                target=self._worker_loop,
                name=f'gdrive-upload-worker-{idx + 1}',
                daemon=True,
            )
            t.start()
            self._workers.append(t)

    def _worker_loop(self):
        while True:
            item = self._queue.get()
            label, fn, args, kwargs = item
            with self._lock:
                self._queued = max(0, self._queued - 1)
                self._active += 1
            try:
                result = fn(*args, **kwargs)
                is_failed = isinstance(result, dict) and result.get('success') is False
                with self._lock:
                    if is_failed:
                        self._failed += 1
                    else:
                        self._completed += 1
            except Exception as exc:
                print(f'[DriveUploadQueue] Task "{label}" failed: {exc}', file=sys.stderr)
                with self._lock:
                    self._failed += 1
            finally:
                with self._lock:
                    self._active = max(0, self._active - 1)
                self._queue.task_done()

    def enqueue(self, label, fn, *args, **kwargs):
        with self._lock:
            self._ensure_workers_locked()
            self._queued += 1
            queued_now = self._queued
        self._queue.put((str(label or 'drive-task'), fn, args, kwargs))
        return {'queued': queued_now, 'label': str(label or 'drive-task')}

    def join(self):
        self._queue.join()

    def get_stats(self):
        with self._lock:
            return {
                'queued': self._queued,
                'active': self._active,
                'completed': self._completed,
                'failed': self._failed,
                'retried': _get_retry_count(),
                'max_concurrent': self.max_concurrent,
            }


DRIVE_UPLOAD_QUEUE = DriveUploadQueue()


def enqueue_drive_task(label, fn, *args, **kwargs):
    """Enqueue a Drive upload/email task into the FIFO background DriveUploadQueue."""
    return DRIVE_UPLOAD_QUEUE.enqueue(label, fn, *args, **kwargs)


def get_drive_queue_stats():
    """Return current FIFO Google Drive upload queue stats."""
    return DRIVE_UPLOAD_QUEUE.get_stats()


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
    """Load saved OAuth credentials (from Pixora token.json / env) or run local OAuth flow (thread-safe)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    with _OAUTH_LOCK:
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

        refreshed = False
        if credentials and (credentials.expired or not credentials.valid) and credentials.refresh_token:
            credentials.refresh(Request())
            refreshed = True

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
            refreshed = True

        if refreshed or not os.path.isfile(tmp_token_file):
            try:
                tmp_write_path = f'{tmp_token_file}.tmp'
                with open(tmp_write_path, 'w', encoding='utf-8') as token_file:
                    token_file.write(credentials.to_json())
                os.replace(tmp_write_path, tmp_token_file)
            except OSError:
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
    def _post_webhook():
        response = requests.post(webhook_url, json=payload, timeout=90)
        response.raise_for_status()
        return response

    with _drive_write_slot():
        response = _execute_with_retry(_post_webhook)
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


def _upload_file_with_retry(service, folder_id, file_path, filename, mimetype, resumable=True):
    """Upload a single file to Google Drive with retry and fresh MediaFileUpload per attempt."""
    from googleapiclient.http import MediaFileUpload

    def _do_upload():
        metadata = {'name': filename, 'parents': [folder_id]}
        media = MediaFileUpload(file_path, mimetype=mimetype, resumable=resumable)
        return service.files().create(body=metadata, media_body=media, fields='id').execute()

    return _execute_with_retry(_do_upload)


def share_folder_with_email(folder_id, recipient_email, guest_name, drive_url=''):
    """Share an existing Drive folder with a guest email via Google Drive notification (rate-limited & retried)."""
    clean_email = (recipient_email or '').strip()
    if not folder_id or not clean_email or '@' not in clean_email:
        return False
    from googleapiclient.discovery import build

    with _drive_write_slot():
        service = build('drive', 'v3', credentials=_get_oauth_credentials())
        _execute_with_retry(
            lambda: service.permissions().create(
                fileId=folder_id,
                body={'type': 'user', 'role': 'reader', 'emailAddress': clean_email},
                sendNotificationEmail=True,
                emailMessage=(
                    f'Selamat Natal {guest_name}! Foto Christmas Photobooth kamu sudah siap. '
                    f'Buka folder Google Drive ini untuk mengunduh semua fotomu: {drive_url}'
                ),
            ).execute()
        )
    return True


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

        with _drive_write_slot():
            service = build('drive', 'v3', credentials=_get_oauth_credentials())
            folder_metadata = {
                'name': f'Christmas Booth - {guest_name} ({job_id[:8]})',
                'mimeType': 'application/vnd.google-apps.folder',
                'parents': [parent_id],
            }
            folder = _execute_with_retry(
                lambda: service.files().create(body=folder_metadata, fields='id').execute()
            )
            folder_id = folder['id']

            _execute_with_retry(
                lambda: service.permissions().create(
                    fileId=folder_id,
                    body={'type': 'anyone', 'role': 'reader'},
                ).execute()
            )

            # Upload primary photostrip immediately (~200KB, <1s) so folder already has the strip when QR is scanned
            primary_path = os.path.join(job_path, 'christmas-frame.jpg')
            uploaded_names = []
            if os.path.isfile(primary_path):
                _upload_file_with_retry(
                    service, folder_id, primary_path, 'christmas-frame.jpg', 'image/jpeg', resumable=False
                )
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

        with _drive_write_slot():
            service = build('drive', 'v3', credentials=_get_oauth_credentials())
            for filename, mimetype, label in existing:
                file_path = os.path.join(job_path, filename)
                if not os.path.isfile(file_path):
                    continue
                if on_progress:
                    on_progress(done, total, f'Mengunggah {label} di latar belakang ({done}/{total})...')
                _upload_file_with_retry(service, folder_id, file_path, filename, mimetype, resumable=True)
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

        clean_email = (guest_email or '').strip()
        drive_share_sent = False

        with _drive_write_slot():
            service = build('drive', 'v3', credentials=_get_oauth_credentials())
            _execute_with_retry(
                lambda: service.files().get(fileId=parent_id, fields='id,name,mimeType').execute()
            )

            folder_metadata = {
                'name': f'Christmas Booth - {guest_name} ({job_id[:8]})',
                'mimeType': 'application/vnd.google-apps.folder',
                'parents': [parent_id],
            }
            folder = _execute_with_retry(
                lambda: service.files().create(body=folder_metadata, fields='id').execute()
            )
            folder_id = folder['id']

            _execute_with_retry(
                lambda: service.permissions().create(
                    fileId=folder_id,
                    body={'type': 'anyone', 'role': 'reader'},
                ).execute()
            )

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
                _upload_file_with_retry(service, folder_id, file_path, filename, mimetype, resumable=True)

            drive_url = f'https://drive.google.com/drive/folders/{folder_id}?usp=sharing'
            if clean_email and '@' in clean_email:
                try:
                    _execute_with_retry(
                        lambda: service.permissions().create(
                            fileId=folder_id,
                            body={'type': 'user', 'role': 'reader', 'emailAddress': clean_email},
                            sendNotificationEmail=True,
                            emailMessage=(
                                f'Selamat Natal {guest_name}! Foto Christmas Photobooth kamu sudah siap. '
                                f'Unduh di sini: {drive_url}'
                            ),
                        ).execute()
                    )
                    drive_share_sent = True
                except Exception as share_exc:
                    print(f'[Google Drive] Notifikasi email Drive ke {clean_email} gagal: {share_exc}', file=sys.stderr)

        # Send SMTP email outside the Drive concurrency slot so slow SMTP never blocks Drive uploads
        smtp_sent = False
        if clean_email and '@' in clean_email:
            smtp_sent = send_smtp_email(clean_email, guest_name, drive_url)
        email_sent = bool(smtp_sent or drive_share_sent)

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
