"""
WWE 3D Ring & 2-Stickman Match Simulation Engine
True 3D Perspective Arena + Elevated WWE Ring + 2 Articulated 3D Stickman Wrestlers + Referee + Broadcast Camera.

Built on the same fast numpy/PIL Z-sorted 3D polygon architecture as blockframe_3d.py
so 720x1280 vertical 9:16 matches render cleanly and quickly with crisp Jexario-grade captions.
"""

import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import blockframe_3d as b3d

W, H = b3d.W, b3d.H
clamp = b3d.clamp
lerp = b3d.lerp
smoothstep = b3d.smoothstep
ease_in_out_cubic = b3d.ease_in_out_cubic
rot_x = b3d.rot_x
rot_y = b3d.rot_y
rot_z = b3d.rot_z
make_camera = b3d.make_camera
project_pts = b3d.project_pts
Scene3D = b3d.Scene3D


def ease_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t):
    t = clamp(t, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


# =========================================================================
# CACHED ARENA BACKDROP (DARK STADIUM + CROWD TIERS + ENTRANCE TRON)
# =========================================================================
_ARENA_BG_CACHE = None


def _get_arena_backdrop():
    global _ARENA_BG_CACHE
    if _ARENA_BG_CACHE is not None:
        return _ARENA_BG_CACHE

    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]

    # Deep WrestleMania night stadium gradient (indigo-navy rafters -> warm magenta/blue arena haze -> dark floor)
    top_col = np.array([7, 10, 24], dtype=np.float32)
    mid_col = np.array([18, 22, 48], dtype=np.float32)
    hor_col = np.array([34, 24, 58], dtype=np.float32)
    low_col = np.array([8, 10, 18], dtype=np.float32)

    t1 = np.clip(yy / 0.34, 0.0, 1.0)[:, :, None]
    t2 = np.clip((yy - 0.34) / 0.24, 0.0, 1.0)[:, :, None]
    t3 = np.clip((yy - 0.58) / 0.42, 0.0, 1.0)[:, :, None]
    yy3 = yy[:, :, None]

    grad_y = np.where(
        yy3 < 0.34,
        top_col * (1.0 - t1) + mid_col * t1,
        np.where(
            yy3 < 0.58,
            mid_col * (1.0 - t2) + hor_col * t2,
            hor_col * (1.0 - t3) + low_col * t3,
        ),
    )
    rgb = np.broadcast_to(grad_y, (H, W, 3)).copy()

    # Subtle stadium center glow behind the Titantron stage
    dist = np.sqrt(((xx - 0.50) * 1.15) ** 2 + ((yy - 0.34) * 1.9) ** 2)
    glow = np.clip(1.0 - dist / 0.52, 0.0, 1.0) ** 2.2
    rgb += glow[:, :, None] * np.array([72, 46, 128], dtype=np.float32)

    # Subtle horizontal crowd-tier depth bands
    rng = np.random.default_rng(4040)
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    dr = ImageDraw.Draw(img, "RGBA")

    # Arena ceiling steel truss grid
    for y_truss in (36, 78, 124):
        dr.line([(0, y_truss), (W, y_truss)], fill=(45, 58, 95, 70), width=2)
    for x_truss in range(0, W + 1, 72):
        dr.line([(x_truss, 0), (x_truss, 145)], fill=(45, 58, 95, 55), width=2)

    # Overhead stadium rig lights (fixed bright fixture nodes)
    for lx in (95, 210, 360, 510, 625):
        dr.ellipse([lx - 22, 18, lx + 22, 46], fill=(170, 210, 255, 45))
        dr.ellipse([lx - 8, 25, lx + 8, 39], fill=(245, 250, 255, 210))

    # Tiered stadium crowd silhouettes across mid-arena (y = 330..700)
    for row in range(9):
        ry = 345 + row * 38
        shade = 10 + row * 2
        dr.rectangle([0, ry, W, ry + 34], fill=(shade, shade + 2, shade + 12, 165))
        # Individual crowd heads/shoulders
        step = 18 + (row % 3) * 3
        for cx in range(6, W, step):
            ox = int(rng.integers(-4, 5))
            oy = int(rng.integers(-5, 5))
            r_head = 5 + (row // 4)
            dr.ellipse([cx + ox - r_head, ry + oy - r_head, cx + ox + r_head, ry + oy + r_head],
                       fill=(shade + 6, shade + 8, shade + 20, 210))
            dr.rounded_rectangle([cx + ox - r_head - 3, ry + oy + r_head - 1,
                                  cx + ox + r_head + 3, ry + oy + r_head + 15],
                                 radius=3, fill=(shade + 4, shade + 6, shade + 16, 200))

    _ARENA_BG_CACHE = img
    return _ARENA_BG_CACHE


def _draw_live_arena_lights(img, total_t, action, p):
    """Draw animated volumetric stadium spotlights + camera flashes onto the arena backdrop."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov, "RGBA")

    # Sweeping overhead volumetric spotlights
    sway = math.sin(total_t * 1.15) * 105.0
    sway2 = math.cos(total_t * 0.92) * 90.0
    if action in ("celebration", "commentator_recap", "expose_verdict_cta"):
        beam_cols = [
            (255, 212, 68, 38),
            (255, 86, 88, 30),
            (255, 212, 68, 38),
        ]
    elif action in ("spear_impact", "finisher_slam", "brutal_slam_xray"):
        beam_cols = [
            (255, 58, 68, 38),
            (255, 196, 68, 32),
            (255, 62, 74, 34),
        ]
    elif action == "ring_xray_expose":
        beam_cols = [
            (46, 212, 255, 34),
            (120, 232, 255, 26),
            (255, 188, 64, 28),
        ]
    elif action in ("secret_signal_closeup", "tuck_and_protect"):
        beam_cols = [
            (255, 206, 118, 32),
            (58, 228, 192, 30),
            (255, 206, 118, 30),
        ]
    elif action == "expose_hook":
        beam_cols = [
            (255, 68, 78, 36),
            (255, 214, 78, 34),
            (255, 68, 78, 32),
        ]
    else:
        beam_cols = [
            (255, 72, 88, 26),
            (185, 220, 255, 28),
            (72, 152, 255, 28),
        ]

    beams = [
        (110, 32, 305 + sway, 860, 165, beam_cols[0]),
        (360, 28, 360 + sway2 * 0.5, 880, 195, beam_cols[1]),
        (610, 32, 415 - sway, 860, 165, beam_cols[2]),
    ]
    for sx, sy, tx, ty, spread, col in beams:
        dr.polygon([(sx - 14, sy), (sx + 14, sy), (tx + spread, ty), (tx - spread, ty)], fill=col)

    # Subtle animated crowd camera flashes (deterministic per time bucket)
    flash_bucket = int(total_t * 6.5)
    for k in range(14):
        seed_val = (flash_bucket * 31 + k * 97) % 997
        phase = (total_t * 6.5 - flash_bucket)
        if (seed_val % 4) != 0:
            continue
        fx = 28 + ((seed_val * 73) % (W - 56))
        fy = 320 + ((seed_val * 41) % 310)
        fa = int(max(0.0, 1.0 - phase * 1.35) * 225)
        if fa > 12:
            dr.ellipse([fx - 11, fy - 11, fx + 11, fy + 11], fill=(225, 240, 255, fa // 3))
            dr.ellipse([fx - 3, fy - 3, fx + 3, fy + 3], fill=(255, 255, 255, fa))

    img.alpha_composite(ov)


def _draw_foreground_spotlight_haze(img, total_t, action, p):
    """Post-3D volumetric arena spotlight beams & mood atmosphere (subtle alpha so 3D pops)."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov, "RGBA")

    sway = math.sin(total_t * 1.15) * 85.0
    if action == "expose_hook":
        cols = [(255, 206, 72, 24), (255, 62, 74, 22)]
    elif action == "ring_xray_expose":
        cols = [(52, 224, 255, 22), (255, 192, 72, 16)]
    elif action == "brutal_slam_xray":
        cols = [(255, 52, 64, 26), (255, 178, 56, 20)]
    elif action == "secret_signal_closeup":
        cols = [(255, 214, 132, 24), (64, 232, 198, 18)]
    elif action == "tuck_and_protect":
        cols = [(58, 228, 196, 22), (96, 188, 255, 18)]
    elif action in ("expose_verdict_cta", "celebration"):
        cols = [(255, 216, 68, 28), (255, 76, 86, 22)]
    else:
        cols = [(205, 228, 255, 14), (255, 196, 92, 12)]

    dr.polygon([(95, 0), (145, 0), (470 + sway, 920), (190 + sway, 920)], fill=cols[0])
    dr.polygon([(W - 145, 0), (W - 95, 0), (W - 190 - sway, 920), (W - 470 - sway, 920)], fill=cols[1])

    # Subtle crimson impact flash vignette during brutal_slam_xray impact beat
    if action == "brutal_slam_xray" and 0.47 <= p <= 0.72:
        imp_u = clamp((p - 0.47) / 0.25, 0.0, 1.0)
        va = int((1.0 - imp_u) * 68)
        if va > 4:
            dr.rectangle([0, 0, W, 95], fill=(255, 38, 48, va))
            dr.rectangle([0, H - 110, W, H], fill=(255, 38, 48, va))
            dr.rectangle([0, 0, 26, H], fill=(255, 38, 48, va))
            dr.rectangle([W - 26, 0, W, H], fill=(255, 38, 48, va))

    # Subtle blueprint scanline shimmer during ring_xray_expose
    if action == "ring_xray_expose":
        scan_y = int(lerp(300, 860, (p * 1.8) % 1.0))
        dr.rectangle([20, scan_y - 3, W - 20, scan_y + 3], fill=(64, 232, 255, 58))
        dr.line([(20, scan_y), (W - 20, scan_y)], fill=(190, 250, 255, 155), width=2)

    img.alpha_composite(ov)


# =========================================================================
# 3D LIMB / RIG GEOMETRY HELPERS
# =========================================================================
def _limb_basis(p0, p1):
    """Return (center, length, rot_mat) whose local +Y axis aligns with p1 - p0."""
    v = p1 - p0
    length = float(np.linalg.norm(v))
    if length < 1e-5:
        return p0.copy(), 0.01, np.eye(3, dtype=np.float32)
    y_axis = v / length
    ref = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    if abs(float(np.dot(y_axis, ref))) > 0.92:
        ref = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    x_axis = np.cross(ref, y_axis)
    x_axis /= max(1e-6, float(np.linalg.norm(x_axis)))
    z_axis = np.cross(x_axis, y_axis)
    rot_mat = np.stack([x_axis, y_axis, z_axis], axis=1).astype(np.float32)
    return (p0 + p1) * 0.5, length, rot_mat


def add_limb(scene, p0, p1, radius, color, emissive=0.0, outline=True, z_bias=0.0):
    p0 = np.asarray(p0, dtype=np.float32)
    p1 = np.asarray(p1, dtype=np.float32)
    center, length, rmat = _limb_basis(p0, p1)
    scene.add_box(center, (radius * 2.0, length, radius * 2.0), rmat, color,
                  outline=outline, emissive=emissive, z_bias=z_bias)


def add_rope_segment(scene, p0, p1, radius, color, emissive=0.18):
    p0 = np.asarray(p0, dtype=np.float32)
    p1 = np.asarray(p1, dtype=np.float32)
    center, length, rmat = _limb_basis(p0, p1)
    scene.add_box(center, (radius * 2.0, length, radius * 2.0), rmat, color,
                  outline=False, emissive=emissive)


# =========================================================================
# 3D WWE ARENA & RING GEOMETRY
# =========================================================================
def build_wwe_ring(scene, total_t, action, p):
    I = np.eye(3, dtype=np.float32)
    R = 3.15  # Half-width of ring canvas (6.3m x 6.3m)
    APRON_H = 1.12
    is_xray = (action == "ring_xray_expose")

    # 1. Dark ringside arena floor
    scene.add_quad(
        [[-14.0, -APRON_H, -14.0], [14.0, -APRON_H, -14.0],
         [14.0, -APRON_H, 14.0], [-14.0, -APRON_H, 14.0]],
        color=(20, 24, 36), emissive=0.10, z_bias=0.55
    )

    # 2. Ringside LED barricade & glowing WrestleMania entrance stage in background (-Z)
    pulse = 0.5 + 0.5 * math.sin(total_t * 3.8)
    stage_glow = (
        int(lerp(195, 255, pulse)),
        int(lerp(145, 212, pulse)),
        int(lerp(48, 86, pulse)),
    )
    # Compact Titantron LED Wall pushed cleanly back with positive z_bias so LEDs NEVER Z-fight!
    scene.add_box((0.0, 1.85, -12.6), (11.2, 4.1, 0.4), I, (18, 24, 44), emissive=0.18, z_bias=0.45)
    # Glowing LED border frames on Titantron (cleanly in front)
    scene.add_box((0.0, 3.82, -12.15), (10.8, 0.30, 0.16), I, stage_glow, outline=False, emissive=0.95, z_bias=-0.15)
    scene.add_box((0.0, -0.05, -12.15), (10.8, 0.26, 0.16), I, (230, 44, 62), outline=False, emissive=0.92, z_bias=-0.15)
    scene.add_box((-5.25, 1.88, -12.15), (0.30, 3.8, 0.16), I, (56, 165, 255), outline=False, emissive=0.90, z_bias=-0.15)
    scene.add_box((5.25, 1.88, -12.15), (0.30, 3.8, 0.16), I, (242, 56, 72), outline=False, emissive=0.90, z_bias=-0.15)

    # Vertical animated LED light columns on stage (always crisp in front of Titantron!)
    for ix, lx in enumerate((-3.9, -2.35, -0.8, 0.8, 2.35, 3.9)):
        bar_h = 1.25 + 1.15 * (0.5 + 0.5 * math.sin(total_t * 4.5 + ix * 0.9))
        if action in ("spear_impact", "finisher_slam", "brutal_slam_xray"):
            bcol = (255, 62, 70) if (ix % 2 == 0) else (255, 206, 58)
        elif action == "ring_xray_expose":
            bcol = (54, 224, 255) if (ix % 2 == 0) else (255, 194, 64)
        elif action in ("secret_signal_closeup", "tuck_and_protect"):
            bcol = (52, 232, 186) if (ix % 2 == 0) else (255, 214, 118)
        else:
            bcol = (248, 204, 58) if (ix % 2 == 0) else (66, 172, 255)
        scene.add_box((lx, 0.25 + bar_h * 0.5, -12.05), (0.58, bar_h, 0.14), I, bcol,
                      outline=False, emissive=0.92, z_bias=-0.22)

    # Entrance ramp leading toward ring
    scene.add_box((0.0, -APRON_H + 0.10, -7.6), (2.8, 0.20, 6.4), I, (32, 38, 56), emissive=0.12, z_bias=0.30)
    scene.add_box((-1.32, -APRON_H + 0.22, -7.6), (0.12, 0.08, 6.2), I, (250, 204, 62), outline=False, emissive=0.92, z_bias=0.25)
    scene.add_box((1.32, -APRON_H + 0.22, -7.6), (0.12, 0.08, 6.2), I, (250, 204, 62), outline=False, emissive=0.92, z_bias=0.25)

    # 3. Elevated Ring Platform: Standard Apron vs Signature 3D X-Ray Cutaway Engineering!
    mat_top_col = (194, 200, 214)
    if is_xray:
        xray_open = ease_out_cubic(clamp(p * 2.4, 0.0, 1.0))
        # Dark cutaway interior back/side enclosure so the bright steel, plywood, spring & mic pop!
        scene.add_box((0.0, -APRON_H * 0.5, -R - 0.12), (R * 2.0 + 0.44, APRON_H, 0.16), I, (14, 18, 30), emissive=0.10, z_bias=0.28)
        scene.add_box((-R - 0.14, -APRON_H * 0.5, 0.0), (0.18, APRON_H, R * 2.0 + 0.40), I, (18, 22, 36), emissive=0.10, z_bias=0.24)
        scene.add_box((R + 0.14, -APRON_H * 0.5, 0.0), (0.18, APRON_H, R * 2.0 + 0.40), I, (18, 22, 36), emissive=0.10, z_bias=0.24)
        # Under-ring dark concrete base pad with glowing cyan X-ray floor grid lines
        scene.add_quad(
            [[-R - 0.10, -APRON_H + 0.02, -R - 0.10], [R + 0.10, -APRON_H + 0.02, -R - 0.10],
             [R + 0.10, -APRON_H + 0.02, R + 0.18], [-R - 0.10, -APRON_H + 0.02, R + 0.18]],
            color=(14, 20, 34), emissive=0.14, z_bias=0.35
        )
        for gx in (-2.2, -1.1, 0.0, 1.1, 2.2):
            scene.add_quad(
                [[gx - 0.02, -APRON_H + 0.03, -R], [gx + 0.02, -APRON_H + 0.03, -R],
                 [gx + 0.02, -APRON_H + 0.03, R + 0.15], [gx - 0.02, -APRON_H + 0.03, R + 0.15]],
                color=(38, 178, 220), emissive=0.82, alpha=110, z_bias=0.32
            )

        # (a) Thick Wooden Plywood Deck right under thin white canvas (y = -0.16 .. -0.04)
        scene.add_box(
            (0.0, -0.02, 0.0), (R * 2.0 + 0.36, 0.05, R * 2.0 + 0.36), I,
            mat_top_col,
            face_colors={"top": mat_top_col, "front": (228, 232, 240), "left": (200, 206, 218), "right": (200, 206, 218)},
            outline=True, emissive=0.06, z_bias=0.06
        )
        # Exposed thick multi-plank Plywood Deck cross-section!
        scene.add_box(
            (0.0, -0.105, 0.0), (R * 2.0 + 0.30, 0.13, R * 2.0 + 0.30), I,
            (196, 142, 76),
            face_colors={"front": (218, 162, 92), "bottom": (146, 98, 50), "left": (182, 130, 68), "right": (182, 130, 68)},
            outline=True, emissive=0.20, z_bias=0.05
        )
        # Crisp plywood plank seam dividers across front cutaway face
        for px in (-2.4, -1.6, -0.8, 0.0, 0.8, 1.6, 2.4):
            scene.add_box((px, -0.105, R + 0.16), (0.04, 0.13, 0.04), I, (116, 72, 30), outline=False, emissive=0.18, z_bias=0.02)

        # (b) Heavy Dark Metallic Steel Cross-Beams + Support Posts (y = -0.34 .. -0.17)
        steel_col = (94, 110, 136)
        steel_hi = (158, 178, 208)
        # Main longitudinal front-to-back I-beams
        for bx in (-2.45, -1.18, 1.18, 2.45):
            scene.add_box((bx, -0.25, 0.15), (0.18, 0.18, R * 2.0 + 0.12), I, steel_col,
                          face_colors={"front": steel_hi, "top": steel_hi}, outline=True, emissive=0.18, z_bias=0.04)
        # Transverse left-to-right steel cross-beams
        for bz in (-1.45, 0.65, 2.68):
            scene.add_box((0.0, -0.26, bz), (R * 2.0 + 0.24, 0.17, 0.18), I, steel_col,
                          face_colors={"front": steel_hi, "bottom": (72, 86, 110)}, outline=True, emissive=0.22, z_bias=0.03)
        # Vertical steel corner/perimeter support legs + angled braces
        for lx, lz in ((-2.68, 2.68), (2.68, 2.68), (-2.68, -2.20), (2.68, -2.20)):
            scene.add_box((lx, -0.70, lz), (0.20, 0.84, 0.20), I, (82, 96, 120), outline=True, emissive=0.14)
        add_limb(scene, (-2.65, -0.95, 2.62), (-1.95, -0.28, 2.62), 0.052, (112, 132, 162), emissive=0.20)
        add_limb(scene, (2.65, -0.95, 2.62), (1.95, -0.28, 2.62), 0.052, (112, 132, 162), emissive=0.20)

        # (c) ONE Giant Coiled Central Steel Spring (x = -0.15, z = 0.72) with subtle compression pulse!
        sp_x, sp_z = -0.15, 0.72
        comp = 0.055 * abs(math.sin(total_t * 3.8))
        y_bot, y_top = -1.06, -0.32 - comp
        # Base & top heavy steel load plates
        scene.add_box((sp_x, -1.08, sp_z), (0.98, 0.09, 0.98), I, (148, 164, 188), outline=True, emissive=0.22)
        scene.add_box((sp_x, y_top + 0.04, sp_z), (0.94, 0.09, 0.94), I, (164, 182, 206), outline=True, emissive=0.25)
        # Central gunmetal piston rod
        add_limb(scene, (sp_x, y_bot, sp_z), (sp_x, y_top, sp_z), 0.085, (64, 74, 94), emissive=0.14)
        # True 3D Helical Steel Spring Coils (5.5 turns!)
        n_segs = 44
        turns = 5.2
        r_coil = 0.36
        prev_pt = None
        for k in range(n_segs + 1):
            u = k / n_segs
            ang = u * turns * math.tau + 0.4
            pt = np.array([
                sp_x + math.cos(ang) * r_coil,
                lerp(y_bot + 0.05, y_top - 0.03, u),
                sp_z + math.sin(ang) * r_coil,
            ], dtype=np.float32)
            if prev_pt is not None:
                # Metallic silver-gold gleam on front-facing coil segments
                c_col = (232, 238, 250) if (k % 2 == 0) else (188, 204, 226)
                add_limb(scene, prev_pt, pt, 0.048, c_col, emissive=0.28, outline=True)
            prev_pt = pt

        # (d) Glowing Hidden Under-Ring Microphone (x = 1.52, z = 1.92, y = -0.62) + Concentric 3D Sound Waves!
        mx, my, mz = 1.52, -0.62, 1.92
        # Steel suspension bracket from beam above
        add_limb(scene, (mx, -0.26, mz), (mx, my + 0.14, mz), 0.036, (132, 146, 170), emissive=0.20)
        # Mic body + glowing red/cyan condenser capsule
        scene.add_box((mx, my + 0.06, mz), (0.18, 0.22, 0.18), I, (38, 46, 64), outline=True, emissive=0.18)
        mic_pulse = 0.5 + 0.5 * math.sin(total_t * 9.5)
        cap_col = (255, int(lerp(56, 118, mic_pulse)), int(lerp(82, 138, mic_pulse)))
        scene.add_box((mx, my - 0.10, mz), (0.24, 0.20, 0.24), I, cap_col, outline=True, emissive=0.92)
        scene.add_box((mx, my - 0.10, mz + 0.13), (0.14, 0.12, 0.04), I, (62, 236, 255), outline=False, emissive=0.98)

        # Animated concentric 3D sound-wave rings expanding around the hidden mic!
        for w_idx in range(3):
            wp = (total_t * 0.95 + w_idx * 0.33) % 1.0
            r_out = lerp(0.18, 0.96, ease_out_cubic(wp))
            r_in = max(0.08, r_out - 0.065)
            wa = int((1.0 - wp) * 215)
            wcol = (62, 232, 255) if (w_idx % 2 == 0) else (255, 76, 102)
            segs = 14
            for si in range(segs):
                a0 = math.tau * si / segs
                a1 = math.tau * (si + 1) / segs
                pts = [
                    [mx + math.cos(a0) * r_in, my - 0.08 + math.sin(a0) * r_in * 0.72, mz + 0.10],
                    [mx + math.cos(a0) * r_out, my - 0.08 + math.sin(a0) * r_out * 0.72, mz + 0.10],
                    [mx + math.cos(a1) * r_out, my - 0.08 + math.sin(a1) * r_out * 0.72, mz + 0.10],
                    [mx + math.cos(a1) * r_in, my - 0.08 + math.sin(a1) * r_in * 0.72, mz + 0.10],
                ]
                scene.add_quad(pts, wcol, emissive=0.96, alpha=wa, z_bias=-0.12)

        # (e) Glowing Cyan X-Ray Cutaway Frame border around the peeled front apron!
        frame_z = R + 0.22
        add_rope_segment(scene, (-R - 0.18, 0.025, frame_z), (R + 0.18, 0.025, frame_z), 0.024, (64, 232, 255), emissive=0.95)
        add_rope_segment(scene, (-R - 0.18, -APRON_H + 0.02, frame_z), (R + 0.18, -APRON_H + 0.02, frame_z), 0.026, (64, 232, 255), emissive=0.95)
        add_rope_segment(scene, (-R - 0.18, -APRON_H + 0.02, frame_z), (-R - 0.18, 0.025, frame_z), 0.026, (64, 232, 255), emissive=0.95)
        add_rope_segment(scene, (R + 0.18, -APRON_H + 0.02, frame_z), (R + 0.18, 0.025, frame_z), 0.026, (64, 232, 255), emissive=0.95)

        # Subtle partially peeled apron flap sliding down at very start (p < 0.35)
        if xray_open < 0.96:
            flap_h = (1.0 - xray_open) * APRON_H
            scene.add_box((0.0, -APRON_H + flap_h * 0.5, frame_z + 0.04), (R * 2.0 + 0.36, max(0.04, flap_h), 0.04),
                          I, (22, 26, 38), outline=False, emissive=0.10)
    else:
        scene.add_box(
            (0.0, -APRON_H * 0.5, 0.0),
            (R * 2.0 + 0.44, APRON_H, R * 2.0 + 0.44),
            I,
            (24, 26, 36),
            face_colors={
                "top": mat_top_col,
                "front": (20, 22, 32),
                "back": (18, 20, 28),
                "left": (22, 24, 34),
                "right": (22, 24, 34),
            },
            outline=True,
            emissive=0.04,
            z_bias=0.08
        )

        # WWE Crimson + Gold Apron Banner strips on front, left, right sides
        apron_z = R + 0.23
        scene.add_box((0.0, -0.34, apron_z), (R * 1.92, 0.14, 0.04), I, (220, 32, 46), outline=False, emissive=0.75)
        scene.add_box((0.0, -0.58, apron_z), (2.20, 0.26, 0.04), I, (248, 204, 58), outline=False, emissive=0.72)
        scene.add_box((0.0, -0.84, apron_z), (R * 1.92, 0.10, 0.04), I, (42, 122, 245), outline=False, emissive=0.65)
        # Left & right apron accent lines
        scene.add_box((-apron_z, -0.36, 0.0), (0.04, 0.14, R * 1.90), I, (220, 32, 46), outline=False, emissive=0.65)
        scene.add_box((apron_z, -0.36, 0.0), (0.04, 0.14, R * 1.90), I, (42, 122, 245), outline=False, emissive=0.65)

    # 4. Ring Canvas Mat Markings (clean high-contrast center emblem & border lines on Y = 0.008)
    y_mat = 0.008
    bi = R - 0.32
    border_col = (156, 166, 184)
    scene.add_quad([[-bi, y_mat, -bi], [bi, y_mat, -bi], [bi, y_mat, -bi + 0.08], [-bi, y_mat, -bi + 0.08]], border_col, emissive=0.08, z_bias=0.04)
    scene.add_quad([[-bi, y_mat, bi - 0.08], [bi, y_mat, bi - 0.08], [bi, y_mat, bi], [-bi, y_mat, bi]], border_col, emissive=0.08, z_bias=0.04)
    scene.add_quad([[-bi, y_mat, -bi], [-bi + 0.08, y_mat, -bi], [-bi + 0.08, y_mat, bi], [-bi, y_mat, bi]], border_col, emissive=0.08, z_bias=0.04)
    scene.add_quad([[bi - 0.08, y_mat, -bi], [bi, y_mat, -bi], [bi, y_mat, bi], [bi - 0.08, y_mat, bi]], border_col, emissive=0.08, z_bias=0.04)

    # Center WWE-style ring diamond emblem
    scene.add_quad([[0.0, y_mat + 0.003, -0.82], [0.82, y_mat + 0.003, 0.0], [0.0, y_mat + 0.003, 0.82], [-0.82, y_mat + 0.003, 0.0]],
                   (40, 48, 72), emissive=0.08, alpha=175, z_bias=0.03)
    scene.add_quad([[0.0, y_mat + 0.005, -0.58], [0.58, y_mat + 0.005, 0.0], [0.0, y_mat + 0.005, 0.58], [-0.58, y_mat + 0.005, 0.0]],
                   (228, 184, 58), emissive=0.20, alpha=185, z_bias=0.025)
    scene.add_quad([[0.0, y_mat + 0.007, -0.40], [0.40, y_mat + 0.007, 0.0], [0.0, y_mat + 0.007, 0.40], [-0.40, y_mat + 0.007, 0.0]],
                   (188, 194, 208), emissive=0.06, alpha=215, z_bias=0.02)

    # 5. Steel Ring Steps (hide front-left step during X-Ray so cutaway view is 100% clean!)
    if not is_xray:
        scene.add_box((-R - 0.58, -0.86, 2.05), (0.85, 0.52, 1.05), I, (148, 156, 168), outline=True)
        scene.add_box((-R - 0.42, -0.46, 2.05), (0.55, 0.42, 0.96), I, (168, 176, 190), outline=True)
    scene.add_box((R + 0.58, -0.86, -2.05), (0.85, 0.52, 1.05), I, (135, 142, 155), outline=True)

    # 6. 4 Corner Steel Ring Posts + Turnbuckle Pads
    corners = [
        (-R, -R, (220, 38, 48)),   # Back-left (Red corner)
        (R, -R, (42, 118, 245)),   # Back-right (Blue corner)
        (-R, R, (220, 38, 48)),    # Front-left (Red)
        (R, R, (42, 118, 245)),    # Front-right (Blue)
    ]
    rope_ys = [0.54, 1.04, 1.54]
    for cx, cz, pad_col in corners:
        scene.add_box((cx * 1.03, 0.42, cz * 1.03), (0.24, 3.08, 0.24), I, (48, 54, 68), outline=True)
        scene.add_box((cx * 1.03, 1.98, cz * 1.03), (0.28, 0.14, 0.28), I, pad_col, outline=False, emissive=0.72)
        inx = cx - (0.24 if cx > 0 else -0.24)
        inz = cz - (0.24 if cz > 0 else -0.24)
        for ry in rope_ys:
            scene.add_box((inx, ry, inz), (0.26, 0.20, 0.26), I, pad_col, outline=True, emissive=0.14)

    # 7. 3 Tiers of Taut 3D Ropes (in secret_signal_closeup, fade/drop front middle rope visually by keeping camera inside/close cleanly)
    rope_cols = [(232, 42, 54), (242, 244, 250), (48, 128, 250)]
    sides = [
        ((-R, -R), (R, -R)),   # Back
        ((R, -R), (R, R)),     # Right
        ((R, R), (-R, R)),     # Front
        ((-R, R), (-R, -R)),   # Left
    ]
    for tier_idx, ry in enumerate(rope_ys):
        rcol = rope_cols[tier_idx]
        for s_idx_side, ((ax, az), (bx, bz)) in enumerate(sides):
            # In intimate mat close-up, omit front ropes so camera never gets sliced by a rope bar!
            if action == "secret_signal_closeup" and s_idx_side == 2:
                continue
            bounce = 0.0
            if action in ("spear_impact", "finisher_slam") and p > 0.55:
                bounce = math.sin((p - 0.55) * 42.0) * 0.045 * max(0.0, 1.0 - (p - 0.55) * 2.2)
            elif action == "brutal_slam_xray" and p > 0.47:
                bounce = math.sin((p - 0.47) * 48.0) * 0.068 * max(0.0, 1.0 - (p - 0.47) * 2.1)
            segs = 3
            for s in range(segs):
                u0 = s / segs
                u1 = (s + 1) / segs
                p0 = np.array([lerp(ax, bx, u0), ry + bounce * math.sin(math.pi * u0), lerp(az, bz, u0)], dtype=np.float32)
                p1 = np.array([lerp(ax, bx, u1), ry + bounce * math.sin(math.pi * u1), lerp(az, bz, u1)], dtype=np.float32)
                add_rope_segment(scene, p0, p1, 0.022, rcol, emissive=0.22)


# =========================================================================
# ARTICULATED 3D STICKMAN WRESTLER RIG (+ REFEREE)
# =========================================================================
def _draw_wrestler_face_cb(style_cfg):
    """Callback drawn on the front face of the wrestler's 3D head."""
    eye_col = style_cfg["eye_col"]
    band_col = style_cfg["band_col"]
    mood = style_cfg.get("mood", "fierce")

    def cb(draw, cam, world_quad):
        # world_quad: [v4(bl), v5(br), v6(tr), v7(tl)]
        bl, br, tr, tl = world_quad[0], world_quad[1], world_quad[2], world_quad[3]

        def uv(u, v):
            bot = bl + (br - bl) * u
            top = tl + (tr - tl) * u
            pt = bot + (top - bot) * v
            scr, _ = project_pts(cam, pt[None, :])
            return (float(scr[0, 0]), float(scr[0, 1]))

        # Headband / visor strip across upper forehead
        hb = [uv(0.02, 0.72), uv(0.98, 0.72), uv(0.98, 0.90), uv(0.02, 0.90)]
        draw.polygon(hb, fill=band_col)

        # Expressive eyes
        eye_top = 0.63 if mood == "shock" else 0.61
        eye_bot = 0.41 if mood == "shock" else 0.44
        for ex in (0.31, 0.69):
            e_poly = [uv(ex - 0.11, eye_bot), uv(ex + 0.11, eye_bot), uv(ex + 0.11, eye_top), uv(ex - 0.11, eye_top)]
            draw.polygon(e_poly, fill=eye_col)

        # Expressive brows by emotional mood
        if mood in ("fierce", "impact", "focused"):
            draw.line([uv(0.18, 0.66), uv(0.44, 0.59)], fill=(12, 12, 18, 255), width=3)
            draw.line([uv(0.82, 0.66), uv(0.56, 0.59)], fill=(12, 12, 18, 255), width=3)
        elif mood == "check":
            # Attentive concerned brows ("You good?")
            draw.line([uv(0.20, 0.61), uv(0.44, 0.67)], fill=(12, 12, 18, 255), width=3)
            draw.line([uv(0.80, 0.61), uv(0.56, 0.67)], fill=(12, 12, 18, 255), width=3)
        elif mood == "shock":
            draw.line([uv(0.18, 0.69), uv(0.44, 0.69)], fill=(12, 12, 18, 255), width=3)
            draw.line([uv(0.82, 0.69), uv(0.56, 0.69)], fill=(12, 12, 18, 255), width=3)
        elif mood == "respect":
            draw.line([uv(0.20, 0.66), uv(0.44, 0.65)], fill=(12, 12, 18, 240), width=2)
            draw.line([uv(0.80, 0.66), uv(0.56, 0.65)], fill=(12, 12, 18, 240), width=2)

        # Shout / grimace / grin / calm speaking mouth
        if mood in ("impact", "shock"):
            m_poly = [uv(0.32, 0.16), uv(0.68, 0.16), uv(0.68, 0.34), uv(0.32, 0.34)]
            draw.polygon(m_poly, fill=(18, 12, 16, 240))
        elif mood in ("celebrate", "respect"):
            m_poly = [uv(0.26, 0.18), uv(0.74, 0.18), uv(0.70, 0.31), uv(0.30, 0.31)]
            draw.polygon(m_poly, fill=(255, 255, 255, 235))
        elif mood == "check":
            m_poly = [uv(0.36, 0.20), uv(0.64, 0.20), uv(0.64, 0.29), uv(0.36, 0.29)]
            draw.polygon(m_poly, fill=(22, 18, 26, 230))
        else:
            draw.line([uv(0.32, 0.24), uv(0.68, 0.24)], fill=(16, 16, 22, 230), width=3)

    return cb


def add_stickman_wrestler(scene, joints, palette, facing_rot=None, mood="fierce", show_belt=False, head_rot_override=None):
    """
    Render a full 3D articulated stickman wrestler from a dict of 3D joint positions:
    pelvis, chest, head, l_shoulder, r_shoulder, l_elbow, r_elbow, l_hand, r_hand,
    l_hip, r_hip, l_knee, r_knee, l_foot, r_foot.
    """
    body_c = palette["body"]
    trunk_c = palette["trunks"]
    accent_c = palette["accent"]
    boot_c = palette["boots"]
    glove_l = palette["glove_l"]
    glove_r = palette["glove_r"]
    is_ref = palette.get("is_ref", False)

    pelvis = np.asarray(joints["pelvis"], dtype=np.float32)
    chest = np.asarray(joints["chest"], dtype=np.float32)
    head = np.asarray(joints["head"], dtype=np.float32)

    # 1. Athletic 3D Stickman Torso (waist/trunks + upper chest)
    mid_torso = pelvis * 0.42 + chest * 0.58
    if is_ref:
        # Black-and-white striped referee shirt!
        for k in range(4):
            u0 = k / 4.0
            u1 = (k + 1) / 4.0
            p0 = pelvis * (1.0 - u0) + chest * u0
            p1 = pelvis * (1.0 - u1) + chest * u1
            col = (242, 244, 250) if (k % 2 == 0) else (24, 26, 32)
            add_limb(scene, p0, p1, 0.135, col)
    else:
        add_limb(scene, pelvis, mid_torso, 0.135, trunk_c)
        add_limb(scene, mid_torso, chest, 0.145, body_c)
        # Shoulder/chest armor/strap accent
        add_limb(scene, joints["l_shoulder"], joints["r_shoulder"], 0.082, accent_c, emissive=0.14)
        # Waist belt trim
        waist_p0 = pelvis + np.array([0.0, -0.02, 0.0], dtype=np.float32)
        waist_p1 = pelvis + np.array([0.0, 0.09, 0.0], dtype=np.float32)
        add_limb(scene, waist_p0, waist_p1, 0.148, accent_c, emissive=0.18)

    # 2. Legs (Thighs + Shins + Wrestling Boots)
    add_limb(scene, joints["l_hip"], joints["l_knee"], 0.072, body_c)
    add_limb(scene, joints["r_hip"], joints["r_knee"], 0.072, body_c)
    add_limb(scene, joints["l_knee"], joints["l_foot"], 0.068, boot_c)
    add_limb(scene, joints["r_knee"], joints["r_foot"], 0.068, boot_c)

    # Boots / feet blocks
    I = np.eye(3, dtype=np.float32)
    b_rot = facing_rot if facing_rot is not None else I
    scene.add_box(joints["l_foot"] + np.array([0.0, 0.05, 0.0], dtype=np.float32), (0.17, 0.11, 0.24), b_rot, boot_c)
    scene.add_box(joints["r_foot"] + np.array([0.0, 0.05, 0.0], dtype=np.float32), (0.17, 0.11, 0.24), b_rot, boot_c)

    # 3. Arms (Upper arms + Forearms + Gauntlets/Fists)
    add_limb(scene, joints["l_shoulder"], joints["l_elbow"], 0.064, body_c)
    add_limb(scene, joints["r_shoulder"], joints["r_elbow"], 0.064, body_c)
    add_limb(scene, joints["l_elbow"], joints["l_hand"], 0.060, glove_l, emissive=0.10)
    add_limb(scene, joints["r_elbow"], joints["r_hand"], 0.064, glove_r, emissive=0.22 if palette.get("glow_right") else 0.10)

    # Oversized athletic fists for super clear silhouette
    scene.add_box(joints["l_hand"], (0.15, 0.15, 0.15), b_rot, glove_l, emissive=0.12)
    scene.add_box(joints["r_hand"], (0.16, 0.16, 0.16), b_rot, glove_r,
                  emissive=0.38 if palette.get("glow_right") else 0.12)

    # 4. Neck + 3D Head with expressive face & headband
    add_limb(scene, chest, head, 0.058, body_c)
    head_rot = head_rot_override if head_rot_override is not None else (facing_rot if facing_rot is not None else I)
    face_cb = _draw_wrestler_face_cb({
        "eye_col": palette["eye_col"],
        "band_col": palette["band_col"],
        "mood": mood,
    })
    scene.add_box(head, (0.34, 0.34, 0.34), head_rot, palette["head"],
                  outline=True, emissive=0.06, front_cb=face_cb)

    # 5. Optional 3D Gold WWE Championship Belt raised overhead!
    if show_belt:
        lh = np.asarray(joints["l_hand"], dtype=np.float32)
        rh = np.asarray(joints["r_hand"], dtype=np.float32)
        bc = (lh + rh) * 0.5 + np.array([0.0, 0.12, 0.0], dtype=np.float32)
        # Black leather strap
        scene.add_box(bc, (0.98, 0.22, 0.08), head_rot, (24, 24, 30), outline=True)
        # Gleaming gold main championship plate
        scene.add_box(bc + np.array([0.0, 0.02, 0.05], dtype=np.float32), (0.44, 0.34, 0.09), head_rot,
                      (255, 212, 52), outline=True, emissive=0.68)
        # Side gold plates
        scene.add_box(bc + np.array([-0.32, 0.0, 0.04], dtype=np.float32), (0.16, 0.20, 0.07), head_rot,
                      (245, 192, 42), outline=True, emissive=0.55)
        scene.add_box(bc + np.array([0.32, 0.0, 0.04], dtype=np.float32), (0.16, 0.20, 0.07), head_rot,
                      (245, 192, 42), outline=True, emissive=0.55)


# Wrestler Color Palettes (unmistakable silhouette contrast!)
ROMAN_PALETTE = {
    "head": (52, 54, 66),
    "body": (34, 36, 46),
    "trunks": (22, 24, 32),
    "accent": (228, 38, 52),     # Crimson Tribal Chief trim
    "boots": (20, 22, 28),
    "glove_l": (44, 46, 56),
    "glove_r": (245, 44, 52),    # Iconic Red Superman Punch / Spear Gauntlet!
    "glow_right": True,
    "band_col": (228, 38, 52, 255),
    "eye_col": (255, 224, 120, 255),
}

CODY_PALETTE = {
    "head": (242, 245, 252),
    "body": (232, 238, 250),
    "trunks": (34, 96, 238),     # Royal Blue American Nightmare gear
    "accent": (252, 206, 52),    # Championship Gold trim
    "boots": (32, 88, 228),
    "glove_l": (252, 206, 52),
    "glove_r": (252, 206, 52),
    "glow_right": False,
    "band_col": (34, 96, 238, 255),
    "eye_col": (34, 96, 238, 255),
}

REF_PALETTE = {
    "head": (220, 210, 196),
    "body": (238, 240, 246),
    "trunks": (24, 26, 32),
    "accent": (24, 26, 32),
    "boots": (18, 20, 26),
    "glove_l": (220, 205, 190),
    "glove_r": (220, 205, 190),
    "glow_right": False,
    "is_ref": True,
    "band_col": (24, 26, 34, 255),
    "eye_col": (20, 22, 30, 255),
}


# =========================================================================
# POSE BUILDER (LOCAL-SPACE POSE -> WORLD SPACE)
# =========================================================================
def build_standing_pose(pos_xyz, yaw_deg=0.0, pitch_deg=0.0, roll_deg=0.0,
                        crouch=0.0, bounce=0.0,
                        l_arm=(0.25, 0.25, 0.35), r_arm=(-0.25, 0.25, 0.35),
                        l_elbow_off=(0.15, -0.18, 0.16), r_elbow_off=(-0.15, -0.18, 0.16),
                        stride=0.0, kick_r=0.0):
    """
    Build an articulated standing/fighting/lunging pose in local space (+Z = forward, +Y = up),
    then transform by yaw/pitch/roll and translate to pos_xyz.
    """
    hip_y = max(0.32, 0.92 - crouch * 0.28 + bounce)
    chest_y = hip_y + 0.56
    head_y = chest_y + 0.30

    local = {
        "pelvis": np.array([0.0, hip_y, 0.0], dtype=np.float32),
        "chest": np.array([0.0, chest_y, 0.04], dtype=np.float32),
        "head": np.array([0.0, head_y, 0.06], dtype=np.float32),
        "l_shoulder": np.array([0.22, chest_y - 0.04, 0.02], dtype=np.float32),
        "r_shoulder": np.array([-0.22, chest_y - 0.04, 0.02], dtype=np.float32),
        "l_hip": np.array([0.13, hip_y - 0.04, 0.0], dtype=np.float32),
        "r_hip": np.array([-0.13, hip_y - 0.04, 0.0], dtype=np.float32),
        "l_knee": np.array([0.18, hip_y * 0.52, 0.10 + stride * 0.24], dtype=np.float32),
        "r_knee": np.array([-0.18, hip_y * 0.52 + kick_r * 0.45, 0.10 - stride * 0.24 + kick_r * 0.48], dtype=np.float32),
        "l_foot": np.array([0.21, 0.02, -0.06 + stride * 0.35], dtype=np.float32),
        "r_foot": np.array([-0.21, 0.02 + kick_r * 0.85, 0.06 - stride * 0.35 + kick_r * 0.95], dtype=np.float32),
    }

    local["l_elbow"] = local["l_shoulder"] + np.array(l_elbow_off, dtype=np.float32)
    local["r_elbow"] = local["r_shoulder"] + np.array(r_elbow_off, dtype=np.float32)
    local["l_hand"] = local["l_shoulder"] + np.array(l_arm, dtype=np.float32)
    local["r_hand"] = local["r_shoulder"] + np.array(r_arm, dtype=np.float32)

    rmat = rot_y(yaw_deg) @ rot_x(pitch_deg) @ rot_z(roll_deg)
    origin = np.asarray(pos_xyz, dtype=np.float32)
    out = {}
    for k, pt in local.items():
        # Rotate around pelvis if pitched/rolled strongly
        if abs(pitch_deg) > 1.0 or abs(roll_deg) > 1.0:
            piv = np.array([0.0, hip_y, 0.0], dtype=np.float32)
            out[k] = origin + piv + (rmat @ (pt - piv))
        else:
            out[k] = origin + (rmat @ pt)
    return out, rmat


def build_lying_pose(pos_xyz, yaw_deg=0.0, bounce_y=0.0, kickout=0.0):
    """Build a wrestler lying flat on his back on the canvas (Y ~ 0.10), with optional 2.9 kickout explosion."""
    y0 = 0.11 + bounce_y
    ko = clamp(kickout, 0.0, 1.0)
    local = {
        "pelvis": np.array([0.0, y0, 0.0], dtype=np.float32),
        "chest": np.array([0.0, y0 + ko * 0.38, -0.52], dtype=np.float32),
        "head": np.array([0.0, y0 + 0.08 + ko * 0.56, -0.82], dtype=np.float32),
        "l_shoulder": np.array([0.22, y0 + ko * 0.34, -0.48], dtype=np.float32),
        "r_shoulder": np.array([-0.22, y0 + ko * 0.44, -0.48], dtype=np.float32),
        "l_elbow": np.array([0.48, y0 + 0.04 + ko * 0.58, -0.42], dtype=np.float32),
        "r_elbow": np.array([-0.46, y0 + 0.06 + ko * 0.68, -0.38], dtype=np.float32),
        "l_hand": np.array([0.72, y0 + 0.05 + ko * 0.92, -0.25], dtype=np.float32),
        "r_hand": np.array([-0.68, y0 + 0.08 + ko * 1.05, -0.22], dtype=np.float32),
        "l_hip": np.array([0.14, y0, 0.06], dtype=np.float32),
        "r_hip": np.array([-0.14, y0, 0.06], dtype=np.float32),
        "l_knee": np.array([0.20, y0 + 0.12 + ko * 0.25, 0.46], dtype=np.float32),
        "r_knee": np.array([-0.22, y0 + 0.18 + ko * 0.12, 0.48], dtype=np.float32),
        "l_foot": np.array([0.24, y0 + 0.02, 0.88], dtype=np.float32),
        "r_foot": np.array([-0.26, y0 + 0.06, 0.90], dtype=np.float32),
    }
    rmat = rot_y(yaw_deg)
    origin = np.asarray(pos_xyz, dtype=np.float32)
    out = {k: origin + (rmat @ pt) for k, pt in local.items()}
    return out, rmat @ rot_x(-75.0)


def build_referee_count_pose(pos_xyz, yaw_deg, slap_t):
    """Referee kneeling on the mat slamming his right hand down for 1-2-3!"""
    # slap_t in [0, 1]: 0 = arm raised high, 1 = hand slammed onto mat!
    arm_y = lerp(0.88, 0.06, slap_t)
    arm_z = lerp(0.22, 0.52, slap_t)
    local = {
        "pelvis": np.array([0.0, 0.42, 0.0], dtype=np.float32),
        "chest": np.array([0.0, 0.78, 0.24], dtype=np.float32),
        "head": np.array([0.0, 0.96, 0.42], dtype=np.float32),
        "l_shoulder": np.array([0.20, 0.76, 0.22], dtype=np.float32),
        "r_shoulder": np.array([-0.20, 0.76, 0.22], dtype=np.float32),
        "l_elbow": np.array([0.30, 0.44, 0.34], dtype=np.float32),
        "l_hand": np.array([0.28, 0.08, 0.44], dtype=np.float32),
        "r_elbow": np.array([-0.34, lerp(0.86, 0.36, slap_t), 0.34], dtype=np.float32),
        "r_hand": np.array([-0.26, arm_y, arm_z], dtype=np.float32),
        "l_hip": np.array([0.13, 0.38, -0.02], dtype=np.float32),
        "r_hip": np.array([-0.13, 0.38, -0.02], dtype=np.float32),
        "l_knee": np.array([0.18, 0.08, 0.16], dtype=np.float32),
        "r_knee": np.array([-0.18, 0.08, 0.14], dtype=np.float32),
        "l_foot": np.array([0.18, 0.05, -0.32], dtype=np.float32),
        "r_foot": np.array([-0.18, 0.05, -0.34], dtype=np.float32),
    }
    rmat = rot_y(yaw_deg)
    origin = np.asarray(pos_xyz, dtype=np.float32)
    out = {k: origin + (rmat @ pt) for k, pt in local.items()}
    return out, rmat @ rot_x(25.0)


# =========================================================================
# 3D IMPACT SHOCKWAVE, SPARKS & CONFETTI FX
# =========================================================================
def add_3d_shockwave(scene, center_xz, progress, color=(255, 210, 62), max_r=2.1):
    """Add an expanding 3D ring on the ring canvas."""
    if progress <= 0.0 or progress >= 1.0:
        return
    r_out = lerp(0.25, max_r, ease_out_cubic(progress))
    r_in = max(0.08, r_out - lerp(0.26, 0.06, progress))
    alpha = int((1.0 - progress) * 215)
    segs = 14
    cx, cz = center_xz
    y = 0.04
    for i in range(segs):
        a0 = (2.0 * math.pi * i) / segs
        a1 = (2.0 * math.pi * (i + 1)) / segs
        pts = [
            [cx + math.cos(a0) * r_in, y, cz + math.sin(a0) * r_in],
            [cx + math.cos(a0) * r_out, y, cz + math.sin(a0) * r_out],
            [cx + math.cos(a1) * r_out, y, cz + math.sin(a1) * r_out],
            [cx + math.cos(a1) * r_in, y, cz + math.sin(a1) * r_in],
        ]
        scene.add_quad(pts, color, emissive=0.95, alpha=alpha, z_bias=-0.05)


def add_3d_confetti(scene, total_t, count=36):
    """3D golden & white WrestleMania victory confetti raining over the ring."""
    for k in range(count):
        sx = math.sin(k * 12.7 + 1.3) * 3.1
        sz = math.cos(k * 9.3 + 2.1) * 2.8
        speed = 0.75 + (k % 5) * 0.22
        y = 4.6 - ((total_t * speed + k * 0.37) % 4.5)
        cx = sx + math.sin(total_t * 2.4 + k) * 0.35
        cz = sz + math.cos(total_t * 2.1 + k) * 0.28
        rmat = rot_y(total_t * 140.0 + k * 45.0) @ rot_x(total_t * 110.0 + k * 33.0)
        col = (255, 214, 58) if (k % 3 != 0) else ((255, 255, 255) if (k % 2 == 0) else (72, 162, 255))
        scene.add_box((cx, y, cz), (0.14, 0.03, 0.09), rmat, col, outline=False, emissive=0.88)


def add_3d_impact_debris(scene, center_xz, progress, count=18):
    """Flying 3D wood splinters & canvas dust particles bursting from a brutal mat slam."""
    if progress <= 0.0 or progress >= 1.0:
        return
    cx, cz = center_xz
    for k in range(count):
        ang = (k / float(count)) * math.tau + (k % 3) * 0.27
        spd = 1.15 + (k % 5) * 0.42
        vy = 1.65 + (k % 4) * 0.48
        px = cx + math.cos(ang) * spd * progress
        pz = cz + math.sin(ang) * spd * progress
        py = max(0.05, 0.14 + vy * progress - 2.35 * (progress ** 2))
        rmat = rot_y(progress * 320.0 + k * 55.0) @ rot_z(progress * 260.0 + k * 31.0)
        if k % 3 == 0:
            col = (218, 162, 92)   # Wood splinter
            sz = (0.14, 0.04, 0.05)
        elif k % 3 == 1:
            col = (255, 198, 68)   # Impact spark
            sz = (0.08, 0.08, 0.08)
        else:
            col = (232, 236, 246)  # Canvas dust puff
            sz = (0.10, 0.06, 0.10)
        scene.add_box((px, py, pz), sz, rmat, col, outline=False, emissive=0.78)


# =========================================================================
# MATCH ACTION RESOLVER & CHOREOGRAPHY (WM40 + WWE EXPOSED STORYTELLING)
# =========================================================================
EXPOSED_ACTIONS = {
    "expose_hook",
    "ring_xray_expose",
    "brutal_slam_xray",
    "secret_signal_closeup",
    "tuck_and_protect",
    "expose_verdict_cta",
}

VALID_ACTIONS = {
    "staredown",
    "strike_exchange",
    "spear_impact",
    "pinfall_kickout",
    "finisher_slam",
    "pinfall_win",
    "celebration",
    "commentator_recap",
    *EXPOSED_ACTIONS,
}

ACTION_BADGES = {
    "staredown": "STAREDOWN",
    "strike_exchange": "STRIKE EXCHANGE",
    "spear_impact": "SPEAR IMPACT!",
    "pinfall_kickout": "2.9 KICKOUT!",
    "finisher_slam": "CROSS RHODES!",
    "pinfall_win": "1-2-3 PINFALL!",
    "celebration": "NEW CHAMPION!",
    "commentator_recap": "MATCH RECAP",
    "expose_hook": "MYTH BUSTED #01",
    "ring_xray_expose": "UNDER THE CANVAS",
    "brutal_slam_xray": "THE DARK TRUTH",
    "secret_signal_closeup": "THE GOOD SIDE",
    "tuck_and_protect": "ELITE SKILL",
    "expose_verdict_cta": "THE VERDICT",
}


def resolve_wwe_action(sc, scene_idx):
    ov = str(sc.get("overrideAction") or sc.get("action") or "").strip().lower()
    if ov in VALID_ACTIONS:
        return ov
    txt = f"{sc.get('label', '')} {sc.get('title', '')} {sc.get('spoken', '')} {sc.get('body', '')}".lower()
    # WWE Exposed storytelling auto-detection
    if any(k in txt for k in ("under the ring", "plywood", "hidden mic", "stiff spring", "x-ray", "xray")):
        return "ring_xray_expose"
    if any(k in txt for k in ("450", "four hundred fifty", "spine", "dark truth", "brutal truth", "300 nights", "three hundred nights")):
        return "brutal_slam_xray"
    if any(k in txt for k in ("squeeze", "are you okay", "you good", "good side", "brotherhood")):
        return "secret_signal_closeup"
    if any(k in txt for k in ("tuck", "chin", "shield", "slap the mat", "safe landing", "protect")):
        return "tuck_and_protect"
    if any(k in txt for k in ("scripted", "trust are real", "expose real", "part 2", "verdict")):
        return "expose_verdict_cta"
    if any(k in txt for k in ("wwe is fake", "myth busted", "says wwe is fake")):
        return "expose_hook"
    # Classic WM40 match auto-detection
    if any(k in txt for k in ("spear", "tackle", "explodes", "collision", "impacts")):
        return "spear_impact"
    if any(k in txt for k in ("kickout", "kicks out", "2.9", "two count", "survives")):
        return "pinfall_kickout"
    if any(k in txt for k in ("cross rhodes", "finisher", "slam", "reversal", "ducks", "superman")):
        return "finisher_slam"
    if any(k in txt for k in ("one, two, three", "1-2-3", "three!", "pinfall", "reign is over")):
        return "pinfall_win"
    if any(k in txt for k in ("celebrat", "raises the gold", "gold", "belt", "finishes the story", "champion")):
        return "celebration"
    if any(k in txt for k in ("comment", "next", "recap", "what a war", "which legendary")):
        return "commentator_recap"
    if any(k in txt for k in ("bell", "punch", "strike", "fires back", "clothesline", "exchange")):
        return "strike_exchange"
    order = [
        "staredown", "strike_exchange", "spear_impact", "pinfall_kickout",
        "finisher_slam", "pinfall_win", "celebration", "commentator_recap"
    ]
    return order[scene_idx % len(order)]


def _compute_match_choreography(action, p, total_t):
    """
    Compute world poses for Roman (Wrestler A), Cody (Wrestler B), optional Referee,
    Broadcast Camera, and special FX state for the given WWE match action and progress p in [0, 1].
    """
    ep = ease_in_out_cubic(p)
    bounce = abs(math.sin(total_t * 6.5)) * 0.05
    fx = {
        "shockwaves": [],
        "debris": [],
        "count_text": None,
        "bell_flash": 0.0,
        "confetti": False,
        "banner": None,
        "xray_callouts": None,
        "squeeze_fx": None,
        "protect_halo": None,
        "fist_burst": None,
    }
    ref_pose = None
    roman_mood = "fierce"
    cody_mood = "fierce"
    ref_mood = "fierce"
    cody_belt = False
    roman_head_rot = None
    cody_head_rot = None

    if action == "expose_hook":
        # Dramatic low-angle dolly push-in: 2 wrestlers face off; Wrestler A gestures emphatically to ring floor & camera!
        rx = lerp(-1.18, -0.82, ep)
        cx = lerp(1.18, 0.92, ep)
        # Wrestler A raises arm then points sharply down at the canvas floor ("look under the ring!")
        if p < 0.38:
            u = ease_in_out_cubic(p / 0.38)
            r_arm = (-0.18, lerp(0.18, 0.56, u), lerp(0.42, 0.62, u))
            r_elb = (-0.22, lerp(-0.08, 0.22, u), lerp(0.20, 0.28, u))
            r_yaw = lerp(74.0, 42.0, u)
            r_pitch = lerp(6.0, 12.0, u)
        else:
            u = ease_out_cubic((p - 0.38) / 0.62)
            point_pulse = math.sin(u * math.pi * 3.0) * 0.07
            r_arm = (-0.14, lerp(0.56, -0.46, u) + point_pulse, lerp(0.62, 0.78, u))
            r_elb = (-0.18, lerp(0.22, -0.22, u), lerp(0.28, 0.38, u))
            r_yaw = lerp(42.0, 26.0, u)
            r_pitch = lerp(12.0, 20.0, u)
        roman_pose = build_standing_pose(
            (rx, 0.0, 0.12), yaw_deg=r_yaw, pitch_deg=r_pitch, crouch=0.18, bounce=bounce * 0.75,
            l_arm=(0.28, 0.10, 0.38), r_arm=r_arm, r_elbow_off=r_elb, stride=0.30
        )
        cody_pose = build_standing_pose(
            (cx, 0.0, -0.05), yaw_deg=lerp(-82.0, -56.0, ep), pitch_deg=6.0, crouch=0.16, bounce=bounce * 0.85,
            l_arm=(0.24, 0.26 + math.sin(total_t * 4.5) * 0.06, 0.52),
            r_arm=(-0.26, 0.14, 0.42), stride=0.28
        )
        roman_mood = "focused"
        cody_mood = "fierce"
        # Clean dramatic low-angle dolly push-in
        ang = math.radians(lerp(-14.0, 10.0, ep))
        dist = lerp(8.35, 6.75, ep)
        cam_pos = (math.sin(ang) * dist, lerp(2.15, 1.85, ep), math.cos(ang) * dist)
        cam_tgt = (0.0, 1.05, 0.05)
        fov = 45.0
        if p >= 0.08:
            fx["banner"] = {
                "style": "gold_stamp",
                "title": "MYTH BUSTED #01",
                "sub": "IS WWE REALLY FAKE?",
                "alpha": ease_out_cubic(clamp((p - 0.08) / 0.18, 0.0, 1.0)),
            }

    elif action == "ring_xray_expose":
        # Signature 3D X-Ray Cutaway Shot! Camera swoops low in front of sliced apron exposing steel, plywood, spring & mic!
        stomp_phase = (total_t * 1.9) % 1.0
        stomp_lift = math.sin(stomp_phase * math.pi) * 0.32 if stomp_phase < 0.5 else 0.0
        roman_pose = build_standing_pose(
            (-0.85, 0.0, -0.35), yaw_deg=24.0, pitch_deg=8.0, crouch=0.16, bounce=0.0,
            l_arm=(0.24, 0.14, 0.40), r_arm=(-0.22, -0.25, 0.55), kick_r=stomp_lift
        )
        cody_pose = build_standing_pose(
            (0.95, 0.0, -0.45), yaw_deg=-26.0, pitch_deg=6.0, crouch=0.18, bounce=bounce * 0.5,
            l_arm=(0.26, 0.20, 0.42), r_arm=(-0.24, 0.16, 0.44), stride=0.20
        )
        roman_mood = "focused"
        cody_mood = "focused"
        # Low sweeping cutaway camera keeping entire under-ring structure framed between y=340..860!
        cam_pos = (lerp(-2.15, 1.85, ep), lerp(0.55, 0.38, ep), lerp(9.65, 8.95, ep))
        cam_tgt = (0.05, -0.42, 0.15)
        fov = 46.5
        fx["xray_callouts"] = {
            "progress": ease_out_cubic(clamp((p - 0.10) / 0.25, 0.0, 1.0)),
            "anchors": [
                ("PLYWOOD", (-1.55, -0.10, 3.12), "tl", (248, 186, 86)),
                ("STEEL BEAMS", (1.65, -0.26, 2.70), "tr", (72, 224, 255)),
                ("1 STIFF SPRING", (-0.15, -0.68, 1.08), "bl", (232, 238, 252)),
                ("HIDDEN MIC", (1.52, -0.64, 1.96), "br", (255, 82, 108)),
            ],
        }

    elif action == "brutal_slam_xray":
        # The Dark Side (Real Pain)! High 3D Powerbomb lift -> crushing impact at p=0.48 -> hit-stop, shake, debris & 450 LBS telemetry!
        if p < 0.34:
            u = ease_in_out_cubic(p / 0.34)
            # Roman hoists Cody high overhead!
            roman_pose = build_standing_pose(
                (-0.18, 0.0, 0.0), yaw_deg=72.0, pitch_deg=lerp(18.0, -14.0, u),
                crouch=lerp(0.55, 0.08, u),
                l_arm=(0.24, lerp(0.25, 0.88, u), lerp(0.45, 0.28, u)),
                r_arm=(-0.24, lerp(0.25, 0.88, u), lerp(0.45, 0.28, u)),
                l_elbow_off=(0.26, lerp(0.05, 0.52, u), 0.18),
                r_elbow_off=(-0.26, lerp(0.05, 0.52, u), 0.18),
                stride=0.35
            )
            lift_y = lerp(0.65, 2.28, u)
            cody_pose = build_lying_pose((lerp(0.32, 0.08, u), lift_y, 0.0), yaw_deg=82.0, kickout=0.22 + 0.14 * math.sin(u * math.pi * 2.0))
            cody_mood = "shock"
            cam_pos = (lerp(-1.55, -0.45, u), lerp(2.25, 2.75, u), lerp(7.85, 7.15, u))
            cam_tgt = (0.05, lerp(1.05, 1.48, u), 0.0)
        elif p < 0.48:
            u = (p - 0.34) / 0.14
            au = u * u  # Accelerating gravity slam drive!
            roman_pose = build_standing_pose(
                (lerp(-0.18, 0.05, au), 0.0, 0.0), yaw_deg=78.0, pitch_deg=lerp(-14.0, 48.0, au),
                crouch=lerp(0.10, 0.72, au),
                l_arm=(0.22, lerp(0.88, -0.35, au), lerp(0.28, 0.68, au)),
                r_arm=(-0.22, lerp(0.88, -0.35, au), lerp(0.28, 0.68, au)),
                stride=0.45
            )
            cody_pose = build_lying_pose((lerp(0.08, 0.46, au), lerp(2.28, 0.08, au), 0.0), yaw_deg=86.0, kickout=0.10 * (1.0 - au))
            cody_mood = "shock"
            cam_pos = (lerp(-0.45, 0.18, au), lerp(2.75, 2.15, au), lerp(7.15, 6.45, au))
            cam_tgt = (lerp(0.05, 0.35, au), lerp(1.48, 0.72, au), 0.0)
        else:
            # Impact beat! Brief slow-mo hit-stop feel (0.48..0.56) then recoil & bounce
            raw_u = (p - 0.48) / 0.52
            # Subtle hit-stop time warp right at impact
            u = raw_u * 0.45 if raw_u < 0.16 else clamp(0.072 + (raw_u - 0.16) * 1.10, 0.0, 1.0)
            eu = ease_out_cubic(u)
            mat_b = abs(math.sin(u * math.pi * 2.4)) * 0.24 * max(0.0, 1.0 - u * 1.45)
            cody_pose = build_lying_pose((lerp(0.46, 0.62, eu), 0.0, 0.0), yaw_deg=88.0, bounce_y=mat_b, kickout=0.18 * math.sin(min(1.0, u * 1.8) * math.pi))
            roman_pose = build_standing_pose(
                (lerp(0.05, -0.58, eu), 0.0, lerp(0.0, 0.36, eu)),
                yaw_deg=lerp(78.0, 102.0, eu), pitch_deg=lerp(52.0, 24.0, eu),
                crouch=lerp(0.82, 0.55, eu),
                l_arm=(0.24, lerp(-0.32, 0.08, eu), 0.48),
                r_arm=(-0.22, lerp(-0.32, 0.16, eu), 0.52),
                stride=0.35
            )
            cody_mood = "impact"
            roman_mood = "fierce"
            # Double expanding red + amber shockwave rings + flying 3D debris!
            fx["shockwaves"].append(((0.48, 0.0), clamp(raw_u * 1.55, 0.0, 1.0), (255, 52, 64), 2.75))
            if raw_u > 0.08:
                fx["shockwaves"].append(((0.48, 0.0), clamp((raw_u - 0.08) * 1.45, 0.0, 1.0), (255, 198, 52), 2.15))
            fx["debris"].append(((0.48, 0.0), clamp(raw_u * 1.35, 0.0, 1.0), 20))
            # Crisp decaying camera impact shake!
            shake_env = max(0.0, 1.0 - raw_u * 2.35)
            shake_x = math.sin(raw_u * 68.0) * 0.24 * shake_env
            shake_y = math.cos(raw_u * 54.0) * 0.16 * shake_env
            cam_pos = (0.25 + shake_x + lerp(0.0, 0.75, eu), 2.18 + shake_y, lerp(6.35, 7.15, eu))
            cam_tgt = (0.30, 0.68, 0.0)
            fx["banner"] = {
                "style": "crimson_alert",
                "title": "450 LBS IMPACT!",
                "sub": "300 NIGHTS A YEAR · REAL SPINE FORCE",
                "alpha": ease_out_cubic(clamp(raw_u * 4.5, 0.0, 1.0)),
            }
        fov = 46.0

    elif action == "secret_signal_closeup":
        # The Good Side (Brotherhood & Trust)! Intimate warm-lit close-up: mat headlock + secret hand squeeze + ref checking!
        squeeze_wave = math.sin(clamp((p - 0.18) / 0.55, 0.0, 1.0) * math.pi * 2.0) * 0.035
        nod_t = clamp((p - 0.55) / 0.32, 0.0, 1.0)
        nod_pitch = math.sin(nod_t * math.pi * 2.0) * 16.0 if nod_t > 0.0 else 0.0
        tap_off = math.sin(nod_t * math.pi * 2.0) * 0.08 if nod_t > 0.0 else 0.0

        # Both wrestlers kneeling/grounded in an intimate center-ring headlock with foreground clasped hands!
        clasp_pt = np.array([0.04, 0.54, 0.68], dtype=np.float32)

        roman_joints, roman_rot = build_standing_pose(
            (-0.46, -0.34, 0.10), yaw_deg=48.0, pitch_deg=26.0, crouch=0.88,
            l_arm=(0.40, 0.06, 0.42),
            r_arm=(-0.05, -0.18, 0.62),
            stride=0.18
        )
        # Override foreground clasped hands & knees cleanly onto the mat
        roman_joints["l_knee"] = np.array([-0.64, 0.10, 0.34], dtype=np.float32)
        roman_joints["r_knee"] = np.array([-0.28, 0.10, 0.36], dtype=np.float32)
        roman_joints["l_foot"] = np.array([-0.72, 0.04, -0.18], dtype=np.float32)
        roman_joints["r_foot"] = np.array([-0.38, 0.04, -0.20], dtype=np.float32)
        # Roman's left arm wraps protectively over Cody's shoulder; right hand clasps Cody's hand in front!
        roman_joints["l_elbow"] = np.array([-0.06, 1.04, 0.08], dtype=np.float32)
        roman_joints["l_hand"] = np.array([0.28, 0.92, 0.06], dtype=np.float32)
        roman_joints["r_elbow"] = np.array([-0.30, 0.68, 0.52], dtype=np.float32)
        roman_joints["r_hand"] = clasp_pt + np.array([-0.06 + squeeze_wave, 0.0, 0.02], dtype=np.float32)
        roman_pose = (roman_joints, roman_rot)
        roman_head_rot = rot_y(32.0) @ rot_x(18.0)

        cody_joints, cody_rot = build_standing_pose(
            (0.42, -0.36, 0.14), yaw_deg=-42.0, pitch_deg=24.0, crouch=0.92,
            l_arm=(0.12, -0.16, 0.58),
            r_arm=(-0.28, 0.04, 0.44),
            stride=0.15
        )
        cody_joints["l_knee"] = np.array([0.26, 0.10, 0.38], dtype=np.float32)
        cody_joints["r_knee"] = np.array([0.62, 0.10, 0.34], dtype=np.float32)
        cody_joints["l_foot"] = np.array([0.36, 0.04, -0.18], dtype=np.float32)
        cody_joints["r_foot"] = np.array([0.74, 0.04, -0.16], dtype=np.float32)
        # Cody's left hand clasps Roman's right hand; right hand gives subtle affirmative tap on Roman's forearm!
        cody_joints["l_elbow"] = np.array([0.28, 0.64, 0.54], dtype=np.float32)
        cody_joints["l_hand"] = clasp_pt + np.array([0.06 - squeeze_wave, -0.01, 0.04], dtype=np.float32)
        cody_joints["r_elbow"] = np.array([0.52, 0.72, 0.42], dtype=np.float32)
        cody_joints["r_hand"] = np.array([0.16, 0.62 + tap_off, 0.60], dtype=np.float32)
        cody_pose = (cody_joints, cody_rot)
        cody_head_rot = rot_y(-28.0) @ rot_x(14.0 + nod_pitch)

        roman_mood = "check"
        cody_mood = "respect"
        ref_mood = "check"
        # Striped Referee kneeling closely right beside them in frame checking attentively!
        ref_pose = build_referee_count_pose((1.12, 0.0, -0.58), yaw_deg=-42.0, slap_t=0.14)

        # Warm intimate close-up glide over the mat showing both faces, clasped hands & referee!
        cam_pos = (lerp(-0.78, 0.42, ep), lerp(1.66, 1.48, ep), lerp(4.75, 4.25, ep))
        cam_tgt = (0.18, 0.78, 0.16)
        fov = 44.0
        fx["squeeze_fx"] = {
            "world_pt": clasp_pt,
            "p": p,
            "replied": p >= 0.56,
        }

    elif action == "tuck_and_protect":
        # The Good Side (Split-Second Protection)! Attacker braces fall -> receiver tucks chin & slaps mat wide -> cyan/emerald force waves!
        if p < 0.34:
            u = ease_in_out_cubic(p / 0.34)
            # Fast clothesline / guided backdrop setup with attacker bracing behind receiver's torso
            roman_pose = build_standing_pose(
                (lerp(-1.15, -0.28, u), 0.0, 0.0), yaw_deg=86.0, pitch_deg=14.0 * u, crouch=0.22,
                r_arm=(-0.18, 0.20, lerp(0.38, 0.78, u)),
                l_arm=(0.24, 0.10, lerp(0.32, 0.68, u)),
                stride=0.42
            )
            cody_pose = build_standing_pose(
                (lerp(0.68, 0.25, u), 0.0, 0.0), yaw_deg=-86.0, pitch_deg=-18.0 * u, crouch=0.18,
                l_arm=(0.26, 0.22, 0.42), r_arm=(-0.26, 0.22, 0.42), stride=0.25
            )
            roman_mood = "focused"
            cody_mood = "focused"
        elif p < 0.58:
            u = (p - 0.34) / 0.24
            eu = ease_in_out_cubic(u)
            arc_y = math.sin(u * math.pi) * 0.92
            # Attacker braces & guides the rotation carefully
            roman_pose = build_standing_pose(
                (lerp(-0.28, -0.35, eu), 0.0, 0.12), yaw_deg=92.0, pitch_deg=20.0 * (1.0 - eu), crouch=0.35,
                l_arm=(0.24, 0.26, 0.62), r_arm=(-0.20, 0.12, 0.54), stride=0.30
            )
            # Receiver mid-air rotation with CHIN TUCKED tightly forward toward chest!
            cody_joints, cody_rot = build_standing_pose(
                (lerp(0.25, 0.58, eu), arc_y, 0.0),
                yaw_deg=-90.0, pitch_deg=lerp(-22.0, -96.0, eu), crouch=0.38,
                l_arm=(0.38, 0.18, 0.28), r_arm=(-0.38, 0.18, 0.28)
            )
            # Pull head slightly forward/tucked into chest
            cody_joints["head"] = cody_joints["head"] + np.array([-0.08, 0.10, 0.0], dtype=np.float32)
            cody_pose = (cody_joints, cody_rot)
            cody_head_rot = cody_rot @ rot_x(38.0)
            roman_mood = "focused"
            cody_mood = "focused"
            fx["protect_halo"] = (cody_joints["head"], 0.85)
        else:
            u = (p - 0.58) / 0.42
            eu = ease_out_cubic(u)
            # Flat-back safe landing with BOTH ARMS SLAPPING WIDE on canvas to disperse energy + chin visibly tucked!
            cody_joints, cody_rot = build_lying_pose((0.64, 0.0, 0.0), yaw_deg=90.0, bounce_y=0.04 * max(0.0, 1.0 - u * 2.5))
            # Chin tucked upward off canvas so head NEVER hits the wood!
            cody_joints["head"] = cody_joints["head"] + np.array([0.08, 0.18, 0.0], dtype=np.float32)
            # Wide flat palm slaps out to both sides of the mat!
            slap_y = lerp(0.22, 0.05, clamp(u * 4.5, 0.0, 1.0))
            cody_joints["l_elbow"] = np.array([0.24, slap_y + 0.04, 0.52], dtype=np.float32)
            cody_joints["l_hand"] = np.array([0.22, slap_y, 0.96], dtype=np.float32)
            cody_joints["r_elbow"] = np.array([0.24, slap_y + 0.04, -0.52], dtype=np.float32)
            cody_joints["r_hand"] = np.array([0.22, slap_y, -0.96], dtype=np.float32)
            cody_pose = (cody_joints, cody_rot)
            cody_head_rot = rot_y(90.0) @ rot_x(-38.0)
            roman_pose = build_standing_pose(
                (lerp(-0.35, -0.82, eu), 0.0, 0.18), yaw_deg=95.0, pitch_deg=12.0, crouch=0.25,
                l_arm=(0.24, 0.08, 0.40), r_arm=(-0.22, 0.12, 0.42), stride=0.25
            )
            roman_mood = "check"
            cody_mood = "respect"
            # Double expanding cyan & emerald force-dispersion waves across the mat!
            fx["shockwaves"].append(((0.48, 0.0), clamp(u * 1.45, 0.0, 1.0), (52, 232, 192), 2.55))
            if u > 0.10:
                fx["shockwaves"].append(((0.48, 0.0), clamp((u - 0.10) * 1.35, 0.0, 1.0), (76, 196, 255), 1.95))
            fx["protect_halo"] = (cody_joints["head"], max(0.25, 1.0 - u * 0.6))

        # Smooth dynamic orbital shot showcasing the full safe-landing form
        ang = math.radians(lerp(-24.0, 22.0, ep))
        dist = lerp(7.25, 6.45, ep)
        cam_pos = (math.sin(ang) * dist, lerp(2.65, 2.30, ep), math.cos(ang) * dist)
        cam_tgt = (0.18, 0.82, 0.0)
        fov = 46.0
        if p >= 0.22:
            fx["banner"] = {
                "style": "emerald_protect",
                "title": "CHIN TUCK · SAFE LANDING",
                "sub": "WIDE ARM SLAP DISPERSES IMPACT FORCE",
                "alpha": ease_out_cubic(clamp((p - 0.22) / 0.20, 0.0, 1.0)),
            }

    elif action == "expose_verdict_cta":
        # Epic Finale & Respect Verdict! Both wrestlers bump fists in center ring & raise arms in mutual respect + golden sparks!
        fx["confetti"] = True
        roman_mood = "respect"
        cody_mood = "respect"
        if p < 0.34:
            u = ease_in_out_cubic(p / 0.34)
            rx = lerp(-1.25, -0.64, u)
            cx = lerp(1.25, 0.64, u)
            roman_pose = build_standing_pose(
                (rx, 0.0, 0.0), yaw_deg=82.0, crouch=0.08, bounce=bounce * 0.4,
                l_arm=(0.24, 0.10, 0.30),
                r_arm=(-0.06, lerp(0.10, 0.14, u), lerp(0.32, 0.58, u)),
                stride=0.22 * (1.0 - u)
            )
            cody_pose = build_standing_pose(
                (cx, 0.0, 0.0), yaw_deg=-82.0, crouch=0.08, bounce=bounce * 0.4,
                l_arm=(0.06, lerp(0.10, 0.14, u), lerp(0.32, 0.58, u)),
                r_arm=(-0.24, 0.10, 0.30),
                stride=0.22 * (1.0 - u)
            )
        elif p < 0.64:
            u = (p - 0.34) / 0.30
            bump = math.sin(min(1.0, u * 1.6) * math.pi) * 0.08
            roman_pose = build_standing_pose(
                (-0.62 + bump, 0.0, 0.0), yaw_deg=78.0, crouch=0.06, bounce=0.0,
                l_arm=(0.26, 0.12, 0.28),
                r_arm=(-0.04, 0.16, 0.62),
                r_elbow_off=(-0.12, 0.02, 0.32)
            )
            cody_pose = build_standing_pose(
                (0.62 - bump, 0.0, 0.0), yaw_deg=-78.0, crouch=0.06, bounce=0.0,
                l_arm=(0.04, 0.16, 0.62),
                l_elbow_off=(0.12, 0.02, 0.32),
                r_arm=(-0.26, 0.12, 0.28)
            )
            fx["fist_burst"] = (np.array([0.0, 1.56, 0.06], dtype=np.float32), clamp(u * 1.4, 0.0, 1.0))
            if u < 0.75:
                fx["shockwaves"].append(((0.0, 0.0), clamp(u * 1.35, 0.0, 1.0), (255, 214, 62), 2.15))
            if u < 0.28:
                fx["bell_flash"] = (1.0 - u / 0.28) * 0.45
        else:
            u = ease_out_back(clamp((p - 0.64) / 0.30, 0.0, 1.0))
            roman_mood = "celebrate"
            cody_mood = "celebrate"
            arm_up = lerp(0.16, 0.92, u)
            roman_pose = build_standing_pose(
                (-0.64, 0.0, 0.0), yaw_deg=lerp(78.0, 18.0, clamp(u, 0.0, 1.0)), crouch=0.05, bounce=bounce * 0.4,
                l_arm=(0.30, arm_up, 0.18), l_elbow_off=(0.28, arm_up * 0.52, 0.12),
                r_arm=(-0.14, 0.16, 0.52)
            )
            cody_pose = build_standing_pose(
                (0.64, 0.0, 0.0), yaw_deg=lerp(-78.0, -18.0, clamp(u, 0.0, 1.0)), crouch=0.05, bounce=bounce * 0.4,
                l_arm=(0.14, 0.16, 0.52),
                r_arm=(-0.30, arm_up, 0.18), r_elbow_off=(-0.28, arm_up * 0.52, 0.12)
            )

        ang = math.radians(lerp(-28.0, 28.0, ep))
        dist = lerp(7.65, 6.45, ep)
        cam_pos = (math.sin(ang) * dist, lerp(2.45, 2.20, ep), math.cos(ang) * dist)
        cam_tgt = (0.0, 1.18, 0.0)
        fov = 46.0
        fx["banner"] = {
            "style": "verdict_gold",
            "title": "SCRIPTED RESULT · 100% REAL PAIN",
            "sub": "BROTHERHOOD & RESPECT IN THE RING",
            "alpha": ease_out_cubic(clamp(p * 3.5, 0.0, 1.0)),
        }

    elif action == "staredown":
        # Center-ring tense staredown, stepping closer nose-to-nose
        rx = lerp(-1.35, -0.72, ep)
        cx = lerp(1.35, 0.72, ep)
        taunt = math.sin(total_t * 4.2) * 0.14
        roman_pose = build_standing_pose(
            (rx, 0.0, 0.0), yaw_deg=90.0, crouch=0.12, bounce=bounce,
            l_arm=(0.24, 0.10, 0.34), r_arm=(-0.20, 0.24 + taunt, 0.48), stride=0.25
        )
        cody_pose = build_standing_pose(
            (cx, 0.0, 0.0), yaw_deg=-90.0, crouch=0.14, bounce=bounce * 0.9,
            l_arm=(0.22, 0.22 - taunt, 0.46), r_arm=(-0.24, 0.14, 0.36), stride=0.25
        )
        ang = math.radians(lerp(-18.0, 16.0, ep))
        dist = lerp(9.4, 8.2, ep)
        cam_pos = (math.sin(ang) * dist, lerp(3.45, 2.95, ep), math.cos(ang) * dist)
        cam_tgt = (0.0, 1.05, 0.0)
        fov = 46.0

    elif action == "strike_exchange":
        # 3-beat rapid strike & counter-kick exchange
        if p < 0.35:
            u = p / 0.35
            punch = math.sin(u * math.pi)
            roman_pose = build_standing_pose(
                (lerp(-0.95, -0.45, punch), 0.0, 0.0), yaw_deg=90.0, pitch_deg=10.0 * punch,
                crouch=0.22, r_arm=(-0.12, 0.18, 0.35 + punch * 0.65), l_arm=(0.28, 0.05, 0.20)
            )
            cody_pose = build_standing_pose(
                (lerp(0.85, 1.05, punch), 0.0, 0.0), yaw_deg=-90.0, pitch_deg=-16.0 * punch,
                crouch=0.35 * punch, l_arm=(0.22, 0.26, 0.44), r_arm=(-0.22, 0.20, 0.38)
            )
        elif p < 0.68:
            u = (p - 0.35) / 0.33
            counter = math.sin(u * math.pi)
            roman_pose = build_standing_pose(
                (-0.55 - counter * 0.35, 0.0, 0.0), yaw_deg=90.0, pitch_deg=-18.0 * counter,
                crouch=0.15, r_arm=(-0.35, 0.32, 0.22), l_arm=(0.35, 0.28, 0.20)
            )
            cody_pose = build_standing_pose(
                (lerp(0.80, 0.35, counter), 0.0, 0.0), yaw_deg=-90.0, pitch_deg=12.0 * counter,
                crouch=0.18, kick_r=counter * 0.92,
                l_arm=(0.28, 0.28, 0.42), r_arm=(-0.26, 0.18, 0.56)
            )
            if 0.35 < u < 0.78:
                fx["shockwaves"].append(((0.0, 0.0), (u - 0.35) / 0.43, (95, 190, 255), 1.35))
                roman_mood = "impact"
        else:
            u = (p - 0.68) / 0.32
            eu = ease_out_cubic(u)
            roman_pose = build_standing_pose(
                (lerp(-0.90, -2.05, eu), 0.0, 0.0), yaw_deg=90.0, pitch_deg=-12.0 * (1.0 - eu),
                crouch=0.28, r_arm=(-0.30, 0.15, 0.28), l_arm=(0.32, 0.22, 0.25)
            )
            cody_pose = build_standing_pose(
                (lerp(0.45, 0.15, eu), 0.0, 0.0), yaw_deg=-90.0, crouch=0.16, bounce=bounce,
                l_arm=(0.24, 0.34, 0.50), r_arm=(-0.24, 0.26, 0.45), stride=0.35
            )

        cam_pos = (lerp(-1.4, 1.5, ep), 3.15, lerp(8.5, 7.9, ep))
        cam_tgt = (lerp(0.0, -0.30, ep), 1.00, 0.0)
        fov = 46.0

    elif action == "spear_impact":
        # Roman explodes across the ring in a horizontal diving SPEAR into Cody!
        if p < 0.32:
            u = ease_in_out_cubic(p / 0.32)
            # Roman coiled at left ropes, charging forward
            roman_pose = build_standing_pose(
                (lerp(-2.25, -1.35, u), 0.0, 0.0), yaw_deg=90.0, pitch_deg=lerp(28.0, 44.0, u),
                crouch=0.65, r_arm=(-0.28, -0.05, 0.42), l_arm=(0.28, -0.05, 0.42), stride=0.55
            )
            cody_pose = build_standing_pose(
                (lerp(0.75, 0.42, u), 0.0, 0.0), yaw_deg=-90.0, crouch=0.15, bounce=bounce,
                l_arm=(0.24, 0.24, 0.40), r_arm=(-0.24, 0.24, 0.40)
            )
            cam_pos = (lerp(-1.8, -0.3, u), 3.05, lerp(8.8, 7.8, u))
            cam_tgt = (lerp(-0.6, 0.1, u), 0.95, 0.0)
        elif p < 0.56:
            u = (p - 0.32) / 0.24
            eu = ease_out_cubic(u)
            # Full horizontal diving SPEAR tackle!
            roman_pose = build_standing_pose(
                (lerp(-1.35, 0.32, eu), lerp(0.18, 0.42, math.sin(u * math.pi)), 0.0),
                yaw_deg=90.0, pitch_deg=76.0, crouch=0.20,
                r_arm=(-0.24, 0.22, 0.72), l_arm=(0.24, 0.22, 0.72), stride=-0.45
            )
            # Cody caught mid-air bending backward!
            hit_u = clamp((u - 0.55) / 0.45, 0.0, 1.0)
            cody_pose = build_standing_pose(
                (lerp(0.42, 0.88, hit_u), hit_u * 0.26, 0.0),
                yaw_deg=-90.0, pitch_deg=-52.0 * hit_u, crouch=0.10,
                l_arm=(0.35, 0.48, -0.15), r_arm=(-0.35, 0.48, -0.15)
            )
            cody_mood = "impact"
            cam_pos = (lerp(-0.3, 0.45, eu), 2.90, lerp(7.8, 6.8, eu))
            cam_tgt = (lerp(0.1, 0.65, eu), 0.88, 0.0)
        else:
            u = (p - 0.56) / 0.44
            mat_bounce = abs(math.sin(u * math.pi * 2.2)) * 0.18 * max(0.0, 1.0 - u * 1.6)
            cody_pose = build_lying_pose((lerp(0.92, 1.15, ease_out_cubic(u)), 0.0, 0.0),
                                         yaw_deg=90.0, bounce_y=mat_bounce)
            roman_pose = build_standing_pose(
                (lerp(0.45, 0.22, ease_out_cubic(u)), 0.0, 0.48),
                yaw_deg=115.0, pitch_deg=lerp(52.0, 18.0, ease_out_cubic(u)),
                crouch=lerp(0.85, 0.42, ease_out_cubic(u)),
                r_arm=(-0.22, 0.38, 0.48), l_arm=(0.28, -0.10, 0.30)
            )
            cody_mood = "impact"
            fx["shockwaves"].append(((0.95, 0.0), clamp(u * 1.45, 0.0, 1.0), (255, 68, 58), 2.35))
            # Brief impact micro-shake (decays fast!)
            shake = math.sin(u * 55.0) * 0.20 * max(0.0, 1.0 - u * 2.6)
            cam_pos = (0.55 + shake, 2.85 + abs(shake) * 0.5, lerp(6.8, 7.5, u))
            cam_tgt = (0.72, 0.60, 0.0)
        fov = 46.0

    elif action == "pinfall_kickout":
        # Roman hooks Cody's leg; Referee counts 1... 2... then Cody explodes out at 2.9!
        if p < 0.68:
            cody_pose = build_lying_pose((0.35, 0.0, 0.0), yaw_deg=90.0, kickout=0.0)
            roman_pose = build_standing_pose(
                (0.28, 0.0, 0.42), yaw_deg=175.0, pitch_deg=62.0, crouch=0.95,
                l_arm=(0.24, -0.12, 0.56), r_arm=(-0.24, -0.12, 0.56)
            )
            # Referee count timing: 1 at p=0.22, 2 at p=0.52
            if p < 0.36:
                slap = math.sin(clamp((p - 0.06) / 0.22, 0.0, 1.0) * math.pi)
                if p >= 0.18:
                    fx["count_text"] = "1!"
            else:
                slap = math.sin(clamp((p - 0.36) / 0.22, 0.0, 1.0) * math.pi)
                if p >= 0.48:
                    fx["count_text"] = "2!"
            ref_pose = build_referee_count_pose((1.15, 0.0, -0.82), yaw_deg=-28.0, slap_t=slap)
            cam_pos = (lerp(-0.95, 0.55, p / 0.68), 2.85, lerp(6.8, 6.2, p / 0.68))
            cam_tgt = (0.35, 0.50, -0.05)
        else:
            u = (p - 0.68) / 0.32
            eu = ease_out_cubic(u)
            cody_pose = build_lying_pose((0.35, 0.0, 0.0), yaw_deg=90.0, kickout=eu)
            roman_pose = build_standing_pose(
                (lerp(0.28, -0.85, eu), eu * 0.22 * (1.0 - eu) * 4.0, lerp(0.42, 0.95, eu)),
                yaw_deg=145.0, pitch_deg=-26.0 * (1.0 - eu * 0.5), crouch=0.45,
                l_arm=(0.38, 0.45, 0.12), r_arm=(-0.38, 0.45, 0.12)
            )
            ref_pose = build_referee_count_pose((1.15, 0.0, -0.92 - eu * 0.20), yaw_deg=-28.0, slap_t=0.0)
            fx["count_text"] = "2.9 KICKOUT!"
            fx["shockwaves"].append(((0.35, 0.0), eu, (72, 198, 255), 2.10))
            roman_mood = "impact"
            cam_pos = (0.55, lerp(2.85, 3.10, eu), lerp(6.2, 7.2, eu))
            cam_tgt = (0.20, 0.65, 0.0)
        fov = 44.0

    elif action == "finisher_slam":
        # Cody ducks Roman's Superman Punch -> spins & hits CROSS RHODES slam!
        if p < 0.28:
            u = p / 0.28
            eu = ease_in_out_cubic(u)
            # Roman leaps with Superman Punch; Cody ducks cleanly under!
            roman_pose = build_standing_pose(
                (lerp(-1.25, -0.15, eu), math.sin(u * math.pi) * 0.42, 0.0),
                yaw_deg=90.0, pitch_deg=18.0, crouch=0.12,
                r_arm=(-0.10, 0.32, 0.82), l_arm=(0.30, -0.05, 0.18)
            )
            cody_pose = build_standing_pose(
                (lerp(0.85, 0.22, eu), 0.0, 0.0), yaw_deg=-90.0, pitch_deg=24.0 * math.sin(u * math.pi),
                crouch=0.72 * math.sin(u * math.pi) + 0.18,
                l_arm=(0.24, 0.18, 0.46), r_arm=(-0.24, 0.18, 0.46)
            )
            cam_pos = (lerp(-1.4, 0.0, eu), 2.15, lerp(7.2, 6.3, eu))
            cam_tgt = (0.0, 1.05, 0.0)
        elif p < 0.64:
            u = (p - 0.28) / 0.36
            eu = ease_in_out_cubic(u)
            spin = lerp(0.0, 195.0, eu)
            lift = math.sin(u * math.pi) * 0.58
            # Cody locks Roman up and twists through the Cross Rhodes cutter!
            cody_pose = build_standing_pose(
                (0.15, lift * 0.72, 0.0), yaw_deg=-90.0 + spin, pitch_deg=lerp(10.0, -58.0, eu),
                crouch=0.25, l_arm=(0.18, 0.24, 0.56), r_arm=(-0.18, 0.24, 0.56)
            )
            roman_pose = build_standing_pose(
                (-0.18, lift, 0.0), yaw_deg=90.0 + spin, pitch_deg=lerp(20.0, 82.0, eu),
                crouch=0.15, l_arm=(0.36, 0.32, -0.10), r_arm=(-0.36, 0.32, -0.10)
            )
            roman_mood = "impact"
            cam_pos = (lerp(0.0, 1.25, eu), lerp(2.15, 2.45, eu), lerp(6.3, 5.8, eu))
            cam_tgt = (0.0, 1.0 + lift * 0.4, 0.0)
        else:
            u = (p - 0.64) / 0.36
            eu = ease_out_cubic(u)
            mat_b = abs(math.sin(u * math.pi * 2.2)) * 0.16 * max(0.0, 1.0 - u * 1.6)
            roman_pose = build_lying_pose((-0.15, 0.0, 0.0), yaw_deg=-90.0, bounce_y=mat_b)
            cody_pose = build_standing_pose(
                (lerp(0.28, 0.72, eu), 0.0, lerp(0.15, 0.55, eu)),
                yaw_deg=-135.0, crouch=lerp(0.75, 0.28, eu),
                l_arm=(0.32, 0.36, 0.42), r_arm=(-0.32, 0.36, 0.42)
            )
            roman_mood = "impact"
            fx["shockwaves"].append(((-0.10, 0.0), clamp(u * 1.45, 0.0, 1.0), (255, 206, 52), 2.55))
            shake = math.sin(u * 58.0) * 0.22 * max(0.0, 1.0 - u * 2.4)
            cam_pos = (1.25 + shake, 1.95 + abs(shake) * 0.5, lerp(5.8, 6.4, eu))
            cam_tgt = (0.05, 0.62, 0.0)
        fov = 46.0

    elif action == "pinfall_win":
        # Cody hooks Roman's leg — Referee counts 1! 2! 3! RING THE BELL!
        roman_pose = build_lying_pose((-0.15, 0.0, 0.0), yaw_deg=-90.0, kickout=0.0)
        cody_pose = build_standing_pose(
            (-0.10, 0.0, 0.42), yaw_deg=182.0, pitch_deg=60.0, crouch=0.95,
            l_arm=(0.24, -0.10, 0.56), r_arm=(-0.24, -0.10, 0.56)
        )
        roman_mood = "impact"
        # 3 crisp referee mat slaps at p = 0.20, 0.50, 0.80
        if p < 0.34:
            slap = math.sin(clamp((p - 0.05) / 0.20, 0.0, 1.0) * math.pi)
            if p >= 0.16:
                fx["count_text"] = "1!"
        elif p < 0.64:
            slap = math.sin(clamp((p - 0.35) / 0.20, 0.0, 1.0) * math.pi)
            if p >= 0.46:
                fx["count_text"] = "2!"
        else:
            slap = math.sin(clamp((p - 0.65) / 0.20, 0.0, 1.0) * math.pi)
            if p >= 0.76:
                fx["count_text"] = "3! IT'S OVER!"
                fx["bell_flash"] = max(0.0, 1.0 - (p - 0.76) * 4.2)
                fx["shockwaves"].append(((-0.10, 0.0), clamp((p - 0.76) / 0.24, 0.0, 1.0), (255, 214, 52), 2.45))

        ref_pose = build_referee_count_pose((-1.25, 0.0, -0.75), yaw_deg=32.0, slap_t=slap)
        cam_pos = (lerp(1.45, -0.65, ep), lerp(3.05, 2.75, ep), lerp(7.0, 6.2, ep))
        cam_tgt = (-0.20, 0.52, -0.05)
        fov = 45.0

    elif action == "celebration":
        # Cody stands triumphant raising the gleaming 3D Gold Championship Belt overhead + confetti!
        cody_belt = True
        cody_mood = "celebrate"
        fx["confetti"] = True
        raise_u = ease_out_back(clamp(p * 1.4, 0.0, 1.0))
        arm_h = lerp(0.45, 0.92, raise_u)
        cody_pose = build_standing_pose(
            (0.0, 0.0, 0.15), yaw_deg=lerp(-12.0, 12.0, ep), crouch=0.05, bounce=bounce * 0.5,
            l_arm=(0.34, arm_h, 0.16), r_arm=(-0.34, arm_h, 0.16),
            l_elbow_off=(0.30, arm_h * 0.52, 0.10), r_elbow_off=(-0.30, arm_h * 0.52, 0.10),
            stride=0.15
        )
        # Roman sitting/kneeling defeated near the far-left ropes
        roman_pose = build_standing_pose(
            (-2.15, 0.0, -1.45), yaw_deg=42.0, pitch_deg=24.0, crouch=0.98,
            l_arm=(0.24, -0.18, 0.34), r_arm=(-0.24, -0.18, 0.34)
        )
        roman_mood = "impact"
        ang = math.radians(lerp(-22.0, 22.0, ep))
        dist = lerp(7.6, 6.5, ep)
        cam_pos = (math.sin(ang) * dist, lerp(2.45, 2.75, ep), math.cos(ang) * dist)
        cam_tgt = (0.0, 1.35, 0.15)
        fov = 45.0

    else:  # commentator_recap
        # Wide heroic stadium orbit showcasing the full 3D WWE ring & new champion!
        cody_belt = True
        cody_mood = "celebrate"
        fx["confetti"] = True
        sway_arm = math.sin(total_t * 2.8) * 0.06
        cody_pose = build_standing_pose(
            (0.0, 0.0, 0.0), yaw_deg=math.sin(total_t * 1.4) * 18.0, crouch=0.04, bounce=bounce * 0.4,
            l_arm=(0.34, 0.90 + sway_arm, 0.16), r_arm=(-0.34, 0.90 + sway_arm, 0.16),
            l_elbow_off=(0.30, 0.48, 0.10), r_elbow_off=(-0.30, 0.48, 0.10)
        )
        roman_pose = build_standing_pose(
            (-2.35, 0.0, -1.65), yaw_deg=35.0, pitch_deg=15.0, crouch=0.85,
            l_arm=(0.22, -0.12, 0.28), r_arm=(-0.22, -0.12, 0.28)
        )
        ang = math.radians(lerp(-36.0, 36.0, ep))
        dist = lerp(9.4, 8.2, ep)
        cam_pos = (math.sin(ang) * dist, lerp(3.45, 2.65, ep), math.cos(ang) * dist)
        cam_tgt = (0.0, 1.10, 0.0)
        fov = 47.0

    return {
        "roman": roman_pose,
        "cody": cody_pose,
        "ref": ref_pose,
        "roman_mood": roman_mood,
        "cody_mood": cody_mood,
        "ref_mood": ref_mood,
        "roman_head_rot": roman_head_rot,
        "cody_head_rot": cody_head_rot,
        "cody_belt": cody_belt,
        "cam_pos": cam_pos,
        "cam_tgt": cam_tgt,
        "fov": fov,
        "fx": fx,
    }


# =========================================================================
# CONTACT SHADOWS & BROADCAST OVERLAY (PHASE BADGE + COUNT FLASH)
# =========================================================================
def _add_3d_mat_shadow(scene, world_xz, radius=0.45):
    """Add a properly Z-sorted 3D contact shadow octagon directly on the ring mat (never overlaps front ropes!)."""
    cx, cz = world_xz
    y = 0.016
    segs = 8
    pts_outer = [[cx + math.cos(2.0 * math.pi * i / segs) * radius, y, cz + math.sin(2.0 * math.pi * i / segs) * radius] for i in range(segs)]
    pts_inner = [[cx + math.cos(2.0 * math.pi * i / segs) * radius * 0.62, y + 0.002, cz + math.sin(2.0 * math.pi * i / segs) * radius * 0.62] for i in range(segs)]
    scene.add_quad(pts_outer, (12, 16, 26), emissive=0.0, alpha=58, z_bias=0.018)
    scene.add_quad(pts_inner, (8, 10, 18), emissive=0.0, alpha=78, z_bias=0.014)


_FONT_CACHE = {}


def _get_font(size):
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    for path in (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf"):
        try:
            f = ImageFont.truetype(path, size)
            _FONT_CACHE[size] = f
            return f
        except Exception:
            pass
    f = ImageFont.load_default()
    _FONT_CACHE[size] = f
    return f


def _resolve_hud_theme(action, label_txt, badge_right_txt):
    """Dynamic mood tinting for top Broadcast HUD pill & right badge."""
    comb = f"{action} {label_txt} {badge_right_txt}".upper()
    if action == "brutal_slam_xray" or any(k in comb for k in ("DARK TRUTH", "REAL PAIN", "DARK SIDE", "BRUTAL")):
        return {
            "fill": (28, 8, 14, 212),
            "outline": (255, 62, 74, 240),
            "dot": (255, 58, 72),
            "right_outline": (255, 72, 84, 220),
            "right_text": (255, 168, 176, 250),
        }
    if action in ("secret_signal_closeup", "tuck_and_protect") or any(k in comb for k in ("GOOD SIDE", "BROTHERHOOD", "PROTECT", "ELITE SKILL")):
        return {
            "fill": (8, 22, 26, 210),
            "outline": (52, 232, 186, 240),
            "dot": (52, 232, 186),
            "right_outline": (248, 208, 76, 220),
            "right_text": (132, 248, 214, 252),
        }
    if action == "ring_xray_expose" or any(k in comb for k in ("X-RAY", "UNDER THE CANVAS")):
        return {
            "fill": (8, 18, 32, 212),
            "outline": (64, 224, 255, 240),
            "dot": (64, 224, 255),
            "right_outline": (64, 224, 255, 215),
            "right_text": (146, 238, 255, 252),
        }
    return {
        "fill": (12, 14, 24, 202),
        "outline": (255, 210, 58, 232),
        "dot": (245, 42, 54),
        "right_outline": (248, 198, 62, 205),
        "right_text": (255, 224, 96, 248),
    }


def _draw_xray_callouts(dr, cam, xray_cfg):
    """Draw clean, non-overlapping 3D-projected blueprint leader callouts for ring_xray_expose."""
    prog = float(xray_cfg.get("progress", 1.0))
    if prog <= 0.02:
        return
    f_lbl = _get_font(20)
    # 4 guaranteed-open non-overlapping callout slots (never collide with HUD y<100 or captions y>970!)
    slot_pos = {
        "tl": (28, 152),
        "tr": (W - 218, 152),
        "bl": (28, 868),
        "br": (W - 208, 868),
    }
    for label, world_pt, slot, accent in xray_cfg.get("anchors", []):
        pt3 = np.array([world_pt], dtype=np.float32)
        scr, zs = project_pts(cam, pt3)
        if float(zs[0]) <= 0.25:
            continue
        ax = int(clamp(float(scr[0, 0]), 40, W - 40))
        ay = int(clamp(float(scr[0, 1]), 220, 845))
        bx, by = slot_pos[slot]
        bb = dr.textbbox((0, 0), label, font=f_lbl)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        bw, bh = tw + 30, th + 20
        if slot in ("tr", "br"):
            bx = W - bw - 28
        # Compute neat elbow point on the label box nearest to the 3D anchor
        lx = bx + bw // 2
        ly = by + bh if slot in ("tl", "tr") else by
        mid_y = ly + (22 if slot in ("tl", "tr") else -22)

        alpha_line = int(225 * prog)
        alpha_box = int(222 * prog)
        col_a = (accent[0], accent[1], accent[2], alpha_line)
        # Leader line with subtle dark shadow for 100% legibility
        dr.line([(lx, ly), (lx, mid_y), (ax, ay)], fill=(6, 10, 18, int(190 * prog)), width=5)
        dr.line([(lx, ly), (lx, mid_y), (ax, ay)], fill=col_a, width=2)
        # Target reticle dot right on the 3D engineering part
        dr.ellipse([ax - 10, ay - 10, ax + 10, ay + 10], outline=col_a, width=2)
        dr.ellipse([ax - 4, ay - 4, ax + 4, ay + 4], fill=(255, 255, 255, alpha_line))
        # Blueprint label pill (exact vertical centering subtracting bb[1]!)
        dr.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10,
                             fill=(8, 14, 26, alpha_box), outline=col_a, width=2)
        ty_c = by + (bh - th) // 2 - bb[1]
        dr.text((bx + 15, ty_c), label, font=f_lbl, fill=(246, 250, 255, int(252 * prog)))


def _draw_secret_signal_fx(dr, cam, sq_cfg, total_t):
    """Draw warm glowing cyan/gold concentric pulse rings around clasped hands + clean floating callout."""
    pt3 = np.array([sq_cfg["world_pt"]], dtype=np.float32)
    scr, zs = project_pts(cam, pt3)
    if float(zs[0]) <= 0.25:
        return
    hx, hy = int(float(scr[0, 0])), int(float(scr[0, 1]))
    p = float(sq_cfg.get("p", 0.5))

    # Soft warm gold-cyan radial bloom right on their clasped hands
    for r, a, col in ((68, 34, (64, 236, 212)), (46, 56, (255, 218, 96)), (26, 84, (255, 242, 178))):
        dr.ellipse([hx - r, hy - r, hx + r, hy + r], fill=(col[0], col[1], col[2], a))

    # 3 animated expanding concentric pulse rings
    for idx in range(3):
        rp = (total_t * 1.05 + idx * 0.33) % 1.0
        rad = int(lerp(18, 96, ease_out_cubic(rp)))
        al = int((1.0 - rp) * 235)
        rcol = (64, 238, 214, al) if idx % 2 == 0 else (255, 218, 92, al)
        dr.ellipse([hx - rad, hy - rad, hx + rad, hy + rad], outline=rcol, width=3)

    # Clean floating callout in open upper-center space with leader line routed cleanly to the side of faces!
    fade = ease_out_cubic(clamp((p - 0.12) / 0.18, 0.0, 1.0))
    if fade > 0.05:
        f_call = _get_font(23)
        txt = 'HAND SQUEEZE: "YOU GOOD?"'
        bb = dr.textbbox((0, 0), txt, font=f_call)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        bw, bh = tw + 38, th + 24
        bx = (W - bw) // 2
        by = 138

        # Route leader line cleanly along the left outer elbow down to clasped hands (never crosses faces or sub-pill!)
        anchor_x = bx + 28
        anchor_y = by + bh
        elbow_x = max(56, min(hx - 145, 92))
        elbow_y = hy - 18
        dr.line([(anchor_x, anchor_y), (elbow_x, anchor_y + 32), (elbow_x, elbow_y), (hx - 24, hy)],
                fill=(8, 12, 22, int(175 * fade)), width=5)
        dr.line([(anchor_x, anchor_y), (elbow_x, anchor_y + 32), (elbow_x, elbow_y), (hx - 24, hy)],
                fill=(112, 244, 218, int(225 * fade)), width=2)
        dr.ellipse([hx - 28, hy - 5, hx - 18, hy + 5], fill=(255, 232, 122, int(245 * fade)))

        dr.rounded_rectangle([bx, by, bx + bw, by + bh], radius=14,
                             fill=(8, 22, 28, int(228 * fade)), outline=(72, 236, 206, int(248 * fade)), width=2)
        ty_c = by + (bh - th) // 2 - bb[1]
        dr.text((bx + 19, ty_c), txt, font=f_call, fill=(255, 244, 204, int(255 * fade)))

        if sq_cfg.get("replied"):
            rfade = ease_out_cubic(clamp((p - 0.56) / 0.18, 0.0, 1.0))
            rtxt = 'SUBTLE TAP & NOD · "I\'M GOOD"'
            f_sub = _get_font(17)
            rb = dr.textbbox((0, 0), rtxt, font=f_sub)
            rw, rh = rb[2] - rb[0], rb[3] - rb[1]
            rbw, rbh = rw + 30, rh + 16
            rbx = (W - rbw) // 2
            rby = by + bh + 10
            dr.rounded_rectangle([rbx, rby, rbx + rbw, rby + rbh], radius=10,
                                 fill=(10, 32, 26, int(225 * rfade)), outline=(64, 238, 178, int(240 * rfade)), width=2)
            rty = rby + (rbh - rh) // 2 - rb[1]
            dr.text((rbx + 15, rty), rtxt, font=f_sub, fill=(142, 255, 214, int(252 * rfade)))


def _draw_story_banner(dr, banner):
    """Draw clean upper-center documentary stamp / telemetry alert / verdict bar (ZERO overlap with wrestlers or captions)."""
    if not banner:
        return
    a = float(banner.get("alpha", 1.0))
    if a <= 0.02:
        return
    style = banner.get("style", "gold_stamp")
    title = str(banner.get("title") or "")
    sub = str(banner.get("sub") or "")

    if style == "crimson_alert":
        fill = (36, 8, 14, int(230 * a))
        outline = (255, 58, 72, int(250 * a))
        title_col = (255, 228, 102, int(255 * a))
        sub_col = (255, 182, 190, int(246 * a))
        f_title = _get_font(34)
    elif style == "emerald_protect":
        fill = (8, 26, 28, int(226 * a))
        outline = (56, 236, 192, int(248 * a))
        title_col = (146, 255, 224, int(255 * a))
        sub_col = (224, 246, 255, int(242 * a))
        f_title = _get_font(28)
    elif style == "verdict_gold":
        fill = (18, 14, 12, int(230 * a))
        outline = (255, 212, 62, int(250 * a))
        title_col = (255, 224, 82, int(255 * a))
        sub_col = (242, 246, 255, int(242 * a))
        f_title = _get_font(26)
    else:  # gold_stamp (MYTH BUSTED #01)
        fill = (24, 12, 16, int(228 * a))
        outline = (255, 206, 58, int(248 * a))
        title_col = (255, 220, 74, int(255 * a))
        sub_col = (255, 202, 208, int(244 * a))
        f_title = _get_font(34)

    f_sub = _get_font(16)
    tb = dr.textbbox((0, 0), title, font=f_title)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    sb = dr.textbbox((0, 0), sub, font=f_sub) if sub else (0, 0, 0, 0)
    sw, sh = (sb[2] - sb[0], sb[3] - sb[1]) if sub else (0, 0)

    gap_v = 12 if sub else 0
    pad_v = 15
    bw = min(W - 48, max(tw, sw) + 56)
    bh = pad_v * 2 + th + (gap_v + sh if sub else 0)
    bx = (W - bw) // 2
    by = 132

    dr.rounded_rectangle([bx, by, bx + bw, by + bh], radius=14, fill=fill, outline=outline, width=3)
    # Exact vertical baseline compensation subtracting tb[1] and sb[1]
    tx = (W - tw) // 2 - tb[0]
    ty = by + pad_v - tb[1]
    dr.text((tx + 2, ty + 2), title, font=f_title, fill=(4, 6, 12, int(215 * a)))
    dr.text((tx, ty), title, font=f_title, fill=title_col)
    if sub:
        sx = (W - sw) // 2 - sb[0]
        sy = by + pad_v + th + gap_v - sb[1]
        dr.text((sx, sy), sub, font=f_sub, fill=sub_col)


def _draw_wwe_broadcast_hud(img, scene_idx, action, count_text, bell_flash, total_t,
                            sc=None, meta=None, cam=None, fx=None):
    """Configurable WWE broadcast phase badge + dynamic mood tinting + director overlays."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov, "RGBA")
    sc = sc or {}
    meta = meta or {}
    fx = fx or {}

    # Ring bell golden victory flash (drawn BEHIND HUD badges & count text so HUD stays razor-sharp!)
    if bell_flash > 0.02:
        fa = int(clamp(bell_flash, 0.0, 1.0) * 85)
        dr.rectangle([0, 0, W, H], fill=(255, 232, 130, fa))

    # Optional 3D-projected protective chin-tuck halo or fist-bump golden spark burst
    if cam is not None and fx.get("protect_halo") is not None:
        h_pt, h_alpha = fx["protect_halo"]
        h_scr, h_z = project_pts(cam, np.array([h_pt], dtype=np.float32))
        if float(h_z[0]) > 0.25:
            hx, hy = int(float(h_scr[0, 0])), int(float(h_scr[0, 1]))
            dr.ellipse([hx - 44, hy - 44, hx + 44, hy + 44],
                       outline=(64, 240, 198, int(210 * h_alpha)), width=3)
            dr.ellipse([hx - 56, hy - 56, hx + 56, hy + 56],
                       outline=(86, 206, 255, int(115 * h_alpha)), width=2)

    if cam is not None and fx.get("fist_burst") is not None:
        f_pt, f_prog = fx["fist_burst"]
        f_scr, f_z = project_pts(cam, np.array([f_pt], dtype=np.float32))
        if float(f_z[0]) > 0.25 and 0.0 < f_prog < 1.0:
            fx_x, fx_y = int(float(f_scr[0, 0])), int(float(f_scr[0, 1]))
            rad = int(lerp(14, 92, ease_out_cubic(f_prog)))
            fa = int((1.0 - f_prog) * 235)
            dr.ellipse([fx_x - rad, fx_y - rad, fx_x + rad, fx_y + rad], outline=(255, 224, 82, fa), width=4)
            dr.ellipse([fx_x - rad // 2, fx_y - rad // 2, fx_x + rad // 2, fx_y + rad // 2],
                       fill=(255, 234, 140, fa // 3))

    # Top-right configurable broadcast badge (zero hardcoding; keeps REIGNS vs CODY only when title matches!)
    vs_txt = str(sc.get("badgeRight") or meta.get("badgeRight") or "").strip()
    if not vs_txt:
        title_check = f"{meta.get('title', '')} {sc.get('title', '')}".lower()
        if any(k in title_check for k in ("reigns", "cody", "wrestlemania", "wm40")):
            vs_txt = "REIGNS vs CODY"
        else:
            vs_txt = "WWE 3D"

    # Top-left phase pill text
    if action in EXPOSED_ACTIONS:
        badge_txt = str(sc.get("label") or ACTION_BADGES.get(action, "WWE EXPOSED")).strip().upper()
    else:
        badge_txt = f"PART {scene_idx + 1} · {ACTION_BADGES.get(action, 'LIVE MATCH')}"

    theme = _resolve_hud_theme(action, badge_txt, vs_txt)

    f_badge = _get_font(21)
    bb = dr.textbbox((0, 0), badge_txt, font=f_badge)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    bx, by = 28, 44
    bw, bh = tw + 48, th + 22
    dr.rounded_rectangle([bx, by, bx + bw, by + bh], radius=12,
                         fill=theme["fill"], outline=theme["outline"], width=2)
    dot_a = int(175 + 80 * math.sin(total_t * 6.0))
    dc = theme["dot"]
    dr.ellipse([bx + 14, by + bh // 2 - 5, bx + 24, by + bh // 2 + 5], fill=(dc[0], dc[1], dc[2], dot_a))
    dr.text((bx + 33, by + (bh - th) // 2 - bb[1]), badge_txt, font=f_badge, fill=(255, 255, 255, 250))

    # Top-right sleek badge
    f_small = _get_font(17)
    vb = dr.textbbox((0, 0), vs_txt, font=f_small)
    vw, vh = vb[2] - vb[0], vb[3] - vb[1]
    vx = W - vw - 50
    v_top, v_bot = by + 2, by + bh - 2
    dr.rounded_rectangle([vx, v_top, vx + vw + 24, v_bot], radius=10,
                         fill=theme["fill"], outline=theme["right_outline"], width=2)
    dr.text((vx + 12, v_top + ((v_bot - v_top) - vh) // 2 - vb[1]), vs_txt, font=f_small, fill=theme["right_text"])

    # Director-grade storytelling overlays (X-Ray callouts, Secret Signal pulse, Upper Banners)
    if cam is not None and fx.get("xray_callouts"):
        _draw_xray_callouts(dr, cam, fx["xray_callouts"])
    if cam is not None and fx.get("squeeze_fx"):
        _draw_secret_signal_fx(dr, cam, fx["squeeze_fx"], total_t)
    if fx.get("banner"):
        _draw_story_banner(dr, fx["banner"])

    # Dramatic 1-2-3 / 2.9 KICKOUT center-upper flash!
    if count_text:
        f_cnt = _get_font(84 if len(count_text) <= 3 else 54)
        cb = dr.textbbox((0, 0), count_text, font=f_cnt)
        cw, ch = cb[2] - cb[0], cb[3] - cb[1]
        cx = (W - cw) // 2
        cy = 185
        for ox, oy in ((-5, 0), (5, 0), (0, -5), (0, 5), (-4, -4), (4, 4), (-4, 4), (4, -4)):
            dr.text((cx + ox, cy + oy), count_text, font=f_cnt, fill=(8, 10, 18, 255))
        cnt_col = (255, 224, 52, 255) if "3" in count_text or "1" in count_text or "2" in count_text else (86, 212, 255, 255)
        dr.text((cx, cy), count_text, font=f_cnt, fill=cnt_col)

    img.alpha_composite(ov)


# =========================================================================
# MAIN PUBLIC ENTRY POINT
# =========================================================================
def render_wwe_3d_frame(sc, scene_idx, p, local_t, total_t, total_sec, talk_amp, fonts_pack,
                        draw_captions_fn=None, meta=None):
    """
    Render a single 720x1280 true-3D WWE 2-Stickman Ring Match / WWE Exposed frame.
    Signature remains 100% backward-compatible with blockframe_3d & storyboard_renderer!
    """
    action = resolve_wwe_action(sc, scene_idx)
    choreo = _compute_match_choreography(action, p, total_t)
    cam = make_camera(choreo["cam_pos"], choreo["cam_tgt"], fov_deg=choreo["fov"])

    # 1. Arena backdrop + live volumetric spotlights & camera flashes
    img = _get_arena_backdrop().copy()
    _draw_live_arena_lights(img, total_t, action, p)

    # 2. Mood-tuned 3D Arena Lighting
    if action == "secret_signal_closeup":
        # Warm golden intimate lighting for Brotherhood / Good Side
        light_col = (1.16, 1.04, 0.86)
        rim_col = (0.48, 0.96, 1.08)
        amb_col = (0.54, 0.50, 0.52)
    elif action == "ring_xray_expose":
        # Crisp cool blueprint key light so under-ring steel, plywood & spring gleam clearly!
        light_col = (1.06, 1.10, 1.16)
        rim_col = (0.46, 0.98, 1.24)
        amb_col = (0.54, 0.58, 0.68)
    elif action == "brutal_slam_xray":
        # High-contrast dramatic dark-side spotlighting
        light_col = (1.14, 0.98, 0.90)
        rim_col = (1.05, 0.42, 0.48)
        amb_col = (0.42, 0.40, 0.50)
    else:
        light_col = (1.08, 1.04, 0.96)
        rim_col = (0.55, 0.78, 1.18)
        amb_col = (0.46, 0.46, 0.56)

    scene3d = Scene3D(
        cam,
        light_dir=(0.25, 0.88, 0.46),
        light_col=light_col,
        rim_dir=(-0.55, 0.45, -0.70),
        rim_col=rim_col,
        amb_col=amb_col,
        fog_col=(18, 20, 42),
        fog_start=12.5,
        fog_end=36.0,
    )

    # Build elevated 3D WWE ring (with X-Ray cutaway when action == 'ring_xray_expose')
    build_wwe_ring(scene3d, total_t, action, p)

    # Add 3D shockwave rings & impact debris
    for center_xz, sw_p, sw_col, sw_r in choreo["fx"]["shockwaves"]:
        add_3d_shockwave(scene3d, center_xz, sw_p, color=sw_col, max_r=sw_r)
    for center_xz, db_p, db_cnt in choreo["fx"]["debris"]:
        add_3d_impact_debris(scene3d, center_xz, db_p, count=db_cnt)

    # Add 2 Articulated 3D Stickman Wrestlers (+ Referee cameo) + Z-sorted 3D Mat Shadows!
    roman_joints, roman_rot = choreo["roman"]
    cody_joints, cody_rot = choreo["cody"]
    if action != "secret_signal_closeup":
        _add_3d_mat_shadow(scene3d, (float(roman_joints["pelvis"][0]), float(roman_joints["pelvis"][2])), radius=0.46)
        _add_3d_mat_shadow(scene3d, (float(cody_joints["pelvis"][0]), float(cody_joints["pelvis"][2])), radius=0.46)
    else:
        _add_3d_mat_shadow(scene3d, (0.0, 0.22), radius=0.82)

    add_stickman_wrestler(scene3d, roman_joints, ROMAN_PALETTE, facing_rot=roman_rot,
                          mood=choreo["roman_mood"], show_belt=False,
                          head_rot_override=choreo.get("roman_head_rot"))
    add_stickman_wrestler(scene3d, cody_joints, CODY_PALETTE, facing_rot=cody_rot,
                          mood=choreo["cody_mood"], show_belt=choreo["cody_belt"],
                          head_rot_override=choreo.get("cody_head_rot"))

    if choreo["ref"] is not None:
        ref_joints, ref_rot = choreo["ref"]
        _add_3d_mat_shadow(scene3d, (float(ref_joints["pelvis"][0]), float(ref_joints["pelvis"][2])), radius=0.38)
        add_stickman_wrestler(scene3d, ref_joints, REF_PALETTE, facing_rot=ref_rot,
                              mood=choreo.get("ref_mood", "fierce"), show_belt=False)

    # Add 3D Victory Confetti / Golden Sparks if active
    if choreo["fx"]["confetti"]:
        add_3d_confetti(scene3d, total_t, count=36)

    # Render all 3D polygons Z-sorted far -> near
    scene3d.render_into(img)

    # Subtle foreground volumetric spotlight haze & impact atmosphere
    _draw_foreground_spotlight_haze(img, total_t, action, p)

    # WWE broadcast badge + director overlays + 1-2-3 count flash
    _draw_wwe_broadcast_hud(
        img, scene_idx, action,
        choreo["fx"]["count_text"], choreo["fx"]["bell_flash"], total_t,
        sc=sc, meta=meta, cam=cam, fx=choreo["fx"]
    )

    # Clean Jexario-grade 1-2 word bold yellow/white captions synced to spoken words!
    if fonts_pack is not None:
        b3d.draw_clean_jexario_caption(img, sc.get("spoken") or sc.get("body"), p, fonts_pack[0])
    elif draw_captions_fn is not None:
        dr = ImageDraw.Draw(img, "RGBA")
        draw_captions_fn(dr, sc.get("spoken") or sc.get("body"), p)

    return img
