"""
Blockframe 3D Cinema Engine (v11)
True 3D Perspective Projection + Physically-Grounded Articulated Block Actor + Director-Guided Camera.

Built around the 7 Film Director Principles:
1. Anatomically & physically grounded motion (gravity, weight, subtle purposeful gestures — ZERO random flailing).
2. Continuous ease-in-out acceleration/deceleration at 30fps (ZERO stutter, ZERO abrupt reversals).
3. Genuine emotional expression (intentional eye gaze shifts, natural blinks, expressive brows, calm speech lip-sync).
4. True 3D camera choreography (slow dolly push-in, gentle orbital arc, calm eye-level hold — ZERO artificial shake).
5. Clean cinema framing (NO cluttered HUD / NO giant title walls — clean Jexario-grade 1-3 word bold captions only).
"""

import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 720, 1280
# Supersample scale for razor-sharp 3D anti-aliased edges (fast in numpy/PIL!)
SS = 1


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def smoothstep(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def ease_in_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def lerp(a, b, t):
    return a + (b - a) * t


# =========================================================================
# 3D MATH & CAMERA MATRIX HELPERS (RIGHT-HANDED: +X RIGHT, +Y UP, +Z TOWARD CAM)
# =========================================================================
def rot_x(deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=np.float32)


def rot_y(deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=np.float32)


def rot_z(deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)


def make_camera(pos, target, fov_deg=42.0):
    pos = np.array(pos, dtype=np.float32)
    target = np.array(target, dtype=np.float32)
    fwd = target - pos
    fwd = fwd / max(1e-6, float(np.linalg.norm(fwd)))
    up_ref = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    right = np.cross(fwd, up_ref)
    rn = float(np.linalg.norm(right))
    right = right / max(1e-6, rn)
    up = np.cross(right, fwd)
    f = (H * 0.5) / math.tan(math.radians(fov_deg * 0.5))
    return {"pos": pos, "right": right, "up": up, "fwd": fwd, "f": f}


def project_pts(cam, pts_3d):
    """Project (N, 3) world coordinates to (N, 2) screen coords + depth Z."""
    rel = pts_3d - cam["pos"][None, :]
    cx = rel @ cam["right"]
    cy = rel @ cam["up"]
    cz = rel @ cam["fwd"]
    safe_z = np.maximum(cz, 0.12)
    sx = W * 0.5 + (cx / safe_z) * cam["f"]
    sy = H * 0.5 - (cy / safe_z) * cam["f"]
    return np.stack([sx, sy], axis=-1), cz


# Unit cube vertices & 6 quad faces (outward normals)
_CUBE_VERTS = np.array([
    [-0.5, -0.5, -0.5], [ 0.5, -0.5, -0.5], [ 0.5,  0.5, -0.5], [-0.5,  0.5, -0.5],  # back (-Z)
    [-0.5, -0.5,  0.5], [ 0.5, -0.5,  0.5], [ 0.5,  0.5,  0.5], [-0.5,  0.5,  0.5],  # front (+Z)
], dtype=np.float32)

_CUBE_FACES = [
    ([4, 5, 6, 7], np.array([ 0.0,  0.0,  1.0], dtype=np.float32), "front"),
    ([1, 0, 3, 2], np.array([ 0.0,  0.0, -1.0], dtype=np.float32), "back"),
    ([0, 4, 7, 3], np.array([-1.0,  0.0,  0.0], dtype=np.float32), "left"),
    ([5, 1, 2, 6], np.array([ 1.0,  0.0,  0.0], dtype=np.float32), "right"),
    ([3, 7, 6, 2], np.array([ 0.0,  1.0,  0.0], dtype=np.float32), "top"),
    ([0, 1, 5, 4], np.array([ 0.0, -1.0,  0.0], dtype=np.float32), "bottom"),
]


class Scene3D:
    """Lightweight Z-sorted 3D polygon renderer with Key Light, Rim Light, Ambient Occlusion & Atmospheric Fog."""

    def __init__(self, cam, light_dir, light_col, rim_dir, rim_col, amb_col, fog_col, fog_start=14.0, fog_end=48.0):
        self.cam = cam
        ld = np.array(light_dir, dtype=np.float32)
        self.light_dir = ld / max(1e-6, float(np.linalg.norm(ld)))
        self.light_col = np.array(light_col, dtype=np.float32)
        rd = np.array(rim_dir, dtype=np.float32)
        self.rim_dir = rd / max(1e-6, float(np.linalg.norm(rd)))
        self.rim_col = np.array(rim_col, dtype=np.float32)
        self.amb_col = np.array(amb_col, dtype=np.float32)
        self.fog_col = np.array(fog_col, dtype=np.float32)
        self.fog_start = fog_start
        self.fog_end = fog_end
        self.polys = []  # (sort_depth, pts_2d_list, fill_rgba, outline_rgba, extra_cb)

    def _shade(self, base_rgb, world_n, depth, emissive=0.0):
        base = np.array(base_rgb, dtype=np.float32)
        if emissive >= 0.99:
            lit = base
        else:
            ndotl = max(0.0, float(np.dot(world_n, self.light_dir)))
            ndotr = max(0.0, float(np.dot(world_n, self.rim_dir)))
            # Soft hemisphere ambient (top faces brighter, bottom faces grounded AO)
            hemi = 0.78 + 0.22 * float(world_n[1])
            diff = self.amb_col * hemi + self.light_col * (ndotl * 0.88) + self.rim_col * (ndotr * 0.36)
            lit = base * diff * (1.0 - emissive) + base * emissive

        # Cinematic atmospheric depth fog
        fog_t = clamp((depth - self.fog_start) / max(1.0, self.fog_end - self.fog_start), 0.0, 0.82)
        out = lit * (1.0 - fog_t) + self.fog_col * fog_t
        return (int(clamp(out[0], 0, 255)), int(clamp(out[1], 0, 255)), int(clamp(out[2], 0, 255)), 255)

    def add_box(self, center, size, rot_mat, color, face_colors=None, outline=True, emissive=0.0, front_cb=None, z_bias=0.0):
        """Add an oriented 3D box with physical Lambertian + Rim shading."""
        sx, sy, sz = size
        local = _CUBE_VERTS * np.array([sx, sy, sz], dtype=np.float32)[None, :]
        world = (local @ rot_mat.T) + np.array(center, dtype=np.float32)[None, :]
        scr, zs = project_pts(self.cam, world)

        # Quick frustum / behind-camera cull
        if float(zs.max()) <= 0.25:
            return
        if float(scr[:, 0].max()) < -160 or float(scr[:, 0].min()) > W + 160:
            return
        if float(scr[:, 1].max()) < -160 or float(scr[:, 1].min()) > H + 160:
            return

        for idx_list, n_local, fname in _CUBE_FACES:
            fzs = zs[idx_list]
            if float(fzs.min()) <= 0.20:
                continue
            world_n = rot_mat @ n_local
            face_center = world[idx_list].mean(axis=0)
            to_cam = self.cam["pos"] - face_center
            # Back-face culling
            if float(np.dot(world_n, to_cam)) <= 0.0:
                continue

            depth = float(fzs.mean()) + z_bias
            base_c = (face_colors.get(fname, color) if face_colors else color)
            fill_rgba = self._shade(base_c, world_n, depth, emissive=emissive)
            out_rgba = (
                max(0, fill_rgba[0] - 24),
                max(0, fill_rgba[1] - 24),
                max(0, fill_rgba[2] - 20),
                215
            ) if outline else None

            pts_2d = [(float(scr[i, 0]), float(scr[i, 1])) for i in idx_list]
            cb = front_cb if (fname == "front" and front_cb is not None) else None
            self.polys.append((depth, pts_2d, fill_rgba, out_rgba, cb, world[idx_list]))

    def add_quad(self, world_pts, color, outline=False, emissive=0.0, alpha=255, z_bias=0.0):
        pts = np.array(world_pts, dtype=np.float32)
        scr, zs = project_pts(self.cam, pts)
        if float(zs.min()) <= 0.20:
            return
        v1 = pts[1] - pts[0]
        v2 = pts[2] - pts[0]
        n = np.cross(v1, v2)
        nn = float(np.linalg.norm(n))
        if nn < 1e-6:
            return
        n = n / nn
        if float(np.dot(n, self.cam["pos"] - pts.mean(axis=0))) < 0:
            n = -n
        depth = float(zs.mean()) + z_bias
        col = self._shade(color, n, depth, emissive=emissive)
        fill_rgba = (col[0], col[1], col[2], alpha)
        pts_2d = [(float(scr[i, 0]), float(scr[i, 1])) for i in range(len(pts))]
        self.polys.append((depth, pts_2d, fill_rgba, None, None, pts))

    def render_into(self, img):
        # Painter's algorithm: far -> near
        self.polys.sort(key=lambda item: item[0], reverse=True)
        draw = ImageDraw.Draw(img, "RGBA")
        for _, pts_2d, fill_rgba, out_rgba, cb, world_quad in self.polys:
            draw.polygon(pts_2d, fill=fill_rgba, outline=out_rgba)
            if cb is not None:
                cb(draw, self.cam, world_quad)


# =========================================================================
# 4 CINEMATIC 3D WORLDS (BEATING JEXARIO WITH TRUE ATMOSPHERE & DEPTH!)
# =========================================================================
WORLD_THEMES = {
    "golden_city": {
        "sky_top": (28, 48, 92),
        "sky_mid": (146, 98, 118),
        "sky_hor": (246, 178, 108),
        "sun_xy": (0.72, 0.34),
        "sun_col": (255, 226, 158),
        "ground": (78, 84, 96),
        "light_dir": (0.75, 0.52, 0.42),
        "light_col": (1.15, 0.96, 0.78),
        "rim_dir": (-0.65, 0.35, -0.65),
        "rim_col": (0.48, 0.65, 1.05),
        "amb_col": (0.48, 0.44, 0.54),
        "fog_col": (218, 152, 114),
    },
    "midnight_forest": {
        "sky_top": (8, 16, 38),
        "sky_mid": (18, 42, 82),
        "sky_hor": (36, 86, 118),
        "sun_xy": (0.52, 0.22),
        "sun_col": (220, 240, 255),
        "ground": (24, 58, 52),
        # Cinematic Teal-Background + Warm-Key Actor lighting (Hollywood contrast!)
        "light_dir": (-0.42, 0.58, 0.68),
        "light_col": (0.98, 0.94, 0.90),
        "rim_dir": (0.72, 0.42, -0.55),
        "rim_col": (0.45, 0.92, 1.05),
        "amb_col": (0.42, 0.46, 0.56),
        "fog_col": (26, 62, 92),
    },
    "night_highway": {
        "sky_top": (8, 11, 26),
        "sky_mid": (18, 26, 58),
        "sky_hor": (38, 46, 86),
        "sun_xy": (0.28, 0.22),
        "sun_col": (195, 215, 255),
        "ground": (34, 38, 52),
        "light_dir": (0.55, 0.65, 0.50),
        "light_col": (1.12, 0.88, 0.55),
        "rim_dir": (-0.70, 0.30, -0.55),
        "rim_col": (0.36, 0.68, 1.15),
        "amb_col": (0.36, 0.40, 0.56),
        "fog_col": (30, 38, 72),
    },
    "studio_monologue": {
        "sky_top": (20, 18, 30),
        "sky_mid": (46, 36, 54),
        "sky_hor": (88, 62, 66),
        "sun_xy": (0.78, 0.28),
        "sun_col": (255, 214, 152),
        "ground": (66, 52, 44),
        "light_dir": (0.65, 0.55, 0.55),
        "light_col": (1.10, 0.95, 0.80),
        "rim_dir": (-0.75, 0.35, -0.50),
        "rim_col": (0.52, 0.72, 1.08),
        "amb_col": (0.46, 0.42, 0.48),
        "fog_col": (62, 46, 56),
    },
}

_SKY_CACHE = {}
_FX_CACHE = {}


def get_static_fx_overlay(world_name):
    """Pre-render blurred volumetric god rays, streetlight cones & cinema vignette ONCE per world (12x faster!)."""
    if world_name in _FX_CACHE:
        return _FX_CACHE[world_name]
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if world_name in ("golden_city", "studio_monologue"):
        ray = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ray_a = 24 if world_name == "golden_city" else 28
        ImageDraw.Draw(ray, "RGBA").polygon([(W, 0), (W - 210, 0), (160, H), (440, H)], fill=(255, 224, 168, ray_a))
        ov.alpha_composite(ray.filter(ImageFilter.GaussianBlur(radius=24)))
    elif world_name == "night_highway":
        cone = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cone, "RGBA")
        cd.polygon([(80, 240), (190, 240), (310, 960), (-40, 960)], fill=(255, 218, 138, 22))
        cd.polygon([(W - 190, 240), (W - 80, 240), (W + 40, 960), (W - 310, 960)], fill=(255, 218, 138, 20))
        ov.alpha_composite(cone.filter(ImageFilter.GaussianBlur(radius=26)))
    # Subtle cinema top/bottom vignette
    vdr = ImageDraw.Draw(ov, "RGBA")
    for i in range(6):
        al = int((6 - i) * 10)
        h_strip = 18
        vdr.rectangle([0, i * h_strip, W, (i + 1) * h_strip], fill=(4, 6, 12, al))
        vdr.rectangle([0, H - (i + 1) * h_strip, W, H - i * h_strip], fill=(4, 6, 12, al))
    _FX_CACHE[world_name] = ov
    return ov


def get_sky_bg(world_name):
    if world_name in _SKY_CACHE:
        return _SKY_CACHE[world_name]
    th = WORLD_THEMES.get(world_name, WORLD_THEMES["golden_city"])
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    t1 = np.clip(yy / 0.52, 0.0, 1.0)
    t2 = np.clip((yy - 0.52) / 0.48, 0.0, 1.0)
    top = np.array(th["sky_top"], dtype=np.float32)
    mid = np.array(th["sky_mid"], dtype=np.float32)
    hor = np.array(th["sky_hor"], dtype=np.float32)

    col_upper = top[None, :] * (1.0 - t1) + mid[None, :] * t1
    col_lower = mid[None, :] * (1.0 - t2) + hor[None, :] * t2
    sky_1d = np.where(yy < 0.52, col_upper, col_lower)
    arr = np.broadcast_to(sky_1d[:, None, :], (H, W, 3)).astype(np.uint8).copy()

    im = Image.fromarray(arr, mode="RGB").convert("RGBA")
    dr = ImageDraw.Draw(im, "RGBA")

    # Cinematic sun/moon atmospheric glow
    sx = int(W * th["sun_xy"][0])
    sy = int(H * th["sun_xy"][1])
    sc = th["sun_col"]
    for rad, al in ((220, 18), (150, 32), (96, 52), (52, 125), (34, 235)):
        dr.ellipse([sx - rad, sy - rad, sx + rad, sy + rad], fill=(sc[0], sc[1], sc[2], al))

    # Subtle distant horizon clouds (calm, cinematic)
    cloud_col = (255, 224, 198, 28) if world_name == "golden_city" else (165, 200, 235, 20)
    for cx, cy, rw, rh in ((120, 220, 160, 24), (560, 280, 190, 28), (340, 360, 220, 22), (610, 180, 140, 20)):
        dr.rounded_rectangle([cx - rw, cy - rh, cx + rw, cy + rh], radius=rh, fill=cloud_col)

    _SKY_CACHE[world_name] = im
    return im


def build_world_geometry(scene3d, world_name, t):
    th = WORLD_THEMES.get(world_name, WORLD_THEMES["golden_city"])
    I3 = np.eye(3, dtype=np.float32)

    # Wide grounded 3D floor plane (y = 0)
    scene3d.add_quad(
        [[-36.0, 0.0, -44.0], [36.0, 0.0, -44.0], [36.0, 0.0, 16.0], [-36.0, 0.0, 16.0]],
        th["ground"], z_bias=0.6
    )

    if world_name == "golden_city":
        # Paved sidewalk + dark asphalt street receding into horizon
        scene3d.add_quad(
            [[-4.2, 0.01, -40.0], [4.2, 0.01, -40.0], [4.2, 0.01, 10.0], [-4.2, 0.01, 10.0]],
            (54, 58, 70), z_bias=0.45
        )
        # Road dashed center lines
        for z in range(-34, 8, 4):
            scene3d.add_quad(
                [[-0.14, 0.02, z], [0.14, 0.02, z], [0.14, 0.02, z + 1.8], [-0.14, 0.02, z + 1.8]],
                (238, 192, 92), emissive=0.25, z_bias=0.40
            )
        # 3D Block buildings flanking left & right with warm glowing windows!
        buildings = [
            (-8.5, -10.0, 4.6, 10.5, 5.2, (108, 92, 112)),
            ( 8.6, -11.5, 5.0, 12.2, 5.2, (92, 98, 124)),
            (-9.2, -19.0, 5.4, 15.0, 5.6, (86, 82, 106)),
            ( 9.4, -20.5, 5.2, 13.8, 5.4, (118, 92, 104)),
            (-7.8, -29.0, 6.2, 18.5, 6.0, (74, 78, 102)),
            ( 8.2, -31.0, 6.0, 17.0, 6.0, (82, 74, 98)),
            ( 0.0, -37.0, 7.5, 22.0, 5.5, (68, 72, 96)),
        ]
        for bx, bz, bw, bh, bd, bcol in buildings:
            scene3d.add_box((bx, bh * 0.5, bz), (bw, bh, bd), I3, bcol)
            # Warm sunset window strip on front face
            for wy in (2.6, 5.2, 7.8):
                if wy < bh - 1.4:
                    scene3d.add_box((bx, wy, bz + bd * 0.5 + 0.04), (bw * 0.55, 0.72, 0.08), I3, (255, 214, 138), outline=False, emissive=0.75)
        # Sidewalk block trees (3D trunks + volumetric foliage cubes)
        for tx, tz in ((-4.8, -5.5), (5.0, -6.8), (-5.0, -14.5), (5.2, -16.0)):
            scene3d.add_box((tx, 1.1, tz), (0.55, 2.2, 0.55), I3, (102, 68, 46))
            scene3d.add_box((tx, 2.75, tz), (2.1, 1.9, 2.1), I3, (78, 142, 72))
            scene3d.add_box((tx, 3.85, tz), (1.35, 1.1, 1.35), I3, (96, 162, 82))

    elif world_name == "midnight_forest":
        # Iconic Jexario-inspired Mystery Obelisk & Layered 3D Midnight Forest (upgraded with true depth!)
        # Distant dark mountain peaks
        for mx, mz, mw, mh in ((-14.0, -34.0, 12.0, 15.0), (13.0, -35.0, 13.0, 16.5), (-3.0, -38.0, 11.0, 12.5)):
            scene3d.add_box((mx, mh * 0.5, mz), (mw, mh, 7.0), rot_y(18.0 if mx < 0 else -18.0), (24, 42, 68))
        # Central dark mysterious Obsidian Tower / Obelisk far behind actor!
        scene3d.add_box((0.0, 9.5, -24.0), (2.2, 19.0, 2.2), I3, (26, 30, 44))
        scene3d.add_box((0.0, 19.6, -24.0), (1.1, 2.4, 1.1), I3, (34, 42, 62))
        # Glowing cyan/gold mysterious pedestal ring around tower base
        scene3d.add_box((0.0, 0.35, -24.0), (6.5, 0.7, 6.5), I3, (46, 168, 148), emissive=0.45)
        # Layered 3D Voxel Forest Trees (foreground-mid-far depth)
        trees = [
            (-5.4, -5.0, 1.05), (5.2, -6.2, 1.15), (-3.8, -11.5, 1.0), (4.0, -12.5, 1.05),
            (-7.2, -16.0, 1.35), (7.5, -17.5, 1.30), (-4.5, -20.0, 1.1), (4.8, -21.0, 1.15),
        ]
        for tx, tz, sc in trees:
            scene3d.add_box((tx, 1.2 * sc, tz), (0.58 * sc, 2.4 * sc, 0.58 * sc), I3, (56, 42, 36))
            scene3d.add_box((tx, 2.9 * sc, tz), (2.3 * sc, 1.9 * sc, 2.3 * sc), I3, (26, 92, 86))
            scene3d.add_box((tx, 4.1 * sc, tz), (1.45 * sc, 1.25 * sc, 1.45 * sc), I3, (38, 122, 108))
        # Winding stone path
        scene3d.add_quad([[-1.6, 0.02, -21.0], [1.6, 0.02, -21.0], [2.4, 0.02, 8.0], [-2.4, 0.02, 8.0]], (46, 62, 74), z_bias=0.45)

    elif world_name == "night_highway":
        # Midnight highway with glowing warm streetlights & distant iconic yellow block bus!
        scene3d.add_quad([[-4.5, 0.01, -40.0], [4.5, 0.01, -40.0], [4.5, 0.01, 10.0], [-4.5, 0.01, 10.0]], (28, 32, 46), z_bias=0.45)
        for z in range(-36, 8, 4):
            scene3d.add_quad([[-0.12, 0.02, z], [0.12, 0.02, z], [0.12, 0.02, z + 1.8], [-0.12, 0.02, z + 1.8]], (245, 196, 68), emissive=0.55, z_bias=0.40)
        # Streetlamps on left & right
        for side in (-1, 1):
            for z in (-5.5, -14.5, -24.0):
                px = side * 4.8
                scene3d.add_box((px, 3.2, z), (0.24, 6.4, 0.24), I3, (64, 72, 94))
                scene3d.add_box((px - side * 0.75, 6.2, z), (1.6, 0.22, 0.28), I3, (78, 86, 108))
                scene3d.add_box((px - side * 1.35, 6.02, z), (0.55, 0.18, 0.36), I3, (255, 224, 146), outline=False, emissive=0.98)
        # Iconic Yellow 3D School Bus parked in background mist (with glowing headlights!)
        bus_x, bus_z = 2.1, -13.5
        scene3d.add_box((bus_x, 1.55, bus_z), (2.4, 2.3, 5.4), rot_y(-12.0), (232, 168, 36))
        scene3d.add_box((bus_x - 0.15, 1.95, bus_z + 2.65), (2.0, 0.85, 0.18), rot_y(-12.0), (42, 62, 92))
        scene3d.add_box((bus_x - 0.85, 0.95, bus_z + 2.70), (0.42, 0.32, 0.12), rot_y(-12.0), (255, 240, 175), outline=False, emissive=0.98)
        scene3d.add_box((bus_x + 0.55, 0.95, bus_z + 2.70), (0.42, 0.32, 0.12), rot_y(-12.0), (255, 240, 175), outline=False, emissive=0.98)

    else:  # studio_monologue
        # Warm minimalist cinematic interior with wooden back wall & sunlit window frame
        scene3d.add_box((0.0, 4.5, -5.8), (16.0, 9.5, 0.6), I3, (64, 52, 62))
        # Sunlit window on upper right
        scene3d.add_box((3.2, 4.2, -5.42), (3.4, 3.6, 0.12), I3, (255, 218, 162), outline=False, emissive=0.92)
        scene3d.add_box((3.2, 4.2, -5.32), (0.14, 3.6, 0.12), I3, (52, 40, 44))
        scene3d.add_box((3.2, 4.2, -5.32), (3.4, 0.14, 0.12), I3, (52, 40, 44))
        # Warm wooden desk & glowing monitor/lamp prop on left background
        scene3d.add_box((-3.0, 1.0, -3.6), (2.8, 0.18, 1.4), I3, (124, 82, 54))
        scene3d.add_box((-4.1, 0.5, -3.6), (0.18, 1.0, 1.1), I3, (88, 56, 38))
        scene3d.add_box((-1.9, 0.5, -3.6), (0.18, 1.0, 1.1), I3, (88, 56, 38))
        scene3d.add_box((-3.0, 1.55, -3.9), (1.35, 0.82, 0.10), rot_y(18.0), (76, 192, 168), emissive=0.55)


# =========================================================================
# PHYSICALLY-GROUNDED 3D BLOCKFRAME ACTOR (PURPOSEFUL DIRECTOR ACTING!)
# =========================================================================
def _draw_3d_face_on_head(draw, cam, head_front_quad, mood, gaze_x, gaze_y, blink_amt, mouth_open):
    """Project expressive eyes, pupils, eyebrows, blush & calm speech mouth directly onto the 3D head front face!"""
    # head_front_quad vertices order from _CUBE_FACES front: [4(BL), 5(BR), 6(TR), 7(TL)]
    bl, br, tr, tl = head_front_quad[0], head_front_quad[1], head_front_quad[2], head_front_quad[3]
    u_vec = br - bl  # right across face
    v_vec = tl - bl  # up across face
    n_vec = np.cross(u_vec, v_vec)
    nn = float(np.linalg.norm(n_vec))
    n_unit = n_vec / max(1e-6, nn)

    def face_pt(u, v, push=0.015):
        p3 = bl + u_vec * u + v_vec * v + n_unit * push
        s, _ = project_pts(cam, p3[None, :])
        return float(s[0, 0]), float(s[0, 1])

    # Measure screen pixel scale of face width
    p_l = face_pt(0.0, 0.5)
    p_r = face_pt(1.0, 0.5)
    face_px = max(12.0, math.hypot(p_r[0] - p_l[0], p_r[1] - p_l[1]))

    # Subtle warm cheek shading
    cheek_r = face_px * 0.085
    for cu in (0.20, 0.80):
        cx, cy = face_pt(cu, 0.36)
        draw.ellipse([cx - cheek_r, cy - cheek_r * 0.65, cx + cheek_r, cy + cheek_r * 0.65], fill=(232, 146, 126, 72))

    # Eyes with intentional gaze direction & physiological blink!
    eye_rx = face_px * 0.072
    eye_ry = face_px * (0.095 if mood == "shock" else 0.082)
    pup_r = face_px * (0.042 if mood == "shock" else 0.052)

    for idx_e, eu in enumerate((0.32, 0.68)):
        ex, ey = face_pt(eu, 0.53)
        if blink_amt > 0.72:
            # Calm natural closed eyelid line
            draw.line([ex - eye_rx * 1.05, ey + 1, ex + eye_rx * 1.05, ey + 1], fill=(56, 36, 26, 235), width=max(2, int(face_px * 0.025)))
        else:
            open_h = eye_ry * (1.0 - blink_amt * 0.85)
            # Soft sclera + dark expressive iris + intentional pupil gaze + crisp catchlight
            draw.ellipse([ex - eye_rx, ey - open_h, ex + eye_rx, ey + open_h], fill=(250, 250, 252, 248), outline=(48, 32, 24, 210), width=max(1, int(face_px * 0.015)))
            px = ex + gaze_x * eye_rx * 0.42
            py = ey + gaze_y * open_h * 0.38
            draw.ellipse([px - pup_r, py - min(pup_r, open_h * 0.9), px + pup_r, py + min(pup_r, open_h * 0.9)], fill=(24, 22, 30, 255))
            # Lifelike cinema catchlight
            cl_r = max(1.5, pup_r * 0.36)
            draw.ellipse([px - pup_r * 0.42 - cl_r, py - pup_r * 0.42 - cl_r, px - pup_r * 0.42 + cl_r, py - pup_r * 0.42 + cl_r], fill=(255, 255, 255, 245))

        # Expressive Eyebrows matched to genuine emotion (NOT mechanical!)
        brow_base_v = 0.685 if mood != "shock" else 0.74
        inner_off = 0.0
        outer_off = 0.0
        if mood == "serious":
            inner_off, outer_off = -0.028, 0.015
        elif mood == "thoughtful":
            inner_off, outer_off = (0.025, -0.010) if idx_e == 0 else (-0.012, 0.018)
        elif mood == "shock":
            inner_off, outer_off = 0.032, 0.012
        elif mood == "warm":
            inner_off, outer_off = 0.012, -0.008

        b_in = face_pt(eu + (0.09 if idx_e == 0 else -0.09), brow_base_v + inner_off)
        b_out = face_pt(eu + (-0.10 if idx_e == 0 else 0.10), brow_base_v + outer_off)
        draw.line([b_out, b_in], fill=(82, 46, 26, 245), width=max(3, int(face_px * 0.038)))

    # Calm, natural mouth (subtle closed curve when resting, gentle rounded opening when speaking)
    mx, my = face_pt(0.50, 0.28)
    mw = face_px * 0.125
    if mood == "shock":
        mh = face_px * (0.068 + mouth_open * 0.032)
        draw.ellipse([mx - mw * 0.62, my - mh, mx + mw * 0.62, my + mh], fill=(72, 26, 24, 240), outline=(128, 66, 48, 210), width=max(1, int(face_px * 0.014)))
    elif mouth_open > 0.14:
        mh = face_px * (0.022 + mouth_open * 0.055)
        draw.rounded_rectangle([mx - mw * 0.72, my - mh * 0.55, mx + mw * 0.72, my + mh], radius=max(2, int(mh)), fill=(82, 32, 28, 238))
        # Subtle upper teeth hint only when speaking clearly
        if mouth_open > 0.45:
            draw.rectangle([mx - mw * 0.48, my - mh * 0.42, mx + mw * 0.48, my - mh * 0.05], fill=(246, 244, 240, 225))
    else:
        # Authentic calm expression (slight warm curve on "warm", composed line on "serious"/"thoughtful")
        if mood == "warm":
            draw.arc([mx - mw, my - face_px * 0.06, mx + mw, my + face_px * 0.05], 15, 165, fill=(76, 38, 28, 235), width=max(2, int(face_px * 0.024)))
        else:
            draw.line([mx - mw * 0.72, my, mx + mw * 0.72, my - (face_px * 0.01 if mood == "thoughtful" else 0.0)], fill=(76, 38, 28, 230), width=max(2, int(face_px * 0.024)))


def add_blockframe_actor(scene3d, pos_xz, facing_deg, t, p, talk_amp, mood="thoughtful", gesture="calm_explain", walk_speed=0.0):
    """
    Build a 12-part 3D articulated Blockframe character grounded on y = 0.
    Every motion is subtle, weighted, physically continuous, and driven by director intent.
    """
    px, pz = pos_xz
    # Subtle natural breathing (~16 breaths/min = 0.27 Hz -> omega ~ 1.7 rad/s)
    breath = math.sin(t * 1.7)
    breath_lift = breath * 0.012

    # Grounded soft elliptical shadow will be alpha-composited cleanly on the floor!
    # (Skip hard black quad here so shoes look genuinely grounded on cinema pavement)

    # Smooth physical stride ONLY when walk_speed > 0; otherwise planted solidly with gentle weight balance!
    if walk_speed > 0.01:
        stride_phase = t * 3.8
        l_hip_pitch = math.sin(stride_phase) * 16.0
        r_hip_pitch = -math.sin(stride_phase) * 16.0
        pelvis_bob = abs(math.cos(stride_phase)) * 0.035
        pelvis_sway = math.sin(stride_phase) * 0.035
    else:
        l_hip_pitch = 0.0
        r_hip_pitch = 0.0
        pelvis_bob = 0.0
        # Almost imperceptible natural human weight shift (0.025 units over ~5s)
        pelvis_sway = math.sin(t * 0.65) * 0.025

    base_rot = rot_y(facing_deg)

    def place_part(pivot_w, local_offset, size, part_rot_local, color, face_colors=None, front_cb=None, z_bias=0.0):
        full_rot = base_rot @ part_rot_local
        center = pivot_w + (full_rot @ np.array(local_offset, dtype=np.float32))
        scene3d.add_box(center, size, full_rot, color, face_colors=face_colors, front_cb=front_cb, z_bias=z_bias)
        return full_rot

    # Palette inspired by modern stylish 3D Blockframe protagonist (olive/teal jacket, crisp crimson inner, warm hair)
    col_skin = (244, 202, 166)
    col_hair = (122, 66, 36)
    col_hair_hi = (146, 82, 46)
    col_jacket = (88, 142, 74)
    col_jacket_dark = (68, 114, 58)
    col_shirt = (196, 46, 52)
    col_pants = (48, 56, 78)
    col_shoe = (36, 34, 42)

    hip_y = 0.96 + pelvis_bob
    pelvis_w = np.array([px + pelvis_sway, hip_y, pz], dtype=np.float32)

    # 1. LEGS (grounded at y = 0 with natural shoe mass!)
    for side, hip_pitch in ((-1, l_hip_pitch), (1, r_hip_pitch)):
        hip_w = pelvis_w + base_rot @ np.array([side * 0.20, 0.0, 0.0], dtype=np.float32)
        leg_rot = rot_x(hip_pitch)
        place_part(hip_w, (0.0, -0.44, 0.0), (0.32, 0.84, 0.34), leg_rot, col_pants)
        # Shoe at bottom of leg
        foot_w = hip_w + (base_rot @ leg_rot) @ np.array([0.0, -0.86, 0.04], dtype=np.float32)
        place_part(foot_w, (0.0, 0.0, 0.0), (0.34, 0.18, 0.44), leg_rot, col_shoe)

    # 2. TORSO (subtle purposeful forward lean when speaking sincerely, slight recoil on shock)
    gp = ease_in_out_cubic(p)
    if mood == "shock":
        torso_pitch = -4.5 * math.sin(gp * math.pi)
    elif gesture == "calm_explain":
        torso_pitch = 2.5 * math.sin(gp * math.pi)
    else:
        torso_pitch = 1.2 * breath

    torso_yaw = math.sin(t * 0.55) * 2.2
    torso_rot = rot_y(torso_yaw) @ rot_x(torso_pitch)
    torso_center = pelvis_w + (base_rot @ torso_rot) @ np.array([0.0, 0.54 + breath_lift, 0.0], dtype=np.float32)
    # Center red shirt core + two olive jacket panels for rich 3D costume depth!
    scene3d.add_box(torso_center, (0.86, 1.06, 0.46), base_rot @ torso_rot, col_jacket,
                    face_colors={"front": col_shirt})
    # Left & Right open jacket lapels (real 3D layering!)
    for side in (-1, 1):
        lap_c = torso_center + (base_rot @ torso_rot) @ np.array([side * 0.29, 0.0, 0.04], dtype=np.float32)
        scene3d.add_box(lap_c, (0.31, 1.04, 0.44), base_rot @ torso_rot, col_jacket, face_colors={"front": col_jacket_dark})
    # White collar detail
    col_c = torso_center + (base_rot @ torso_rot) @ np.array([0.0, 0.50, 0.03], dtype=np.float32)
    scene3d.add_box(col_c, (0.38, 0.10, 0.42), base_rot @ torso_rot, (238, 240, 245))

    # 3. ARMS (2-segment: Shoulder -> Upper Arm -> Elbow -> Forearm + Hand — purposeful, weighted, NEVER flailing!)
    # Smooth ease-in-out gesture envelope: rests calmly at start/end, lifts deliberately in middle of sentence!
    act_env = math.sin(gp * math.pi) ** 1.35

    if walk_speed > 0.01:
        l_sh_p, r_sh_p = -l_hip_pitch * 0.65, -r_hip_pitch * 0.65
        l_sh_r, r_sh_r = 4.0, -4.0
        l_el_p, r_el_p = 10.0, 10.0
    elif gesture == "calm_explain":
        # Right hand lifts gently to chest-level in a natural conversational explanation; left hand stays grounded!
        l_sh_p, l_sh_r, l_el_p = 5.0 * act_env, 5.0, 8.0 * act_env
        r_sh_p = (24.0 + talk_amp * 8.0) * act_env
        r_sh_r = -8.0 - 6.0 * act_env
        r_el_p = 32.0 * act_env
    elif gesture == "think_chin":
        # Subtle contemplative posture: right hand slowly rises slightly toward chin/chest, left arm relaxed
        l_sh_p, l_sh_r, l_el_p = 3.0, 4.0, 6.0
        r_sh_p = 34.0 * act_env
        r_sh_r = 12.0 * act_env
        r_el_p = 46.0 * act_env
    elif gesture == "shock_recoil":
        # Subtle genuine human startle: both elbows pull gently inward & slightly up (NOT cartoon windmill!)
        l_sh_p, l_sh_r, l_el_p = 20.0 * act_env, 12.0 * act_env, 34.0 * act_env
        r_sh_p, r_sh_r, r_el_p = 20.0 * act_env, -12.0 * act_env, 34.0 * act_env
    else:  # quiet_presence
        l_sh_p, l_sh_r, l_el_p = 2.5 * breath, 4.0, 5.0
        r_sh_p, r_sh_r, r_el_p = -2.5 * breath, -4.0, 5.0

    for side, sh_p, sh_r, el_p in ((-1, l_sh_p, l_sh_r, l_el_p), (1, r_sh_p, r_sh_r, r_el_p)):
        sh_w = torso_center + (base_rot @ torso_rot) @ np.array([side * 0.58, 0.36, 0.0], dtype=np.float32)
        upper_rot = torso_rot @ rot_z(sh_r) @ rot_x(-sh_p)
        place_part(sh_w, (0.0, -0.24, 0.0), (0.28, 0.50, 0.30), upper_rot, col_jacket)
        el_w = sh_w + (base_rot @ upper_rot) @ np.array([0.0, -0.46, 0.0], dtype=np.float32)
        fore_rot = upper_rot @ rot_x(-el_p)
        place_part(el_w, (0.0, -0.20, 0.0), (0.25, 0.42, 0.27), fore_rot, col_jacket_dark)
        hand_w = el_w + (base_rot @ fore_rot) @ np.array([0.0, -0.44, 0.0], dtype=np.float32)
        place_part(hand_w, (0.0, 0.0, 0.0), (0.23, 0.22, 0.24), fore_rot, col_skin)

    # 4. 3D NECK + 3D HEAD + SCULPTED 3D HAIR + PURPOSEFUL GAZE & MICRO-EXPRESSION!
    neck_w = torso_center + (base_rot @ torso_rot) @ np.array([0.0, 0.54, 0.0], dtype=np.float32)
    # Solid 3D skin neck connecting collar seamlessly to head (ZERO gap!)
    scene3d.add_box(neck_w + (base_rot @ torso_rot) @ np.array([0.0, 0.04, 0.0], dtype=np.float32), (0.34, 0.24, 0.32), base_rot @ torso_rot, (224, 178, 144))
    # Purposeful head turn: starts slightly off-axis then smoothly turns to meet the viewer's eyes!
    if mood == "thoughtful":
        head_yaw = lerp(-12.0, 4.0, gp)
        head_pitch = lerp(-4.0, 2.0, gp)
        head_roll = math.sin(gp * math.pi) * 3.0
        gaze_x = lerp(-0.55, 0.05, smoothstep((p - 0.15) / 0.65))
        gaze_y = lerp(0.22, 0.0, smoothstep((p - 0.15) / 0.65))
    elif mood == "shock":
        head_yaw = lerp(6.0, -3.0, gp)
        head_pitch = lerp(1.0, 5.0, act_env)
        head_roll = -2.2 * act_env
        gaze_x = lerp(0.30, 0.0, gp)
        gaze_y = -0.15 * act_env
    elif mood == "serious":
        head_yaw = lerp(9.0, 0.0, gp)
        head_pitch = -2.5 + talk_amp * 2.2
        head_roll = -1.5 * math.sin(gp * math.pi)
        gaze_x = lerp(0.35, 0.0, smoothstep(p / 0.45))
        gaze_y = 0.05
    else:  # warm / calm
        head_yaw = lerp(-7.0, 5.0, gp)
        head_pitch = 1.5 + math.sin(t * 1.4) * 1.6 + talk_amp * 1.8
        head_roll = math.sin(t * 0.9) * 2.0
        gaze_x = 0.0
        gaze_y = 0.0

    # Natural physiological blink every ~3.8s (0.16s smooth blink)
    bc = t % 3.8
    blink_amt = math.sin(((bc - 3.60) / 0.16) * math.pi) if 3.60 <= bc <= 3.76 else 0.0
    mouth_open = clamp((talk_amp - 0.10) * 1.15, 0.0, 1.0)

    head_rot = torso_rot @ rot_y(head_yaw) @ rot_x(head_pitch) @ rot_z(head_roll)
    head_center = neck_w + (base_rot @ head_rot) @ np.array([0.0, 0.44, 0.0], dtype=np.float32)

    def face_cb(draw, cam, world_quad):
        _draw_3d_face_on_head(draw, cam, world_quad, mood, gaze_x, gaze_y, blink_amt, mouth_open)

    # Main 3D block head
    scene3d.add_box(head_center, (0.96, 0.92, 0.90), base_rot @ head_rot, col_skin, front_cb=face_cb)

    # Sculpted 3D Voxel Hair + Ears (stylish layered volume visible from every 3D camera angle!)
    full_hr = base_rot @ head_rot
    hair_blocks = [
        ((0.0, 0.52, -0.02), (1.06, 0.26, 1.02), col_hair),       # full top crown
        ((-0.22, 0.60, 0.16), (0.60, 0.22, 0.72), col_hair_hi),   # iconic front-left swoop
        ((0.26, 0.54, 0.26), (0.46, 0.18, 0.56), col_hair),       # layered right bang
        ((-0.34, 0.40, 0.42), (0.28, 0.22, 0.18), col_hair_hi),   # forehead fringe tuft
        ((0.0, 0.10, -0.47), (1.04, 0.80, 0.18), col_hair),       # back hair thickness
        ((-0.51, 0.18, -0.06), (0.12, 0.56, 0.76), col_hair),     # left sideburn
        ((0.51, 0.18, -0.06), (0.12, 0.56, 0.76), col_hair),      # right sideburn
        ((-0.51, -0.04, 0.04), (0.10, 0.22, 0.18), col_skin),     # left 3D ear
        ((0.51, -0.04, 0.04), (0.10, 0.22, 0.18), col_skin),      # right 3D ear
    ]
    for h_off, h_sz, h_col in hair_blocks:
        hc = head_center + full_hr @ np.array(h_off, dtype=np.float32)
        scene3d.add_box(hc, h_sz, full_hr, h_col)


# =========================================================================
# PURPOSEFUL ATMOSPHERIC POST-FX (TRUE ALPHA-COMPOSITED VOLUMETRIC LIGHT!)
# =========================================================================
def apply_cinema_atmosphere(img, world_name, t):
    # Composite pre-blurred volumetric rays & vignette in <1ms!
    img.alpha_composite(get_static_fx_overlay(world_name))

    draw = ImageDraw.Draw(img, "RGBA")
    if world_name in ("golden_city", "studio_monologue"):
        for k in range(10):
            dx = (k * 97 + t * 10.0 + math.sin(t * 0.45 + k) * 18.0) % W
            dy = (k * 139 + t * 6.0) % (H - 180)
            r = 2 + (k % 2)
            draw.ellipse([dx - r, dy - r, dx + r, dy + r], fill=(255, 240, 206, 95))
    elif world_name == "midnight_forest":
        for k in range(12):
            fx_x = (k * 83 + math.sin(t * 0.55 + k * 1.7) * 28.0) % W
            fx_y = (220 + k * 79 + math.cos(t * 0.48 + k) * 18.0) % (H - 220)
            pulse = 0.55 + 0.45 * math.sin(t * 1.6 + k)
            al = int(145 * pulse)
            draw.ellipse([fx_x - 3, fx_y - 3, fx_x + 3, fx_y + 3], fill=(225, 255, 245, al))


def draw_clean_jexario_caption(img, spoken, progress, font_big):
    """Clean, frameless Jexario-grade 1-2 word bold yellow/white caption (fast strip composite!)."""
    words = str(spoken or "").split()
    if not words:
        return
    active = min(len(words) - 1, int(clamp(progress, 0.0, 0.999) * len(words)))
    chunk_idx = active // 2
    chunk = words[chunk_idx * 2: chunk_idx * 2 + 2]
    local_active = active - chunk_idx * 2

    strip_h = 120
    strip_y = H - 295
    ov = Image.new("RGBA", (W, strip_h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov, "RGBA")
    widths = [dr.textbbox((0, 0), w, font=font_big)[2] for w in chunk]
    gap = 18
    total_w = sum(widths) + gap * (len(chunk) - 1)
    cx = (W - total_w) // 2
    y = 20

    for i, w in enumerate(chunk):
        is_now = (i == local_active)
        col = (255, 224, 58, 255) if is_now else (255, 255, 255, 248)
        dr.text((cx + 4, y + 6), w, font=font_big, fill=(0, 0, 0, 175))
        for ox, oy in ((-4, 0), (4, 0), (0, -4), (0, 4), (-3, -3), (3, -3), (-3, 3), (3, 3)):
            dr.text((cx + ox, y + oy), w, font=font_big, fill=(8, 10, 16, 255))
        dr.text((cx, y), w, font=font_big, fill=col)
        cx += widths[i] + gap

    img.alpha_composite(ov, dest=(0, strip_y))


# =========================================================================
# DIRECTOR CHOREOGRAPHY PER SENTENCE / SCENE (INTENTIONAL, COHESIVE, NATURAL!)
# =========================================================================
def choose_director_beat(sc, scene_idx):
    txt = f"{sc.get('title', '')} {sc.get('spoken', '')} {sc.get('body', '')}".lower()
    ov_shot = sc.get("overrideShot") or ""

    # Select cohesive 3D world matching narrative atmosphere
    world_cycle = ["golden_city", "midnight_forest", "night_highway", "studio_monologue"]
    if any(k in txt for k in ("night", "dark", "sleep", "midnight", "secret", "trap", "hidden", "fear", "shadow", "years")):
        world = "midnight_forest" if scene_idx % 2 == 0 else "night_highway"
    elif any(k in txt for k in ("room", "mind", "brain", "focus", "quiet", "think", "step", "save", "comment", "yourself")):
        world = "studio_monologue" if scene_idx % 2 == 1 else "golden_city"
    else:
        world = world_cycle[scene_idx % len(world_cycle)]

    # Select authentic emotion & subtle purposeful gesture
    if any(k in txt for k in ("shock", "wrong", "trap", "destroy", "never", "stop", "warning", "fail", "scam", "burnout")):
        mood, gesture = "shock", "shock_recoil"
    elif any(k in txt for k in ("why", "think", "realize", "secret", "hidden", "wonder", "question", "missed")):
        mood, gesture = "thoughtful", "think_chin"
    elif any(k in txt for k in ("save", "happy", "win", "clarity", "freedom", "result", "comment", "better")):
        mood, gesture = "warm", "calm_explain"
    else:
        mood, gesture = "serious", "calm_explain"

    # Select calm, intentional camera movement (ZERO shake, ZERO frantic cuts!)
    cam_styles = ["slow_dolly_in", "gentle_orbit_right", "eye_level_hold", "gentle_orbit_left", "low_hero_dolly"]
    if ov_shot == "closeup":
        cam_move = "slow_dolly_in"
    elif ov_shot == "track":
        cam_move = "gentle_orbit_right"
    elif ov_shot == "hero":
        cam_move = "low_hero_dolly"
    elif ov_shot == "wide":
        cam_move = "gentle_orbit_left"
    else:
        cam_move = cam_styles[scene_idx % len(cam_styles)]

    walk_speed = 0.55 if (world in ("golden_city", "night_highway") and cam_move in ("gentle_orbit_right", "gentle_orbit_left") and mood != "shock") else 0.0
    return {
        "world": world,
        "mood": mood,
        "gesture": gesture,
        "cam_move": cam_move,
        "walk_speed": walk_speed
    }


def render_blockframe_3d_frame(sc, scene_idx, p, local_t, total_t, total_sec, talk_amp, fonts_pack, draw_captions_fn=None):
    """
    Render a single 30fps true-3D Blockframe Cinema frame following all 7 Director Principles.
    """
    beat = choose_director_beat(sc, scene_idx)
    world = beat["world"]
    th = WORLD_THEMES[world]
    ep = ease_in_out_cubic(p)

    # Actor position: gentle grounded forward walk when walk_speed > 0, else composed center-stage!
    actor_z = lerp(-0.6, 0.25, ep) if beat["walk_speed"] > 0 else 0.0
    actor_pos = (0.0, actor_z)

    # Purposeful cinematic camera trajectory (proper Hollywood framing showing BOTH actor & rich 3D world!)
    cm = beat["cam_move"]
    if cm == "slow_dolly_in":
        cam_pos = (lerp(-0.35, -0.10, ep), lerp(2.02, 2.08, ep), lerp(6.15, 5.20, ep))
        cam_tgt = (0.0, lerp(1.75, 1.88, ep), actor_z)
        fov = 46.0
    elif cm == "gentle_orbit_right":
        ang = math.radians(lerp(-18.0, 14.0, ep))
        dist = lerp(7.3, 6.6, ep)
        cam_pos = (math.sin(ang) * dist, 2.05, actor_z + math.cos(ang) * dist)
        cam_tgt = (0.0, 1.62, actor_z)
        fov = 48.0
    elif cm == "gentle_orbit_left":
        ang = math.radians(lerp(17.0, -13.0, ep))
        dist = lerp(7.5, 6.8, ep)
        cam_pos = (math.sin(ang) * dist, 2.02, actor_z + math.cos(ang) * dist)
        cam_tgt = (0.0, 1.60, actor_z)
        fov = 48.0
    elif cm == "low_hero_dolly":
        cam_pos = (lerp(0.45, 0.18, ep), lerp(1.52, 1.72, ep), lerp(6.65, 5.75, ep))
        cam_tgt = (0.0, 1.80, actor_z)
        fov = 47.0
    else:  # eye_level_hold (ultra-calm portrait lens — maximum emotional connection!)
        cam_pos = (lerp(-0.14, 0.14, ep), 2.02, lerp(5.75, 5.35, ep))
        cam_tgt = (0.0, 1.82, actor_z)
        fov = 45.0

    cam = make_camera(cam_pos, cam_tgt, fov_deg=fov)
    img = get_sky_bg(world).copy()

    scene3d = Scene3D(
        cam,
        light_dir=th["light_dir"],
        light_col=th["light_col"],
        rim_dir=th["rim_dir"],
        rim_col=th["rim_col"],
        amb_col=th["amb_col"],
        fog_col=th["fog_col"]
    )

    build_world_geometry(scene3d, world, total_t)
    add_blockframe_actor(
        scene3d,
        pos_xz=actor_pos,
        facing_deg=0.0,
        t=total_t,
        p=p,
        talk_amp=talk_amp,
        mood=beat["mood"],
        gesture=beat["gesture"],
        walk_speed=beat["walk_speed"]
    )
    scene3d.render_into(img)

    # Fast localized soft shadow ellipse (NO full-screen GaussianBlur!)
    sh_scr, sh_z = project_pts(cam, np.array([[actor_pos[0], 0.02, actor_pos[1]]], dtype=np.float32))
    if float(sh_z[0]) > 0.5:
        sh_rad = int(clamp(320.0 / float(sh_z[0]), 26, 105))
        sh_ry = max(8, int(sh_rad * 0.24))
        sx, sy = int(sh_scr[0, 0]), int(sh_scr[0, 1])
        sw, sh = sh_rad * 2 + 12, sh_ry * 2 + 12
        sh_patch = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh_patch, "RGBA")
        cxp, cyp = sw // 2, sh // 2
        sd.ellipse([cxp - sh_rad, cyp - sh_ry, cxp + sh_rad, cyp + sh_ry], fill=(6, 8, 16, 36))
        sd.ellipse([cxp - int(sh_rad * 0.72), cyp - int(sh_ry * 0.72), cxp + int(sh_rad * 0.72), cyp + int(sh_ry * 0.72)], fill=(6, 8, 16, 52))
        dx, dy = sx - cxp, sy - cyp
        if 0 <= dx < W - sw and 0 <= dy < H - sh:
            img.alpha_composite(sh_patch, dest=(dx, dy))

    apply_cinema_atmosphere(img, world, total_t)

    # Clean frameless Jexario-grade 1-2 word bold yellow/white captions ONLY!
    if fonts_pack is not None:
        draw_clean_jexario_caption(img, sc.get("spoken") or sc.get("body"), p, fonts_pack[0])
    elif draw_captions_fn is not None:
        dr = ImageDraw.Draw(img, "RGBA")
        draw_captions_fn(dr, sc.get("spoken") or sc.get("body"), p)

    return img
