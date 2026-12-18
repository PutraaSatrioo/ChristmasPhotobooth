"""Christmas Photobooth — Original Instant Mirror Booth powered by Pixora APIs (AI, Google Drive & Bootstrap)."""
import base64
import collections
import html as _html
import json
import math
import os
import queue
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
from requests.adapters import HTTPAdapter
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

# Curated Christmas Looks — each works in BOTH "Filter Cepat" AND "Pixora AI Natal"!
STYLES = [
    {
        'id': 'classic_noel',
        'name': 'Classic Noel',
        'badge': 'FAVORIT',
        'mood': 'Merah Natal hangat & kilau bokeh',
        'css_filter': 'contrast(1.06) saturate(1.18) sepia(0.08)',
        'prompt_desc': (
            'classic festive Christmas portrait oil painting style, glowing red and white holiday decor, '
            'twinkling golden Christmas tree bokeh lights, evergreen pine garlands, warm cozy cinematic lighting, '
            'rich painterly brushstrokes, joyful holiday atmosphere'
        ),
    },
    {
        'id': 'snowy_wonderland',
        'name': 'Snowy Magic',
        'badge': 'SALJU',
        'mood': 'Salju turun & kilau musim dingin',
        'css_filter': 'brightness(1.06) contrast(1.04) saturate(0.92) hue-rotate(-6deg)',
        'prompt_desc': (
            'magical Winter Wonderland Christmas illustration style, softly falling glowing snowflakes, '
            'frosted evergreen pine trees covered in snow, shimmering icy silver and crimson accents, '
            'dreamy fairytale Christmas Eve atmosphere, crisp facial details'
        ),
    },
    {
        'id': 'cozy_fireplace',
        'name': 'Cozy Santa',
        'badge': 'HANGAT',
        'mood': 'Suasana perapian & kado Natal',
        'css_filter': 'contrast(1.05) saturate(1.12) sepia(0.22) brightness(1.02)',
        'prompt_desc': (
            'cozy Santa workshop Christmas storybook illustration style, warm glowing amber fireplace light, '
            'festive red ribbons, wrapped gifts, holly leaves, sparkling golden fairy lights, charming painterly warmth'
        ),
    },
    {
        'id': 'candy_cane_pop',
        'name': 'Candy Pop',
        'badge': 'CERIA',
        'mood': 'Merah putih ceria ala permen Natal',
        'css_filter': 'contrast(1.14) saturate(1.28) brightness(1.04)',
        'prompt_desc': (
            'vibrant playful 3D animated holiday film style like a modern Christmas movie, crisp peppermint '
            'red and snow white palette, pine green ornaments, sparkling snow confetti, bright joyful studio lighting'
        ),
    },
    {
        'id': 'pine_evergreen',
        'name': 'Pine & Holly',
        'badge': 'ELEGAN',
        'mood': 'Cemara hijau sinematik & emas',
        'css_filter': 'contrast(1.08) saturate(1.05) hue-rotate(6deg) brightness(0.98)',
        'prompt_desc': (
            'elegant Nordic Christmas fine-art painting style, deep emerald pine forest background, '
            'crimson holly berries, glowing golden starlight, timeless editorial holiday portrait brushwork'
        ),
    },
    {
        'id': 'golden_eve',
        'name': 'Golden Eve',
        'badge': 'BINTANG',
        'mood': 'Kilau bintang emas Malam Natal',
        'css_filter': 'brightness(1.05) contrast(1.06) saturate(1.15) sepia(0.16)',
        'prompt_desc': (
            'luminous Golden Christmas Eve watercolor and gouache art style, sparkling champagne gold stars, '
            'soft glowing cathedral candlelight, festive crimson and snow white highlights, magical holiday radiance'
        ),
    },
]

_PIXORA_CONFIG_KEYS = (
    'PHOTOBOOTH_ENGINE',
    'DEFAULT_AI_MODEL',
    'ENABLED_AI_MODELS',
    'BIFROST_API_URL',
    'IMAGE_API_KEY',
    'QWEN_BIFROST_MODEL',
    'BONSAI_IMAGE_MODEL',
    'IMAGE_HEALTH_URL',
    'IMAGE_API_URL',
    'COLAB_IMAGE_MODEL',
    'BONSAI_API_STEPS',
    'IMAGE_API_MODE',
    'IMAGE_API_GRID_WIDTH',
    'IMAGE_API_GRID_HEIGHT',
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
    'SUPABASE_URL',
    'SUPABASE_ANON_KEY',
    'SUPABASE_AUTH_URL',
    'SUPABASE_AUTH_ANON_KEY',
)

_DEFAULT_AI_PREFS_SUPABASE_URL = 'https://sxterbglnymmgonxobpk.supabase.co'
_DEFAULT_AI_PREFS_SUPABASE_ANON_KEY = 'sb_publishable_wLniC2clRroB89e4lxQrJg_BBbHX-NC'
_VALID_AI_MODELS = ('qwen_bifrost', 'bonsai', 'qwen_colab')

JOBS = {}
JOBS_LOCK = threading.Lock()
RENDER_MAX_WORKERS = max(2, min(4, int(os.environ.get('RENDER_MAX_WORKERS', '3'))))
RENDER_QUEUE = queue.Queue()
RENDER_QUEUE_LOCK = threading.Lock()
RENDER_QUEUED_IDS = collections.deque()
RENDER_WORKERS = []
RENDER_WORKERS_STARTED = False
RENDER_STATS = {'active': 0, 'completed': 0, 'failed': 0}
RUNTIME_CFG_LOCK = threading.Lock()
RUNTIME_CFG_CACHE = {}
RUNTIME_CFG_FETCHED_AT = 0.0
NESAMATE_BOOTSTRAP_CACHE = {}
NESAMATE_BOOTSTRAP_AT = 0.0
NESAMATE_BOOTSTRAP_LOCK = threading.Lock()
FRAME_TEMPLATE_CACHE = {}
FRAME_TEMPLATE_LOCK = threading.Lock()
HTTP_SESSION = None
HTTP_SESSION_LOCK = threading.Lock()
API_RR_INDEX = 0
API_RR_LOCK = threading.Lock()

app = Flask(
    __name__,
    template_folder=os.path.join(ROOT, 'templates'),
    static_folder=os.path.join(ROOT, 'static'),
)
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['MAX_CONTENT_LENGTH'] = 60 * 1024 * 1024
LANCZOS = getattr(Image, 'Resampling', Image).LANCZOS


# -----------------------------------------------------------------------------
# HTTP Session & Pixora Centralized Bootstrap Sync (NesaMate + Supabase + Local)
# -----------------------------------------------------------------------------

def _get_http_session():
    global HTTP_SESSION
    with HTTP_SESSION_LOCK:
        if HTTP_SESSION is None:
            session = requests.Session()
            adapter = HTTPAdapter(pool_connections=8, pool_maxsize=8)
            session.mount('https://', adapter)
            session.mount('http://', adapter)
            HTTP_SESSION = session
        return HTTP_SESSION


def _nesamate_config():
    api_base = os.environ.get('NESAMATE_API_BASE', 'https://nesamate.vercel.app/api').strip().rstrip('/')
    pos_key = os.environ.get('NESAMATE_POS_KEY', 'nesa-pos-1-secret-key').strip()
    return api_base, pos_key


def _nesamate_fetch_bootstrap(force=False):
    """Fetch Pixora's live centralized config (AI URLs, IMAGE_API_KEY, GAS_WEBHOOK_URL, Drive) from NesaMate."""
    global NESAMATE_BOOTSTRAP_CACHE, NESAMATE_BOOTSTRAP_AT
    now = time.time()
    ttl = max(15, int(os.environ.get('NESAMATE_BOOTSTRAP_TTL', '60')))
    with NESAMATE_BOOTSTRAP_LOCK:
        if not force and NESAMATE_BOOTSTRAP_CACHE and (now - NESAMATE_BOOTSTRAP_AT) < ttl:
            return dict(NESAMATE_BOOTSTRAP_CACHE)
        api_base, pos_key = _nesamate_config()
        if not api_base or not pos_key:
            return dict(NESAMATE_BOOTSTRAP_CACHE)
        try:
            resp = _get_http_session().get(
                f'{api_base}/pos/bootstrap',
                headers={'x-pos-key': pos_key},
                timeout=3.5,
            )
            if resp.ok and resp.content:
                data = resp.json()
                if isinstance(data, dict):
                    raw_cfg = data.get('config') if isinstance(data.get('config'), dict) else {}
                    parsed = {}
                    for k, v in raw_cfg.items():
                        key = str(k).strip()
                        if key in _PIXORA_CONFIG_KEYS and v is not None:
                            val = str(v).strip()
                            if val:
                                parsed[key] = val
                    if data.get('supabase_url'):
                        parsed['SUPABASE_URL'] = str(data['supabase_url']).strip()
                    if data.get('supabase_anon_key'):
                        parsed['SUPABASE_ANON_KEY'] = str(data['supabase_anon_key']).strip()
                    NESAMATE_BOOTSTRAP_CACHE = parsed
                    NESAMATE_BOOTSTRAP_AT = now
        except Exception as exc:
            print(f'[Pixora Bootstrap] Notice (offline/skip): {exc}')
        return dict(NESAMATE_BOOTSTRAP_CACHE)


def _fetch_supabase_pixora_config():
    """Optional fallback: read Pixora's Supabase pixora_config row for AI preferences."""
    sb_url = (os.environ.get('PIXORA_AI_SUPABASE_URL') or _DEFAULT_AI_PREFS_SUPABASE_URL).strip().rstrip('/')
    sb_key = (os.environ.get('PIXORA_AI_SUPABASE_ANON_KEY') or _DEFAULT_AI_PREFS_SUPABASE_ANON_KEY).strip()
    if not sb_url or not sb_key:
        return {}
    try:
        resp = _get_http_session().get(
            f'{sb_url}/rest/v1/pixora_config?id=eq.colab_api&select=config',
            headers={
                'apikey': sb_key,
                'Authorization': f'Bearer {sb_key}',
                'Content-Type': 'application/json',
            },
            timeout=3,
        )
        if resp.ok:
            rows = resp.json()
            if isinstance(rows, list) and rows and isinstance(rows[0].get('config'), dict):
                return rows[0]['config']
    except Exception:
        pass
    return {}


def _load_runtime_config(force=False):
    """Merge local .runtime_config.json + Pixora NesaMate bootstrap + Supabase AI prefs into os.environ."""
    global RUNTIME_CFG_CACHE, RUNTIME_CFG_FETCHED_AT
    now = time.time()
    with RUNTIME_CFG_LOCK:
        if not force and RUNTIME_CFG_FETCHED_AT and (now - RUNTIME_CFG_FETCHED_AT) < 60:
            return dict(RUNTIME_CFG_CACHE)

        merged = {}
        # 1. Pixora centralized bootstrap (BIFROST_API_URL, IMAGE_API_KEY, GAS_WEBHOOK_URL, etc.)
        boot_cfg = _nesamate_fetch_bootstrap(force=force)
        merged.update(boot_cfg)

        # 2. Pixora Supabase AI prefs (DEFAULT_AI_MODEL, ENABLED_AI_MODELS)
        sb_cfg = _fetch_supabase_pixora_config()
        for k in ('DEFAULT_AI_MODEL', 'ENABLED_AI_MODELS'):
            if sb_cfg.get(k):
                merged[k] = str(sb_cfg[k]).strip()

        # 3. Local admin overrides take precedence when saved explicitly
        if os.path.isfile(RUNTIME_CFG_FILE):
            try:
                with open(RUNTIME_CFG_FILE, 'r', encoding='utf-8') as fh:
                    local_data = json.load(fh)
                if isinstance(local_data, dict):
                    for k, v in local_data.items():
                        if k in _PIXORA_CONFIG_KEYS and v is not None and str(v).strip():
                            merged[k] = str(v).strip()
            except Exception:
                pass

        for k, v in merged.items():
            if v:
                os.environ[k] = v

        RUNTIME_CFG_CACHE = merged
        RUNTIME_CFG_FETCHED_AT = now
        return dict(merged)


def _save_runtime_config(updates):
    clean = {}
    for key, val in updates.items():
        if key in _PIXORA_CONFIG_KEYS and val is not None:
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
            if val:
                os.environ[key] = val
            else:
                os.environ.pop(key, None)
        try:
            with open(RUNTIME_CFG_FILE, 'w', encoding='utf-8') as fh:
                json.dump(existing, fh, indent=2)
        except OSError:
            pass

        if 'GDRIVE_FOLDER_ID' in clean and clean['GDRIVE_FOLDER_ID'] and not os.environ.get('VERCEL'):
            try:
                with open(gdrive_uploader.CONFIG_FILE, 'w', encoding='utf-8') as cfg_fh:
                    json.dump({'folder_id': clean['GDRIVE_FOLDER_ID']}, cfg_fh, indent=2)
            except OSError:
                pass

        RUNTIME_CFG_CACHE.update(clean)
    return True


def _get_pixora_ai_status():
    _load_runtime_config()
    api_key = os.environ.get('IMAGE_API_KEY', '').strip()
    bifrost = os.environ.get('BIFROST_API_URL', 'https://bifrost.hcm-lab.id/v1/chat/completions').strip()
    colab = os.environ.get('IMAGE_API_URL', '').strip()
    default_model = os.environ.get('DEFAULT_AI_MODEL', 'qwen_bifrost').strip().lower()
    if default_model not in _VALID_AI_MODELS:
        default_model = 'qwen_bifrost'
    return {
        'configured': bool(api_key and (bifrost or colab)),
        'default_model': default_model,
        'has_bifrost': bool(bifrost),
        'has_colab': bool(colab),
    }


def _get_lan_ip():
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
    host = request.host
    scheme = request.scheme
    if host.startswith('127.0.0.1') or host.startswith('localhost'):
        lan_ip = _get_lan_ip()
        if lan_ip:
            port = host.split(':', 1)[1] if ':' in host else '5000'
            host = f'{lan_ip}:{port}'
    return f'{scheme}://{host}/share/{job_id}'


# -----------------------------------------------------------------------------
# Pixora AI Image-to-Image Engine (Qwen Bifrost / Bonsai 4B / Qwen Colab)
# -----------------------------------------------------------------------------

def _build_ai_models():
    _load_runtime_config()
    bifrost_url = os.environ.get('BIFROST_API_URL', 'https://bifrost.hcm-lab.id/v1/chat/completions').strip()
    colab_url = os.environ.get('IMAGE_API_URL', bifrost_url).strip()
    default_steps = int(os.environ.get('BONSAI_API_STEPS', '4'))
    return {
        'qwen_bifrost': {
            'id': 'qwen_bifrost',
            'display_name': 'Pixora Qwen 2.1',
            'endpoint': bifrost_url,
            'model': os.environ.get('QWEN_BIFROST_MODEL', 'vllm/Qwen/Qwen-Image-2.1').strip(),
            'steps': default_steps,
            'guidance_scale': float(os.environ.get('QWEN_GUIDANCE_SCALE', '1.0')),
        },
        'bonsai': {
            'id': 'bonsai',
            'display_name': 'Pixora Bonsai 4B',
            'endpoint': bifrost_url,
            'model': os.environ.get('BONSAI_IMAGE_MODEL', 'vllm-omni/prism-ml/bonsai-image-ternary-4B-unpacked').strip(),
            'steps': int(os.environ.get('BONSAI_MODEL_STEPS', '8')),
            'guidance_scale': float(os.environ.get('BONSAI_GUIDANCE_SCALE', '1.5')),
        },
        'qwen_colab': {
            'id': 'qwen_colab',
            'display_name': 'Pixora Qwen Colab',
            'endpoint': colab_url,
            'model': os.environ.get('COLAB_IMAGE_MODEL', 'addlabsviral/Qwen-Image-2.1-Turbo-4bit').strip(),
            'steps': default_steps,
            'guidance_scale': 1.0,
        },
    }


def _encode_pil_data_url(image, quality=92):
    buf = BytesIO()
    image.convert('RGB').save(buf, format='JPEG', quality=quality, optimize=True)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')


def _extract_image_bytes_from_chat_result(result, session):
    content = result['choices'][0]['message']['content']
    parts = content if isinstance(content, list) else [{'type': 'text', 'text': content}]
    image_url = None
    for part in parts:
        if isinstance(part, dict) and (part.get('image_url') or part.get('image')):
            value = part.get('image_url') or part.get('image')
            image_url = value.get('url') if isinstance(value, dict) else value
            break
        text_value = part.get('text', '') if isinstance(part, dict) else ''
        if text_value.startswith(('data:image/', 'https://', 'http://')):
            image_url = text_value.strip()
            break
    if not image_url:
        raise ValueError('Response Pixora AI tidak berisi image_url.')
    if image_url.startswith('data:image/'):
        image_bytes = base64.b64decode(image_url.split(',', 1)[1])
    else:
        image_response = session.get(image_url, timeout=60)
        image_response.raise_for_status()
        image_bytes = image_response.content
    with Image.open(BytesIO(image_bytes)) as generated:
        generated.verify()
    return image_bytes


def _call_pixora_image_api(prompt, source_data_url, out_width, out_height, ai_model_key=None):
    global API_RR_INDEX
    _load_runtime_config()
    api_key = os.environ.get('IMAGE_API_KEY', '').strip()
    if not api_key:
        raise RuntimeError('IMAGE_API_KEY belum tersedia dari bootstrap Pixora.')

    models = _build_ai_models()
    key = (ai_model_key or os.environ.get('DEFAULT_AI_MODEL', 'qwen_bifrost')).strip().lower()
    model_cfg = models.get(key) or models['qwen_bifrost']
    endpoints = [u.strip() for u in (model_cfg.get('endpoint') or '').split(',') if u.strip()]
    if not endpoints:
        raise RuntimeError('Endpoint Pixora AI belum dikonfigurasi.')

    with API_RR_LOCK:
        start = API_RR_INDEX % len(endpoints)
        API_RR_INDEX += 1
    ordered = endpoints[start:] + endpoints[:start]

    payload = {
        'model': model_cfg['model'],
        'messages': [{'role': 'user', 'content': [
            {'type': 'text', 'text': prompt},
            {'type': 'image_url', 'image_url': {'url': source_data_url}},
        ]}],
        'extra_body': {
            'height': out_height,
            'width': out_width,
            'num_inference_steps': model_cfg['steps'],
            'guidance_scale': model_cfg['guidance_scale'],
        },
    }
    session = _get_http_session()
    timeout = int(os.environ.get('IMAGE_API_TIMEOUT', '140'))
    last_exc = None
    for attempt in range(max(2, len(ordered))):
        endpoint = ordered[attempt % len(ordered)]
        try:
            resp = session.post(
                endpoint,
                json=payload,
                headers={'Content-Type': 'application/json', 'x-api-key': api_key},
                timeout=timeout,
            )
            resp.raise_for_status()
            return _extract_image_bytes_from_chat_result(resp.json(), session)
        except Exception as exc:
            last_exc = exc
            if attempt < max(2, len(ordered)) - 1:
                time.sleep(1.0)
                continue
    raise RuntimeError(f'Pixora AI gagal: {last_exc}')


def _render_3shot_grid_via_pixora_ai(image_paths, style, output_paths, ai_model_key=None):
    """Combine 3 Christmas booth shots into a single crisp 3x1 grid -> 1 fast Pixora AI call -> split back."""
    grid_w = 1152
    grid_h = 512
    cols = len(image_paths)
    pad = 8
    tile_w = (grid_w - pad * (cols + 1)) // cols
    tile_h = grid_h - pad * 2
    pad_x = max(4, (grid_w - tile_w * cols) // (cols + 1))

    grid_img = Image.new('RGB', (grid_w, grid_h), (255, 255, 255))
    boxes = []
    for idx, img_path in enumerate(image_paths):
        x0 = pad_x + idx * (tile_w + pad_x)
        y0 = pad
        with Image.open(img_path) as src:
            tile = _cover_image(ImageOps.exif_transpose(src), (tile_w, tile_h))
        grid_img.paste(tile, (x0, y0))
        boxes.append((x0, y0, x0 + tile_w, y0 + tile_h))

    prompt = (
        f'Transform this 3-panel Christmas photobooth collage into a vibrant {style["prompt_desc"]} '
        f'while strictly preserving every person, exact face, expression, glasses, pose, and white panel divider '
        f'across all {cols} panels. Keep every facial feature sharp, clear, and recognizable with joyful holiday colors.'
    )
    rendered_bytes = _call_pixora_image_api(
        prompt, _encode_pil_data_url(grid_img), grid_w, grid_h, ai_model_key=ai_model_key
    )
    with Image.open(BytesIO(rendered_bytes)) as rendered:
        rendered_rgb = rendered.convert('RGB')
        if rendered_rgb.size != (grid_w, grid_h):
            rendered_rgb = rendered_rgb.resize((grid_w, grid_h), resample=LANCZOS)

    inset = 4
    for (x0, y0, x1, y1), out_path in zip(boxes, output_paths):
        crop = rendered_rgb.crop((x0 + inset, y0 + inset, max(x0 + inset + 1, x1 - inset), max(y0 + inset + 1, y1 - inset)))
        crop = crop.filter(ImageFilter.UnsharpMask(radius=1.1, percent=115, threshold=3))
        crop.save(out_path, format='JPEG', quality=94, optimize=True)


# -----------------------------------------------------------------------------
# Frame Discovery & Slot Detection
# -----------------------------------------------------------------------------

def _pretty_frame_label(filename, fallback_idx):
    stem = os.path.splitext(filename)[0]
    cleaned = re.sub(r'^\d+[_\-\s]*', '', stem).replace('_', ' ').replace('-', ' ').strip()
    return cleaned.title() if cleaned else f'Frame Natal #{fallback_idx}'


def _list_frames():
    frames = []
    if not os.path.isdir(FRAME_DIR):
        return frames
    idx = 1
    candidates = []
    for entry in sorted(os.listdir(FRAME_DIR)):
        if entry.startswith('_'):
            continue
        full = os.path.join(FRAME_DIR, entry)
        if os.path.isdir(full):
            for fname in sorted(os.listdir(full)):
                if os.path.splitext(fname)[1].lower() in ALLOWED_EXTENSIONS:
                    candidates.append((f'{entry}/{fname}', fname, entry))
        elif os.path.isfile(full) and os.path.splitext(entry)[1].lower() in ALLOWED_EXTENSIONS:
            candidates.append((entry, entry, 'Natal'))

    for rel, fname, cat in candidates:
        meta = {
            'id': rel,
            'label': _pretty_frame_label(fname, idx),
            'category': cat,
            'url': f'/frames/{rel}',
            'width': 900,
            'height': 2400,
            'slots': [],
        }
        try:
            source_frame, slots, _ = _get_frame_template(rel)
            fw, fh = source_frame.size
            meta['width'] = fw
            meta['height'] = fh
            meta['slots'] = [
                {
                    'leftPct': round(left / fw * 100, 3),
                    'topPct': round(top / fh * 100, 3),
                    'widthPct': round((right - left) / fw * 100, 3),
                    'heightPct': round((bottom - top) / fh * 100, 3),
                }
                for left, top, right, bottom in slots
            ]
        except Exception as exc:
            print(f'[Frame Meta] Gagal membaca slot {rel}: {exc}')
        frames.append(meta)
        idx += 1
    return frames


def _find_frame_file(rel_path):
    norm = (rel_path or '').replace('\\', '/').lstrip('/')
    if not norm:
        return None
    candidate = os.path.abspath(os.path.join(FRAME_DIR, norm))
    if candidate.startswith(os.path.abspath(FRAME_DIR) + os.sep) and os.path.isfile(candidate):
        return candidate
    return None


def _extract_three_slots_from_mask(mask, width, min_area_ratio=0.04):
    """2D connected-component bounding box detector supporting vertical strips, side-by-side, and asymmetric collages."""
    height, full_w = mask.shape[:2]
    # Downsample by 4x for ultra-fast connected-component labeling in pure Python/NumPy
    step = 4
    small = mask[::step, ::step]
    sh, sw = small.shape
    visited = np.zeros((sh, sw), dtype=np.bool_)
    boxes = []
    min_small_pixels = max(60, int(sh * sw * min_area_ratio))

    ys_all, xs_all = np.nonzero(small)
    for sy, sx in zip(ys_all.tolist(), xs_all.tolist()):
        if visited[sy, sx]:
            continue
        # Iterative flood fill
        stack = [(sy, sx)]
        visited[sy, sx] = True
        min_x = max_x = sx
        min_y = max_y = sy
        count = 0
        while stack:
            cy, cx = stack.pop()
            count += 1
            if cx < min_x:
                min_x = cx
            if cx > max_x:
                max_x = cx
            if cy < min_y:
                min_y = cy
            if cy > max_y:
                max_y = cy
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < sh and 0 <= nx < sw and small[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    stack.append((ny, nx))
        if count >= min_small_pixels:
            x0 = max(0, min_x * step)
            y0 = max(0, min_y * step)
            x1 = min(full_w, (max_x + 1) * step)
            y1 = min(height, (max_y + 1) * step)
            # Refine exact bounds on full-res mask
            sub = mask[y0:y1, x0:x1]
            sub_ys, sub_xs = np.nonzero(sub)
            if sub_ys.size:
                rx0 = x0 + int(sub_xs.min())
                ry0 = y0 + int(sub_ys.min())
                rx1 = x0 + int(sub_xs.max()) + 1
                ry1 = y0 + int(sub_ys.max()) + 1
                boxes.append((rx0, ry0, rx1, ry1))

    # Keep top 3 largest boxes if tiny stray transparent pixels existed, then sort in natural reading order (top -> left)
    if len(boxes) > 3:
        boxes.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
        boxes = boxes[:3]
    boxes.sort(key=lambda b: (b[1] // max(1, height // 12), b[0]))
    return boxes


def _detect_frame_slots_and_masks(frame_image):
    rgba = frame_image.convert('RGBA')
    rgba_arr = np.asarray(rgba, dtype=np.float64)
    rgb = rgba_arr[:, :, :3]
    alpha = rgba_arr[:, :, 3]
    _, width = rgb.shape[:2]

    candidates = [
        (alpha < 128, 0.04),
        ((rgb[:, :, 1] > 140) & (rgb[:, :, 1] > rgb[:, :, 0] * 1.35) & (rgb[:, :, 1] > rgb[:, :, 2] * 1.2), 0.04),
        ((rgb[:, :, 0] > 235) & (rgb[:, :, 1] > 235) & (rgb[:, :, 2] > 235), 0.05),
    ]
    for mask, min_area in candidates:
        slots = _extract_three_slots_from_mask(mask, width, min_area_ratio=min_area)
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
        raise RuntimeError('Template frame Natal tidak ditemukan di folder frame/.')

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
# Instant Christmas Filters & Snow/Bokeh Overlays
# -----------------------------------------------------------------------------

def _cover_image(image, size):
    return ImageOps.fit(image.convert('RGB'), size, method=LANCZOS)


def _add_snow_overlay(image, seed=2026, density=42, frost_vignette=False):
    base = image.convert('RGBA')
    W, H = base.size
    overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    rng = random.Random(seed)

    soft_layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(soft_layer)
    for _ in range(density):
        x = rng.randint(0, W)
        y = rng.randint(0, H)
        r = rng.uniform(max(1.5, W * 0.0022), max(5.0, W * 0.0085))
        sdraw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rng.randint(95, 225)))
    soft_layer = soft_layer.filter(ImageFilter.GaussianBlur(radius=1.4))

    for _ in range(max(10, density // 3)):
        if rng.random() < 0.72:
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
    if palette is None:
        palette = [(254, 240, 138), (255, 228, 230), (251, 146, 60), (255, 255, 255)]
    base = image.convert('RGBA')
    W, H = base.size
    bokeh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(bokeh)
    rng = random.Random(seed)
    for _ in range(count):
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


def _apply_christmas_filter(image_path, style_id, output_path, seed=1):
    with Image.open(image_path) as raw:
        img = ImageOps.exif_transpose(raw).convert('RGB')

    arr = np.asarray(img, dtype=np.float32)

    if style_id == 'classic_noel':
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
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 0.96 + 4, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.01 + 5, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 1.09 + 8, 0, 255)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Brightness(styled).enhance(1.04)
        styled = ImageEnhance.Contrast(styled).enhance(1.04)
        styled = _add_snow_overlay(styled, seed=200 + seed, density=52, frost_vignette=True)

    elif style_id == 'cozy_fireplace':
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.12 + 8, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.03 + 3, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.86, 0, 255)
        arr = _apply_vignette(arr, 0.25)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Contrast(styled).enhance(1.06)
        styled = _add_bokeh_overlay(styled, seed=300 + seed,
                                    palette=[(253, 186, 116), (254, 240, 138), (251, 146, 60)], count=20)

    elif style_id == 'candy_cane_pop':
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.06 + 4, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.02 + 2, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 1.03 + 3, 0, 255)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Color(styled).enhance(1.24)
        styled = ImageEnhance.Contrast(styled).enhance(1.12)
        styled = _add_snow_overlay(styled, seed=400 + seed, density=24, frost_vignette=False)

    elif style_id == 'pine_evergreen':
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

    else:
        # golden_eve
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 1.09 + 7, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 1.06 + 5, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.91, 0, 255)
        styled = Image.fromarray(arr.astype(np.uint8), mode='RGB')
        styled = ImageEnhance.Contrast(styled).enhance(1.06)
        styled = _add_bokeh_overlay(styled, seed=700 + seed,
                                    palette=[(254, 249, 195), (253, 224, 71), (255, 255, 255)], count=24)

    styled = styled.filter(ImageFilter.UnsharpMask(radius=1.0, percent=110, threshold=3))
    styled.save(output_path, format='JPEG', quality=94, optimize=True)
    return output_path


def _make_story_1080x1920(frame_img):
    """Compose a 1080x1920 (9:16) Story-ready image with a bright blurred background of the photostrip/frame behind it."""
    W, H = 1080, 1920
    bg = ImageOps.fit(frame_img.convert('RGB'), (W, H), method=LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(radius=38))
    # Gentle light festive tint so the blurred frame background stays bright & clean
    tint = Image.new('RGB', (W, H), (220, 38, 38))
    canvas = Image.blend(bg, tint, 0.16).convert('RGBA')
    canvas = _add_snow_overlay(canvas.convert('RGB'), seed=2026, density=45).convert('RGBA')

    target_h = int(H * 0.84)
    ratio = target_h / frame_img.height
    target_w = int(frame_img.width * ratio)
    if target_w > int(W * 0.86):
        target_w = int(W * 0.86)
        target_h = int(frame_img.height * (target_w / frame_img.width))

    strip = frame_img.convert('RGBA').resize((target_w, target_h), LANCZOS)
    x = (W - target_w) // 2
    y = (H - target_h) // 2

    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle([x - 6, y + 10, x + target_w + 6, y + target_h + 18], radius=16, fill=(70, 10, 14, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=22))
    canvas = Image.alpha_composite(canvas, shadow)
    canvas.paste(strip, (x, y), strip)
    return canvas.convert('RGB')


def _draw_gif_star(draw, cx, cy, r, fill, points=5, rotation_deg=0):
    pts = []
    inner_r = r * (0.44 if points == 5 else 0.30)
    step = 180.0 / points
    for i in range(points * 2):
        ang = math.radians(i * step - 90 + rotation_deg)
        rad = r if i % 2 == 0 else inner_r
        pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
    draw.polygon(pts, fill=fill)


def _draw_gif_holly(draw, cx, cy, scale=1.0):
    for ang, col in [(-34, (22, 128, 61, 245)), (32, (16, 94, 46, 245))]:
        rad = math.radians(ang)
        pts = []
        for dx, dy in [(0, 0), (10, -7), (24, -6), (32, 0), (24, 6), (10, 7)]:
            rx = dx * math.cos(rad) - dy * math.sin(rad)
            ry = dx * math.sin(rad) + dy * math.cos(rad)
            pts.append((cx + rx * scale, cy + ry * scale))
        draw.polygon(pts, fill=col)
    for bx, by in [(0, 0), (-5, 5), (5, 5)]:
        br = 4.5 * scale
        draw.ellipse([cx + bx * scale - br, cy + by * scale - br,
                      cx + bx * scale + br, cy + by * scale + br], fill=(220, 38, 38, 255))


def _draw_gif_mini_tree(draw, cx, bottom_y, h, tick=0):
    # Trunk
    tw = h * 0.16
    draw.rectangle([cx - tw / 2, bottom_y - h * 0.16, cx + tw / 2, bottom_y], fill=(112, 60, 30, 255))
    # 3 pine layers
    for yb, yt, hw in [(0.14, 0.48, 0.42), (0.38, 0.72, 0.32), (0.60, 0.92, 0.22)]:
        y1, y2, half = bottom_y - h * yb, bottom_y - h * yt, h * hw
        draw.polygon([(cx, y2), (cx - half, y1), (cx + half, y1)], fill=(20, 96, 50, 255))
        draw.polygon([(cx, y2), (cx, y1), (cx + half * 0.85, y1)], fill=(28, 130, 68, 255))
    # Pulsing golden star on top
    star_r = h * (0.125 if tick % 2 == 0 else 0.10)
    _draw_gif_star(draw, cx, bottom_y - h * 0.96, star_r, (254, 240, 138, 255), points=5, rotation_deg=(tick * 12) % 360)
    # Alternating twinkling tree bulbs
    bulbs = [(-0.16, 0.25), (0.14, 0.28), (-0.01, 0.35), (-0.11, 0.52), (0.10, 0.56), (0.0, 0.72)]
    palette = [(239, 68, 68, 255), (253, 224, 71, 255), (255, 255, 255, 255)]
    for i, (ox, oy) in enumerate(bulbs):
        br = h * (0.044 if (i + tick) % 2 == 0 else 0.032)
        col = palette[(i + tick) % len(palette)]
        px, py = cx + ox * h, bottom_y - oy * h
        draw.ellipse([px - br, py - br, px + br, py + br], fill=col)


def _draw_gif_gift(draw, cx, bottom_y, size):
    hs = size / 2
    y0 = bottom_y - size * 0.84
    draw.rounded_rectangle([cx - hs, y0, cx + hs, bottom_y], radius=4, fill=(215, 32, 39, 255), outline=(255, 255, 255, 230), width=2)
    draw.rectangle([cx - size * 0.11, y0, cx + size * 0.11, bottom_y], fill=(253, 224, 71, 255))
    draw.rectangle([cx - hs, y0 + size * 0.34, cx + hs, y0 + size * 0.52], fill=(253, 224, 71, 255))
    draw.ellipse([cx - size * 0.34, y0 - size * 0.22, cx, y0 + 2], outline=(253, 224, 71, 255), width=3)
    draw.ellipse([cx, y0 - size * 0.22, cx + size * 0.34, y0 + 2], outline=(253, 224, 71, 255), width=3)


GIF_FRAME_CACHE = None
GIF_FRAME_LOCK = threading.Lock()


def _get_gif_landscape_frame():
    """Load and cache the dedicated wide landscape 1-photo Christmas frame for the animated GIF."""
    global GIF_FRAME_CACHE
    with GIF_FRAME_LOCK:
        if GIF_FRAME_CACHE is not None:
            return GIF_FRAME_CACHE
        gif_frame_path = os.path.join(FRAME_DIR, '_gif', 'christmas_gif_landscape.png')
        if not os.path.isfile(gif_frame_path):
            return None
        raw = Image.open(gif_frame_path).convert('RGBA')
        # Crisp 780x520 wide landscape (3:2 ratio) for sharp & fast-loading animated GIF
        frame_rgba = raw.resize((780, 520), LANCZOS)
        alpha = np.asarray(frame_rgba, dtype=np.uint8)[:, :, 3]
        ys, xs = np.nonzero(alpha < 128)
        if ys.size == 0:
            return None
        slot = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        GIF_FRAME_CACHE = (frame_rgba, slot)
        return GIF_FRAME_CACHE


def _add_christmas_gif_overlay(image, frame_idx=0, total_frames=9):
    """Compose photo into the wide landscape 1-photo Christmas frame + animated falling snow, stars & fairy lights!"""
    gif_tpl = _get_gif_landscape_frame()
    if gif_tpl is not None:
        frame_rgba, (left, top, right, bottom) = gif_tpl
        W, H = frame_rgba.size
        base = Image.new('RGBA', (W, H), (255, 255, 255, 255))
        fitted = _cover_image(image, (right - left, bottom - top)).convert('RGBA')
        base.paste(fitted, (left, top))
        base = Image.alpha_composite(base, frame_rgba)
    else:
        base = _cover_image(image, (780, 520)).convert('RGBA')
        W, H = base.size

    # 1. Animated continuous falling snowflakes across the wide landscape frame
    snow_layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(snow_layer)
    rng = random.Random(2026)
    progress = frame_idx / max(1, total_frames)
    for i in range(46):
        x0 = rng.uniform(0, W)
        y0 = rng.uniform(0, H)
        r = rng.uniform(2.0, 4.8)
        speed = rng.choice([1, 2])
        sway = math.sin(progress * math.pi * 2 + i * 0.7) * 14
        x = (x0 + sway) % W
        y = (y0 + progress * H * speed * 0.55) % H
        alpha = rng.randint(165, 245)
        if i % 5 == 0:
            for k in range(6):
                ang = math.radians(k * 60 + frame_idx * 15)
                sdraw.line([(x, y), (x + math.cos(ang) * (r * 1.9), y + math.sin(ang) * (r * 1.9))],
                           fill=(255, 255, 255, alpha), width=1)
        else:
            sdraw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, alpha))
    base = Image.alpha_composite(base, snow_layer)

    # 2. Animated twinkling golden stars & sparkles along frame edges & corners
    glow_layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)
    deco_layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ddraw = ImageDraw.Draw(deco_layer)

    star_spots = [
        (46, 98, 12, 5), (W - 46, 98, 13, 5), (122, 62, 10, 4), (W - 122, 62, 10, 4),
        (42, 232, 11, 4), (W - 42, 232, 11, 4), (48, 354, 12, 5), (W - 48, 354, 12, 5),
        (146, 466, 9, 4), (W - 146, 466, 9, 4),
    ]
    for idx, (sx, sy, sr, pts) in enumerate(star_spots):
        phase = (frame_idx + idx) % 3
        scale = 1.25 if phase == 0 else (0.95 if phase == 1 else 0.70)
        alpha = 255 if phase == 0 else (210 if phase == 1 else 145)
        cur_r = sr * scale
        rot = (frame_idx * 18 + idx * 25) % 360
        gdraw.ellipse([sx - cur_r * 1.6, sy - cur_r * 1.6, sx + cur_r * 1.6, sy + cur_r * 1.6],
                      fill=(254, 240, 138, int(alpha * 0.42)))
        col = (254, 249, 195, alpha) if idx % 2 == 0 else (250, 204, 21, alpha)
        _draw_gif_star(ddraw, sx, sy, cur_r, col, points=pts, rotation_deg=rot)

    # 3. Animated twinkling fairy string lights along the top edge of the wide landscape frame
    wire_pts = [(x, int(18 + 9 * math.sin(x / W * math.pi * 2.5))) for x in range(80, W - 70, 16)]
    ddraw.line(wire_pts, fill=(20, 83, 45, 245), width=3, joint='curve')
    bulb_palette = [(239, 68, 68), (250, 204, 21), (34, 197, 94), (255, 255, 255)]
    for i, bx in enumerate(range(108, W - 96, 72)):
        by = int(18 + 9 * math.sin(bx / W * math.pi * 2.5))
        bcol = bulb_palette[i % len(bulb_palette)]
        is_bright = (i + frame_idx) % 2 == 0
        glow_r = 20 if is_bright else 11
        glow_a = 150 if is_bright else 65
        gdraw.ellipse([bx - glow_r, by + 2 - glow_r // 2, bx + glow_r, by + 12 + glow_r], fill=(*bcol, glow_a))
        ddraw.rectangle([bx - 3, by - 1, bx + 3, by + 5], fill=(20, 83, 45, 255))
        ddraw.ellipse([bx - 7, by + 4, bx + 7, by + 20], fill=(*bcol, 255 if is_bright else 190))

    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=6))
    base = Image.alpha_composite(base, glow_layer)
    base = Image.alpha_composite(base, deco_layer)
    return base.convert('RGB')


def _compose_frame_only(job_path, photo_paths, frame_rel_path=None):
    """Compose primary christmas-frame.jpg immediately so Phase 1 Drive upload can start in parallel!"""
    source_frame_rgba, slots, slot_masks = _get_frame_template(frame_rel_path=frame_rel_path)

    def _compose_strip(photo_list):
        if source_frame_rgba.getextrema()[3][0] < 255:
            base = Image.new('RGB', source_frame_rgba.size, (255, 255, 255))
            for photo_path, (left, top, right, bottom) in zip(photo_list, slots):
                with Image.open(photo_path) as p_im:
                    fitted = _cover_image(p_im, (right - left, bottom - top))
                base.paste(fitted, (left, top))
            return Image.alpha_composite(base.convert('RGBA'), source_frame_rgba).convert('RGB')
        out = source_frame_rgba.convert('RGB').copy()
        for photo_path, (left, top, right, bottom), mask_img in zip(photo_list, slots, slot_masks):
            with Image.open(photo_path) as p_im:
                fitted = _cover_image(p_im, (right - left, bottom - top))
            out.paste(fitted, (left, top), mask_img)
        return out

    frame_styled = _compose_strip(photo_paths)
    jpg_frame_path = os.path.join(job_path, 'christmas-frame.jpg')
    frame_styled.save(jpg_frame_path, quality=94, optimize=True)
    return frame_styled, jpg_frame_path


def _make_secondary_outputs(job_path, photo_paths, frame_styled, jpg_frame_path):
    """Render animated Christmas GIF, 1080x1920 Story, and complete ZIP bundle."""
    gif_frames = []
    ticks_per_shot = 3
    total_frames = len(photo_paths) * ticks_per_shot
    frame_counter = 0
    for st_p in photo_paths:
        with Image.open(st_p) as im:
            rgb = im.convert('RGB')
        for _ in range(ticks_per_shot):
            decorated = _add_christmas_gif_overlay(rgb, frame_idx=frame_counter, total_frames=total_frames)
            gif_frames.append(decorated.convert('P', palette=Image.ADAPTIVE, colors=256))
            frame_counter += 1

    gif_path = os.path.join(job_path, 'christmas-loop.gif')
    gif_frames[0].save(
        gif_path,
        save_all=True,
        append_images=gif_frames[1:],
        duration=290,
        loop=0,
        optimize=True,
    )

    story_img = _make_story_1080x1920(frame_styled)
    story_path = os.path.join(job_path, 'christmas-story.jpg')
    story_img.save(story_path, quality=94, optimize=True)

    zip_path = os.path.join(job_path, 'christmas-semua-foto.zip')
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zipf:
        zipf.write(jpg_frame_path, arcname='christmas-frame.jpg')
        zipf.write(story_path, arcname='christmas-story-1080x1920.jpg')
        zipf.write(gif_path, arcname='christmas-loop.gif')
        for idx, orig_p in enumerate(photo_paths):
            ext = os.path.splitext(orig_p)[1] or '.jpg'
            zipf.write(orig_p, arcname=f'foto_natal_{idx + 1:02d}{ext}')

    return gif_path, story_path, zip_path


def _ensure_render_workers_locked():
    global RENDER_WORKERS_STARTED
    if RENDER_WORKERS_STARTED:
        return
    RENDER_WORKERS_STARTED = True
    for idx in range(RENDER_MAX_WORKERS):
        t = threading.Thread(
            target=_render_worker_loop,
            name=f'render-worker-{idx + 1}',
            daemon=True,
        )
        t.start()
        RENDER_WORKERS.append(t)


def _render_worker_loop():
    while True:
        item = RENDER_QUEUE.get()
        job_id, image_paths, frame_rel_path, guest_name, guest_email, client_mode = item
        with RENDER_QUEUE_LOCK:
            try:
                RENDER_QUEUED_IDS.remove(job_id)
            except ValueError:
                pass
            RENDER_STATS['active'] += 1
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id]['status'] = 'processing'
                JOBS[job_id]['started_at'] = time.time()
                JOBS[job_id]['progress'] = 8
                JOBS[job_id]['phase'] = 'Menyiapkan 3 foto Natal...'
        try:
            run_job(
                job_id,
                image_paths,
                frame_rel_path=frame_rel_path,
                guest_name=guest_name,
                guest_email=guest_email,
                client_mode=client_mode,
            )
            with JOBS_LOCK:
                failed = JOBS.get(job_id, {}).get('status') == 'error'
            with RENDER_QUEUE_LOCK:
                if failed:
                    RENDER_STATS['failed'] += 1
                else:
                    RENDER_STATS['completed'] += 1
        except Exception as exc:
            with JOBS_LOCK:
                if job_id in JOBS:
                    JOBS[job_id].update(status='error', error=str(exc))
            with RENDER_QUEUE_LOCK:
                RENDER_STATS['failed'] += 1
        finally:
            with RENDER_QUEUE_LOCK:
                RENDER_STATS['active'] = max(0, RENDER_STATS['active'] - 1)
            RENDER_QUEUE.task_done()


def _enqueue_render_job(job_id, image_paths, frame_rel_path=None, guest_name='', guest_email='', client_mode='desktop'):
    with RENDER_QUEUE_LOCK:
        _ensure_render_workers_locked()
        RENDER_QUEUED_IDS.append(job_id)
        queue_position = len(RENDER_QUEUED_IDS)
    RENDER_QUEUE.put((job_id, image_paths, frame_rel_path, guest_name, guest_email, client_mode))
    return queue_position


def _get_render_queue_position(job_id):
    with RENDER_QUEUE_LOCK:
        try:
            return RENDER_QUEUED_IDS.index(job_id) + 1
        except ValueError:
            return 0


def _get_render_queue_stats():
    with RENDER_QUEUE_LOCK:
        return {
            'queued': len(RENDER_QUEUED_IDS),
            'active': RENDER_STATS['active'],
            'completed': RENDER_STATS['completed'],
            'failed': RENDER_STATS['failed'],
            'max_workers': RENDER_MAX_WORKERS,
        }


def _background_drive_phase2(job_id, folder_id, job_path, drive_url='', guest_name='Sobat Natal', guest_email=''):
    """Upload remaining GIF, Story, and ZIP into the already-open Drive folder while user scans QR, and email if logged in!"""
    def _on_prog(done, total, msg):
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id]['drive_upload_done'] = done
                JOBS[job_id]['drive_upload_total'] = total
                JOBS[job_id]['drive_upload_note'] = msg

    res = gdrive_uploader.upload_remaining_files_to_folder(folder_id, job_path, on_progress=_on_prog)

    # Auto-send email to logged-in mobile Google account once Drive link is ready
    clean_email = (guest_email or '').strip()
    if clean_email and '@' in clean_email and drive_url:
        try:
            mail_res = gdrive_uploader.send_drive_link_email(
                recipient_email=clean_email,
                guest_name=guest_name or 'Sobat Natal',
                drive_url=drive_url,
                job_id=job_id,
                job_path=None,
            )
            sent_ok = bool(mail_res.get('success'))
            if not sent_ok:
                # Fallback: share folder via Google Drive notification email directly using rate-limited OAuth helper
                sent_ok = gdrive_uploader.share_folder_with_email(
                    folder_id=folder_id,
                    recipient_email=clean_email,
                    guest_name=guest_name or 'Sobat Natal',
                    drive_url=drive_url,
                )
            if sent_ok:
                with JOBS_LOCK:
                    if job_id in JOBS:
                        JOBS[job_id]['email_sent'] = True
                        JOBS[job_id]['email_sent_to'] = clean_email
        except Exception as mail_exc:
            print(f'[Auto Email] Notice untuk {clean_email}: {mail_exc}')

    with JOBS_LOCK:
        if job_id in JOBS:
            if res.get('success'):
                JOBS[job_id]['drive_upload_state'] = 'complete'
                if clean_email and JOBS[job_id].get('email_sent'):
                    JOBS[job_id]['drive_upload_note'] = f'Semua file lengkap di Drive & terkirim ke {clean_email}!'
                else:
                    JOBS[job_id]['drive_upload_note'] = 'Semua file (Photostrip, GIF, Story & ZIP) sudah lengkap di Google Drive!'
            else:
                JOBS[job_id]['drive_upload_state'] = 'partial'
                JOBS[job_id]['drive_upload_note'] = 'Photostrip tersimpan di Drive.'
    return res


def _background_drive_full(job_id, job_path, session_label, guest_email=''):
    """FIFO-queued background Drive full upload (used for mobile instant-result mode & GAS/OAuth fallback)."""
    res = gdrive_uploader.upload_job_to_drive(job_id, job_path, session_label, guest_email=guest_email)
    clean_email = (guest_email or '').strip()
    email_sent = bool(res.get('email_sent', False))
    email_sent_to = res.get('email_sent_to')
    if res.get('success') and clean_email and '@' in clean_email and not email_sent and res.get('drive_url'):
        try:
            mail_res = gdrive_uploader.send_drive_link_email(
                recipient_email=clean_email,
                guest_name=session_label or 'Sobat Natal',
                drive_url=res['drive_url'],
                job_id=job_id,
                job_path=None,
            )
            if mail_res.get('success'):
                email_sent = True
                email_sent_to = clean_email
        except Exception as mail_exc:
            print(f'[Auto Email] Notice untuk {clean_email}: {mail_exc}')

    with JOBS_LOCK:
        if job_id not in JOBS:
            return res
        if res.get('success'):
            JOBS[job_id]['drive_url'] = res['drive_url']
            JOBS[job_id]['qr_base64'] = res['qr_base64']
            JOBS[job_id]['email_sent'] = email_sent
            JOBS[job_id]['email_sent_to'] = email_sent_to
            JOBS[job_id]['drive_upload_state'] = 'complete'
            if email_sent and email_sent_to:
                JOBS[job_id]['drive_upload_note'] = f'Tersimpan di Drive & terkirim ke {email_sent_to}!'
            else:
                JOBS[job_id]['drive_upload_note'] = 'Semua file sudah tersimpan di Google Drive!'
            JOBS[job_id].pop('drive_error', None)
        else:
            JOBS[job_id]['drive_upload_state'] = 'error'
            JOBS[job_id]['drive_error'] = res.get('message') or res.get('error')
    return res


def _update_progress(job_id, phase, pct):
    with JOBS_LOCK:
        if job_id in JOBS and JOBS[job_id].get('status') == 'processing':
            JOBS[job_id].update(progress=int(min(99, max(0, pct))), phase=phase)


def run_job(job_id, image_paths, frame_rel_path=None, guest_name='', guest_email='', client_mode='desktop'):
    from concurrent.futures import ThreadPoolExecutor

    _load_runtime_config()
    job_path = os.path.join(JOB_DIR, job_id)
    processed_dir = os.path.join(job_path, 'processed')
    os.makedirs(processed_dir, exist_ok=True)
    mode = 'mobile' if (client_mode or '').strip().lower() == 'mobile' else 'desktop'
    is_vercel = bool(os.environ.get('VERCEL'))

    with JOBS_LOCK:
        if job_id in JOBS and JOBS[job_id].get('status') == 'queued':
            JOBS[job_id]['status'] = 'processing'

    try:
        clean_paths = []
        for idx, image_path in enumerate(image_paths):
            _update_progress(job_id, f'Menyiapkan foto {idx + 1} dari 3...', 14 + idx * 12)
            out_path = os.path.join(processed_dir, f'christmas_{idx + 1:02d}.jpg')
            with Image.open(image_path) as raw:
                rgb = ImageOps.exif_transpose(raw).convert('RGB')
                rgb.save(out_path, format='JPEG', quality=95, optimize=True)
            clean_paths.append(out_path)

        _update_progress(job_id, 'Menyusun Photostrip Natal & GIF...', 52)
        frame_styled, jpg_frame_path = _compose_frame_only(job_path, clean_paths, frame_rel_path=frame_rel_path)

        stamp = time.strftime('%Y-%m-%d %H-%M')
        clean_name = (guest_name or '').strip()
        session_label = clean_name if clean_name else f'Natal {stamp}'
        drive_cfg = gdrive_uploader.get_drive_status()

        done_payload = {
            'status': 'done',
            'client_mode': mode,
            'gif': 'christmas-loop.gif',
            'frame': 'christmas-frame.jpg',
            'story': 'christmas-story.jpg',
            'zip': 'christmas-semua-foto.zip',
            'guest_name': session_label,
            'guest_email': (guest_email or '').strip(),
            'progress': 100,
            'phase': 'Selesai! Selamat Natal!',
            'drive_upload_state': 'idle',
            'drive_upload_note': '',
        }

        # Mobile instant-result mode (local/non-Vercel): render all local files & mark done immediately,
        # then enqueue full Drive upload + auto-email into FIFO DriveUploadQueue!
        if mode == 'mobile' and not is_vercel:
            _update_progress(job_id, 'Menyusun GIF Natal & Story...', 76)
            _make_secondary_outputs(job_path, clean_paths, frame_styled, jpg_frame_path)
            if drive_cfg.get('configured'):
                done_payload['drive_upload_state'] = 'uploading_background'
                done_payload['drive_upload_note'] = 'Menyimpan ke Google Drive dalam antrean...'
                with JOBS_LOCK:
                    JOBS[job_id].update(done_payload)
                gdrive_uploader.enqueue_drive_task(
                    f'mobile-full:{job_id[:8]}',
                    _background_drive_full,
                    job_id,
                    job_path,
                    session_label,
                    guest_email,
                )
                return
            with JOBS_LOCK:
                JOBS[job_id].update(done_payload)
            return

        # Desktop 2-phase Instant QR flow (local/non-Vercel) or Vercel synchronous flow
        phase1_res = None
        if drive_cfg.get('configured') and not is_vercel:
            with ThreadPoolExecutor(max_workers=2) as pool:
                phase1_fut = pool.submit(
                    gdrive_uploader.create_session_folder_and_upload_primary,
                    job_id, job_path, session_label,
                )
                sec_fut = pool.submit(
                    _make_secondary_outputs, job_path, clean_paths, frame_styled, jpg_frame_path,
                )
                _update_progress(job_id, 'Menyusun GIF Natal & QR Google Drive...', 76)
                sec_fut.result()
                phase1_res = phase1_fut.result()
        else:
            _update_progress(job_id, 'Menyusun GIF Natal & Story...', 76)
            _make_secondary_outputs(job_path, clean_paths, frame_styled, jpg_frame_path)

        if phase1_res and phase1_res.get('success'):
            done_payload['drive_url'] = phase1_res['drive_url']
            done_payload['qr_base64'] = phase1_res['qr_base64']
            done_payload['drive_upload_state'] = 'uploading_background'
            done_payload['drive_upload_note'] = 'QR sudah bisa di-scan! Mengunggah GIF & Story di latar belakang...'
            with JOBS_LOCK:
                JOBS[job_id].update(done_payload)
            gdrive_uploader.enqueue_drive_task(
                f'desktop-phase2:{job_id[:8]}',
                _background_drive_phase2,
                job_id,
                phase1_res['folder_id'],
                job_path,
                phase1_res['drive_url'],
                session_label,
                guest_email,
            )
            return

        if drive_cfg.get('configured'):
            if is_vercel:
                drive_res = gdrive_uploader.upload_job_to_drive(job_id, job_path, session_label, guest_email=guest_email)
                if drive_res.get('success'):
                    done_payload['drive_url'] = drive_res['drive_url']
                    done_payload['qr_base64'] = drive_res['qr_base64']
                    done_payload['email_sent'] = drive_res.get('email_sent', False)
                    done_payload['email_sent_to'] = drive_res.get('email_sent_to')
                    done_payload['drive_upload_state'] = 'complete'
                else:
                    done_payload['drive_error'] = drive_res.get('message') or drive_res.get('error')
                    done_payload['drive_upload_state'] = 'error'
                with JOBS_LOCK:
                    JOBS[job_id].update(done_payload)
                return

            done_payload['drive_upload_state'] = 'uploading_background'
            done_payload['drive_upload_note'] = 'Mengunggah ke Google Drive dalam antrean...'
            with JOBS_LOCK:
                JOBS[job_id].update(done_payload)
            gdrive_uploader.enqueue_drive_task(
                f'desktop-full:{job_id[:8]}',
                _background_drive_full,
                job_id,
                job_path,
                session_label,
                guest_email,
            )
            return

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
    auth_sb_url = (os.environ.get('SUPABASE_AUTH_URL') or os.environ.get('SUPABASE_URL') or '').strip()
    auth_sb_key = (os.environ.get('SUPABASE_AUTH_ANON_KEY') or os.environ.get('SUPABASE_ANON_KEY') or '').strip()
    return render_template(
        'photobooth.html',
        styles=STYLES,
        frames=_list_frames(),
        drive_status=gdrive_uploader.get_drive_status(),
        ai_status=_get_pixora_ai_status(),
        supabase_url=auth_sb_url,
        supabase_anon_key=auth_sb_key,
    )


@app.get('/share/<job_id>')
def share_page(job_id):
    job_path = os.path.join(JOB_DIR, job_id)
    if not os.path.isdir(job_path):
        return 'Sesi foto tidak ditemukan atau sudah berakhir.', 404
    with JOBS_LOCK:
        job = dict(JOBS.get(job_id) or {})
    return render_template(
        'share.html',
        job_id=job_id,
        guest_name=job.get('guest_name', 'Sobat Natal'),
        style_name=job.get('style', 'Classic Noel'),
        has_mp4=os.path.isfile(os.path.join(job_path, 'christmas-video.mp4')),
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
    _load_runtime_config()
    return jsonify(
        ok=True,
        app='ChristmasPhotobooth',
        frames_count=len(_list_frames()),
        styles_count=len(STYLES),
        drive=gdrive_uploader.get_drive_status(),
        pixora_ai=_get_pixora_ai_status(),
    )


@app.get('/api/queue-status')
def queue_status():
    return jsonify(
        render_queue=_get_render_queue_stats(),
        drive_queue=gdrive_uploader.get_drive_queue_stats(),
    )


@app.post('/api/captures')
@app.post('/api/generate')
def create_capture():
    """Accept 3 direct shots from Christmas Photobooth (pure original photos + selected Christmas frame + optional mobile Google email)."""
    _load_runtime_config()
    images = request.files.getlist('photos')
    frame_rel_path = (request.form.get('frame') or '').strip() or None
    guest_name = ' '.join(request.form.get('guest_name', '').split())[:32]
    guest_email = request.form.get('guest_email', '').strip()[:96]
    raw_mode = (request.form.get('client_mode') or 'desktop').strip().lower()
    client_mode = 'mobile' if raw_mode == 'mobile' else 'desktop'

    if len(images) != 3 or any(not image.filename for image in images):
        return jsonify(error='Sesi membutuhkan tepat 3 foto untuk photostrip Natal.'), 400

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

    enqueued_at = time.time()
    if os.environ.get('VERCEL'):
        with JOBS_LOCK:
            JOBS[job_id] = {
                'status': 'processing',
                'client_mode': client_mode,
                'enqueued_at': enqueued_at,
                'guest_name': guest_name,
                'guest_email': guest_email,
                'progress': 8,
                'phase': 'Menyiapkan 3 foto Natal...',
            }
        run_job(
            job_id,
            image_paths,
            frame_rel_path=frame_rel_path,
            guest_name=guest_name,
            guest_email=guest_email,
            client_mode=client_mode,
        )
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
            gif_url=gif_b64,
            frame_url=frame_b64,
            story_url=story_b64,
            drive_url=job.get('drive_url'),
            qr_base64=job.get('qr_base64'),
            email_sent=job.get('email_sent', False),
            email_sent_to=job.get('email_sent_to'),
            drive_error=job.get('drive_error'),
        ), 200

    with JOBS_LOCK:
        JOBS[job_id] = {
            'status': 'queued',
            'client_mode': client_mode,
            'enqueued_at': enqueued_at,
            'guest_name': guest_name,
            'guest_email': guest_email,
            'progress': 4,
            'phase': 'Menunggu antrean pemrosesan foto...',
        }

    queue_pos = _enqueue_render_job(
        job_id,
        image_paths,
        frame_rel_path=frame_rel_path,
        guest_name=guest_name,
        guest_email=guest_email,
        client_mode=client_mode,
    )
    return jsonify(job_id=job_id, status='queued', client_mode=client_mode, queue_position=queue_pos), 202


@app.get('/api/jobs/<job_id>')
def job_status(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return jsonify(error='Sesi photobooth tidak ditemukan.'), 404
        response = dict(job)
    if response.get('status') == 'queued':
        pos = _get_render_queue_position(job_id)
        response['queue_position'] = pos if pos > 0 else 1
    else:
        response['queue_position'] = 0
    response['drive_queue'] = gdrive_uploader.get_drive_queue_stats()
    if response.get('status') == 'done':
        response['gif_url'] = f'/results/{job_id}/{response["gif"]}'
        response['frame_url'] = f'/results/{job_id}/{response["frame"]}'
        response['story_url'] = f'/results/{job_id}/{response["story"]}'
        response['zip_url'] = f'/results/{job_id}/{response["zip"]}'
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
        guest_name = job.get('guest_name', 'Sobat Natal')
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
# Admin Config Endpoints (PIN default: 1225)
# -----------------------------------------------------------------------------

def _is_admin_authorized():
    expected_pin = os.environ.get('ADMIN_PIN', '1225').strip()
    if not expected_pin:
        return True
    provided = (request.headers.get('x-admin-pin') or '').strip()
    return provided == expected_pin


@app.get('/api/admin/config')
def admin_get_config():
    _load_runtime_config(force=True)
    if not _is_admin_authorized():
        return jsonify(ok=False, error='PIN Admin salah.'), 403
    return jsonify(
        ok=True,
        drive_status=gdrive_uploader.get_drive_status(),
        ai_status=_get_pixora_ai_status(),
        config={
            'GAS_WEBHOOK_URL': os.environ.get('GAS_WEBHOOK_URL', ''),
            'GDRIVE_FOLDER_ID': gdrive_uploader.get_parent_folder_id(),
            'BIFROST_API_URL': os.environ.get('BIFROST_API_URL', ''),
            'IMAGE_API_URL': os.environ.get('IMAGE_API_URL', ''),
            'DEFAULT_AI_MODEL': os.environ.get('DEFAULT_AI_MODEL', 'qwen_bifrost'),
            'SMTP_USER': os.environ.get('SMTP_USER', ''),
        },
    )


@app.post('/api/admin/config')
def admin_save_config():
    _load_runtime_config()
    if not _is_admin_authorized():
        return jsonify(ok=False, error='PIN Admin salah.'), 403
    body = request.get_json(silent=True) or {}
    updates = {}
    for key in _PIXORA_CONFIG_KEYS:
        if key in body:
            val = str(body[key] or '').strip()
            if key in ('SMTP_PASSWORD', 'ADMIN_PIN', 'IMAGE_API_KEY') and not val:
                continue
            updates[key] = val
    _save_runtime_config(updates)
    return jsonify(
        ok=True,
        drive_status=gdrive_uploader.get_drive_status(),
        ai_status=_get_pixora_ai_status(),
    )


# Sync Pixora bootstrap in background at startup so local startup is instant even if offline
if not os.environ.get('VERCEL'):
    threading.Thread(target=lambda: _load_runtime_config(force=True), daemon=True).start()


if __name__ == '__main__':
    os.makedirs(JOB_DIR, exist_ok=True)
    port = int(os.environ.get('PORT', '5000'))
    try:
        from waitress import serve
        print(f'[*] Christmas Photobooth (Waitress WSGI, 16 threads) berjalan di http://127.0.0.1:{port}')
        serve(app, host='0.0.0.0', port=port, threads=16)
    except ImportError:
        print(f'[*] Christmas Photobooth (Pixora API Connected) berjalan di http://127.0.0.1:{port}')
        app.run(host='0.0.0.0', port=port, debug=False, threaded=True)
