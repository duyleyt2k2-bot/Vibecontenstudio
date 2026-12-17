import asyncio
import json
import math
import os
import subprocess
import sys
import wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
import edge_tts
import animator_2d
import blockframe_3d
import wwe_ring_3d

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
W, H = 720, 1280
FPS = 24
SR = 44100


def emit_progress(pct, msg):
    try:
        sys.stderr.write(f"PROGRESS:{int(clamp(pct, 0, 100))}:{msg}\n")
        sys.stderr.flush()
    except Exception:
        pass

def load_font(size, bold=True):
    for p in [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibrib.ttf"
    ]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

F_HOOK = load_font(40, True)
F_TITLE = load_font(42, True)
F_BIG = load_font(48, True)
F_STEP = load_font(25, True)
F_CAP = load_font(40, True)
F_CAP_BIG = load_font(45, True)
F_JEXARIO = load_font(54, True)
F_NUM = load_font(36, True)
F_BADGE = load_font(17, True)
F_SMALL = load_font(19, True)
F_TINY = load_font(15, True)

def clamp(v, lo, hi): return max(lo, min(hi, v))
def ease_out(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3

def text_size(draw, txt, font):
    b = draw.textbbox((0, 0), txt, font=font)
    return b[2] - b[0], b[3] - b[1]

def wrap_text(draw, txt, font, max_w):
    words = str(txt or "").split()
    if not words:
        return []
    lines, cur = [], words[0]
    for w in words[1:]:
        test = cur + " " + w
        if text_size(draw, test, font)[0] <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines

def decode_mp3_to_float(mp3_path):
    wav_tmp = mp3_path + ".tmp.wav"
    subprocess.run(
        [FFMPEG, "-y", "-i", mp3_path, "-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", wav_tmp],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
    )
    with wave.open(wav_tmp, "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    try: os.remove(wav_tmp)
    except OSError: pass
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

def resolve_scene_voices(scenes, voice, rate, work_dir):
    # Check if all scene voice files already exist locally (avoids unnecessary asyncio/network!)
    ready = []
    missing = []
    for i, sc in enumerate(scenes):
        vf = sc.get("voiceFile")
        local_mp3 = os.path.join(work_dir, f"voice_s{i+1}.mp3")
        if vf and os.path.exists(vf) and os.path.getsize(vf) > 3000:
            ready.append(vf)
        elif os.path.exists(local_mp3) and os.path.getsize(local_mp3) > 3000:
            ready.append(local_mp3)
        else:
            ready.append(local_mp3)
            missing.append((i, sc, local_mp3))

    if not missing:
        return ready

    async def _gen_one(i, sc, mp3_path):
        txt = str(sc.get("spoken") or sc.get("body") or sc.get("title") or "").strip()
        for _ in range(4):
            try:
                comm = edge_tts.Communicate(text=txt, voice=voice, rate=rate)
                await comm.save(mp3_path)
                if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 3000:
                    return True
            except Exception:
                await asyncio.sleep(0.8)
        raise RuntimeError(f"Không tạo được giọng đọc cảnh {i+1}")

    async def _gen_all_parallel():
        await asyncio.gather(*[_gen_one(i, sc, mp3_path) for i, sc, mp3_path in missing])

    asyncio.run(_gen_all_parallel())
    return ready

def _add_ring_bell(mix, start_sec, hits=3, spacing=0.22, amp=0.26):
    n_samples = len(mix)
    for k in range(hits):
        s = int((start_sec + k * spacing) * SR)
        blen = int(0.65 * SR)
        if s < 0 or s >= n_samples:
            continue
        e = min(n_samples, s + blen)
        lt = np.arange(e - s, dtype=np.float32) / SR
        # Metallic brass boxing/WWE ring bell inharmonic partials
        bell = (
            np.sin(2 * np.pi * 1185.0 * lt) * 0.42
            + np.sin(2 * np.pi * 1790.0 * lt) * 0.28
            + np.sin(2 * np.pi * 2460.0 * lt) * 0.18
            + np.sin(2 * np.pi * 3240.0 * lt) * 0.12
        ) * np.exp(-lt * 6.8)
        mix[s:e] += bell * amp


def _add_mat_slam(mix, start_sec, rng, amp=0.42):
    n_samples = len(mix)
    s = int(start_sec * SR)
    slen = int(0.55 * SR)
    if s < 0 or s >= n_samples:
        return
    e = min(n_samples, s + slen)
    lt = np.arange(e - s, dtype=np.float32) / SR
    # Deep WWE canvas mat boom (155Hz -> 36Hz pitch drop) + crisp mat impact crack
    freq = 155.0 * np.exp(-lt * 11.5) + 36.0
    sub = np.sin(np.cumsum(2 * np.pi * freq / SR)) * np.exp(-lt * 7.2)
    noise = rng.standard_normal(e - s).astype(np.float32)
    k = np.ones(10, dtype=np.float32) / 10.0
    crack = np.convolve(noise, k, mode="same") * np.exp(-lt * 24.0) * 0.55
    mix[s:e] += (sub * 0.85 + crack) * amp


def _add_ref_slap(mix, start_sec, rng, amp=0.22):
    n_samples = len(mix)
    s = int(start_sec * SR)
    slen = int(0.14 * SR)
    if s < 0 or s >= n_samples:
        return
    e = min(n_samples, s + slen)
    lt = np.arange(e - s, dtype=np.float32) / SR
    noise = rng.standard_normal(e - s).astype(np.float32)
    k = np.ones(6, dtype=np.float32) / 6.0
    slap = np.convolve(noise, k, mode="same") * np.exp(-lt * 32.0)
    thump = np.sin(2 * np.pi * 165.0 * lt) * np.exp(-lt * 28.0) * 0.45
    mix[s:e] += (slap + thump) * amp


def _add_crowd_pop(mix, start_sec, dur_sec, rng, amp=0.16):
    n_samples = len(mix)
    s = int(start_sec * SR)
    slen = int(dur_sec * SR)
    if s < 0 or s >= n_samples:
        return
    e = min(n_samples, s + slen)
    lt = np.arange(e - s, dtype=np.float32) / SR
    env = np.minimum(1.0, lt / 0.25) * np.exp(-np.maximum(0.0, lt - 0.35) * 1.15)
    raw = rng.standard_normal(e - s).astype(np.float32)
    # Warm mid-frequency arena roar filter
    k1 = np.ones(26, dtype=np.float32) / 26.0
    k2 = np.ones(110, dtype=np.float32) / 110.0
    roar = (np.convolve(raw, k1, mode="same") - np.convolve(raw, k2, mode="same")) * 2.6
    mix[s:e] += roar * env * amp


def _add_bass_drop_swell(mix, start_sec, rng, amp=0.34):
    """Dramatic sub-bass drop + rising cinematic arena swell for expose_hook."""
    n_samples = len(mix)
    s = int(start_sec * SR)
    slen = int(1.15 * SR)
    if s < 0 or s >= n_samples:
        return
    e = min(n_samples, s + slen)
    lt = np.arange(e - s, dtype=np.float32) / SR
    freq = 118.0 * np.exp(-lt * 4.2) + 34.0
    sub = np.sin(np.cumsum(2 * np.pi * freq / SR)) * np.exp(-lt * 2.4)
    raw = rng.standard_normal(e - s).astype(np.float32)
    k = np.ones(24, dtype=np.float32) / 24.0
    swell = np.convolve(raw, k, mode="same") * np.minimum(1.0, lt / 0.35) * np.exp(-np.maximum(0.0, lt - 0.45) * 2.6) * 0.48
    mix[s:e] += (sub * 0.85 + swell) * amp


def _add_xray_scan_ping(mix, start_sec, rng, amp=0.24):
    """Crisp blueprint/tech X-ray scan ping + low resonant structural thud."""
    n_samples = len(mix)
    s = int(start_sec * SR)
    slen = int(0.85 * SR)
    if s < 0 or s >= n_samples:
        return
    e = min(n_samples, s + slen)
    lt = np.arange(e - s, dtype=np.float32) / SR
    # Dual harmonic sonar ping + subtle upward tech sweep
    ping = (
        np.sin(2 * np.pi * 880.0 * lt) * 0.48
        + np.sin(2 * np.pi * 1320.0 * lt) * 0.30
        + np.sin(2 * np.pi * (620.0 + 480.0 * np.minimum(1.0, lt * 3.0)) * lt) * 0.22
    ) * np.exp(-lt * 6.2)
    # Low resonant under-ring hollow thud
    thud = np.sin(2 * np.pi * (92.0 * np.exp(-lt * 6.0) + 42.0) * lt) * np.exp(-lt * 5.2) * 0.65
    mix[s:e] += (ping * 0.58 + thud) * amp


def _add_heavy_wood_steel_slam(mix, start_sec, rng, amp=0.52):
    """Heavy layered plywood crack + metallic steel spring ring + deep sub-bass boom!"""
    n_samples = len(mix)
    s = int(start_sec * SR)
    slen = int(0.95 * SR)
    if s < 0 or s >= n_samples:
        return
    e = min(n_samples, s + slen)
    lt = np.arange(e - s, dtype=np.float32) / SR
    # Chest-rattling sub-bass drop
    freq = 148.0 * np.exp(-lt * 10.5) + 32.0
    sub = np.sin(np.cumsum(2 * np.pi * freq / SR)) * np.exp(-lt * 5.0)
    # Sharp plywood-and-canvas slap crack
    raw = rng.standard_normal(e - s).astype(np.float32)
    k = np.ones(8, dtype=np.float32) / 8.0
    crack = np.convolve(raw, k, mode="same") * np.exp(-lt * 22.0) * 0.72
    # Resonant under-ring steel spring & beam clang
    steel = (
        np.sin(2 * np.pi * 218.0 * lt) * 0.34
        + np.sin(2 * np.pi * 342.0 * lt) * 0.24
        + np.sin(2 * np.pi * 515.0 * lt) * 0.14
    ) * np.exp(-lt * 7.8) * 0.45
    mix[s:e] += (sub * 0.88 + crack + steel) * amp


def _add_warm_heartbeat_chime(mix, start_sec, dur_sec, amp=0.22):
    """Warm cinematic heartbeat double-pulse + soft emotional harmonic chime for Good Side."""
    n_samples = len(mix)
    s = int(start_sec * SR)
    slen = int(min(dur_sec, 3.6) * SR)
    if s < 0 or s >= n_samples:
        return
    e = min(n_samples, s + slen)
    lt = np.arange(e - s, dtype=np.float32) / SR
    seg = np.zeros(e - s, dtype=np.float32)
    # Soft warm major-9th chime pad (C5 + E5 + G5 + D6)
    chime_env = np.minimum(1.0, lt / 0.22) * np.exp(-lt * 1.15)
    chime = (
        np.sin(2 * np.pi * 523.25 * lt) * 0.32
        + np.sin(2 * np.pi * 659.25 * lt) * 0.26
        + np.sin(2 * np.pi * 783.99 * lt) * 0.20
        + np.sin(2 * np.pi * 1174.66 * lt) * 0.08
    ) * chime_env * 0.45
    seg += chime
    # Subtle warm double-beat heartbeat pulses (lub-dub at 0.35s, 0.56s, 1.55s, 1.76s)
    for hb_t in (0.35, 0.56, 1.55, 1.76):
        hs = int(hb_t * SR)
        hl = min(int(0.18 * SR), (e - s) - hs)
        if 0 <= hs and hl > 16:
            ht = np.arange(hl, dtype=np.float32) / SR
            hf = 74.0 * np.exp(-ht * 12.0) + 42.0
            seg[hs:hs + hl] += np.sin(np.cumsum(2 * np.pi * hf / SR)) * np.exp(-ht * 18.0) * 0.72
    mix[s:e] += seg * amp


def _add_whoosh_mat_dispersion(mix, start_sec, rng, amp=0.32):
    """Crisp athletic whoosh leading cleanly into a wide double-palm mat dispersion slap."""
    n_samples = len(mix)
    # 1. Fast upward/downward rotational whoosh
    ws = int(max(0.0, start_sec - 0.32) * SR)
    wlen = int(0.34 * SR)
    if 0 <= ws < n_samples:
        we = min(n_samples, ws + wlen)
        lt = np.arange(we - ws, dtype=np.float32) / SR
        env = np.sin(np.pi * lt / max(0.05, (we - ws) / SR))
        raw = rng.standard_normal(we - ws).astype(np.float32)
        k = np.ones(14, dtype=np.float32) / 14.0
        mix[ws:we] += np.convolve(raw, k, mode="same") * env * (amp * 0.62)
    # 2. Clean crisp mat dispersion slap + controlled thump right at landing!
    _add_ref_slap(mix, start_sec, rng, amp=amp * 0.92)
    _add_ref_slap(mix, start_sec + 0.035, rng, amp=amp * 0.65)
    s = int(start_sec * SR)
    slen = int(0.28 * SR)
    if 0 <= s < n_samples:
        e = min(n_samples, s + slen)
        lt = np.arange(e - s, dtype=np.float32) / SR
        thump = np.sin(2 * np.pi * (128.0 * np.exp(-lt * 10.0) + 48.0) * lt) * np.exp(-lt * 11.0)
        mix[s:e] += thump * (amp * 0.68)


def trim_voice_silence(arr, thresh=0.012, head_sec=0.03, tail_sec=0.06):
    """Trim dead leading/trailing silence inserted by edge-tts without clipping speech."""
    nz = np.where(np.abs(arr) > thresh)[0]
    if len(nz) == 0:
        return arr
    s0 = max(0, int(nz[0]) - int(head_sec * SR))
    s1 = min(len(arr), int(nz[-1]) + int(tail_sec * SR))
    return arr[s0:s1] if s1 > s0 + int(0.25 * SR) else arr


def build_mixed_audio(scene_audios, scene_durs, bgm_style, out_wav, scenes=None, voice_lead_sec=0.16):
    total_sec = sum(scene_durs)
    n_samples = int(math.ceil(total_sec * SR))
    mix = np.zeros(n_samples, dtype=np.float32)

    cur_t = 0.0
    scene_starts = []
    for arr, dur in zip(scene_audios, scene_durs):
        scene_starts.append(cur_t)
        s_idx = int((cur_t + voice_lead_sec) * SR)
        e_idx = min(n_samples, s_idx + len(arr))
        if e_idx > s_idx:
            mix[s_idx:e_idx] += arr[:e_idx - s_idx] * 1.32
        cur_t += dur

    rng = np.random.default_rng(77)

    if bgm_style in ("wwe-arena", "wwe-exposed"):
        is_exposed_bgm = (bgm_style == "wwe-exposed")
        bgm = np.zeros(n_samples, dtype=np.float32)
        beat_sec = 60.0 / (116.0 if is_exposed_bgm else 128.0)
        bar_sec = beat_sec * 4.0
        # Pre-compute emotional ducking envelope so harsh drums drop softly during secret_signal_closeup!
        drum_env = np.ones(n_samples, dtype=np.float32)
        if scenes:
            for idx_sc, (sc, st, dur) in enumerate(zip(scenes, scene_starts, scene_durs)):
                act = wwe_ring_3d.resolve_wwe_action(sc, idx_sc)
                if act == "secret_signal_closeup":
                    ds = max(0, int(st * SR))
                    de = min(n_samples, int((st + dur) * SR))
                    if de > ds:
                        fade = min(int(0.35 * SR), (de - ds) // 3)
                        drum_env[ds:de] = 0.24
                        if fade > 10:
                            drum_env[ds:ds + fade] = np.linspace(1.0, 0.24, fade, dtype=np.float32)
                            drum_env[de - fade:de] = np.linspace(0.24, 1.0, fade, dtype=np.float32)

        arena_chords = [
            [82.41, 123.47, 164.81, 246.94],
            [65.41, 98.00, 130.81, 196.00],
            [73.42, 110.00, 146.83, 220.00],
            [61.74, 92.50, 123.47, 185.00],
        ]
        for bar in range(int(math.ceil(total_sec / bar_sec))):
            s = int(bar * bar_sec * SR)
            e = min(n_samples, int((bar + 1) * bar_sec * SR))
            if e <= s:
                continue
            lt = np.arange(e - s, dtype=np.float32) / SR
            seg_pad = np.zeros(e - s, dtype=np.float32)
            seg_drums = np.zeros(e - s, dtype=np.float32)
            pulse_env = 0.58 + 0.42 * np.maximum(0.0, np.sin(2 * np.pi * (lt / (beat_sec * 0.5))))
            for idx_f, f in enumerate(arena_chords[bar % len(arena_chords)]):
                w = np.sin(2 * np.pi * f * lt) + (0.18 if is_exposed_bgm else 0.25) * np.sin(4 * np.pi * f * lt)
                seg_pad += w * (0.24 if idx_f == 0 else 0.095) * pulse_env
            for b_idx in range(4):
                bs = int(b_idx * beat_sec * SR)
                bl = min(int(0.16 * SR), (e - s) - bs)
                if bl > 10:
                    kt = np.arange(bl, dtype=np.float32) / SR
                    kfreq = 125.0 * np.exp(-kt * 10.5) + 46.0
                    seg_drums[bs:bs + bl] += np.sin(np.cumsum(2 * np.pi * kfreq / SR)) * np.exp(-kt * 16.0) * (0.28 if is_exposed_bgm else 0.34)
                if b_idx in (1, 3):
                    sl = min(int(0.12 * SR), (e - s) - bs)
                    if sl > 10:
                        st_arr = np.arange(sl, dtype=np.float32) / SR
                        sn = rng.standard_normal(sl).astype(np.float32) * np.exp(-st_arr * 22.0) * (0.11 if is_exposed_bgm else 0.14)
                        seg_drums[bs:bs + sl] += sn
            bgm[s:e] += seg_pad + seg_drums * drum_env[s:e]

        # Subtle continuous stadium crowd roar bed (softly ducked during intimate Good Side close-up!)
        crowd_raw = rng.standard_normal(n_samples).astype(np.float32)
        ck1 = np.ones(30, dtype=np.float32) / 30.0
        ck2 = np.ones(140, dtype=np.float32) / 140.0
        crowd_bed = (np.convolve(crowd_raw, ck1, mode="same") - np.convolve(crowd_raw, ck2, mode="same")) * 2.1
        mix += bgm * (0.088 if is_exposed_bgm else 0.090) + crowd_bed * (0.032 if is_exposed_bgm else 0.042) * drum_env

        # Trigger WWE Match & WWE Exposed Action SFX at exact beat timestamps!
        if scenes:
            for idx_sc, (sc, st, dur) in enumerate(zip(scenes, scene_starts, scene_durs)):
                act = wwe_ring_3d.resolve_wwe_action(sc, idx_sc)
                if act == "expose_hook":
                    _add_bass_drop_swell(mix, st + 0.06, rng, amp=0.34)
                    _add_crowd_pop(mix, st + 0.35, min(2.2, dur * 0.7), rng, amp=0.12)
                elif act == "ring_xray_expose":
                    _add_xray_scan_ping(mix, st + 0.12, rng, amp=0.25)
                    _add_xray_scan_ping(mix, st + dur * 0.56, rng, amp=0.18)
                elif act == "brutal_slam_xray":
                    _add_heavy_wood_steel_slam(mix, st + dur * 0.48, rng, amp=0.52)
                    _add_crowd_pop(mix, st + dur * 0.50, min(2.2, dur * 0.5), rng, amp=0.19)
                elif act == "secret_signal_closeup":
                    _add_warm_heartbeat_chime(mix, st + 0.18, dur, amp=0.24)
                elif act == "tuck_and_protect":
                    _add_whoosh_mat_dispersion(mix, st + dur * 0.58, rng, amp=0.32)
                elif act == "expose_verdict_cta":
                    _add_mat_slam(mix, st + dur * 0.36, rng, amp=0.30)
                    _add_ring_bell(mix, st + dur * 0.42, hits=2, spacing=0.22, amp=0.24)
                    _add_crowd_pop(mix, st + dur * 0.38, min(3.0, dur * 0.65), rng, amp=0.20)
                elif act == "strike_exchange":
                    _add_ring_bell(mix, st + 0.04, hits=2, spacing=0.20, amp=0.22)
                    _add_ref_slap(mix, st + dur * 0.48, rng, amp=0.20)
                elif act == "spear_impact":
                    _add_mat_slam(mix, st + dur * 0.56, rng, amp=0.45)
                    _add_crowd_pop(mix, st + dur * 0.58, 1.8, rng, amp=0.17)
                elif act == "pinfall_kickout":
                    _add_ref_slap(mix, st + dur * 0.20, rng, amp=0.25)
                    _add_ref_slap(mix, st + dur * 0.50, rng, amp=0.27)
                    _add_crowd_pop(mix, st + dur * 0.68, 1.9, rng, amp=0.20)
                elif act == "finisher_slam":
                    _add_mat_slam(mix, st + dur * 0.64, rng, amp=0.48)
                    _add_crowd_pop(mix, st + dur * 0.66, 1.8, rng, amp=0.18)
                elif act == "pinfall_win":
                    _add_ref_slap(mix, st + dur * 0.18, rng, amp=0.25)
                    _add_ref_slap(mix, st + dur * 0.48, rng, amp=0.27)
                    _add_ref_slap(mix, st + dur * 0.78, rng, amp=0.30)
                    _add_ring_bell(mix, st + dur * 0.79, hits=3, spacing=0.21, amp=0.28)
                    _add_crowd_pop(mix, st + dur * 0.80, 2.5, rng, amp=0.22)
                elif act == "celebration":
                    _add_crowd_pop(mix, st + 0.05, min(3.2, dur), rng, amp=0.18)
    elif bgm_style != "none":
        bgm = np.zeros(n_samples, dtype=np.float32)
        chords = [
            [110.0, 164.81, 220.0, 261.63],
            [87.31, 130.81, 174.61, 220.0],
            [98.0, 146.83, 196.0, 246.94],
            [82.41, 123.47, 164.81, 196.0]
        ]
        bar_sec = 2.5
        for bar in range(int(math.ceil(total_sec / bar_sec))):
            s = int(bar * bar_sec * SR)
            e = min(n_samples, int((bar + 1) * bar_sec * SR))
            if e <= s: continue
            lt = np.arange(e - s, dtype=np.float32) / SR
            env = np.minimum(1.0, lt / 0.25) * np.exp(-lt * 0.45)
            seg = np.zeros(e - s, dtype=np.float32)
            for idx_f, f in enumerate(chords[bar % len(chords)]):
                seg += np.sin(2 * np.pi * f * lt) * (0.24 if idx_f == 0 else 0.10)
            for b_off in [0.0, 1.25]:
                bs = int(b_off * SR)
                bl = min(int(0.18 * SR), (e - s) - bs)
                if bl > 10:
                    kt = np.arange(bl, dtype=np.float32) / SR
                    kfreq = 95.0 * np.exp(-kt * 6.5) + 42.0
                    seg[bs:bs + bl] += np.sin(np.cumsum(2 * np.pi * kfreq / SR)) * np.exp(-kt * 14.0) * 0.26
            bgm[s:e] += seg * env
        mix += bgm * 0.095

    kernel = np.ones(18, dtype=np.float32) / 18.0
    for idx_sc, st in enumerate(scene_starts):
        s = int(st * SR)
        wlen = int(0.22 * SR)
        if s + wlen < n_samples:
            lt = np.arange(wlen, dtype=np.float32) / SR
            env = np.sin(np.pi * lt / 0.22)
            whoosh = np.convolve(rng.standard_normal(wlen).astype(np.float32), kernel, mode="same") * env * 0.13
            pfreq = (520.0 if idx_sc == 0 else 440.0) * np.exp(lt * 2.1)
            pop = np.sin(np.cumsum(2 * np.pi * pfreq / SR)) * np.exp(-lt * 22.0) * 0.10
            mix[s:s + wlen] += whoosh + pop

    mix = np.tanh(mix * 0.95)
    pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return total_sec

# Super-fast FFmpeg normalization of each real-human B-roll clip into a clean 3.8s vertical 9:16 cut
def prepare_broll_cuts_concat(broll_paths, total_sec, cut_len, work_dir):
    norm_dir = os.path.join(work_dir, "_cuts")
    os.makedirs(norm_dir, exist_ok=True)
    normalized = []
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},eq=brightness=-0.06:contrast=1.08:saturation=1.06,fps={FPS},format=yuv420p"

    for i, bp in enumerate(broll_paths):
        out_cut = os.path.join(norm_dir, f"cut_{i:02d}.mp4")
        ext = os.path.splitext(bp)[1].lower()
        if ext in (".jpg", ".jpeg", ".png", ".webp"):
            cmd = [
                FFMPEG, "-y", "-loop", "1", "-t", f"{cut_len:.2f}", "-i", bp,
                "-vf", vf, "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", out_cut
            ]
        else:
            cmd = [
                FFMPEG, "-y", "-ss", "0.4", "-t", f"{cut_len:.2f}", "-i", bp,
                "-vf", vf, "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", out_cut
            ]
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode == 0 and os.path.exists(out_cut) and os.path.getsize(out_cut) > 5000:
            normalized.append(out_cut)

    if not normalized:
        raise RuntimeError("Không cắt được clip B-roll người thật nào bằng FFmpeg.")

    n_cuts = int(math.ceil((total_sec + 2.0) / cut_len))
    concat_txt = os.path.join(norm_dir, "cuts.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for k in range(n_cuts):
            p_abs = normalized[k % len(normalized)].replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{p_abs}'\n")

    return concat_txt, len(normalized), int(math.ceil(total_sec / cut_len))


def find_emotion_video_clips(char_dir):
    """Scan assets/characters/<id>/ for Muse/AI emotion .mp4/.mov/.webm clips (e.g. talk.mp4, talk_2.mp4, cry.mp4)."""
    if not char_dir or not os.path.isdir(char_dir):
        return {}
    buckets = {}
    for fn in sorted(os.listdir(char_dir)):
        ext = os.path.splitext(fn)[1].lower()
        if ext not in (".mp4", ".mov", ".webm"):
            continue
        stem = os.path.splitext(fn)[0].lower().strip()
        # Strip trailing numeric variant like talk_2, cry-1 -> base emotion key
        base = stem.split("_")[0].split("-")[0]
        if base in ("sad", "weep", "tears"):
            base = "cry"
        elif base in ("mad", "rage", "furious"):
            base = "angry"
        elif base in ("surprised", "gasp", "scared"):
            base = "shock"
        elif base in ("smile", "win", "laugh", "celebrate"):
            base = "happy"
        buckets.setdefault(base, []).append(os.path.join(char_dir, fn))
    return buckets


def prepare_scene_video_concat(scenes, scene_durs, char_buckets, default_broll_paths, cut_len, work_dir):
    """Build exact per-scene 9:16 video concat list from either Muse emotion clips or per-scene real-human B-roll!"""
    norm_dir = os.path.join(work_dir, "_scene_cuts")
    os.makedirs(norm_dir, exist_ok=True)
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},eq=brightness=-0.04:contrast=1.07:saturation=1.08,fps={FPS},format=yuv420p"
    pose_fallbacks = {
        "cry": ["cry", "shock", "talk", "angry"],
        "angry": ["angry", "shock", "talk", "cry"],
        "shock": ["shock", "angry", "talk", "cry"],
        "happy": ["happy", "talk", "phone", "shock"],
        "phone": ["phone", "talk", "shock", "happy"],
        "talk": ["talk", "happy", "phone", "shock", "angry", "cry"]
    }
    used_counter = {}
    all_char_clips = [p for lst in (char_buckets or {}).values() for p in lst]
    out_segments = []
    unique_sources = set()
    seg_idx = 0

    for sc_i, (sc, dur) in enumerate(zip(scenes, scene_durs)):
        pose = str(sc.get("pose") or sc.get("overridePose") or "talk").lower().strip()
        sc_clips = [p for p in (sc.get("clipPaths") or []) if os.path.exists(p)]

        if sc_clips:
            # Real-human drama mode: cut every ~3.5-4.0s across this scene's matched real-human clips!
            n_sub = max(1, int(round(dur / max(2.2, cut_len))))
            sub_dur = dur / n_sub
            for k in range(n_sub):
                src = sc_clips[k % len(sc_clips)]
                unique_sources.add(src)
                out_seg = os.path.join(norm_dir, f"seg_{seg_idx:03d}.mp4")
                seg_idx += 1
                ss = 0.35 + (k // len(sc_clips)) * 2.2
                cmd = [
                    FFMPEG, "-y", "-stream_loop", "-1", "-ss", f"{ss:.2f}", "-i", src,
                    "-t", f"{sub_dur:.3f}", "-vf", vf, "-an",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", out_seg
                ]
                r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if r.returncode == 0 and os.path.exists(out_seg) and os.path.getsize(out_seg) > 4000:
                    out_segments.append(out_seg)
        elif all_char_clips:
            # Muse Emotion Clip Pool mode: pick emotion-matched .mp4 (rotating variants talk.mp4, talk_2.mp4...)
            chosen_pool = None
            for cand in pose_fallbacks.get(pose, [pose, "talk"]):
                if char_buckets.get(cand):
                    chosen_pool = char_buckets[cand]
                    break
            if not chosen_pool:
                chosen_pool = all_char_clips
            c_idx = used_counter.get(pose, 0)
            used_counter[pose] = c_idx + 1
            src = chosen_pool[c_idx % len(chosen_pool)]
            unique_sources.add(src)
            out_seg = os.path.join(norm_dir, f"seg_{seg_idx:03d}.mp4")
            seg_idx += 1
            cmd = [
                FFMPEG, "-y", "-stream_loop", "-1", "-i", src,
                "-t", f"{dur:.3f}", "-vf", vf, "-an",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", out_seg
            ]
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode == 0 and os.path.exists(out_seg) and os.path.getsize(out_seg) > 4000:
                out_segments.append(out_seg)
        elif default_broll_paths:
            src = default_broll_paths[sc_i % len(default_broll_paths)]
            unique_sources.add(src)
            out_seg = os.path.join(norm_dir, f"seg_{seg_idx:03d}.mp4")
            seg_idx += 1
            cmd = [
                FFMPEG, "-y", "-stream_loop", "-1", "-ss", "0.35", "-i", src,
                "-t", f"{dur:.3f}", "-vf", vf, "-an",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "21", out_seg
            ]
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode == 0 and os.path.exists(out_seg) and os.path.getsize(out_seg) > 4000:
                out_segments.append(out_seg)

    if not out_segments:
        raise RuntimeError("Không cắt ghép được clip video nào bằng FFmpeg.")

    concat_txt = os.path.join(norm_dir, "scene_cuts.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for seg in out_segments:
            p_abs = seg.replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{p_abs}'\n")
        # Pad tiny tail so overlay never runs short by 1-2 frames
        last_abs = out_segments[-1].replace("\\", "/").replace("'", "'\\''")
        f.write(f"file '{last_abs}'\n")

    return concat_txt, len(unique_sources), len(out_segments)


def draw_clean_drama_overlay(scrim_base, sc, p, local_t, total_t, total_sec, channel_handle):
    """Unobstructed full-screen 9:16 Cinema Overlay for Real-Human Story & Muse Emotion Clips (NO text boxes covering actors!)."""
    ov = scrim_base.copy()
    draw = ImageDraw.Draw(ov)

    # Top sleek cinema progress bar + subtle act pill
    draw.rounded_rectangle([34, 30, W - 34, 36], radius=4, fill=(255, 255, 255, 55))
    pw = max(14, int((W - 68) * clamp(total_t / max(0.1, total_sec), 0.0, 1.0)))
    draw.rounded_rectangle([34, 30, 34 + pw, 36], radius=4, fill=(255, 214, 68, 245))

    label = str(sc.get("label") or "").strip()
    if label:
        lw, _ = text_size(draw, label, F_BADGE)
        pill_w = min(420, lw + 44)
        draw.rounded_rectangle([34, 50, 34 + pill_w, 84], radius=17, fill=(8, 10, 18, 155), outline=(255, 214, 68, 150), width=1)
        draw.text((54, 57), label, font=F_BADGE, fill=(248, 250, 255, 240))

    # Crisp Jexario-style 2-3 word Pop captions in the lower safe zone (actor face stays 100% clear!)
    draw_pop_captions_rgba(draw, sc.get("spoken") or sc.get("body"), p)
    draw.text((38, H - 72), f"@{channel_handle}", font=F_TINY, fill=(235, 240, 252, 185))

    # Subtle 0.12s cinema flash on scene switch
    if local_t < 0.12:
        fa = int((1.0 - local_t / 0.12) * 52)
        flash = Image.new("RGBA", (W, H), (245, 240, 255, fa))
        ov = Image.alpha_composite(ov, flash)
    return ov

# Pre-build translucent top+bottom cinema scrim RGBA image once (0ms per frame!)
def make_scrim_rgba():
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    top_dark = np.clip((0.28 - yy) / 0.28, 0.0, 1.0) * 165.0
    bot_dark = np.clip((yy - 0.68) / 0.32, 0.0, 1.0) * 175.0
    alpha = np.clip(36.0 + top_dark + bot_dark, 0.0, 210.0).astype(np.uint8)
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[:, :, 0] = 8
    rgba[:, :, 1] = 11
    rgba[:, :, 2] = 20
    rgba[:, :, 3] = alpha
    return Image.fromarray(rgba, mode="RGBA")

def crop_cover(img, tw, th, zoom=1.0):
    iw, ih = img.size
    ir, tr = iw / ih, tw / th
    if ir > tr:
        sw, sh = ih * tr, ih
        sx, sy = (iw - sw) / 2, 0
    else:
        sw, sh = iw, iw / tr
        sx, sy = 0, (ih - sh) / 2
    zsw, zsh = sw / zoom, sh / zoom
    zsx, zsy = sx + (sw - zsw) / 2, sy + (sh - zsh) / 2
    return img.crop((int(zsx), int(zsy), int(zsx + zsw), int(zsy + zsh))).resize((tw, th), Image.Resampling.BILINEAR)

def draw_pop_captions_rgba(draw, spoken, progress):
    words = str(spoken or "").split()
    if not words: return
    active = min(len(words) - 1, int(clamp(progress, 0.0, 0.999) * len(words)))
    # Group into 2-3 words, auto-narrowing to 2 words (or 1 long word) so captions NEVER touch screen edges!
    chunk_start = (active // 3) * 3
    chunk_raw = words[chunk_start: chunk_start + 3]
    local_active = active - chunk_start
    chunk = [w.upper() for w in chunk_raw]
    gap = 14

    def _measure(ch, act_idx, f_reg, f_hi):
        ws = [text_size(draw, w, f_hi if i == act_idx else f_reg)[0] for i, w in enumerate(ch)]
        return ws, sum(ws) + gap * max(0, len(ch) - 1)

    f_reg, f_hi = F_CAP, F_CAP_BIG
    widths, total_w = _measure(chunk, local_active, f_reg, f_hi)
    if total_w > W - 84 and len(chunk) == 3:
        if local_active == 2:
            chunk = chunk[1:]
            local_active = 1
        else:
            chunk = chunk[:2]
        widths, total_w = _measure(chunk, local_active, f_reg, f_hi)
    if total_w > W - 84:
        f_reg, f_hi = F_NUM, F_CAP
        widths, total_w = _measure(chunk, local_active, f_reg, f_hi)

    cx = max(36, (W - total_w) // 2)
    y = H - 215

    draw.rounded_rectangle([cx - 20, y - 14, cx + total_w + 20, y + 58], radius=16, fill=(6, 9, 16, 182))
    for i, w in enumerate(chunk):
        is_now = (i == local_active)
        fnt = f_hi if is_now else f_reg
        wy = y - (4 if is_now else 0)
        for ox in (-3, 0, 3):
            for oy in (-3, 0, 3):
                if ox or oy:
                    draw.text((cx + ox, wy + oy), w, font=fnt, fill=(4, 6, 10, 255))
        draw.text((cx, wy), w, font=fnt, fill=(255, 224, 58, 255) if is_now else (255, 255, 255, 255))
        cx += widths[i] + gap

def draw_hud_rgba(draw, total_p, label, cur_sec, total_sec, channel_handle):
    draw.rounded_rectangle([34, 30, W - 34, 38], radius=5, fill=(255, 255, 255, 65))
    pw = max(14, int((W - 68) * clamp(total_p, 0.0, 1.0)))
    draw.rounded_rectangle([34, 30, 34 + pw, 38], radius=5, fill=(46, 229, 157, 255))

    lw, _ = text_size(draw, label, F_BADGE)
    pill_w = min(430, lw + 58)
    draw.rounded_rectangle([34, 52, 34 + pill_w, 88], radius=18, fill=(10, 14, 24, 185), outline=(124, 92, 255, 220), width=2)
    draw.ellipse([50, 64, 62, 76], fill=(46, 229, 157, 255))
    draw.text((72, 60), label, font=F_BADGE, fill=(242, 246, 255, 255))

    stamp = f"{int(cur_sec):02d}s / {int(round(total_sec))}s"
    sw, _ = text_size(draw, stamp, F_BADGE)
    draw.rounded_rectangle([W - 50 - sw, 52, W - 34, 88], radius=14, fill=(10, 14, 24, 165))
    draw.text((W - 42 - sw, 60), stamp, font=F_BADGE, fill=(215, 224, 245, 255))
    draw.text((38, H - 86), f"@{channel_handle} · Real Commentary", font=F_TINY, fill=(220, 228, 248, 215))

def draw_2d_character(draw, style, cx, cy, scale, t, talk_amp, scene_type):
    # Quantize time to 10fps for authentic Claymation stop-motion wobble!
    if style == "clay":
        t = int(t * 10.0) / 10.0

    bob = math.sin(t * 5.2) * (6.0 * scale) + talk_amp * (7.0 * scale)
    cy = cy - bob
    blink = (t % 3.4) > 3.22
    mouth_h = max(3, int((4 + talk_amp * 22) * scale))
    arm_wave = math.sin(t * 6.5) * 18.0 * scale
    pointing = scene_type in ("chart", "steps", "focal")

    # Subtle studio spotlight ring behind character so it pops over ANY background footage!
    r_bg = int(115 * scale)
    draw.ellipse([cx - r_bg, cy - r_bg, cx + r_bg, cy + r_bg], fill=(10, 12, 26, 128), outline=(255, 168, 205, 115), width=2)

    if style == "stickman":
        # Expressive white stickman with dark outer halo for razor-sharp readability
        hr = int(42 * scale)
        hx, hy = int(cx), int(cy - 68 * scale)
        body_top, body_bot = hy + hr, int(cy + 46 * scale)
        # Halo + main limbs
        for col, lw in [((10, 14, 28, 230), max(8, int(13 * scale))), ((248, 250, 255, 255), max(4, int(7 * scale)))]:
            # Torso
            draw.line([hx, body_top, hx, body_bot], fill=col, width=lw)
            # Legs
            draw.line([hx, body_bot, int(hx - 30 * scale), int(body_bot + 54 * scale)], fill=col, width=lw)
            draw.line([hx, body_bot, int(hx + 30 * scale), int(body_bot + 54 * scale)], fill=col, width=lw)
            # Left arm (pointing up at chart/steps or waving)
            l_elx, l_ely = int(hx - 44 * scale), int(body_top + (6 if pointing else 28) * scale)
            l_hx, l_hy = int(hx - (74 if pointing else 62) * scale), int(body_top - (46 if pointing else -10) * scale + arm_wave * 0.5)
            draw.line([hx, body_top + int(16 * scale), l_elx, l_ely, l_hx, l_hy], fill=col, width=lw)
            # Right arm
            r_elx, r_ely = int(hx + 42 * scale), int(body_top + 26 * scale)
            r_hx, r_hy = int(hx + 66 * scale), int(body_top + (2 if scene_type == "context" else 12) * scale - arm_wave * 0.6)
            draw.line([hx, body_top + int(16 * scale), r_elx, r_ely, r_hx, r_hy], fill=col, width=lw)
        # Head
        draw.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=(252, 253, 255, 255), outline=(15, 20, 38, 255), width=max(3, int(5 * scale)))
        # Eyes
        ex_off = int(14 * scale)
        ey = hy - int(8 * scale)
        if blink:
            draw.line([hx - ex_off - 7, ey, hx - ex_off + 7, ey], fill=(15, 20, 38, 255), width=3)
            draw.line([hx + ex_off - 7, ey, hx + ex_off + 7, ey], fill=(15, 20, 38, 255), width=3)
        else:
            er = max(4, int(6 * scale))
            draw.ellipse([hx - ex_off - er, ey - er, hx - ex_off + er, ey + er], fill=(15, 20, 38, 255))
            draw.ellipse([hx + ex_off - er, ey - er, hx + ex_off + er, ey + er], fill=(15, 20, 38, 255))
        # Animated talking mouth
        mw = int(15 * scale)
        my = hy + int(14 * scale)
        draw.ellipse([hx - mw, my - mouth_h // 2, hx + mw, my + mouth_h // 2 + 2], fill=(235, 68, 108, 255), outline=(15, 20, 38, 255), width=2)

    elif style == "boxman":
        # Cute 3D-lite Isometric Box-Head Character (Cyber Indigo / Mint)
        bw, bh = int(96 * scale), int(84 * scale)
        bx, by = int(cx - bw // 2), int(cy - 108 * scale)
        depth = int(20 * scale)
        # 3D side + top faces
        draw.polygon([(bx + bw, by), (bx + bw + depth, by - depth // 2), (bx + bw + depth, by + bh - depth // 2), (bx + bw, by + bh)], fill=(74, 52, 168, 255), outline=(20, 24, 48, 255))
        draw.polygon([(bx, by), (bx + depth, by - depth // 2), (bx + bw + depth, by - depth // 2), (bx + bw, by)], fill=(156, 132, 255, 255), outline=(20, 24, 48, 255))
        # Front box head
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=int(12 * scale), fill=(124, 92, 255, 255), outline=(255, 255, 255, 235), width=3)
        # Screen face inside box
        pad = int(12 * scale)
        draw.rounded_rectangle([bx + pad, by + pad, bx + bw - pad, by + bh - pad], radius=int(8 * scale), fill=(14, 18, 36, 255))
        # Glowing Mint eyes
        ex1, ex2, ey = int(cx - 18 * scale), int(cx + 18 * scale), int(by + bh * 0.42)
        if blink:
            draw.line([ex1 - 8, ey, ex1 + 8, ey], fill=(46, 229, 157, 255), width=4)
            draw.line([ex2 - 8, ey, ex2 + 8, ey], fill=(46, 229, 157, 255), width=4)
        else:
            er = max(5, int(8 * scale))
            draw.rounded_rectangle([ex1 - er, ey - er, ex1 + er, ey + er], radius=3, fill=(46, 229, 157, 255))
            draw.rounded_rectangle([ex2 - er, ey - er, ex2 + er, ey + er], radius=3, fill=(46, 229, 157, 255))
        # LED talking mouth
        mw = int(18 * scale)
        my = int(by + bh * 0.72)
        draw.rounded_rectangle([int(cx) - mw, my - mouth_h // 2, int(cx) + mw, my + mouth_h // 2 + 2], radius=4, fill=(255, 210, 70, 255))
        # Blocky torso + waving arms
        tx, ty, tw, th = int(cx - 38 * scale), by + bh + int(8 * scale), int(76 * scale), int(78 * scale)
        draw.rounded_rectangle([tx, ty, tx + tw, ty + th], radius=int(10 * scale), fill=(36, 48, 86, 255), outline=(46, 229, 157, 220), width=3)
        # Tie accent
        draw.polygon([(int(cx), ty + 10), (int(cx) - 8, ty + 48), (int(cx), ty + 62), (int(cx) + 8, ty + 48)], fill=(255, 107, 157, 255))
        # Arms
        draw.line([tx, ty + 18, int(tx - 38 * scale), int(ty - (24 if pointing else -14) * scale + arm_wave * 0.5)], fill=(124, 92, 255, 255), width=max(8, int(14 * scale)))
        draw.line([tx + tw, ty + 18, int(tx + tw + 36 * scale), int(ty + 20 * scale - arm_wave * 0.5)], fill=(124, 92, 255, 255), width=max(8, int(14 * scale)))

    elif style == "clay":
        # Sculpted Claymation character with warm volumetric highlight + squash & stretch
        sq = 1.0 + math.sin(t * 7.0) * 0.05
        # Clay body (mint-teal sculpted blob)
        bw, bh = int(52 * scale / sq), int(58 * scale * sq)
        by_c = int(cy + 34 * scale)
        draw.ellipse([cx - bw, by_c - bh, cx + bw, by_c + bh], fill=(64, 198, 168, 255), outline=(28, 112, 96, 255), width=3)
        draw.ellipse([cx - bw + 12, by_c - bh + 10, cx - bw + 34, by_c - bh + 34], fill=(155, 242, 222, 160))
        # Chunky clay arms
        draw.line([int(cx - bw + 8), by_c - 12, int(cx - bw - 34 * scale), int(by_c - (42 if pointing else 4) * scale + arm_wave * 0.6)], fill=(244, 162, 128, 255), width=max(12, int(20 * scale)))
        draw.line([int(cx + bw - 8), by_c - 12, int(cx + bw + 32 * scale), int(by_c + 10 * scale - arm_wave * 0.6)], fill=(244, 162, 128, 255), width=max(12, int(20 * scale)))
        # Sculpted clay head (warm peach-terracotta)
        hrx, hry = int(52 * scale * sq), int(48 * scale / sq)
        hy = int(cy - 54 * scale)
        draw.ellipse([cx - hrx, hy - hry, cx + hrx, hy + hry], fill=(246, 174, 138, 255), outline=(176, 98, 68, 255), width=3)
        # Clay specular highlight
        draw.ellipse([cx - hrx + 14, hy - hry + 10, cx - hrx + 42, hy - hry + 28], fill=(255, 224, 204, 185))
        # Clay beanie hat
        draw.pieslice([cx - hrx - 4, hy - hry - 14, cx + hrx + 4, hy + 6], 180, 360, fill=(235, 92, 128, 255), outline=(150, 42, 72, 255), width=3)
        # Rosy clay cheeks + button eyes
        draw.ellipse([cx - 34 * scale, hy + 2, cx - 18 * scale, hy + 16 * scale], fill=(245, 118, 138, 170))
        draw.ellipse([cx + 18 * scale, hy + 2, cx + 34 * scale, hy + 16 * scale], fill=(245, 118, 138, 170))
        er = max(5, int(7 * scale))
        ey = hy - int(4 * scale)
        if blink:
            draw.line([cx - 22 * scale, ey, cx - 8 * scale, ey], fill=(32, 24, 24, 255), width=4)
            draw.line([cx + 8 * scale, ey, cx + 22 * scale, ey], fill=(32, 24, 24, 255), width=4)
        else:
            for ex in (int(cx - 16 * scale), int(cx + 16 * scale)):
                draw.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(32, 24, 24, 255))
                draw.ellipse([ex - er + 2, ey - er + 2, ex - er + 6, ey - er + 6], fill=(255, 255, 255, 255))
        mw = int(14 * scale)
        my = hy + int(18 * scale)
        draw.ellipse([cx - mw, my - mouth_h // 2, cx + mw, my + mouth_h // 2 + 3], fill=(138, 38, 52, 255))

    elif style == "animal":
        # Adorable Japanese Fox / Shiba Host wearing Scholar Glasses & Hoodie!
        ear_wiggle = int(math.sin(t * 7.5) * 6 * scale)
        hx, hy = int(cx), int(cy - 54 * scale)
        hr = int(50 * scale)
        # Hoodie torso
        draw.rounded_rectangle([hx - int(46 * scale), hy + hr - 8, hx + int(46 * scale), hy + hr + int(76 * scale)], radius=int(24 * scale), fill=(255, 107, 157, 255), outline=(255, 224, 238, 220), width=3)
        # Pointing/waving paw
        draw.ellipse([hx - int(76 * scale), hy + hr + int((4 if pointing else 24) * scale + arm_wave * 0.4), hx - int(42 * scale), hy + hr + int((34 if pointing else 54) * scale + arm_wave * 0.4)], fill=(255, 242, 226, 255), outline=(196, 112, 48, 255), width=2)
        # Perked Fox/Shiba ears
        draw.polygon([(hx - int(42 * scale), hy - int(18 * scale)), (hx - int(54 * scale) + ear_wiggle, hy - int(78 * scale)), (hx - int(8 * scale), hy - int(40 * scale))], fill=(242, 142, 62, 255), outline=(140, 68, 22, 255))
        draw.polygon([(hx - int(36 * scale), hy - int(22 * scale)), (hx - int(44 * scale) + ear_wiggle, hy - int(62 * scale)), (hx - int(16 * scale), hy - int(38 * scale))], fill=(255, 228, 210, 255))
        draw.polygon([(hx + int(42 * scale), hy - int(18 * scale)), (hx + int(54 * scale) - ear_wiggle, hy - int(78 * scale)), (hx + int(8 * scale), hy - int(40 * scale))], fill=(242, 142, 62, 255), outline=(140, 68, 22, 255))
        draw.polygon([(hx + int(36 * scale), hy - int(22 * scale)), (hx + int(44 * scale) - ear_wiggle, hy - int(62 * scale)), (hx + int(16 * scale), hy - int(38 * scale))], fill=(255, 228, 210, 255))
        # Fox head + cream cheeks
        draw.ellipse([hx - hr, hy - int(hr * 0.9), hx + hr, hy + int(hr * 0.92)], fill=(246, 152, 72, 255), outline=(148, 72, 24, 255), width=3)
        draw.ellipse([hx - int(hr * 0.88), hy - int(4 * scale), hx + int(hr * 0.88), hy + int(hr * 0.92)], fill=(255, 244, 232, 255))
        # Cute nose
        draw.polygon([(hx - 7, hy + 6), (hx + 7, hy + 6), (hx, hy + 14)], fill=(38, 26, 26, 255))
        # Glasses + glossy eyes
        ey = hy - int(8 * scale)
        gr = int(17 * scale)
        for ex in (hx - int(20 * scale), hx + int(20 * scale)):
            draw.ellipse([ex - gr, ey - gr, ex + gr, ey + gr], outline=(24, 30, 56, 255), width=3)
            if blink:
                draw.line([ex - 8, ey, ex + 8, ey], fill=(24, 24, 34, 255), width=3)
            else:
                er = max(5, int(7 * scale))
                draw.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(24, 24, 34, 255))
                draw.ellipse([ex - er + 2, ey - er + 2, ex - er + 6, ey - er + 6], fill=(255, 255, 255, 255))
        draw.line([hx - int(3 * scale), ey, hx + int(3 * scale), ey], fill=(24, 30, 56, 255), width=3)
        # Talking mouth
        mw = int(12 * scale)
        my = hy + int(24 * scale)
        draw.ellipse([hx - mw, my - mouth_h // 2, hx + mw, my + mouth_h // 2 + 2], fill=(232, 74, 112, 255), outline=(120, 34, 52, 255), width=2)


def draw_style_fx(ov, draw, visual_style, sc, total_t, talk_amp):
    if visual_style == "movie-review":
        # Cinema Letterbox bars + Crisp Rating Badge + Highlight REC pill (zero overlap!)
        draw.rectangle([0, 0, W, 22], fill=(4, 5, 10, 238))
        draw.rectangle([0, H - 26, W, H], fill=(4, 5, 10, 238))
        draw.rounded_rectangle([W - 255, 114, W - 34, 150], radius=12, fill=(18, 12, 24, 215), outline=(255, 198, 72, 235), width=2)
        draw.text((W - 240, 123), "TOP 9.4/10 · REVIEW", font=F_TINY, fill=(255, 214, 92, 255))
        if int(total_t * 2) % 2 == 0:
            draw.ellipse([W - 208, H - 86, W - 196, H - 74], fill=(255, 68, 92, 255))
        draw.text((W - 188, H - 88), "REC · HIGHLIGHT CUT", font=F_TINY, fill=(255, 160, 178, 240))

    elif visual_style == "anime-review":
        # Energetic Anime/Manga radial speedlines around outer edges + real Studio Shiba Fox Host!
        cx_s, cy_s = W // 2, H // 2
        for k in range(28):
            ang = (k / 28.0) * math.tau + (total_t * 0.35)
            r1 = 460 + (k % 3) * 35
            r2 = 760
            x1, y1 = cx_s + math.cos(ang) * r1, cy_s + math.sin(ang) * r1
            x2, y2 = cx_s + math.cos(ang) * r2, cy_s + math.sin(ang) * r2
            col = (255, 107, 157, 92) if k % 2 == 0 else (56, 189, 248, 84)
            draw.line([x1, y1, x2, y2], fill=col, width=3)
        draw.rounded_rectangle([W - 250, 114, W - 34, 150], radius=12, fill=(26, 12, 42, 220), outline=(255, 107, 157, 240), width=2)
        draw.text((W - 234, 123), "ANIME · CARTOON REVIEW", font=F_TINY, fill=(255, 178, 212, 255))
        pose = "shock" if sc["type"] == "context" else ("happy" if sc["type"] == "verdict" else ("phone" if sc["type"] == "focal" else "talk"))
        animator_2d.paste_animated_sprite(ov, "anime_host", pose, W - 155, 975, 360, total_t, talk_amp, flip=False)

    elif visual_style in ("stickman", "boxman", "clay", "animal"):
        # Full expressive 2D Character Presenter positioned cleanly without overlapping text/captions!
        if sc["type"] in ("context", "insight", "verdict"):
            draw_2d_character(draw, visual_style, W // 2, 565, 1.28, total_t, talk_amp, sc["type"])
        elif sc["type"] == "chart":
            draw_2d_character(draw, visual_style, W - 132, 855, 0.92, total_t, talk_amp, sc["type"])
        else:
            draw_2d_character(draw, visual_style, W - 124, 875, 0.86, total_t, talk_amp, sc["type"])


def draw_overlay_frame(scrim_base, sc, p, local_t, total_t, total_sec, meta, thumb_img, channel_handle, visual_style="real-human", talk_amp=0.0):
    ov = scrim_base.copy()
    draw = ImageDraw.Draw(ov)
    enter = ease_out(min(1.0, p * 4.5))
    slide_y = int((1.0 - enter) * 22)

    if sc["type"] == "focal":
        lines = wrap_text(draw, sc["title"], F_HOOK, W - 76)
        hy = 112 + slide_y
        for ln in lines[:2]:
            draw.text((40, hy + 2), ln, font=F_HOOK, fill=(0, 0, 0, 215))
            draw.text((38, hy), ln, font=F_HOOK, fill=(255, 255, 255, 255))
            hy += 48

        if thumb_img is not None:
            vx, vy, vw, vh = 48, hy + 14, W - 96, 320
            zoomed = crop_cover(thumb_img, vw, vh, zoom=1.02 + p * 0.10).convert("RGBA")
            ov.paste(zoomed, (vx, vy))
            draw.rounded_rectangle([vx, vy, vx + vw, vy + vh], radius=16, outline=(255, 92, 119, 245), width=4)
            draw.rounded_rectangle([vx + 14, vy + 14, vx + 240, vy + 44], radius=8, fill=(235, 58, 88, 235))
            badge_txt = "● KEY SCENE REVIEW" if visual_style in ("movie-review", "anime-review") else "● VIRAL CASE STUDY"
            draw.text((vx + 24, vy + 21), badge_txt, font=F_TINY, fill=(255, 255, 255, 255))
            credit = f"Ref: {meta.get('sourceCredit','@YouTube')} · {meta.get('viewsLabel','')}"
            cw, _ = text_size(draw, credit, F_TINY)
            draw.rounded_rectangle([vx + 14, vy + vh - 42, vx + 32 + cw, vy + vh - 12], radius=8, fill=(8, 12, 22, 225))
            draw.text((vx + 22, vy + vh - 36), credit, font=F_TINY, fill=(235, 240, 255, 255))

        # Real-Human / Review mode: NO giant paragraph text box — let real footage + Pop Captions own the screen!

    elif sc["type"] in ("context", "insight"):
        tag = "HIDDEN INSIGHT" if sc["type"] == "insight" else "THE REAL TRAP"
        draw.rounded_rectangle([42, 114 + slide_y, 230, 146 + slide_y], radius=10, fill=(124, 92, 255, 220))
        draw.text((56, 122 + slide_y), tag, font=F_TINY, fill=(255, 255, 255, 255))

        tlines = wrap_text(draw, sc["title"], F_TITLE, W - 84)
        ty = 158 + slide_y
        for ln in tlines[:2]:
            draw.text((44, ty + 3), ln, font=F_TITLE, fill=(0, 0, 0, 225))
            draw.text((42, ty), ln, font=F_TITLE, fill=(255, 255, 255, 255))
            ty += 48
        # Middle 260..1040 stays 100% OPEN so real-human / review action fills the screen cleanly!

    elif sc["type"] == "chart":
        tlines = wrap_text(draw, sc["title"], F_TITLE, W - 84)
        ty = 118 + slide_y
        for ln in tlines[:2]:
            draw.text((44, ty + 3), ln, font=F_TITLE, fill=(0, 0, 0, 225))
            draw.text((42, ty), ln, font=F_TITLE, fill=(255, 255, 255, 255))
            ty += 50

        card_y, card_h = ty + 20, 380
        draw.rounded_rectangle([44, card_y, W - 44, card_y + card_h], radius=22, fill=(10, 14, 26, 175), outline=(46, 229, 157, 175), width=2)

        grow = ease_out(clamp((p - 0.04) / 0.42, 0.0, 1.0))
        val_a, val_b = int(sc.get("chartValA", 22)), int(sc.get("chartValB", 89))
        base_y, max_bh = card_y + card_h - 72, 210

        ha = max(12, int((val_a / 100.0) * max_bh * grow))
        draw.rounded_rectangle([128, base_y - ha, 282, base_y], radius=14, fill=(255, 92, 119, 235))
        ta = f"{int(round(val_a * grow))}%"
        tw_a, _ = text_size(draw, ta, F_NUM)
        draw.text((205 - tw_a // 2, base_y - ha - 44), ta, font=F_NUM, fill=(255, 138, 158, 255))
        la_w, _ = text_size(draw, sc.get("chartLabelA", "Before"), F_SMALL)
        draw.text((205 - la_w // 2, base_y + 16), sc.get("chartLabelA", "Before"), font=F_SMALL, fill=(230, 236, 252, 255))

        hb = max(12, int((val_b / 100.0) * max_bh * grow))
        draw.rounded_rectangle([438, base_y - hb, 592, base_y], radius=14, fill=(46, 229, 157, 235))
        tb = f"{int(round(val_b * grow))}%"
        tw_b, _ = text_size(draw, tb, F_NUM)
        draw.text((515 - tw_b // 2, base_y - hb - 44), tb, font=F_NUM, fill=(46, 229, 157, 255))
        lb_w, _ = text_size(draw, sc.get("chartLabelB", "After"), F_SMALL)
        draw.text((515 - lb_w // 2, base_y + 16), sc.get("chartLabelB", "After"), font=F_SMALL, fill=(255, 255, 255, 255))

    elif sc["type"] == "steps":
        tlines = wrap_text(draw, sc["title"], F_TITLE, W - 84)
        ty = 160 + slide_y
        for ln in tlines[:2]:
            draw.text((44, ty + 3), ln, font=F_TITLE, fill=(0, 0, 0, 225))
            draw.text((42, ty), ln, font=F_TITLE, fill=(255, 255, 255, 255))
            ty += 50

        sy = ty + 18
        for idx_st, st_txt in enumerate((sc.get("steps") or [])[:3]):
            sp = ease_out(clamp((p - idx_st * 0.22) / 0.24, 0.0, 1.0))
            if sp > 0.02:
                ox = int((1.0 - sp) * 36)
                oc = (46, 229, 157, 235) if idx_st == 2 else (124, 92, 255, 225)
                draw.rounded_rectangle([44 + ox, sy, W - 44 + ox, sy + 76], radius=16, fill=(10, 14, 28, 168), outline=oc, width=2)
                draw.rounded_rectangle([58 + ox, sy + 16, 102 + ox, sy + 60], radius=11, fill=oc)
                draw.text((67 + ox, sy + 24), f"0{idx_st + 1}", font=F_STEP, fill=(9, 20, 17, 255) if idx_st == 2 else (255, 255, 255, 255))
                short_st = st_txt if len(st_txt) <= 42 else st_txt[:40].rsplit(" ", 1)[0] + "..."
                draw.text((118 + ox, sy + 24), short_st, font=F_STEP, fill=(255, 255, 255, 255))
            sy += 90

    elif sc["type"] == "verdict":
        vlines = wrap_text(draw, sc["title"], F_BIG, W - 84)
        vy = 185 + slide_y
        for ln in vlines[:3]:
            lw, _ = text_size(draw, ln, F_BIG)
            draw.text((W // 2 - lw // 2 + 3, vy + 3), ln, font=F_BIG, fill=(0, 0, 0, 225))
            draw.text((W // 2 - lw // 2, vy), ln, font=F_BIG, fill=(255, 255, 255, 255))
            vy += 58

        pulse = int(math.sin(total_t * 5) * 10)
        draw.rounded_rectangle([110 - pulse, 845, W - 110 + pulse, 918], radius=18, fill=(25, 184, 122, 235))
        ct = "SAVE THIS & COMMENT BELOW"
        cw, _ = text_size(draw, ct, F_STEP)
        draw.text((W // 2 - cw // 2, 868), ct, font=F_STEP, fill=(7, 20, 15, 255))

    # Draw Cinema Review / Anime FX layer
    draw_style_fx(ov, draw, visual_style, sc, total_t, talk_amp)

    draw_pop_captions_rgba(draw, sc.get("spoken") or sc.get("body"), p)
    draw_hud_rgba(draw, total_t / total_sec, sc.get("label", "01"), total_t, total_sec, channel_handle)

    if local_t < 0.14:
        fa = int((1.0 - local_t / 0.14) * 70)
        flash = Image.new("RGBA", (W, H), (220, 210, 255, fa))
        ov = Image.alpha_composite(ov, flash)

    return ov

def render_animated_photo_frame(base_img, sc, p, local_t, total_t, total_sec, visual_style, channel_handle, talk_amp):
    """Turn a per-sentence pre-generated or user-uploaded Storyboard image into silky-smooth 30fps Cinema Motion."""
    shot = sc.get("overrideShot") or "wide"
    ep = animator_2d.ease_in_out_sine(p)
    handheld_x = math.sin(total_t * 0.75) * 2.0
    handheld_y = math.cos(total_t * 0.65) * 1.6

    if shot == "closeup":
        zoom = 1.08 + ep * 0.10
        cx, cy = W * 0.49, H * 0.47
    elif shot == "track":
        zoom = 1.07 + ep * 0.06
        cx, cy = W * (0.46 + ep * 0.08), H * 0.50
    elif shot == "hero":
        zoom = 1.10 + ep * 0.08
        cx, cy = W * 0.50, H * 0.48
    else:
        zoom = 1.02 + ep * 0.08
        cx, cy = W * 0.50, H * 0.50

    frame = animator_2d.apply_cinema_camera(base_img, zoom, cx, cy, handheld_x, handheld_y)
    dr = ImageDraw.Draw(frame)
    animator_2d.draw_foreground_cinema_fx(dr, visual_style, total_t, ep, shot in ("closeup", "hero"))
    draw_pop_captions_rgba(dr, sc.get("spoken") or sc.get("body"), p)
    draw_hud_rgba(dr, total_t / max(0.1, total_sec), sc.get("label", "01"), total_t, total_sec, channel_handle)
    return frame


def render_real_mp4(job):
    out_mp4 = job["outputPath"]
    work_dir = os.path.dirname(out_mp4)
    os.makedirs(work_dir, exist_ok=True)

    meta = job.get("meta") or {}
    voice = job.get("voice", "en-US-BrianNeural")
    rate = job.get("rate", "+5%")
    bgm_style = job.get("bgmStyle", "doc-pulse")
    render_mode = job.get("renderMode", "full")
    visual_style = job.get("visualStyle", "real-human")
    is_blockframe_3d = (visual_style == "blockframe_3d")
    is_wwe_3d = (visual_style == "wwe_stickman_3d")
    char_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "characters", visual_style)
    char_video_buckets = find_emotion_video_clips(char_dir)
    use_muse_video_clips = len(char_video_buckets) > 0
    is_custom_char_dir = os.path.isdir(char_dir)
    is_real_drama = (visual_style == "real-drama")
    is_2d_story = (not use_muse_video_clips) and (
        is_blockframe_3d or is_wwe_3d or (visual_style in animator_2d.CINEMA_2D_STYLES) or is_custom_char_dir
    )

    # If user generated per-sentence storyboard beats, drive the entire video sentence-by-sentence!
    raw_sb = job.get("sentenceStoryboard") or []
    use_sentence_sb = isinstance(raw_sb, list) and len(raw_sb) >= 2
    sb_images = {}

    if use_sentence_sb:
        total_sb = len(raw_sb)
        scenes = []
        for idx_s, s in enumerate(raw_sb):
            txt = str(s.get("text") or "").strip()
            if not txt:
                continue
            sc_obj = {
                "type": s.get("sceneType") or "context",
                "label": s.get("sceneLabel") or f"CÂU {idx_s + 1:02d}/{total_sb:02d}",
                "title": s.get("title") or " ".join(txt.split()[:6]).upper(),
                "body": txt,
                "spoken": txt,
                "overrideAction": s.get("action") or "eureka_reveal",
                "overridePose": s.get("pose") or "talk",
                "overrideShot": s.get("cameraShot") or "wide",
                "isCustomImage": bool(s.get("isCustomImage")),
                "imagePath": s.get("imagePath") or "",
                "chartLabelA": "Old Way",
                "chartValA": 24,
                "chartLabelB": "+7% System",
                "chartValB": 91,
                "steps": ["Cut noise fast", "Lock daily system", "Measure real proof"]
            }
            if sc_obj["imagePath"] and os.path.exists(sc_obj["imagePath"]):
                try:
                    im_raw = Image.open(sc_obj["imagePath"]).convert("RGBA")
                    sb_images[len(scenes)] = crop_cover(im_raw, W, H, zoom=1.0).convert("RGBA")
                except Exception:
                    pass
            scenes.append(sc_obj)
        if not scenes:
            use_sentence_sb = False
            scenes = job["scenes"]
    else:
        scenes = job["scenes"]

    # Fast 15s preview test mode: cap to first 3 scenes so test renders finish in ~5-8 seconds!
    if render_mode == "fast" and len(scenes) > 3:
        scenes = scenes[:3]

    broll_paths = [p for p in (job.get("brollPaths") or []) if os.path.exists(p)]
    has_scene_clips = any(bool(sc.get("clipPaths")) for sc in scenes)
    if not is_2d_story and not use_muse_video_clips and not use_sentence_sb and not broll_paths and not has_scene_clips:
        raise RuntimeError("Thiếu video/ảnh nền (Real-Human B-Roll)!")

    # 1. Voices & Audio mix (PARALLEL TTS!)
    emit_progress(10, f"Đang tạo giọng Mỹ song song ({len(scenes)} phân cảnh)...")
    voice_files = resolve_scene_voices(scenes, voice, rate, work_dir)
    emit_progress(22, "Đang trộn giọng Mỹ + nhạc nền + SFX...")
    scene_audios = [decode_mp3_to_float(vf) for vf in voice_files]
    voice_lead_sec = 0.16
    if render_mode in ("short35", "natural"):
        scene_audios = [trim_voice_silence(a) for a in scene_audios]
        pad_each = 0.14 if (not use_sentence_sb) else 0.20
        voice_lead_sec = 0.08
    else:
        pad_each = 0.28 if use_sentence_sb else 0.55
    scene_durs = [len(a) / SR + pad_each for a in scene_audios]

    if render_mode == "fast":
        total_now = sum(scene_durs)
        if total_now > 16.0:
            scale = 15.0 / total_now
            scene_durs = [max(2.5, d * scale) for d in scene_durs]
    elif render_mode == "short35":
        total_now = sum(scene_durs)
        if total_now > 39.5:
            min_durs = [len(a) / SR + 0.12 for a in scene_audios]
            min_total = sum(min_durs)
            if min_total <= 39.2:
                excess = total_now - 39.0
                pad_total = max(0.01, total_now - min_total)
                scene_durs = [
                    max(md, d - excess * ((d - md) / pad_total))
                    for d, md in zip(scene_durs, min_durs)
                ]
            else:
                scale = 39.0 / total_now
                scene_durs = [max(2.0 if use_sentence_sb else 3.2, d * scale) for d in scene_durs]
        elif total_now < 25.0:
            # Keep natural timing for 25-39.5s shorts; only pad very short scripts up to ~26s
            extra = (26.0 - total_now) / max(1, len(scene_durs))
            scene_durs = [d + extra for d in scene_durs]
    elif render_mode == "natural":
        pass
    elif render_mode == "full":
        total_now = sum(scene_durs)
        if total_now < 65.5:
            extra = (66.0 - total_now) / len(scene_durs)
            scene_durs = [d + extra for d in scene_durs]

    audio_wav = os.path.join(work_dir, "real_mix.wav")
    total_sec = build_mixed_audio(scene_audios, scene_durs, bgm_style, audio_wav, scenes=scenes, voice_lead_sec=voice_lead_sec)

    thumb_path = job.get("thumbPath") or ""
    thumb_img = Image.open(thumb_path).convert("RGB") if (thumb_path and os.path.exists(thumb_path)) else None
    scrim_base = make_scrim_rgba()
    channel_handle = job.get("channelHandle", "vibestudio.us")
    fonts_pack = (F_HOOK, F_TITLE, F_STEP, F_NUM, F_SMALL, F_BADGE, F_TINY)

    # 2. Setup FFmpeg pipeline:
    # - Sentence Storyboard OR 2D/3D Character Modes: Direct 24fps Cinema RGB24 Animation -> H.264 + AAC
    # - Muse Emotion Video Pool OR Real-Human Drama / Review Modes: FFmpeg C overlay onto real .mp4 cuts
    use_scene_video_pipe = use_muse_video_clips or has_scene_clips or is_real_drama
    direct_rgb_pipe = (not use_scene_video_pipe) and (is_2d_story or (use_sentence_sb and len(sb_images) > 0))
    if direct_rgb_pipe:
        n_clips_used = max(len(scenes), len(broll_paths), 6)
        total_cuts = len(scenes) if use_sentence_sb else int(math.ceil(total_sec / 1.85))
        cmd = [
            FFMPEG, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
            "-i", audio_wav,
            "-c:v", "libx264", "-preset", "ultrafast", "-threads", "0", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            out_mp4
        ]
    elif use_scene_video_pipe:
        cut_len = 3.8
        concat_txt, n_clips_used, total_cuts = prepare_scene_video_concat(
            scenes, scene_durs, char_video_buckets if use_muse_video_clips else {}, broll_paths, cut_len, work_dir
        )
        cmd = [
            FFMPEG, "-y",
            "-f", "concat", "-safe", "0", "-i", concat_txt,
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgba", "-r", str(FPS), "-i", "-",
            "-i", audio_wav,
            "-filter_complex", "[0:v][1:v]overlay=0:0:shortest=1[v]",
            "-map", "[v]", "-map", "2:a",
            "-c:v", "libx264", "-preset", "ultrafast", "-threads", "0", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            out_mp4
        ]
    else:
        cut_len = 2.6 if visual_style == "movie-review" else (2.8 if visual_style == "anime-review" else 3.8)
        concat_txt, n_clips_used, total_cuts = prepare_broll_cuts_concat(broll_paths, total_sec, cut_len, work_dir)
        cmd = [
            FFMPEG, "-y",
            "-f", "concat", "-safe", "0", "-i", concat_txt,
            "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}", "-pix_fmt", "rgba", "-r", str(FPS), "-i", "-",
            "-i", audio_wav,
            "-filter_complex", "[0:v][1:v]overlay=0:0:shortest=1[v]",
            "-map", "[v]", "-map", "2:a",
            "-c:v", "libx264", "-preset", "ultrafast", "-threads", "0", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            out_mp4
        ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    total_frames = int(math.ceil(total_sec * FPS))
    scene_bounds = []
    acc = 0.0
    for d in scene_durs:
        scene_bounds.append((acc, acc + d))
        acc += d

    smooth_amp = 0.0
    last_scene_idx = 0
    prev_scene_end_rgb = None
    dissolve_dur = 0.24

    for fidx in range(total_frames):
        if fidx % 24 == 0:
            pct_now = 26 + int((fidx / max(1, total_frames)) * 70)
            emit_progress(pct_now, f"Đang dựng khung hình {fidx}/{total_frames} ({int(fidx/FPS)}s/{int(total_sec)}s)...")
        t = fidx / FPS
        s_idx = len(scenes) - 1
        s_start, s_end = scene_bounds[-1]
        for i, (a, b) in enumerate(scene_bounds):
            if t < b:
                s_idx, s_start, s_end = i, a, b
                break
        sc = scenes[s_idx]
        local_t = t - s_start
        p = clamp(local_t / max(0.1, s_end - s_start), 0.0, 1.0)
        # Smooth EMA voice amplitude envelope (ZERO jittery frame-to-frame spikes!)
        arr = scene_audios[s_idx]
        sample_pos = int(max(0.0, local_t - 0.18) * SR)
        win_end = min(len(arr), sample_pos + int(SR / 10))
        raw_amp = float(clamp(np.mean(np.abs(arr[sample_pos:win_end])) * 4.5, 0.0, 1.0)) if win_end > sample_pos else 0.0
        smooth_amp = smooth_amp * 0.80 + raw_amp * 0.20
        talk_amp = smooth_amp

        if direct_rgb_pipe:
            # If user uploaded custom image OR non-2D style with storyboard image -> animate that photo directly!
            if use_sentence_sb and (s_idx in sb_images) and (sc.get("isCustomImage") or not is_2d_story):
                ov = render_animated_photo_frame(
                    sb_images[s_idx], sc, p, local_t, t, total_sec, visual_style, channel_handle, talk_amp
                )
            elif is_blockframe_3d:
                # True 3D Blockframe Cinema Engine (7 Director Principles · Clean Jexario-grade captions, NO HUD clutter!)
                ov = blockframe_3d.render_blockframe_3d_frame(
                    sc, s_idx, p, local_t, t, total_sec, talk_amp, (F_JEXARIO,)
                )
            elif is_wwe_3d:
                # True 3D WWE Ring & 2-Stickman Match / WWE Exposed Simulation Engine
                ov = wwe_ring_3d.render_wwe_3d_frame(
                    sc, s_idx, p, local_t, t, total_sec, talk_amp, (F_JEXARIO,), meta=meta
                )
            else:
                # ALL 6 Studio Characters unified under the exact same 7 Director Principles + Clean Cinema Captions!
                ov = animator_2d.render_2d_action_frame(
                    visual_style if is_2d_story else "noir_detective",
                    sc, p, local_t, t, total_sec, meta, thumb_img, channel_handle, talk_amp, fonts_pack
                )
                blockframe_3d.draw_clean_jexario_caption(ov, sc.get("spoken") or sc.get("body"), p, F_JEXARIO)
            cur_rgb = ov.convert("RGB")
            if s_idx != last_scene_idx:
                last_scene_idx = s_idx
            if prev_scene_end_rgb is not None and local_t < dissolve_dur:
                alpha_blend = animator_2d.ease_in_out_sine(local_t / dissolve_dur)
                out_rgb = Image.blend(prev_scene_end_rgb, cur_rgb, alpha_blend)
            else:
                out_rgb = cur_rgb
            if (s_end - t) <= (1.5 / FPS):
                prev_scene_end_rgb = cur_rgb.copy()
            proc.stdin.write(out_rgb.tobytes())
        elif use_scene_video_pipe:
            ov = draw_clean_drama_overlay(scrim_base, sc, p, local_t, t, total_sec, channel_handle)
            proc.stdin.write(ov.tobytes())
        else:
            ov = draw_overlay_frame(scrim_base, sc, p, local_t, t, total_sec, meta, thumb_img, channel_handle, visual_style, talk_amp)
            proc.stdin.write(ov.tobytes())

    proc.stdin.close()
    ret = proc.wait()
    try: os.remove(audio_wav)
    except OSError: pass

    if ret != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"FFmpeg render thất bại (exit={ret})")

    return {
        "ok": True,
        "outputPath": out_mp4,
        "durationSec": round(total_sec, 2),
        "sizeMB": round(os.path.getsize(out_mp4) / (1024 * 1024), 2),
        "brollClipsUsed": n_clips_used,
        "totalCuts": total_cuts,
        "visualStyle": visual_style,
        "sentenceAnimatedCount": len(scenes) if use_sentence_sb else 0
    }

if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if len(sys.argv) < 2:
        sys.stderr.write("Usage: mp4_renderer.py <job.json>\n")
        sys.exit(1)
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        job = json.load(f)
    res = render_real_mp4(job)
    print(json.dumps(res, ensure_ascii=True))
