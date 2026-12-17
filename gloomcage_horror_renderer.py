#!/usr/bin/env python3
"""
GLOOMCAGE Horror Lore — Reusable 1080x1920 Vertical Video Renderer
==================================================================
Manifest-driven Python renderer for US-audience animated folklore horror Shorts
(YouTube Shorts & TikTok Creator Rewards 61.5s–64.5s).

Usage:
    python gloomcage_horror_renderer.py --manifest exports/gloomcage-ep01-wendigo/ep01_wendigo_manifest.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import edge_tts
import imageio_ffmpeg
import numpy as np
from PIL import (
    Image,
    ImageChops,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageFont,
)
from scipy import signal

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SR = 48000


# ---------------------------------------------------------------------------
# Helpers & Typography
# ---------------------------------------------------------------------------

def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t, 0.0, 1.0)


def smoothstep(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def load_font(size: int, style: str = "impact") -> ImageFont.FreeTypeFont:
    candidates_map = {
        "impact": [
            r"C:\Windows\Fonts\impact.ttf",
            r"C:\Windows\Fonts\ariblk.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ],
        "black": [
            r"C:\Windows\Fonts\ariblk.ttf",
            r"C:\Windows\Fonts\impact.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
        ],
        "bold": [
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\bahnschrift.ttf",
        ],
        "condensed": [
            r"C:\Windows\Fonts\ARIALNB.TTF",
            r"C:\Windows\Fonts\impact.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ],
        "mono": [
            r"C:\Windows\Fonts\consolab.ttf",
            r"C:\Windows\Fonts\lucon.ttf",
            r"C:\Windows\Fonts\courbd.ttf",
        ],
        "mono_reg": [
            r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\cour.ttf",
        ],
    }
    for path in candidates_map.get(style, candidates_map["impact"]):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: Tuple[int, int, int, int],
    tracking: int = 8,
    stroke_width: int = 0,
    stroke_fill: Tuple[int, int, int, int] = (0, 0, 0, 255),
) -> Tuple[int, int]:
    widths = []
    max_h = 0
    for ch in text:
        bbox = draw.textbbox((0, 0), ch, font=font)
        w = max(1, bbox[2] - bbox[0])
        h = max(1, bbox[3] - bbox[1])
        if ch == " ":
            w = max(w, int(font.size * 0.32))
        widths.append(w)
        max_h = max(max_h, h)
    total_w = sum(widths) + tracking * max(0, len(text) - 1)
    x = int(center_x - total_w / 2)
    for ch, w in zip(text, widths):
        if ch != " ":
            draw.text(
                (x, y),
                ch,
                font=font,
                fill=fill,
                stroke_width=stroke_width,
                stroke_fill=stroke_fill,
            )
        x += w + tracking
    return total_w, max_h


def make_gloomcage_header_layer(
    w: int,
    h: int,
    title: str = "GLOOMCAGE",
    cage_number: Optional[str] = None,
    location_tag: Optional[str] = None,
) -> Image.Image:
    """Create crisp glowing crimson GLOOMCAGE header + optional tactical CAGE sub-bar within safe top margin."""
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # Subtle dark top vignette band for maximum contrast
    grad = np.zeros((340, w, 4), dtype=np.uint8)
    ys = np.linspace(1.0, 0.0, 340)[:, None]
    grad[:, :, 3] = np.clip((ys ** 1.45) * 215, 0, 255).astype(np.uint8)
    layer.paste(Image.fromarray(grad, "RGBA"), (0, 0))

    font = load_font(92, "impact")
    cy = 88

    # Outer crimson bloom
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    draw_tracked_text(gd, w // 2, cy, title, font, (255, 18, 28, 255), tracking=12, stroke_width=14, stroke_fill=(190, 0, 12, 255))
    glow_wide = glow.filter(ImageFilter.GaussianBlur(22))
    glow_tight = glow.filter(ImageFilter.GaussianBlur(7))
    layer = Image.alpha_composite(layer, glow_wide)
    layer = Image.alpha_composite(layer, glow_tight)

    # Crisp dark outline + bright crimson fill with slight inner bevel
    fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    # Drop shadow
    draw_tracked_text(fd, w // 2 + 4, cy + 7, title, font, (0, 0, 0, 230), tracking=12, stroke_width=8, stroke_fill=(0, 0, 0, 230))
    # Main letterforms
    draw_tracked_text(fd, w // 2, cy, title, font, (255, 36, 44, 255), tracking=12, stroke_width=7, stroke_fill=(16, 4, 6, 255))
    # Subtle hot highlight pass on top half
    hi = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hi)
    draw_tracked_text(hd, w // 2, cy, title, font, (255, 130, 125, 110), tracking=12, stroke_width=0)
    hi_arr = np.array(hi)
    hi_arr[cy + 45 :, :, 3] = 0
    fg = Image.alpha_composite(fg, Image.fromarray(hi_arr, "RGBA"))

    # Clean tactical sub-bar directly underneath: [CAGE #01] · NORTHERN MINNESOTA
    bar_d = ImageDraw.Draw(fg)
    if cage_number or location_tag:
        cage_str = f"CAGE #{str(cage_number).lstrip('#')}" if cage_number else ""
        loc_str = str(location_tag).upper().strip() if location_tag else ""
        font_tag = load_font(26, "mono")
        pad_x = 18
        badge_w = 0
        if cage_str:
            bb_c = bar_d.textbbox((0, 0), cage_str, font=font_tag)
            badge_w = (bb_c[2] - bb_c[0]) + 24
        rest_str = f"  ·  {loc_str}" if (cage_str and loc_str) else loc_str
        bb_r = bar_d.textbbox((0, 0), rest_str, font=font_tag) if rest_str else (0, 0, 0, 0)
        rest_w = (bb_r[2] - bb_r[0]) if rest_str else 0
        pill_w = badge_w + rest_w + pad_x * 2 + 6
        pill_h = 46
        px0 = (w - pill_w) // 2
        py0 = cy + 114
        px1 = px0 + pill_w
        py1 = py0 + pill_h

        # Dark riveted tactical sub-bar background
        bar_d.rounded_rectangle([px0, py0, px1, py1], radius=8, fill=(12, 14, 18, 215), outline=(215, 32, 42, 225), width=3)
        cur_x = px0 + pad_x
        if cage_str:
            # Crimson micro-badge pill for CAGE #01
            bar_d.rounded_rectangle([cur_x - 6, py0 + 6, cur_x - 6 + badge_w, py1 - 6], radius=5, fill=(195, 22, 32, 245))
            bb_c = bar_d.textbbox((0, 0), cage_str, font=font_tag)
            ctw = bb_c[2] - bb_c[0]
            cth = bb_c[3] - bb_c[1]
            cx_t = cur_x - 6 + (badge_w - ctw) // 2 - bb_c[0]
            cy_t = py0 + (pill_h - cth) // 2 - bb_c[1] - 1
            bar_d.text((cx_t, cy_t), cage_str, font=font_tag, fill=(255, 246, 246, 255))
            cur_x += badge_w - 4
        if rest_str:
            bb_r = bar_d.textbbox((0, 0), rest_str, font=font_tag)
            rth = bb_r[3] - bb_r[1]
            ry_t = py0 + (pill_h - rth) // 2 - bb_r[1] - 1
            bar_d.text((cur_x, ry_t), rest_str, font=font_tag, fill=(230, 236, 244, 245))
    else:
        bar_y = cy + 106
        bar_d.rectangle([w // 2 - 210, bar_y, w // 2 + 210, bar_y + 4], fill=(220, 26, 36, 200))

    return Image.alpha_composite(layer, fg)


def make_vignette_mask(w: int, h: int, strength: float = 0.65, power: float = 2.0, color: Tuple[int, int, int] = (0, 0, 0)) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / (w - 1) - 0.5) * 2.0
    ny = (yy / (h - 1) - 0.5) * 2.0
    r = np.sqrt(nx * nx * 0.95 + ny * ny * 0.85)
    t = np.maximum(0.0, (r - 0.42) / 0.85)
    alpha = np.clip((t ** power) * strength * 255.0, 0, 255).astype(np.uint8)
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[:, :, 0] = color[0]
    arr[:, :, 1] = color[1]
    arr[:, :, 2] = color[2]
    arr[:, :, 3] = alpha
    return Image.fromarray(arr, "RGBA")


def fast_blur(img: Image.Image, radius: float) -> Image.Image:
    """Fast visually-equivalent Gaussian blur for large RGBA glow/mist layers (30x faster at 1080x1920)."""
    if radius <= 2.5:
        return img.filter(ImageFilter.GaussianBlur(radius))
    w, h = img.size
    ds = 4 if radius >= 10.0 else 2
    small = img.resize((max(1, w // ds), max(1, h // ds)), Image.Resampling.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(radius / ds))
    return small.resize((w, h), Image.Resampling.BILINEAR)


def scale_alpha(img: Image.Image, factor: float) -> Image.Image:
    out = img.copy()
    f = clamp(factor, 0.0, 1.0)
    out.putalpha(out.getchannel("A").point(lambda v: int(v * f)))
    return out


def cover_resize(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    sw, sh = img.size
    scale = max(target_w / sw, target_h / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    res = img.resize((nw, nh), Image.Resampling.LANCZOS)
    x0 = (nw - target_w) // 2
    y0 = (nh - target_h) // 2
    return res.crop((x0, y0, x0 + target_w, y0 + target_h))


def ken_burns_crop_with_box(
    base: Image.Image,
    out_w: int,
    out_h: int,
    zoom: float,
    focus_x: float = 0.5,
    focus_y: float = 0.5,
    shake_x: float = 0.0,
    shake_y: float = 0.0,
) -> Tuple[Image.Image, Tuple[float, float, float, float]]:
    """Fast high-quality sub-pixel pan/zoom crop returning (image, normalized_box=(nx0, ny0, ncw, nch))."""
    bw, bh = base.size
    zoom = max(1.0, zoom)
    cw = bw / zoom
    ch = bh / zoom
    cx = bw * focus_x + shake_x * (bw / out_w)
    cy = bh * focus_y + shake_y * (bh / out_h)
    x0 = clamp(cx - cw / 2.0, 0.0, bw - cw)
    y0 = clamp(cy - ch / 2.0, 0.0, bh - ch)
    img = base.transform(
        (out_w, out_h),
        Image.Transform.EXTENT,
        (x0, y0, x0 + cw, y0 + ch),
        resample=Image.Resampling.BILINEAR,
    )
    return img, (x0 / bw, y0 / bh, cw / bw, ch / bh)


def ken_burns_crop(
    base: Image.Image,
    out_w: int,
    out_h: int,
    zoom: float,
    focus_x: float = 0.5,
    focus_y: float = 0.5,
    shake_x: float = 0.0,
    shake_y: float = 0.0,
) -> Image.Image:
    """Fast high-quality sub-pixel pan/zoom crop from base image."""
    img, _ = ken_burns_crop_with_box(base, out_w, out_h, zoom, focus_x, focus_y, shake_x, shake_y)
    return img


# ---------------------------------------------------------------------------
# TTS Synthesis with Word Boundaries & Exact Timing Control
# ---------------------------------------------------------------------------

@dataclass
class WordTiming:
    text: str
    start: float
    end: float


@dataclass
class SegmentAudio:
    scene_id: str
    samples: np.ndarray  # float32 mono 48kHz
    speech_dur: float
    words: List[WordTiming]
    pre_pad: float
    post_pad: float
    scene_start: float = 0.0
    scene_dur: float = 0.0


def _decode_mp3_bytes_to_f32(mp3_bytes: bytes) -> np.ndarray:
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(mp3_bytes)
        mp3_path = f.name
    wav_path = mp3_path + ".wav"
    try:
        subprocess.run(
            [FFMPEG, "-y", "-i", mp3_path, "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", wav_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            creationflags=CREATE_NO_WINDOW,
        )
        with wave.open(wav_path, "rb") as w:
            raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        return raw.astype(np.float32) / 32768.0
    finally:
        for p in (mp3_path, wav_path):
            if os.path.exists(p):
                os.remove(p)


def _trim_and_compact_speech(
    audio: np.ndarray,
    words: List[WordTiming],
    max_internal_silence: float = 0.28,
) -> Tuple[np.ndarray, List[WordTiming]]:
    """Trim dead leading/trailing silence and gently compact overly long internal pauses while updating word timestamps."""
    thresh = 0.008
    nz = np.where(np.abs(audio) > thresh)[0]
    if len(nz) == 0:
        return audio, words
    lead_pad = int(0.03 * SR)
    tail_pad = int(0.05 * SR)
    start_idx = max(0, int(nz[0]) - lead_pad)
    end_idx = min(len(audio), int(nz[-1]) + tail_pad)
    trimmed = audio[start_idx:end_idx]
    lead_shift = start_idx / SR
    shifted_words = [
        WordTiming(w.text, max(0.0, w.start - lead_shift), max(0.01, w.end - lead_shift))
        for w in words
    ]

    if max_internal_silence <= 0.0 or len(trimmed) < SR:
        return trimmed, shifted_words

    # Detect contiguous silent spans > max_internal_silence + 0.08s using 20ms RMS windows
    win = int(0.02 * SR)
    n_wins = len(trimmed) // win
    if n_wins < 5:
        return trimmed, shifted_words
    rms = np.sqrt(np.mean(trimmed[: n_wins * win].reshape(n_wins, win) ** 2, axis=1))
    is_silent = rms < 0.0045

    cuts: List[Tuple[int, int]] = []  # (cut_start_sample, cut_end_sample)
    i = 0
    keep_half = int(max_internal_silence * 0.5 * SR)
    min_trigger = int((max_internal_silence + 0.08) * SR)
    while i < n_wins:
        if is_silent[i]:
            j = i
            while j < n_wins and is_silent[j]:
                j += 1
            s0 = i * win
            s1 = j * win
            if s0 > int(0.08 * SR) and s1 < len(trimmed) - int(0.08 * SR) and (s1 - s0) > min_trigger:
                c0 = s0 + keep_half
                c1 = s1 - keep_half
                if c1 > c0 + int(0.04 * SR):
                    cuts.append((c0, c1))
            i = j
        else:
            i += 1

    if not cuts:
        return trimmed, shifted_words

    # Stitch kept chunks with short 8ms crossfades to eliminate clicks
    chunks = []
    prev = 0
    xfade = int(0.008 * SR)
    for c0, c1 in cuts:
        chunks.append(trimmed[prev:c0])
        prev = c1
    chunks.append(trimmed[prev:])

    out = chunks[0].copy()
    for nxt in chunks[1:]:
        if len(out) >= xfade and len(nxt) >= xfade:
            fade_out = np.linspace(1.0, 0.0, xfade, dtype=np.float32)
            fade_in = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
            blended = out[-xfade:] * fade_out + nxt[:xfade] * fade_in
            out = np.concatenate([out[:-xfade], blended, nxt[xfade:]])
        else:
            out = np.concatenate([out, nxt])

    # Adjust word timings for removed silence spans
    new_words = []
    for w in shifted_words:
        removed_before_s = 0.0
        removed_before_e = 0.0
        for c0, c1 in cuts:
            t0, t1 = c0 / SR, c1 / SR
            removed = t1 - t0
            if w.start >= t1:
                removed_before_s += removed
            elif w.start > t0:
                removed_before_s += (w.start - t0)
            if w.end >= t1:
                removed_before_e += removed
            elif w.end > t0:
                removed_before_e += (w.end - t0)
        ns = max(0.0, w.start - removed_before_s)
        ne = max(ns + 0.04, w.end - removed_before_e)
        new_words.append(WordTiming(w.text, ns, ne))

    return out, new_words


async def _synth_single_phrase(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    max_sil: float,
) -> Tuple[np.ndarray, List[WordTiming]]:
    comm = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        boundary="WordBoundary",
    )
    mp3 = bytearray()
    words: List[WordTiming] = []
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            mp3.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            s = chunk["offset"] / 1e7
            d = chunk["duration"] / 1e7
            words.append(WordTiming(chunk["text"], s, s + d))
    audio = _decode_mp3_bytes_to_f32(bytes(mp3))
    audio, words = _trim_and_compact_speech(audio, words, max_internal_silence=max_sil)
    words = _reattach_punctuation(text, words)
    return audio, words


async def _synthesize_all_segments(manifest: Dict[str, Any]) -> List[SegmentAudio]:
    tts_cfg = manifest["tts"]
    voice = tts_cfg.get("voice", "en-GB-RyanNeural")
    rate = tts_cfg.get("rate", "+6%")
    pitch = tts_cfg.get("pitch", "-10Hz")
    max_sil = float(tts_cfg.get("max_internal_silence", 0.28))

    results: List[SegmentAudio] = []
    for sc in manifest["scenes"]:
        sc_rate = sc.get("tts_rate", rate)
        sc_pitch = sc.get("tts_pitch", pitch)
        sc_max_sil = float(sc.get("max_internal_silence", max_sil))
        parts = sc.get("narration_parts")
        if parts and isinstance(parts, list):
            part_gap = float(sc.get("part_gap", 0.16))
            gap_samples = np.zeros(int(round(part_gap * SR)), dtype=np.float32)
            chunks: List[np.ndarray] = []
            all_words: List[WordTiming] = []
            cursor_sec = 0.0
            for pi, ptxt in enumerate(parts):
                paudio, pwords = await _synth_single_phrase(str(ptxt).strip(), voice, sc_rate, sc_pitch, sc_max_sil)
                for w in pwords:
                    all_words.append(WordTiming(w.text, w.start + cursor_sec, w.end + cursor_sec))
                chunks.append(paudio)
                cursor_sec += len(paudio) / SR
                if pi < len(parts) - 1 and len(gap_samples) > 0:
                    chunks.append(gap_samples)
                    cursor_sec += part_gap
            audio = np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.float32)
            words = all_words
        else:
            text = sc["narration"].strip()
            audio, words = await _synth_single_phrase(text, voice, sc_rate, sc_pitch, sc_max_sil)

        results.append(
            SegmentAudio(
                scene_id=sc["id"],
                samples=audio,
                speech_dur=len(audio) / SR,
                words=words,
                pre_pad=float(sc.get("pre_pad", 0.15)),
                post_pad=float(sc.get("post_pad", 0.35)),
            )
        )
    return results


def _reattach_punctuation(original_text: str, words: List[WordTiming]) -> List[WordTiming]:
    """Preserve exclamation marks, periods, question marks, and contractions on WordBoundary tokens."""
    # Split original text into word tokens with punctuation attached
    raw_tokens = re.findall(r"[A-Za-z0-9']+[^\sA-Za-z0-9']*", original_text)
    if not words:
        return words
    out = []
    ti = 0
    for w in words:
        clean_w = re.sub(r"[^A-Za-z0-9']", "", w.text).lower()
        matched = w.text
        for look in range(ti, min(len(raw_tokens), ti + 3)):
            clean_t = re.sub(r"[^A-Za-z0-9']", "", raw_tokens[look]).lower()
            if clean_t == clean_w or (clean_w and clean_t.startswith(clean_w)):
                matched = raw_tokens[look]
                ti = look + 1
                break
        out.append(WordTiming(matched, w.start, w.end))
    return out


def calibrate_timeline(segments: List[SegmentAudio], manifest: Dict[str, Any]) -> float:
    """Assign exact scene start/duration and ensure total runtime lands squarely inside target_min..target_max."""
    vid = manifest["video"]
    tmin = float(vid.get("target_min_sec", 61.5))
    tmax = float(vid.get("target_max_sec", 64.5))
    target_ideal = float(vid.get("target_ideal_sec", 63.0))
    final_black = float(manifest.get("final_black_sec", 0.40))

    # Optional precision per-scene target_dur mode (used by high-retention rapid-cut episodes like Ep02+)
    has_target_durs = any("target_dur" in sc for sc in manifest["scenes"])
    if has_target_durs:
        for seg, sc in zip(segments, manifest["scenes"]):
            td = sc.get("target_dur")
            if td is None:
                continue
            td = float(td)
            min_post = float(sc.get("min_post_pad", 0.10))
            avail_speech = max(0.40, td - seg.pre_pad - min_post)
            if seg.speech_dur > avail_speech:
                tempo = clamp(seg.speech_dur / avail_speech, 1.0, 1.32)
                seg.samples = _time_stretch_ffmpeg(seg.samples, tempo)
                seg.speech_dur = len(seg.samples) / SR
                seg.words = [WordTiming(w.text, w.start / tempo, w.end / tempo) for w in seg.words]
            seg.post_pad = max(0.04, td - seg.pre_pad - seg.speech_dur)

    # Enforce per-scene minimum durations where specified (e.g. iron_cage_cctv_breach >= 7.2s)
    for seg, sc in zip(segments, manifest["scenes"]):
        min_d = float(sc.get("min_dur", 0.0))
        cur_d = seg.pre_pad + seg.speech_dur + seg.post_pad
        if cur_d < min_d:
            seg.post_pad += (min_d - cur_d)

    def calc_total() -> float:
        return sum(s.pre_pad + s.speech_dur + s.post_pad for s in segments) + final_black

    total = calc_total()
    # Adjust story-scene pads smoothly if outside [tmin + 0.25, tmax - 0.25] while preserving exact intro choreography
    intro_types = ("iron_cage_cctv_breach", "fast_cage_breach")
    adjustable = [(s, sc) for s, sc in zip(segments, manifest["scenes"]) if sc["type"] not in intro_types]
    if not adjustable:
        adjustable = list(zip(segments, manifest["scenes"]))

    margin = 0.20 if has_target_durs else 0.40
    if total < tmin + margin:
        deficit = target_ideal - total
        add_each = deficit / len(adjustable)
        for s, _ in adjustable:
            s.post_pad += add_each
        total = calc_total()
    elif total > tmax - (0.20 if has_target_durs else 0.35):
        excess = total - target_ideal
        trimmable = []
        for s, sc in adjustable:
            floor = 0.75 if sc["type"] == "window_stinger" else 0.10
            avail = max(0.0, s.post_pad - floor)
            trimmable.append((s, avail))
        avail_sum = sum(a for _, a in trimmable)
        if avail_sum > 0:
            take_ratio = min(1.0, excess / avail_sum)
            for s, a in trimmable:
                s.post_pad -= a * take_ratio
        total = calc_total()
        if total > tmax - 0.20:
            story_segs = [s for s, _ in adjustable]
            speech_sum = sum(s.speech_dur for s in story_segs)
            other_sum = total - speech_sum
            desired_speech = max(35.0, target_ideal - other_sum)
            tempo = clamp(speech_sum / desired_speech, 1.0, 1.18)
            for s in story_segs:
                s.samples = _time_stretch_ffmpeg(s.samples, tempo)
                s.speech_dur = len(s.samples) / SR
                s.words = [WordTiming(w.text, w.start / tempo, w.end / tempo) for w in s.words]
            total = calc_total()

    t = 0.0
    for seg in segments:
        seg.scene_start = t
        seg.scene_dur = seg.pre_pad + seg.speech_dur + seg.post_pad
        t += seg.scene_dur
    return t + final_black


def _time_stretch_ffmpeg(samples: np.ndarray, tempo: float) -> np.ndarray:
    if abs(tempo - 1.0) < 0.005:
        return samples
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f1:
        in_wav = f1.name
    out_wav = in_wav + ".out.wav"
    try:
        pcm = np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
        with wave.open(in_wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        subprocess.run(
            [FFMPEG, "-y", "-i", in_wav, "-af", f"atempo={tempo:.4f}", "-ar", str(SR), "-ac", "1", out_wav],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            creationflags=CREATE_NO_WINDOW,
        )
        with wave.open(out_wav, "rb") as w:
            raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        return raw.astype(np.float32) / 32768.0
    finally:
        for p in (in_wav, out_wav):
            if os.path.exists(p):
                os.remove(p)


# ---------------------------------------------------------------------------
# Subtitle Grouping & Viral Caption Renderer
# ---------------------------------------------------------------------------

@dataclass
class CaptionBeat:
    text: str
    start: float
    end: float
    is_red: bool


def _normalize_phrase(s: str) -> str:
    return re.sub(r"[^A-Z0-9 ]", "", s.upper()).strip()


def build_captions(segments: List[SegmentAudio], manifest: Dict[str, Any]) -> List[CaptionBeat]:
    highlights_raw = [h.upper().strip() for h in manifest.get("highlight_words", [])]
    highlights_norm = [_normalize_phrase(h) for h in highlights_raw]
    multi_highlights = [h for h in highlights_norm if " " in h]
    single_highlights = set(h for h in highlights_norm if " " not in h)

    beats: List[CaptionBeat] = []
    for seg, sc in zip(segments, manifest["scenes"]):
        if not sc.get("show_captions", True):
            continue
        words = seg.words
        if not words:
            continue
        i = 0
        n = len(words)
        while i < n:
            # First check if a multi-word highlight starts at i
            matched_len = 0
            matched_red = False
            for k in (4, 3, 2):
                if i + k <= n:
                    cand = _normalize_phrase(" ".join(words[j].text for j in range(i, i + k)))
                    if cand in multi_highlights:
                        matched_len = k
                        matched_red = True
                        break
            if matched_len == 0:
                # Check if single word at i is a highlight word
                w0_norm = _normalize_phrase(words[i].text)
                if w0_norm in single_highlights:
                    matched_len = 1
                    matched_red = True
                else:
                    # Group 1-3 words cleanly without crossing punctuation or a highlight start
                    matched_len = 1
                    for k in range(1, 3):
                        if i + k >= n:
                            break
                        prev_txt = words[i + k - 1].text
                        if prev_txt.endswith((".", "!", "?", "—", ":")):
                            break
                        # Stop before a multi-word highlight or single highlight
                        nxt_norm = _normalize_phrase(words[i + k].text)
                        if nxt_norm in single_highlights:
                            break
                        stop_multi = False
                        for mk in (4, 3, 2):
                            if i + k + mk <= n:
                                mc = _normalize_phrase(" ".join(words[j].text for j in range(i + k, i + k + mk)))
                                if mc in multi_highlights:
                                    stop_multi = True
                                    break
                        if stop_multi:
                            break
                        cand_len = sum(len(words[j].text) for j in range(i, i + k + 1)) + k
                        if cand_len > 15:
                            break
                        matched_len = k + 1

            chunk_words = words[i : i + matched_len]
            txt = " ".join(w.text for w in chunk_words).upper().strip()
            # Clean stray leading ellipses on subtitles while keeping punch
            txt = re.sub(r"^\.\.\.\s*", "", txt)
            st = seg.scene_start + seg.pre_pad + chunk_words[0].start
            en = seg.scene_start + seg.pre_pad + chunk_words[-1].end + 0.10
            # Cap beat end at next word start or scene end
            if i + matched_len < n:
                nxt_st = seg.scene_start + seg.pre_pad + words[i + matched_len].start
                en = min(en, nxt_st + 0.02)
            en = min(en, seg.scene_start + seg.scene_dur - 0.04)
            if not matched_red:
                norm_txt = _normalize_phrase(txt)
                if norm_txt in highlights_norm or any(mh in norm_txt for mh in multi_highlights):
                    matched_red = True
            beats.append(CaptionBeat(text=txt, start=st, end=max(st + 0.14, en), is_red=matched_red))
            i += matched_len
    return beats


class CaptionRenderer:
    def __init__(self, w: int, h: int, y_ratio: float = 0.79):
        self.w = w
        self.h = h
        self.y_center = int(h * y_ratio)
        self._cache: Dict[Tuple[str, bool], Image.Image] = {}

    def _render_badge(self, text: str, is_red: bool) -> Image.Image:
        key = (text, is_red)
        if key in self._cache:
            return self._cache[key]

        max_w = int(self.w * 0.86)
        size = 90 if len(text) <= 13 else 78
        font = load_font(size, "impact")
        tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        while size > 46:
            bbox = tmp.textbbox((0, 0), text, font=font, stroke_width=8)
            tw = bbox[2] - bbox[0]
            if tw <= max_w:
                break
            size -= 4
            font = load_font(size, "impact")

        bbox = tmp.textbbox((0, 0), text, font=font, stroke_width=9)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        pad = 44
        cw = tw + pad * 2
        ch = th + pad * 2
        tx = pad - bbox[0]
        ty = pad - bbox[1]

        img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        if is_red:
            glow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.text((tx, ty), text, font=font, fill=(255, 32, 32, 255), stroke_width=14, stroke_fill=(210, 10, 15, 255))
            img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(14)))
            fill_col = (255, 42, 42, 255)
        else:
            fill_col = (255, 255, 255, 255)

        # Soft heavy drop shadow
        sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.text((tx + 5, ty + 8), text, font=font, fill=(0, 0, 0, 235), stroke_width=9, stroke_fill=(0, 0, 0, 235))
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(4)))

        # Crisp text
        d = ImageDraw.Draw(img)
        d.text((tx, ty), text, font=font, fill=fill_col, stroke_width=8, stroke_fill=(8, 8, 12, 255))

        self._cache[key] = img
        return img

    def overlay(
        self,
        frame_rgba: Image.Image,
        t: float,
        beats: List[CaptionBeat],
        fps: int,
        y_override: Optional[int] = None,
    ) -> None:
        active: Optional[CaptionBeat] = None
        for b in beats:
            if b.start <= t <= b.end:
                active = b
                break
        if active is None:
            return
        badge = self._render_badge(active.text, active.is_red)
        age_frames = (t - active.start) * fps
        # Snappy pop-in: 1.09 -> 1.00 over 3 frames
        scale = 1.0 + 0.09 * max(0.0, 1.0 - age_frames / 3.0)
        if abs(scale - 1.0) > 0.005:
            nw = max(1, int(round(badge.width * scale)))
            nh = max(1, int(round(badge.height * scale)))
            badge = badge.resize((nw, nh), Image.Resampling.BILINEAR)
        x = (self.w - badge.width) // 2
        yc = self.y_center if y_override is None else y_override
        y = yc - badge.height // 2
        frame_rgba.alpha_composite(badge, (x, y))


# ---------------------------------------------------------------------------
# Procedural Horror Audio Bed & Frame-Accurate SFX Engine
# ---------------------------------------------------------------------------

def _mix_into(buf: np.ndarray, mono_or_stereo: np.ndarray, start_sec: float, gain: float = 1.0, pan: float = 0.0) -> None:
    """Mix mono or stereo audio into stereo buffer (N, 2) at start_sec."""
    idx = int(round(start_sec * SR))
    if idx >= len(buf) or len(mono_or_stereo) == 0:
        return
    if idx < 0:
        mono_or_stereo = mono_or_stereo[-idx:]
        idx = 0
    n = min(len(buf) - idx, len(mono_or_stereo))
    if n <= 0:
        return
    if mono_or_stereo.ndim == 1:
        gl = gain * math.sqrt(0.5 * (1.0 - clamp(pan, -1.0, 1.0)))
        gr = gain * math.sqrt(0.5 * (1.0 + clamp(pan, -1.0, 1.0)))
        buf[idx : idx + n, 0] += mono_or_stereo[:n] * gl
        buf[idx : idx + n, 1] += mono_or_stereo[:n] * gr
    else:
        buf[idx : idx + n, :] += mono_or_stereo[:n, :] * gain


def _bandpass(x: np.ndarray, lo: float, hi: float, order: int = 3) -> np.ndarray:
    sos = signal.butter(order, [max(10.0, lo), min(SR * 0.48, hi)], btype="bandpass", fs=SR, output="sos")
    return signal.sosfilt(sos, x).astype(np.float32)


def _lowpass(x: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    sos = signal.butter(order, min(SR * 0.48, cutoff), btype="lowpass", fs=SR, output="sos")
    return signal.sosfilt(sos, x).astype(np.float32)


def _highpass(x: np.ndarray, cutoff: float, order: int = 2) -> np.ndarray:
    sos = signal.butter(order, max(15.0, cutoff), btype="highpass", fs=SR, output="sos")
    return signal.sosfilt(sos, x).astype(np.float32)


def _synth_dial_click(heavy: bool = False) -> np.ndarray:
    """Crisp mechanical combination safe dial click or heavy tumbler CLACK."""
    dur = 0.14 if heavy else 0.055
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(29 if heavy else 17)
    noise = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 1100, 4800)
    if heavy:
        env = np.exp(-t * 36.0)
        metal = (
            np.sin(2 * np.pi * 420 * t) * 0.55
            + np.sin(2 * np.pi * 1180 * t) * 0.45
            + np.sin(2 * np.pi * 2460 * t) * 0.25
        ) * np.exp(-t * 32.0)
        thump = np.sin(2 * np.pi * 115 * t) * np.exp(-t * 42.0) * 0.65
        return np.tanh((metal + thump + noise * env * 0.55) * 1.2).astype(np.float32)
    env = np.exp(-t * 82.0)
    tick = (
        np.sin(2 * np.pi * 1620 * t) * 0.48
        + np.sin(2 * np.pi * 3150 * t) * 0.30
        + noise * 0.45
    ) * env
    return tick.astype(np.float32)


def _synth_bolt_snap() -> np.ndarray:
    """Heavy horizontal iron bolt retracting + latch snap + tactical UNLOCKED double-beep."""
    dur = 0.55
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(73)
    # 0.00..0.16s steel bolt scrape retract
    scrape = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 1600, 5200) * np.clip(t / 0.02, 0, 1) * np.where(t < 0.17, 1.0, 0.0) * 0.38
    # 0.14s heavy steel latch snap
    tc = np.maximum(0.0, t - 0.14)
    cm = (t >= 0.14).astype(np.float32)
    snap = (
        np.sin(2 * np.pi * 310 * tc) * 0.60
        + np.sin(2 * np.pi * 1240 * tc) * 0.48
        + _highpass(rng.standard_normal(len(t)).astype(np.float32), 1400) * 0.42
    ) * np.exp(-tc * 34.0) * cm
    # Crisp tactical double-beep at 0.20s and 0.34s for UNLOCKED flash
    beep = np.zeros_like(t)
    for bt in (0.20, 0.34):
        tb = np.maximum(0.0, t - bt)
        bm = ((t >= bt) & (t < bt + 0.095)).astype(np.float32)
        beep += np.sin(2 * np.pi * 940.0 * tb) * np.exp(-tb * 14.0) * bm * 0.28
    return np.tanh((scrape + snap + beep) * 1.15).astype(np.float32)


def _synth_iron_gates_open(dur: float = 1.65) -> np.ndarray:
    """Heavy sliding iron prison gates scraping open + iron clang + low ominous security alarm klaxon."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(88)
    # 1. Heavy metallic iron impact clang at t=0.0s
    clang_env = np.exp(-t * 10.5)
    clang = (
        np.sin(2 * np.pi * (88.0 + 70.0 * np.exp(-t * 25.0)) * t) * 0.85
        + np.sin(2 * np.pi * 245.0 * t) * 0.42
        + np.sin(2 * np.pi * 612.0 * t) * 0.28
        + np.sin(2 * np.pi * 1340.0 * t) * 0.16
    ) * clang_env
    # 2. Heavy steel-on-steel rail grinding scrape (0.04s..1.35s)
    raw_n = rng.standard_normal(len(t)).astype(np.float32)
    scrape_env = np.clip((t - 0.03) / 0.12, 0, 1) * np.clip((1.38 - t) / 0.30, 0, 1)
    scrape = (
        _bandpass(raw_n, 420.0, 2200.0) * 0.42
        + _bandpass(raw_n, 2200.0, 4800.0) * 0.22
    ) * scrape_env * (0.72 + 0.28 * np.sin(2 * np.pi * 18.0 * t))
    # 3. Low ominous containment breach klaxon (two deep industrial pulses at 0.12s and 0.84s)
    klaxon = np.zeros_like(t)
    for ks in (0.12, 0.84):
        tk = np.maximum(0.0, t - ks)
        km = ((t >= ks) & (t < ks + 0.56)).astype(np.float32)
        env_k = np.clip(tk / 0.06, 0, 1) * np.clip((0.56 - tk) / 0.14, 0, 1) * km
        fk = 168.0 - 38.0 * np.clip(tk / 0.56, 0, 1)
        pk = 2 * np.pi * np.cumsum(fk) / SR
        horn = np.tanh((np.sin(pk) + 0.55 * np.sin(2 * pk) + 0.30 * np.sin(3 * pk)) * 1.6)
        klaxon += _lowpass(horn, 520.0) * env_k * 0.32
    # 4. Secondary steel rail stop thud near 1.25s as gates slam into end stops
    ts = np.maximum(0.0, t - 1.25)
    sm = (t >= 1.25).astype(np.float32)
    stop_thud = (np.sin(2 * np.pi * 72.0 * ts) * 0.65 + np.sin(2 * np.pi * 320.0 * ts) * 0.25) * np.exp(-ts * 16.0) * sm
    return np.tanh((clang * 0.90 + scrape * 0.68 + klaxon + stop_thud * 0.60) * 1.1).astype(np.float32)


def _synth_stamp_thud() -> np.ndarray:
    """Heavy tactical BREACH CONFIRMED stamp impact thud."""
    dur = 0.28
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(119)
    sub = np.sin(2 * np.pi * (62.0 + 95.0 * np.exp(-t * 36.0)) * t) * np.exp(-t * 16.0)
    slap = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 260, 1900) * np.exp(-t * 44.0) * 0.72
    return np.tanh((sub * 1.15 + slap) * 1.15).astype(np.float32)


def _synth_sub_drop(dur: float = 1.8) -> np.ndarray:
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    # Frequency sweeps from 95Hz down to 32Hz
    freq = 32.0 + 63.0 * np.exp(-t * 4.5)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    sub = np.sin(phase) * np.exp(-t * 1.9)
    punch = np.sin(2 * np.pi * 140 * t) * np.exp(-t * 28.0) * 0.55
    rng = np.random.default_rng(42)
    shimmer = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 700, 3200) * np.exp(-t * 3.8) * 0.22
    return np.tanh((sub * 1.15 + punch + shimmer) * 1.2).astype(np.float32)


def _synth_human_whistle(echo: bool = False) -> np.ndarray:
    dur = 1.45 if not echo else 2.25
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(77 if not echo else 99)
    # Two-note eerie descending minor third winter whistle
    note_len = 1.15
    f_base = np.where(t < 0.55, 1180.0 + 35.0 * np.sin(2 * np.pi * 5.2 * t), 985.0 - 25.0 * (t - 0.55))
    if echo:
        # Slightly uncanny flat/bent eerie mimicry
        f_base = np.where(t < 0.60, 1145.0 - 22.0 * t, 930.0 - 45.0 * (t - 0.60)) + 16.0 * np.sin(2 * np.pi * 4.2 * t)
    phase = 2 * np.pi * np.cumsum(f_base) / SR
    env = np.clip(t / 0.12, 0, 1) * np.clip((note_len - t) / 0.28, 0, 1)
    env = np.where(t <= note_len, env, 0.0)
    air = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 900, 2600) * 0.12 * env
    sig = (np.sin(phase) * 0.72 + np.sin(2 * phase) * 0.08 + air) * env
    if echo:
        sig = _bandpass(sig, 550, 2200)
        # Multi-tap hollow forest reverb
        out = sig.copy() * 0.70
        for delay_s, decay in [(0.19, 0.52), (0.39, 0.36), (0.64, 0.24), (0.92, 0.14)]:
            d = int(delay_s * SR)
            if d < len(out):
                out[d:] += sig[:-d] * decay
        return out.astype(np.float32)
    return sig.astype(np.float32)


def _synth_monster_growl(dur: float = 3.2) -> np.ndarray:
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(133)
    env = np.maximum(0.0, np.sin(np.pi * np.clip(t / dur, 0, 1))) ** 1.1
    # Raspy icy breath + low guttural sub-growl
    f0 = 58.0 + 12.0 * np.sin(2 * np.pi * 1.4 * t) - 14.0 * (t / dur)
    ph = 2 * np.pi * np.cumsum(f0) / SR
    growl = np.tanh((np.sin(ph) + 0.6 * np.sin(2 * ph) + 0.4 * np.sin(3 * ph)) * 1.8)
    growl = _lowpass(growl, 290.0)
    hiss = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 1600, 5400) * 0.28
    # Raspy amplitude modulation
    rasp = 0.65 + 0.35 * np.sin(2 * np.pi * 24.0 * t)
    return ((growl * 0.72 + hiss * rasp) * env).astype(np.float32)


def _synth_door_slam() -> np.ndarray:
    dur = 0.55
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(202)
    thud = np.sin(2 * np.pi * (55.0 + 65.0 * np.exp(-t * 32.0)) * t) * np.exp(-t * 11.5)
    wood_crack = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 180, 1400) * np.exp(-t * 24.0) * 0.85
    rattle = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 600, 2600) * np.exp(-np.maximum(0.0, t - 0.04) * 18.0) * (t > 0.04) * 0.30
    return np.tanh((thud * 1.2 + wood_crack + rattle) * 1.1).astype(np.float32)


def _synth_deadbolt_clack() -> np.ndarray:
    dur = 0.38
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(303)
    # Metallic scrape slide (0..0.14s) + sharp steel latch clack at 0.14s
    scrape = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 1800, 5200) * np.clip(t / 0.03, 0, 1) * np.where(t < 0.15, 1.0, 0.0) * 0.35
    tc = np.maximum(0.0, t - 0.14)
    clack_mask = (t >= 0.14).astype(np.float32)
    clack = (
        np.sin(2 * np.pi * 920 * tc) * 0.5
        + np.sin(2 * np.pi * 2150 * tc) * 0.45
        + _highpass(rng.standard_normal(len(t)).astype(np.float32), 1200) * 0.45
    ) * np.exp(-tc * 38.0) * clack_mask
    return (scrape + clack).astype(np.float32)


def _synth_door_knock() -> np.ndarray:
    dur = 0.22
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(404)
    # Hollow wooden/glass door knock
    body = (
        np.sin(2 * np.pi * 165 * t) * 0.65
        + np.sin(2 * np.pi * 310 * t) * 0.38
        + np.sin(2 * np.pi * 540 * t) * 0.18
    ) * np.exp(-t * 26.0)
    tap = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 450, 2200) * np.exp(-t * 65.0) * 0.65
    return np.tanh((body + tap) * 1.15).astype(np.float32)


def _synth_heartbeat(strength: float = 1.0) -> np.ndarray:
    dur = 0.55
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    # Lub at 0.0s, dub at 0.19s
    lub = np.sin(2 * np.pi * (48.0 + 24.0 * np.exp(-t * 25.0)) * t) * np.exp(-t * 16.0)
    t2 = np.maximum(0.0, t - 0.19)
    dub = np.sin(2 * np.pi * (42.0 + 18.0 * np.exp(-t2 * 28.0)) * t2) * np.exp(-t2 * 20.0) * (t >= 0.19) * 0.78
    return (_lowpass(lub + dub, 130.0) * strength).astype(np.float32)


def _synth_final_stinger_and_crack(dur: float = 2.6) -> np.ndarray:
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(999)
    # Dissonant horror brass/tritone cluster + crushing sub-bass + sharp glass crack snap
    sub = np.sin(2 * np.pi * (38.0 + 55.0 * np.exp(-t * 4.2)) * t) * np.exp(-t * 0.9) * 0.95
    # Dissonant minor-second / tritone horror screech
    brass = (
        np.tanh(2.4 * np.sin(2 * np.pi * 110.0 * t)) * 0.25
        + np.tanh(2.4 * np.sin(2 * np.pi * 116.5 * t)) * 0.25
        + np.tanh(2.2 * np.sin(2 * np.pi * 311.1 * t)) * 0.18
        + np.sin(2 * np.pi * (920.0 + 180.0 * t) * t) * 0.12
    ) * np.exp(-t * 0.85) * (1.0 - np.exp(-t * 45.0))
    # Sharp glass crack bursts at 0.08s and 0.32s
    crack = np.zeros_like(t)
    for ct in (0.08, 0.26, 0.45):
        tc = np.maximum(0.0, t - ct)
        m = (t >= ct).astype(np.float32)
        burst = _highpass(rng.standard_normal(len(t)).astype(np.float32), 2600) * np.exp(-tc * 65.0) * m
        ping = np.sin(2 * np.pi * 4200 * tc) * np.exp(-tc * 55.0) * m * 0.35
        crack += (burst * 0.95 + ping) * (1.0 if ct == 0.08 else 0.55)
    sig = np.tanh((sub + brass * 0.72 + crack * 0.85) * 1.15)
    # Crisp fade out in final 0.06s
    fade = np.clip((dur - t) / 0.06, 0, 1)
    return (sig * fade).astype(np.float32)


def _synth_fast_gate_rattle(dur: float = 0.55) -> np.ndarray:
    """Violent metallic rattling/shaking iron cage bars right from t=0.00s."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(512)
    raw = rng.standard_normal(len(t)).astype(np.float32)
    out = np.zeros_like(t)
    for rt in (0.04, 0.16, 0.28, 0.40, 0.48):
        tr = np.maximum(0.0, t - rt)
        m = (t >= rt).astype(np.float32)
        env = np.exp(-tr * 30.0) * m
        clang = (
            np.sin(2 * np.pi * 290.0 * tr) * 0.55
            + np.sin(2 * np.pi * 740.0 * tr) * 0.40
            + np.sin(2 * np.pi * 1680.0 * tr) * 0.25
            + _bandpass(raw, 800, 4200) * 0.45
        ) * env
        out += clang * (0.65 + 0.35 * (rt / dur))
    return np.tanh(out * 1.15).astype(np.float32)


def _synth_fast_gate_breach(dur: float = 1.05) -> np.ndarray:
    """Explosive fast iron gate slam outward + metallic rail scrape + urgent containment alarm."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(613)
    raw = rng.standard_normal(len(t)).astype(np.float32)
    # Violent steel slam clang at 0.0s
    clang = (
        np.sin(2 * np.pi * (84.0 + 95.0 * np.exp(-t * 28.0)) * t) * 0.95
        + np.sin(2 * np.pi * 268.0 * t) * 0.50
        + np.sin(2 * np.pi * 685.0 * t) * 0.32
        + np.sin(2 * np.pi * 1520.0 * t) * 0.20
    ) * np.exp(-t * 9.5)
    # Rapid steel-on-steel rail slide scrape (0.02..0.72s)
    scrape_env = np.clip((t - 0.01) / 0.05, 0, 1) * np.clip((0.76 - t) / 0.18, 0, 1)
    scrape = (_bandpass(raw, 520, 2600) * 0.48 + _bandpass(raw, 2600, 5600) * 0.25) * scrape_env
    # Urgent industrial breach klaxon burst (0.06..0.68s)
    tk = np.maximum(0.0, t - 0.06)
    km = ((t >= 0.06) & (t < 0.68)).astype(np.float32)
    fk = 185.0 - 48.0 * np.clip(tk / 0.62, 0, 1)
    pk = 2 * np.pi * np.cumsum(fk) / SR
    klaxon = _lowpass(np.tanh((np.sin(pk) + 0.55 * np.sin(2 * pk) + 0.30 * np.sin(3 * pk)) * 1.65), 560.0) * np.clip(tk / 0.04, 0, 1) * np.clip((0.68 - t) / 0.12, 0, 1) * km * 0.38
    # Heavy steel rail end-stop thud at 0.72s
    ts = np.maximum(0.0, t - 0.72)
    sm = (t >= 0.72).astype(np.float32)
    stop_thud = (np.sin(2 * np.pi * 64.0 * ts) * 0.80 + np.sin(2 * np.pi * 340.0 * ts) * 0.28) * np.exp(-ts * 14.0) * sm
    return np.tanh((clang * 0.92 + scrape * 0.70 + klaxon + stop_thud * 0.75) * 1.15).astype(np.float32)


def _synth_fence_scratch(dur: float = 1.4) -> np.ndarray:
    """Dry eerie claw-on-wooden-fence scraping bursts."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(714)
    raw = rng.standard_normal(len(t)).astype(np.float32)
    wood_rasp = _bandpass(raw, 480, 2400) * 0.65 + _bandpass(raw, 2400, 5200) * 0.35
    env = np.zeros_like(t)
    for st, d_len in ((0.08, 0.38), (0.62, 0.45), (1.12, 0.22)):
        m = ((t >= st) & (t < st + d_len)).astype(np.float32)
        u = np.clip((t - st) / d_len, 0, 1)
        env += np.sin(np.pi * u) * (0.65 + 0.35 * np.sin(2 * np.pi * 22.0 * t)) * m
    return (wood_rasp * env * 0.85).astype(np.float32)


def _synth_dog_whimper(dur: float = 1.85) -> np.ndarray:
    """Distressed low canine whimper/whine (two soft nasal descending sighs)."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(815)
    out = np.zeros_like(t)
    for st, d_len, f_hi, f_lo in ((0.06, 0.68, 690.0, 445.0), (0.94, 0.78, 620.0, 375.0)):
        u = np.clip((t - st) / d_len, 0.0, 1.0)
        m = ((t >= st) & (t < st + d_len)).astype(np.float32)
        freq = f_hi + (f_lo - f_hi) * (u ** 0.85) + 18.0 * np.sin(2 * np.pi * 6.8 * t)
        ph = 2 * np.pi * np.cumsum(freq) / SR
        env = (np.maximum(0.0, np.sin(np.pi * u)) ** 1.3) * m
        tone = (
            np.sin(ph) * 0.68
            + np.sin(2 * ph) * 0.22
            + np.sin(3 * ph) * 0.08
        )
        breath = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 550, 1800) * 0.08
        out += _bandpass((tone + breath) * env, 280, 2100)
    return (out * 0.80).astype(np.float32)


def _synth_horror_sting(dur: float = 1.8) -> np.ndarray:
    """Chilling sudden reveal bass drop + eerie dissonant metallic shriek sting."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(916)
    sub_f = 34.0 + 72.0 * np.exp(-t * 5.2)
    sub = np.sin(2 * np.pi * np.cumsum(sub_f) / SR) * np.exp(-t * 1.65)
    # Eerie minor-second screech cluster
    screech = (
        np.sin(2 * np.pi * 587.3 * t) * 0.22
        + np.sin(2 * np.pi * 622.3 * t) * 0.22
        + np.sin(2 * np.pi * (1244.0 - 110.0 * t) * t) * 0.14
    ) * np.exp(-t * 1.45) * np.clip(t / 0.025, 0, 1)
    whoosh = _bandpass(rng.standard_normal(len(t)).astype(np.float32), 900, 3800) * np.exp(-t * 3.8) * 0.28
    return np.tanh((sub * 1.05 + screech * 0.72 + whoosh) * 1.15).astype(np.float32)


def _synth_glass_scratch(dur: float = 1.55) -> np.ndarray:
    """Gentle eerie claw scratching softly against a glass front door pane."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(1017)
    raw = rng.standard_normal(len(t)).astype(np.float32)
    glass_hi = _bandpass(raw, 2200, 6800) * 0.65 + np.sin(2 * np.pi * 3450 * t) * 0.08
    tap_lo = _bandpass(raw, 420, 1200) * 0.35
    env = np.zeros_like(t)
    for st, d_len in ((0.06, 0.24), (0.42, 0.28), (0.98, 0.34)):
        u = np.clip((t - st) / d_len, 0, 1)
        m = ((t >= st) & (t < st + d_len)).astype(np.float32)
        env += (np.maximum(0.0, np.sin(np.pi * u)) ** 1.1) * (0.7 + 0.3 * np.sin(2 * np.pi * 34 * t)) * m
    return ((glass_hi + tap_lo) * env * 0.78).astype(np.float32)


def _synth_dissonant_violin_riser(dur: float = 4.4) -> np.ndarray:
    """Rising uncanny bowed-string dissonant horror tension drone."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    u = t / max(0.01, dur)
    env = np.clip(u / 0.22, 0, 1) * (0.35 + 0.65 * (u ** 1.5)) * np.clip((dur - t) / 0.14, 0, 1)
    # Three slowly detuning bowed string harmonics creating sickening microtonal tension
    f1 = 220.0 + 38.0 * (u ** 1.4) + 2.5 * np.sin(2 * np.pi * 5.3 * t)
    f2 = 233.0 + 52.0 * (u ** 1.6) + 3.0 * np.sin(2 * np.pi * 4.7 * t)
    f3 = 466.0 + 145.0 * (u ** 1.8)
    p1 = 2 * np.pi * np.cumsum(f1) / SR
    p2 = 2 * np.pi * np.cumsum(f2) / SR
    p3 = 2 * np.pi * np.cumsum(f3) / SR
    bow = (
        np.tanh(2.2 * np.sin(p1)) * 0.34
        + np.tanh(2.2 * np.sin(p2)) * 0.34
        + np.tanh(1.8 * np.sin(p3)) * 0.22
    )
    return (_bandpass(bow, 180, 2600) * env * 0.65).astype(np.float32)


def _synth_wet_bone_crack(dur: float = 2.0) -> np.ndarray:
    """Visceral snapping wet bone-crack & joint-popping transformation SFX."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(1118)
    raw = rng.standard_normal(len(t)).astype(np.float32)
    out = np.zeros_like(t)
    # Series of sickening dry-snap + wet squelch pops
    for ct, amp, f_snap in ((0.06, 1.0, 1850.0), (0.28, 0.72, 2350.0), (0.64, 0.92, 1620.0), (1.08, 0.85, 2100.0), (1.46, 0.65, 1950.0)):
        tc = np.maximum(0.0, t - ct)
        m = (t >= ct).astype(np.float32)
        # Sharp woody bone snap transient
        snap = (_bandpass(raw, 950, 4600) * 0.85 + np.sin(2 * np.pi * f_snap * tc) * 0.30) * np.exp(-tc * 68.0) * m
        # Low visceral cartilage crunch + wet squelch
        crunch = _bandpass(raw, 180, 920) * np.exp(-tc * 22.0) * (0.65 + 0.35 * np.sin(2 * np.pi * 45 * tc)) * m
        thump = np.sin(2 * np.pi * (95.0 + 40.0 * np.exp(-tc * 40.0)) * tc) * np.exp(-tc * 28.0) * m * 0.55
        out += (snap + crunch * 0.70 + thump) * amp
    return np.tanh(out * 1.25).astype(np.float32)


def _synth_brass_doorknob_rattle(dur: float = 2.1) -> np.ndarray:
    """Metallic brass doorknob gripping, rattling, and slowly twisting/clicking open."""
    t = np.linspace(0, dur, int(dur * SR), endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(1219)
    raw = rng.standard_normal(len(t)).astype(np.float32)
    out = np.zeros_like(t)
    # Quick brass knob jiggle taps + slow spring-latch twist click at end
    events = [
        (0.10, 0.65, 1480.0, 38.0),
        (0.28, 0.80, 1620.0, 34.0),
        (0.50, 0.90, 1410.0, 30.0),
        (0.72, 0.70, 1720.0, 36.0),
        (1.18, 0.95, 1260.0, 22.0),  # ominous slow turn click
        (1.42, 1.00, 2180.0, 42.0),  # latch bolt snap!
    ]
    for et, amp, f0, dec in events:
        te = np.maximum(0.0, t - et)
        m = (t >= et).astype(np.float32)
        brass = (
            np.sin(2 * np.pi * f0 * te) * 0.45
            + np.sin(2 * np.pi * (f0 * 1.62) * te) * 0.32
            + np.sin(2 * np.pi * (f0 * 2.45) * te) * 0.18
            + np.sin(2 * np.pi * 240.0 * te) * 0.35
            + _bandpass(raw, 1200, 5200) * 0.42
        ) * np.exp(-te * dec) * m
        out += brass * amp
    # Subtle metallic spring creak during slow turn (1.00..1.42s)
    creak_m = ((t >= 1.00) & (t < 1.44)).astype(np.float32)
    creak = _bandpass(raw, 900, 3200) * (0.5 + 0.5 * np.sin(2 * np.pi * 28.0 * t)) * creak_m * 0.25
    return np.tanh((out + creak) * 1.15).astype(np.float32)


def _synth_desert_crickets(n_samples: int, cutoff_sec: Optional[float] = None) -> np.ndarray:
    """Subtle realistic Arizona night crickets that cut to dead silence at cutoff_sec."""
    t = np.linspace(0, n_samples / SR, n_samples, endpoint=False, dtype=np.float32)
    # Classic rhythmic cricket chirp carrier (~4.25 kHz) pulsing in 3-pulse bursts every ~0.85s
    cycle = np.mod(t, 0.88)
    burst = ((cycle < 0.09) | ((cycle >= 0.14) & (cycle < 0.23)) | ((cycle >= 0.28) & (cycle < 0.37))).astype(np.float32)
    tremolo = 0.5 + 0.5 * np.sin(2 * np.pi * 46.0 * t)
    chirp = (np.sin(2 * np.pi * 4240.0 * t) * 0.65 + np.sin(2 * np.pi * 4310.0 * t) * 0.35) * burst * tremolo
    env = np.ones(n_samples, dtype=np.float32)
    # Fade in smoothly after intro (4.2s) and CUT ABRUPTLY on cutoff_sec ("The crickets stop.")
    s_on = min(n_samples, int(4.1 * SR))
    s_fade = min(n_samples, int(4.6 * SR))
    env[:s_on] = 0.0
    if s_fade > s_on:
        env[s_on:s_fade] = np.linspace(0.0, 1.0, s_fade - s_on)
    if cutoff_sec is not None:
        c_idx = min(n_samples, max(0, int(cutoff_sec * SR)))
        fade_out = min(int(0.03 * SR), c_idx)
        if fade_out > 0:
            env[c_idx - fade_out : c_idx] *= np.linspace(1.0, 0.0, fade_out)
        env[c_idx:] = 0.0
    return (chirp * env).astype(np.float32)


def build_mixed_audio_wav(
    segments: List[SegmentAudio],
    manifest: Dict[str, Any],
    total_dur: float,
    out_wav_path: str,
) -> None:
    """Mix TTS narration + continuous dark drone/wind bed + timed horror SFX into 48kHz stereo WAV."""
    n_samples = int(round(total_dur * SR))
    mix = np.zeros((n_samples, 2), dtype=np.float32)
    final_black = float(manifest.get("final_black_sec", 0.40))
    cutoff_idx = max(0, int(round((total_dur - final_black) * SR)))
    ambient_mode = str(manifest.get("ambient_mode", "winter_woods")).lower()

    # 1. Continuous dark horror ambient drone + cold winter / dry desert night wind
    t = np.linspace(0, total_dur, n_samples, endpoint=False, dtype=np.float32)
    lfo = 0.72 + 0.28 * np.sin(2 * np.pi * 0.11 * t)
    f_root = 41.0 if ambient_mode == "desert_night" else 43.0
    drone_l = (
        np.sin(2 * np.pi * f_root * t) * 0.55
        + np.sin(2 * np.pi * (f_root * 1.5) * t) * 0.30
        + np.sin(2 * np.pi * (f_root * 2.25) * t + 0.4) * 0.15
    ) * lfo
    drone_r = (
        np.sin(2 * np.pi * (f_root + 0.35) * t + 0.8) * 0.55
        + np.sin(2 * np.pi * (f_root * 1.5 - 0.3) * t) * 0.30
        + np.sin(2 * np.pi * (f_root * 2.25 - 0.4) * t) * 0.15
    ) * lfo

    rng = np.random.default_rng(17)
    wind_raw = rng.standard_normal(n_samples).astype(np.float32)
    if ambient_mode == "desert_night":
        wind_l = _bandpass(wind_raw, 280.0, 1380.0) * (0.50 + 0.50 * np.sin(2 * np.pi * 0.16 * t))
        wind_r = _bandpass(np.roll(wind_raw, 1100), 310.0, 1460.0) * (0.50 + 0.50 * np.cos(2 * np.pi * 0.14 * t))
    else:
        wind_l = _bandpass(wind_raw, 190.0, 950.0) * (0.55 + 0.45 * np.sin(2 * np.pi * 0.19 * t))
        wind_r = _bandpass(np.roll(wind_raw, 900), 210.0, 1020.0) * (0.55 + 0.45 * np.cos(2 * np.pi * 0.17 * t))

    # Build wind envelope: wind dips during dead-silence moments
    wind_env = np.ones(n_samples, dtype=np.float32)
    seg_by_type = {sc["type"]: seg for sc, seg in zip(manifest["scenes"], segments)}
    seg_by_id = {sc["id"]: seg for sc, seg in zip(manifest["scenes"], segments)}
    if "woods_eyes" in seg_by_type:
        s4 = seg_by_type["woods_eyes"]
        d0 = int((s4.scene_start + 0.4) * SR)
        d1 = int((s4.scene_start + 1.2) * SR)
        d2 = int((s4.scene_start + s4.scene_dur - 0.5) * SR)
        d3 = int((s4.scene_start + s4.scene_dur + 0.5) * SR)
        if d1 > d0 and d2 > d1:
            wind_env[d0:d1] = np.linspace(1.0, 0.05, d1 - d0)
            wind_env[d1:d2] = 0.05
            if d3 > d2 and d3 < n_samples:
                wind_env[d2:d3] = np.linspace(0.05, 0.55, d3 - d2)
                wind_env[d3:] = 0.55

    # Honor manifest-declared wind silence zones (e.g. Ep02 "Ten seconds of dead silence.")
    for sc, seg in zip(manifest["scenes"], segments):
        if sc.get("silence_wind"):
            d0 = max(0, int((seg.scene_start + 0.10) * SR))
            d1 = min(n_samples, int((seg.scene_start + 0.45) * SR))
            d2 = min(n_samples, int((seg.scene_start + seg.scene_dur - 0.25) * SR))
            d3 = min(n_samples, int((seg.scene_start + seg.scene_dur + 0.35) * SR))
            if d1 > d0:
                wind_env[d0:d1] = np.linspace(1.0, 0.08, d1 - d0)
            if d2 > d1:
                wind_env[d1:d2] = 0.08
            if d3 > d2:
                wind_env[d2:d3] = np.linspace(0.08, 0.65, d3 - d2)

    # Silence everything cleanly during the final black cut
    bed_fade = np.ones(n_samples, dtype=np.float32)
    if cutoff_idx < n_samples:
        fade_len = min(int(0.04 * SR), cutoff_idx)
        bed_fade[cutoff_idx - fade_len : cutoff_idx] = np.linspace(1.0, 0.0, fade_len)
        bed_fade[cutoff_idx:] = 0.0

    mix[:, 0] += (drone_l * 0.068 + wind_l * 0.072 * wind_env) * bed_fade
    mix[:, 1] += (drone_r * 0.068 + wind_r * 0.072 * wind_env) * bed_fade

    # Subtle Arizona desert crickets that cut abruptly on cricket_cutoff_scene ("The crickets stop.")
    if ambient_mode == "desert_night":
        cutoff_scene_id = manifest.get("crickets_cutoff_scene")
        c_sec = None
        if cutoff_scene_id and cutoff_scene_id in seg_by_id:
            c_sec = seg_by_id[cutoff_scene_id].scene_start + 0.45
        crickets = _synth_desert_crickets(n_samples, cutoff_sec=c_sec) * bed_fade
        mix[:, 0] += crickets * 0.022
        mix[:, 1] += np.roll(crickets, 240) * 0.020

    # 2. Scene-timed horror SFX
    # 2a. Signature Iron-Cage CCTV Breach Intro SFX (0.0-7.2s) [Ep01 backward compat]
    if "iron_cage_cctv_breach" in seg_by_type:
        s0 = seg_by_type["iron_cage_cctv_breach"]
        t0_s = s0.scene_start
        intro_cfg = manifest.get("intro", {})
        phase_a_end = float(intro_cfg.get("phase_a_end", 2.8))
        phase_b_end = float(intro_cfg.get("phase_b_end", 4.4))
        for ck_t in (0.18, 0.36, 0.56, 0.98, 1.18, 1.38, 1.82, 2.00):
            _mix_into(mix, _synth_dial_click(heavy=False), t0_s + ck_t, gain=0.30)
        _mix_into(mix, _synth_dial_click(heavy=True), t0_s + 2.18, gain=0.44)
        _mix_into(mix, _synth_bolt_snap(), t0_s + 2.34, gain=0.44)
        _mix_into(mix, _synth_iron_gates_open(1.65), t0_s + phase_a_end, gain=0.46)
        _mix_into(mix, _synth_stamp_thud(), t0_s + phase_a_end + 0.16, gain=0.48)
        _mix_into(mix, _synth_sub_drop(2.0), t0_s + phase_b_end, gain=0.52)

    # 2b. High-Retention 1.5s Fast Cage Breach Intro SFX (Ep02+)
    if "fast_cage_breach" in seg_by_type:
        s0 = seg_by_type["fast_cage_breach"]
        t0_s = s0.scene_start
        intro_cfg = manifest.get("intro", {})
        slam_start = float(intro_cfg.get("slam_start", 0.55))
        title_start = float(intro_cfg.get("phase_breach_end", 1.50))
        # Rattling iron gates immediately from 0.00s
        _mix_into(mix, _synth_fast_gate_rattle(slam_start + 0.05), t0_s, gain=0.34)
        # Violent gate slam open + alarm at 0.55s
        _mix_into(mix, _synth_fast_gate_breach(0.95), t0_s + slam_start, gain=0.44)
        # Heavy CAGE #02 BREACHED stamp punch at 0.65s
        _mix_into(mix, _synth_stamp_thud(), t0_s + slam_start + 0.10, gain=0.48)
        # Crushing sub-bass drop into Title Card at 1.30s..1.50s
        _mix_into(mix, _synth_sub_drop(1.65), t0_s + max(1.25, title_start - 0.20), gain=0.52)

    # 2c. Manifest-driven per-scene SFX cues (used by dynamic_cut rapid-cut episodes like Ep02+)
    for sc, seg in zip(manifest["scenes"], segments):
        for cue in sc.get("sfx", []):
            ctype = str(cue.get("type", "")).lower()
            at_sec = seg.scene_start + float(cue.get("at", 0.0))
            gain = float(cue.get("gain", 0.42))
            pan = float(cue.get("pan", 0.0))
            dur_c = float(cue.get("dur", 1.5))
            if ctype == "fence_scratch":
                _mix_into(mix, _synth_fence_scratch(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "dog_whimper":
                _mix_into(mix, _synth_dog_whimper(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "horror_sting":
                _mix_into(mix, _synth_horror_sting(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "monster_growl":
                _mix_into(mix, _synth_monster_growl(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "door_slam":
                _mix_into(mix, _synth_door_slam(), at_sec, gain=gain, pan=pan)
            elif ctype == "deadbolt_clack":
                _mix_into(mix, _synth_deadbolt_clack(), at_sec, gain=gain, pan=pan)
            elif ctype == "glass_scratch":
                _mix_into(mix, _synth_glass_scratch(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "violin_riser":
                _mix_into(mix, _synth_dissonant_violin_riser(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "wet_bone_crack":
                _mix_into(mix, _synth_wet_bone_crack(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "doorknob_rattle":
                _mix_into(mix, _synth_brass_doorknob_rattle(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "sub_drop":
                _mix_into(mix, _synth_sub_drop(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "final_stinger":
                _mix_into(mix, _synth_final_stinger_and_crack(dur_c), at_sec, gain=gain, pan=pan)
            elif ctype == "heartbeat_run":
                hb_end = seg.scene_start + float(cue.get("end", seg.scene_dur - 0.15))
                hb_t = at_sec
                step0 = float(cue.get("interval", 0.85))
                accel = float(cue.get("accel", 0.05))
                idx_b = 0
                while hb_t < hb_end:
                    strength = clamp(gain + 0.05 * idx_b, gain, min(0.72, gain + 0.30))
                    _mix_into(mix, _synth_heartbeat(strength), hb_t, gain=1.0)
                    hb_t += max(0.46, step0 - accel * idx_b)
                    idx_b += 1

    if "title_card" in seg_by_type:
        s1 = seg_by_type["title_card"]
        _mix_into(mix, _synth_sub_drop(2.0), s1.scene_start, gain=0.52)

    if "breath_push" in seg_by_type:
        s3 = seg_by_type["breath_push"]
        # Trigger soft human whistle right near end of Scene 3
        _mix_into(mix, _synth_human_whistle(echo=False), s3.scene_start + s3.scene_dur - 1.35, gain=0.22, pan=0.12)

    if "woods_eyes" in seg_by_type:
        s4 = seg_by_type["woods_eyes"]
        # Hollow distant reverberated echo-whistle
        _mix_into(mix, _synth_human_whistle(echo=True), s4.scene_start + s4.scene_dur - 2.05, gain=0.26, pan=-0.18)

    if "monster_reveal" in seg_by_type:
        s5 = seg_by_type["monster_reveal"]
        _mix_into(mix, _synth_monster_growl(3.4), s5.scene_start + 0.5, gain=0.24)

    if "jaw_macro" in seg_by_type:
        s6 = seg_by_type["jaw_macro"]
        _mix_into(mix, _synth_monster_growl(3.6), s6.scene_start + 0.2, gain=0.34)
        _mix_into(mix, _synth_sub_drop(1.2), s6.scene_start + s6.scene_dur - 1.0, gain=0.32)

    if "door_slam_bolt" in seg_by_type:
        s7 = seg_by_type["door_slam_bolt"]
        _mix_into(mix, _synth_door_slam(), s7.scene_start + s7.scene_dur * 0.42, gain=0.58)
        _mix_into(mix, _synth_deadbolt_clack(), s7.scene_start + s7.scene_dur * 0.68, gain=0.50)

    if "frosted_window_knock" in seg_by_type:
        s8 = seg_by_type["frosted_window_knock"]
        # 3 urgent hollow knocks synced to visual impact shakes
        for frac in (0.14, 0.22, 0.30):
            _mix_into(mix, _synth_door_knock(), s8.scene_start + s8.scene_dur * frac, gain=0.55)
        # Escalating heartbeat from late Scene 8 through Scene 9
        hb_t = s8.scene_start + s8.scene_dur * 0.62
        s9_end = seg_by_type["couch_twist"].scene_start + seg_by_type["couch_twist"].scene_dur if "couch_twist" in seg_by_type else s8.scene_start + s8.scene_dur
        beat_idx = 0
        while hb_t < s9_end - 0.15:
            strength = clamp(0.28 + 0.045 * beat_idx, 0.28, 0.58)
            _mix_into(mix, _synth_heartbeat(strength), hb_t, gain=1.0)
            hb_t += max(0.58, 0.88 - 0.04 * beat_idx)
            beat_idx += 1

    if "window_stinger" in seg_by_type:
        s10 = seg_by_type["window_stinger"]
        stinger_dur = max(1.4, s10.scene_dur - 0.05)
        _mix_into(mix, _synth_final_stinger_and_crack(stinger_dur), s10.scene_start, gain=0.58)

    # Hard cut SFX cleanly on final black screen
    if cutoff_idx < n_samples:
        mix[cutoff_idx:, :] = 0.0

    # 3. Mix crisp broadcast-grade narration on top (center stereo)
    for seg in segments:
        v = seg.samples.copy()
        # Gentle high-pass to remove sub-rumble + mild presence polish
        v = _highpass(v, 75.0)
        peak = float(np.max(np.abs(v)) + 1e-6)
        v = v * (0.88 / peak)
        # Subtle soft compression for consistent punchy horror storytelling
        v = np.tanh(v * 1.25) * 0.82
        _mix_into(mix, v, seg.scene_start + seg.pre_pad, gain=1.05, pan=0.0)

    # Master soft limiter (-0.8 dBFS ceiling)
    peak_all = float(np.max(np.abs(mix)) + 1e-6)
    if peak_all > 0.92:
        mix = np.tanh(mix * (0.95 / peak_all) * 1.08) * 0.92

    # Safety guard against any non-finite float samples before PCM export
    mix = np.nan_to_num(mix, nan=0.0, posinf=0.92, neginf=-0.92)
    pcm = np.clip(mix * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(out_wav_path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


# ---------------------------------------------------------------------------
# Procedural Dark Comic-Horror Artwork & Visual Scene Compositors
# ---------------------------------------------------------------------------

def _generate_snow_particles(count: int, w: int, h: int, seed: int = 101) -> np.ndarray:
    rng = np.random.default_rng(seed)
    # columns: x0, y0, vx, vy, radius, alpha
    data = np.zeros((count, 6), dtype=np.float32)
    data[:, 0] = rng.uniform(0, w, count)
    data[:, 1] = rng.uniform(0, h, count)
    data[:, 2] = rng.uniform(-38, -8, count)
    data[:, 3] = rng.uniform(75, 220, count)
    data[:, 4] = rng.uniform(1.8, 5.4, count)
    data[:, 5] = rng.uniform(95, 215, count)
    return data


def _draw_snow(frame: Image.Image, particles: np.ndarray, t: float, speed_scale: float = 1.0, drift_offset: float = 0.0) -> None:
    w, h = frame.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    eff_t = t * speed_scale + drift_offset
    for p in particles:
        x = (p[0] + p[2] * eff_t + math.sin(eff_t * 1.4 + p[1] * 0.02) * 14.0) % w
        y = (p[1] + p[3] * eff_t) % h
        r = p[4]
        a = int(p[5])
        d.ellipse([x - r, y - r, x + r, y + r], fill=(226, 240, 255, a))
    frame.alpha_composite(overlay)


def _draw_embers(frame: Image.Image, t: float, cx: float, cy: float, count: int = 28) -> None:
    w, h = frame.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(55)
    base_x = rng.uniform(-160, 160, count)
    phase = rng.uniform(0, 4.0, count)
    speed = rng.uniform(95, 190, count)
    radii = rng.uniform(2.0, 4.8, count)
    for i in range(count):
        age = (t + phase[i]) % 3.2
        life = age / 3.2
        x = cx + base_x[i] * (0.4 + 0.9 * life) + math.sin(age * 3.5 + i) * 24.0
        y = cy - speed[i] * age
        if 0 <= y <= h:
            a = int(230 * (1.0 - life) * math.sin(min(1.0, life * 4.0) * math.pi / 2))
            r = radii[i] * (1.0 - 0.4 * life)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, int(185 - 90 * life), 45, max(0, a)))
    frame.alpha_composite(overlay)


def _make_frost_texture(w: int, h: int, seed: int = 33) -> np.ndarray:
    """Create crisp icy crystalline frost alpha pattern (0..1 float) heavier near edges."""
    rng = np.random.default_rng(seed)
    # Multi-scale smooth noise via PIL resize (very fast, natural crystalline texture)
    acc = np.zeros((h, w), dtype=np.float32)
    for gw, gh, weight in [(18, 32, 0.42), (48, 84, 0.30), (140, 240, 0.18), (360, 640, 0.10)]:
        n = rng.uniform(0, 255, (gh, gw)).astype(np.uint8)
        up = np.array(Image.fromarray(n, "L").resize((w, h), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        acc += up * weight
    return np.clip(acc, 0.0, 1.0)


def _build_cabin_door_panel(w: int, h: int) -> Image.Image:
    """Create 2D dark comic-inked heavy rustic oak cabin door artwork matching staged assets."""
    img = Image.new("RGBA", (w, h), (14, 18, 26, 255))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(707)

    # Vertical heavy oak planks
    n_planks = 6
    pw = w // n_planks
    for i in range(n_planks):
        x0 = i * pw
        x1 = (i + 1) * pw if i < n_planks - 1 else w
        shade = int(rng.integers(42, 62))
        col = (shade + 16, shade + 4, max(12, shade - 8), 255)
        d.rectangle([x0, 0, x1, h], fill=col)
        # Subtle comic wood grain streaks
        for _ in range(28):
            gx = int(rng.integers(x0 + 8, max(x0 + 9, x1 - 8)))
            gy0 = int(rng.integers(0, h - 180))
            gy1 = gy0 + int(rng.integers(120, 480))
            gcol = (shade - 10, shade - 16, max(6, shade - 22), 180)
            d.line([(gx, gy0), (gx + int(rng.integers(-5, 6)), gy1)], fill=gcol, width=int(rng.integers(2, 5)))
        # Knot rings
        for _ in range(2):
            kx = int(rng.integers(x0 + 30, max(x0 + 31, x1 - 30)))
            ky = int(rng.integers(150, h - 150))
            d.ellipse([kx - 18, ky - 34, kx + 18, ky + 34], outline=(24, 16, 12, 210), width=4)
        # Thick black comic ink plank seam
        d.line([(x0, 0), (x0, h)], fill=(10, 8, 8, 255), width=8)
        d.line([(x0 + 5, 0), (x0 + 5, h)], fill=(86, 68, 54, 110), width=3)

    # Heavy horizontal top & bottom timber cross-beams + diagonal Z-brace
    for by in (250, h - 420):
        d.rectangle([0, by, w, by + 130], fill=(48, 34, 24, 255), outline=(10, 8, 8, 255), width=9)
        # Iron bolt heads on cross-beam
        for i in range(n_planks):
            bx = i * pw + pw // 2
            for oy in (36, 94):
                d.ellipse([bx - 12, by + oy - 12, bx + 12, by + oy + 12], fill=(32, 36, 44, 255), outline=(8, 8, 10, 255), width=4)
                d.ellipse([bx - 5, by + oy - 6, bx + 1, by + oy], fill=(110, 125, 145, 180))

    # Heavy forged iron strap hinges on left side
    for hy in (315, h - 355):
        pts = [(0, hy - 34), (370, hy - 22), (420, hy), (370, hy + 22), (0, hy + 34)]
        d.polygon(pts, fill=(36, 42, 52, 255), outline=(8, 8, 10, 255))
        d.line(pts + [pts[0]], fill=(8, 8, 10, 255), width=7)
        for rx in (70, 185, 310):
            d.ellipse([rx - 12, hy - 12, rx + 12, hy + 12], fill=(64, 74, 88, 255), outline=(8, 8, 10, 255), width=4)

    # Iron handle on right side
    hx, hy = w - 165, h // 2 + 40
    d.rounded_rectangle([hx - 36, hy - 140, hx + 36, hy + 140], radius=16, fill=(38, 44, 54, 255), outline=(8, 8, 10, 255), width=7)
    d.rounded_rectangle([hx - 14, hy - 95, hx + 14, hy + 95], radius=10, fill=(64, 72, 86, 255), outline=(8, 8, 10, 255), width=6)

    return img


def _render_deadbolt_closeup(w: int, h: int, slide_t: float, impact_flash: float) -> Image.Image:
    """2D dark comic-inked close-up of heavy forged iron deadbolt sliding into steel bracket."""
    img = Image.new("RGBA", (w, h), (18, 14, 12, 255))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(808)

    # Door edge crack at x = 760 (door on left 0..750, frame jamb on right 772..1080)
    crack_x = 760
    # Left door wood planks
    for px0, px1, sh in [(0, 255, 58), (255, 505, 52), (505, crack_x - 10, 62)]:
        d.rectangle([px0, 0, px1, h], fill=(sh + 14, sh + 2, sh - 10, 255))
        for _ in range(20):
            gx = int(rng.integers(px0 + 10, max(px0 + 11, px1 - 10)))
            gy0 = int(rng.integers(0, h - 220))
            d.line([(gx, gy0), (gx + int(rng.integers(-6, 7)), gy0 + int(rng.integers(150, 450)))], fill=(32, 22, 16, 175), width=4)
        d.line([(px1, 0), (px1, h)], fill=(10, 8, 8, 255), width=8)

    # Cold icy blue moonlight leaking through the vertical door crack!
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rectangle([crack_x - 12, 0, crack_x + 12, h], fill=(120, 205, 255, 235))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(24)))
    d = ImageDraw.Draw(img)
    d.rectangle([crack_x - 7, 0, crack_x + 7, h], fill=(185, 235, 255, 255))

    # Right timber door frame
    d.rectangle([crack_x + 12, 0, w, h], fill=(44, 34, 28, 255), outline=(8, 8, 10, 255), width=8)
    for _ in range(18):
        gx = int(rng.integers(crack_x + 30, w - 20))
        gy0 = int(rng.integers(0, h - 200))
        d.line([(gx, gy0), (gx, gy0 + int(rng.integers(140, 420)))], fill=(24, 18, 14, 175), width=5)

    cy = int(h * 0.48)
    # Heavy forged iron backplate mounted on door
    d.rounded_rectangle([95, cy - 170, 685, cy + 170], radius=24, fill=(38, 46, 58, 255), outline=(8, 8, 10, 255), width=10)
    d.rounded_rectangle([118, cy - 148, 662, cy + 148], radius=16, fill=(52, 62, 76, 255), outline=(14, 18, 24, 255), width=5)
    # Corner rivets
    for rx in (152, 628):
        for ry in (cy - 118, cy + 118):
            d.ellipse([rx - 22, ry - 22, rx + 22, ry + 22], fill=(74, 86, 104, 255), outline=(8, 8, 10, 255), width=6)
            d.ellipse([rx - 10, ry - 11, rx + 2, ry + 1], fill=(150, 172, 196, 190))

    # Steel strike bracket mounted on frame (right of crack)
    d.rounded_rectangle([795, cy - 125, 975, cy + 125], radius=18, fill=(36, 44, 56, 255), outline=(8, 8, 10, 255), width=10)
    # Dark slot cavity where bolt enters
    d.rounded_rectangle([812, cy - 68, 922, cy + 68], radius=10, fill=(14, 16, 22, 255), outline=(8, 8, 10, 255), width=6)

    # Sliding heavy cylindrical iron deadbolt bar!
    bolt_travel = int(lerp(0, 275, slide_t))
    bx0 = 195 + bolt_travel
    bx1 = 635 + bolt_travel
    # Bolt shadow
    d.rounded_rectangle([bx0 + 8, cy - 42, bx1 + 8, cy + 60], radius=16, fill=(6, 6, 10, 185))
    # Bolt shaft
    d.rounded_rectangle([bx0, cy - 52, bx1, cy + 52], radius=16, fill=(84, 98, 118, 255), outline=(8, 8, 10, 255), width=9)
    # Metallic top sheen highlight
    d.rounded_rectangle([bx0 + 18, cy - 36, bx1 - 18, cy - 14], radius=6, fill=(158, 182, 210, 175))
    # Heavy guide collar holding bolt on door
    d.rounded_rectangle([545, cy - 92, 645, cy + 92], radius=14, fill=(46, 56, 70, 255), outline=(8, 8, 10, 255), width=9)
    # Heavy iron handle knob on left end of bolt
    kx = bx0 + 55
    d.ellipse([kx - 52, cy - 52, kx + 52, cy + 52], fill=(56, 68, 84, 255), outline=(8, 8, 10, 255), width=9)
    d.ellipse([kx - 28, cy - 30, kx + 4, cy + 2], fill=(145, 168, 194, 170))

    # Steel catch strap crossing over right side of bolt when locked
    d.rounded_rectangle([875, cy - 96, 950, cy + 96], radius=12, fill=(52, 64, 80, 255), outline=(8, 8, 10, 255), width=9)

    # Metallic spark glint right when bolt slams home!
    if impact_flash > 0.01:
        sp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sp)
        sx, sy = 875, cy
        r = int(85 * impact_flash)
        sd.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(220, 240, 255, int(190 * impact_flash)))
        for ang in (0.3, 1.1, 2.2, 3.6, 4.9, 5.7):
            sd.line([(sx, sy), (sx + int(math.cos(ang) * 140 * impact_flash), sy + int(math.sin(ang) * 140 * impact_flash))],
                    fill=(255, 248, 210, int(230 * impact_flash)), width=5)
        img = Image.alpha_composite(img, sp.filter(ImageFilter.GaussianBlur(2)))

    return img


def _build_frosted_window_frame_overlay(w: int, h: int) -> Tuple[Image.Image, Tuple[int, int, int, int]]:
    """Build 2D dark comic-inked 4-pane cabin window wooden surround & muntins + return glass bbox."""
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    rng = np.random.default_rng(515)

    # Glass window opening bbox (leaving generous dark inked timber frame around edges & lock below)
    gx0, gy0, gx1, gy1 = 118, 260, w - 118, 1340

    # Fill outer timber surround
    wood_col = (34, 24, 18, 255)
    d.rectangle([0, 0, w, gy0], fill=wood_col)
    d.rectangle([0, gy1, w, h], fill=wood_col)
    d.rectangle([0, gy0, gx0, gy1], fill=wood_col)
    d.rectangle([gx1, gy0, w, gy1], fill=wood_col)

    # Wood plank lines & grain on surround
    for px in (0, 118, 360, 720, w - 118):
        d.line([(px, 0), (px, gy0)], fill=(10, 8, 8, 255), width=7)
        d.line([(px, gy1), (px, h)], fill=(10, 8, 8, 255), width=7)
    for _ in range(36):
        x = int(rng.integers(10, w - 10))
        y = int(rng.integers(gy1 + 20, h - 60))
        d.line([(x, y), (x + int(rng.integers(-6, 7)), y + int(rng.integers(60, 220)))], fill=(20, 14, 10, 165), width=4)

    # Thick beveled inner window casing
    d.rectangle([gx0 - 24, gy0 - 24, gx1 + 24, gy1 + 24], outline=(8, 8, 10, 255), width=12)
    d.rectangle([gx0, gy0, gx1, gy1], outline=(58, 44, 34, 255), width=14)
    d.rectangle([gx0, gy0, gx1, gy1], outline=(8, 8, 10, 255), width=7)

    # Heavy 4-pane cross muntins (vertical center + horizontal center)
    mx = (gx0 + gx1) // 2
    my = (gy0 + gy1) // 2
    d.rectangle([mx - 20, gy0, mx + 20, gy1], fill=(38, 28, 22, 255), outline=(8, 8, 10, 255), width=7)
    d.rectangle([gx0, my - 20, gx1, my + 20], fill=(38, 28, 22, 255), outline=(8, 8, 10, 255), width=7)
    # Cold icy blue rim light along inner muntin edges
    d.line([(mx - 12, gy0 + 8), (mx - 12, gy1 - 8)], fill=(110, 165, 210, 115), width=3)
    d.line([(gx0 + 8, my - 12), (gx1 - 8, my - 12)], fill=(110, 165, 210, 115), width=3)

    # Snow & ice frost corners inside each of the 4 panes
    frost_corners = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frost_corners)
    panes = [
        (gx0 + 8, gy0 + 8, mx - 22, my - 22),
        (mx + 22, gy0 + 8, gx1 - 8, my - 22),
        (gx0 + 8, my + 22, mx - 22, gy1 - 8),
        (mx + 22, my + 22, gx1 - 8, gy1 - 8),
    ]
    for px0, py0, px1, py1 in panes:
        # Bottom snow sill accumulation on outer glass
        fd.polygon(
            [(px0, py1), (px0, py1 - 36), (px0 + 90, py1 - 24), ((px0 + px1) // 2, py1 - 42), (px1 - 80, py1 - 28), (px1, py1 - 38), (px1, py1)],
            fill=(195, 226, 248, 185),
        )
        # Frost rim edge along pane border
        fd.rectangle([px0, py0, px1, py1], outline=(190, 228, 255, 130), width=14)
    overlay = Image.alpha_composite(overlay, frost_corners.filter(ImageFilter.GaussianBlur(5)))

    # Iron deadbolt lock faintly visible below window on lower right
    lx, ly = gx1 - 75, gy1 + 135
    d = ImageDraw.Draw(overlay)
    d.rounded_rectangle([lx - 78, ly - 44, lx + 78, ly + 44], radius=12, fill=(36, 44, 56, 255), outline=(8, 8, 10, 255), width=6)
    d.rounded_rectangle([lx - 36, ly - 16, lx + 82, ly + 16], radius=8, fill=(72, 86, 106, 255), outline=(8, 8, 10, 255), width=5)

    return overlay, (gx0, gy0, gx1, gy1)


def _draw_pounding_hands_silhouette(w: int, h: int, glass_box: Tuple[int, int, int, int], press_strength: float, knock_idx: int) -> Image.Image:
    """Draw unmistakable eerie dark looming silhouette + two splayed hands pressed & pounding against bright icy frosted glass."""
    gx0, gy0, gx1, gy1 = glass_box
    cx = (gx0 + gx1) // 2
    cy = (gy0 + gy1) // 2
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # Looming hunched figure standing just outside the window in the cold blue moonlight
    sh_a = int(lerp(135, 190, press_strength))
    head_y = gy0 + 285 + int(8 * press_strength)
    d.ellipse([cx - 108, head_y - 125, cx + 108, head_y + 115], fill=(8, 14, 24, sh_a))
    d.polygon(
        [(cx - 305, gy1 + 20), (cx - 210, head_y + 118), (cx + 210, head_y + 118), (cx + 305, gy1 + 20)],
        fill=(8, 14, 24, sh_a),
    )
    layer = fast_blur(layer, 18.0)

    # Two unmistakable dark hands pressed FLAT against the icy panes (placed cleanly inside the panes, away from the center muntin!)
    hands = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hands)

    def draw_hand(hx: int, hy: int, flip: int, scale: float, alpha: int) -> None:
        # Dark silhouette palm pressed right on the glass
        prx, pry = int(56 * scale), int(68 * scale)
        hd.ellipse([hx - prx, hy - pry, hx + prx, hy + pry], fill=(5, 9, 16, alpha))
        # Wrist/forearm fading downward
        hd.polygon(
            [(hx - int(40 * scale), hy + int(38 * scale)), (hx + int(40 * scale), hy + int(38 * scale)),
             (hx + int(52 * scale), hy + int(195 * scale)), (hx - int(52 * scale), hy + int(195 * scale))],
            fill=(5, 9, 16, int(alpha * 0.72)),
        )
        # 5 distinct spread fingers with dark pressed fingertips!
        finger_specs = [
            (-64, -95, -34, -22, 20),
            (-32, -145, -16, -42, 21),
            (6, -158, 2, -46, 22),
            (44, -140, 24, -40, 20),
            (80, -60, 44, -6, 20),
        ]
        for fx0, fy0, fx1, fy1, fw in finger_specs:
            p0 = (hx + int(fx0 * flip * scale), hy + int(fy0 * scale))
            p1 = (hx + int(fx1 * flip * scale), hy + int(fy1 * scale))
            hd.line([p0, p1], fill=(5, 9, 16, alpha), width=int(fw * scale))
            r = int(fw * scale * 0.58)
            hd.ellipse([p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r], fill=(3, 6, 12, min(255, alpha + 20)))

    sc = 0.96 + 0.14 * press_strength
    ha = int(lerp(195, 248, press_strength))
    # Position hands clearly inside lower-left & upper-right / mid-panes so every finger reads crisply!
    ly_off = -18 * press_strength if knock_idx % 2 == 0 else 8 * press_strength
    ry_off = -18 * press_strength if knock_idx % 2 == 1 else 8 * press_strength
    draw_hand(cx - 210, cy + 255 + int(ly_off), 1, sc, ha)
    draw_hand(cx + 210, cy - 165 + int(ry_off), -1, sc, ha)

    hands = fast_blur(hands, lerp(5.0, 2.2, press_strength))
    return Image.alpha_composite(layer, hands)


def _draw_reaching_gloved_hand(w: int, h: int, reach_t: float) -> Image.Image:
    """2D comic-inked gloved hand with yellow parka cuff reaching from bottom toward door lock."""
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if reach_t <= 0.01:
        return layer
    d = ImageDraw.Draw(layer)
    # Rise from bottom right toward lock at (885, 1475)
    hx = int(lerp(760, 825, reach_t))
    hy = int(lerp(h + 240, 1525, reach_t))
    # Yellow parka sleeve cuff (matching YOU in Scenes 2 & 3)
    d.polygon(
        [(hx - 140, h + 180), (hx - 95, hy + 155), (hx + 105, hy + 125), (hx + 180, h + 180)],
        fill=(152, 114, 42, 255),
        outline=(8, 8, 10, 255),
    )
    d.line([(hx - 95, hy + 155), (hx + 105, hy + 125)], fill=(8, 8, 10, 255), width=8)
    # Dark brown winter glove
    palm = [(hx - 78, hy + 148), (hx - 68, hy + 10), (hx + 52, hy - 18), (hx + 88, hy + 125)]
    d.polygon(palm, fill=(64, 44, 32, 255), outline=(8, 8, 10, 255))
    d.line(palm + [palm[0]], fill=(8, 8, 10, 255), width=8)
    # Fingers reaching upward toward bolt
    for fx, fy, lx, ly in [(-44, 15, -36, -98), (-8, 2, 10, -118), (28, -4, 52, -104), (58, 16, 86, -68)]:
        d.line([(hx + fx, hy + fy), (hx + lx, hy + ly)], fill=(8, 8, 10, 255), width=32)
        d.line([(hx + fx, hy + fy), (hx + lx, hy + ly)], fill=(76, 54, 40, 255), width=20)
        d.ellipse([hx + lx - 14, hy + ly - 14, hx + lx + 14, hy + ly + 14], fill=(76, 54, 40, 255), outline=(8, 8, 10, 255), width=5)
    return layer


def _draw_glass_cracks(w: int, h: int, glass_box: Tuple[int, int, int, int], progress: float) -> Image.Image:
    """Draw sharp icy white-blue spiderweb cracks spreading across frosted glass panes."""
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if progress <= 0.01:
        return layer
    d = ImageDraw.Draw(layer)
    gx0, gy0, gx1, gy1 = glass_box
    ox, oy = (gx0 + gx1) // 2 - 90, (gy0 + gy1) // 2 - 45

    # Predefined sharp jagged crack rays radiating from impact point
    rays = [
        [(0, 0), (-55, -62), (-125, -98), (-220, -185), (-295, -260)],
        [(0, 0), (48, -74), (112, -135), (185, -240), (260, -340)],
        [(0, 0), (-82, 24), (-165, 62), (-250, 128), (-310, 190)],
        [(0, 0), (74, 38), (156, 82), (260, 148), (380, 210)],
        [(0, 0), (-18, 88), (-42, 185), (-28, 310), (-65, 420)],
        [(0, 0), (92, -14), (195, -28), (315, -18), (430, -45)],
        [(0, 0), (-34, -108), (-18, -210), (-48, -325)],
    ]
    for ray in rays:
        pts = [(ox + dx, oy + dy) for dx, dy in ray]
        total_segs = len(pts) - 1
        active_segs = progress * total_segs
        for s in range(total_segs):
            if active_segs <= s:
                break
            frac = min(1.0, active_segs - s)
            p0 = pts[s]
            p1 = (p0[0] + (pts[s + 1][0] - p0[0]) * frac, p0[1] + (pts[s + 1][1] - p0[1]) * frac)
            # Dark shadow edge + crisp icy white crack
            d.line([(p0[0] + 2, p0[1] + 2), (p1[0] + 2, p1[1] + 2)], fill=(10, 24, 38, 195), width=5)
            d.line([p0, p1], fill=(230, 248, 255, 245), width=3)
    # Cross web rings once progress > 0.45
    if progress > 0.45:
        ring_a = int(220 * clamp((progress - 0.45) / 0.35, 0.0, 1.0))
        for r_idx in (1, 2):
            ring_pts = [(ox + ray[r_idx][0], oy + ray[r_idx][1]) for ray in rays[:5]]
            for a, b in zip(ring_pts, ring_pts[1:]):
                d.line([a, b], fill=(225, 245, 255, ring_a), width=2)
    return layer


def _build_sleeping_friend_couch_scene(campfire_img: Image.Image, w: int, h: int) -> Image.Image:
    """
    Build dimly lit fireplace cabin interior with best friend (navy beanie + olive jacket
    extracted cleanly from scene_02_campfire_warning.jpg) fast asleep with comic-inked
    closed eyelids on a rustic cabin sofa under a cozy dark blanket.
    """
    canvas = Image.new("RGBA", (w, h), (14, 12, 14, 255))
    d = ImageDraw.Draw(canvas)
    rng = np.random.default_rng(606)

    # 1. Dim horizontal log cabin wall planks behind sofa
    log_h = 112
    for row in range(12):
        y0 = row * log_h
        y1 = y0 + log_h
        shade = int(rng.integers(26, 38))
        # Subtle warm fireplace gradient toward right side
        d.rectangle([0, y0, w, y1], fill=(shade + 12, shade + 2, shade - 4, 255))
        d.rectangle([0, y0, w, y0 + 20], fill=(shade + 22, shade + 10, shade + 2, 255))
        d.rectangle([0, y1 - 24, w, y1], fill=(12, 9, 8, 255))
        d.line([(0, y0), (w, y0)], fill=(8, 6, 6, 255), width=7)
        for _ in range(10):
            gx0 = int(rng.integers(20, w - 220))
            gy = int(rng.integers(y0 + 24, y1 - 24))
            d.line([(gx0, gy), (gx0 + int(rng.integers(90, 240)), gy + int(rng.integers(-4, 5)))], fill=(16, 11, 9, 150), width=3)

    # Rustic framed mountain painting / shelf shadow on upper wall for environmental depth
    d.rectangle([165, 255, 515, 515], fill=(18, 22, 30, 255), outline=(8, 6, 6, 255), width=10)
    d.rectangle([185, 275, 495, 495], fill=(24, 34, 48, 255), outline=(42, 30, 20, 255), width=8)
    d.polygon([(195, 485), (295, 345), (385, 430), (440, 365), (488, 485)], fill=(12, 16, 24, 255))

    # Hint of warm dying fireplace hearth glow on far right edge
    fp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fpd = ImageDraw.Draw(fp)
    fpd.ellipse([w - 280, 620, w + 320, 1580], fill=(255, 118, 36, 110))
    fpd.ellipse([w - 160, 820, w + 180, 1380], fill=(255, 160, 60, 95))
    canvas = Image.alpha_composite(canvas, fp.filter(ImageFilter.GaussianBlur(95)))

    # 2. Rustic dark cabin sofa back & cushions
    d = ImageDraw.Draw(canvas)
    # Sofa backrest
    d.rounded_rectangle([40, 740, w - 40, 1340], radius=55, fill=(38, 28, 26, 255), outline=(8, 6, 6, 255), width=10)
    d.line([(w // 2, 760), (w // 2, 1280)], fill=(18, 12, 10, 255), width=8)
    # Sofa left armrest
    d.rounded_rectangle([-20, 860, 210, 1560], radius=64, fill=(46, 33, 28, 255), outline=(8, 6, 6, 255), width=10)
    # Sofa seat base
    d.rounded_rectangle([30, 1240, w - 20, h + 60], radius=40, fill=(32, 23, 20, 255), outline=(8, 6, 6, 255), width=10)

    # Cozy rustic dark-red/charcoal pillow on left armrest
    pillow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pillow)
    pd.rounded_rectangle([120, 880, 440, 1150], radius=72, fill=(76, 34, 32, 255), outline=(8, 6, 6, 255), width=9)
    # Subtle plaid stripes on pillow
    for px in range(155, 420, 48):
        pd.line([(px, 895), (px, 1135)], fill=(44, 18, 18, 150), width=10)
    for py in range(915, 1130, 48):
        pd.line([(135, py), (425, py)], fill=(44, 18, 18, 150), width=10)
    pillow = pillow.rotate(16, center=(280, 1015), resample=Image.Resampling.BICUBIC)
    canvas = Image.alpha_composite(canvas, pillow)

    # 3. Extract Best Friend (navy beanie + face + olive jacket shoulders) from scene_02_campfire_warning.jpg
    # In 756x1344 coords: head/beanie+face+shoulders are roughly x=440..665, y=542..835
    src = campfire_img.convert("RGBA")
    crop = src.crop((442, 542, 668, 835)).copy()
    cw, ch = crop.size
    arr = np.array(crop)

    # Paint clean comic-inked CLOSED SLEEPING EYELIDS over his open frightened eyes!
    # In original coords: left eye ~(518, 640), right eye ~(545, 642); in crop coords subtract (442, 542):
    # Left eye ~(72, 98), right eye ~(108, 97). Let's detect exact white sclera inside crop so it's 100% accurate!
    eye_region = arr[72:135, 55:145]
    skin_r, skin_g, skin_b = 186, 134, 98
    cd = ImageDraw.Draw(crop)
    # Gently fill both eye sockets with shaded warm skin tone + soft eyelid contour
    # Left eye (viewer's left)
    cd.ellipse([58, 86, 94, 116], fill=(skin_r - 12, skin_g - 12, skin_b - 10, 255))
    cd.ellipse([62, 88, 92, 112], fill=(skin_r - 4, skin_g - 6, skin_b - 5, 255))
    # Right eye (viewer's right)
    cd.ellipse([96, 82, 132, 115], fill=(skin_r - 8, skin_g - 10, skin_b - 8, 255))
    cd.ellipse([99, 85, 129, 111], fill=(skin_r + 2, skin_g - 2, skin_b - 2, 255))
    # Softly relax open frightened mouth slightly into peaceful closed/resting lips
    cd.ellipse([86, 132, 118, 150], fill=(skin_r - 10, skin_g - 14, skin_b - 12, 255))
    cd.arc([88, 134, 116, 147], start=10, end=170, fill=(32, 20, 16, 255), width=3)

    # Draw crisp comic-inked peacefully closed curved sleeping eyelids!
    # Left closed eyelid arc
    cd.arc([62, 92, 91, 110], start=12, end=170, fill=(14, 10, 10, 255), width=4)
    cd.arc([64, 87, 89, 100], start=200, end=340, fill=(92, 58, 42, 170), width=2)
    # Right closed eyelid arc
    cd.arc([99, 90, 129, 109], start=10, end=168, fill=(14, 10, 10, 255), width=4)
    cd.arc([101, 85, 127, 98], start=200, end=340, fill=(92, 58, 42, 170), width=2)

    # Create clean alpha mask isolating the friend's beanie, head, neck, and olive jacket (removing blue snowy cabin background)
    arr2 = np.array(crop)
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    # Background pixels in upper half of crop are dark cold blue/grey snow & trees
    # Use clean elliptical/polygonal anatomical silhouette mask around head + beanie + olive torso!
    mask = Image.new("L", (cw, ch), 0)
    md = ImageDraw.Draw(mask)
    # Beanie + head oval
    md.ellipse([24, 6, 144, 178], fill=255)
    # Neck + furry collar + olive jacket upper torso
    md.polygon(
        [(18, 292), (10, 210), (36, 152), (146, 134), (206, 178), (222, 292)],
        fill=255,
    )
    # Refine mask: suppress bright snowy background pixels near upper corners outside beanie
    m_arr = np.array(mask, dtype=np.float32)
    is_cold_bg = (arr2[:, :, 2].astype(float) - arr2[:, :, 0].astype(float) > 22) & (yy < 165) & ((xx < 38) | (xx > 136))
    m_arr[is_cold_bg] = 0
    mask = Image.fromarray(m_arr.astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(3.0))
    crop.putalpha(mask)

    # Warm dim fireplace relighting on the friend so he matches the cabin living room lighting!
    rgb = crop.convert("RGB")
    rgb = ImageEnhance.Brightness(rgb).enhance(0.66)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.16)
    r_arr = np.array(rgb, dtype=np.float32)
    # Add warm firelight tint on right side of face/jacket, cool dim shadow on left
    grad_x = np.linspace(0.75, 1.18, cw, dtype=np.float32)[None, :, None]
    tint = np.array([1.14, 0.94, 0.78], dtype=np.float32)[None, None, :]
    r_arr = np.clip(r_arr * grad_x * tint, 0, 255).astype(np.uint8)
    friend = Image.fromarray(r_arr, "RGB").convert("RGBA")
    friend.putalpha(crop.getchannel("A"))

    # Scale up crisply and tilt peacefully onto the cabin pillow!
    scale_f = 2.08
    friend = friend.resize((int(cw * scale_f), int(ch * scale_f)), Image.Resampling.LANCZOS)
    friend = friend.rotate(-34, expand=True, resample=Image.Resampling.BICUBIC)
    # Place friend resting diagonally across the sofa with head on the left pillow
    canvas.alpha_composite(friend, (165, 765))

    # 4. Cozy dark inked wool blanket draped smoothly over his lower torso/legs on the couch (leaving face & olive collar clearly visible!)
    blanket = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blanket)
    b_pts = [
        (335, 1285),
        (540, 1210),
        (760, 1185),
        (985, 1235),
        (1080, 1340),
        (1080, h),
        (140, h),
        (210, 1420),
    ]
    bd.polygon(b_pts, fill=(36, 40, 50, 255), outline=(8, 6, 8, 255))
    bd.line(b_pts + [b_pts[0]], fill=(8, 6, 8, 255), width=10)
    # Comic-inked blanket folds & warm firelight edge highlights
    for fold in [
        [(360, 1345), (620, 1285), (940, 1340)],
        [(285, 1475), (650, 1415), (1000, 1480)],
        [(235, 1615), (680, 1555), (1040, 1620)],
    ]:
        bd.line(fold, fill=(14, 16, 22, 220), width=10)
        bd.line([(x, y - 8) for x, y in fold], fill=(82, 74, 72, 130), width=5)
    canvas = Image.alpha_composite(canvas, blanket)

    return canvas


def _build_woods_antler_silhouette(pod_wendigo: Image.Image, w: int, h: int) -> Image.Image:
    """Extract organic hand-inked antlered Wendigo shadow silhouette from pod_wendigo.jpg for Scene 4."""
    # Upper silhouette (antlers + head + gaunt hunched shoulders) from pod_wendigo.jpg
    crop = pod_wendigo.crop((285, 195, 735, 650)).convert("RGB")
    sw = int(w * 0.50)
    sh = int(sw * crop.height / crop.width)
    crop = crop.resize((sw, sh), Image.Resampling.LANCZOS)
    arr = np.array(crop, dtype=np.float32)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    # Dark monster ink & shadow silhouette pixels are low-luminance (< 56), distinct from grey glass reflection
    sil = np.clip((64.0 - lum) / 36.0, 0.0, 1.0)
    # Smooth feathered fade toward bottom & outer edges so it merges organically into the black pine trunks
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    nx = (xx / (sw - 1) - 0.5) * 2.0
    edge_x = np.clip(1.0 - np.maximum(0.0, np.abs(nx) - 0.55) / 0.45, 0.0, 1.0)
    bot_fade = np.clip(1.0 - np.maximum(0.0, (yy / sh) - 0.62) / 0.38, 0.0, 1.0)
    alpha = np.clip(sil * edge_x * bot_fade * 235.0, 0, 235).astype(np.uint8)

    sil_img = Image.new("RGBA", (sw, sh), (3, 7, 13, 0))
    sil_img.putalpha(Image.fromarray(alpha, "L").filter(ImageFilter.GaussianBlur(1.5)))

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # Align the silhouette's eyes right at (w*0.50, h*0.42) — in crop(285,195..735,650), eyes sit around y ~ 46%
    px = (w - sw) // 2
    py = int(h * 0.42 - sh * 0.46)
    layer.alpha_composite(sil_img, (px, py))
    return layer


def _build_forest_framing_pines(whistle_art: Image.Image, w: int, h: int) -> Image.Image:
    """Use REAL hand-inked dark pine trunks & snow-laden boughs from scene_03_whistle_breath.jpg to frame Scene 5 organically."""
    # Upper-left & upper-right of scene_03_whistle_breath.jpg have gorgeous tall hand-inked dark snow pines!
    sw, sh = whistle_art.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    # Left foreground pine tree strip
    left_crop = whistle_art.crop((0, 0, int(sw * 0.28), int(sh * 0.72))).resize((int(w * 0.30), h), Image.Resampling.LANCZOS)
    l_arr = np.array(left_crop, dtype=np.float32)
    l_arr = np.clip(l_arr * np.array([0.50, 0.65, 0.88])[None, None, :], 0, 255).astype(np.uint8)
    lw = left_crop.width
    lx = np.linspace(0.0, 1.0, lw, dtype=np.float32)[None, :]
    # Solid dark pine at left edge, smoothly feathering into transparent over the Wendigo!
    lum_l = (0.299 * l_arr[:, :, 0] + 0.587 * l_arr[:, :, 1] + 0.114 * l_arr[:, :, 2])
    dark_tree_l = np.clip((105.0 - lum_l) / 70.0, 0.0, 1.0)
    alpha_l = np.clip((1.0 - np.maximum(0.0, lx - 0.38) / 0.62) * (0.45 + 0.55 * dark_tree_l) * 255.0, 0, 255).astype(np.uint8)
    left_rgba = Image.fromarray(l_arr, "RGB").convert("RGBA")
    left_rgba.putalpha(Image.fromarray(alpha_l, "L"))
    layer.alpha_composite(left_rgba, (0, 0))

    # Right foreground pine tree strip
    right_crop = whistle_art.crop((int(sw * 0.72), 0, sw, int(sh * 0.72))).resize((int(w * 0.30), h), Image.Resampling.LANCZOS)
    r_arr = np.array(right_crop, dtype=np.float32)
    r_arr = np.clip(r_arr * np.array([0.50, 0.65, 0.88])[None, None, :], 0, 255).astype(np.uint8)
    rw = right_crop.width
    rx = np.linspace(1.0, 0.0, rw, dtype=np.float32)[None, :]
    lum_r = (0.299 * r_arr[:, :, 0] + 0.587 * r_arr[:, :, 1] + 0.114 * r_arr[:, :, 2])
    dark_tree_r = np.clip((105.0 - lum_r) / 70.0, 0.0, 1.0)
    alpha_r = np.clip((1.0 - np.maximum(0.0, rx - 0.38) / 0.62) * (0.45 + 0.55 * dark_tree_r) * 255.0, 0, 255).astype(np.uint8)
    right_rgba = Image.fromarray(r_arr, "RGB").convert("RGBA")
    right_rgba.putalpha(Image.fromarray(alpha_r, "L"))
    layer.alpha_composite(right_rgba, (w - rw, 0))

    return layer


def _prepare_monster_forest_reveal(pod_wendigo: Image.Image, cabin_snow: Image.Image, whistle_art: Image.Image, w: int, h: int) -> Image.Image:
    """Re-grade pod_wendigo.jpg into a terrifying dark icy-blue nocturnal pine forest reveal."""
    # Crop strictly inside the glass cylinder (red neon tubes are at x<235 and x>765)
    mon = pod_wendigo.crop((258, 135, 748, 895)).convert("RGB")
    mon = cover_resize(mon, w, h)
    arr = np.array(mon, dtype=np.float32)

    # Identify glowing amber eyes (high R, warm orange/yellow) so we BOOST them instead of blue-shifting them!
    yy, xx = np.mgrid[0:h, 0:w]
    eye_zone = (yy > int(h * 0.24)) & (yy < int(h * 0.44)) & (xx > int(w * 0.34)) & (xx < int(w * 0.66))
    is_eye = eye_zone & (arr[:, :, 0] > 140) & (arr[:, :, 0] - arr[:, :, 2] > 45)

    # Cold nocturnal icy-blue color grade on everything except the glowing eyes
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    cold = np.stack([
        lum * 0.52,
        lum * 0.72,
        np.clip(lum * 1.06 + 10.0, 0, 255),
    ], axis=-1)
    cold = np.clip((cold - 55.0) * 1.32 + 42.0, 0, 255)
    cold[is_eye, 0] = np.clip(arr[is_eye, 0] * 1.25, 0, 255)
    cold[is_eye, 1] = np.clip(arr[is_eye, 1] * 1.05, 0, 255)
    cold[is_eye, 2] = np.clip(arr[is_eye, 2] * 0.55, 0, 255)

    # Soft radial blend into dark blurry snowy pine forest backdrop at outer edges
    bg = cover_resize(cabin_snow.crop((0, 0, 756, 756)), w, h).filter(ImageFilter.GaussianBlur(8))
    bg_arr = np.array(bg, dtype=np.float32) * np.array([0.45, 0.60, 0.85])[None, None, :]

    nx = (xx / (w - 1) - 0.5) * 2.0
    ny = (yy / (h - 1) - 0.46) * 2.0
    rad = np.sqrt((nx / 0.78) ** 2 + (ny / 0.88) ** 2)
    fg_alpha = np.clip(1.0 - np.clip((rad - 0.55) / 0.55, 0.0, 1.0) ** 1.6, 0.0, 1.0)[:, :, None]

    blended = np.clip(cold * fg_alpha + bg_arr * (1.0 - fg_alpha), 0, 255).astype(np.uint8)
    out = Image.fromarray(blended, "RGB").convert("RGBA")

    # Add glowing amber bloom on the eyes
    eg_arr = np.zeros((h, w, 4), dtype=np.uint8)
    eg_arr[is_eye, 0] = 255
    eg_arr[is_eye, 1] = 155
    eg_arr[is_eye, 2] = 35
    eg_arr[is_eye, 3] = 230
    eye_glow = fast_blur(Image.fromarray(eg_arr, "RGBA"), 14.0)
    out = Image.alpha_composite(out, eye_glow)

    # Frame cleanly with REAL hand-inked foreground snowy pine trees!
    out = Image.alpha_composite(out, _build_forest_framing_pines(whistle_art, w, h))
    return out.convert("RGB")


# ---------------------------------------------------------------------------
# Signature Intro Engine: 100% Original Iron-Cage CCTV Breach (0.0-7.2s)
# ---------------------------------------------------------------------------

def _prepare_cell_shadow_backdrop(pod_wendigo: Image.Image, w: int, h: int) -> Image.Image:
    """
    Tightly crop pod_wendigo.jpg to hide all industrial glass tubes in deep dark
    iron-cell vignette shadows, leaving the eerie shadowed antlered silhouette &
    blazing amber eyes peering through cold dark mist between the prison bars.
    """
    # Tight crop strictly inside the glass cylinder (hides red neon pillars & metal collars)
    crop = pod_wendigo.crop((290, 185, 730, 880)).convert("RGB")
    img = cover_resize(crop, w, h)
    arr = np.array(img, dtype=np.float32)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / (w - 1) - 0.5) * 2.0
    ny = (yy / (h - 1) - 0.42) * 2.0

    # Locate the two blazing amber eyes in screen space (~x=454, ~x=631, ~y=668)
    eye_zone = (yy > h * 0.27) & (yy < h * 0.44) & (xx > w * 0.30) & (xx < w * 0.70)
    is_eye = eye_zone & (arr[:, :, 0] > 145) & ((arr[:, :, 0] - arr[:, :, 2]) > 45)

    # Dark cold iron-cell shadow grade (crushes bright glass tube reflections on edges!)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    # Heavy horizontal edge falloff hides any leftover vertical glass wall specular highlight
    horiz_mask = np.clip(1.0 - np.maximum(0.0, np.abs(nx) - 0.34) / 0.50, 0.0, 1.0) ** 1.65
    vert_mask = np.clip(1.0 - np.maximum(0.0, np.abs(ny) - 0.44) / 0.62, 0.0, 1.0) ** 1.45
    cell_light = (0.14 + 0.86 * horiz_mask * vert_mask)

    # Deep moody slate-charcoal shadows with subtle cold nocturnal tint
    graded = np.stack([
        np.clip((lum * 0.56 - 10.0) * cell_light, 4, 255),
        np.clip((lum * 0.64 - 8.0) * cell_light, 6, 255),
        np.clip((lum * 0.76 - 2.0) * cell_light, 10, 255),
    ], axis=-1)
    # Increase contrast slightly so antlered silhouette reads menacingly against faint cell mist
    graded = np.clip((graded - 30.0) * 1.24 + 24.0, 3, 255)

    # Restore & intensify blazing glowing amber eyes peering through the darkness
    graded[is_eye, 0] = np.clip(arr[is_eye, 0] * 1.28 + 18.0, 0, 255)
    graded[is_eye, 1] = np.clip(arr[is_eye, 1] * 1.08 + 8.0, 0, 255)
    graded[is_eye, 2] = np.clip(arr[is_eye, 2] * 0.40, 0, 255)

    out = Image.fromarray(graded.astype(np.uint8), "RGB").convert("RGBA")

    # Add intense warm amber eye bloom so eyes pierce straight through the dark iron cell
    eg_arr = np.zeros((h, w, 4), dtype=np.uint8)
    eg_arr[is_eye, 0] = 255
    eg_arr[is_eye, 1] = 148
    eg_arr[is_eye, 2] = 24
    eg_arr[is_eye, 3] = 235
    out = Image.alpha_composite(out, fast_blur(Image.fromarray(eg_arr, "RGBA"), 18.0))
    return out.convert("RGB")


def _build_iron_cage_gate_halves(w: int, h: int) -> Tuple[Image.Image, Image.Image]:
    """
    Build two heavy sliding dark comic-inked riveted iron prison cage gate halves
    (left_gate, right_gate, each (w//2) x h RGBA) with vertical metallic cage bars,
    thick black ink outlines, rivets, and subtle crimson rim lighting.
    """
    hw = w // 2
    left = Image.new("RGBA", (hw, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(left)
    rng = np.random.default_rng(901)

    header_h = 248
    kick_y = 1675
    mid_y0, mid_y1 = 924, 996

    def draw_steel_bar(x0: int, x1: int, y0: int, y1: int, crimson_right: bool = True) -> None:
        bw = x1 - x0
        # Black comic ink outer outline
        d.rectangle([x0 - 4, y0, x1 + 4, y1], fill=(7, 7, 10, 255))
        # Cylindrical dark gunmetal shading across bar width
        for dx in range(bw):
            u = dx / max(1, bw - 1)
            # Cylindrical metallic highlight slightly left of center
            curve = math.sin(u * math.pi)
            spec = math.exp(-((u - 0.30) / 0.14) ** 2)
            r = int(clamp(22 + 34 * curve + 52 * spec, 12, 165))
            g = int(clamp(26 + 38 * curve + 58 * spec, 14, 178))
            b = int(clamp(34 + 46 * curve + 68 * spec, 18, 198))
            d.line([(x0 + dx, y0), (x0 + dx, y1)], fill=(r, g, b, 255), width=1)
        # Subtle comic scratch/weathering ticks along iron bar
        for _ in range(14):
            sy = int(rng.integers(y0 + 30, max(y0 + 35, y1 - 30)))
            d.line([(x0 + 3, sy), (x1 - 3, sy + int(rng.integers(-5, 6)))], fill=(12, 14, 18, 125), width=2)
        # Subtle crimson rim lighting along inner face matching GLOOMCAGE palette
        rim_x = x1 - 2 if crimson_right else x0 + 1
        d.line([(rim_x, y0), (rim_x, y1)], fill=(225, 36, 44, 175), width=3)
        rim_x2 = x1 - 5 if crimson_right else x0 + 4
        d.line([(rim_x2, y0), (rim_x2, y1)], fill=(170, 22, 30, 95), width=2)

    def draw_rivet(rx: int, ry: int, rad: int = 10) -> None:
        d.ellipse([rx - rad - 3, ry - rad - 3, rx + rad + 3, ry + rad + 3], fill=(7, 7, 10, 255))
        d.ellipse([rx - rad, ry - rad, rx + rad, ry + rad], fill=(56, 64, 76, 255))
        d.ellipse([rx - rad + 2, ry - rad + 2, rx - 1, ry - 1], fill=(142, 158, 178, 195))

    # 1. Three thick vertical metallic iron cage bars (spaced so Wendigo eyes peer cleanly between bar 3 & center!)
    bar_centers = (148, 266, 384)
    for bc in bar_centers:
        draw_steel_bar(bc - 14, bc + 14, header_h - 10, kick_y + 10, crimson_right=True)

    # 2. Heavy outer vertical steel frame beam (x = 0..56)
    d.rectangle([0, 0, 56, h], fill=(24, 28, 36, 255), outline=(7, 7, 10, 255), width=6)
    d.rectangle([10, 0, 44, h], fill=(34, 40, 50, 255))
    d.line([(54, 0), (54, h)], fill=(190, 32, 40, 140), width=3)

    # 3. Sleek interlocking center meeting vertical stile (x = 512..538, leaves x=398..512 completely open for eyes!)
    draw_steel_bar(512, 538, header_h - 10, kick_y + 10, crimson_right=True)
    # Dark steel meeting lip seam
    d.rectangle([537, 0, hw, h], fill=(7, 7, 10, 255))

    # 4. Horizontal mid cross-brace rail (y = 924..996)
    d.rectangle([0, mid_y0, hw, mid_y1], fill=(26, 30, 38, 255), outline=(7, 7, 10, 255), width=7)
    d.rectangle([6, mid_y0 + 10, hw - 6, mid_y1 - 10], fill=(38, 44, 54, 255))
    d.line([(6, mid_y0 + 11), (hw - 6, mid_y0 + 11)], fill=(104, 118, 138, 140), width=3)
    d.line([(6, mid_y1 - 11), (hw - 6, mid_y1 - 11)], fill=(185, 28, 36, 130), width=3)
    # Clamped steel collars where each bar passes through mid-rail
    for bc in bar_centers:
        d.rounded_rectangle([bc - 22, mid_y0 - 12, bc + 22, mid_y1 + 12], radius=6, fill=(32, 37, 46, 255), outline=(7, 7, 10, 255), width=5)
        draw_rivet(bc, mid_y0 + 16, rad=6)
        draw_rivet(bc, mid_y1 - 16, rad=6)

    # 5. Heavy top dark riveted steel bulkhead header (y = 0..248)
    d.rectangle([0, 0, hw, header_h], fill=(20, 23, 30, 255), outline=(7, 7, 10, 255), width=7)
    d.rectangle([8, 8, hw - 6, header_h - 18], fill=(28, 32, 40, 255))
    # Horizontal brushed-steel panel seams & grime streaks on header
    d.line([(0, header_h - 36), (hw, header_h - 36)], fill=(10, 12, 16, 240), width=5)
    d.line([(0, header_h - 6), (hw, header_h - 6)], fill=(210, 32, 42, 165), width=4)
    for rx in (32, 148, 266, 384, 506):
        draw_rivet(rx, header_h - 20, rad=8)

    # 6. Heavy bottom riveted steel kick-plate (y = 1675..1920)
    d.rectangle([0, kick_y, hw, h], fill=(20, 23, 30, 255), outline=(7, 7, 10, 255), width=7)
    d.rectangle([8, kick_y + 18, hw - 6, h - 8], fill=(28, 33, 42, 255))
    d.line([(0, kick_y + 6), (hw, kick_y + 6)], fill=(205, 32, 40, 145), width=4)
    for rx in (32, 148, 266, 384, 506):
        draw_rivet(rx, kick_y + 24, rad=8)

    # 7. Rivets down outer vertical frame beam
    for ry in range(340, kick_y - 40, 180):
        draw_rivet(28, ry, rad=8)

    # 8. Center heavy armor lock housing plate (mounted cleanly at y = 812..1182 so Wendigo eyes at y=668 remain 100% clear!)
    d.rounded_rectangle([386, 812, hw + 10, 1184], radius=16, fill=(24, 28, 36, 255), outline=(7, 7, 10, 255), width=7)
    d.rounded_rectangle([400, 826, hw - 4, 1170], radius=10, fill=(36, 42, 52, 255), outline=(14, 16, 22, 255), width=4)
    for ry in (848, 1148):
        draw_rivet(420, ry, rad=8)
        draw_rivet(518, ry, rad=8)

    # Create symmetric right gate half (mirror left gate horizontally so bars, rivets & lock plates match seamlessly!)
    right = left.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    # Add heavy steel bolt strike-catch loop onto right gate lock plate (x=32..112, y=1112..1174)
    rd = ImageDraw.Draw(right)
    rd.rounded_rectangle([30, 1110, 118, 1176], radius=10, fill=(26, 30, 38, 255), outline=(7, 7, 10, 255), width=6)
    rd.rounded_rectangle([44, 1122, 104, 1164], radius=6, fill=(10, 12, 16, 255), outline=(7, 7, 10, 255), width=4)

    return left, right


class IronCageBreachIntro:
    """
    GLOOMCAGE 100% original signature opening (0.0-7.2s):
      Phase A (0.0-2.8s): Dark iron prison cage lockdown CCTV view + rotating combination dial (0-8 -> 0-4 -> 0-1) + bolt snap UNLOCKED.
      Phase B (2.8-4.4s): Heavy sliding iron gates slam open revealing lunging entity + BREACH CONFIRMED stamp.
      Phase C (4.4-7.2s): Parted dark steel gate edges framing clean GLOOMCAGE / Entity Title Card + unique episode hook.
    """

    def __init__(
        self,
        manifest: Dict[str, Any],
        cell_raw: Image.Image,
        title_art: Image.Image,
        title_overlay: Image.Image,
        w: int,
        h: int,
    ):
        self.w = w
        self.h = h
        self.manifest = manifest
        self.title_art = title_art
        self.title_overlay = title_overlay

        intro_cfg = manifest.get("intro", {})
        self.cage_num = str(manifest.get("cage_number", "01")).lstrip("#")
        self.location_tag = str(manifest.get("location_tag", "NORTHERN MINNESOTA")).upper()
        self.coordinates = str(manifest.get("coordinates", "47.9°N · MINNESOTA")).upper()
        self.threat_level = str(manifest.get("threat_level", "FATAL")).upper()
        self.channel = str(manifest.get("channel", "GLOOMCAGE")).upper()
        self.dial_targets = list(intro_cfg.get("dial_targets", ["0-8", "0-4", "0-1"]))
        if len(self.dial_targets) < 3:
            self.dial_targets = ["0-8", "0-4", "0-1"]
        self.phase_a_end = float(intro_cfg.get("phase_a_end", 2.8))
        self.phase_b_end = float(intro_cfg.get("phase_b_end", 4.4))

        # Parse base CCTV clock (e.g. "03:14:00" AM)
        t_str = str(intro_cfg.get("cctv_start_time", "03:14:00"))
        parts = [int(p) for p in t_str.split(":") if p.isdigit()]
        self.base_sec = (parts[0] * 3600 + parts[1] * 60 + parts[2]) if len(parts) == 3 else (3 * 3600 + 14 * 60)
        self.cctv_ampm = str(intro_cfg.get("cctv_ampm", "AM")).upper()

        # Precompute Phase A dark iron cell interior behind bars (overscan 1.12x for subtle breathing zoom)
        ow, oh = int(w * 1.12), int(h * 1.12)
        self.cell_bg = _prepare_cell_shadow_backdrop(cell_raw, ow, oh)

        # Precompute heavy sliding iron cage gates
        self.left_gate, self.right_gate = _build_iron_cage_gate_halves(w, h)
        self.max_gate_offset = (w // 2) - 72  # Leaves 72px parted iron steel gate edge on far left & right!

        # Precompute Phase C / Thumbnail parted gate framing overlay (with subtle inner crimson rim glow)
        self.title_parted_gates = self._build_parted_gates_frame()

        # Precompute rotating crimson-metallic combination dial wheel + static bezel
        self.lock_cx = w // 2
        self.lock_cy = 956
        self.lock_bezel = self._build_lock_bezel()
        self.dial_wheel = self._build_dial_wheel()

        # Precompute 6% opacity CRT scanlines + faint 4-corner viewfinder L-brackets
        self.scanlines_and_brackets = self._build_scanlines_and_brackets()

        # Precompute top-right tactical dossier card (CAGE #01 / 47.9°N · MINNESOTA / THREAT: FATAL)
        self.hud_dossier = self._build_hud_dossier()

        # Precompute tilted distressed crimson BREACH CONFIRMED stamp
        self.breach_stamp = self._build_breach_stamp()

        # Vignettes
        self.vignette_cell = make_vignette_mask(w, h, strength=0.72, power=1.9)
        self.vignette_crimson = make_vignette_mask(w, h, strength=0.72, power=1.5, color=(230, 16, 24))

        # Fonts for dynamic HUD elements
        self.font_rec = load_font(34, "mono")
        self.font_cam = load_font(26, "mono")
        self.font_dial_num = load_font(54, "mono")
        self.font_unlocked = load_font(38, "impact")

    def _build_parted_gates_frame(self) -> Image.Image:
        """Clean parted dark steel gate edges on far left/right (0..72px and 1008..1080px) with crimson rim glow."""
        ov = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        off = self.max_gate_offset
        ov.alpha_composite(self.left_gate, (-off, 0))
        ov.alpha_composite(self.right_gate, (self.w // 2 + off, 0))
        # Subtle inner crimson rim highlight along the parted steel edge
        glow = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.line([(72, 0), (72, self.h)], fill=(230, 28, 38, 120), width=6)
        gd.line([(self.w - 72, 0), (self.w - 72, self.h)], fill=(230, 28, 38, 120), width=6)
        ov = Image.alpha_composite(ov, fast_blur(glow, 8.0))
        return ov

    def _build_lock_bezel(self) -> Image.Image:
        """Static bolted heavy dark-steel collar + 12 o'clock crimson pointer (340x340 RGBA)."""
        sz = 340
        c = sz // 2
        img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # Drop shadow
        d.ellipse([c - 154, c - 146, c + 154, c + 162], fill=(0, 0, 0, 195))
        # Outer dark-steel housing ring
        d.ellipse([c - 150, c - 150, c + 150, c + 150], fill=(24, 28, 36, 255), outline=(7, 7, 10, 255), width=8)
        d.ellipse([c - 138, c - 138, c + 138, c + 138], fill=(38, 44, 54, 255), outline=(12, 14, 18, 255), width=4)
        # 8 perimeter hex rivets
        for k in range(8):
            ang = k * math.pi / 4.0 + math.pi / 8.0
            rx = int(c + math.cos(ang) * 141)
            ry = int(c + math.sin(ang) * 141)
            d.ellipse([rx - 7, ry - 7, rx + 7, ry + 7], fill=(94, 106, 124, 255), outline=(7, 7, 10, 255), width=3)
        # Glowing crimson 12-o'clock indicator pointer pointing down onto dial
        tri = [(c - 16, c - 156), (c + 16, c - 156), (c, c - 122)]
        d.polygon(tri, fill=(255, 36, 44, 255), outline=(7, 7, 10, 255))
        d.line(tri + [tri[0]], fill=(7, 7, 10, 255), width=4)
        return img

    def _build_dial_wheel(self) -> Image.Image:
        """Heavy crimson-metallic anodized rotating combination wheel (270x270 RGBA)."""
        sz = 270
        c = sz // 2
        img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        # Outer crimson-metallic rim
        d.ellipse([c - 126, c - 126, c + 126, c + 126], fill=(125, 18, 26, 255), outline=(7, 7, 10, 255), width=7)
        d.ellipse([c - 114, c - 114, c + 114, c + 114], fill=(168, 26, 36, 255), outline=(42, 8, 12, 255), width=4)
        # Inner dark brushed gunmetal dial ring
        d.ellipse([c - 98, c - 98, c + 98, c + 98], fill=(26, 28, 34, 255), outline=(7, 7, 10, 255), width=6)
        # 24 crisp machined radial tick marks around dial perimeter
        for k in range(24):
            ang = k * (2.0 * math.pi / 24.0)
            is_major = (k % 3 == 0)
            r0 = 98 if is_major else 104
            r1 = 114
            p0 = (c + math.cos(ang) * r0, c + math.sin(ang) * r0)
            p1 = (c + math.cos(ang) * r1, c + math.sin(ang) * r1)
            col = (255, 224, 224, 255) if is_major else (235, 165, 168, 185)
            d.line([p0, p1], fill=col, width=4 if is_major else 2)
        # 4 heavy mechanical grip notches on inner ring
        for k in range(4):
            ang = k * (math.pi / 2.0) + math.pi / 4.0
            nx = int(c + math.cos(ang) * 86)
            ny = int(c + math.sin(ang) * 86)
            d.ellipse([nx - 8, ny - 8, nx + 8, ny + 8], fill=(72, 24, 28, 255), outline=(7, 7, 10, 255), width=3)
        return img

    def _build_scanlines_and_brackets(self) -> Image.Image:
        """Precompute subtle 6% opacity CRT scanlines + faint 4-corner viewfinder L-brackets."""
        arr = np.zeros((self.h, self.w, 4), dtype=np.uint8)
        # 6% opacity dark scanlines every 4 rows (alpha = 15)
        arr[0::4, :, 3] = 15
        arr[1::4, :, 3] = 8
        ov = Image.fromarray(arr, "RGBA")
        d = ImageDraw.Draw(ov)

        # Faint 4-corner CCTV viewfinder L-brackets strictly inside safe margins
        col = (205, 220, 234, 118)
        x0, y0, x1, y1 = 42, 56, self.w - 42, self.h - 72
        blen = 54
        bw = 3
        # Top-left
        d.line([(x0, y0 + blen), (x0, y0), (x0 + blen, y0)], fill=col, width=bw)
        # Top-right
        d.line([(x1 - blen, y0), (x1, y0), (x1, y0 + blen)], fill=col, width=bw)
        # Bottom-left
        d.line([(x0, y1 - blen), (x0, y1), (x0 + blen, y1)], fill=col, width=bw)
        # Bottom-right
        d.line([(x1 - blen, y1), (x1, y1), (x1, y1 - blen)], fill=col, width=bw)
        return ov

    def _build_hud_dossier(self) -> Image.Image:
        """Crisp red-bordered top-right tactical dossier tag strictly inside safe margins."""
        ov = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)

        font_cage = load_font(34, "mono")
        font_coord = load_font(23, "mono")
        font_threat = load_font(26, "mono")

        line1 = f"CAGE #{self.cage_num}"
        line2 = self.coordinates
        line3 = f"THREAT: {self.threat_level}"

        w1 = d.textbbox((0, 0), line1, font=font_cage)[2]
        w2 = d.textbbox((0, 0), line2, font=font_coord)[2]
        w3 = d.textbbox((0, 0), line3, font=font_threat)[2]
        box_w = max(w1, w2, w3) + 46
        box_h = 136
        x1 = self.w - 56
        x0 = x1 - box_w
        y0 = 78
        y1 = y0 + box_h

        # Dark tactical dossier box + crisp crimson border + left accent bar
        d.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=(10, 12, 16, 212), outline=(222, 32, 42, 238), width=3)
        d.rectangle([x0 + 3, y0 + 8, x0 + 10, y1 - 8], fill=(235, 34, 44, 255))

        tx = x0 + 24
        d.text((tx, y0 + 14), line1, font=font_cage, fill=(252, 252, 255, 255))
        d.text((tx, y0 + 58), line2, font=font_coord, fill=(196, 210, 224, 240))
        d.text((tx, y0 + 93), line3, font=font_threat, fill=(255, 52, 58, 255))
        return ov

    def _build_breach_stamp(self, stamp_text: str = "BREACH CONFIRMED") -> Image.Image:
        """Tilted distressed crimson rubber stamp (e.g. BREACH CONFIRMED or CAGE #02 BREACHED)."""
        cw, ch = 580, 150
        raw = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        d = ImageDraw.Draw(raw)

        # Dark semi-transparent backing wash inside stamp for instant legibility over artwork
        d.rounded_rectangle([14, 14, cw - 14, ch - 14], radius=10, fill=(18, 4, 6, 188))
        # Double bold distressed crimson stamp borders
        d.rounded_rectangle([12, 12, cw - 12, ch - 12], radius=10, outline=(245, 28, 38, 250), width=8)
        d.rounded_rectangle([26, 26, cw - 26, ch - 26], radius=6, outline=(245, 28, 38, 215), width=3)

        txt = stamp_text.upper().strip()
        fsize = 50 if len(txt) <= 17 else 44
        font_st = load_font(fsize, "impact")
        draw_tracked_text(d, cw // 2, 44 if fsize == 50 else 47, txt, font_st, (255, 36, 46, 255), tracking=4, stroke_width=3, stroke_fill=(24, 4, 6, 235))

        # Apply subtle deterministic worn rubber-stamp distressing speckles (never compromises readability!)
        arr = np.array(raw)
        rng = np.random.default_rng(412)
        speck = rng.random((ch // 3, cw // 3))
        speck_up = np.array(Image.fromarray((speck * 255).astype(np.uint8), "L").resize((cw, ch), Image.Resampling.NEAREST))
        wear = (speck_up < 32) & (arr[:, :, 3] > 80)
        arr[wear, 3] = (arr[wear, 3] * 0.42).astype(np.uint8)
        distressed = Image.fromarray(arr, "RGBA")

        # Add soft outer crimson glow + rotate -11 degrees
        pad = 36
        padded = Image.new("RGBA", (cw + pad * 2, ch + pad * 2), (0, 0, 0, 0))
        padded.alpha_composite(distressed, (pad, pad))
        glow = padded.filter(ImageFilter.GaussianBlur(7))
        combined = Image.alpha_composite(scale_alpha(glow, 0.55), padded)
        return combined.rotate(11, expand=True, resample=Image.Resampling.BICUBIC)

    def _draw_cctv_topleft_hud(self, frame: Image.Image, local_t: float, alpha_scale: float = 1.0) -> None:
        if alpha_scale <= 0.02:
            return
        ov = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)

        sec_total = self.base_sec + int(math.floor(local_t))
        hh = (sec_total // 3600) % 24
        mm = (sec_total // 60) % 60
        ss = sec_total % 60
        ts_str = f"{hh:02d}:{mm:02d}:{ss:02d} {self.cctv_ampm}"

        x0, y0 = 62, 82
        # Subtle dark HUD readability backing behind top-left REC + CAM text during gate slide
        if local_t >= self.phase_a_end:
            d.rounded_rectangle([x0 - 12, y0 - 8, x0 + 372, y0 + 82], radius=8, fill=(8, 10, 14, 150))

        # Blinking crimson ● REC dot (bright ON on clean cadence; subtle warm dim when off)
        blink_hz = 2.5 if local_t >= self.phase_a_end else 2.0
        dot_on = (math.sin(local_t * blink_hz * math.pi) >= -0.25)
        cx_dot, cy_dot = x0 + 12, y0 + 18
        if dot_on:
            # Soft crimson glow around dot
            gl = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
            ImageDraw.Draw(gl).ellipse([cx_dot - 16, cy_dot - 16, cx_dot + 16, cy_dot + 16], fill=(255, 24, 34, 220))
            ov = Image.alpha_composite(ov, gl.filter(ImageFilter.GaussianBlur(6)))
            d = ImageDraw.Draw(ov)
            d.ellipse([cx_dot - 10, cy_dot - 10, cx_dot + 10, cy_dot + 10], fill=(255, 38, 46, 255))
        else:
            d.ellipse([cx_dot - 10, cy_dot - 10, cx_dot + 10, cy_dot + 10], fill=(135, 22, 28, 210))

        # Crisp shadow + REC + monospace timestamp
        rec_x = x0 + 32
        d.text((rec_x + 2, y0 + 2), "REC", font=self.font_rec, fill=(0, 0, 0, 220))
        d.text((rec_x, y0), "REC", font=self.font_rec, fill=(255, 58, 64, 255))

        ts_x = rec_x + 78
        d.text((ts_x + 2, y0 + 2), ts_str, font=self.font_rec, fill=(0, 0, 0, 220))
        d.text((ts_x, y0), ts_str, font=self.font_rec, fill=(236, 242, 248, 250))

        # Second line: GLOOMCAGE // CAM-01
        cam_str = f"{self.channel} // CAM-{self.cage_num}"
        d.text((x0 + 2, y0 + 48), cam_str, font=self.font_cam, fill=(0, 0, 0, 220))
        d.text((x0, y0 + 46), cam_str, font=self.font_cam, fill=(190, 206, 222, 238))

        if alpha_scale < 0.99:
            ov = scale_alpha(ov, alpha_scale)
        frame.alpha_composite(ov)

    def _dial_state(self, local_t: float) -> Tuple[float, str, bool]:
        """Return (wheel_angle_deg, display_code, is_unlocked) for 0-8 -> 0-4 -> 0-1 sequence."""
        d0, d1, d2 = self.dial_targets[0], self.dial_targets[1], self.dial_targets[2]
        if local_t < 0.85:
            p = smoothstep(local_t / 0.58)
            ang = lerp(25.0, -118.0, p)
            code = d0
            return ang, code, False
        if local_t < 1.65:
            p = smoothstep((local_t - 0.85) / 0.56)
            ang = lerp(-118.0, 42.0, p)
            code = d0 if p < 0.45 else d1
            return ang, code, False
        if local_t < 2.34:
            p = smoothstep((local_t - 1.65) / 0.52)
            ang = lerp(42.0, -180.0, p)
            code = d1 if p < 0.48 else d2
            return ang, code, False
        # Snapped open!
        return -180.0, d2, True

    def _draw_lock_and_bolt(self, frame: Image.Image, cx: int, cy: int, local_t: float, show_bolt: bool = True) -> None:
        ang, code, is_unlocked = self._dial_state(local_t)

        # 1. Static bolted bezel
        bx = cx - self.lock_bezel.width // 2
        by = cy - self.lock_bezel.height // 2
        frame.alpha_composite(self.lock_bezel, (bx, by))

        # 2. Rotating crimson-metallic dial wheel
        rot = self.dial_wheel.rotate(ang, resample=Image.Resampling.BILINEAR)
        rx = cx - rot.width // 2
        ry = cy - rot.height // 2
        frame.alpha_composite(rot, (rx, ry))

        # 3. Center dark recessed tumbler readout (0-8 -> 0-4 -> 0-1)
        ov = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        d.ellipse([cx - 68, cy - 68, cx + 68, cy + 68], fill=(12, 14, 18, 255), outline=(7, 7, 10, 255), width=6)
        ring_col = (255, 42, 48, 255) if is_unlocked else (180, 32, 40, 220)
        d.ellipse([cx - 60, cy - 60, cx + 60, cy + 60], outline=ring_col, width=3)

        bb = d.textbbox((0, 0), code, font=self.font_dial_num)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        num_col = (255, 68, 72, 255) if is_unlocked else (245, 248, 252, 255)
        d.text((cx - tw // 2 - bb[0], cy - th // 2 - bb[1] - 2), code, font=self.font_dial_num, fill=num_col)

        # 4. Steel horizontal bolt spanning gate seam directly below dial (y = 1118..1168)
        if show_bolt:
            bolt_y = cy + 187  # 1143
            retract = smoothstep((local_t - 2.32) / 0.32) if local_t >= 2.32 else 0.0
            shift = int(round(145 * retract))
            bx0 = cx - 128 - shift
            bx1 = cx + 114 - shift

            # Bolt shaft shadow + steel bar + specular highlight
            d.rounded_rectangle([bx0 + 4, bolt_y - 20, bx1 + 4, bolt_y + 24], radius=10, fill=(0, 0, 0, 175))
            d.rounded_rectangle([bx0, bolt_y - 24, bx1, bolt_y + 24], radius=10, fill=(78, 92, 110, 255), outline=(7, 7, 10, 255), width=6)
            d.rounded_rectangle([bx0 + 12, bolt_y - 16, bx1 - 12, bolt_y - 6], radius=4, fill=(154, 176, 202, 180))
            # Left guide collar on left gate
            d.rounded_rectangle([cx - 142, bolt_y - 34, cx - 92, bolt_y + 34], radius=8, fill=(38, 45, 56, 255), outline=(7, 7, 10, 255), width=6)
            # Bolt snap spark glint right at 2.34-2.62s
            if 2.32 <= local_t <= 2.66:
                sp = 1.0 - abs(local_t - 2.44) / 0.22
                sp = clamp(sp, 0.0, 1.0)
                if sp > 0.05:
                    sx, sy = cx + 48, bolt_y
                    for a in (0.4, 1.3, 2.5, 3.8, 5.1):
                        d.line([(sx, sy), (sx + int(math.cos(a) * 62 * sp), sy + int(math.sin(a) * 62 * sp))],
                               fill=(255, 228, 170, int(235 * sp)), width=4)

            # 5. Flashing crimson UNLOCKED indicator plate (y = 1196..1262) when bolt snaps open
            if is_unlocked:
                flash = 0.65 + 0.35 * math.sin((local_t - 2.34) * 34.0)
                py0, py1 = bolt_y + 52, bolt_y + 116
                px0, px1 = cx - 142, cx + 142
                gl = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                ImageDraw.Draw(gl).rounded_rectangle([px0 - 6, py0 - 6, px1 + 6, py1 + 6], radius=10, fill=(255, 22, 32, int(205 * flash)))
                ov = Image.alpha_composite(ov, gl.filter(ImageFilter.GaussianBlur(12)))
                d = ImageDraw.Draw(ov)
                d.rounded_rectangle([px0, py0, px1, py1], radius=8, fill=(28, 6, 8, 240), outline=(255, 42, 48, 255), width=4)
                draw_tracked_text(d, cx, py0 + 11, "UNLOCKED", self.font_unlocked, (255, 48, 54, 255), tracking=6, stroke_width=3, stroke_fill=(8, 4, 6, 255))

        frame.alpha_composite(ov)

    def render(self, local_t: float, scene_dur: float) -> Image.Image:
        # ---------------------------------------------------------------
        # PHASE A (0.0 - 2.8s): Iron Cage Lockdown CCTV View
        # ---------------------------------------------------------------
        if local_t < self.phase_a_end:
            pa_u = clamp(local_t / self.phase_a_end, 0.0, 1.0)
            zoom = lerp(1.00, 1.055, pa_u)
            frame = ken_burns_crop(self.cell_bg, self.w, self.h, zoom=zoom, focus_x=0.50, focus_y=0.50).convert("RGBA")

            # Animated swirling cold mist drifting behind the prison bars
            mist = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
            md = ImageDraw.Draw(mist)
            for k in range(5):
                mx = int(((local_t * 78 + k * 255) % (self.w + 460)) - 230)
                my = int(self.h * (0.44 + 0.14 * math.sin(k * 1.7 + local_t * 0.9)))
                md.ellipse([mx - 240, my - 105, mx + 240, my + 105], fill=(138, 178, 212, 30))
            frame = Image.alpha_composite(frame, fast_blur(mist, 38.0))

            # Heavy foreground sliding iron prison cage gates (locked closed)
            frame.alpha_composite(self.left_gate, (0, 0))
            frame.alpha_composite(self.right_gate, (self.w // 2, 0))

            # Center circular crimson combination dial lock + steel horizontal bolt + UNLOCKED flash
            self._draw_lock_and_bolt(frame, self.lock_cx, self.lock_cy, local_t, show_bolt=True)

            # Crimson warning vignette pulse when bolt unlocks (2.34..2.80s)
            if local_t >= 2.34:
                up = clamp((local_t - 2.34) / (self.phase_a_end - 2.34), 0.0, 1.0)
                pulse = 0.35 + 0.55 * (math.sin(up * math.pi * 3.0) ** 2)
                frame = Image.alpha_composite(frame, scale_alpha(self.vignette_crimson, pulse))

            # Subtle CCTV Night-Vision HUD + scanlines + 4-corner brackets
            frame = Image.alpha_composite(frame, self.vignette_cell)
            frame = Image.alpha_composite(frame, self.scanlines_and_brackets)
            self._draw_cctv_topleft_hud(frame, local_t, alpha_scale=1.0)
            frame = Image.alpha_composite(frame, self.hud_dossier)
            return frame

        # ---------------------------------------------------------------
        # PHASE B (2.8 - 4.4s): Iron Gates Slam Open -> Breach Reveal
        # ---------------------------------------------------------------
        if local_t < self.phase_b_end:
            bt = local_t - self.phase_a_end
            bdur = max(0.01, self.phase_b_end - self.phase_a_end)
            bu = clamp(bt / bdur, 0.0, 1.0)

            # Lunging Wendigo burst artwork behind the parting iron gates
            zoom = lerp(1.16, 1.03, smoothstep(min(1.0, bt / 0.85)))
            shake_decay = max(0.0, 1.0 - bt / 0.78)
            shx = math.sin(bt * 66.0) * 18.0 * shake_decay
            shy = math.cos(bt * 54.0) * 14.0 * shake_decay
            frame = ken_burns_crop(self.title_art, self.w, self.h, zoom=zoom, focus_x=0.50, focus_y=0.47, shake_x=shx, shake_y=shy).convert("RGBA")

            # Brief crimson breach impact flash right as gates snap open
            if bt < 0.24:
                fa = int(145 * (1.0 - bt / 0.24))
                frame = Image.alpha_composite(frame, Image.new("RGBA", (self.w, self.h), (255, 22, 28, fa)))

            # Physically slide the two iron gate halves rapidly apart left & right (ease-out)
            slide_p = clamp(bt / (bdur * 0.90), 0.0, 1.0)
            eased = 1.0 - (1.0 - slide_p) ** 2.2
            offset = int(round(self.max_gate_offset * eased))

            frame.alpha_composite(self.left_gate, (-offset, 0))
            frame.alpha_composite(self.right_gate, (self.w // 2 + offset, 0))

            # Combination dial lock rides off leftward bolted to the sliding left gate!
            if self.lock_cx - offset > -160:
                self._draw_lock_and_bolt(frame, self.lock_cx - offset, self.lock_cy, local_t, show_bolt=False)

            # Metallic rail sparks flying as heavy iron gates scrape open (0.0..0.75s)
            if bt < 0.75:
                sp_a = 1.0 - bt / 0.75
                sparks = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                sd = ImageDraw.Draw(sparks)
                rng_s = np.random.default_rng(int(bt * 30) + 77)
                for edge_x in (self.w // 2 - offset, self.w // 2 + offset):
                    for rail_y in (248, 1675):
                        for _ in range(5):
                            dx = int(rng_s.integers(-48, 49))
                            dy = int(rng_s.integers(-36, 37))
                            sd.line([(edge_x, rail_y), (edge_x + dx, rail_y + dy)],
                                    fill=(255, 215, 130, int(230 * sp_a)), width=3)
                frame = Image.alpha_composite(frame, sparks)

            # Crimson alarm pulse vignette
            alarm = 0.26 + 0.44 * (math.sin(bt * 12.0) ** 2) * (1.0 - bu * 0.6)
            frame = Image.alpha_composite(frame, scale_alpha(self.vignette_crimson, alarm))

            # HUD & BREACH CONFIRMED stamp fade smoothly out in final 0.28s before Phase C
            hud_fade = 1.0 if bt < bdur - 0.28 else clamp((bdur - bt) / 0.28, 0.0, 1.0)
            if hud_fade > 0.02:
                frame = Image.alpha_composite(frame, scale_alpha(self.scanlines_and_brackets, hud_fade))
                self._draw_cctv_topleft_hud(frame, local_t, alpha_scale=hud_fade)
                frame = Image.alpha_composite(frame, scale_alpha(self.hud_dossier, hud_fade))

            # Tilted distressed crimson stamp: BREACH CONFIRMED punches onto upper-right at bt = 0.15s
            if bt >= 0.14 and hud_fade > 0.02:
                st_p = clamp((bt - 0.14) / 0.15, 0.0, 1.0)
                st_scale = lerp(1.52, 1.0, smoothstep(st_p))
                stamp = self.breach_stamp
                if abs(st_scale - 1.0) > 0.01:
                    stamp = stamp.resize(
                        (max(1, int(round(stamp.width * st_scale))), max(1, int(round(stamp.height * st_scale)))),
                        Image.Resampling.BILINEAR,
                    )
                if hud_fade < 0.99:
                    stamp = scale_alpha(stamp, hud_fade)
                # Center cleanly in upper-right below dossier HUD (y=78..214) -> center (748, 362)
                sx = int(748 - stamp.width // 2)
                sy = int(362 - stamp.height // 2)
                frame.alpha_composite(stamp, (sx, sy))

            return frame

        # ---------------------------------------------------------------
        # PHASE C (4.4 - 7.2s): Original GLOOMCAGE Title Card + Unique Hook
        # ---------------------------------------------------------------
        ct = local_t - self.phase_b_end
        cdur = max(0.01, scene_dur - self.phase_b_end)
        cu = clamp(ct / cdur, 0.0, 1.0)

        # Clean creeping zoom + micro punch-in right on Phase C transition
        zoom = lerp(1.03, 1.085, cu)
        shake_d = max(0.0, 1.0 - ct / 0.28)
        shx = math.sin(ct * 62.0) * 10.0 * shake_d
        shy = math.cos(ct * 50.0) * 8.0 * shake_d
        frame = ken_burns_crop(self.title_art, self.w, self.h, zoom=zoom, focus_x=0.50, focus_y=0.47, shake_x=shx, shake_y=shy).convert("RGBA")

        # Subtle crimson aura pulse
        pulse = 0.06 + 0.05 * math.sin(ct * 4.5) + 0.18 * max(0.0, 1.0 - ct / 0.16)
        frame = Image.alpha_composite(frame, Image.new("RGBA", (self.w, self.h), (245, 22, 28, int(clamp(pulse * 210, 0, 95)))))

        # Parted dark riveted steel gate edges framing far left & right (distinct GLOOMCAGE silhouette!)
        frame = Image.alpha_composite(frame, self.title_parted_gates)

        # Smooth snappy reveal of Title Card typography (GLOOMCAGE + CAGE #01 · NORTHERN MINNESOTA + WENDIGO + NEVER WHISTLE AT NIGHT)
        ov_alpha = smoothstep(ct / 0.20)
        if ov_alpha >= 0.99:
            frame = Image.alpha_composite(frame, self.title_overlay)
        else:
            frame = Image.alpha_composite(frame, scale_alpha(self.title_overlay, ov_alpha))
        return frame


class FastCageBreachIntro(IronCageBreachIntro):
    """
    High-Retention 1.5s 'Fast Cage Breach' Intro + Snappy Title Card (Ep02+):
      0.00-1.50s (Instant Scroll-Stopper):
        - Frame 0 IMMEDIATELY reveals the monster bursting through broken bars behind semi-open
          rattling outer steel gates + blinking REC CCTV HUD + CAGE dossier!
        - At 0.55-1.30s, the outer iron gate frame slams violently outward with flying sparks,
          crimson alarm pulse, and slams the distressed red stamp (e.g. CAGE #02 BREACHED)!
      1.50-4.30s (Ultra-Snappy Title Card):
        - Explosive full view of monster art framed by parted steel gate edges + glowing crimson
          GLOOMCAGE header + CAGE badge + bold Entity Name & Rule Subtitle (zero caption collision!).
    """

    def __init__(
        self,
        manifest: Dict[str, Any],
        title_art: Image.Image,
        title_overlay: Image.Image,
        w: int,
        h: int,
    ):
        self.w = w
        self.h = h
        self.manifest = manifest
        self.title_art = title_art
        self.title_overlay = title_overlay

        intro_cfg = manifest.get("intro", {})
        self.cage_num = str(manifest.get("cage_number", "02")).lstrip("#")
        self.location_tag = str(manifest.get("location_tag", "ARIZONA DESERT")).upper()
        self.coordinates = str(manifest.get("coordinates", "36.1°N · ARIZONA")).upper()
        self.threat_level = str(manifest.get("threat_level", "EXTREME")).upper()
        self.channel = str(manifest.get("channel", "GLOOMCAGE")).upper()

        self.slam_start = float(intro_cfg.get("slam_start", 0.55))
        self.slam_end = float(intro_cfg.get("slam_end", 1.30))
        self.phase_breach_end = float(intro_cfg.get("phase_breach_end", 1.50))
        # Expose phase_a_end / phase_b_end aliases for shared HUD helpers
        self.phase_a_end = 0.0
        self.phase_b_end = self.phase_breach_end

        t_str = str(intro_cfg.get("cctv_start_time", "03:14:00"))
        parts = [int(p) for p in t_str.split(":") if p.isdigit()]
        self.base_sec = (parts[0] * 3600 + parts[1] * 60 + parts[2]) if len(parts) == 3 else (3 * 3600 + 14 * 60)
        self.cctv_ampm = str(intro_cfg.get("cctv_ampm", "AM")).upper()

        # Precompute heavy sliding iron cage gates + parted framing overlay
        self.left_gate, self.right_gate = _build_iron_cage_gate_halves(w, h)
        self.max_gate_offset = (w // 2) - 72
        self.semi_open_offset = int(intro_cfg.get("semi_open_offset", 172))
        self.title_parted_gates = self._build_parted_gates_frame()

        # Precompute CCTV scanlines + 4-corner brackets + top-right dossier + distressed CAGE #XX BREACHED stamp
        self.scanlines_and_brackets = self._build_scanlines_and_brackets()
        self.hud_dossier = self._build_hud_dossier()
        stamp_text = str(intro_cfg.get("stamp_text", f"CAGE #{self.cage_num} BREACHED"))
        self.breach_stamp = self._build_breach_stamp(stamp_text=stamp_text)

        self.vignette_cell = make_vignette_mask(w, h, strength=0.60, power=2.0)
        self.vignette_crimson = make_vignette_mask(w, h, strength=0.76, power=1.45, color=(235, 16, 24))

        self.font_rec = load_font(34, "mono")
        self.font_cam = load_font(26, "mono")

    def render(self, local_t: float, scene_dur: float) -> Image.Image:
        # ---------------------------------------------------------------
        # PHASE 1 (0.00 - 1.50s): Instant Monster Reveal + Fast Gate Breach
        # ---------------------------------------------------------------
        if local_t < self.phase_breach_end:
            u = clamp(local_t / max(0.01, self.phase_breach_end), 0.0, 1.0)
            if local_t < self.slam_start:
                # Semi-open rattling gates with violent cage tremor right from Frame 0!
                ru = local_t / max(0.01, self.slam_start)
                zoom = lerp(1.06, 1.13, ru)
                rattle_x = math.sin(local_t * 78.0) * (10.0 + 10.0 * ru)
                rattle_y = math.cos(local_t * 64.0) * (7.0 + 7.0 * ru)
                gate_jitter = int(round(math.sin(local_t * 92.0) * (10.0 + 9.0 * ru)))
                offset = max(120, self.semi_open_offset + gate_jitter)
                shx, shy = rattle_x, rattle_y
            else:
                # 0.55..1.30s: Outer iron gates SLAM violently outward!
                st = local_t - self.slam_start
                sdur = max(0.01, self.slam_end - self.slam_start)
                sp = clamp(st / sdur, 0.0, 1.0)
                eased = 1.0 - (1.0 - sp) ** 2.4
                offset = int(round(lerp(self.semi_open_offset, self.max_gate_offset, eased)))
                zoom = lerp(1.15, 1.03, smoothstep(min(1.0, st / 0.65)))
                decay = max(0.0, 1.0 - st / 0.68)
                shx = math.sin(st * 74.0) * 22.0 * decay
                shy = math.cos(st * 58.0) * 16.0 * decay

            frame = ken_burns_crop(
                self.title_art,
                self.w,
                self.h,
                zoom=zoom,
                focus_x=0.50,
                focus_y=0.45,
                shake_x=shx,
                shake_y=shy,
            ).convert("RGBA")

            # Brief crimson impact shockwave flash right as gates slam outward (0.55..0.78s)
            if self.slam_start <= local_t < self.slam_start + 0.24:
                fa = int(155 * (1.0 - (local_t - self.slam_start) / 0.24))
                frame = Image.alpha_composite(frame, Image.new("RGBA", (self.w, self.h), (255, 20, 26, fa)))

            # Composite outer rattling/slamming steel gate halves (leaving center wide open for monster!)
            frame.alpha_composite(self.left_gate, (-offset, 0))
            frame.alpha_composite(self.right_gate, (self.w // 2 + offset, 0))

            # Flying glowing metallic sparks along rattling bars (0.15..0.55s) and rail tracks during slam (0.55..1.35s)
            if local_t >= 0.15 and local_t < 1.38:
                sp_a = 0.88 if local_t < self.slam_start else clamp(1.0 - (local_t - self.slam_start) / 0.82, 0.0, 1.0)
                sparks_glow = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                sparks_core = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                sg = ImageDraw.Draw(sparks_glow)
                sc = ImageDraw.Draw(sparks_core)
                rng_s = np.random.default_rng(int(local_t * 30) + 202)
                left_edge = self.w // 2 - offset
                right_edge = self.w // 2 + offset
                for edge_x in (left_edge, right_edge):
                    for rail_y in (248, 955, 1675):
                        sg.ellipse([edge_x - 28, rail_y - 28, edge_x + 28, rail_y + 28], fill=(255, 145, 35, int(175 * sp_a)))
                        for _ in range(7):
                            ang = rng_s.uniform(0, 2.0 * math.pi)
                            dist0 = rng_s.uniform(6, 22)
                            dist1 = dist0 + rng_s.uniform(22, 68)
                            p0 = (edge_x + int(math.cos(ang) * dist0), rail_y + int(math.sin(ang) * dist0))
                            p1 = (edge_x + int(math.cos(ang) * dist1), rail_y + int(math.sin(ang) * dist1))
                            sg.line([p0, p1], fill=(255, 155, 40, int(215 * sp_a)), width=6)
                            sc.line([p0, p1], fill=(255, 246, 200, int(245 * sp_a)), width=2)
                frame = Image.alpha_composite(frame, fast_blur(sparks_glow, 8.0))
                frame = Image.alpha_composite(frame, sparks_core)

            # Crimson alarm pulse vignette
            alarm = 0.24 + 0.52 * (math.sin(local_t * 14.0) ** 2)
            frame = Image.alpha_composite(frame, scale_alpha(self.vignette_crimson, alarm))
            frame = Image.alpha_composite(frame, self.vignette_cell)

            # CCTV HUD & stamp fade smoothly out in final 0.18s before Title Card
            hud_fade = 1.0 if local_t < self.phase_breach_end - 0.18 else clamp((self.phase_breach_end - local_t) / 0.18, 0.0, 1.0)
            if hud_fade > 0.02:
                frame = Image.alpha_composite(frame, scale_alpha(self.scanlines_and_brackets, hud_fade))
                self._draw_cctv_topleft_hud(frame, local_t, alpha_scale=hud_fade)
                frame = Image.alpha_composite(frame, scale_alpha(self.hud_dossier, hud_fade))

            # Slam distressed crimson stamp: CAGE #02 BREACHED at 0.62s!
            stamp_at = self.slam_start + 0.07
            if local_t >= stamp_at and hud_fade > 0.02:
                st_p = clamp((local_t - stamp_at) / 0.13, 0.0, 1.0)
                st_scale = lerp(1.58, 1.0, smoothstep(st_p))
                stamp = self.breach_stamp
                if abs(st_scale - 1.0) > 0.01:
                    stamp = stamp.resize(
                        (max(1, int(round(stamp.width * st_scale))), max(1, int(round(stamp.height * st_scale)))),
                        Image.Resampling.BILINEAR,
                    )
                if hud_fade < 0.99:
                    stamp = scale_alpha(stamp, hud_fade)
                # Position cleanly in upper-right clear of dossier (y=78..214) & monster face
                sx = int(735 - stamp.width // 2)
                sy = int(342 - stamp.height // 2)
                frame.alpha_composite(stamp, (sx, sy))

            return frame

        # ---------------------------------------------------------------
        # PHASE 2 (1.50 - 4.30s): Ultra-Snappy GLOOMCAGE Title Card
        # ---------------------------------------------------------------
        ct = local_t - self.phase_breach_end
        cdur = max(0.01, scene_dur - self.phase_breach_end)
        cu = clamp(ct / cdur, 0.0, 1.0)

        zoom = lerp(1.03, 1.095, cu)
        shake_d = max(0.0, 1.0 - ct / 0.24)
        shx = math.sin(ct * 66.0) * 12.0 * shake_d
        shy = math.cos(ct * 54.0) * 9.0 * shake_d
        frame = ken_burns_crop(
            self.title_art,
            self.w,
            self.h,
            zoom=zoom,
            focus_x=0.50,
            focus_y=0.45,
            shake_x=shx,
            shake_y=shy,
        ).convert("RGBA")

        pulse = 0.06 + 0.05 * math.sin(ct * 5.0) + 0.20 * max(0.0, 1.0 - ct / 0.15)
        frame = Image.alpha_composite(frame, Image.new("RGBA", (self.w, self.h), (245, 22, 28, int(clamp(pulse * 215, 0, 100)))))
        frame = Image.alpha_composite(frame, self.title_parted_gates)

        ov_alpha = smoothstep(ct / 0.16)
        if ov_alpha >= 0.99:
            frame = Image.alpha_composite(frame, self.title_overlay)
        else:
            frame = Image.alpha_composite(frame, scale_alpha(self.title_overlay, ov_alpha))
        return frame


# ---------------------------------------------------------------------------
# Dynamic Rapid-Cut Visual Grading & Atmospheric Horror Overlays (Ep02+)
# ---------------------------------------------------------------------------

def _generate_desert_dust(count: int, w: int, h: int, seed: int = 207) -> np.ndarray:
    """Drifting warm moonlit Arizona desert dust & dry wind grit particles."""
    rng = np.random.default_rng(seed)
    data = np.zeros((count, 6), dtype=np.float32)
    data[:, 0] = rng.uniform(0, w, count)
    data[:, 1] = rng.uniform(0, h, count)
    data[:, 2] = rng.uniform(42, 135, count)     # wind drifting rightward
    data[:, 3] = rng.uniform(-22, 28, count)     # subtle vertical swirl
    data[:, 4] = rng.uniform(1.4, 3.8, count)
    data[:, 5] = rng.uniform(55, 145, count)
    return data


def _draw_desert_dust(frame: Image.Image, particles: np.ndarray, t: float, speed_scale: float = 1.0, warm: bool = True) -> None:
    w, h = frame.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    eff_t = t * speed_scale
    col_rgb = (232, 206, 168) if warm else (196, 214, 232)
    for p in particles:
        x = (p[0] + p[2] * eff_t) % w
        y = (p[1] + p[3] * eff_t + math.sin(eff_t * 1.9 + p[0] * 0.015) * 18.0) % h
        r = p[4]
        a = int(p[5] * (0.65 + 0.35 * math.sin(eff_t * 2.4 + p[1] * 0.03)))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(col_rgb[0], col_rgb[1], col_rgb[2], max(0, a)))
    frame.alpha_composite(overlay)


def _apply_scene_grade(img: Image.Image, grade: str) -> Image.Image:
    """Precompute stylized horror color grades on overscan scene images (runs once at init)."""
    g = (grade or "none").lower()
    if g == "none":
        return img
    arr = np.array(img.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    if g == "nocturnal_indigo_eyes":
        # Re-grade red cage burst into nocturnal Arizona desert indigo-black while strictly isolating ONLY the two glowing eyes!
        lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        dist_l = np.sqrt((xx - w * 0.520) ** 2 + (yy - h * 0.302) ** 2)
        dist_r = np.sqrt((xx - w * 0.604) ** 2 + (yy - h * 0.310) ** 2)
        eye_circles = (dist_l < w * 0.017) | (dist_r < w * 0.017)
        is_eye = eye_circles & (lum > 180)
        # Suppress ALL bright crimson background glow everywhere outside the eye sockets -> deep midnight desert indigo-slate
        red_excess = np.maximum(0.0, arr[:, :, 0] - np.maximum(arr[:, :, 1], arr[:, :, 2]))
        is_red_bg = (~eye_circles) & (red_excess > 26)
        out = np.stack([
            np.clip(arr[:, :, 0] * 0.60, 0, 255),
            np.clip(arr[:, :, 1] * 0.76 + 4, 0, 255),
            np.clip(arr[:, :, 2] * 1.16 + 18, 0, 255),
        ], axis=-1)
        out[is_red_bg, 0] = np.clip(lum[is_red_bg] * 0.14, 4, 34)
        out[is_red_bg, 1] = np.clip(lum[is_red_bg] * 0.22 + 5, 8, 52)
        out[is_red_bg, 2] = np.clip(lum[is_red_bg] * 0.44 + 14, 16, 102)
        # High contrast desert moonlight crunch
        out = np.clip((out - 46.0) * 1.24 + 38.0, 0, 255)
        # Intensify strictly the two glowing pale-yellow predator eyes!
        out[is_eye, 0] = 255.0
        out[is_eye, 1] = 248.0
        out[is_eye, 2] = 150.0
        res = Image.fromarray(out.astype(np.uint8), "RGB").convert("RGBA")
        eg = np.zeros((h, w, 4), dtype=np.uint8)
        eg[is_eye, 0] = 255
        eg[is_eye, 1] = 238
        eg[is_eye, 2] = 115
        eg[is_eye, 3] = 230
        res = Image.alpha_composite(res, fast_blur(Image.fromarray(eg, "RGBA"), 14.0))
        return res.convert("RGB")

    if g == "dark_panic_door":
        # Darkened high-contrast interior sprint/door-lock mood (pitch-black glass hides dog so Cut 11 stays a 100% surprise!)
        out = arr * np.array([0.62, 0.60, 0.66], dtype=np.float32)[None, None, :]
        # Crush exterior glass panes to pitch-black midnight shadow so zero dog eyes show during Cut 9
        in_glass = (xx > w * 0.22) & (xx < w * 0.79) & (yy > h * 0.13) & (yy < h * 0.84)
        out[in_glass] *= 0.02
        out = np.clip((out - 10.0) * 1.16 + 4.0, 0, 255)
        return Image.fromarray(out.astype(np.uint8), "RGB")

    if g == "dim_ranch_night":
        # Deepened midnight shadows keeping warm amber porch doorway glowing in pitch darkness
        warmth = np.clip((arr[:, :, 0] - arr[:, :, 2] - 25.0) / 90.0, 0.0, 1.0)[:, :, None]
        dark = arr * np.array([0.48, 0.56, 0.74], dtype=np.float32)[None, None, :] - 10.0
        lit = arr * np.array([1.14, 0.96, 0.78], dtype=np.float32)[None, None, :]
        out = np.clip(dark * (1.0 - warmth * 0.78) + lit * (warmth * 0.78), 0, 255)
        return Image.fromarray(out.astype(np.uint8), "RGB")

    return img


def _ease_val(u: float, mode: str) -> float:
    u = clamp(u, 0.0, 1.0)
    if mode == "smoothstep":
        return smoothstep(u)
    if mode == "ease_out":
        return 1.0 - (1.0 - u) ** 2.3
    if mode == "ease_in":
        return u ** 2.0
    if mode == "whip_in":
        # Fast aggressive whip snap in first 32% of cut, then tense creeping drift
        if u < 0.32:
            return 0.78 * (1.0 - (1.0 - u / 0.32) ** 2.8)
        return 0.78 + 0.22 * ((u - 0.32) / 0.68)
    return u


def _project_art_point(
    ax: float,
    ay: float,
    norm_box: Tuple[float, float, float, float],
    out_w: int,
    out_h: int,
) -> Tuple[float, float]:
    nx0, ny0, ncw, nch = norm_box
    sx = ((ax - nx0) / max(1e-5, ncw)) * out_w
    sy = ((ay - ny0) / max(1e-5, nch)) * out_h
    return sx, sy


def _draw_tracked_eye_glow(
    frame: Image.Image,
    eye_points: List[Tuple[float, float]],
    norm_box: Tuple[float, float, float, float],
    t: float,
    color: Tuple[int, int, int] = (255, 242, 130),
    radius: float = 28.0,
    intensity: float = 0.85,
) -> Image.Image:
    w, h = frame.size
    zoom_scale = 1.0 / max(0.25, norm_box[2])
    pulse = 0.82 + 0.18 * math.sin(t * 7.5)
    halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    core = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(core)
    r_h = radius * zoom_scale * (0.9 + 0.12 * pulse)
    r_c = max(4.0, r_h * 0.28)
    any_visible = False
    for ax, ay in eye_points:
        sx, sy = _project_art_point(ax, ay, norm_box, w, h)
        if -r_h <= sx <= w + r_h and -r_h <= sy <= h + r_h:
            any_visible = True
            hd.ellipse([sx - r_h, sy - r_h, sx + r_h, sy + r_h], fill=(color[0], color[1], color[2], int(clamp(165 * intensity * pulse, 0, 235))))
            cd.ellipse([sx - r_c, sy - r_c, sx + r_c, sy + r_c], fill=(255, 255, 230, int(clamp(205 * intensity * pulse, 0, 245))))
    if not any_visible:
        return frame
    frame = Image.alpha_composite(frame, fast_blur(halo, max(8.0, r_h * 0.55)))
    frame = Image.alpha_composite(frame, core.filter(ImageFilter.GaussianBlur(2.0)))
    return frame


def _draw_flashlight_flicker(
    frame: Image.Image,
    norm_box: Tuple[float, float, float, float],
    t: float,
) -> Image.Image:
    """Subtle volumetric flashlight beam pulse & electric flicker for porch scene."""
    w, h = frame.size
    flicker = 0.55 + 0.45 * math.sin(t * 15.0) * math.cos(t * 6.7)
    # Brief spooky electrical dip right around t=1.6s and t=3.1s
    if abs(t - 1.65) < 0.08 or abs(t - 3.05) < 0.06:
        flicker *= 0.15
    ox, oy = _project_art_point(0.48, 0.47, norm_box, w, h)
    tx1, ty1 = _project_art_point(1.02, 0.27, norm_box, w, h)
    tx2, ty2 = _project_art_point(1.02, 0.62, norm_box, w, h)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a = int(clamp(32 * flicker, 0, 52))
    d.polygon([(ox, oy - 16), (tx1, ty1), (tx2, ty2), (ox, oy + 18)], fill=(255, 244, 205, a))
    # Bright lens bloom
    d.ellipse([ox - 46, oy - 46, ox + 46, oy + 46], fill=(255, 248, 215, int(clamp(68 * flicker, 0, 95))))
    return Image.alpha_composite(frame, fast_blur(ov, 26.0))


def _draw_door_slam_sweep(frame: Image.Image, u: float, t: float) -> Image.Image:
    """Dramatic dark wooden door-edge slam wipe + metallic deadbolt lock glint flash (Cut 9)."""
    w, h = frame.size
    # Rapid door edge slamming across right-to-left during u = 0.25..0.52
    if 0.22 <= u <= 0.55:
        su = clamp((u - 0.22) / 0.30, 0.0, 1.0)
        edge_x = int(lerp(w + 80, -40, su ** 1.7))
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        d.rectangle([edge_x, 0, edge_x + 260, h], fill=(10, 8, 8, 215))
        frame = Image.alpha_composite(frame, fast_blur(ov, 14.0))
    # Metallic deadbolt lock spark glint near brass lockplate around u = 0.72..0.88
    if 0.70 <= u <= 0.90:
        sp = 1.0 - abs(u - 0.79) / 0.10
        sp = clamp(sp, 0.0, 1.0)
        if sp > 0.05:
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            sx, sy = int(w * 0.42), int(h * 0.53)
            r = int(58 * sp)
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 232, 165, int(195 * sp)))
            for ang in (0.2, 1.1, 2.3, 3.4, 4.6, 5.6):
                d.line(
                    [(sx, sy), (sx + int(math.cos(ang) * 115 * sp), sy + int(math.sin(ang) * 115 * sp))],
                    fill=(255, 244, 198, int(235 * sp)),
                    width=4,
                )
            frame = Image.alpha_composite(frame, ov.filter(ImageFilter.GaussianBlur(2)))
    return frame


# ---------------------------------------------------------------------------
# Title Card & Episode Cover Compositor (Phase C + Thumbnail)
# ---------------------------------------------------------------------------

def build_title_typography_overlay(w: int, h: int, monster_name: str, subtitle: str, header_layer: Image.Image) -> Image.Image:
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # Clean deep dark gradient behind lower third (covers title card + Phase C caption zone cleanly!)
    grad_h = 780
    grad = np.zeros((grad_h, w, 4), dtype=np.uint8)
    ys = np.linspace(0.0, 1.0, grad_h)[:, None]
    grad[:, :, 3] = np.clip((ys ** 1.35) * 248, 0, 255).astype(np.uint8)
    ov.paste(Image.fromarray(grad, "RGBA"), (0, h - grad_h))
    ov = Image.alpha_composite(ov, header_layer)

    # Huge bold uppercase monster name (WENDIGO) positioned cleanly above Phase C caption zone (y=1652)
    name = monster_name.upper().strip()
    size = 186
    font_main = load_font(size, "impact")
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    while size > 96:
        bb = tmp.textbbox((0, 0), name, font=font_main, stroke_width=12)
        if bb[2] - bb[0] <= int(w * 0.80):
            break
        size -= 6
        font_main = load_font(size, "impact")

    bb = tmp.textbbox((0, 0), name, font=font_main, stroke_width=12)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (w - tw) // 2 - bb[0]
    ty = 1272 - bb[1]

    # Outer crimson neon glow behind WENDIGO
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.text((tx, ty), name, font=font_main, fill=(255, 22, 28, 255), stroke_width=22, stroke_fill=(210, 0, 16, 255))
    ov = Image.alpha_composite(ov, glow.filter(ImageFilter.GaussianBlur(24)))
    ov = Image.alpha_composite(ov, glow.filter(ImageFilter.GaussianBlur(8)))

    # Heavy black drop shadow
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.text((tx + 8, ty + 12), name, font=font_main, fill=(0, 0, 0, 245), stroke_width=14, stroke_fill=(0, 0, 0, 245))
    ov = Image.alpha_composite(ov, sh.filter(ImageFilter.GaussianBlur(5)))

    # Crisp white fill + heavy black comic outline + subtle crimson bottom accent
    fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    fd.text((tx, ty), name, font=font_main, fill=(255, 255, 255, 255), stroke_width=11, stroke_fill=(10, 4, 6, 255))
    # Subtle blood-red gradient tint across bottom 35% of the white letters
    fg_arr = np.array(fg)
    y_bot_start = ty + bb[1] + int(th * 0.62)
    y_bot_end = ty + bb[1] + th
    for y in range(max(0, y_bot_start), min(h, y_bot_end)):
        frac = (y - y_bot_start) / max(1, (y_bot_end - y_bot_start))
        row = fg_arr[y]
        is_white = (row[:, 0] > 210) & (row[:, 1] > 210) & (row[:, 2] > 210) & (row[:, 3] > 200)
        row[is_white, 1] = np.clip(row[is_white, 1] * (1.0 - 0.68 * frac), 45, 255).astype(np.uint8)
        row[is_white, 2] = np.clip(row[is_white, 2] * (1.0 - 0.72 * frac), 45, 255).astype(np.uint8)
    ov = Image.alpha_composite(ov, Image.fromarray(fg_arr, "RGBA"))

    # Clean spaced subtitle directly underneath: NEVER WHISTLE AT NIGHT (bottom ~1512 -> 140px clear gap above Phase C captions!)
    sub = subtitle.upper().strip()
    sub_size = 40
    font_sub = load_font(sub_size, "black")
    sub_y = ty + bb[1] + th + 30

    sub_glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sgd = ImageDraw.Draw(sub_glow)
    draw_tracked_text(sgd, w // 2, sub_y, sub, font_sub, (255, 36, 40, 210), tracking=6, stroke_width=9, stroke_fill=(190, 0, 15, 210))
    ov = Image.alpha_composite(ov, sub_glow.filter(ImageFilter.GaussianBlur(10)))

    sub_fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sfd = ImageDraw.Draw(sub_fg)
    draw_tracked_text(sfd, w // 2 + 3, sub_y + 5, sub, font_sub, (0, 0, 0, 230), tracking=6, stroke_width=6, stroke_fill=(0, 0, 0, 230))
    draw_tracked_text(sfd, w // 2, sub_y, sub, font_sub, (246, 248, 252, 255), tracking=6, stroke_width=6, stroke_fill=(12, 8, 10, 255))
    ov = Image.alpha_composite(ov, sub_fg)

    return ov


# ---------------------------------------------------------------------------
# Master Episode Renderer
# ---------------------------------------------------------------------------

class GloomcageRenderer:
    def __init__(self, manifest: Dict[str, Any], manifest_dir: str):
        self.manifest = manifest
        self.manifest_dir = manifest_dir
        self.w = int(manifest["video"]["width"])
        self.h = int(manifest["video"]["height"])
        self.fps = int(manifest["video"]["fps"])
        self.crf = int(manifest["video"].get("crf", 20))
        self.assets_dir = self._resolve_path(manifest["assets_dir"])
        self.output_dir = self._resolve_path(manifest["output_dir"])
        os.makedirs(self.output_dir, exist_ok=True)

        self.header_layer = make_gloomcage_header_layer(
            self.w,
            self.h,
            title=manifest.get("channel", "GLOOMCAGE"),
            cage_number=manifest.get("cage_number"),
            location_tag=manifest.get("location_tag"),
        )
        self.vignette_std = make_vignette_mask(self.w, self.h, strength=0.62, power=2.0)
        self.vignette_heavy = make_vignette_mask(self.w, self.h, strength=0.82, power=1.7)
        self.vignette_crimson = make_vignette_mask(self.w, self.h, strength=0.68, power=1.55, color=(215, 14, 20))
        self.snow_particles = _generate_snow_particles(95, self.w, self.h, seed=101)
        self.dust_particles = _generate_desert_dust(85, self.w, self.h, seed=207)
        self.caption_renderer = CaptionRenderer(self.w, self.h, y_ratio=0.79)
        self.dynamic_cache: Dict[Tuple[str, str], Image.Image] = {}

        # Prebuilt soft warm fireplace glow layer for Scene 9 (avoids per-frame GaussianBlur(75)!)
        fl = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        fd = ImageDraw.Draw(fl)
        fd.ellipse([self.w - 300, 560, self.w + 350, 1620], fill=(255, 128, 38, 62))
        self.fireplace_glow = fast_blur(fl, 72.0)

        # Load & precompute all visual assets once for blazing-fast frame rendering
        self._preload_assets()

    def _resolve_path(self, p: str) -> str:
        if os.path.isabs(p):
            return p
        return os.path.normpath(os.path.join(self.manifest_dir, p))

    def _load_asset(self, filename: str) -> Image.Image:
        return Image.open(os.path.join(self.assets_dir, filename)).convert("RGB")

    def _preload_assets(self) -> None:
        assets_cfg = self.manifest.get("assets", {})
        intro_cfg = self.manifest.get("intro", {})
        scene_types = {sc["type"] for sc in self.manifest.get("scenes", [])}
        intro_mode = str(self.manifest.get("intro_mode", "iron_cage_cctv_breach")).lower()

        title_file = assets_cfg.get("title_burst", "title_wendigo_burst.jpg")
        entity_name = self.manifest.get("entity_name", self.manifest.get("monster_name", "WENDIGO"))
        rule_subtitle = self.manifest.get("rule_subtitle", self.manifest.get("subtitle", "NEVER WHISTLE AT NIGHT"))

        self.title_art = cover_resize(self._load_asset(title_file), int(self.w * 1.18), int(self.h * 1.18))
        self.title_overlay = build_title_typography_overlay(
            self.w, self.h, entity_name, rule_subtitle, self.header_layer
        )

        # Overscan 9:16 scene images (1.20x) so Ken Burns & macro zooms stay razor sharp
        ow, oh = int(self.w * 1.20), int(self.h * 1.20)
        dyn_w, dyn_h = int(self.w * 1.25), int(self.h * 1.25)

        # Build the configured signature intro engine (fast_cage_breach for Ep02+, iron_cage_cctv_breach for Ep01)
        if intro_mode == "fast_cage_breach" or "fast_cage_breach" in scene_types:
            self.intro_engine = FastCageBreachIntro(
                self.manifest,
                self.title_art,
                self.title_overlay,
                self.w,
                self.h,
            )
        else:
            cell_file = intro_cfg.get("cell_image", assets_cfg.get("cell_shadow", "pod_wendigo.jpg"))
            pod_wendigo_raw = self._load_asset(cell_file)
            self.intro_engine = IronCageBreachIntro(
                self.manifest,
                pod_wendigo_raw,
                self.title_art,
                self.title_overlay,
                self.w,
                self.h,
            )

        # Preload & pre-grade all assets referenced by dynamic_cut scenes (Ep02+)
        if "dynamic_cut" in scene_types:
            raw_loaded: Dict[str, Image.Image] = {}
            for sc in self.manifest.get("scenes", []):
                if sc["type"] != "dynamic_cut":
                    continue
                asset_ref = sc["asset"]
                filename = assets_cfg.get(asset_ref, asset_ref)
                grade = str(sc.get("grade", "none")).lower()
                cache_key = (filename, grade)
                if cache_key in self.dynamic_cache:
                    continue
                if filename not in raw_loaded:
                    raw_loaded[filename] = cover_resize(self._load_asset(filename), dyn_w, dyn_h)
                self.dynamic_cache[cache_key] = _apply_scene_grade(raw_loaded[filename], grade)

        # Legacy Ep01 Wendigo scene prebuilds (only loaded if manifest uses Ep01 scene types)
        ep01_types = {
            "ken_burns",
            "campfire_pan",
            "breath_push",
            "woods_eyes",
            "monster_reveal",
            "jaw_macro",
            "door_slam_bolt",
            "frosted_window_knock",
            "couch_twist",
            "window_stinger",
        }
        if not (scene_types & ep01_types):
            return

        cabin_file = assets_cfg.get("scene_01", "scene_01_cabin_snow.jpg")
        campfire_file = assets_cfg.get("scene_02", "scene_02_campfire_warning.jpg")
        whistle_file = assets_cfg.get("scene_03", "scene_03_whistle_breath.jpg")
        cell_file = intro_cfg.get("cell_image", assets_cfg.get("cell_shadow", "pod_wendigo.jpg"))

        cabin_raw = self._load_asset(cabin_file)
        campfire_raw = self._load_asset(campfire_file)
        whistle_raw = self._load_asset(whistle_file)
        pod_wendigo_raw = self._load_asset(cell_file)
        title_raw = self._load_asset(title_file)

        self.scene_cabin = cover_resize(cabin_raw, ow, oh)
        self.scene_campfire = cover_resize(campfire_raw, ow, oh)
        self.scene_whistle = cover_resize(whistle_raw, ow, oh)

        # Scene 4 (Woods Echo): Dark icy-blue crop of dense black pine wall (lower half of cabin art, excluding cabin)
        cw, ch = cabin_raw.size
        woods_crop = cabin_raw.crop((40, int(ch * 0.43), cw - 40, int(ch * 0.96)))
        woods_img = cover_resize(woods_crop, ow, oh)
        w_arr = np.array(woods_img, dtype=np.float32)
        w_arr = np.clip(w_arr * np.array([0.48, 0.64, 0.90])[None, None, :] - 8.0, 0, 255).astype(np.uint8)
        self.scene_woods = Image.fromarray(w_arr, "RGB")
        self.woods_antlers = _build_woods_antler_silhouette(pod_wendigo_raw, self.w, self.h)

        # Scene 5 (Monster Reveal): Re-graded Wendigo stepping out of dark snowy pines
        self.scene_monster = cover_resize(
            _prepare_monster_forest_reveal(pod_wendigo_raw, cabin_raw, whistle_raw, self.w, self.h), ow, oh
        )

        # Scene 6 (Extreme Close-Up Jaw): Tight macro crop centered on skull/eyes/shrieking jaw
        # In title_wendigo_burst.jpg (756x1344), eyes ~ y=358, jaw bottom ~ y=535, center x ~ 382
        jaw_crop = title_raw.crop((170, 155, 595, 910))
        jaw_img = cover_resize(jaw_crop, ow, oh)
        jaw_img = ImageEnhance.Contrast(jaw_img).enhance(1.18)
        j_arr = np.array(jaw_img, dtype=np.float32)
        # Cold-blue dark shadows + vivid blood-crimson accents
        j_arr[:, :, 0] = np.clip(j_arr[:, :, 0] * 1.04, 0, 255)
        j_arr[:, :, 1] = np.clip(j_arr[:, :, 1] * 0.88, 0, 255)
        j_arr[:, :, 2] = np.clip(j_arr[:, :, 2] * 1.06, 0, 255)
        self.scene_jaw = Image.fromarray(j_arr.astype(np.uint8), "RGB")

        # Scene 7 (Slamming & Bolting Door): Prebuilt oak door panel + icy exterior backdrop
        self.door_panel = _build_cabin_door_panel(self.w, self.h)
        ext_arr = np.array(cover_resize(cabin_raw.crop((0, 0, cw, int(ch * 0.65))), self.w, self.h), dtype=np.float32)
        ext_arr = np.clip(ext_arr * np.array([0.75, 0.95, 1.28])[None, None, :] + 18, 0, 255).astype(np.uint8)
        self.door_exterior = Image.fromarray(ext_arr, "RGB")

        # Scene 8 & 10 (Frosted Window): Frame overlay, frost glaze, bright cold moonlit snowy pines outside (excluding cabin)!
        self.window_frame, self.glass_box = _build_frosted_window_frame_overlay(self.w, self.h)
        self.frost_noise = _make_frost_texture(self.w, self.h, seed=33)
        self.window_outside_bg = cover_resize(cabin_raw.crop((0, int(ch * 0.45), cw, int(ch * 0.94))), self.w, self.h).filter(ImageFilter.GaussianBlur(7))
        # Bright crisp cold moonlit snow glow outside so pressed dark hands stand out dramatically!
        wb_arr = np.array(self.window_outside_bg, dtype=np.float32) * np.array([1.05, 1.38, 1.75])[None, None, :] + np.array([42, 68, 96])[None, None, :]
        self.window_outside_bg = Image.fromarray(np.clip(wb_arr, 0, 255).astype(np.uint8), "RGB")

        # Scene 10 Wendigo pressed directly behind frosted glass panes!
        # Frame tightly so BOTH glowing eyes sit cleanly ABOVE the horizontal muntin bar and the gaping fanged grin sits right BELOW it!
        gx0, gy0, gx1, gy1 = self.glass_box
        gw, gh = gx1 - gx0, gy1 - gy0
        stinger_face = title_raw.crop((145, 200, 615, 795))
        stinger_face = cover_resize(stinger_face, gw, gh)
        # Re-grade ALL red/orange pod glow behind Wendigo into cold icy nocturnal forest blue-black, while keeping BOTH eyes blazing!
        sf_arr = np.array(stinger_face, dtype=np.float32)
        yy_s, xx_s = np.mgrid[0:gh, 0:gw].astype(np.float32)
        # Tight circular protection strictly around left & right eye sockets (eliminates orange pod patch behind skull!)
        dist_l = np.sqrt((xx_s - gw * 0.425) ** 2 + (yy_s - gh * 0.305) ** 2)
        dist_r = np.sqrt((xx_s - gw * 0.578) ** 2 + (yy_s - gh * 0.300) ** 2)
        eye_circles = (dist_l < gw * 0.068) | (dist_r < gw * 0.068)
        is_bright_eye = eye_circles & (sf_arr[:, :, 0] > 165) & (sf_arr[:, :, 0] - sf_arr[:, :, 2] > 45)
        # Industrial red/orange pod glow pixels outside the eyes -> cold midnight snowy forest blue-black!
        is_red_bg = (~eye_circles) & (sf_arr[:, :, 0] - sf_arr[:, :, 2] > 32)
        lum_s = 0.299 * sf_arr[:, :, 0] + 0.587 * sf_arr[:, :, 1] + 0.114 * sf_arr[:, :, 2]

        sf_cold = np.stack([
            np.clip(sf_arr[:, :, 0] * 0.78 + 10, 0, 255),
            np.clip(sf_arr[:, :, 1] * 0.88 + 16, 0, 255),
            np.clip(sf_arr[:, :, 2] * 1.15 + 24, 0, 255),
        ], axis=-1)
        sf_cold[is_red_bg, 0] = np.clip(lum_s[is_red_bg] * 0.18, 4, 42)
        sf_cold[is_red_bg, 1] = np.clip(lum_s[is_red_bg] * 0.32 + 6, 8, 74)
        sf_cold[is_red_bg, 2] = np.clip(lum_s[is_red_bg] * 0.54 + 16, 16, 122)
        # Boost glowing eyes blazing crimson-amber piercing right through the frosty glass!
        sf_cold[is_bright_eye, 0] = 255.0
        sf_cold[is_bright_eye, 1] = np.clip(sf_arr[is_bright_eye, 1] * 0.78, 85, 225)
        sf_cold[is_bright_eye, 2] = 25.0

        stinger_panel = Image.fromarray(sf_cold.astype(np.uint8), "RGB")
        stinger_blurred = stinger_panel.filter(ImageFilter.GaussianBlur(2.4))
        self.stinger_behind_glass = Image.blend(stinger_panel, stinger_blurred, 0.26)

        # Prebuild crystalline frost glaze RGBA overlay for Scene 8 (translucent so hands clearly show!) and Scene 10
        self.frost_overlay_heavy = self._make_frost_glass_overlay(opacity=0.38, clear_center=True)
        self.frost_overlay_stinger = self._make_frost_glass_overlay(opacity=0.30, clear_center=True)

        # Scene 9 (Couch Twist): Dimly lit cabin interior with best friend fast asleep!
        couch_img = _build_sleeping_friend_couch_scene(campfire_raw, self.w, self.h)
        self.scene_couch = cover_resize(couch_img.convert("RGB"), ow, oh)

    def _make_frost_glass_overlay(self, opacity: float, clear_center: bool = False) -> Image.Image:
        gx0, gy0, gx1, gy1 = self.glass_box
        arr = np.zeros((self.h, self.w, 4), dtype=np.uint8)
        fn = self.frost_noise[gy0:gy1, gx0:gx1]
        gh, gw = fn.shape
        yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
        nx = (xx / max(1, gw - 1) - 0.5) * 2.0
        ny = (yy / max(1, gh - 1) - 0.5) * 2.0
        edge_bias = np.clip(np.sqrt(nx * nx + ny * ny) * 0.75 + 0.25, 0.0, 1.35)
        if clear_center:
            # Clearer right around Wendigo eyes & teeth in center so terror reads instantly!
            center_clear = np.clip(np.sqrt((nx * 1.1) ** 2 + ((ny + 0.08) * 1.2) ** 2) * 0.95, 0.22, 1.15)
            alpha_f = fn * edge_bias * center_clear * opacity
        else:
            alpha_f = (0.35 + 0.65 * fn) * edge_bias * opacity
        arr[gy0:gy1, gx0:gx1, 0] = 195
        arr[gy0:gy1, gx0:gx1, 1] = 228
        arr[gy0:gy1, gx0:gx1, 2] = 250
        arr[gy0:gy1, gx0:gx1, 3] = np.clip(alpha_f * 255.0, 0, 215).astype(np.uint8)
        return Image.fromarray(arr, "RGBA")

    def render_thumbnail(self, out_path: str) -> None:
        """Export crisp 1080x1920 Episode Cover PNG with parted iron gate edges + CAGE badge + GLOOMCAGE + Entity Title."""
        base = ken_burns_crop(self.title_art, self.w, self.h, zoom=1.03, focus_x=0.5, focus_y=0.47).convert("RGBA")
        # Subtle crimson aura boost
        aura = Image.new("RGBA", (self.w, self.h), (180, 12, 18, 22))
        base = Image.alpha_composite(base, aura)
        # Signature parted dark riveted iron gate edges framing far left & right
        base = Image.alpha_composite(base, self.intro_engine.title_parted_gates)
        base = Image.alpha_composite(base, self.title_overlay)
        base.convert("RGB").save(out_path, "PNG", optimize=True)

    def _caption_y_for_scene(self, sc: Dict[str, Any], local_t: float) -> Optional[int]:
        """Keep captions strictly collision-free with Title Card typography & HUD."""
        if sc["type"] == "iron_cage_cctv_breach":
            if local_t >= self.intro_engine.phase_b_end - 0.12:
                return 1652
            return 1515
        if sc["type"] == "fast_cage_breach":
            if local_t >= self.intro_engine.phase_b_end - 0.10:
                return 1658
            return 1515
        if "caption_y" in sc:
            return int(sc["caption_y"])
        return None

    def _render_dynamic_cut(self, sc: Dict[str, Any], seg: SegmentAudio, local_t: float, u: float) -> Image.Image:
        """High-retention rapid-cut director compositor with dynamic camera motion, tracked glows & atmospheric FX."""
        fx_cfg = sc.get("effects", {})
        # Sudden 0.15s blackout flash right at start of scene (e.g. Bone-Crack Transformation!)
        blackout_dur = float(fx_cfg.get("blackout_start_sec", 0.0))
        if blackout_dur > 0.0 and local_t < blackout_dur:
            return Image.new("RGBA", (self.w, self.h), (0, 0, 0, 255))

        assets_cfg = self.manifest.get("assets", {})
        filename = assets_cfg.get(sc["asset"], sc["asset"])
        grade = str(sc.get("grade", "none")).lower()
        base_img = self.dynamic_cache[(filename, grade)]

        cam = sc.get("camera", {})
        ease = str(cam.get("ease", "smoothstep"))
        eu = _ease_val(u, ease)

        z0 = float(cam.get("zoom_start", 1.02))
        z1 = float(cam.get("zoom_end", 1.14))
        if "zoom_mid" in cam:
            zm = float(cam["zoom_mid"])
            mp = float(cam.get("mid_at", 0.40))
            if u < mp:
                zoom = lerp(z0, zm, smoothstep(u / max(0.01, mp)))
            else:
                zoom = lerp(zm, z1, smoothstep((u - mp) / max(0.01, 1.0 - mp)))
        else:
            zoom = lerp(z0, z1, eu)

        fx = lerp(float(cam.get("fx_start", 0.50)), float(cam.get("fx_end", 0.50)), eu)
        fy = lerp(float(cam.get("fy_start", 0.50)), float(cam.get("fy_end", 0.50)), eu)

        # Continuous subtle handheld dread tremor
        tremor = float(cam.get("tremor", 2.0))
        shx = math.sin(local_t * 16.5) * tremor + math.cos(local_t * 27.0) * (tremor * 0.45)
        shy = math.cos(local_t * 19.0) * (tremor * 0.85)

        # Timed impact shake events (door slam, whip reveal, bone-crack, doorknob rattle, nightmare stinger)
        for ev in cam.get("shake_events", []):
            ev_t = float(ev.get("at", 0.0))
            ev_dur = float(ev.get("dur", 0.35))
            ev_amp = float(ev.get("amp", 18.0))
            ev_freq = float(ev.get("freq", 72.0))
            dt = local_t - ev_t
            if 0.0 <= dt <= ev_dur:
                decay = 1.0 - (dt / max(0.01, ev_dur))
                shx += math.sin(dt * ev_freq) * ev_amp * decay
                shy += math.cos(dt * (ev_freq * 0.84)) * ev_amp * 0.8 * decay

        cropped, norm_box = ken_burns_crop_with_box(
            base_img, self.w, self.h, zoom=zoom, focus_x=fx, focus_y=fy, shake_x=shx, shake_y=shy
        )
        frame = cropped.convert("RGBA")

        # Optional flashlight volumetric beam flicker (Cut 4)
        if fx_cfg.get("flashlight_flicker"):
            frame = _draw_flashlight_flicker(frame, norm_box, local_t)

        # Optional camera-tracked porch bulb / warm light flicker
        if fx_cfg.get("porch_bulb_glow"):
            bg = fx_cfg["porch_bulb_glow"]
            bx, by = _project_art_point(float(bg.get("x", 0.50)), float(bg.get("y", 0.38)), norm_box, self.w, self.h)
            col = tuple(bg.get("color", [255, 175, 72]))
            rad = float(bg.get("radius", 110.0)) / max(0.35, norm_box[2])
            flick = 0.65 + 0.35 * math.sin(local_t * 9.5) * math.cos(local_t * 4.3)
            a = int(clamp(float(bg.get("alpha", 52)) * flick, 0, 110))
            if -rad <= bx <= self.w + rad and -rad <= by <= self.h + rad:
                ov = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                ImageDraw.Draw(ov).ellipse([bx - rad, by - rad, bx + rad, by + rad], fill=(col[0], col[1], col[2], a))
                frame = Image.alpha_composite(frame, fast_blur(ov, max(16.0, rad * 0.45)))

        # Optional camera-tracked glowing predator / uncanny eyes!
        if fx_cfg.get("eye_glow"):
            eg = fx_cfg["eye_glow"]
            pts = [(float(p[0]), float(p[1])) for p in eg.get("points", [])]
            start_u = float(eg.get("start_u", 0.0))
            if u >= start_u and pts:
                ramp = smoothstep((u - start_u) / max(0.05, float(eg.get("ramp_u", 0.18))))
                col = tuple(eg.get("color", [255, 242, 130]))
                frame = _draw_tracked_eye_glow(
                    frame,
                    pts,
                    norm_box,
                    local_t,
                    color=col,
                    radius=float(eg.get("radius", 26.0)),
                    intensity=float(eg.get("intensity", 0.85)) * ramp,
                )

        # Optional desert dust motes & warm embers
        if fx_cfg.get("desert_dust"):
            warm = bool(fx_cfg.get("dust_warm", True))
            spd = float(fx_cfg.get("dust_speed", 1.0))
            _draw_desert_dust(frame, self.dust_particles, local_t, speed_scale=spd, warm=warm)

        if fx_cfg.get("embers"):
            _draw_embers(frame, local_t, self.w * 0.50, self.h * 0.86, count=18)

        # Optional door slam sweep + deadbolt lock glint (Cut 9)
        if fx_cfg.get("door_slam_sweep"):
            frame = _draw_door_slam_sweep(frame, u, local_t)

        # Optional rhythmic dark-crimson heartbeat pulse vignette
        if fx_cfg.get("heartbeat_pulse"):
            hb = 0.20 + 0.50 * (max(0.0, math.sin(local_t * 4.8)) ** 4)
            frame = Image.alpha_composite(frame, scale_alpha(self.vignette_crimson, hb))

        # Optional brief crimson alarm flash events (e.g. Stalker reveal sting, Final nightmare stinger!)
        for fl_ev in fx_cfg.get("red_flashes", []):
            ft = float(fl_ev.get("at", 0.0))
            fdur = float(fl_ev.get("dur", 0.22))
            fmax = float(fl_ev.get("alpha", 135))
            dt = local_t - ft
            if 0.0 <= dt <= fdur:
                fa = int(clamp(fmax * (1.0 - dt / max(0.01, fdur)), 0, 200))
                frame = Image.alpha_composite(frame, Image.new("RGBA", (self.w, self.h), (245, 18, 24, fa)))

        # Vignette
        vmode = str(fx_cfg.get("vignette", "std")).lower()
        if vmode == "heavy":
            frame = Image.alpha_composite(frame, self.vignette_heavy)
        elif vmode == "crimson_dread":
            pulse = 0.35 + 0.35 * (math.sin(local_t * 8.0) ** 2)
            frame = Image.alpha_composite(frame, scale_alpha(self.vignette_crimson, pulse))
            frame = Image.alpha_composite(frame, self.vignette_heavy)
        elif vmode != "none":
            frame = Image.alpha_composite(frame, self.vignette_std)

        return frame

    def render_scene_frame(self, sc: Dict[str, Any], seg: SegmentAudio, local_t: float) -> Image.Image:
        u = clamp(local_t / max(0.001, seg.scene_dur), 0.0, 1.0)
        stype = sc["type"]

        if stype in ("iron_cage_cctv_breach", "fast_cage_breach"):
            return self.intro_engine.render(local_t, seg.scene_dur)

        if stype == "dynamic_cut":
            return self._render_dynamic_cut(sc, seg, local_t, u)

        if stype == "title_card":
            # Dynamic punch-in burst + impact camera shake in first 0.35s, then creeping slow zoom
            if local_t < 0.28:
                p = smoothstep(local_t / 0.28)
                zoom = lerp(1.18, 1.01, p)
            else:
                zoom = lerp(1.01, 1.07, (local_t - 0.28) / max(0.01, seg.scene_dur - 0.28))
            shake_decay = max(0.0, 1.0 - local_t / 0.38)
            shx = math.sin(local_t * 68.0) * 18.0 * shake_decay
            shy = math.cos(local_t * 54.0) * 14.0 * shake_decay
            frame = ken_burns_crop(self.title_art, self.w, self.h, zoom=zoom, focus_x=0.5, focus_y=0.47, shake_x=shx, shake_y=shy).convert("RGBA")
            # Impact flash + subtle crimson glow pulse
            pulse = 0.08 + 0.06 * math.sin(local_t * 4.5) + 0.26 * max(0.0, 1.0 - local_t / 0.16)
            red = Image.new("RGBA", (self.w, self.h), (255, 24, 28, int(clamp(pulse * 220, 0, 120))))
            frame = Image.alpha_composite(frame, red)
            frame = Image.alpha_composite(frame, self.title_overlay)
            return frame

        if stype == "ken_burns":
            zoom = lerp(1.00, 1.18, u)
            fy = lerp(0.45, 0.37, u)
            frame = ken_burns_crop(self.scene_cabin, self.w, self.h, zoom=zoom, focus_x=0.50, focus_y=fy).convert("RGBA")
            # Subtle warm window glow pulse over cabin center
            glow_a = int(34 + 18 * math.sin(local_t * 3.2))
            glow = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gx, gy = int(self.w * 0.50), int(self.h * lerp(0.35, 0.37, u))
            gd.ellipse([gx - 150, gy - 110, gx + 150, gy + 110], fill=(255, 175, 70, glow_a))
            frame = Image.alpha_composite(frame, fast_blur(glow, 40.0))
            _draw_snow(frame, self.snow_particles, local_t, speed_scale=1.0)
            frame = Image.alpha_composite(frame, self.vignette_std)
            return frame

        if stype == "campfire_pan":
            zoom = lerp(1.14, 1.12, u)
            fx = lerp(0.58, 0.43, smoothstep(u))
            frame = ken_burns_crop(self.scene_campfire, self.w, self.h, zoom=zoom, focus_x=fx, focus_y=0.55).convert("RGBA")
            # Warm flickering campfire radial light
            flicker = 0.5 + 0.5 * math.sin(local_t * 11.5) * math.cos(local_t * 6.3)
            fglow = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
            fd = ImageDraw.Draw(fglow)
            fcx = int(self.w * lerp(0.43, 0.56, smoothstep(u)))
            fcy = int(self.h * 0.80)
            fd.ellipse([fcx - 320, fcy - 280, fcx + 320, fcy + 220], fill=(255, 132, 34, int(30 + 28 * flicker)))
            frame = Image.alpha_composite(frame, fast_blur(fglow, 60.0))
            _draw_embers(frame, local_t, fcx, fcy - 30, count=26)
            _draw_snow(frame, self.snow_particles[:48], local_t, speed_scale=0.65)
            frame = Image.alpha_composite(frame, self.vignette_std)
            return frame

        if stype == "breath_push":
            zoom = lerp(1.02, 1.18, u)
            fx = lerp(0.50, 0.55, u)
            fy = lerp(0.50, 0.48, u)
            frame = ken_burns_crop(self.scene_whistle, self.w, self.h, zoom=zoom, focus_x=fx, focus_y=fy).convert("RGBA")
            # Animated drifting frosty vapor puffs curling from mouth rightward
            mist = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
            md = ImageDraw.Draw(mist)
            for k in range(6):
                age = (local_t * 0.55 + k * 0.22) % 1.3
                p = age / 1.3
                mx = int(self.w * 0.60 + p * 310)
                my = int(self.h * 0.56 - math.sin(p * 3.1 + k) * 55 - p * 45)
                mr = int(28 + p * 62)
                ma = int(58 * math.sin(p * math.pi))
                md.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(210, 234, 252, ma))
            frame = Image.alpha_composite(frame, fast_blur(mist, 24.0))
            _draw_snow(frame, self.snow_particles[:55], local_t, speed_scale=0.72)
            frame = Image.alpha_composite(frame, self.vignette_std)
            return frame

        if stype == "woods_eyes":
            zoom = lerp(1.00, 1.15, u)
            frame = ken_burns_crop(self.scene_woods, self.w, self.h, zoom=zoom, focus_x=0.50, focus_y=0.45).convert("RGBA")
            # Snow decelerates to dead stillness as "The wind dies. Dead silence." plays!
            snow_travel = local_t if u < 0.25 else (seg.scene_dur * 0.25 + (local_t - seg.scene_dur * 0.25) * 0.08)
            _draw_snow(frame, self.snow_particles[:60], snow_travel, speed_scale=0.70)

            # Fade in tall antlered shadow silhouette + piercing glowing amber Wendigo eyes!
            eye_p = smoothstep((u - 0.34) / 0.42)
            if eye_p > 0.01:
                ant = scale_alpha(self.woods_antlers, eye_p * 0.94)
                frame = Image.alpha_composite(frame, ant)

                # Two piercing glowing amber Wendigo eyes!
                eyes = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                ed = ImageDraw.Draw(eyes)
                ex_c, ey_c = int(self.w * 0.50), int(self.h * 0.42)
                sep = int(31 * lerp(0.95, 1.08, u))
                # Wide eerie amber halo
                halo_r = int(36 * (0.7 + 0.3 * eye_p))
                for dx in (-sep, sep):
                    ed.ellipse([ex_c + dx - halo_r, ey_c - halo_r, ex_c + dx + halo_r, ey_c + halo_r],
                               fill=(255, 110, 15, int(195 * eye_p)))
                frame = Image.alpha_composite(frame, fast_blur(eyes, 18.0))

                # Sharp bright glowing eye cores (almond predator shape)
                cores = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                cd = ImageDraw.Draw(cores)
                for dx in (-sep, sep):
                    rx, ry = 14, int(9 * eye_p + 2)
                    cd.ellipse([ex_c + dx - rx, ey_c - ry, ex_c + dx + rx, ey_c + ry], fill=(255, 188, 45, int(255 * eye_p)))
                    cd.ellipse([ex_c + dx - 7, ey_c - max(2, ry // 2), ex_c + dx + 7, ey_c + max(2, ry // 2)], fill=(255, 248, 200, int(255 * eye_p)))
                frame = Image.alpha_composite(frame, cores.filter(ImageFilter.GaussianBlur(1.2)))

            frame = Image.alpha_composite(frame, self.vignette_heavy)
            return frame

        if stype == "monster_reveal":
            zoom = lerp(1.00, 1.15, u)
            # Subtle tense handheld dread tremor
            shx = math.sin(local_t * 14.0) * 4.5 + math.cos(local_t * 23.0) * 2.5
            shy = math.cos(local_t * 17.0) * 3.8
            frame = ken_burns_crop(self.scene_monster, self.w, self.h, zoom=zoom, focus_x=0.50, focus_y=0.45, shake_x=shx, shake_y=shy).convert("RGBA")
            # Swirling icy snow mist drifting past foreground
            mist = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
            md = ImageDraw.Draw(mist)
            for k in range(5):
                mx = int(((local_t * 95 + k * 270) % (self.w + 480)) - 240)
                my = int(self.h * (0.58 + 0.08 * math.sin(k * 1.9 + local_t)))
                md.ellipse([mx - 260, my - 110, mx + 260, my + 110], fill=(165, 210, 245, 34))
            frame = Image.alpha_composite(frame, fast_blur(mist, 40.0))
            _draw_snow(frame, self.snow_particles, local_t, speed_scale=1.15)
            frame = Image.alpha_composite(frame, self.vignette_heavy)
            return frame

        if stype == "jaw_macro":
            # Aggressive push-in + escalating micro-shake peaking on "It charges."
            zoom = lerp(1.00, 1.24, u ** 1.25)
            tremor = 4.0 + 18.0 * (u ** 1.8)
            shx = math.sin(local_t * 48.0) * tremor
            shy = math.cos(local_t * 41.0) * tremor * 0.85
            frame = ken_burns_crop(self.scene_jaw, self.w, self.h, zoom=zoom, focus_x=0.50, focus_y=0.46, shake_x=shx, shake_y=shy).convert("RGBA")
            # Animated freezing vapor billowing downward from open jaw!
            vapor = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
            vd = ImageDraw.Draw(vapor)
            for k in range(9):
                age = (local_t * 0.85 + k * 0.16) % 1.15
                p = age / 1.15
                vx = int(self.w * 0.50 + math.sin(k * 2.3 + p * 4.0) * (70 + 135 * p))
                vy = int(self.h * 0.54 + p * 520)
                vr = int(52 + p * 125)
                va = int(78 * math.sin(p * math.pi))
                vd.ellipse([vx - vr, vy - vr, vx + vr, vy + vr], fill=(190, 230, 255, va))
            frame = Image.alpha_composite(frame, fast_blur(vapor, 28.0))
            # Crimson edge dread pulse near lunge
            if u > 0.65:
                rp = (u - 0.65) / 0.35
                frame = Image.alpha_composite(frame, scale_alpha(self.vignette_crimson, rp * 0.9))
            frame = Image.alpha_composite(frame, self.vignette_heavy)
            return frame

        if stype == "door_slam_bolt":
            if u < 0.52:
                # Beat 7a: Heavy cabin door slamming shut with cold blue moonlight closing to a sliver!
                su = u / 0.52
                slam_u = 0.78
                if su < slam_u:
                    close_p = (su / slam_u) ** 1.85
                    gap_w = int(lerp(410, 14, close_p))
                    shx, shy = 0.0, 0.0
                else:
                    gap_w = 10
                    decay = max(0.0, 1.0 - (su - slam_u) / 0.22)
                    shx = math.sin((su - slam_u) * 140.0) * 26.0 * decay
                    shy = math.cos((su - slam_u) * 115.0) * 20.0 * decay

                frame = self.door_exterior.copy().convert("RGBA")
                # Perspective-narrowed swinging door panel closing toward right frame
                door_w = max(200, self.w - gap_w - 65)
                scaled_door = self.door_panel.resize((door_w, self.h), Image.Resampling.BILINEAR)
                frame.alpha_composite(scaled_door, (0, 0))
                # Right door jamb
                d = ImageDraw.Draw(frame)
                d.rectangle([self.w - 72, 0, self.w, self.h], fill=(32, 24, 18, 255), outline=(8, 8, 10, 255), width=8)
                # Icy moonlight beam leaking through gap
                beam = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
                bd = ImageDraw.Draw(beam)
                bd.rectangle([door_w - 6, 0, self.w - 68, self.h], fill=(145, 215, 255, 165))
                frame = Image.alpha_composite(frame, fast_blur(beam, 18.0))
                if abs(shx) > 1 or abs(shy) > 1:
                    frame = ImageChops.offset(frame, int(shx), int(shy))
                frame = Image.alpha_composite(frame, self.vignette_std)
                return frame
            else:
                # Beat 7b: Heavy iron deadbolt sliding horizontally into the steel latch!
                bu = (u - 0.52) / 0.48
                slide_t = smoothstep((bu - 0.14) / 0.36)
                impact = max(0.0, 1.0 - abs(bu - 0.52) / 0.12) if bu >= 0.46 else 0.0
                bolt_img = _render_deadbolt_closeup(self.w, self.h, slide_t=slide_t, impact_flash=impact)
                # Subtle push-in + impact micro-shake when bolt locks!
                shx = math.sin(bu * 160.0) * 16.0 * impact
                shy = math.cos(bu * 130.0) * 12.0 * impact
                bolt_overscan = cover_resize(bolt_img.convert("RGB"), int(self.w * 1.14), int(self.h * 1.14))
                frame = ken_burns_crop(bolt_overscan, self.w, self.h, zoom=lerp(1.02, 1.12, bu), focus_x=0.52, focus_y=0.50, shake_x=shx, shake_y=shy).convert("RGBA")
                frame = Image.alpha_composite(frame, self.vignette_std)
                return frame

        if stype == "frosted_window_knock":
            # 3 knocks synced to audio cues at u = 0.14, 0.22, 0.30
            knock_times = (0.14, 0.22, 0.30)
            press_strength = 0.18
            shake_mag = 0.0
            active_k = 0
            for ki, kt in enumerate(knock_times):
                dt = u - kt
                if -0.02 <= dt <= 0.075:
                    active_k = ki
                    pulse = math.exp(-max(0.0, dt) * 42.0) * (1.0 if dt >= 0 else max(0.0, 1.0 + dt / 0.02))
                    press_strength = max(press_strength, 0.25 + 0.75 * pulse)
                    shake_mag = max(shake_mag, 22.0 * pulse)

            frame = self.window_outside_bg.copy().convert("RGBA")
            hands = _draw_pounding_hands_silhouette(self.w, self.h, self.glass_box, press_strength, active_k)
            frame = Image.alpha_composite(frame, hands)
            frame = Image.alpha_composite(frame, self.frost_overlay_heavy)
            frame = Image.alpha_composite(frame, self.window_frame)

            # Gloved hand with yellow parka cuff rises toward the deadbolt lock in final third!
            if u > 0.56:
                reach_t = smoothstep((u - 0.56) / 0.36)
                frame = Image.alpha_composite(frame, _draw_reaching_gloved_hand(self.w, self.h, reach_t))

            # Subtle panic crimson EDGE vignette (keeps frosted icy glass crisp cold blue!)
            red_strength = clamp(0.28 + 0.55 * press_strength + 0.18 * math.sin(local_t * 7.0) ** 2, 0.0, 0.95)
            frame = Image.alpha_composite(frame, scale_alpha(self.vignette_crimson, red_strength))

            if shake_mag > 1.0:
                shx = int(math.sin(local_t * 95.0) * shake_mag)
                shy = int(math.cos(local_t * 82.0) * shake_mag * 0.8)
                frame = ImageChops.offset(frame, shx, shy)

            frame = Image.alpha_composite(frame, self.vignette_heavy)
            return frame

        if stype == "couch_twist":
            # Slow dread push-in toward sleeping best friend on cabin couch
            zoom = lerp(1.00, 1.13, u)
            frame = ken_burns_crop(self.scene_couch, self.w, self.h, zoom=zoom, focus_x=0.44, focus_y=0.56).convert("RGBA")
            # Warm subtle dying-ember fireplace flicker from right side (precomputed glow!)
            flicker = 0.5 + 0.5 * math.sin(local_t * 9.0) * math.cos(local_t * 5.2)
            frame = Image.alpha_composite(frame, scale_alpha(self.fireplace_glow, 0.45 + 0.55 * flicker))
            frame = Image.alpha_composite(frame, self.vignette_heavy)
            return frame

        if stype == "window_stinger":
            # Instant smash-cut back to frosted window: Wendigo skull & blazing eyes pressed right behind glass!
            frame = self.window_outside_bg.copy().convert("RGBA")
            gx0, gy0, gx1, gy1 = self.glass_box
            # Slight menacing press-in of the Wendigo face behind the glass
            f_zoom = lerp(1.00, 1.13, u)
            face_crop = ken_burns_crop(self.stinger_behind_glass, gx1 - gx0, gy1 - gy0, zoom=f_zoom, focus_x=0.50, focus_y=0.45)
            frame.paste(face_crop, (gx0, gy0))

            # Crystalline frost layer + animated spreading spiderweb cracks!
            frame = Image.alpha_composite(frame, self.frost_overlay_stinger)
            crack_p = smoothstep((u - 0.04) / 0.34)
            frame = Image.alpha_composite(frame, _draw_glass_cracks(self.w, self.h, self.glass_box, crack_p))
            frame = Image.alpha_composite(frame, self.window_frame)

            # Brief crimson alarm flash on smash-cut + escalating dread push-in & vibration
            if u < 0.16:
                flash_a = int(155 * (1.0 - u / 0.16))
                frame = Image.alpha_composite(frame, Image.new("RGBA", (self.w, self.h), (255, 18, 22, flash_a)))

            # Camera push-in + sharp dread vibration
            tremor = 14.0 * max(0.0, 1.0 - u / 0.22) + 5.5 * u
            shx = math.sin(local_t * 72.0) * tremor
            shy = math.cos(local_t * 64.0) * tremor
            overscan = cover_resize(frame.convert("RGB"), int(self.w * 1.18), int(self.h * 1.18))
            frame = ken_burns_crop(overscan, self.w, self.h, zoom=lerp(1.01, 1.14, u), focus_x=0.50, focus_y=0.44, shake_x=shx, shake_y=shy).convert("RGBA")
            frame = Image.alpha_composite(frame, self.vignette_heavy)
            return frame

        raise ValueError(f"Unknown scene type: {stype}")

    def run(self, save_previews: bool = True, preview_only: bool = False) -> Dict[str, Any]:
        t0 = time.time()
        print(f"[GLOOMCAGE] Synthesizing TTS ({self.manifest['tts']['voice']})...", flush=True)
        segments = asyncio.run(_synthesize_all_segments(self.manifest))
        total_dur = calibrate_timeline(segments, self.manifest)
        final_black = float(self.manifest.get("final_black_sec", 0.40))
        print(f"[GLOOMCAGE] Calibrated timeline: {total_dur:.2f}s (black cut: {final_black:.2f}s)", flush=True)
        for seg, sc in zip(segments, self.manifest["scenes"]):
            print(f"  {sc['id']:14s} [{sc['type']:20s}] {seg.scene_start:5.2f}s -> {seg.scene_start + seg.scene_dur:5.2f}s (dur={seg.scene_dur:4.2f}s, speech={seg.speech_dur:4.2f}s)", flush=True)

        beats = build_captions(segments, self.manifest)
        print(f"[GLOOMCAGE] Generated {len(beats)} viral caption beats.", flush=True)

        # Export clean static Episode Cover / Title Card PNG
        thumb_path = os.path.join(self.output_dir, self.manifest.get("thumbnail_png", "thumbnail.png"))
        self.render_thumbnail(thumb_path)
        print(f"[GLOOMCAGE] Saved cover thumbnail: {thumb_path}", flush=True)

        # Map preview frame targets (manifest-driven exact timestamps OR Ep01 legacy checkpoints)
        preview_targets: Dict[str, Tuple[int, float]] = {}
        idx_by_type = {sc["type"]: i for i, sc in enumerate(self.manifest["scenes"])}
        if save_previews:
            custom_cps = self.manifest.get("preview_checkpoints")
            if custom_cps and isinstance(custom_cps, list):
                for cp in custom_cps:
                    fname = str(cp["filename"])
                    t_abs = float(cp["time_sec"])
                    # Resolve owning scene index & local_t cleanly
                    chosen_si = len(segments) - 1
                    for si, seg in enumerate(segments):
                        if t_abs < seg.scene_start + seg.scene_dur:
                            chosen_si = si
                            break
                    lt = clamp(t_abs - segments[chosen_si].scene_start, 0.0, max(0.0, segments[chosen_si].scene_dur - 0.02))
                    preview_targets[fname] = (chosen_si, lt)
            else:
                if "iron_cage_cctv_breach" in idx_by_type:
                    i = idx_by_type["iron_cage_cctv_breach"]
                    preview_targets["preview_1_iron_lock.png"] = (i, 1.40)
                    preview_targets["preview_2_gates_open.png"] = (i, 3.30)
                    preview_targets["preview_3_new_titlecard.png"] = (i, 5.60)
                if "woods_eyes" in idx_by_type:
                    i = idx_by_type["woods_eyes"]
                    preview_targets["preview_4_woods_eyes.png"] = (i, segments[i].scene_dur * 0.80)
                if "frosted_window_knock" in idx_by_type:
                    i = idx_by_type["frosted_window_knock"]
                    preview_targets["preview_5_window_knock.png"] = (i, segments[i].scene_dur * 0.225)
                if "window_stinger" in idx_by_type:
                    i = idx_by_type["window_stinger"]
                    preview_targets["preview_6_final_twist.png"] = (i, segments[i].scene_dur * 0.44)

        if preview_only:
            extra_checks = {}
            if "iron_cage_cctv_breach" in idx_by_type:
                i = idx_by_type["iron_cage_cctv_breach"]
                extra_checks["_qa_intro_unlocked.png"] = (i, 2.55)
            all_p = {**preview_targets, **extra_checks}
            saved = []
            for fname, (si, lt) in all_p.items():
                seg = segments[si]
                sc = self.manifest["scenes"][si]
                fr = self.render_scene_frame(sc, seg, lt)
                if sc.get("show_captions", True):
                    self.caption_renderer.overlay(
                        fr, seg.scene_start + lt, beats, self.fps, y_override=self._caption_y_for_scene(sc, lt)
                    )
                out_p = os.path.join(self.output_dir, fname)
                fr.convert("RGB").save(out_p, "PNG")
                saved.append(out_p)
            print(f"[GLOOMCAGE] Preview-only rendered {len(saved)} QA frames in {time.time() - t0:.1f}s", flush=True)
            return {"duration": total_dur, "previews": saved}

        # Build mixed 48kHz stereo horror WAV
        wav_path = os.path.join(self.output_dir, "_temp_mixed_audio.wav")
        build_mixed_audio_wav(segments, self.manifest, total_dur, wav_path)
        print(f"[GLOOMCAGE] Mixed 48kHz stereo horror audio: {wav_path}", flush=True)

        preview_times = {k: segments[si].scene_start + lt for k, (si, lt) in preview_targets.items()}
        preview_saved: Dict[str, bool] = {k: False for k in preview_times}
        total_frames = int(round(total_dur * self.fps))
        out_mp4 = os.path.join(self.output_dir, self.manifest["output_mp4"])
        black_frame_bytes = bytes(self.w * self.h * 3)
        story_end = total_dur - final_black

        cmd = [
            FFMPEG,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{self.w}x{self.h}",
            "-r", str(self.fps),
            "-i", "-",
            "-i", wav_path,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-crf", str(self.crf),
            "-preset", "medium",
            "-c:a", "aac",
            "-ar", str(SR),
            "-ac", "2",
            "-b:a", "192k",
            "-movflags", "+faststart",
            "-shortest",
            out_mp4,
        ]
        print(f"[GLOOMCAGE] Rendering {total_frames} frames ({self.w}x{self.h} @ {self.fps}fps) -> {out_mp4}", flush=True)
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=CREATE_NO_WINDOW,
        )
        assert proc.stdin is not None

        scenes = self.manifest["scenes"]
        seg_idx = 0
        try:
            for f_idx in range(total_frames):
                t = f_idx / self.fps
                if t >= story_end:
                    proc.stdin.write(black_frame_bytes)
                    continue

                while seg_idx < len(segments) - 1 and t >= segments[seg_idx].scene_start + segments[seg_idx].scene_dur:
                    seg_idx += 1
                seg = segments[seg_idx]
                sc = scenes[seg_idx]
                local_t = max(0.0, t - seg.scene_start)

                frame_rgba = self.render_scene_frame(sc, seg, local_t)
                if sc.get("show_captions", True):
                    self.caption_renderer.overlay(
                        frame_rgba, t, beats, self.fps, y_override=self._caption_y_for_scene(sc, local_t)
                    )

                rgb_img = frame_rgba.convert("RGB")

                # Save QA preview PNGs at exact timestamps
                for pname, pt in preview_times.items():
                    if not preview_saved[pname] and t >= pt:
                        rgb_img.save(os.path.join(self.output_dir, pname), "PNG")
                        preview_saved[pname] = True

                proc.stdin.write(rgb_img.tobytes())
                if f_idx % 300 == 0 and f_idx > 0:
                    elapsed = time.time() - t0
                    print(f"  rendered {f_idx}/{total_frames} frames ({100.0 * f_idx / total_frames:.0f}%) in {elapsed:.1f}s", flush=True)
        finally:
            proc.stdin.close()
            err_bytes = proc.stderr.read() if proc.stderr else b""
            ret = proc.wait()

        if os.path.exists(wav_path):
            os.remove(wav_path)

        if ret != 0:
            raise RuntimeError(f"FFmpeg encode failed (code {ret}):\n{err_bytes.decode('utf-8', errors='ignore')[-1500:]}")

        elapsed = time.time() - t0
        print(f"[GLOOMCAGE] Done in {elapsed:.1f}s -> {out_mp4}", flush=True)
        return {
            "mp4": out_mp4,
            "thumbnail": thumb_path,
            "duration": total_dur,
            "frames": total_frames,
            "previews": [os.path.join(self.output_dir, k) for k, v in preview_saved.items() if v],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="GLOOMCAGE Horror Lore 1080x1920 Video Renderer")
    parser.add_argument("--manifest", required=True, help="Path to episode JSON manifest")
    parser.add_argument("--no-previews", action="store_true", help="Skip saving QA preview PNGs")
    parser.add_argument("--preview-only", action="store_true", help="Render only QA preview frames & thumbnail quickly")
    args = parser.parse_args()

    manifest_path = os.path.abspath(args.manifest)
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    renderer = GloomcageRenderer(manifest, os.path.dirname(manifest_path))
    info = renderer.run(save_previews=not args.no_previews, preview_only=args.preview_only)
    print(json.dumps(info, indent=2), flush=True)


if __name__ == "__main__":
    main()
