"""Generate 5 high-resolution 2x-supersampled Christmas Photobooth frames inspired by user references + style thumbnails."""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAME_DIR = os.path.join(ROOT, 'frame', 'Natal')
GIF_FRAME_PATH = os.path.join(ROOT, 'frame', '_gif', 'christmas_gif_landscape.png')
STYLE_DIR = os.path.join(ROOT, 'data', 'style-images')
LANCZOS = getattr(Image, 'Resampling', Image).LANCZOS


def _load_font(size, style='sans_bold'):
    win_fonts = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
    font_map = {
        'script': ['Gabriola.ttf', 'segoescb.ttf', 'segoeprb.ttf', 'Inkfree.ttf'],
        'hand': ['segoescb.ttf', 'segoeprb.ttf', 'Inkfree.ttf', 'Gabriola.ttf'],
        'serif_bold': ['georgiab.ttf', 'cambriab.ttf', 'timesbd.ttf'],
        'serif': ['georgia.ttf', 'cambria.ttc', 'times.ttf'],
        'sans_bold': ['segoeuib.ttf', 'arialbd.ttf'],
        'sans': ['segoeui.ttf', 'arial.ttf'],
        'sans_light': ['segoeuil.ttf', 'segoeui.ttf', 'arial.ttf'],
    }
    candidates = [os.path.join(win_fonts, name) for name in font_map.get(style, ['arialbd.ttf'])]
    candidates += [
        '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _draw_centered_text(draw, text, cx, cy, font, fill, shadow_fill=None, shadow_offset=(3, 4)):
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = cx - tw / 2 - bbox[0]
    y = cy - th / 2 - bbox[1]
    if shadow_fill:
        draw.text((x + shadow_offset[0], y + shadow_offset[1]), text, font=font, fill=shadow_fill)
    draw.text((x, y), text, font=font, fill=fill)


def _draw_star(draw, cx, cy, outer_r, inner_r, fill=None, outline=None, width=2):
    pts = []
    for i in range(10):
        ang = math.radians(i * 36 - 90)
        rad = outer_r if i % 2 == 0 else inner_r
        pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
    draw.polygon(pts, fill=fill, outline=outline)
    if outline and width > 1:
        draw.line(pts + [pts[0]], fill=outline, width=width, joint='curve')


def _draw_sparkle_4pt(draw, cx, cy, r, fill):
    """Crisp 4-point editorial diamond sparkle (Reference 4 style)."""
    ir = r * 0.28
    pts = [
        (cx, cy - r), (cx + ir, cy - ir),
        (cx + r, cy), (cx + ir, cy + ir),
        (cx, cy + r), (cx - ir, cy + ir),
        (cx - r, cy), (cx - ir, cy - ir),
    ]
    draw.polygon(pts, fill=fill)


def _draw_snowflake(draw, cx, cy, r, color, width=3):
    for i in range(6):
        ang = math.radians(i * 60)
        x2 = cx + math.cos(ang) * r
        y2 = cy + math.sin(ang) * r
        draw.line([(cx, cy), (x2, y2)], fill=color, width=width)
        bx = cx + math.cos(ang) * (r * 0.58)
        by = cy + math.sin(ang) * (r * 0.58)
        for delta in (-40, 40):
            bang = math.radians(i * 60 + delta)
            draw.line(
                [(bx, by), (bx + math.cos(bang) * (r * 0.34), by + math.sin(bang) * (r * 0.34))],
                fill=color,
                width=max(2, width - 1),
            )
    draw.ellipse([cx - r * 0.14, cy - r * 0.14, cx + r * 0.14, cy + r * 0.14], fill=color)


# -----------------------------------------------------------------------------
# Reference 1 Helpers: Charming Red-Ink Hand-Drawn Line-Art Doodles
# -----------------------------------------------------------------------------

def _doodle_holly(draw, cx, cy, s=1.0, col=(204, 32, 39, 255), w=4):
    for angle in (-38, 34, 150):
        rad = math.radians(angle)
        pts = []
        for dx, dy in [(0, 0), (14, -14), (28, -9), (42, -16), (56, 0), (42, 16), (28, 9), (14, 14)]:
            rx = dx * math.cos(rad) - dy * math.sin(rad)
            ry = dx * math.sin(rad) + dy * math.cos(rad)
            pts.append((cx + rx * s, cy + ry * s))
        draw.line(pts + [pts[0]], fill=col, width=w, joint='curve')
        # center vein
        vx = 44 * math.cos(rad) * s
        vy = 44 * math.sin(rad) * s
        draw.line([(cx, cy), (cx + vx, cy + vy)], fill=col, width=max(2, w - 1))
    for bx, by in [(0, 0), (-10, 8), (9, 9)]:
        r = 7 * s
        draw.ellipse([cx + bx * s - r, cy + by * s - r, cx + bx * s + r, cy + by * s + r],
                     fill=(255, 255, 255, 255), outline=col, width=w)


def _doodle_bauble(draw, cx, top_y, r, col=(204, 32, 39, 255), w=4):
    draw.line([(cx, 0), (cx, top_y)], fill=col, width=w)
    draw.rectangle([cx - r * 0.26, top_y, cx + r * 0.26, top_y + r * 0.24], outline=col, width=w)
    cy = top_y + r * 0.24 + r
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 255), outline=col, width=w)
    # Decorative zigzag & stripes inside bauble
    draw.arc([cx - r * 0.96, cy - r * 0.55, cx + r * 0.96, cy + r * 0.15], 15, 165, fill=col, width=w)
    draw.arc([cx - r * 0.96, cy - r * 0.15, cx + r * 0.96, cy + r * 0.55], 15, 165, fill=col, width=w)
    for ox in (-r * 0.45, 0, r * 0.45):
        draw.ellipse([cx + ox - 4, cy - 4, cx + ox + 4, cy + 4], fill=col)


def _doodle_candy_cane(draw, cx, cy, s=1.0, col=(204, 32, 39, 255), w=4):
    # Hooked cane outline
    r_out = 26 * s
    r_in = 12 * s
    draw.arc([cx - r_out, cy - r_out, cx + r_out, cy + r_out], 180, 360, fill=col, width=w)
    draw.arc([cx - r_in, cy - r_in, cx + r_in, cy + r_in], 180, 360, fill=col, width=w)
    draw.line([(cx - r_out, cy), (cx - r_in, cy)], fill=col, width=w)
    draw.line([(cx + r_in, cy), (cx + r_in, cy + 72 * s)], fill=col, width=w)
    draw.line([(cx + r_out, cy), (cx + r_out, cy + 72 * s)], fill=col, width=w)
    draw.arc([cx + r_in, cy + 65 * s, cx + r_out, cy + 79 * s], 0, 180, fill=col, width=w)
    # Diagonal stripes
    for dy in (10, 26, 42, 58):
        draw.line([(cx + r_in + 1, cy + dy * s), (cx + r_out - 1, cy + (dy + 8) * s)], fill=col, width=w)


def _doodle_gift(draw, cx, cy, size, col=(204, 32, 39, 255), w=4):
    hs = size / 2
    draw.rectangle([cx - hs, cy - hs * 0.7, cx + hs, cy + hs * 0.8], fill=(255, 255, 255, 255), outline=col, width=w)
    draw.rectangle([cx - hs * 1.08, cy - hs * 0.95, cx + hs * 1.08, cy - hs * 0.55], fill=(255, 255, 255, 255), outline=col, width=w)
    draw.line([(cx, cy - hs * 0.95), (cx, cy + hs * 0.8)], fill=col, width=w + 1)
    draw.line([(cx - hs, cy + hs * 0.05), (cx + hs, cy + hs * 0.05)], fill=col, width=w)
    # Bow loops
    draw.ellipse([cx - hs * 0.58, cy - hs * 1.4, cx, cy - hs * 0.9], outline=col, width=w)
    draw.ellipse([cx, cy - hs * 1.4, cx + hs * 0.58, cy - hs * 0.9], outline=col, width=w)


def _doodle_ribbon_tree(draw, cx, bottom_y, h, col=(204, 32, 39, 255), w=4):
    """Charming red-ink ribbon-bow Christmas tree (Reference 1 bottom-left!)."""
    top_y = bottom_y - h
    # Tree triangle outline with scalloped garlands
    tiers = [(0.0, 0.36, 0.44), (0.30, 0.66, 0.33), (0.58, 0.90, 0.21)]
    for yb, yt, hw in tiers:
        y1 = bottom_y - h * yb
        y2 = bottom_y - h * yt
        half = h * hw
        draw.polygon([(cx, y2), (cx - half, y1), (cx + half, y1)], fill=(255, 255, 255, 255))
        draw.line([(cx, y2), (cx - half, y1), (cx + half, y1), (cx, y2)], fill=col, width=w, joint='curve')
        # Little ribbon bow on each tier
        by = (y1 + y2) / 2 + h * 0.04
        for bx in (cx - half * 0.35, cx + half * 0.32):
            draw.ellipse([bx - 12, by - 7, bx, by + 7], outline=col, width=max(2, w - 1))
            draw.ellipse([bx, by - 7, bx + 12, by + 7], outline=col, width=max(2, w - 1))
    # Big bow on top
    ty = bottom_y - h * 0.92
    draw.ellipse([cx - 34, ty - 18, cx, ty + 14], fill=(255, 255, 255, 255), outline=col, width=w)
    draw.ellipse([cx, ty - 18, cx + 34, ty + 14], fill=(255, 255, 255, 255), outline=col, width=w)
    draw.line([(cx - 6, ty + 10), (cx - 24, ty + 38)], fill=col, width=w)
    draw.line([(cx + 6, ty + 10), (cx + 24, ty + 38)], fill=col, width=w)


def _doodle_reindeer(draw, cx, cy, s=1.0, col=(204, 32, 39, 255), w=4):
    """Cute prancing red-ink line-art reindeer (Reference 1 bottom-right!)."""
    # Body
    draw.ellipse([cx - 34 * s, cy - 12 * s, cx + 30 * s, cy + 20 * s], fill=(255, 255, 255, 255), outline=col, width=w)
    # Neck & head
    draw.line([(cx - 20 * s, cy - 6 * s), (cx - 32 * s, cy - 34 * s)], fill=col, width=w)
    draw.line([(cx - 8 * s, cy - 10 * s), (cx - 18 * s, cy - 30 * s)], fill=col, width=w)
    draw.ellipse([cx - 48 * s, cy - 48 * s, cx - 16 * s, cy - 26 * s], fill=(255, 255, 255, 255), outline=col, width=w)
    # Red nose
    draw.ellipse([cx - 52 * s, cy - 40 * s, cx - 42 * s, cy - 30 * s], fill=col)
    # Antlers
    draw.line([(cx - 26 * s, cy - 46 * s), (cx - 16 * s, cy - 72 * s)], fill=col, width=w)
    draw.line([(cx - 22 * s, cy - 58 * s), (cx - 32 * s, cy - 68 * s)], fill=col, width=w)
    draw.line([(cx - 19 * s, cy - 64 * s), (cx - 8 * s, cy - 70 * s)], fill=col, width=w)
    # Legs (prancing pose)
    draw.line([(cx - 22 * s, cy + 16 * s), (cx - 38 * s, cy + 44 * s)], fill=col, width=w)
    draw.line([(cx - 12 * s, cy + 18 * s), (cx - 14 * s, cy + 48 * s)], fill=col, width=w)
    draw.line([(cx + 16 * s, cy + 16 * s), (cx + 12 * s, cy + 48 * s)], fill=col, width=w)
    draw.line([(cx + 24 * s, cy + 14 * s), (cx + 40 * s, cy + 44 * s)], fill=col, width=w)
    # Tail
    draw.ellipse([cx + 26 * s, cy - 8 * s, cx + 38 * s, cy + 4 * s], fill=(255, 255, 255, 255), outline=col, width=w)


def _doodle_gingerbread(draw, cx, cy, s=1.0, col=(204, 32, 39, 255), w=4):
    # Head
    draw.ellipse([cx - 18 * s, cy - 44 * s, cx + 18 * s, cy - 10 * s], fill=(255, 255, 255, 255), outline=col, width=w)
    # Eyes & smile
    draw.ellipse([cx - 8 * s, cy - 32 * s, cx - 3 * s, cy - 27 * s], fill=col)
    draw.ellipse([cx + 3 * s, cy - 32 * s, cx + 8 * s, cy - 27 * s], fill=col)
    draw.arc([cx - 9 * s, cy - 28 * s, cx + 9 * s, cy - 16 * s], 15, 165, fill=col, width=max(2, w - 1))
    # Torso & arms/legs
    draw.rounded_rectangle([cx - 34 * s, cy - 10 * s, cx + 34 * s, cy + 8 * s], radius=int(8 * s), fill=(255, 255, 255, 255), outline=col, width=w)
    draw.rounded_rectangle([cx - 16 * s, cy - 10 * s, cx + 16 * s, cy + 28 * s], radius=int(8 * s), fill=(255, 255, 255, 255), outline=col, width=w)
    draw.rounded_rectangle([cx - 20 * s, cy + 20 * s, cx - 3 * s, cy + 48 * s], radius=int(7 * s), fill=(255, 255, 255, 255), outline=col, width=w)
    draw.rounded_rectangle([cx + 3 * s, cy + 20 * s, cx + 20 * s, cy + 48 * s], radius=int(7 * s), fill=(255, 255, 255, 255), outline=col, width=w)
    # Buttons
    for by in (2, 14):
        draw.ellipse([cx - 3.5 * s, cy + by * s - 3.5 * s, cx + 3.5 * s, cy + by * s + 3.5 * s], fill=col)


def _doodle_stocking(draw, cx, cy, s=1.0, col=(204, 32, 39, 255), w=4):
    """Cute Christmas stocking doodle."""
    draw.rounded_rectangle([cx - 20 * s, cy - 42 * s, cx + 22 * s, cy - 22 * s], radius=int(6 * s),
                           fill=(255, 255, 255, 255), outline=col, width=w)
    draw.rounded_rectangle([cx - 16 * s, cy - 24 * s, cx + 18 * s, cy + 28 * s], radius=int(12 * s),
                           fill=(255, 255, 255, 255), outline=col, width=w)
    draw.ellipse([cx - 38 * s, cy + 6 * s, cx + 16 * s, cy + 40 * s],
                 fill=(255, 255, 255, 255), outline=col, width=w)
    draw.line([(cx - 14 * s, cy - 6 * s), (cx + 16 * s, cy - 6 * s)], fill=col, width=max(2, w - 1))
    draw.line([(cx - 14 * s, cy + 6 * s), (cx + 16 * s, cy + 6 * s)], fill=col, width=max(2, w - 1))


def _doodle_santa_hat(draw, cx, cy, s=1.0, col=(204, 32, 39, 255), w=4):
    """Cute hand-drawn Santa hat doodle."""
    pts = [(cx - 34 * s, cy + 12 * s), (cx - 4 * s, cy - 36 * s), (cx + 34 * s, cy - 10 * s), (cx + 28 * s, cy + 12 * s)]
    draw.polygon(pts, fill=(255, 255, 255, 255))
    draw.line(pts + [pts[0]], fill=col, width=w, joint='curve')
    draw.rounded_rectangle([cx - 38 * s, cy + 8 * s, cx + 32 * s, cy + 26 * s], radius=int(9 * s),
                           fill=(255, 255, 255, 255), outline=col, width=w)
    draw.ellipse([cx + 26 * s, cy - 18 * s, cx + 46 * s, cy + 2 * s],
                 fill=(255, 255, 255, 255), outline=col, width=w)


def _doodle_pudding(draw, cx, cy, s=1.0, col=(204, 32, 39, 255), w=4):
    """Charming Christmas pie/pudding doodle (Ref 1 bottom center!)."""
    draw.chord([cx - 38 * s, cy - 26 * s, cx + 38 * s, cy + 32 * s], 180, 360,
               fill=(255, 255, 255, 255), outline=col, width=w)
    draw.rounded_rectangle([cx - 42 * s, cy + 2 * s, cx + 42 * s, cy + 16 * s], radius=int(7 * s),
                           fill=(255, 255, 255, 255), outline=col, width=w)
    # Drizzle waves
    for ox in (-22, -6, 10, 24):
        draw.arc([cx + (ox - 8) * s, cy - 16 * s, cx + (ox + 8) * s, cy + 2 * s], 0, 180, fill=col, width=max(2, w - 1))
    # Berry on top
    draw.ellipse([cx - 6 * s, cy - 34 * s, cx + 6 * s, cy - 22 * s], fill=col)


def _draw_mistletoe_editorial(draw, cx, cy, s=1.0, col=(242, 233, 214, 255)):
    """Chic cream mistletoe & bow illustration for Editorial Green & Red frame (Ref 4)."""
    # Ribbon bow at top
    draw.ellipse([cx - 26 * s, cy - 14 * s, cx, cy + 8 * s], outline=col, width=int(5 * s))
    draw.ellipse([cx, cy - 14 * s, cx + 26 * s, cy + 8 * s], outline=col, width=int(5 * s))
    # Stems & leaves curving down
    for ang in (-35, 0, 35):
        rad = math.radians(ang + 90)
        ex = cx + math.cos(rad) * 46 * s
        ey = cy + math.sin(rad) * 46 * s
        draw.line([(cx, cy + 4 * s), (ex, ey)], fill=col, width=int(4 * s))
        draw.ellipse([ex - 11 * s, ey - 16 * s, ex + 11 * s, ey + 16 * s], outline=col, width=int(4 * s))
    # Little mistletoe berries
    for bx, by in [(-10, 26), (0, 34), (11, 25)]:
        br = 5.5 * s
        draw.ellipse([cx + bx * s - br, cy + by * s - br, cx + bx * s + br, cy + by * s + br], fill=col)


def _draw_filled_gift(draw, cx, bottom_y, size, box_col=(220, 38, 38, 255), ribbon_col=(253, 224, 71, 255)):
    hs = size / 2
    y0 = bottom_y - size * 0.86
    draw.rounded_rectangle([cx - hs, y0, cx + hs, bottom_y], radius=10, fill=box_col, outline=(255, 255, 255, 230), width=4)
    draw.rectangle([cx - size * 0.11, y0, cx + size * 0.11, bottom_y], fill=ribbon_col)
    draw.rectangle([cx - hs, y0 + size * 0.34, cx + hs, y0 + size * 0.52], fill=ribbon_col)
    draw.ellipse([cx - size * 0.36, y0 - size * 0.24, cx, y0 + 4], outline=ribbon_col, width=7)
    draw.ellipse([cx, y0 - size * 0.24, cx + size * 0.36, y0 + 4], outline=ribbon_col, width=7)


# -----------------------------------------------------------------------------
# Reference 2 & 3 Helpers: Snowman, Decorated Pine Tree, Reindeer, String Lights
# -----------------------------------------------------------------------------

def _draw_snowman(draw, cx, bottom_y, h):
    """Adorable plump white Snowman with top hat & red scarf (Reference 2 bottom-right!)."""
    # Bottom snowball
    r1 = h * 0.28
    c1y = bottom_y - r1
    draw.ellipse([cx - r1, c1y - r1, cx + r1, c1y + r1], fill=(255, 255, 255, 255), outline=(225, 232, 240, 255), width=4)
    # Middle snowball
    r2 = h * 0.20
    c2y = c1y - r1 * 0.85 - r2 * 0.72
    draw.ellipse([cx - r2, c2y - r2, cx + r2, c2y + r2], fill=(255, 255, 255, 255), outline=(225, 232, 240, 255), width=4)
    # Twig arms
    draw.line([(cx - r2 * 0.9, c2y), (cx - r2 * 2.1, c2y - r2 * 0.7)], fill=(92, 52, 28, 255), width=6)
    draw.line([(cx - r2 * 1.7, c2y - r2 * 0.45), (cx - r2 * 1.9, c2y - r2 * 1.0)], fill=(92, 52, 28, 255), width=4)
    draw.line([(cx + r2 * 0.9, c2y), (cx + r2 * 2.0, c2y - r2 * 0.55)], fill=(92, 52, 28, 255), width=6)
    # Head
    r3 = h * 0.155
    c3y = c2y - r2 * 0.88 - r3 * 0.72
    draw.ellipse([cx - r3, c3y - r3, cx + r3, c3y + r3], fill=(255, 255, 255, 255), outline=(225, 232, 240, 255), width=4)
    # Coal buttons
    for by in (c2y - r2 * 0.1, c2y + r2 * 0.35, c1y - r1 * 0.25):
        draw.ellipse([cx - 6, by - 6, cx + 6, by + 6], fill=(35, 35, 40, 255))
    # Red scarf + hanging tail
    sy = c3y + r3 * 0.82
    draw.rounded_rectangle([cx - r3 * 1.05, sy - 10, cx + r3 * 1.05, sy + 14], radius=10, fill=(210, 28, 34, 255))
    draw.rounded_rectangle([cx - r3 * 0.82, sy + 6, cx - r3 * 0.28, sy + r2 * 1.35], radius=8, fill=(185, 22, 28, 255))
    # Face: eyes, carrot nose, smile
    draw.ellipse([cx - r3 * 0.38 - 5, c3y - r3 * 0.18 - 5, cx - r3 * 0.38 + 5, c3y - r3 * 0.18 + 5], fill=(30, 30, 35, 255))
    draw.ellipse([cx + r3 * 0.38 - 5, c3y - r3 * 0.18 - 5, cx + r3 * 0.38 + 5, c3y - r3 * 0.18 + 5], fill=(30, 30, 35, 255))
    draw.polygon([(cx, c3y), (cx + r3 * 0.75, c3y + 7), (cx, c3y + 13)], fill=(249, 115, 22, 255))
    draw.arc([cx - r3 * 0.38, c3y + 4, cx + r3 * 0.38, c3y + r3 * 0.52], 15, 165, fill=(40, 40, 45, 255), width=4)
    # Black top hat with red ribbon
    hy = c3y - r3 * 0.82
    draw.rounded_rectangle([cx - r3 * 1.35, hy - 10, cx + r3 * 1.35, hy + 10], radius=6, fill=(28, 28, 32, 255))
    draw.rounded_rectangle([cx - r3 * 0.85, hy - r3 * 1.35, cx + r3 * 0.85, hy], radius=8, fill=(28, 28, 32, 255))
    draw.rectangle([cx - r3 * 0.85, hy - 22, cx + r3 * 0.85, hy - 8], fill=(210, 28, 34, 255))


TREE_ASSET_PATH = os.path.join(ROOT, 'static', 'christmas-tree.png')
_TREE_IMG_CACHE = None


def _paste_illustrated_tree(img, cx, bottom_y, height):
    """Composite the high-craft illustrated Christmas tree onto a frame canvas."""
    global _TREE_IMG_CACHE
    if _TREE_IMG_CACHE is None and os.path.isfile(TREE_ASSET_PATH):
        _TREE_IMG_CACHE = Image.open(TREE_ASSET_PATH).convert('RGBA')
    if _TREE_IMG_CACHE is None:
        return False
    tw = int(_TREE_IMG_CACHE.width * (height / _TREE_IMG_CACHE.height))
    resized = _TREE_IMG_CACHE.resize((max(1, tw), max(1, int(height))), LANCZOS)
    x = int(cx - resized.width / 2)
    y = int(bottom_y - resized.height)
    img.alpha_composite(resized, (x, y))
    return True


def _draw_rich_christmas_tree(draw, cx, bottom_y, height):
    """Layered pine Christmas tree with glowing star, garlands & ornaments."""
    trunk_w = height * 0.13
    trunk_h = height * 0.14
    draw.rectangle([cx - trunk_w / 2, bottom_y - trunk_h, cx + trunk_w / 2, bottom_y], fill=(104, 58, 30, 255))
    tiers = [(0.12, 0.44, 0.39), (0.34, 0.68, 0.31), (0.56, 0.90, 0.22)]
    for yb, yt, hw in tiers:
        y1 = bottom_y - height * yb
        y2 = bottom_y - height * yt
        half = height * hw
        draw.polygon([(cx, y2), (cx - half, y1), (cx + half, y1)], fill=(20, 92, 48, 255))
        draw.polygon([(cx, y2), (cx, y1), (cx + half * 0.88, y1)], fill=(28, 122, 64, 255))
    _draw_star(draw, cx, bottom_y - height * 0.95, height * 0.095, height * 0.042, fill=(253, 224, 71, 255))
    orn_pts = [
        (-0.17, 0.22), (0.14, 0.26), (0.0, 0.18), (-0.06, 0.34), (0.19, 0.36),
        (-0.13, 0.48), (0.10, 0.52), (-0.02, 0.65), (0.08, 0.72), (-0.07, 0.76),
    ]
    colors = [(220, 38, 38, 255), (250, 204, 21, 255), (255, 255, 255, 255), (56, 189, 248, 255)]
    for idx, (ox, oy) in enumerate(orn_pts):
        r = max(6, int(height * 0.032))
        px = cx + ox * height
        py = bottom_y - oy * height
        draw.ellipse([px - r, py - r, px + r, py + r], fill=colors[idx % len(colors)])


def _draw_filled_reindeer(draw, cx, bottom_y, h):
    """Warm brown reindeer standing in snow (Reference 3 bottom-right!)."""
    body_c = (158, 92, 54, 255)
    belly_c = (212, 165, 122, 255)
    antler_c = (94, 54, 32, 255)
    # Legs
    leg_y_top = bottom_y - h * 0.38
    for lx in (-0.20, -0.09, 0.10, 0.20):
        draw.line([(cx + lx * h, leg_y_top), (cx + lx * h, bottom_y)], fill=body_c, width=max(8, int(h * 0.055)))
    # Body
    by = bottom_y - h * 0.44
    draw.ellipse([cx - h * 0.27, by - h * 0.14, cx + h * 0.25, by + h * 0.14], fill=body_c)
    draw.ellipse([cx - h * 0.15, by - h * 0.03, cx + h * 0.14, by + h * 0.12], fill=belly_c)
    # Neck & head
    nx, ny = cx + h * 0.18, by - h * 0.24
    draw.polygon([(cx + h * 0.06, by - h * 0.06), (cx + h * 0.24, by - h * 0.02),
                  (nx + h * 0.06, ny + h * 0.06), (nx - h * 0.08, ny + h * 0.04)], fill=body_c)
    draw.ellipse([nx - h * 0.10, ny - h * 0.11, nx + h * 0.16, ny + h * 0.09], fill=body_c)
    # Red festive nose & eye
    draw.ellipse([nx + h * 0.12, ny - h * 0.03, nx + h * 0.20, ny + h * 0.05], fill=(220, 38, 38, 255))
    draw.ellipse([nx + h * 0.02, ny - h * 0.05, nx + h * 0.06, ny - h * 0.01], fill=(30, 20, 20, 255))
    # Antlers
    for dir_x in (-1, 1):
        ax0, ay0 = nx - h * 0.02 + dir_x * h * 0.04, ny - h * 0.10
        ax1, ay1 = ax0 + dir_x * h * 0.10, ay0 - h * 0.20
        draw.line([(ax0, ay0), (ax1, ay1)], fill=antler_c, width=max(5, int(h * 0.03)))
        draw.line([(ax0 + dir_x * h * 0.05, ay0 - h * 0.10), (ax0 + dir_x * h * 0.14, ay0 - h * 0.14)], fill=antler_c, width=max(4, int(h * 0.024)))
    # Cute white tail
    draw.ellipse([cx - h * 0.30, by - h * 0.10, cx - h * 0.22, by - h * 0.01], fill=(245, 240, 232, 255))


def _cut_transparent_slots(img, slots, border_color=(255, 255, 255, 255), border_w=16, outline_color=None, outline_w=4):
    draw = ImageDraw.Draw(img)
    for left, top, right, bottom in slots:
        if border_w > 0:
            draw.rectangle([left - border_w, top - border_w, right + border_w, bottom + border_w], fill=border_color)
        if outline_color:
            draw.rectangle([left - border_w, top - border_w, right + border_w, bottom + border_w],
                           outline=outline_color, width=outline_w)
        # Pure transparent photo cutout (alpha=0)
        draw.rectangle([left, top, right, bottom], fill=(0, 0, 0, 0))


# =============================================================================
# FRAME 1: Reference 1 Left — White Red-Ink Christmas Doodle Strip (900x2400)
# =============================================================================

def build_frame_01_doodle_strip():
    S = 2
    W, H = 900 * S, 2400 * S
    img = Image.new('RGBA', (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)
    red = (204, 30, 38, 255)
    soft_red = (232, 118, 124, 255)

    # Rich festive top doodles (zero empty blank top!)
    _doodle_holly(draw, 290, 105, s=2.1, col=red, w=5)
    _doodle_gift(draw, W // 2, 122, 134, col=red, w=5)
    _doodle_bauble(draw, W - 150, 36, 72, col=red, w=5)
    _doodle_bauble(draw, W - 260, 105, 44, col=red, w=4)
    _draw_star(draw, 118, 120, 26, 11, fill=red)
    _draw_star(draw, 620, 88, 22, 9, outline=red, width=4)
    _draw_snowflake(draw, 1210, 118, 36, soft_red, width=4)

    # Side peeking doodles along left & right edges
    _doodle_santa_hat(draw, 72, 620, s=1.6, col=red, w=5)
    _doodle_holly(draw, 72, 1420, s=1.75, col=red, w=5)
    _doodle_stocking(draw, 68, 2260, s=1.7, col=red, w=5)
    _draw_snowflake(draw, 66, 3080, 36, soft_red, width=4)
    _draw_star(draw, 66, 980, 22, 9, outline=red, width=4)
    _draw_star(draw, 66, 1840, 20, 8, fill=red)
    _draw_star(draw, 66, 2660, 22, 9, outline=red, width=4)

    _doodle_candy_cane(draw, W - 76, 1180, s=2.0, col=red, w=5)
    _doodle_gingerbread(draw, W - 66, 2120, s=1.65, col=red, w=5)
    _doodle_holly(draw, W - 78, 3120, s=1.65, col=red, w=5)
    _draw_snowflake(draw, W - 66, 680, 36, soft_red, width=4)
    _draw_star(draw, W - 66, 1680, 22, 9, fill=red)
    _draw_star(draw, W - 66, 2620, 24, 10, outline=red, width=4)

    # 3 vertical slots (red hairline frame on crisp snow white)
    slots = [
        (132, 230, W - 132, 1370),
        (132, 1450, W - 132, 2590),
        (132, 2670, W - 132, 3810),
    ]
    _cut_transparent_slots(img, slots, border_color=red, border_w=10)
    draw = ImageDraw.Draw(img)

    # Delicate stars/snowflakes in gutters between photo slots
    for gy in (1410, 2630):
        for gx in (420, W // 2, W - 420):
            _draw_star(draw, gx, gy, 16, 7, fill=red)

    # Full rich Christmas footer scene (Ref 1)
    _doodle_ribbon_tree(draw, 255, H - 80, 660, col=red, w=5)
    _doodle_reindeer(draw, W - 245, H - 255, s=2.35, col=red, w=5)
    _doodle_gift(draw, W - 495, H - 140, 122, col=red, w=5)
    _doodle_pudding(draw, W // 2 + 45, H - 170, s=1.65, col=red, w=5)
    _doodle_holly(draw, W - 185, 3875, s=1.75, col=red, w=5)
    _draw_star(draw, 625, H - 235, 30, 12, fill=red)
    _draw_star(draw, 585, 3960, 22, 9, outline=red, width=4)
    _draw_star(draw, W - 155, H - 545, 28, 12, outline=red, width=4)
    _draw_snowflake(draw, 140, 3940, 34, soft_red, width=4)
    _draw_snowflake(draw, W - 130, H - 105, 32, soft_red, width=4)

    # Hand-lettered Merry Christmas
    _draw_centered_text(draw, 'Merry', W // 2 + 55, 4030, _load_font(175, 'script'), red)
    _draw_centered_text(draw, 'Christmas', W // 2 + 75, 4195, _load_font(175, 'script'), red)
    _draw_centered_text(draw, '25.12.26', W // 2 + 75, 4345, _load_font(62, 'hand'), red)

    return img.resize((900, 2400), LANCZOS)


# =============================================================================
# FRAME 2: Reference 1 Center — White Red-Ink Doodle Collage 4x6 (1200x1600)
# =============================================================================

def build_frame_02_doodle_collage():
    S = 2
    W, H = 1200 * S, 1600 * S
    img = Image.new('RGBA', (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)
    red = (204, 30, 38, 255)
    soft_red = (232, 118, 124, 255)

    # Rich festive top doodles
    _doodle_holly(draw, 520, 124, s=2.25, col=red, w=5)
    _doodle_gift(draw, 1440, 145, 175, col=red, w=5)
    _doodle_bauble(draw, W - 150, 48, 86, col=red, w=5)
    _doodle_bauble(draw, W - 275, 130, 56, col=red, w=4)
    _doodle_santa_hat(draw, 220, 132, s=1.6, col=red, w=5)
    _draw_snowflake(draw, 980, 118, 42, soft_red, width=4)
    _draw_star(draw, 780, 120, 26, 11, fill=red)
    _draw_star(draw, 1780, 112, 24, 10, outline=red, width=4)

    # Side doodles (both left & right!)
    _doodle_stocking(draw, 84, 620, s=1.75, col=red, w=5)
    _doodle_holly(draw, 92, 1380, s=1.9, col=red, w=5)
    _draw_snowflake(draw, 82, 1980, 42, soft_red, width=4)
    _draw_star(draw, 82, 1020, 24, 10, fill=red)
    _draw_star(draw, 82, 1700, 22, 9, outline=red, width=4)

    _doodle_candy_cane(draw, W - 92, 1180, s=2.25, col=red, w=5)
    _doodle_gingerbread(draw, W - 88, 1940, s=1.95, col=red, w=5)
    _draw_snowflake(draw, W - 84, 640, 42, soft_red, width=4)
    _draw_star(draw, W - 82, 1580, 24, 10, fill=red)

    # 3 Collage Slots (Ref 1 center: 2 side-by-side top + 1 big hero wide middle!)
    margin = 164
    gap = 44
    half_w = (W - margin * 2 - gap) // 2
    slots = [
        (margin, 260, margin + half_w, 940),                   # Pose 1 (top-left)
        (margin + half_w + gap, 260, W - margin, 940),         # Pose 2 (top-right)
        (margin, 990, W - margin, 2240),                       # Pose 3 (big wide hero!)
    ]
    _cut_transparent_slots(img, slots, border_color=red, border_w=10)
    draw = ImageDraw.Draw(img)

    # Bottom rich Christmas doodle scene
    _doodle_ribbon_tree(draw, 295, H - 65, 760, col=red, w=5)
    _doodle_reindeer(draw, W - 360, H - 265, s=2.75, col=red, w=5)
    _doodle_gift(draw, W - 210, H - 140, 136, col=red, w=5)
    _doodle_pudding(draw, W // 2 + 55, H - 170, s=2.0, col=red, w=5)
    _doodle_holly(draw, W - 185, 2325, s=2.1, col=red, w=5)
    _draw_star(draw, 735, H - 355, 34, 14, outline=red, width=4)
    _draw_star(draw, W - 640, H - 205, 36, 15, fill=red)
    _draw_star(draw, 840, H - 165, 24, 10, outline=red, width=4)
    _draw_snowflake(draw, 620, 2420, 38, soft_red, width=4)
    _draw_snowflake(draw, W - 560, 2440, 36, soft_red, width=4)

    _draw_centered_text(draw, 'Merry Christmas', W // 2 + 60, 2535, _load_font(215, 'script'), red)
    _draw_centered_text(draw, '25.12.26', W // 2 + 80, 2720, _load_font(72, 'hand'), red)

    return img.resize((1200, 1600), LANCZOS)


# =============================================================================
# FRAME 3: Reference 2 — Crimson Snowman Scrapbook Card (1200x1800)
# =============================================================================

def build_frame_03_snowman_scrapbook():
    S = 2
    W, H = 1200 * S, 1800 * S
    img = Image.new('RGBA', (W, H), (182, 22, 30, 255))
    draw = ImageDraw.Draw(img)

    # Bright cheerful festive crimson gradient
    for y in range(H):
        t = y / H
        r = int(214 - 30 * t)
        g = int(28 - 8 * t)
        b = int(38 - 8 * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Rich snowflakes, twinkling stars & snow dots across crimson backdrop (Ref 2)
    # Drawn on a dedicated overlay so alpha_composite keeps solid 255 backdrop alpha!
    overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    snow_specs = [
        (170, 480, 78), (225, 1120, 56), (185, 1780, 70), (265, 2480, 58),
        (W - 220, 520, 86), (W - 430, 960, 60), (W - 230, 1460, 82),
        (W - 410, 1980, 56), (W - 155, 2220, 68),
    ]
    for sx, sy, sr in snow_specs:
        _draw_snowflake(odraw, sx, sy, sr, (255, 255, 255, 230), width=6)

    for gx, gy, gr in [
        (165, 820, 28), (255, 1480, 22), (W - 445, 455, 30), (W - 190, 980, 26),
        (W - 390, 1620, 30), (W - 220, 1940, 24), (W - 460, 2320, 28),
    ]:
        _draw_star(odraw, gx, gy, gr, gr * 0.44, fill=(254, 240, 138, 245))

    rng = random.Random(2026)
    for _ in range(56):
        dx = rng.randint(60, W - 60)
        dy = rng.randint(140, H - 440)
        dr = rng.randint(10, 26)
        odraw.ellipse([dx - dr, dy - dr, dx + dr, dy + dr], fill=(255, 255, 255, rng.randint(120, 235)))

    # Hanging festive ornaments dangling from top of crimson card!
    for ox, oy, orad, ocol in [
        (W - 175, 180, 66, (250, 204, 21, 255)),
        (W - 335, 290, 52, (22, 163, 74, 255)),
        (175, 210, 54, (250, 204, 21, 255)),
    ]:
        odraw.line([(ox, 0), (ox, oy)], fill=(254, 240, 138, 240), width=6)
        odraw.rectangle([ox - 16, oy - 6, ox + 16, oy + 14], fill=(254, 240, 138, 255))
        odraw.ellipse([ox - orad, oy + 10, ox + orad, oy + 10 + orad * 2], fill=ocol, outline=(255, 255, 255, 230), width=5)
        odraw.ellipse([ox - orad * 0.48, oy + 10 + orad * 0.35, ox - orad * 0.14, oy + 10 + orad * 0.7], fill=(255, 255, 255, 190))

    # Festive candy cane & holly accents on left crimson margin
    _doodle_candy_cane(odraw, 185, 2120, s=1.9, col=(255, 255, 255, 235), w=6)
    _doodle_holly(odraw, 215, 1440, s=1.65, col=(254, 240, 138, 230), w=5)

    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    # Top glowing fairy lights string across the crimson card
    wire_pts = [(x, int(74 + 34 * math.sin(x / W * math.pi * 2.2))) for x in range(0, W + 24, 24)]
    draw.line(wire_pts, fill=(20, 83, 45, 255), width=8, joint='curve')
    b_cols = [(254, 240, 138, 255), (255, 255, 255, 255), (34, 197, 94, 255), (250, 204, 21, 255)]
    for i, bx in enumerate(range(120, W - 90, 210)):
        by = int(74 + 34 * math.sin(bx / W * math.pi * 2.2))
        draw.ellipse([bx - 18, by + 6, bx + 18, by + 50], fill=b_cols[i % len(b_cols)])

    # Snowy white ground drift along the bottom (Ref 2)
    draw.pieslice([-300, H - 520, W + 500, H + 480], 180, 360, fill=(255, 255, 255, 255))
    draw.rectangle([0, H - 170, W, H], fill=(255, 255, 255, 255))

    # High-craft illustrated pine tree peeking on bottom-left
    if not _paste_illustrated_tree(img, 200, H - 115, 760):
        _draw_rich_christmas_tree(draw, 165, H - 150, 720)
    draw = ImageDraw.Draw(img)

    # Crisp white mounted 3-photo strip card in center-left (with soft shadow)
    strip_l, strip_t, strip_r, strip_b = 430, 260, 1590, H - 230
    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle([strip_l + 18, strip_t + 26, strip_r + 24, strip_b + 30], radius=16, fill=(75, 5, 10, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=24))
    img = Image.alpha_composite(img, shadow)
    draw = ImageDraw.Draw(img)

    # White photostrip backing
    draw.rounded_rectangle([strip_l, strip_t, strip_r, strip_b], radius=14, fill=(255, 255, 255, 255))

    # 3 transparent photo windows inside the white strip
    pad_x = 58
    slots = [
        (strip_l + pad_x, strip_t + 110, strip_r - pad_x, strip_t + 935),
        (strip_l + pad_x, strip_t + 995, strip_r - pad_x, strip_t + 1820),
        (strip_l + pad_x, strip_t + 1880, strip_r - pad_x, strip_t + 2705),
    ]
    _cut_transparent_slots(img, slots, border_color=(255, 255, 255, 255), border_w=4,
                           outline_color=(226, 215, 215, 255), outline_w=4)

    # Festive patterned washi tape strips holding top of the photostrip (Ref 2 iconic detail!)
    tape = Image.new('RGBA', (540, 125), (247, 236, 224, 248))
    tdraw = ImageDraw.Draw(tape)
    for tx in range(-140, 680, 42):
        tdraw.polygon([(tx, 0), (tx + 18, 0), (tx + 18 - 125, 125), (tx - 125, 125)], fill=(196, 36, 42, 175))
    tape_rot = tape.rotate(10, expand=True, resample=getattr(Image, 'Resampling', Image).BICUBIC)
    img.alpha_composite(tape_rot, (strip_l + 300, strip_t - 96))
    draw = ImageDraw.Draw(img)

    # Adorable Snowman + festive wrapped gift in bottom-right corner (Ref 2!)
    _draw_snowman(draw, W - 385, H - 105, 860)
    _draw_filled_gift(draw, W - 710, H - 155, 155, box_col=(22, 163, 74, 255), ribbon_col=(254, 240, 138, 255))

    # Bottom caption on white strip & snow hill
    _draw_centered_text(draw, 'Merry Christmas 2026', (strip_l + strip_r) // 2, strip_b - 135,
                        _load_font(86, 'script'), (204, 26, 34, 255))
    _draw_centered_text(draw, 'CHRISTMAS PHOTOBOOTH', 450, H - 82, _load_font(44, 'sans_bold'), (185, 28, 28, 255))

    return img.resize((1200, 1800), LANCZOS)


# =============================================================================
# FRAME 4: Reference 3 — String Lights & Reindeer Christmas Party Strip (900x2400)
# =============================================================================

def build_frame_04_lights_reindeer():
    S = 2
    W, H = 900 * S, 2400 * S
    img = Image.new('RGBA', (W, H), (75, 114, 150, 255))
    draw = ImageDraw.Draw(img)

    # Winter snowy twilight blue gradient (Ref 3)
    for y in range(H):
        t = y / H
        r = int(84 - 22 * t)
        g = int(124 - 24 * t)
        b = int(162 - 22 * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Crisp white top banner behind string lights (Ref 3)
    draw.rectangle([0, 0, W, 196], fill=(255, 255, 255, 255))

    # Scattered crisp falling snow dots & snowflakes along edges and footer sky
    # Drawn via alpha_composite overlay so solid backdrop alpha is never speckled!
    overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    rng = random.Random(2017)
    for _ in range(210):
        sx = rng.randint(14, W - 14)
        sy = rng.randint(200, H - 180)
        sr = rng.randint(5, 14)
        odraw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(240, 248, 255, 245))

    for sx, sy, sr in [
        (54, 780, 34), (W - 54, 860, 32), (54, 1950, 34), (W - 54, 2040, 32),
        (54, 3180, 34), (W - 54, 3240, 32), (185, 3925, 46), (W - 185, 3925, 46),
    ]:
        _draw_snowflake(odraw, sx, sy, sr, (255, 255, 255, 235), width=4)

    for gx, gy, gr in [
        (54, 1378, 22), (W - 54, 1378, 22), (54, 2572, 22), (W - 54, 2572, 22),
        (135, 4120, 26), (W - 140, 4140, 28), (520, 3845, 20), (W - 520, 3845, 20),
    ]:
        _draw_star(odraw, gx, gy, gr, gr * 0.44, fill=(254, 240, 138, 255))

    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    # 3 crisp white-bordered photo slots
    slots = [
        (110, 215, W - 110, 1345),
        (110, 1410, W - 110, 2540),
        (110, 2605, W - 110, 3735),
    ]
    _cut_transparent_slots(img, slots, border_color=(255, 255, 255, 255), border_w=16)

    # Delicate snow-white dots & golden stars in horizontal gutters between photos
    draw = ImageDraw.Draw(img)
    for gy in (1378, 2572):
        for gx in (380, W // 2, W - 380):
            _draw_star(draw, gx, gy, 15, 6.5, fill=(254, 240, 138, 255))

    # Top colorful glowing Christmas string lights curving over photo 1 (Ref 3!)
    wire_pts = []
    for x in range(0, W + 20, 20):
        y = int(118 + 56 * math.sin(x / W * math.pi * 2.15))
        wire_pts.append((x, y))
    draw.line(wire_pts, fill=(24, 92, 54, 255), width=10, joint='curve')

    bulb_colors = [
        (56, 189, 248, 255), (34, 197, 94, 255), (239, 68, 68, 255),
        (250, 204, 21, 255), (249, 115, 22, 255), (239, 68, 68, 255), (34, 197, 94, 255),
    ]
    glow_layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)
    for i, bx in enumerate(range(130, W - 90, 245)):
        by = int(118 + 56 * math.sin(bx / W * math.pi * 2.15))
        bcol = bulb_colors[i % len(bulb_colors)]
        gdraw.ellipse([bx - 56, by - 20, bx + 56, by + 92], fill=(bcol[0], bcol[1], bcol[2], 125))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=22))
    img = Image.alpha_composite(img, glow_layer)
    draw = ImageDraw.Draw(img)

    for i, bx in enumerate(range(130, W - 90, 245)):
        by = int(118 + 56 * math.sin(bx / W * math.pi * 2.15))
        bcol = bulb_colors[i % len(bulb_colors)]
        draw.rectangle([bx - 12, by - 4, bx + 12, by + 16], fill=(24, 92, 54, 255))
        draw.ellipse([bx - 24, by + 12, bx + 24, by + 72], fill=bcol)
        draw.ellipse([bx - 10, by + 24, bx, by + 40], fill=(255, 255, 255, 255))

    # Footer snowy hills + distant pines + illustrated tree + reindeer + gifts (Ref 3!)
    for px, ph in [(160, 280), (320, 220), (W - 220, 310), (W - 90, 230)]:
        draw.polygon([(px, H - 170 - ph), (px - ph * 0.36, H - 170), (px + ph * 0.36, H - 170)], fill=(54, 86, 122, 255))
    draw.pieslice([-220, H - 300, W + 220, H + 420], 180, 360, fill=(224, 232, 252, 255))
    draw.rectangle([0, H - 120, W, H], fill=(224, 232, 252, 255))

    if not _paste_illustrated_tree(img, W // 2 - 45, H - 140, 820):
        _draw_rich_christmas_tree(draw, W // 2 - 40, H - 175, 760)
    draw = ImageDraw.Draw(img)
    _draw_filled_reindeer(draw, W // 2 + 275, H - 160, 440)
    _draw_filled_gift(draw, 540, H - 155, 130, box_col=(220, 38, 38, 255), ribbon_col=(254, 240, 138, 255))

    # Festive Christmas Party Typography (Ref 3) rendered on clean alpha_composite layer
    text_layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(text_layer)
    _draw_centered_text(tdraw, 'MERRY & BRIGHT EDITION', W // 2, 3845, _load_font(62, 'sans_light'), (255, 255, 255, 255))
    _draw_centered_text(tdraw, 'Christmas', W // 2, 4050, _load_font(290, 'script'),
                        (255, 255, 255, 255), shadow_fill=(35, 56, 82, 165), shadow_offset=(4, 6))
    _draw_centered_text(tdraw, 'PARTY', 320, 4290, _load_font(104, 'sans_light'), (255, 255, 255, 255))
    _draw_centered_text(tdraw, '2026', 310, 4415, _load_font(104, 'sans_light'), (255, 255, 255, 255))
    _draw_centered_text(tdraw, 'ChristmasPhotobooth.com', W // 2, H - 62, _load_font(50, 'sans'), (104, 124, 168, 255))
    img = Image.alpha_composite(img, text_layer)

    return img.resize((900, 2400), LANCZOS)


# =============================================================================
# FRAME 5: Reference 4 — Pine Green & Crimson Editorial Collage (1200x1600)
# =============================================================================

def build_frame_05_editorial_green_red():
    S = 2
    W, H = 1200 * S, 1600 * S
    pine = (20, 82, 50, 255)
    crimson = (186, 44, 46, 255)
    cream = (246, 237, 219, 255)
    gold = (250, 204, 21, 255)

    img = Image.new('RGBA', (W, H), pine)
    draw = ImageDraw.Draw(img)

    # Split background: Top Pine Green (~46%) + Bottom Festive Crimson (~54%) (Ref 4!)
    split_y = int(H * 0.465)
    draw.rectangle([0, split_y, W, H], fill=crimson)
    # Subtle golden hairline & sweeping cream ribbons + sparkles on clean overlay
    overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.line([(0, split_y), (W, split_y)], fill=(254, 240, 138, 175), width=6)

    # Sweeping cream-ribbon curves (Ref 4!)
    odraw.arc([W - 560, -240, W + 460, 740], 110, 245, fill=cream, width=96)
    odraw.arc([W - 760, H - 660, W + 320, H + 520], 150, 275, fill=cream, width=96)
    odraw.arc([-420, -220, 480, 520], 300, 75, fill=(246, 237, 219, 105), width=42)

    # Editorial 4-point cream & gold sparkles + crisp snow dots around all edges (all cleanly inside margins!)
    sparkles = [
        (1780, 72, 32), (W - 70, 560, 26), (W - 70, 1210, 28), (70, 560, 26),
        (70, 1280, 24), (70, 2120, 32), (1040, 2165, 52), (1140, 2270, 24),
        (240, 2990, 46), (1080, 3035, 56), (1165, 2945, 24), (W - 70, 2910, 26),
        (560, 76, 24), (1160, 76, 28), (240, 76, 26), (W - 240, 76, 28),
    ]
    for i, (sx, sy, sr) in enumerate(sparkles):
        _draw_sparkle_4pt(odraw, sx, sy, sr, gold if i % 4 == 0 else cream)

    for sx, sy, sr in [(70, 240, 28), (W - 70, 260, 28), (70, 2680, 30), (W - 70, 2420, 28)]:
        _draw_snowflake(odraw, sx, sy, sr, (246, 237, 219, 200), width=4)

    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    # Asymmetric 3-Photo Editorial Grid with crisp white borders (Ref 4!)
    pad = 152
    gap = 70
    left_col_r = 1210
    right_col_l = left_col_r + gap
    slots = [
        (pad, 152, left_col_r, 2020),                  # Pose 1 (Tall Hero Left!)
        (right_col_l, 152, W - pad, 1515),             # Pose 2 (Upper Right)
        (right_col_l, 1615, W - pad, H - 152),         # Pose 3 (Lower Right)
    ]
    _cut_transparent_slots(img, slots, border_color=(255, 255, 255, 255), border_w=20)
    draw = ImageDraw.Draw(img)

    # Chic editorial mistletoe illustration, holly & festive gift on bottom-left crimson panel!
    tx = (pad + left_col_r) // 2
    _draw_mistletoe_editorial(draw, tx, 2145, s=1.45, col=cream)
    _draw_centered_text(draw, 'Enchanting Mistletoe', tx, 2320, _load_font(62, 'sans'), cream)
    _draw_centered_text(draw, 'Christmas', tx, 2500, _load_font(184, 'serif_bold'), cream)
    _draw_centered_text(draw, 'Party', tx, 2690, _load_font(184, 'serif_bold'), cream)
    draw.line([(tx - 190, 2795), (tx + 190, 2795)], fill=gold, width=4)
    _draw_centered_text(draw, 'December 25, 2026', tx, 2875, _load_font(60, 'sans'), cream)
    _doodle_holly(draw, 250, 2165, s=1.55, col=cream, w=4)
    _draw_filled_gift(draw, tx, 3075, 118, box_col=(20, 82, 50, 255), ribbon_col=gold)

    return img.resize((1200, 1600), LANCZOS)


def build_style_thumbnails():
    os.makedirs(STYLE_DIR, exist_ok=True)
    styles = [
        ('classic_noel', (175, 26, 34), (110, 14, 22), (253, 224, 71), 'tree'),
        ('snowy_wonderland', (224, 242, 254), (147, 197, 253), (255, 255, 255), 'snow'),
        ('cozy_fireplace', (180, 83, 9), (124, 45, 18), (254, 240, 138), 'bokeh'),
        ('candy_cane_pop', (220, 38, 38), (255, 255, 255), (22, 163, 74), 'stripes'),
        ('pine_evergreen', (20, 83, 45), (15, 58, 34), (220, 38, 38), 'tree'),
        ('golden_eve', (161, 98, 7), (120, 53, 15), (254, 249, 195), 'stars'),
    ]
    W, H = 320, 240
    for sid, c1, c2, accent, motif in styles:
        img = Image.new('RGBA', (W, H), (*c1, 255))
        draw = ImageDraw.Draw(img)
        if motif == 'stripes':
            for x in range(-H, W + H, 40):
                draw.polygon([(x, 0), (x + 20, 0), (x + 20 - H, H), (x - H, H)], fill=(*c2, 255))
            draw.rectangle([28, 28, W - 28, H - 28], fill=(185, 28, 28, 220), outline=(255, 255, 255, 240), width=4)
        else:
            for y in range(H):
                t = y / H
                r = int(c1[0] * (1 - t) + c2[0] * t)
                g = int(c1[1] * (1 - t) + c2[1] * t)
                b = int(c1[2] * (1 - t) + c2[2] * t)
                draw.line([(0, y), (W, y)], fill=(r, g, b, 255))
        rng = random.Random(sid)
        if motif in ('bokeh', 'stars'):
            for _ in range(18):
                bx, by, br = rng.randint(20, W - 20), rng.randint(20, H - 20), rng.randint(8, 24)
                draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(*accent, rng.randint(45, 125)))
        if motif == 'tree':
            _draw_rich_christmas_tree(draw, W // 2, H - 22, 160)
        elif motif == 'snow':
            _draw_snowflake(draw, W // 2, H // 2, 54, (255, 255, 255, 235), width=4)
        elif motif == 'stars':
            _draw_star(draw, W // 2, H // 2, 48, 20, fill=(254, 240, 138, 255))
        else:
            _draw_sparkle_4pt(draw, W // 2, H // 2, 46, (255, 255, 255, 230))
        img.convert('RGB').save(os.path.join(STYLE_DIR, f'{sid}.jpg'), quality=92, optimize=True)


# =============================================================================
# LANDSCAPE 1-PHOTO GIF FRAME (960x640 wide horizontal Christmas frame!)
# =============================================================================

def build_gif_landscape_frame():
    """Generate a vibrant wide landscape (960x640) 1-photo Christmas frame for the animated GIF."""
    S = 2
    W, H = 960 * S, 640 * S  # 1920 x 1280 supersampled -> 960 x 640 crisp final
    img = Image.new('RGBA', (W, H), (220, 32, 42, 255))
    draw = ImageDraw.Draw(img)

    # Bright festive Christmas red background with subtle vertical warmth
    for y in range(H):
        t = y / H
        r = int(226 - 24 * t)
        g = int(34 - 8 * t)
        b = int(44 - 8 * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Crisp candy-cane red/white/green outer ribbon border
    stripe_w = 34
    border_img = Image.new('RGBA', (W, H), (255, 255, 255, 255))
    bdraw = ImageDraw.Draw(border_img)
    for x in range(-H, W + H, stripe_w * 2):
        bdraw.polygon([(x, 0), (x + stripe_w, 0), (x + stripe_w - H, H), (x - H, H)], fill=(220, 32, 42, 255))
    # Cut inner red card leaving crisp 22px candy-cane edge
    bdraw.rounded_rectangle([24, 24, W - 24, H - 24], radius=26, fill=(0, 0, 0, 0))
    img = Image.alpha_composite(img, border_img)
    draw = ImageDraw.Draw(img)

    # Inner crisp snow-white & gold frame trim
    draw.rounded_rectangle([24, 24, W - 24, H - 24], radius=26, outline=(255, 255, 255, 245), width=6)
    draw.rounded_rectangle([38, 38, W - 38, H - 38], radius=20, outline=(254, 240, 138, 220), width=3)

    # Snowflakes along left & right festive side panels
    for sx, sy, sr in [
        (110, 290, 36), (118, 590, 44), (96, 860, 32),
        (W - 110, 280, 42), (W - 102, 570, 34), (W - 118, 840, 40),
    ]:
        _draw_snowflake(draw, sx, sy, sr, (255, 255, 255, 200), width=4)

    # Bottom white snowy ground drift across the wide frame
    draw.pieslice([-220, H - 210, int(W * 0.58), H + 260], 180, 360, fill=(248, 251, 255, 255))
    draw.pieslice([int(W * 0.42), H - 205, W + 220, H + 260], 180, 360, fill=(255, 255, 255, 255))
    draw.rectangle([24, H - 90, W - 24, H - 24], fill=(255, 255, 255, 255))

    # 1 Wide Landscape Photo Window (centered cleanly, ~4:3/16:10 wide window!)
    # Leaves generous festive margin around all 4 sides + snow footer!
    slot = (210, 118, W - 210, H - 178)  # 1500 x 984 (~1.52 wide landscape!)
    _cut_transparent_slots(img, [slot], border_color=(255, 255, 255, 255), border_w=16,
                           outline_color=(254, 240, 138, 255), outline_w=5)
    draw = ImageDraw.Draw(img)

    # Top corner holly ornaments
    _doodle_holly(draw, 108, 104, s=1.45, col=(255, 255, 255, 245), w=4)
    _doodle_holly(draw, W - 108, 104, s=1.45, col=(255, 255, 255, 245), w=4)

    # Decorated Christmas tree on bottom-left & cute snowman on bottom-right!
    if not _paste_illustrated_tree(img, 128, H - 36, 390):
        _draw_rich_christmas_tree(draw, 118, H - 48, 340)
    draw = ImageDraw.Draw(img)
    _draw_snowman(draw, W - 118, H - 44, 300)

    # Crisp red holiday typography on the bottom white snow drift
    _draw_centered_text(draw, 'Merry Christmas 2026', W // 2, H - 94, _load_font(84, 'script'), (204, 28, 36, 255))
    _draw_star(draw, W // 2 - 360, H - 92, 20, 9, fill=(234, 179, 8, 255))
    _draw_star(draw, W // 2 + 360, H - 92, 20, 9, fill=(234, 179, 8, 255))

    return img.resize((960, 640), LANCZOS)


def main():
    os.makedirs(FRAME_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(GIF_FRAME_PATH), exist_ok=True)
    # Clean older generated frames so the 5 reference-inspired frames are crisp & organized
    for old_name in os.listdir(FRAME_DIR):
        if old_name.lower().endswith('.png'):
            os.remove(os.path.join(FRAME_DIR, old_name))

    frames = {
        '01_doodle_merry_strip.png': build_frame_01_doodle_strip(),
        '02_doodle_merry_collage.png': build_frame_02_doodle_collage(),
        '03_snowman_scrapbook.png': build_frame_03_snowman_scrapbook(),
        '04_lights_reindeer_strip.png': build_frame_04_lights_reindeer(),
        '05_editorial_green_red.png': build_frame_05_editorial_green_red(),
    }
    for fname, image in frames.items():
        path = os.path.join(FRAME_DIR, fname)
        image.save(path, format='PNG', optimize=True)
        print(f'Generated: {fname} ({image.size[0]}x{image.size[1]})')

    gif_frame = build_gif_landscape_frame()
    gif_frame.save(GIF_FRAME_PATH, format='PNG', optimize=True)
    print(f'Generated landscape GIF frame: {GIF_FRAME_PATH} ({gif_frame.size[0]}x{gif_frame.size[1]})')

    build_style_thumbnails()
    print('Style thumbnails updated!')


if __name__ == '__main__':
    main()
