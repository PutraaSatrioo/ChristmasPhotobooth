"""Christmas Photobooth — Festive Red & White Photobooth with Google Drive Upload & QR Code."""
import base64
import html as _html
import math
import os
import random
import re
import socket
import subprocess
import threading
import time
import uuid
import zipfile
from io import BytesIO

import numpy as np
import requests
from flask import Flask, jsonify, render_template, request, send_from_directory
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
from werkzeug.utils import secure_filename

import gdrive_uploader


ROOT = os.path.dirname(os.path.abspath(__file__))


def _load_local_env():
    """Load KEY=value entries from .env without overriding process environment."""
    env_path = os.path.join(ROOT, '.env')
    if not os.path.isfile(env_path):
        return
    with open(env_path, encoding='utf-8-sig') as env_file:
        for line in env_file:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_local_env()

STYLE_DIR = os.path.join(ROOT, 'data', 'style-images')
FRAME_DIR = os.path.join(ROOT, 'frame')
JOB_DIR = '/tmp/christmas_photobooth' if os.environ.get('VERCEL') else os.path.join(ROOT, 'data', 'photobooth')
MUSIC_DIR = os.path.join(ROOT, 'music')
RUNTIME_CFG_FILE = (
    '/tmp/christmas_runtime_config.json'
    if os.environ.get('VERCEL')
    else os.path.join(ROOT, '.runtime_config.json')
)
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
AUDIO_EXTENSIONS = ('.wav', '.mp3', '.m4a', '.aac', '.ogg', '.flac')

STYLES = [
    {
        'id': 'classic_noel',
        'name': 'Classic Noel',
        'mood': 'Merah hangat & kilau bokeh Natal',
        'css_filter': 'contrast(1.06) saturate(1.18) sepia(0.08)',
    },
    {
        'id': 'snowy_wonderland',
        'name': 'Snowy Glow',
        'mood': 'Nuansa musim dingin & salju jatuh',
        'css_filter': 'brightness(1.06) contrast(1.04) saturate(0.92) hue-rotate(-6deg)',
    },
    {
        'id': 'cozy_fireplace',
        'name': 'Cozy Warm',
        'mood': 'Cahaya lilin hangat & suasana akrab',
        'css_filter': 'contrast(1.05) saturate(1.12) sepia(0.22) brightness(1.02)',
    },
    {
        'id': 'candy_cane_pop',
        'name': 'Candy Pop',
        'mood': 'Cerah ceria merah & putih kontras',
        'css_filter': 'contrast(1.14) saturate(1.28) brightness(1.04)',
    },
    {
        'id': 'pine_evergreen',
        'name': 'Pine & Holly',
        'mood': 'Sinematik hijau cemara & hangat',
        'css_filter': 'contrast(1.08) saturate(1.05) hue-rotate(6deg) brightness(0.98)',
    },
    {
        'id': 'vintage_christmas',
        'name': 'Vintage Noel',
        'mood': 'Sentuhan film klasik Natal 90-an',
        'css_filter': 'contrast(0.96) sepia(0.26) saturate(0.95) brightness(1.03)',
    },
    {
        'id': 'golden_eve',
        'name': 'Golden Eve',
        'mood': 'Kilau bintang emas Malam Natal',
        'css_filter': 'brightness(1.05) contrast(1.06) saturate(1.15) sepia(0.16)',
    },
    {
        'id': 'natural_snow',
        'name': 'Natural Snow',
        'mood': 'Warna alami dengan efek salju halus',
        'css_filter': 'contrast(1.03) saturate(1.04)',
    },
]

ADMIN_ALLOWED_KEYS = (
    'GAS_WEBHOOK_URL',
    'GDRIVE_FOLDER_ID',
    'FRAME_GDRIVE_FOLDER_ID',
    'MUSIC_VIDEO_ENABLED',
    'MUSIC_GDRIVE_FOLDER_ID',
    'SMTP_HOST',
    'SMTP_PORT',
    'SMTP_USER',
    'SMTP_PASSWORD',
    'ADMIN_PIN',
)

JOBS = {}
JOBS_LOCK = threading.Lock()
RUNTIME_CFG_LOCK = threading.Lock()
FRAME_TEMPLATE_CACHE = {}
FRAME_TEMPLATE_LOCK = threading.Lock()

app = Flask(
    __name__,
    template_folder=os.path.join(ROOT, 'templates'),
    static_folder=os.path.join(ROOT, 'static'),
)
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['MAX_CONTENT_LENGTH'] = 60 * 1024 * 1024
LANCZOS = getattr(Image, 'Resampling', Image).LANCZOS


# -----------------------------------------------------------------------------
# Runtime Configuration
# -----------------------------------------------------------------------------

def _load_runtime_config():
    with RUNTIME_CFG_LOCK:
        if not os.path.isfile(RUNTIME_CFG_FILE):
            return
        try:
            with open(RUNTIME_CFG_FILE, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                for key, val in data.items():
                    if key in ADMIN_ALLOWED_KEYS and val is not None:
                        os.environ[key] = str(val).strip()
        except Exception:
            pass


def _save_runtime_config(updates):
    clean = {}
    for key, val in updates.items():
        if key in ADMIN_ALLOWED_KEYS and val is not None:
            clean[key] = str(val).strip()
    if not clean:
        return False

    with RUNTIME_CFG_LOCK:
        existing = {}
        if os.path.isfile(RUNTIME_CFG_FILE):
            try:
                with open(RUNTIME_CFG_FILE, 'r', encoding='utf-8') as fh:
                    existing = json.load(fh) or {}
            except Exception:
                existing = {}
        existing.update(clean)
        for key, val in clean.items():
            os.environ[key] = val
        try:
            with open(RUNTIME_CFG_FILE, 'w', encoding='utf-8') as fh:
                json.dump(existing, fh, indent=2)
        except OSError:
            pass

        # Also sync gdrive_config.json if folder_id was updated locally
        if 'GDRIVE_FOLDER_ID' in clean and not os.environ.get('VERCEL'):
            try:
                with open(gdrive_uploader.CONFIG_FILE, 'w', encoding='utf-8') as cfg_fh:
                    json.dump({'folder_id': clean['GDRIVE_FOLDER_ID']}, cfg_fh, indent=2)
            except OSError:
                pass
    return True


import json  # noqa: E402
_load_runtime_config()


def _get_lan_ip():
    """Return local LAN IP so phones on the same Wi-Fi can scan the local fallback QR."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.5)
        sock.connect(('8.8.8.8', 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return ''


def _build_share_url(job_id):
    """Build a phone-reachable URL for the job's local Christmas download page."""
    host = request.host
    scheme = request.scheme
    if host.startswith('127.0.0.1') or host.startswith('localhost'):
        lan_ip = _get_lan_ip()
        if lan_ip:
            port = host.split(':', 1)[1] if ':' in host else '5000'
            host = f'{lan_ip}:{port}'
    return f'{scheme}://{host}/share/{job_id}'


# -----------------------------------------------------------------------------
# Frame Discovery & Slot Detection (Compatible with Pixora PNG frames)
# -----------------------------------------------------------------------------

_GDRIVE_FRAME_SYNC_AT = 0.0
_GDRIVE_FRAME_SYNC_FOLDER = ''
_GDRIVE_FRAME_SYNC_LOCK = threading.Lock()


def _frame_cache_dir():
    return '/tmp/christmas_frames' if os.environ.get('VERCEL') else os.path.join(JOB_DIR, '_frame_cache')


def _list_gdrive_public_entries(folder_id):
    resp = requests.get(f'https://drive.google.com/embeddedfolderview?id={folder_id}#list', timeout=15)
    resp.raise_for_status()
    raw = re.findall(r'id=["\']entry-([^"\']+)["\'].*?flip-entry-title["\']>([^<]+)<', resp.text, re.S)
    return [(eid, _html.unescape(title).strip()) for eid, title in raw]


def _sync_gdrive_frames(force=False):
    global _GDRIVE_FRAME_SYNC_AT, _GDRIVE_FRAME_SYNC_FOLDER
    folder_id = os.environ.get('FRAME_GDRIVE_FOLDER_ID', '').strip()
    if not folder_id:
        return None
    cache_root = _frame_cache_dir()
    now = time.time()
    with _GDRIVE_FRAME_SYNC_LOCK:
        if not force and _GDRIVE_FRAME_SYNC_FOLDER == folder_id and (now - _GDRIVE_FRAME_SYNC_AT) < 600:
            return cache_root if os.path.isdir(cache_root) else None
        try:
            entries = _list_gdrive_public_entries(folder_id)
            cat_dir = os.path.join(cache_root, 'Drive Natal')
            os.makedirs(cat_dir, exist_ok=True)
            for eid, title in entries:
                ext = os.path.splitext(title)[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    continue
                target = os.path.join(cat_dir, secure_filename(title) or f'{eid}{ext}')
                if not os.path.isfile(target) or os.path.getsize(target) < 1024:
                    dl = requests.get(f'https://drive.google.com/uc?export=download&id={eid}', timeout=25)
                    if dl.ok and 'text/html' not in dl.headers.get('content-type', '').lower():
                        with open(target, 'wb') as fh:
                            fh.write(dl.content)
            _GDRIVE_FRAME_SYNC_FOLDER = folder_id
            _GDRIVE_FRAME_SYNC_AT = now
        except Exception as exc:
            print(f'[Frame Drive] Sinkronisasi dilewati: {exc}')
        return cache_root if os.path.isdir(cache_root) else None


def _pretty_frame_label(filename, fallback_idx):
    stem = os.path.splitext(filename)[0]
    cleaned = re.sub(r'^\d+[_\-\s]*', '', stem).replace('_', ' ').replace('-', ' ').strip()
    return cleaned.title() if cleaned else f'Frame Natal #{fallback_idx}'


def _list_frames():
    """Return list of available Christmas photostrip frames (local + optional Drive sync)."""
    frames = []
    search_roots = []
    synced = _sync_gdrive_frames()
    if synced and os.path.isdir(synced):
        search_roots.append(synced)
    if os.path.isdir(FRAME_DIR):
        search_roots.append(FRAME_DIR)

    seen_ids = set()
    idx = 1
    for base_dir in search_roots:
        for entry in sorted(os.listdir(base_dir)):
            full = os.path.join(base_dir, entry)
            if os.path.isdir(full):
                for fname in sorted(os.listdir(full)):
                    ext = os.path.splitext(fname)[1].lower()
                    if ext not in ALLOWED_EXTENSIONS:
                        continue
                    rel = f'{entry}/{fname}'
                    if rel in seen_ids:
                        continue
                    seen_ids.add(rel)
                    frames.append({
                        'id': rel,
                        'label': _pretty_frame_label(fname, idx),
                        'category': entry,
                        'url': f'/frames/{rel}',
                    })
                    idx += 1
            elif os.path.isfile(full) and os.path.splitext(entry)[1].lower() in ALLOWED_EXTENSIONS:
                if entry in seen_ids:
                    continue
                seen_ids.add(entry)
                frames.append({
                    'id': entry,
                    'label': _pretty_frame_label(entry, idx),
                    'category': 'Natal',
                    'url': f'/frames/{entry}',
                })
                idx += 1
    return frames


def _find_frame_file(rel_path):
    norm = (rel_path or '').replace('\\', '/').lstrip('/')
    if not norm:
        return None
    for base_dir in (_frame_cache_dir(), FRAME_DIR):
        if not base_dir or not os.path.isdir(base_dir):
            continue
        candidate = os.path.abspath(os.path.join(base_dir, norm))
        if candidate.startswith(os.path.abspath(base_dir) + os.sep) and os.path.isfile(candidate):
            return candidate
    return None


def _extract_three_slots_from_mask(mask, width, min_row_cov=0.25, min_slot_h=120):
    hit_rows = np.flatnonzero(mask.sum(axis=1) > width * min_row_cov)
    row_groups = []
    for y in hit_rows.tolist():
        if not row_groups or y > row_groups[-1][-1] + 1:
            row_groups.append([y])
        else:
            row_groups[-1].append(y)
    big_groups = [g for g in row_groups if (g[-1] - g[0] + 1) >= min_slot_h]
    slots = []
    for rows in big_groups:
        y0, y1 = rows[0], rows[-1] + 1
        col_cov = mask[y0:y1, :].sum(axis=0) > (y1 - y0) * 0.45
        xs = np.flatnonzero(col_cov)
        if xs.size:
            slots.append((int(xs[0]), int(y0), int(xs[-1]) + 1, int(y1)))
    return slots


def _detect_frame_slots_and_masks(frame_image):
    """Detect 3 photo placeholder slots (transparent PNG, green-screen, or white-box)."""
    rgba = frame_image.convert('RGBA')
    rgba_arr = np.asarray(rgba, dtype=np.float64)
    rgb = rgba_arr[:, :, :3]
    alpha = rgba_arr[:, :, 3]
    _, width = rgb.shape[:2]

    candidates = [
        (alpha < 128, 0.25, 100),
        ((rgb[:, :, 1] > 140) & (rgb[:, :, 1] > rgb[:, :, 0] * 1.35) & (rgb[:, :, 1] > rgb[:, :, 2] * 1.2), 0.25, 100),
        ((rgb[:, :, 0] > 225) & (rgb[:, :, 1] > 225) & (rgb[:, :, 2] > 225), 0.45, 150),
    ]
    for mask, min_cov, min_h in candidates:
        slots = _extract_three_slots_from_mask(mask, width, min_row_cov=min_cov, min_slot_h=min_h)
        if len(slots) == 3:
            slot_masks = [
                Image.fromarray((mask[top:bottom, left:right] * 255).astype(np.uint8), mode='L')
                for left, top, right, bottom in slots
            ]
            return slots, slot_masks
    raise RuntimeError('Frame harus memiliki tepat 3 area foto (transparan, hijau, atau putih).')


def _get_frame_template(frame_rel_path=None):
    frame_path = _find_frame_file(frame_rel_path) if frame_rel_path else None
    if not frame_path:
        available = _list_frames()
        if available:
            frame_path = _find_frame_file(available[0]['id'])
    if not frame_path:
        raise RuntimeError('Tidak ada template frame Natal ditemukan di folder frame/.')

    with FRAME_TEMPLATE_LOCK:
        cached = FRAME_TEMPLATE_CACHE.get(frame_path)
        if cached is None:
            raw_img = Image.open(frame_path)
            slots, slot_masks = _detect_frame_slots_and_masks(raw_img)
            source_frame = raw_img.convert('RGBA')
            cached = (source_frame, slots, slot_masks)
            FRAME_TEMPLATE_CACHE[frame_path] = cached
        return cached


# -----------------------------------------------------------------------------
# Christmas Image Filters & Snow/Bokeh Effects
# -----------------------------------------------------------------------------

def _cover_image(image, size):
    return ImageOps.fit(image.convert('RGB'), size, method=LANCZOS)


def _add_snow_overlay(image, seed=2026, density=42, frost_vignette=False):
    """Overlay soft falling snowflakes and optional frosty edge glow onto a photo."""
    base = image.convert('RGBA')
    W, H = base.size
    overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    rng = random.Random(seed)

    # Soft distant snowflakes (blurred layer)
    soft_layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(soft_layer)
    for _ in range(density):
        x = rng.randint(0, W)
        y = rng.randint(0, H)
        r = rng.uniform(max(1.5, W * 0.0022), max(5.0, W * 0.0085))
        alpha = rng.randint(95, 225)
        sdraw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, alpha))
    soft_layer = soft_layer.filter(ImageFilter.GaussianBlur(radius=1.4))

    # Crisp foreground mini snowflakes near edges/corners so faces stay crystal clear
    for _ in range(max(10, density // 3)):
        if rng.random() < 0.7:
            x = rng.choice([rng.randint(8, int(W * 0.24)), rng.randint(int(W * 0.76), W - 8)])
        else:
            x = rng.randint(12, W - 12)
        y = rng.randint(8, H - 8)
        r = rng.uniform(max(3.0, W * 0.005), max(7.5, W * 0.011))
        alpha = rng.randint(150, 235)
        for i in range(6):
            ang = math.radians(i * 60)
            draw.line([(x, y), (x + math.cos(ang) * r, y + math.sin(ang) * r)],
                      fill=(255, 255, 255, alpha), width=max(1, int(W / 600)))

    if frost_vignette:
        # Subtle icy white border glow
        yy, xx = np.mgrid[0:H, 0:W]
        nx = (xx - W / 2) / (W / 2)
        ny = (yy - H / 2) / (H / 2)
        dist = np.clip(np.sqrt(nx * nx + ny * ny), 0, 1.4)
        edge = np.clip((dist - 0.72) / 0.65, 0, 1) ** 2
        vign = np.zeros((H, W, 4), dtype=np.uint8)
        vign[:, :, 0] = 235
        vign[:, :, 1] = 246
        vign[:, :, 2] = 255
        vign[:, :, 3] = (edge * 95).astype(np.uint8)
        base = Image.alpha_composite(base, Image.fromarray(vign, mode='RGBA'))

    base = Image.alpha_composite(base, soft_layer)
    base = Image.alpha_composite(base, overlay)
    return base.convert('RGB')


def _add_bokeh_overlay(image, seed=1225, palette=None, count=18):
    """Add soft Christmas fairy-light bokeh orbs around edges."""
    if palette is None:
        palette = [(254, 240, 138), (255, 228, 230), (251, 146, 60), (255, 255, 255)]
    base = image.convert('RGBA')
    W, H = base.size
    bokeh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(bokeh)
    rng = random.Random(seed)
    for _ in range(count):
        # Concentrate around perimeter so subjects in center stay crisp
        side = rng.choice(['top', 'bottom', 'left', 'right'])
        if side == 'top':
            x, y = rng.randint(0, W), rng.randint(0, int(H * 0.24))
        elif side == 'bottom':
            x, y = rng.randint(0, W), rng.randint(int(H * 0.76), H)
        elif side == 'left':
            x, y = rng.randint(0, int(W * 0.22)), rng.randint(0, H)
        else:
            x, y = rng.randint(int(W * 0.78), W), rng.randint(0, H)
        r = rng.randint(int(W * 0.015), int(W * 0.05))
        col = rng.choice(palette)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(*col, rng.randint(55, 115)))
    bokeh = bokeh.filter(ImageFilter.GaussianBlur(radius=max(4, W / 90)))
    return Image.alpha_composite(base, bokeh).convert('RGB')


def _apply_vignette(arr, strength=0.22):
    H, W = arr.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    nx = (xx - W / 2.0) / (W / 2.0)
    ny = (yy - H / 2.0) / (H / 2.0)
    dist = np.clip(nx * nx + ny * ny, 0.0, 2.0)
    factor = np.clip(1.0 - strength * (dist ** 1.35), 0.45, 1.0)[:, :, None]
    return np.clip(arr * factor, 0, 255)


def _apply_christmas_style(image_path, style_id, output_path, seed=1):
    """Apply instant, high-quality Christmas color grading + snow/bokeh overlays."""
    with Image.open(image_path) as raw:
        img = ImageOps.exif_transpose(raw).convert('RGB')

    arr = np.asarray(img, dtype=np.float32)

    if style_id == 'classic_noel':
        # Rich festive red warmth + crisp contrast + subtle holiday bokeh
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.08 + 5, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.01, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.94, 0, 255)
        arr = _apply_vignette(arr, 0.16)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Color(styled).enhance(1.16)
        styled = ImageEnhance.Contrast(styled).enhance(1.07)
        styled = _add_bokeh_overlay(styled, seed=100 + seed,
                                    palette=[(254, 240, 138), (248, 113, 113), (255, 255, 255)], count=16)

    elif style_id == 'snowy_wonderland':
        # Cool crisp winter tone + falling snow + icy frost border
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 0.96 + 4, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.01 + 5, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 1.09 + 8, 0, 255)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Brightness(styled).enhance(1.04)
        styled = ImageEnhance.Contrast(styled).enhance(1.04)
        styled = _add_snow_overlay(styled, seed=200 + seed, density=52, frost_vignette=True)

    elif style_id == 'cozy_fireplace':
        # Golden candlelight warmth + cozy vignette + warm bokeh
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.12 + 8, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.03 + 3, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.86, 0, 255)
        arr = _apply_vignette(arr, 0.25)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Contrast(styled).enhance(1.06)
        styled = _add_bokeh_overlay(styled, seed=300 + seed,
                                    palette=[(253, 186, 116), (254, 240, 138), (251, 146, 60)], count=20)

    elif style_id == 'candy_cane_pop':
        # Crisp bright holiday pop with vivid crimson & clean snowy whites
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.06 + 4, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.02 + 2, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 1.03 + 3, 0, 255)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Color(styled).enhance(1.24)
        styled = ImageEnhance.Contrast(styled).enhance(1.12)
        styled = _add_snow_overlay(styled, seed=400 + seed, density=24, frost_vignette=False)

    elif style_id == 'pine_evergreen':
        # Deep evergreen shadows + warm skin highlights
        luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        shadow_w = np.clip((120.0 - luma) / 120.0, 0.0, 1.0)
        arr[:, :, 0] = np.clip(arr[:, :, 0] - shadow_w * 10 + 4, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] + shadow_w * 12, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] + shadow_w * 2 - 4, 0, 255)
        arr = _apply_vignette(arr, 0.20)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Contrast(styled).enhance(1.08)
        styled = _add_bokeh_overlay(styled, seed=500 + seed,
                                    palette=[(254, 240, 138), (134, 239, 172), (248, 113, 113)], count=14)

    elif style_id == 'vintage_christmas':
        # Warm nostalgic film grade + lifted shadows + subtle film grain
        arr = arr * 0.90 + 18.0
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.06, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.01, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.90, 0, 255)
        rng = np.random.default_rng(600 + seed)
        grain = rng.normal(0, 5.5, arr.shape)
        arr = np.clip(arr + grain, 0, 255)
        arr = _apply_vignette(arr, 0.22)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Color(styled).enhance(0.92)

    elif style_id == 'golden_eve':
        # Champagne gold holiday glow + starlight bokeh
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.09 + 7, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.06 + 5, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.91, 0, 255)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Contrast(styled).enhance(1.06)
        styled = _add_bokeh_overlay(styled, seed=700 + seed,
                                    palette=[(254, 249, 195), (253, 224, 71), (255, 255, 255)], count=24)

    else:
        # natural_snow: Crisp natural photo + delicate snowfall
        styled = ImageEnhance.Contrast(img).enhance(1.03)
        styled = ImageEnhance.Color(styled).enhance(1.04)
        styled = _add_snow_overlay(styled, seed=800 + seed, density=36, frost_vignette=False)

    styled = styled.filter(ImageFilter.UnsharpMask(radius=1.0, percent=110, threshold=3))
    styled.save(output_path, format='JPEG', quality=94, optimize=True)
    return output_path


def _make_story_1080x1920(frame_img):
    """Create a festive 1080x1920 vertical Story card with blurred red/gold backdrop."""
    W, H = 1080, 1920
    bg = ImageOps.fit(frame_img.convert('RGB'), (W, H), method=LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(radius=34))
    # Tint subtly warm festive crimson
    tint = Image.new('RGB', (W, H), (127, 22, 28))
    canvas = Image.blend(bg, tint, 0.42).convert('RGBA')

    # Add soft falling snow on Story backdrop
    canvas = _add_snow_overlay(canvas.convert('RGB'), seed=2026, density=60).convert('RGBA')

    # Fit photostrip nicely with shadow
    target_h = int(H * 0.86)
    ratio = target_h / frame_img.height
    target_w = int(frame_img.width * ratio)
    if target_w > int(W * 0.84):
        target_w = int(W * 0.84)
        target_h = int(frame_img.height * (target_w / frame_img.width))

    strip = frame_img.convert('RGBA').resize((target_w, target_h), LANCZOS)
    x = (W - target_w) // 2
    y = (H - target_h) // 2

    # Drop shadow
    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle([x - 6, y + 10, x + target_w + 6, y + target_h + 18], radius=16, fill=(40, 5, 10, 145))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=22))
    canvas = Image.alpha_composite(canvas, shadow)
    canvas.paste(strip, (x, y), strip)
    return canvas.convert('RGB')


def _pick_music_path():
    if os.path.isdir(MUSIC_DIR):
        tracks = []
        for folder, _, filenames in os.walk(MUSIC_DIR):
            for name in filenames:
                if name.lower().endswith(AUDIO_EXTENSIONS):
                    tracks.append(os.path.join(folder, name))
        if tracks:
            return random.choice(tracks)
    return None


def _make_music_video(job_path, gif_path):
    if os.environ.get('MUSIC_VIDEO_ENABLED', 'true').strip().lower() not in ('1', 'true', 'yes'):
        return None
    music_path = _pick_music_path()
    if not music_path:
        return None
    try:
        import imageio_ffmpeg
    except ImportError:
        return None

    mp4_path = os.path.join(job_path, 'christmas-video.mp4')
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error',
        '-ignore_loop', '0', '-i', gif_path,
        '-stream_loop', '-1', '-i', music_path,
        '-t', '15', '-map', '0:v:0', '-map', '1:a:0',
        '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '24',
        '-pix_fmt', 'yuv420p', '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2',
        '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', mp4_path,
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
        return mp4_path
    except Exception:
        return None


def _make_outputs(job_path, original_paths, styled_paths, selected_indices, guest_name, frame_rel_path=None):
    # 1. Animated Snow GIF (cycles through all 5 styled shots with shifting snowflakes)
    gif_frames = []
    for idx, st_path in enumerate(styled_paths):
        with Image.open(st_path) as im:
            frame_rgb = _cover_image(im, (720, 540))
        # Subtle animated snow shift per GIF frame
        frame_snow = _add_snow_overlay(frame_rgb, seed=900 + idx * 17, density=26, frost_vignette=False)
        gif_frames.append(frame_snow.convert('P', palette=Image.ADAPTIVE, colors=256))

    gif_path = os.path.join(job_path, 'christmas-loop.gif')
    gif_frames[0].save(
        gif_path,
        save_all=True,
        append_images=gif_frames[1:],
        duration=580,
        loop=0,
        optimize=True,
    )

    mp4_path = _make_music_video(job_path, gif_path)

    # 2. Christmas Photostrip Frame (3 selected photos)
    source_frame_rgba, slots, slot_masks = _get_frame_template(frame_rel_path=frame_rel_path)

    def _compose_strip(photo_list):
        base = Image.new('RGB', source_frame_rgba.size, (255, 255, 255))
        # Paste photos into slots first, then alpha-composite frame over top for clean anti-aliased edges
        for photo_index, (left, top, right, bottom), mask_img in zip(selected_indices, slots, slot_masks):
            with Image.open(photo_list[photo_index]) as p_im:
                fitted = _cover_image(p_im, (right - left, bottom - top))
            base.paste(fitted, (left, top), mask_img)
        if source_frame_rgba.getextrema()[3][0] < 255:
            out = Image.alpha_composite(base.convert('RGBA'), source_frame_rgba).convert('RGB')
        else:
            out = source_frame_rgba.convert('RGB').copy()
            for photo_index, (left, top, right, bottom), mask_img in zip(selected_indices, slots, slot_masks):
                with Image.open(photo_list[photo_index]) as p_im:
                    fitted = _cover_image(p_im, (right - left, bottom - top))
                out.paste(fitted, (left, top), mask_img)
        return out

    frame_styled = _compose_strip(styled_paths)
    jpg_frame_path = os.path.join(job_path, 'christmas-frame.jpg')
    frame_styled.save(jpg_frame_path, quality=94, optimize=True)

    frame_orig = _compose_strip(original_paths)
    jpg_orig_path = os.path.join(job_path, 'christmas-frame-original.jpg')
    frame_orig.save(jpg_orig_path, quality=94, optimize=True)

    # 3. Vertical 1080x1920 Story Image
    story_img = _make_story_1080x1920(frame_styled)
    story_path = os.path.join(job_path, 'christmas-story.jpg')
    story_img.save(story_path, quality=94, optimize=True)

    # 4. Complete ZIP bundle
    zip_path = os.path.join(job_path, 'christmas-semua-foto.zip')
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zipf:
        zipf.write(jpg_frame_path, arcname='christmas-frame.jpg')
        zipf.write(jpg_orig_path, arcname='christmas-frame-original.jpg')
        zipf.write(story_path, arcname='christmas-story-1080x1920.jpg')
        zipf.write(gif_path, arcname='christmas-loop.gif')
        if mp4_path and os.path.isfile(mp4_path):
            zipf.write(mp4_path, arcname='christmas-video.mp4')
        for idx, orig_p in enumerate(original_paths):
            ext = os.path.splitext(orig_p)[1] or '.jpg'
            zipf.write(orig_p, arcname=f'foto_asli_{idx + 1:02d}{ext}')
        for idx, st_p in enumerate(styled_paths):
            in_frame = 'terpilih' if idx in selected_indices else 'ekstra'
            zipf.write(st_p, arcname=f'foto_natal_{idx + 1:02d}_{in_frame}.jpg')

    return gif_path, mp4_path, jpg_frame_path, story_path, zip_path


def _update_progress(job_id, phase, pct):
    with JOBS_LOCK:
        if job_id in JOBS and JOBS[job_id].get('status') == 'processing':
            JOBS[job_id].update(progress=int(min(99, max(0, pct))), phase=phase)


def run_job(job_id, image_paths, selected_indices, style, guest_name, guest_email=None, frame_rel_path=None):
    _load_runtime_config()
    job_path = os.path.join(JOB_DIR, job_id)
    processed_dir = os.path.join(job_path, 'processed')
    os.makedirs(processed_dir, exist_ok=True)

    try:
        styled_paths = []
        total = len(image_paths)
        for idx, image_path in enumerate(image_paths):
            _update_progress(job_id, f'Memberi sentuhan Natal pada foto {idx + 1} dari {total}...', 12 + int(56 * idx / total))
            out_path = os.path.join(processed_dir, f'christmas_{idx + 1:02d}.jpg')
            _apply_christmas_style(image_path, style['id'], out_path, seed=idx + 1)
            styled_paths.append(out_path)

        _update_progress(job_id, 'Menyusun Photostrip Natal, GIF salju & Story...', 78)
        gif_path, mp4_path, jpg_frame_path, story_path, zip_path = _make_outputs(
            job_path, image_paths, styled_paths, selected_indices, guest_name, frame_rel_path=frame_rel_path
        )

        done_payload = {
            'status': 'done',
            'gif': 'christmas-loop.gif',
            'frame': 'christmas-frame.jpg',
            'story': 'christmas-story.jpg',
            'zip': 'christmas-semua-foto.zip',
            'guest_name': guest_name,
            'guest_email': guest_email or '',
            'style': style['name'],
            'progress': 100,
            'phase': 'Selesai! Selamat Natal!',
        }
        if mp4_path and os.path.isfile(mp4_path):
            done_payload['mp4'] = 'christmas-video.mp4'

        # Auto-upload to Google Drive when configured (just like Pixora!)
        drive_cfg = gdrive_uploader.get_drive_status()
        if drive_cfg.get('configured'):
            _update_progress(job_id, 'Mengunggah ke Google Drive & membuat QR Code...', 92)
            drive_res = gdrive_uploader.upload_job_to_drive(
                job_id, job_path, guest_name, guest_email=guest_email
            )
            if drive_res.get('success'):
                done_payload['drive_url'] = drive_res['drive_url']
                done_payload['qr_base64'] = drive_res['qr_base64']
                done_payload['email_sent'] = drive_res.get('email_sent', False)
                done_payload['email_sent_to'] = drive_res.get('email_sent_to')
            else:
                done_payload['drive_error'] = drive_res.get('message') or drive_res.get('error')

        with JOBS_LOCK:
            JOBS[job_id].update(done_payload)
    except Exception as exc:
        with JOBS_LOCK:
            JOBS[job_id].update(status='error', error=str(exc))


# -----------------------------------------------------------------------------
# Flask Routes
# -----------------------------------------------------------------------------

@app.get('/')
def index():
    _load_runtime_config()
    return render_template(
        'photobooth.html',
        styles=STYLES,
        frames=_list_frames(),
        drive_status=gdrive_uploader.get_drive_status(),
    )


@app.get('/share/<job_id>')
def share_page(job_id):
    """Mobile-friendly Christmas download page for local/LAN QR fallback."""
    job_path = os.path.join(JOB_DIR, job_id)
    if not os.path.isdir(job_path):
        return 'Sesi foto tidak ditemukan atau sudah berakhir.', 404
    with JOBS_LOCK:
        job = dict(JOBS.get(job_id) or {})
    guest_name = job.get('guest_name', 'Tamu Natal')
    style_name = job.get('style', 'Classic Noel')
    has_mp4 = os.path.isfile(os.path.join(job_path, 'christmas-video.mp4'))
    return render_template(
        'share.html',
        job_id=job_id,
        guest_name=guest_name,
        style_name=style_name,
        has_mp4=has_mp4,
        drive_url=job.get('drive_url', ''),
    )


@app.get('/styles/<path:filename>')
def style_image(filename):
    return send_from_directory(STYLE_DIR, filename)


@app.get('/frames/<path:filename>')
def frame_image(filename):
    found = _find_frame_file(filename)
    if found:
        return send_from_directory(os.path.dirname(found), os.path.basename(found))
    return send_from_directory(FRAME_DIR, filename)


@app.get('/api/health')
def health():
    return jsonify(
        ok=True,
        app='ChristmasPhotobooth',
        frames_count=len(_list_frames()),
        styles_count=len(STYLES),
        drive=gdrive_uploader.get_drive_status(),
    )


@app.post('/api/captures')
def create_capture():
    _load_runtime_config()
    images = request.files.getlist('photos')
    style_id = (request.form.get('style') or 'classic_noel').strip()
    frame_rel_path = (request.form.get('frame') or '').strip() or None
    selected_value = request.form.get('selected', '')
    guest_name = ' '.join(request.form.get('guest_name', '').split())[:32] or 'Tamu Natal'
    guest_email = request.form.get('guest_email', '').strip()[:96]

    style = next((item for item in STYLES if item['id'] == style_id), STYLES[0])
    if len(images) != 5 or any(not image.filename for image in images):
        return jsonify(error='Sesi harus berisi tepat 5 foto.'), 400

    try:
        selected_indices = [int(v) for v in selected_value.split(',') if v.strip() != '']
    except ValueError:
        selected_indices = []
    if len(selected_indices) != 3 or len(set(selected_indices)) != 3 or any(
            idx < 0 or idx >= 5 for idx in selected_indices):
        return jsonify(error='Pilih tepat 3 foto untuk frame Natal.'), 400

    job_id = uuid.uuid4().hex
    job_path = os.path.join(JOB_DIR, job_id)
    os.makedirs(job_path, exist_ok=True)
    image_paths = []
    for idx, image in enumerate(images):
        ext = os.path.splitext(secure_filename(image.filename))[1].lower() or '.jpg'
        if ext not in ALLOWED_EXTENSIONS:
            return jsonify(error='Gunakan gambar JPG, PNG, atau WebP.'), 400
        image_path = os.path.join(job_path, f'capture_{idx + 1:02d}{ext}')
        image.save(image_path)
        image_paths.append(image_path)

    with JOBS_LOCK:
        JOBS[job_id] = {
            'status': 'processing',
            'style': style['name'],
            'guest_name': guest_name,
            'guest_email': guest_email,
            'progress': 5,
            'phase': 'Menyiapkan foto Natal...',
        }

    if os.environ.get('VERCEL'):
        run_job(job_id, image_paths, selected_indices, style, guest_name,
                guest_email=guest_email, frame_rel_path=frame_rel_path)
        with JOBS_LOCK:
            job = dict(JOBS.get(job_id, {}))
        if job.get('status') == 'error':
            return jsonify(error=job.get('error', 'Proses foto gagal.')), 500
        with open(os.path.join(job_path, job['gif']), 'rb') as f:
            gif_b64 = 'data:image/gif;base64,' + base64.b64encode(f.read()).decode('ascii')
        with open(os.path.join(job_path, job['frame']), 'rb') as f:
            frame_b64 = 'data:image/jpeg;base64,' + base64.b64encode(f.read()).decode('ascii')
        with open(os.path.join(job_path, job['story']), 'rb') as f:
            story_b64 = 'data:image/jpeg;base64,' + base64.b64encode(f.read()).decode('ascii')
        return jsonify(
            job_id=job_id,
            status='done',
            style=job.get('style', style['name']),
            guest_name=guest_name,
            gif_url=gif_b64,
            frame_url=frame_b64,
            story_url=story_b64,
            drive_url=job.get('drive_url'),
            qr_base64=job.get('qr_base64'),
            drive_error=job.get('drive_error'),
            email_sent=job.get('email_sent', False),
            email_sent_to=job.get('email_sent_to') or guest_email,
        ), 200

    threading.Thread(
        target=run_job,
        args=(job_id, image_paths, selected_indices, style, guest_name, guest_email, frame_rel_path),
        daemon=True,
    ).start()
    return jsonify(job_id=job_id), 202


@app.get('/api/jobs/<job_id>')
def job_status(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return jsonify(error='Sesi photobooth tidak ditemukan.'), 404
        response = dict(job)
    if response.get('status') == 'done':
        response['gif_url'] = f'/results/{job_id}/{response["gif"]}'
        response['frame_url'] = f'/results/{job_id}/{response["frame"]}'
        response['story_url'] = f'/results/{job_id}/{response["story"]}'
        response['zip_url'] = f'/results/{job_id}/{response["zip"]}'
        if 'mp4' in response:
            response['mp4_url'] = f'/results/{job_id}/{response["mp4"]}'
        share_url = _build_share_url(job_id)
        response['local_url'] = share_url
        if not response.get('qr_base64'):
            response['local_qr_base64'] = gdrive_uploader.generate_qr_base64(share_url)
    return jsonify(response)


@app.post('/api/jobs/<job_id>/upload-drive')
def upload_drive(job_id):
    _load_runtime_config()
    body = request.get_json(silent=True) or {}
    fallback_drive_url = (body.get('drive_url') or '').strip()

    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            if fallback_drive_url:
                return jsonify(
                    success=True,
                    needs_setup=False,
                    drive_url=fallback_drive_url,
                    qr_base64=gdrive_uploader.generate_qr_base64(fallback_drive_url),
                )
            return jsonify(error='Sesi photobooth tidak ditemukan.'), 404
        if job.get('status') != 'done':
            return jsonify(error='Hasil foto belum siap diunggah.'), 409
        guest_name = job.get('guest_name', 'Tamu Natal')
        guest_email = job.get('guest_email', '')
        if job.get('drive_url') and job.get('qr_base64'):
            return jsonify(
                success=True,
                needs_setup=False,
                drive_url=job['drive_url'],
                qr_base64=job['qr_base64'],
                email_sent=job.get('email_sent', False),
                email_sent_to=job.get('email_sent_to') or guest_email,
            )

    job_path = os.path.join(JOB_DIR, job_id)
    result = gdrive_uploader.upload_job_to_drive(job_id, job_path, guest_name, guest_email=guest_email)
    if result.get('success'):
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id]['drive_url'] = result['drive_url']
                JOBS[job_id]['qr_base64'] = result['qr_base64']
                JOBS[job_id]['email_sent'] = result.get('email_sent', False)
                JOBS[job_id]['email_sent_to'] = result.get('email_sent_to')
        return jsonify(result), 200

    # Provide local Wi-Fi QR fallback when Drive isn't configured yet
    share_url = _build_share_url(job_id)
    result['local_url'] = share_url
    result['local_qr_base64'] = gdrive_uploader.generate_qr_base64(share_url)
    return jsonify(result), (200 if result.get('needs_setup') else 502)


@app.post('/api/jobs/<job_id>/send-email')
def send_job_email(job_id):
    _load_runtime_config()
    body = request.get_json(silent=True) or {}
    email = (body.get('email') or '').strip()[:96]
    if not email or '@' not in email or '.' not in email:
        return jsonify(success=False, error='Masukkan alamat email yang valid (contoh: nama@gmail.com).'), 400

    with JOBS_LOCK:
        job = dict(JOBS.get(job_id) or {})

    guest_name = job.get('guest_name') or (body.get('guest_name') or '').strip()[:32] or email.split('@', 1)[0]
    drive_url = job.get('drive_url') or (body.get('drive_url') or '').strip()
    job_path = os.path.join(JOB_DIR, job_id)
    if not os.path.isdir(job_path):
        job_path = None

    result = gdrive_uploader.send_drive_link_email(
        recipient_email=email,
        guest_name=guest_name,
        drive_url=drive_url,
        job_id=job_id,
        job_path=job_path,
    )
    if result.get('success'):
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id]['guest_email'] = email
                JOBS[job_id]['email_sent'] = True
                JOBS[job_id]['email_sent_to'] = email
                if result.get('drive_url'):
                    JOBS[job_id]['drive_url'] = result['drive_url']
                if result.get('qr_base64'):
                    JOBS[job_id]['qr_base64'] = result['qr_base64']
    return jsonify(result), (200 if result.get('success') else 502)


@app.get('/results/<job_id>/<path:filename>')
def result_image(job_id, filename):
    folder = os.path.join(JOB_DIR, job_id)
    target_path = os.path.join(folder, filename)
    is_attachment = filename.lower().endswith('.zip')
    if os.path.isfile(target_path):
        return send_from_directory(os.path.dirname(target_path), os.path.basename(target_path), as_attachment=is_attachment)
    return jsonify(error='File hasil tidak ditemukan.'), 404


# -----------------------------------------------------------------------------
# Admin Config Endpoints (PIN-protected, default 1225)
# -----------------------------------------------------------------------------

def _is_admin_authorized():
    expected_pin = os.environ.get('ADMIN_PIN', '1225').strip()
    if not expected_pin:
        return True
    provided = (request.headers.get('x-admin-pin') or '').strip()
    return provided == expected_pin


@app.get('/api/admin/config')
def admin_get_config():
    _load_runtime_config()
    if not _is_admin_authorized():
        return jsonify(ok=False, error='PIN Admin salah.'), 403
    return jsonify(
        ok=True,
        drive_status=gdrive_uploader.get_drive_status(),
        config={
            'GAS_WEBHOOK_URL': os.environ.get('GAS_WEBHOOK_URL', ''),
            'GDRIVE_FOLDER_ID': gdrive_uploader.get_parent_folder_id(),
            'FRAME_GDRIVE_FOLDER_ID': os.environ.get('FRAME_GDRIVE_FOLDER_ID', ''),
            'SMTP_HOST': os.environ.get('SMTP_HOST', 'smtp.gmail.com'),
            'SMTP_PORT': os.environ.get('SMTP_PORT', '465'),
            'SMTP_USER': os.environ.get('SMTP_USER', ''),
            'SMTP_PASSWORD_SET': bool(os.environ.get('SMTP_PASSWORD', '').strip()),
        },
    )


@app.post('/api/admin/config')
def admin_save_config():
    _load_runtime_config()
    if not _is_admin_authorized():
        return jsonify(ok=False, error='PIN Admin salah.'), 403
    body = request.get_json(silent=True) or {}
    updates = {}
    for key in ADMIN_ALLOWED_KEYS:
        if key in body:
            val = str(body[key] or '').strip()
            if key == 'SMTP_PASSWORD' and not val:
                continue
            if key == 'ADMIN_PIN' and not val:
                continue
            updates[key] = val
    _save_runtime_config(updates)
    return jsonify(ok=True, drive_status=gdrive_uploader.get_drive_status())


if __name__ == '__main__':
    os.makedirs(JOB_DIR, exist_ok=True)
    port = int(os.environ.get('PORT', '5000'))
    print(f'[*] Christmas Photobooth berjalan di http://127.0.0.1:{port}')
    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)
