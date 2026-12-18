"""Generate high-resolution Christmas photostrip frames (RGBA with 3 transparent slots) and style thumbnails."""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAME_DIR = os.path.join(ROOT, 'frame', 'Natal')
STYLE_DIR = os.path.join(ROOT, 'data', 'style-images')


def _load_font(size, bold=False, serif=False):
    win_fonts = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
    candidates = []
    if serif:
        candidates += [
            os.path.join(win_fonts, 'georgiab.ttf' if bold else 'georgia.ttf'),
            os.path.join(win_fonts, 'timesbd.ttf' if bold else 'times.ttf'),
            '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf',
        ]
    candidates += [
        os.path.join(win_fonts, 'arialbd.ttf' if bold else 'arial.ttf'),
        os.path.join(win_fonts, 'segoeuib.ttf' if bold else 'segoeui.ttf'),
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _draw_snowflake(draw, cx, cy, r, color, width=2):
    for i in range(6):
        ang = math.radians(i * 60)
        x2 = cx + math.cos(ang) * r
        y2 = cy + math.sin(ang) * r
        draw.line([(cx, cy), (x2, y2)], fill=color, width=width)
        # Small branches
        bx = cx + math.cos(ang) * (r * 0.62)
        by = cy + math.sin(ang) * (r * 0.62)
        for delta in (-38, 38):
            bang = math.radians(i * 60 + delta)
            draw.line(
                [(bx, by), (bx + math.cos(bang) * (r * 0.34), by + math.sin(bang) * (r * 0.34))],
                fill=color,
                width=max(1, width - 1),
            )
    draw.ellipse([cx - r * 0.16, cy - r * 0.16, cx + r * 0.16, cy + r * 0.16], fill=color)


def _draw_star(draw, cx, cy, outer_r, inner_r, fill, outline=None):
    pts = []
    for i in range(10):
        ang = math.radians(i * 36 - 90)
        rad = outer_r if i % 2 == 0 else inner_r
        pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
    draw.polygon(pts, fill=fill, outline=outline)


def _draw_christmas_tree(draw, cx, bottom_y, height, trunk_color=(110, 62, 34, 255),
                         leaf_color=(22, 101, 52, 255), leaf_hi=(34, 139, 74, 255),
                         ornament_colors=None):
    if ornament_colors is None:
        ornament_colors = [(220, 38, 38, 255), (250, 204, 21, 255), (255, 255, 255, 255)]
    trunk_w = height * 0.14
    trunk_h = height * 0.16
    draw.rectangle(
        [cx - trunk_w / 2, bottom_y - trunk_h, cx + trunk_w / 2, bottom_y],
        fill=trunk_color,
    )
    tiers = [
        (0.14, 0.44, 0.38),
        (0.36, 0.68, 0.30),
        (0.58, 0.90, 0.21),
    ]
    for y_bot_f, y_top_f, half_w_f in tiers:
        y_bot = bottom_y - height * y_bot_f
        y_top = bottom_y - height * y_top_f
        hw = height * half_w_f
        draw.polygon([(cx, y_top), (cx - hw, y_bot), (cx + hw, y_bot)], fill=leaf_color)
        draw.polygon([(cx, y_top), (cx, y_bot), (cx + hw * 0.85, y_bot)], fill=leaf_hi)
    # Star on top
    _draw_star(draw, cx, bottom_y - height * 0.94, height * 0.10, height * 0.045, (253, 224, 71, 255))
    # Ornaments
    orn_pts = [
        (-0.15, 0.26), (0.12, 0.30), (0.0, 0.22),
        (-0.11, 0.48), (0.11, 0.52), (-0.02, 0.66), (0.06, 0.72),
    ]
    for idx, (ox, oy) in enumerate(orn_pts):
        r = max(3, int(height * 0.032))
        px = cx + ox * height
        py = bottom_y - oy * height
        draw.ellipse([px - r, py - r, px + r, py + r], fill=ornament_colors[idx % len(ornament_colors)])


def _draw_holly(draw, cx, cy, scale=1.0):
    # Two pine-green holly leaves + 3 bright crimson berries
    leaf_green = (21, 128, 61, 255)
    leaf_dark = (17, 94, 48, 255)
    for angle, col in [(-32, leaf_green), (32, leaf_dark)]:
        rad = math.radians(angle)
        pts = []
        for dx, dy in [(0, 0), (14, -10), (34, -8), (44, 0), (34, 8), (14, 10)]:
            rx = dx * math.cos(rad) - dy * math.sin(rad)
            ry = dx * math.sin(rad) + dy * math.cos(rad)
            pts.append((cx + rx * scale, cy + ry * scale))
        draw.polygon(pts, fill=col)
    for bx, by in [(0, 0), (-7, 6), (7, 6)]:
        r = 6.5 * scale
        draw.ellipse(
            [cx + bx * scale - r, cy + by * scale - r, cx + bx * scale + r, cy + by * scale + r],
            fill=(220, 38, 38, 255),
            outline=(153, 27, 27, 255),
            width=1,
        )
        draw.ellipse(
            [cx + bx * scale - r * 0.45, cy + by * scale - r * 0.45,
             cx + bx * scale - r * 0.1, cy + by * scale - r * 0.1],
            fill=(254, 202, 202, 220),
        )


def _draw_centered_text(draw, text, cx, cy, font, fill, shadow_fill=None):
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = cx - tw / 2
    y = cy - th / 2
    if shadow_fill:
        draw.text((x + 2, y + 3), text, font=font, fill=shadow_fill)
    draw.text((x, y), text, font=font, fill=fill)


def _cut_photo_slots(img, slots, border_color=(255, 255, 255, 255), border_w=10, accent_color=None):
    draw = ImageDraw.Draw(img)
    for left, top, right, bottom in slots:
        # Outer frame border around slot
        draw.rectangle(
            [left - border_w, top - border_w, right + border_w, bottom + border_w],
            fill=border_color,
        )
        if accent_color:
            draw.rectangle(
                [left - border_w - 4, top - border_w - 4, right + border_w + 4, bottom + border_w + 4],
                outline=accent_color,
                width=3,
            )
        # Cut transparent slot (alpha=0) so photobooth slot detector finds exact 3 windows
        draw.rectangle([left, top, right, bottom], fill=(0, 0, 0, 0))


def build_frame_crimson_noel():
    W, H = 900, 2400
    img = Image.new('RGBA', (W, H), (153, 27, 27, 255))
    draw = ImageDraw.Draw(img)

    # Subtle vertical gradient
    for y in range(H):
        t = y / H
        r = int(168 - 42 * t)
        g = int(24 - 8 * t)
        b = int(32 - 8 * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Festive outer double border (white & gold)
    draw.rectangle([22, 22, W - 22, H - 22], outline=(255, 255, 255, 210), width=4)
    draw.rectangle([34, 34, W - 34, H - 34], outline=(251, 191, 36, 190), width=2)

    # Snowflakes placed in clean decorative spots (avoiding text bands)
    snow_spots = [
        (78, 172, 18), (822, 172, 18), (210, 74, 14), (690, 74, 14),
        (160, 855, 16), (450, 855, 14), (740, 855, 16),
        (190, 1475, 15), (450, 1475, 13), (710, 1475, 15),
        (275, 2128, 15), (625, 2128, 15), (270, 2320, 18), (630, 2320, 18),
    ]
    for sx, sy, sr in snow_spots:
        _draw_snowflake(draw, sx, sy, sr, (255, 255, 255, 155), width=2)

    # Header
    _draw_star(draw, W // 2, 82, 26, 11, (253, 224, 71, 255))
    _draw_centered_text(draw, 'MERRY CHRISTMAS', W // 2, 148, _load_font(56, bold=True, serif=True),
                        (255, 255, 255, 255), shadow_fill=(90, 10, 15, 220))
    _draw_centered_text(draw, 'NATAL PENUH SUKACITA', W // 2, 206, _load_font(22, bold=True),
                        (254, 240, 138, 255))
    _draw_star(draw, 255, 206, 9, 4, (254, 240, 138, 255))
    _draw_star(draw, W - 255, 206, 9, 4, (254, 240, 138, 255))

    # Holly corner ornaments
    _draw_holly(draw, 84, 88, scale=1.2)
    _draw_holly(draw, W - 84, 88, scale=1.2)

    # 3 transparent photo slots (4:3 ratio -> 740 x 555)
    slots = [
        (80, 268, 820, 823),
        (80, 888, 820, 1443),
        (80, 1508, 820, 2063),
    ]
    _cut_photo_slots(img, slots, border_color=(255, 255, 255, 255), border_w=10, accent_color=(251, 191, 36, 220))

    # Footer decorations: Christmas trees & typography
    _draw_christmas_tree(draw, 140, 2326, 165)
    _draw_christmas_tree(draw, W - 140, 2326, 165)
    _draw_centered_text(draw, 'CHRISTMAS PHOTOBOOTH', W // 2, 2180, _load_font(34, bold=True, serif=True),
                        (255, 255, 255, 255), shadow_fill=(80, 10, 15, 200))
    _draw_centered_text(draw, '25 DESEMBER 2026', W // 2, 2236, _load_font(22, bold=True),
                        (254, 240, 138, 255))
    _draw_centered_text(draw, 'DAMAI & KASIH DI BUMI', W // 2, 2282, _load_font(18, bold=False),
                        (255, 228, 230, 230))

    return img


def build_frame_snowy_white():
    W, H = 900, 2400
    img = Image.new('RGBA', (W, H), (252, 250, 247, 255))
    draw = ImageDraw.Draw(img)

    # Outer Christmas red & pine green framing border
    draw.rectangle([0, 0, W - 1, H - 1], outline=(185, 28, 28, 255), width=26)
    draw.rectangle([34, 34, W - 35, H - 35], outline=(22, 101, 52, 255), width=6)
    draw.rectangle([48, 48, W - 49, H - 49], outline=(220, 38, 38, 140), width=2)

    # Soft festive snowflakes in clean decorative spots
    snow_spots = [
        (160, 855, 16), (450, 855, 14), (740, 855, 16),
        (190, 1475, 15), (450, 1475, 14), (710, 1475, 15),
        (268, 2128, 15), (632, 2128, 15), (275, 2324, 16), (625, 2324, 16),
    ]
    for idx, (sx, sy, sr) in enumerate(snow_spots):
        col = (220, 38, 38, 95) if idx % 2 == 0 else (22, 101, 52, 85)
        _draw_snowflake(draw, sx, sy, sr, col, width=2)

    # Header red ribbon banner
    draw.rounded_rectangle([110, 74, W - 110, 176], radius=24, fill=(185, 28, 28, 255), outline=(251, 191, 36, 255), width=3)
    _draw_centered_text(draw, 'JOYFUL CHRISTMAS', W // 2, 124, _load_font(48, bold=True, serif=True), (255, 255, 255, 255))
    _draw_centered_text(draw, 'WINTER WONDERLAND EDITION', W // 2, 212, _load_font(21, bold=True), (22, 101, 52, 255))
    _draw_snowflake(draw, 226, 212, 12, (185, 28, 28, 220), width=2)
    _draw_snowflake(draw, W - 226, 212, 12, (185, 28, 28, 220), width=2)

    _draw_holly(draw, 98, 212, scale=1.0)
    _draw_holly(draw, W - 98, 212, scale=1.0)

    slots = [
        (80, 268, 820, 823),
        (80, 888, 820, 1443),
        (80, 1508, 820, 2063),
    ]
    _cut_photo_slots(img, slots, border_color=(185, 28, 28, 255), border_w=9, accent_color=(22, 101, 52, 210))

    # Footer
    _draw_christmas_tree(draw, 148, 2320, 155)
    _draw_christmas_tree(draw, W - 148, 2320, 155)
    _draw_centered_text(draw, 'MERRY & BRIGHT', W // 2, 2178, _load_font(40, bold=True, serif=True), (185, 28, 28, 255))
    _draw_centered_text(draw, 'CHRISTMAS PHOTOBOOTH • 2026', W // 2, 2236, _load_font(22, bold=True), (22, 101, 52, 255))
    _draw_centered_text(draw, 'Warm Wishes & Holiday Cheer', W // 2, 2280, _load_font(19, bold=False, serif=True), (127, 29, 29, 210))

    return img


def build_frame_pine_garland():
    W, H = 900, 2400
    img = Image.new('RGBA', (W, H), (20, 83, 45, 255))
    draw = ImageDraw.Draw(img)

    # Rich evergreen pine vertical gradient with red top/bottom ribbon accents
    for y in range(H):
        t = y / H
        r = int(18 + 8 * math.sin(t * math.pi))
        g = int(84 - 24 * t)
        b = int(46 - 14 * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # Top & bottom festive red panels
    draw.rectangle([0, 0, W, 235], fill=(165, 24, 30, 255))
    draw.rectangle([0, 235, W, 243], fill=(251, 191, 36, 255))
    draw.rectangle([0, 2102, W, 2110], fill=(251, 191, 36, 255))
    draw.rectangle([0, 2110, W, H], fill=(165, 24, 30, 255))

    # Twinkling golden light dots
    rng = random.Random(777)
    for _ in range(44):
        gx = rng.randint(36, W - 36)
        gy = rng.randint(36, H - 36)
        gr = rng.randint(4, 10)
        col = (254, 240, 138, 175) if rng.random() < 0.6 else (255, 255, 255, 160)
        draw.ellipse([gx - gr, gy - gr, gx + gr, gy + gr], fill=col)

    draw.rectangle([20, 20, W - 20, H - 20], outline=(255, 255, 255, 210), width=3)

    # Header
    _draw_centered_text(draw, 'HOLY NIGHT • JOYFUL LIGHT', W // 2, 86, _load_font(22, bold=True), (254, 240, 138, 255))
    _draw_centered_text(draw, 'SELAMAT NATAL', W // 2, 152, _load_font(58, bold=True, serif=True),
                        (255, 255, 255, 255), shadow_fill=(95, 12, 16, 220))
    _draw_star(draw, 95, 148, 24, 10, (253, 224, 71, 255))
    _draw_star(draw, W - 95, 148, 24, 10, (253, 224, 71, 255))

    slots = [
        (80, 276, 820, 831),
        (80, 892, 820, 1447),
        (80, 1508, 820, 2063),
    ]
    _cut_photo_slots(img, slots, border_color=(255, 255, 255, 255), border_w=10, accent_color=(251, 191, 36, 235))

    # Footer
    _draw_christmas_tree(draw, 132, 2338, 175)
    _draw_christmas_tree(draw, W - 132, 2338, 175)
    _draw_centered_text(draw, 'NOËL MEMORIES', W // 2, 2190, _load_font(42, bold=True, serif=True), (255, 255, 255, 255))
    _draw_centered_text(draw, 'CHRISTMAS PHOTOBOOTH 2026', W // 2, 2248, _load_font(22, bold=True), (254, 240, 138, 255))
    _draw_centered_text(draw, 'Peace  •  Love  •  Joy', W // 2, 2296, _load_font(22, bold=False, serif=True), (255, 255, 255, 235))
    _draw_star(draw, 300, 2296, 10, 4, (254, 240, 138, 255))
    _draw_star(draw, W - 300, 2296, 10, 4, (254, 240, 138, 255))

    return img


def build_frame_candy_cane():
    W, H = 900, 2400
    img = Image.new('RGBA', (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Diagonal peppermint red & white stripes across full background
    stripe_w = 56
    for x in range(-H, W + H, stripe_w * 2):
        draw.polygon([(x, 0), (x + stripe_w, 0), (x + stripe_w - H, H), (x - H, H)], fill=(210, 32, 39, 255))

    # Crisp snow-white inner card leaving candy-cane border visible around edges
    pad = 36
    draw.rounded_rectangle([pad, pad, W - pad, H - pad], radius=28, fill=(255, 253, 250, 255),
                           outline=(22, 101, 52, 255), width=6)

    # Snowflakes in clean decorative spots
    for sx, sy, sr in [(180, 846, 15), (450, 846, 14), (720, 846, 15),
                       (180, 1468, 15), (450, 1468, 14), (720, 1468, 15),
                       (275, 2305, 16), (625, 2305, 16)]:
        _draw_snowflake(draw, sx, sy, sr, (210, 32, 39, 90), width=2)

    # Header
    _draw_centered_text(draw, 'HO! HO! HO!', W // 2, 114, _load_font(56, bold=True, serif=True), (200, 26, 34, 255))
    _draw_centered_text(draw, 'CANDY CANE CHRISTMAS BOOTH', W // 2, 180, _load_font(24, bold=True), (22, 101, 52, 255))
    _draw_holly(draw, 118, 128, scale=1.15)
    _draw_holly(draw, W - 118, 128, scale=1.15)

    slots = [
        (80, 258, 820, 813),
        (80, 880, 820, 1435),
        (80, 1502, 820, 2057),
    ]
    _cut_photo_slots(img, slots, border_color=(210, 32, 39, 255), border_w=9, accent_color=(255, 255, 255, 255))

    # Footer
    _draw_christmas_tree(draw, 148, 2324, 155)
    _draw_christmas_tree(draw, W - 148, 2324, 155)
    _draw_centered_text(draw, 'MERRY CHRISTMAS', W // 2, 2180, _load_font(40, bold=True, serif=True), (200, 26, 34, 255))
    _draw_centered_text(draw, '2026 • SWEET HOLIDAYS', W // 2, 2238, _load_font(22, bold=True), (22, 101, 52, 255))

    return img


def build_style_thumbnails():
    os.makedirs(STYLE_DIR, exist_ok=True)
    styles = [
        ('classic_noel', 'Classic Noel', (175, 26, 34), (110, 14, 22), (253, 224, 71), 'tree'),
        ('snowy_wonderland', 'Snowy Glow', (224, 242, 254), (147, 197, 253), (255, 255, 255), 'snow'),
        ('cozy_fireplace', 'Cozy Warm', (180, 83, 9), (124, 45, 18), (254, 240, 138), 'bokeh'),
        ('candy_cane_pop', 'Candy Pop', (220, 38, 38), (255, 255, 255), (22, 163, 74), 'stripes'),
        ('pine_evergreen', 'Pine Holly', (20, 83, 45), (15, 58, 34), (220, 38, 38), 'tree'),
        ('vintage_christmas', 'Vintage Noel', (146, 64, 48), (87, 36, 31), (253, 230, 138), 'bokeh'),
        ('golden_eve', 'Golden Eve', (161, 98, 7), (120, 53, 15), (254, 249, 195), 'stars'),
        ('natural_snow', 'Natural Snow', (153, 27, 27), (22, 101, 52), (255, 255, 255), 'snow'),
    ]
    W, H = 320, 240
    for sid, label, c1, c2, accent, motif in styles:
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
                bx = rng.randint(20, W - 20)
                by = rng.randint(20, H - 20)
                br = rng.randint(8, 26)
                draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(*accent, rng.randint(40, 120)))
            if motif == 'stars':
                for _ in range(6):
                    _draw_star(draw, rng.randint(40, W - 40), rng.randint(35, H - 60), 16, 7, (*accent, 230))
        if motif in ('snow', 'tree', 'stripes'):
            for _ in range(10):
                _draw_snowflake(draw, rng.randint(24, W - 24), rng.randint(24, H - 24),
                                rng.randint(8, 18), (255, 255, 255, 170), width=2)
        if motif == 'tree':
            _draw_christmas_tree(draw, W // 2, H - 26, 155)
        elif motif == 'snow':
            _draw_snowflake(draw, W // 2, H // 2 - 10, 52, (255, 255, 255, 235), width=4)
        elif motif == 'bokeh':
            _draw_holly(draw, W // 2, H // 2 - 10, scale=1.5)
        elif motif == 'stars':
            _draw_star(draw, W // 2, H // 2 - 12, 48, 20, (254, 240, 138, 255))
        elif motif == 'stripes':
            _draw_holly(draw, W // 2, H // 2 - 6, scale=1.4)

        out = img.convert('RGB')
        out.save(os.path.join(STYLE_DIR, f'{sid}.jpg'), quality=92, optimize=True)


def main():
    os.makedirs(FRAME_DIR, exist_ok=True)
    frames = {
        '01_crimson_noel.png': build_frame_crimson_noel(),
        '02_snowy_white.png': build_frame_snowy_white(),
        '03_pine_garland.png': build_frame_pine_garland(),
        '04_candy_cane.png': build_frame_candy_cane(),
    }
    for fname, image in frames.items():
        path = os.path.join(FRAME_DIR, fname)
        image.save(path, format='PNG', optimize=True)
        print(f'Generated frame: {path} ({image.size[0]}x{image.size[1]})')

    build_style_thumbnails()
    print(f'Generated style thumbnails in: {STYLE_DIR}')


if __name__ == '__main__':
    main()
