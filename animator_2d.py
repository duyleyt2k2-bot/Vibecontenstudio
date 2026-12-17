import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageOps

W, H = 720, 1280
ASSETS_CHAR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "characters")

_SPRITE_CACHE = {}
_RIG_CACHE = {}
_WORLD_BG_CACHE = {}
_VOL_FX_CACHE = {}
_PAPER_BG_CACHE = None


def get_director_volumetric_fx(visual_style):
    """Pre-cached subtle volumetric rim light, golden/cool shaft & soft cinema vignette (matches Blockframe 3D depth!)."""
    if visual_style in _VOL_FX_CACHE:
        return _VOL_FX_CACHE[visual_style]
    from PIL import ImageFilter
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if visual_style != "stickman":
        shaft = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shaft, "RGBA")
        if visual_style == "noir_detective":
            sd.polygon([(70, 0), (240, 0), (540, H), (140, H)], fill=(255, 206, 128, 22))
        elif visual_style in ("cyber_samurai", "animal"):
            sd.polygon([(W, 0), (W - 220, 0), (140, H), (440, H)], fill=(255, 198, 218, 22))
        else:
            sd.polygon([(W, 0), (W - 210, 0), (160, H), (440, H)], fill=(210, 218, 255, 20))
        ov.alpha_composite(shaft.filter(ImageFilter.GaussianBlur(radius=24)))
        # Subtle cinema top/bottom depth vignette
        vdr = ImageDraw.Draw(ov, "RGBA")
        for i in range(6):
            al = int((6 - i) * 10)
            vdr.rectangle([0, i * 18, W, (i + 1) * 18], fill=(4, 6, 12, al))
            vdr.rectangle([0, H - (i + 1) * 18, W, H - i * 18], fill=(4, 6, 12, al))
    _VOL_FX_CACHE[visual_style] = ov
    return ov

CINEMA_2D_STYLES = ("nhan_vat_a", "stickman", "boxman", "clay", "animal", "noir_detective", "cyber_samurai")

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def ease_out(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3

def ease_in_out_sine(t):
    t = clamp(t, 0.0, 1.0)
    return 0.5 * (1.0 - math.cos(math.pi * t))

def spring_out(t):
    """Smooth damped settle curve (zero harsh jitter)."""
    t = clamp(t, 0.0, 1.0)
    if t >= 1.0:
        return 1.0
    return 1.0 - math.exp(-6.0 * t) * math.cos(t * 5.2)

def _auto_remove_solid_bg(im_rgba):
    """If user drops a Muse/AI image with a solid white/uniform background, cleanly flood-fill remove exterior background."""
    arr = np.array(im_rgba)
    h, w, _ = arr.shape
    if h < 16 or w < 16:
        return im_rgba
    # Check if 4 corners are already transparent
    corners = [arr[2, 2], arr[2, w - 3], arr[h - 3, 2], arr[h - 3, w - 3]]
    if all(int(c[3]) < 30 for c in corners):
        return im_rgba
    # Check if corners share a similar solid background color (white / studio backdrop)
    bg_rgb = np.mean([c[:3].astype(np.float32) for c in corners], axis=0)
    if max(float(np.linalg.norm(c[:3].astype(np.float32) - bg_rgb)) for c in corners) > 48.0:
        return im_rgba

    # Fast exterior BFS flood-fill (protects white eyes / white shirts INSIDE the character!)
    from collections import deque
    rgb = arr[:, :, :3].astype(np.float32)
    dist = np.linalg.norm(rgb - bg_rgb[None, None, :], axis=2)
    bg_like = dist < 38.0
    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        if bg_like[0, x]: visited[0, x] = True; q.append((0, x))
        if bg_like[h - 1, x]: visited[h - 1, x] = True; q.append((h - 1, x))
    for y in range(h):
        if bg_like[y, 0] and not visited[y, 0]: visited[y, 0] = True; q.append((y, 0))
        if bg_like[y, w - 1] and not visited[y, w - 1]: visited[y, w - 1] = True; q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and bg_like[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    out = arr.copy()
    out[visited, 3] = 0
    # Crop tightly around remaining character
    ys, xs = np.where(out[:, :, 3] > 20)
    if len(xs) > 10:
        pad = 6
        x0, y0 = max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad)
        x1, y1 = min(w, int(xs.max()) + pad + 1), min(h, int(ys.max()) + pad + 1)
        out = out[y0:y1, x0:x1]
    return Image.fromarray(out, mode="RGBA")


def _find_sprite_file(style, pose):
    folder = os.path.join(ASSETS_CHAR_DIR, style)
    if not os.path.isdir(folder):
        return None
    fallback_order = {
        "cry": ["cry", "sad", "shock", "talk"],
        "angry": ["angry", "mad", "shock", "talk"],
        "shock": ["shock", "talk"],
        "happy": ["happy", "talk"],
        "phone": ["phone", "talk"],
        "talk": ["talk", "happy", "shock"]
    }.get(pose, [pose, "talk"])
    exts = (".png", ".webp", ".jpg", ".jpeg")

    for name in fallback_order:
        for ext in exts:
            cand = os.path.join(folder, name + ext)
            if os.path.exists(cand):
                return cand
    # Last resort: pick the first image file user dropped into nhan_vat_a/
    for f in sorted(os.listdir(folder)):
        if f.lower().endswith(exts):
            return os.path.join(folder, f)
    return None


def load_sprite(style, pose):
    key = (style, pose)
    if key in _SPRITE_CACHE:
        return _SPRITE_CACHE[key]
    p = _find_sprite_file(style, pose)
    if not p and style == "nhan_vat_a":
        # Safe placeholder until user drops their own Muse images into assets/characters/nhan_vat_a/
        p = _find_sprite_file("boxman", pose)
    im = None
    if p and os.path.exists(p):
        im = Image.open(p).convert("RGBA")
        if style == "nhan_vat_a":
            im = _auto_remove_solid_bg(im)
    _SPRITE_CACHE[key] = im
    return im

def get_paper_room_base():
    global _PAPER_BG_CACHE
    if _PAPER_BG_CACHE is not None:
        return _PAPER_BG_CACHE

    rng = np.random.default_rng(42)
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    wall_noise = rng.integers(-6, 7, size=(860, W, 1))
    arr[:860, :, 0] = np.clip(244 + wall_noise[:, :, 0], 220, 255)
    arr[:860, :, 1] = np.clip(239 + wall_noise[:, :, 0], 215, 255)
    arr[:860, :, 2] = np.clip(226 + wall_noise[:, :, 0], 200, 255)
    arr[:860, :, 3] = 255

    floor_noise = rng.integers(-8, 9, size=(H - 860, W, 1))
    arr[860:, :, 0] = np.clip(218 + floor_noise[:, :, 0], 185, 240)
    arr[860:, :, 1] = np.clip(196 + floor_noise[:, :, 0], 165, 220)
    arr[860:, :, 2] = np.clip(160 + floor_noise[:, :, 0], 130, 190)
    arr[860:, :, 3] = 255

    im = Image.fromarray(arr, mode="RGBA")
    dr = ImageDraw.Draw(im)
    dr.line([0, 842, W, 844], fill=(42, 36, 32, 185), width=3)
    dr.line([0, 860, W, 860], fill=(32, 28, 24, 230), width=4)
    for y_plank in (915, 978, 1045, 1118, 1192):
        dr.line([0, y_plank, W, y_plank + 2], fill=(120, 96, 68, 145), width=2)
    for _ in range(28):
        gx = int(rng.integers(20, W - 70))
        gy = int(rng.integers(875, H - 30))
        gl = int(rng.integers(18, 52))
        dr.line([gx, gy, gx + gl, gy + int(rng.integers(-2, 3))], fill=(108, 86, 62, 130), width=2)
    dr.rectangle([0, 210, 44, 535], fill=(232, 238, 242, 200), outline=(42, 36, 32, 210), width=3)
    dr.line([0, 515, 52, 515], fill=(42, 36, 32, 210), width=3)
    dr.line([52, 515, 52, 538], fill=(42, 36, 32, 210), width=3)
    dr.line([0, 538, 52, 538], fill=(42, 36, 32, 210), width=3)
    _PAPER_BG_CACHE = im
    return im

def draw_hand_drawn_table(draw, x=485, y=675):
    top = [(x, y), (x + 235, y), (x + 255, y + 66), (x + 22, y + 66)]
    draw.polygon(top, fill=(138, 96, 66, 255), outline=(28, 22, 18, 245))
    draw.line([x, y, x + 235, y], fill=(28, 22, 18, 245), width=4)
    draw.line([x, y, x + 22, y + 66], fill=(28, 22, 18, 245), width=4)
    draw.polygon([(x + 22, y + 66), (x + 255, y + 66), (x + 255, y + 88), (x + 22, y + 88)], fill=(108, 72, 48, 255), outline=(28, 22, 18, 245))
    draw.polygon([(x, y), (x + 22, y + 66), (x + 22, y + 88), (x, y + 24)], fill=(92, 60, 40, 255), outline=(28, 22, 18, 245))
    draw.rectangle([x + 34, y + 88, x + 54, 888], fill=(102, 68, 46, 255), outline=(28, 22, 18, 245), width=3)
    draw.rectangle([x + 8, y + 26, x + 24, 868], fill=(82, 54, 36, 255), outline=(28, 22, 18, 245), width=3)

def draw_cinema_world_bg(draw, visual_style, action, t, pan_x=0.0):
    # Style-specific cinematic backgrounds with drifting parallax!
    if visual_style == "noir_detective":
        c_top, c_mid, c_bot = (8, 12, 24), (20, 28, 48), (10, 12, 18)
    elif visual_style == "cyber_samurai":
        c_top, c_mid, c_bot = (14, 8, 28), (58, 18, 46), (16, 10, 24)
    else:
        palettes = {
            "scroll_phone":  [(16, 14, 38), (40, 24, 72), (18, 16, 34)],
            "brain_trap":    [(30, 12, 34), (66, 20, 48), (18, 12, 26)],
            "eureka_reveal": [(14, 24, 48), (30, 50, 86), (14, 18, 34)],
            "versus_battle": [(24, 14, 34), (16, 26, 48), (12, 14, 28)],
            "office_laptop": [(14, 22, 42), (26, 44, 72), (14, 18, 32)],
            "steps_climb":   [(14, 18, 44), (40, 28, 74), (16, 24, 44)],
            "brain_charge":  [(14, 26, 48), (50, 30, 72), (20, 32, 52)],
            "save_celebrate":[(20, 16, 48), (58, 24, 70), (16, 14, 34)]
        }
        c_top, c_mid, c_bot = palettes.get(action, palettes["eureka_reveal"])

    bands = 24
    bh = H // bands + 1
    for i in range(bands):
        u = i / float(bands - 1)
        if u < 0.55:
            k = u / 0.55
            r = int(c_top[0] * (1 - k) + c_mid[0] * k)
            g = int(c_top[1] * (1 - k) + c_mid[1] * k)
            b = int(c_top[2] * (1 - k) + c_mid[2] * k)
        else:
            k = (u - 0.55) / 0.45
            r = int(c_mid[0] * (1 - k) + c_bot[0] * k)
            g = int(c_mid[1] * (1 - k) + c_bot[1] * k)
            b = int(c_mid[2] * (1 - k) + c_bot[2] * k)
        draw.rectangle([0, i * bh, W, (i + 1) * bh], fill=(r, g, b, 255))

    px = int(pan_x * 0.45)

    if action == "versus_battle":
        draw.polygon([(0, 130), (W // 2 + 24, 130), (W // 2 - 24, 960), (0, 960)], fill=(68, 18, 38, 210))
        draw.polygon([(W // 2 + 24, 130), (W, 130), (W, 960), (W // 2 - 24, 960)], fill=(12, 58, 50, 210))
        draw.line([W // 2 + 24, 130, W // 2 - 24, 960], fill=(255, 255, 255, 200), width=5)
        draw.rectangle([0, 885, W, H], fill=(12, 14, 28, 255))
        return

    if visual_style == "noir_detective":
        # Hollywood Film-Noir city skyline + warm streetlamp volumetric beam!
        for bx, bw, bh_b in [(20, 95, 390), (125, 110, 480), (255, 85, 340), (360, 125, 510), (505, 95, 420), (615, 115, 460)]:
            draw.rectangle([bx + px, 875 - bh_b, bx + bw + px, 875], fill=(14, 18, 30, 235))
            for wy in range(875 - bh_b + 28, 845, 44):
                for wx in range(bx + 16 + px, bx + bw - 18 + px, 28):
                    if (wx + wy) % 3 == 0:
                        draw.rectangle([wx, wy, wx + 12, wy + 18], fill=(255, 204, 110, 125))
        # Volumetric amber streetlamp cone from upper-left
        draw.polygon([(95 + px, 150), (155 + px, 150), (490 + px, 900), (-30 + px, 900)], fill=(255, 194, 98, 34))
        draw.ellipse([75 + px, 130, 175 + px, 230], fill=(255, 224, 148, 72))
        draw.rectangle([0, 875, W, H], fill=(12, 15, 24, 255))
        draw.line([0, 875, W, 875], fill=(255, 198, 102, 145), width=3)
        # 3D Perspective wet street reflections converging to horizon!
        for k in range(-4, 5):
            draw.line([W // 2 + k * 42, 875, W // 2 + k * 210, H], fill=(255, 198, 118, 34), width=2)

    elif visual_style == "cyber_samurai" or action in ("steps_climb", "brain_charge", "save_celebrate"):
        # Theatrical Japanese Full Moon + Snow-Capped Mount Fuji + Red Torii Silhouette!
        mx = W // 2 + px
        draw.ellipse([mx - 155, 215, mx + 155, 525], fill=(255, 130, 178, 52))
        draw.ellipse([mx - 92, 278, mx + 92, 462], fill=(255, 238, 222, 210))
        # Mount Fuji
        draw.polygon([(40 + px, 885), (325 + px, 540), (395 + px, 540), (690 + px, 885)], fill=(34, 20, 56, 235))
        draw.polygon([(325 + px, 540), (395 + px, 540), (446 + px, 608), (392 + px, 594), (360 + px, 618), (322 + px, 592), (278 + px, 610)], fill=(255, 238, 248, 220))
        # Torii Gate silhouette on right lake shore
        tx = 525 + px
        draw.rectangle([tx, 710, tx + 150, 724], fill=(196, 38, 72, 225))
        draw.rectangle([tx + 16, 738, tx + 134, 748], fill=(168, 32, 62, 225))
        draw.rectangle([tx + 28, 724, tx + 42, 885], fill=(154, 28, 56, 225))
        draw.rectangle([tx + 108, 724, tx + 122, 885], fill=(154, 28, 56, 225))
        # Drifting twilight clouds
        for k in range(3):
            cx_c = int((t * (28 + k * 10) + k * 250) % (W + 240)) - 120
            draw.rounded_rectangle([cx_c, 210 + k * 80, cx_c + 185, 244 + k * 80], radius=17, fill=(255, 198, 224, 52))
        draw.rectangle([0, 885, W, H], fill=(18, 16, 36, 255))
        draw.line([0, 885, W, 885], fill=(255, 138, 188, 165), width=3)
        # 3D Perspective lake/stone depth lines converging to horizon!
        for k in range(-4, 5):
            draw.line([W // 2 + k * 46, 885, W // 2 + k * 220, H], fill=(255, 158, 206, 32), width=2)

    else:
        # Cinematic Studio Depth: soft backlight halo + 3D perspective floor depth!
        draw.ellipse([80 + px, 230, W - 80 + px, 820], fill=(175, 148, 255, 34))
        draw.ellipse([160 + px, 320, W - 160 + px, 740], fill=(255, 208, 228, 28))
        draw.rectangle([0, 875, W, H], fill=(18, 16, 34, 255))
        draw.line([0, 875, W, 875], fill=(158, 136, 255, 125), width=3)
        for k in range(-4, 5):
            draw.line([W // 2 + k * 44, 875, W // 2 + k * 215, H], fill=(140, 122, 235, 34), width=2)
        draw.line([0, 875, W, 875], fill=(124, 92, 255, 165), width=3)

# Foreground Depth Layer (passes IN FRONT of character at 1.6x parallax speed for true 3D cinema look!)
def draw_foreground_cinema_fx(draw, visual_style, t, shot_progress, is_closeup):
    if visual_style == "noir_detective":
        # Cinematic diagonal neon-lit rain streaks + bokeh orbs!
        for k in range(28):
            rx = int((k * 73 - t * 320) % (W + 140)) - 70
            ry = int((k * 131 + t * 920) % (H + 140)) - 70
            draw.line([rx, ry, rx - 14, ry + 42], fill=(180, 220, 255, 72), width=2)
        for k in range(6):
            bx = int((k * 145 + math.sin(t * 0.8 + k) * 40) % W)
            by = int((k * 210 + t * 28) % 980)
            col = (255, 198, 92, 42) if k % 2 == 0 else (72, 212, 255, 38)
            draw.ellipse([bx - 22, by - 22, bx + 22, by + 22], fill=col)

    elif visual_style != "stickman" and visual_style not in ("cyber_samurai", "animal"):
        # Subtle cinema dust motes only (falling petals/leaves removed for clean cinema look)
        for k in range(10):
            dx = int((k * 107 + math.sin(t * 1.1 + k) * 48) % W)
            dy = int((H - ((k * 149 + t * 48) % H)))
            r = 3 + (k % 2) * 2
            draw.ellipse([dx - r, dy - r, dx + r, dy + r], fill=(255, 220, 240, 48))

    # Dramatic subtle Cinema Letterbox bars when camera pushes into Close-Up!
    bar_h = int(26 * ease_out(shot_progress * 2.5)) if is_closeup else 10
    if visual_style != "stickman" and bar_h > 0:
        draw.rectangle([0, 0, W, bar_h], fill=(4, 5, 10, 225))
        draw.rectangle([0, H - bar_h, W, H], fill=(4, 5, 10, 225))

def pick_action_for_scene(sc, sub_beat=0):
    sc_type = sc.get("type", "context")
    txt = f"{sc.get('title','')} {sc.get('spoken','')} {sc.get('body','')}".lower()
    if sc_type == "chart":
        return "versus_battle"
    if sc_type == "steps":
        return "steps_climb"
    if sc_type == "verdict":
        return "save_celebrate"
    if any(k in txt for k in ("phone", "scroll", "dopamine", "tiktok", "notification", "scam", "text", "social")):
        return ["scroll_phone", "brain_trap", "eureka_reveal"][sub_beat % 3]
    if any(k in txt for k in ("money", "dollar", "salary", "ai", "laptop", "work", "office", "workflow", "business", "brand", "hr", "boss")):
        return ["office_laptop", "eureka_reveal", "brain_trap"][sub_beat % 3]
    if any(k in txt for k in ("sleep", "tired", "morning", "health", "focus", "habit", "workout", "posture", "stress", "burnout", "stoic", "samurai", "discipline")):
        return ["brain_charge", "eureka_reveal", "scroll_phone"][sub_beat % 3]
    if sc_type == "focal":
        return ["scroll_phone", "eureka_reveal", "brain_trap"][sub_beat % 3]
    return ["eureka_reveal", "brain_trap", "office_laptop"][sub_beat % 3]

def _part_from_bool_mask(src_arr, mask_bool, blur_radius=2.0):
    """Extract a body part cleanly using an exact exclusive boolean mask + subtle anti-aliased edge."""
    h, w, _ = src_arr.shape
    mask_2d = np.broadcast_to(mask_bool, (h, w))
    ys, xs = np.where(mask_2d & (src_arr[:, :, 3] > 8))
    if len(xs) < 4:
        return None
    pad = 4
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(w, int(xs.max()) + pad + 1)
    y1 = min(h, int(ys.max()) + pad + 1)

    sub = src_arr[y0:y1, x0:x1].copy()
    m_sub = (mask_2d[y0:y1, x0:x1].astype(np.uint8) * 255)
    m_im = Image.fromarray(m_sub, mode="L")
    if blur_radius > 0:
        from PIL import ImageFilter
        m_im = m_im.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    mf = np.array(m_im, dtype=np.float32) / 255.0
    sub[:, :, 3] = np.clip(sub[:, :, 3].astype(np.float32) * mf, 0, 255).astype(np.uint8)
    return {
        "img": Image.fromarray(sub, mode="RGBA"),
        "x0": x0,
        "y0": y0,
        "w": x1 - x0,
        "h": y1 - y0
    }


def _poly_mask(h, w, norm_pts):
    m = Image.new("L", (w, h), 0)
    pts = [(int(round(px * w)), int(round(py * h))) for px, py in norm_pts]
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return np.array(m) > 127


def _circle_mask(h, w, cx_f, cy_f, r_f):
    yy, xx = np.ogrid[:h, :w]
    cx, cy, r = cx_f * w, cy_f * h, r_f * min(w, h)
    return (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r


def _build_exclusive_masks(style, pose, h, w):
    """Build pixel-accurate exclusive body part masks so ears/hands NEVER duplicate onto adjacent limbs!"""
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    if style == "clay" and pose == "talk":
        # Measured directly from clay/talk.png anatomy grid:
        # Left arm (pointing finger): cleanly separated from left ear (x>=0.28) and torso (x>=0.36)
        l_arm = _poly_mask(h, w, [(0.00, 0.18), (0.265, 0.18), (0.275, 0.36), (0.375, 0.39), (0.375, 0.59), (0.00, 0.59)])
        # Right arm (hanging on viewer's right): cleanly separated from right trouser leg (x<=0.795)
        r_arm = _poly_mask(h, w, [(0.792, 0.385), (1.00, 0.385), (1.00, 0.86), (0.792, 0.86)])
        # Head (beanie + face + both ears, excluding pointing hand)
        head = (yy <= 0.395) & (xx >= 0.268) & (~l_arm)
        # Legs (excluding right hand hanging beside thigh!)
        l_leg = (yy >= 0.642) & (xx <= 0.575) & (~r_arm)
        r_leg = (yy >= 0.642) & (xx >= 0.562) & (~r_arm)
        # Torso (sweater center, plus tiny soft shoulder caps under arms so shoulder pivots never crack!)
        torso = (yy >= 0.368) & (yy <= 0.668) & (~head) & (~l_arm) & (~r_arm)
        torso = torso | (_circle_mask(h, w, 0.365, 0.455, 0.08) & (yy >= 0.39)) | (_circle_mask(h, w, 0.785, 0.455, 0.08) & (yy >= 0.39))
        return {
            "has_arms": True,
            "neck": (0.56, 0.385),
            "waist": (0.57, 0.652),
            "l_shoulder": (0.365, 0.450),
            "r_shoulder": (0.788, 0.448),
            "l_hip": (0.47, 0.662),
            "r_hip": (0.67, 0.662),
            "masks": {"head": head, "torso": torso, "l_arm": l_arm, "r_arm": r_arm, "l_leg": l_leg, "r_leg": r_leg},
            "face_fx": {
                "skin": (218, 152, 108, 255),
                "l_eye": (0.472, 0.222, 0.056),
                "r_eye": (0.668, 0.222, 0.056),
                "mouth": (0.565, 0.312, 0.062)
            }
        }

    if style == "clay" and pose == "happy":
        # Measured directly from clay/happy.png anatomy grid:
        # Both raised arms cleanly clear of ears (ears are inside x=0.28..0.725!)
        l_arm = _poly_mask(h, w, [(0.00, 0.06), (0.265, 0.06), (0.282, 0.285), (0.365, 0.375), (0.345, 0.495), (0.00, 0.495)])
        r_arm = _poly_mask(h, w, [(0.735, 0.06), (1.00, 0.06), (1.00, 0.495), (0.655, 0.495), (0.635, 0.375), (0.718, 0.285)])
        head = (yy <= 0.378) & (xx >= 0.275) & (xx <= 0.728) & (~l_arm) & (~r_arm)
        l_leg = (yy >= 0.630) & (xx <= 0.505)
        r_leg = (yy >= 0.630) & (xx >= 0.495)
        torso = (yy >= 0.352) & (yy <= 0.650) & (xx >= 0.295) & (xx <= 0.705) & (~head) & (~l_arm) & (~r_arm)
        torso = torso | _circle_mask(h, w, 0.355, 0.425, 0.065) | _circle_mask(h, w, 0.645, 0.425, 0.065)
        return {
            "has_arms": True,
            "neck": (0.50, 0.372),
            "waist": (0.50, 0.638),
            "l_shoulder": (0.352, 0.422),
            "r_shoulder": (0.648, 0.422),
            "l_hip": (0.415, 0.648),
            "r_hip": (0.585, 0.648),
            "masks": {"head": head, "torso": torso, "l_arm": l_arm, "r_arm": r_arm, "l_leg": l_leg, "r_leg": r_leg},
            "face_fx": {
                "skin": (218, 152, 108, 255),
                "l_eye": (0.432, 0.205, 0.044),
                "r_eye": (0.578, 0.205, 0.044),
                "mouth": None
            }
        }

    # Universal clean 4-joint exclusive segmentation (Head + Upper Body + Left Leg + Right Leg)
    neck_y = 0.382 if style == "clay" else 0.345
    waist_y = 0.648 if style == "clay" else 0.638
    head = (yy <= neck_y + 0.012)
    torso = (yy >= neck_y - 0.012) & (yy <= waist_y + 0.018)
    l_leg = (yy >= waist_y - 0.008) & (xx <= 0.508)
    r_leg = (yy >= waist_y - 0.008) & (xx >= 0.492)
    return {
        "has_arms": False,
        "neck": (0.50, neck_y),
        "waist": (0.50, waist_y),
        "l_hip": (0.40, waist_y + 0.01),
        "r_hip": (0.60, waist_y + 0.01),
        "masks": {"head": head, "torso": torso, "l_leg": l_leg, "r_leg": r_leg},
        "face_fx": None
    }


def get_articulated_rig(style, pose, flip=False):
    key = (style, pose, bool(flip))
    if key in _RIG_CACHE:
        return _RIG_CACHE[key]
    sp = load_sprite(style, pose)
    if sp is None:
        return None
    src = ImageOps.mirror(sp) if flip else sp
    arr = np.array(src)
    h, w, _ = arr.shape
    spec = _build_exclusive_masks(style, pose, h, w)

    def fx(v):
        return (1.0 - v) if flip else v

    def maybe_flip_mask(m):
        return np.fliplr(m) if flip else m

    masks = spec["masks"]
    rig = {
        "w": w,
        "h": h,
        "has_arms": spec["has_arms"],
        "neck": (fx(spec["neck"][0]) * w, spec["neck"][1] * h),
        "waist": (fx(spec["waist"][0]) * w, spec["waist"][1] * h),
        "l_hip": (fx(spec["l_hip"][0]) * w, spec["l_hip"][1] * h),
        "r_hip": (fx(spec["r_hip"][0]) * w, spec["r_hip"][1] * h),
        "head": _part_from_bool_mask(arr, maybe_flip_mask(masks["head"]), blur_radius=1.5),
        "torso": _part_from_bool_mask(arr, maybe_flip_mask(masks["torso"]), blur_radius=1.8),
        "l_leg": _part_from_bool_mask(arr, maybe_flip_mask(masks["l_leg"]), blur_radius=1.5),
        "r_leg": _part_from_bool_mask(arr, maybe_flip_mask(masks["r_leg"]), blur_radius=1.5),
        "face_fx": None
    }

    if spec["has_arms"]:
        rig["l_shoulder"] = (fx(spec["l_shoulder"][0]) * w, spec["l_shoulder"][1] * h)
        rig["r_shoulder"] = (fx(spec["r_shoulder"][0]) * w, spec["r_shoulder"][1] * h)
        rig["l_arm"] = _part_from_bool_mask(arr, maybe_flip_mask(masks["l_arm"]), blur_radius=1.8)
        rig["r_arm"] = _part_from_bool_mask(arr, maybe_flip_mask(masks["r_arm"]), blur_radius=1.8)

    if spec.get("face_fx"):
        ff = spec["face_fx"]
        rig["face_fx"] = {
            "skin": ff["skin"],
            "l_eye": (fx(ff["l_eye"][0]) * w, ff["l_eye"][1] * h, ff["l_eye"][2] * w),
            "r_eye": (fx(ff["r_eye"][0]) * w, ff["r_eye"][1] * h, ff["r_eye"][2] * w),
            "mouth": (fx(ff["mouth"][0]) * w, ff["mouth"][1] * h, ff["mouth"][2] * w) if ff.get("mouth") else None
        }

    _RIG_CACHE[key] = rig
    return rig


def _rot_vec(dx, dy, angle_deg):
    # PIL rotate(angle_deg) rotates counter-clockwise on screen (x right, y down)
    rad = math.radians(-angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    return dx * ca - dy * sa, dx * sa + dy * ca


def _paste_part_at_pivot(canvas, part, pivot_src_xy, target_world_xy, angle_deg, scale_x, scale_y, extra_draw_fn=None):
    if part is None:
        return
    im = part["img"]
    if extra_draw_fn is not None:
        im = im.copy()
        extra_draw_fn(im, part["x0"], part["y0"])

    nw = max(4, int(round(part["w"] * scale_x)))
    nh = max(4, int(round(part["h"] * scale_y)))
    scaled = im.resize((nw, nh), Image.Resampling.BILINEAR)

    # Pivot offset relative to center of the scaled part
    px_local = (pivot_src_xy[0] - part["x0"]) * scale_x
    py_local = (pivot_src_xy[1] - part["y0"]) * scale_y
    dx_c = px_local - nw * 0.5
    dy_c = py_local - nh * 0.5

    if abs(angle_deg) > 0.05:
        rotated = scaled.rotate(angle_deg, resample=Image.Resampling.BILINEAR, expand=True)
        rdx, rdy = _rot_vec(dx_c, dy_c, angle_deg)
    else:
        rotated = scaled
        rdx, rdy = dx_c, dy_c

    rw, rh = rotated.size
    paste_x = int(round(target_world_xy[0] - (rw * 0.5 + rdx)))
    paste_y = int(round(target_world_xy[1] - (rh * 0.5 + rdy)))
    canvas.alpha_composite(rotated, dest=(paste_x, paste_y))


# Director-Guided Articulated Actor (7 Realism Rules: Grounded weight, subtle breath, purposeful motion!)
def paste_animated_sprite(canvas, style, pose, cx, foot_y, target_h, t, talk_amp, flip=False, jump_mode=False, is_paper=False, shot_local_t=1.0, slide_dir=0, walk_cycle=False):
    rig = get_articulated_rig(style, pose, flip=flip)
    if rig is None:
        return

    anim_t = t
    base_scale = target_h / float(rig["h"])

    # Director Rule 1 & 4: Grounded gravity, natural breathing (~16/min), subtle purposeful weight shift (ZERO cartoon bounce!)
    walk_phase = anim_t * 3.4
    breathe = math.sin(anim_t * 1.7) * 0.010
    weight_shift_x = math.sin(anim_t * 0.65) * (target_h * 0.011)
    walk_bob = abs(math.sin(walk_phase)) * (target_h * 0.012) if walk_cycle else 0.0
    # Gentle composed celebratory lift only (NO frantic pogo-stick jumping!)
    jump_y = (math.sin(anim_t * 2.2) * 0.5 + 0.5) * (target_h * 0.022) if jump_mode else 0.0
    breath_y = math.sin(anim_t * 1.7) * (target_h * 0.005)

    amp = clamp(talk_amp, 0.0, 1.0)
    dir_sign = -1.0 if flip else 1.0

    # Pelvis / waist root grounded smoothly in world space
    root_x = cx + weight_shift_x
    waist_from_feet = (rig["h"] - rig["waist"][1]) * base_scale
    root_y = foot_y - waist_from_feet - jump_y - walk_bob - breath_y

    # Soft 2-layer grounded contact shadow + subtle 3D rim backlight behind actor
    dr = ImageDraw.Draw(canvas)
    sh_scale = clamp(1.0 - (jump_y + walk_bob) / max(1.0, target_h * 0.45), 0.72, 1.0)
    sh_rx = int(rig["w"] * base_scale * 0.36 * sh_scale)
    sh_ry = max(8, int(13 * sh_scale))
    if is_paper:
        dr.ellipse([int(root_x - sh_rx), int(foot_y - sh_ry), int(root_x + sh_rx), int(foot_y + sh_ry)], fill=(60, 50, 40, 58))
    else:
        dr.ellipse([int(root_x - sh_rx * 1.15), int(foot_y - sh_ry * 1.15), int(root_x + sh_rx * 1.15), int(foot_y + sh_ry * 1.15)], fill=(4, 6, 16, 62))
        dr.ellipse([int(root_x - sh_rx * 0.8), int(foot_y - sh_ry * 0.8), int(root_x + sh_rx * 0.8), int(foot_y + sh_ry * 0.8)], fill=(4, 6, 16, 108))

    # Calm expressive torso lean + EMOTION ACTING ENGINE (cry / angry / shock / happy / talk!)
    is_cry = (pose == "cry")
    is_angry = (pose == "angry")
    is_shock = (pose == "shock")

    if is_cry:
        # Subtle sobbing shoulder tremble + slightly slumped posture
        sob = math.sin(anim_t * 5.2) * 0.65
        torso_ang = (-2.6 + sob) * dir_sign
        breath_y = math.sin(anim_t * 2.6) * (target_h * 0.008) - (target_h * 0.012)
        root_y = foot_y - waist_from_feet - walk_bob - breath_y
    elif is_angry:
        # Forward assertive lean + tense breathing
        torso_ang = (3.4 + math.sin(anim_t * 3.2) * 1.1 + amp * 1.6) * dir_sign
    elif is_shock:
        # Subtle initial recoil settled smoothly by gravity
        recoil = (1.0 - ease_out(clamp(shot_local_t / 0.55, 0.0, 1.0))) * 3.8
        torso_ang = (-1.6 - recoil) * dir_sign
    else:
        torso_ang = (math.sin(anim_t * 0.85) * 1.45 + (amp - 0.22) * 1.65) * dir_sign

    torso_sy = base_scale * (1.0 + breathe + amp * 0.007)
    torso_sx = base_scale * (1.0 - breathe * 0.3)

    # Physically grounded legs (natural stride ONLY when walking; steady stance when speaking!)
    if walk_cycle:
        stride = math.sin(walk_phase) * 8.5
        l_leg_ang = stride
        r_leg_ang = -stride
    else:
        sway_leg = math.sin(anim_t * 0.65) * 1.1
        l_leg_ang = sway_leg
        r_leg_ang = sway_leg * 0.85

    def world_from_waist(pt_src, use_torso_rot=False):
        dx = (pt_src[0] - rig["waist"][0]) * (torso_sx if use_torso_rot else base_scale)
        dy = (pt_src[1] - rig["waist"][1]) * (torso_sy if use_torso_rot else base_scale)
        if use_torso_rot:
            dx, dy = _rot_vec(dx, dy, torso_ang)
        return (root_x + dx, root_y + dy)

    l_hip_w = world_from_waist(rig["l_hip"], False)
    r_hip_w = world_from_waist(rig["r_hip"], False)
    neck_w = world_from_waist(rig["neck"], True)

    # 1) Legs
    _paste_part_at_pivot(canvas, rig["l_leg"], rig["l_hip"], l_hip_w, l_leg_ang, base_scale, base_scale)
    _paste_part_at_pivot(canvas, rig["r_leg"], rig["r_hip"], r_hip_w, r_leg_ang, base_scale, base_scale)

    # 2) Back Arm (deliberate, weighted, calm cinema acting!)
    if rig["has_arms"]:
        l_sh_w = world_from_waist(rig["l_shoulder"], True)
        r_sh_w = world_from_waist(rig["r_shoulder"], True)
        if pose == "happy":
            l_arm_ang = torso_ang + math.sin(anim_t * 2.2) * 6.5 + 2.0
            r_arm_ang = torso_ang - math.sin(anim_t * 2.2 + 0.3) * 6.5 - 2.0
        else:
            l_arm_ang = torso_ang + (math.sin(anim_t * 1.35 - 0.35) * 4.8 + amp * 6.8) * dir_sign
            r_arm_ang = torso_ang + (math.sin(anim_t * 1.0 + 0.8) * 3.8 - amp * 2.5) * dir_sign

        _paste_part_at_pivot(canvas, rig["r_arm"], rig["r_shoulder"], r_sh_w, r_arm_ang, torso_sx, torso_sy)

    # 3) Torso
    _paste_part_at_pivot(canvas, rig["torso"], rig["waist"], (root_x, root_y), torso_ang, torso_sx, torso_sy)

    # 4) Front Gesturing Arm
    if rig["has_arms"]:
        _paste_part_at_pivot(canvas, rig["l_arm"], rig["l_shoulder"], l_sh_w, l_arm_ang, torso_sx, torso_sy)

    # 5) Articulated Head (emotion-driven posture: bow down on cry, tense forward on angry, subtle nod on talk!)
    if is_cry:
        head_ang = torso_ang * 0.7 - (5.8 + math.sin(anim_t * 2.6) * 1.6) * dir_sign
    elif is_angry:
        head_ang = torso_ang * 0.8 + (2.5 + math.sin(anim_t * 4.0) * 1.2) * dir_sign
    else:
        head_ang = torso_ang * 0.65 + (math.sin(anim_t * 1.15 - 0.35) * 2.4 + (amp - 0.2) * 2.2) * dir_sign

    face_fn = None
    if rig.get("face_fx"):
        ff = rig["face_fx"]
        # Natural blink every 3.6s (smooth 0.14s blink curve)
        blink_cycle = anim_t % 3.6
        blink_amt = math.sin(((blink_cycle - 3.42) / 0.14) * math.pi) if 3.42 <= blink_cycle <= 3.56 else 0.0
        mouth_open = clamp((amp - 0.12) * 1.15, 0.0, 1.0)

        def _draw_face_life(head_im, x0, y0):
            hdr = ImageDraw.Draw(head_im)
            if blink_amt > 0.08:
                for ek in ("l_eye", "r_eye"):
                    ex, ey, er = ff[ek]
                    lx, ly = ex - x0, ey - y0
                    lid_h = er * 2.15 * blink_amt
                    hdr.ellipse([lx - er * 1.08, ly - er * 1.05, lx + er * 1.08, ly - er * 1.05 + lid_h], fill=ff["skin"])
                    hdr.arc([lx - er * 0.95, ly - er * 0.4, lx + er * 0.95, ly + er * 0.85], 15, 165, fill=(75, 42, 24, 210), width=2)
            if mouth_open > 0.10 and ff.get("mouth"):
                mx, my, mr = ff["mouth"]
                lmx, lmy = mx - x0, my - y0
                oh = max(2.0, mr * 0.72 * mouth_open)
                ow = mr * (0.68 + 0.18 * mouth_open)
                hdr.ellipse([lmx - ow, lmy - oh * 0.35, lmx + ow, lmy + oh], fill=(82, 26, 22, 225), outline=(145, 76, 54, 180), width=1)

        face_fn = _draw_face_life

    _paste_part_at_pivot(canvas, rig["head"], rig["neck"], neck_w, head_ang, base_scale, base_scale, extra_draw_fn=face_fn)

    # 6) Emotion-driven visual cues (physical falling teardrops for "cry", subtle warm tension aura for "angry")
    if is_cry:
        # Cool melancholic mist + physically accelerating falling teardrops from both eyes!
        head_top_y = neck_w[1] - rig["neck"][1] * base_scale
        eye_y = head_top_y + rig["neck"][1] * base_scale * 0.58
        eye_span = rig["w"] * base_scale * 0.14
        tear_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        tdr = ImageDraw.Draw(tear_ov, "RGBA")
        for side_i, side in enumerate((-1, 1)):
            for drop_k in range(2):
                # Physical gravity drop cycle (u in 0..1 -> y = y0 + g*u^2)
                u = (anim_t * 0.65 + side_i * 0.32 + drop_k * 0.5) % 1.0
                tx = int(neck_w[0] + side * eye_span + math.sin(u * 4.0) * 2.0)
                ty = int(eye_y + (u * u) * (target_h * 0.34))
                al = int(math.sin(u * math.pi) * 215)
                if al > 12:
                    r_w = 5
                    r_h = 8
                    tdr.polygon([(tx, ty - r_h - 3), (tx - r_w, ty), (tx + r_w, ty)], fill=(140, 215, 255, al))
                    tdr.ellipse([tx - r_w, ty - r_w, tx + r_w, ty + r_w], fill=(165, 230, 255, al))
                    tdr.ellipse([tx - 2, ty - 2, tx + 1, ty + 1], fill=(255, 255, 255, min(240, al + 30)))
        canvas.alpha_composite(tear_ov)
    elif is_angry:
        # Subtle dramatic crimson rim tension pulse near head/shoulders
        ang_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        adr = ImageDraw.Draw(ang_ov, "RGBA")
        pulse = 0.6 + 0.4 * math.sin(anim_t * 4.5)
        al = int(42 * pulse)
        ax, ay = int(neck_w[0]), int(neck_w[1] - target_h * 0.12)
        adr.ellipse([ax - 135, ay - 135, ax + 135, ay + 135], fill=(255, 68, 72, al))
        canvas.alpha_composite(ang_ov)

def draw_clean_wrapped_title(draw, title, font, is_paper=False):
    words = str(title or "").upper().split()
    lines, cur = [], ""
    max_w = W - 76
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textbbox((0, 0), test, font=font)[2] <= max_w:
            cur = test
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)

    y = 112
    for ln in lines[:2]:
        tw = draw.textbbox((0, 0), ln, font=font)[2]
        x = max(36, (W - tw) // 2)
        if is_paper:
            draw.text((x + 2, y + 2), ln, font=font, fill=(255, 255, 255, 200))
            draw.text((x, y), ln, font=font, fill=(26, 22, 20, 255))
        else:
            draw.text((x + 3, y + 3), ln, font=font, fill=(0, 0, 0, 225))
            draw.text((x, y), ln, font=font, fill=(255, 255, 255, 255))
        y += 46

# Sub-pixel Smooth Virtual Film Camera (AFFINE BICUBIC — ZERO pixel-stepping jitter!)
def apply_cinema_camera(stage_img, cam_zoom, cam_cx, cam_cy, handheld_x, handheld_y):
    if cam_zoom <= 1.002 and abs(handheld_x) < 0.2 and abs(handheld_y) < 0.2:
        return stage_img
    inv_z = 1.0 / max(1.0, cam_zoom)
    cw = W * inv_z
    ch = H * inv_z
    x0 = clamp(cam_cx - cw * 0.5 + handheld_x, 0.0, max(0.0, W - cw))
    y0 = clamp(cam_cy - ch * 0.5 + handheld_y, 0.0, max(0.0, H - ch))
    return stage_img.transform(
        (W, H),
        Image.Transform.AFFINE,
        (inv_z, 0.0, x0, 0.0, inv_z, y0),
        resample=Image.Resampling.BILINEAR
    )

# =========================================================================
# CINEMA ANIMATION ENGINE v10 (SMOOTH 6-JOINT FK ACTOR + SUB-PIXEL DOLLY!)
# =========================================================================
def render_2d_action_frame(visual_style, sc, p, local_t, total_t, total_sec, meta, thumb_img, channel_handle, talk_amp, fonts):
    F_HOOK, F_TITLE, F_STEP, F_NUM, F_SMALL, F_BADGE, F_TINY = fonts

    # Continuous scene-long smooth cinema shot (NEVER abruptly resets every 1.85s!)
    has_override = bool(sc.get("overrideAction") or sc.get("overrideShot") or sc.get("overridePose"))
    if has_override:
        shot_idx = 0
        shot_local_t = local_t
        shot_p = ease_in_out_sine(p)
    else:
        SHOT_LEN = 4.2
        shot_idx = int(local_t // SHOT_LEN)
        shot_local_t = local_t - shot_idx * SHOT_LEN
        shot_p = ease_in_out_sine(clamp(shot_local_t / SHOT_LEN, 0.0, 1.0))

    action = sc.get("overrideAction") or sc.get("action") or pick_action_for_scene(sc, shot_idx)
    override_pose = sc.get("overridePose") or sc.get("pose") or ""
    override_shot = sc.get("overrideShot") or sc.get("cameraShot") or ""
    is_paper = (visual_style == "stickman")

    # Silky-smooth Director Virtual Dolly Camera (ZERO shake, purposeful push-in!)
    shot_map = {"wide": 0, "closeup": 1, "track": 2, "hero": 3}
    shot_kind = shot_map[override_shot] if override_shot in shot_map else (shot_idx % 4)
    is_closeup = (shot_kind in (1, 3)) and (action not in ("versus_battle", "steps_climb"))
    pan_x = 0.0
    handheld_x = 0.0
    handheld_y = 0.0

    if action in ("versus_battle", "steps_climb"):
        cam_zoom = 1.01 + shot_p * 0.045
        cam_cx, cam_cy = W * 0.5, H * 0.5
    elif shot_kind == 0:  # Wide Establishing Smooth Dolly Push-In
        cam_zoom = 1.01 + shot_p * 0.06
        cam_cx, cam_cy = W * 0.50, H * 0.50
    elif shot_kind == 1:  # Calm Medium Close-Up on Actor
        cam_zoom = 1.15 + shot_p * 0.065
        cam_cx, cam_cy = 290.0, 560.0
    elif shot_kind == 2:  # Gentle Lateral Tracking Shot
        cam_zoom = 1.06 + shot_p * 0.045
        cam_cx, cam_cy = 340.0 + shot_p * 28.0, 540.0
    else:                 # Composed Hero Push-In
        cam_zoom = 1.16 + shot_p * 0.07
        cam_cx, cam_cy = 295.0, 540.0

    # LAYER 1: World Background (pre-cached once per style+action for 4x speed!)
    if is_paper and action != "versus_battle":
        stage = get_paper_room_base().copy()
        draw = ImageDraw.Draw(stage)
    else:
        bg_key = (visual_style, action)
        cached_bg = _WORLD_BG_CACHE.get(bg_key)
        if cached_bg is None:
            cached_bg = Image.new("RGBA", (W, H), (14, 12, 28, 255))
            bdr = ImageDraw.Draw(cached_bg)
            draw_cinema_world_bg(bdr, visual_style, action, 0.0, pan_x=0.0)
            if is_paper and action == "versus_battle":
                bdr.polygon([(0, 130), (W // 2 + 22, 130), (W // 2 - 22, 920), (0, 920)], fill=(246, 224, 224, 255))
                bdr.polygon([(W // 2 + 22, 130), (W, 130), (W, 920), (W // 2 - 22, 920)], fill=(224, 246, 236, 255))
                bdr.line([W // 2 + 22, 130, W // 2 - 22, 920], fill=(32, 28, 24, 230), width=5)
                bdr.rectangle([0, 880, W, H], fill=(218, 196, 160, 255))
                bdr.line([0, 880, W, 880], fill=(32, 28, 24, 230), width=4)
            _WORLD_BG_CACHE[bg_key] = cached_bg
        stage = cached_bg.copy()
        draw = ImageDraw.Draw(stage)

    # Dynamic pose rotation every 1.85s so character actively acts out the script!
    slide_dir = -1 if (shot_idx % 2 == 0) else 1

    # LAYER 2: Character Acting + Illustrated World Props
    if action == "scroll_phone":
        if is_paper:
            draw_hand_drawn_table(draw, 485, 675)
        pose = override_pose or ["phone", "shock", "talk", "phone"][shot_idx % 4]
        walk_x = 245.0 + math.sin(total_t * 0.75) * 26.0
        paste_animated_sprite(stage, visual_style, pose, walk_x, 892, 515, total_t, talk_amp, is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=slide_dir, walk_cycle=True)
        for k, (lbl, col) in enumerate([("99+", (255, 76, 114, 245)), ("DOPAMINE", (139, 92, 246, 245)), ("VIRAL!", (255, 194, 68, 245)), ("$$$", (46, 229, 157, 245))]):
            phase = (total_t * 0.85 + k * 0.25) % 1.0
            bx = int(430 + math.sin(phase * 6.5 + k) * 46)
            by = int(670 - phase * 350)
            draw.rounded_rectangle([bx, by, bx + 132, by + 44], radius=22, fill=col, outline=(28, 22, 20, 230) if is_paper else (255, 255, 255, 230), width=3)
            draw.text((bx + 18, by + 12), lbl, font=F_TINY, fill=(14, 14, 22, 255))

    elif action == "brain_trap":
        tx_c, ty_c = 515, 510
        pulse = int(math.sin(total_t * 9) * 10)
        draw.polygon([(tx_c, ty_c - 108 - pulse), (tx_c - 108 - pulse, ty_c + 82 + pulse), (tx_c + 108 + pulse, ty_c + 82 + pulse)], fill=(255, 196, 56, 245), outline=(228, 48, 72, 255), width=7)
        draw.rounded_rectangle([tx_c - 10, ty_c - 54, tx_c + 10, ty_c + 22], radius=6, fill=(24, 16, 22, 255))
        draw.ellipse([tx_c - 12, ty_c + 36, tx_c + 12, ty_c + 60], fill=(24, 16, 22, 255))
        pose = override_pose or ["shock", "talk", "phone", "shock"][shot_idx % 4]
        paste_animated_sprite(stage, visual_style, pose, 255, 892, 520, total_t, talk_amp, is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=slide_dir)

    elif action == "eureka_reveal":
        if is_paper:
            draw_hand_drawn_table(draw, 495, 690)
        lx, ly = 515, 420
        glow = int(105 + math.sin(total_t * 7) * 18)
        draw.ellipse([lx - glow, ly - glow, lx + glow, ly + glow], fill=(255, 224, 88, 82))
        draw.ellipse([lx - 66, ly - 72, lx + 66, ly + 60], fill=(255, 232, 112, 250), outline=(34, 28, 24, 245) if is_paper else (255, 255, 255, 245), width=4)
        draw.rounded_rectangle([lx - 28, ly + 54, lx + 28, ly + 92], radius=10, fill=(138, 148, 174, 255), outline=(34, 28, 24, 245), width=3)
        for k in range(8):
            ang = k * math.pi / 4 + total_t * 0.9
            draw.line([lx + math.cos(ang) * 84, ly + math.sin(ang) * 84, lx + math.cos(ang) * 116, ly + math.sin(ang) * 116], fill=(242, 178, 36, 235) if is_paper else (255, 238, 148, 235), width=5)
        draw.rounded_rectangle([404, 560, 636, 630], radius=18, fill=(22, 194, 134, 245), outline=(28, 24, 22, 220) if is_paper else (255, 255, 255, 230), width=3)
        draw.text((434, 582), "THE REAL SECRET", font=F_STEP, fill=(8, 22, 18, 255))
        pose = override_pose or ["talk", "happy", "shock", "talk"][shot_idx % 4]
        paste_animated_sprite(stage, visual_style, pose, 255, 892, 520, total_t, talk_amp, is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=slide_dir)

    elif action == "versus_battle":
        grow = ease_out(clamp(p / 0.45, 0.0, 1.0))
        val_a = int(sc.get("chartValA", 22))
        val_b = int(sc.get("chartValB", 89))

        ha = max(35, int((val_a / 100.0) * 230 * grow))
        draw.rounded_rectangle([85, 510 - ha, 255, 510], radius=16, fill=(242, 74, 102, 240), outline=(32, 24, 24, 220) if is_paper else (255, 200, 210, 220), width=3)
        draw.text((124, 462 - ha), f"{int(round(val_a * grow))}%", font=F_NUM, fill=(200, 32, 58, 255) if is_paper else (255, 168, 184, 255))
        left_pose = "shock" if (shot_idx % 2 == 1) else "phone"
        paste_animated_sprite(stage, visual_style, left_pose, 178, 892, 405, total_t, talk_amp * 0.4, is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=-1)

        hb = max(45, int((val_b / 100.0) * 280 * grow))
        draw.rounded_rectangle([465, 510 - hb, 635, 510], radius=16, fill=(32, 212, 144, 245), outline=(24, 48, 36, 220) if is_paper else (220, 255, 240, 235), width=3)
        draw.text((504, 462 - hb), f"{int(round(val_b * grow))}%", font=F_NUM, fill=(14, 138, 88, 255) if is_paper else (138, 255, 212, 255))
        right_pose = "talk" if (shot_idx % 2 == 1) else "happy"
        paste_animated_sprite(stage, visual_style, right_pose, 542, 892, 420, total_t, talk_amp, flip=True, jump_mode=(right_pose == "happy"), is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=1)

        vs_pulse = int(math.sin(total_t * 8) * 4)
        draw.ellipse([W // 2 - 44 - vs_pulse, 445 - vs_pulse, W // 2 + 44 + vs_pulse, 533 + vs_pulse], fill=(255, 198, 62, 255), outline=(28, 24, 22, 240) if is_paper else (255, 255, 255, 255), width=5)
        draw.text((W // 2 - 24, 470), "VS", font=F_NUM, fill=(18, 14, 28, 255))

        lbl_a = str(sc.get("chartLabelA", "OLD WAY"))[:16].upper()
        lbl_b = str(sc.get("chartLabelB", "NEW SYSTEM"))[:16].upper()
        draw.rounded_rectangle([44, 922, 326, 970], radius=14, fill=(195, 42, 68, 235))
        draw.text((64, 935), lbl_a, font=F_SMALL, fill=(255, 255, 255, 255))
        draw.rounded_rectangle([394, 922, 676, 970], radius=14, fill=(18, 158, 108, 240))
        draw.text((414, 935), lbl_b, font=F_SMALL, fill=(255, 255, 255, 255))

    elif action == "office_laptop":
        draw_hand_drawn_table(draw, 395, 690)
        draw.polygon([(450, 710), (484, 588), (620, 588), (586, 710)], fill=(42, 52, 86, 255), outline=(28, 24, 24, 245), width=4)
        draw.polygon([(466, 698), (494, 602), (602, 602), (574, 698)], fill=(46, 229, 157, 215))
        for k, (tag, col) in enumerate([("AI 10X", (139, 92, 246, 240)), ("+$$$", (46, 229, 157, 245)), ("AUTO", (255, 190, 79, 245))]):
            ph = (total_t * 0.85 + k * 0.33) % 1.0
            fx = int(500 + math.sin(ph * 6 + k) * 56)
            fy = int(565 - ph * 265)
            draw.rounded_rectangle([fx - 46, fy, fx + 54, fy + 38], radius=16, fill=col, outline=(24, 20, 20, 210), width=2)
            draw.text((fx - 30, fy + 9), tag, font=F_TINY, fill=(12, 12, 22, 255))
        pose = override_pose or ["talk", "phone", "happy", "talk"][shot_idx % 4]
        paste_animated_sprite(stage, visual_style, pose, 245, 892, 515, total_t, talk_amp, is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=slide_dir)

    elif action == "steps_climb":
        # Continuous PARABOLIC LEAP animation from Step 1 -> Step 2 -> Step 3 (NO awkward teleport!)
        stairs = [
            (52, 790, 244, 920, (124, 92, 255, 240), "STEP 01"),
            (256, 650, 456, 920, (56, 189, 248, 240), "STEP 02"),
            (468, 510, 668, 920, (46, 229, 157, 245), "STEP 03")
        ]
        step_idx = 0 if p < 0.33 else (1 if p < 0.66 else 2)
        raw_steps = sc.get("steps") or ["Hook fast", "Open loop", "Save CTA"]
        for i, (x1, y1, x2, y2, col, tag) in enumerate(stairs):
            active = (i <= step_idx)
            fill_c = col if active else ((210, 202, 188, 235) if is_paper else (38, 44, 74, 215))
            out_c = (32, 26, 22, 235) if is_paper else (255, 255, 255, 220 if active else 90)
            draw.rounded_rectangle([x1, y1, x2, y2], radius=16, fill=fill_c, outline=out_c, width=4)
            draw.text((x1 + 20, y1 + 32), tag, font=F_STEP, fill=(10, 16, 28, 255) if active else (110, 108, 120, 220))
            short_lbl = " ".join(str(raw_steps[i] if i < len(raw_steps) else "").split()[:3]).upper()
            draw.text((x1 + 18, y1 + 68), short_lbl, font=F_TINY, fill=(255, 255, 255, 245) if active else (115, 112, 128, 195))

        # Smooth parabolic jump arc between stairs!
        pts = [(148, 790), (356, 650), (568, 510)]
        if 0.27 <= p < 0.36:
            u = (p - 0.27) / 0.09
            ax = pts[0][0] + (pts[1][0] - pts[0][0]) * u
            foot_y = pts[0][1] + (pts[1][1] - pts[0][1]) * u - math.sin(u * math.pi) * 115
            pose = "happy"
        elif 0.60 <= p < 0.69:
            u = (p - 0.60) / 0.09
            ax = pts[1][0] + (pts[2][0] - pts[1][0]) * u
            foot_y = pts[1][1] + (pts[2][1] - pts[1][1]) * u - math.sin(u * math.pi) * 115
            pose = "happy"
        else:
            ax, foot_y = pts[step_idx]
            pose = "happy" if step_idx == 2 else ("talk" if shot_idx % 2 == 0 else "phone")

        ch_h = 270 if step_idx == 2 else 318
        paste_animated_sprite(stage, visual_style, pose, int(ax), int(foot_y), ch_h, total_t, talk_amp, jump_mode=(step_idx == 2), is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=0)

    elif action == "brain_charge":
        charge = clamp(0.15 + p * 0.85, 0.15, 1.0)
        bx, by, bw, bh = 452, 410, 168, 330
        draw.rounded_rectangle([bx + 46, by - 24, bx + bw - 46, by + 4], radius=8, fill=(58, 52, 48, 240) if is_paper else (220, 230, 255, 240))
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=24, fill=(240, 236, 228, 245) if is_paper else (18, 24, 48, 235), outline=(34, 28, 24, 245) if is_paper else (220, 235, 255, 245), width=6)
        fill_h = int((bh - 28) * charge)
        c_col = (46, 229, 157, 245) if charge > 0.55 else (255, 190, 72, 245)
        draw.rounded_rectangle([bx + 14, by + bh - 14 - fill_h, bx + bw - 14, by + bh - 14], radius=14, fill=c_col)
        draw.text((bx + 36, by + bh // 2 - 20), f"{int(charge * 100)}%", font=F_NUM, fill=(24, 20, 22, 255) if is_paper else (255, 255, 255, 255))
        pose = override_pose or ["phone", "talk", "happy", "talk"][shot_idx % 4]
        paste_animated_sprite(stage, visual_style, pose, 245, 892, 515, total_t, talk_amp, jump_mode=(pose == "happy"), is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=slide_dir)

    elif action == "save_celebrate":
        pulse = int(math.sin(total_t * 8) * 10)
        sx, sy = 455, 425
        draw.polygon([(sx - pulse, sy - pulse), (sx + 150 + pulse, sy - pulse), (sx + 150 + pulse, sy + 205 + pulse), (sx + 75, sy + 150), (sx - pulse, sy + 205 + pulse)], fill=(255, 198, 62, 245), outline=(34, 26, 20, 240) if is_paper else (255, 255, 255, 245), width=5)
        draw.text((sx + 34, sy + 64), "SAVE!", font=F_STEP, fill=(24, 16, 22, 255))
        draw.rounded_rectangle([415, 685, 650, 758], radius=22, fill=(46, 229, 157, 245), outline=(28, 24, 22, 220) if is_paper else (255, 255, 255, 240), width=4)
        draw.text((442, 708), "COMMENT BELOW", font=F_SMALL, fill=(8, 24, 18, 255))
        pose = override_pose or ("happy" if (shot_idx % 2 == 0) else "talk")
        paste_animated_sprite(stage, visual_style, pose, 248, 892, 518, total_t, talk_amp, jump_mode=(pose == "happy"), is_paper=is_paper, shot_local_t=shot_local_t, slide_dir=slide_dir)

    # APPLY CONTINUOUS VIRTUAL FILM CAMERA (Dolly Push-In + Close-Up + Handheld Breathe!)
    frame = apply_cinema_camera(stage, cam_zoom, cam_cx, cam_cy, handheld_x, handheld_y)

    # LAYER 3: Volumetric Depth Shafts + Foreground 3D Parallax FX (Clean Cinema Frame — ZERO HUD clutter!)
    frame.alpha_composite(get_director_volumetric_fx(visual_style))
    fdraw = ImageDraw.Draw(frame)
    draw_foreground_cinema_fx(fdraw, visual_style, total_t, shot_p, is_closeup)

    return frame
