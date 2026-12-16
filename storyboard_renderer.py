import json
import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageEnhance
import imageio_ffmpeg
import animator_2d
import blockframe_3d
import wwe_ring_3d
import mp4_renderer

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
W, H = 720, 1280


def extract_broll_frame(clip_path, sec_offset, out_jpg):
    ext = os.path.splitext(clip_path)[1].lower()
    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        im = Image.open(clip_path).convert("RGB")
        return mp4_renderer.crop_cover(im, W, H, zoom=1.06)
    cmd = [
        FFMPEG, "-y", "-ss", f"{sec_offset:.2f}", "-i", clip_path,
        "-frames:v", "1", "-q:v", "3", out_jpg
    ]
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if r.returncode == 0 and os.path.exists(out_jpg) and os.path.getsize(out_jpg) > 2000:
        im = Image.open(out_jpg).convert("RGB")
        return mp4_renderer.crop_cover(im, W, H, zoom=1.05)
    return None


def render_storyboard(job):
    out_dir = job["outDir"]
    os.makedirs(out_dir, exist_ok=True)
    visual_style = job.get("visualStyle", "noir_detective")
    sentences = job.get("sentences") or []
    broll_paths = [p for p in (job.get("brollPaths") or []) if os.path.exists(p)]
    channel_handle = job.get("channelHandle", "vibestudio.us")
    is_2d = visual_style in animator_2d.CINEMA_2D_STYLES
    scrim = mp4_renderer.make_scrim_rgba()
    fonts_pack = (
        mp4_renderer.F_HOOK, mp4_renderer.F_TITLE, mp4_renderer.F_STEP,
        mp4_renderer.F_NUM, mp4_renderer.F_SMALL, mp4_renderer.F_BADGE, mp4_renderer.F_TINY
    )

    total = max(1, len(sentences))
    frames_out = []

    for i, sent in enumerate(sentences):
        idx = int(sent.get("idx") or (i + 1))
        text = str(sent.get("text") or "").strip()
        action = sent.get("action") or "eureka_reveal"
        pose = sent.get("pose") or "talk"
        camera_shot = sent.get("cameraShot") or "wide"
        title = str(sent.get("title") or (" ".join(text.split()[:6]).upper()))
        sc = {
            "type": sent.get("sceneType") or "context",
            "label": f"CÂU {idx:02d}/{total:02d} · {camera_shot.upper()}",
            "title": title,
            "body": text,
            "spoken": text,
            "overrideAction": action,
            "overridePose": pose,
            "overrideShot": camera_shot,
            "chartLabelA": "Old Way",
            "chartValA": 24,
            "chartLabelB": "+7% System",
            "chartValB": 91,
            "steps": ["Cut noise fast", "Lock daily system", "Measure real proof"]
        }

        t_sim = i * 3.1 + 0.72
        local_t = 0.65
        total_sec = max(30.0, total * 3.5)

        if visual_style == "blockframe_3d":
            im = blockframe_3d.render_blockframe_3d_frame(
                sc, i, 0.55, local_t, t_sim, total_sec, 0.48, (mp4_renderer.F_JEXARIO,)
            )
            final_rgb = im.convert("RGB")
        elif visual_style == "wwe_stickman_3d":
            im = wwe_ring_3d.render_wwe_3d_frame(
                sc, i, 0.55, local_t, t_sim, total_sec, 0.48, (mp4_renderer.F_JEXARIO,)
            )
            final_rgb = im.convert("RGB")
        elif is_2d:
            im = animator_2d.render_2d_action_frame(
                visual_style, sc, 0.55, local_t, t_sim, total_sec, {}, None, channel_handle, 0.45, fonts_pack
            )
            blockframe_3d.draw_clean_jexario_caption(im, text, 0.45, mp4_renderer.F_JEXARIO)
            final_rgb = im.convert("RGB")
        else:
            bg = None
            if broll_paths:
                bp = broll_paths[i % len(broll_paths)]
                tmp_jpg = os.path.join(out_dir, f"_tmp_bg_{idx:02d}.jpg")
                bg = extract_broll_frame(bp, 0.5 + (i % 4) * 1.1, tmp_jpg)
                try:
                    if os.path.exists(tmp_jpg):
                        os.remove(tmp_jpg)
                except OSError:
                    pass
            if bg is None:
                bg = Image.new("RGB", (W, H), (16, 18, 34))
            bg = ImageEnhance.Contrast(bg).enhance(1.08)
            ov = mp4_renderer.draw_overlay_frame(
                scrim, sc, 0.52, local_t, t_sim, total_sec, {}, None, channel_handle, visual_style, 0.62
            )
            final_rgb = Image.alpha_composite(bg.convert("RGBA"), ov).convert("RGB")

        out_png = os.path.join(out_dir, f"sentence_{idx:02d}.png")
        final_rgb.save(out_png, "PNG", optimize=True)
        frames_out.append({
            "idx": idx,
            "imagePath": out_png,
            "action": action,
            "pose": pose,
            "cameraShot": camera_shot
        })

    return {"ok": True, "count": len(frames_out), "frames": frames_out}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if len(sys.argv) < 2:
        sys.stderr.write("Usage: storyboard_renderer.py <storyboard_job.json>\n")
        sys.exit(1)
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        job = json.load(f)
    res = render_storyboard(job)
    print(json.dumps(res, ensure_ascii=True))
