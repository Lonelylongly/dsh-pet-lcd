"""Build 480x480 JPEG state animation assets for dsh-pet-lcd.

Inputs are frame sequences decoded from the dsh-pet WebM assets (15 fps) under
$DSH_PET_LCD_SRC_STATES/<state>/f_0001.png (or <plugin>/source_states if unset).
Output goes to <plugin>/assets/states/<state>/NNNN.jpg.

Visual design: dark deep-sea porthole + luminous bubble ring + drifting
bubbles + twinkling stars + soft bloom; the desktop-pet character is keyed
out of its black-background WebM frames and composited in the middle.
"""
from __future__ import annotations
import math, os, sys, time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

W = H = 480
FPS = 15
TAU = math.pi * 2.0

PLUGIN = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("DSH_PET_LCD_SRC_STATES", str(PLUGIN / "source_states")))
DST = PLUGIN / "assets" / "states"

# common mapping of the 640x360 source into the 480x480 canvas
# (union bbox of all 7 animations is x 160..471, y 4..339)
CROP_X0 = 103
CROP_Y0 = -41      # 41 px top padding
CROP_PAD_TOP = 41
CROP_LEFT = 103
CROP_SIDE = 425    # 425x425 source square -> 480x480 (1.129x)
CROP_RIGHT_PAD = 640 - CROP_LEFT - CROP_SIDE   # 112
CROP_BOTTOM_PAD = CROP_SIDE - CROP_PAD_TOP - 360  # 24
assert CROP_RIGHT_PAD >= 0 and CROP_BOTTOM_PAD >= 0

CIRC_CX, CIRC_CY, CIRC_R = 240.0, 238.0, 214.0
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
XX += 0.5
YY += 0.5


def build_static():
    yn = YY / (H - 1)
    top = np.array([5, 16, 33], np.float32)
    mid = np.array([5, 18, 36], np.float32)
    bot = np.array([1, 4, 10], np.float32)
    bg = np.empty((H, W, 3), np.float32)
    lower = yn >= 0.5
    bg[:] = np.where(lower[..., None], mid + (bot - mid) * ((yn - 0.5) / 0.5)[..., None],
                     top + (mid - top) * (yn / 0.5)[..., None])

    rr = np.sqrt((XX - 240) ** 2 + (YY - 245) ** 2) / 330.0
    vig = np.clip(1.02 - 0.55 * rr ** 2.2, 0.25, 1.0).astype(np.float32)
    bg *= vig[..., None]

    d = np.sqrt((XX - CIRC_CX) ** 2 + (YY - CIRC_CY) ** 2)
    bg += np.exp(-(d / 168.0) ** 2)[..., None] * np.array([8, 34, 62], np.float32)
    bg += (np.clip(1.0 - d / CIRC_R, 0.0, 1.0) ** 1.6)[..., None] * np.array([9, 36, 62], np.float32)
    halo = np.exp(-((d - CIRC_R) / 22.0) ** 2) * 0.30 + np.exp(-((d - CIRC_R) / 60.0) ** 2) * 0.10
    bg += halo[..., None] * np.array([12, 58, 110], np.float32)

    dx = XX - 240.0
    dy = YY + 40.0
    ang = np.arctan2(dx, dy)
    ray = np.zeros_like(ang)
    for ra, rw, rs in [(-0.52, 0.10, 0.72), (-0.2, 0.055, 0.5), (0.07, 0.13, 0.6),
                       (0.33, 0.075, 0.66), (0.58, 0.115, 0.58)]:
        ray += np.exp(-((ang - ra) / rw) ** 2) * rs
    rays = ray * np.exp(-np.clip(YY, 0, None) / 300.0)
    bg += rays[..., None] * np.array([5, 20, 38], np.float32)

    sheen = np.exp(-((YY - 430.0) / 28.0) ** 2) * np.exp(-((XX - 244.0) / 130.0) ** 2)
    bg += sheen[..., None] * np.array([5, 20, 35], np.float32)

    rng = np.random.default_rng(20261219)
    dust = np.zeros((H, W), np.float32)
    for _ in range(46):
        sx = rng.uniform(8, W - 8); sy = rng.uniform(8, H - 8)
        if (sx - 244) ** 2 / 180 ** 2 + (sy - 260) ** 2 / 195 ** 2 < 1.0:
            continue
        amp = rng.uniform(0.12, 0.45)
        dust += amp * np.exp(-((XX - sx) ** 2 + (YY - sy) ** 2) / (2 * rng.uniform(0.6, 1.25) ** 2))
    bg += dust[..., None] * np.array([110, 175, 235], np.float32)
    return bg.astype(np.float32)


BG_STATIC = build_static()

# Bubbles rising: (x, phase, cycles, radius, alpha, wobble_amp, wobble_cycles, wobble_phase)
RISE = [
    (32, 0.08, 1, 3.4, 0.64, 5.0, 0.8, 0.3), (66, 0.55, 1, 2.2, 0.55, 4.0, 1.0, 1.1),
    (99, 0.80, 1, 4.2, 0.50, 6.0, 1.2, 2.2), (141, 0.32, 1, 2.6, 0.60, 5.0, 0.7, 0.7),
    (182, 0.93, 1, 3.1, 0.48, 4.0, 1.1, 2.6), (322, 0.14, 1, 3.5, 0.54, 6.0, 0.9, 1.0),
    (356, 0.66, 1, 2.3, 0.58, 4.0, 1.2, 2.0), (397, 0.42, 1, 4.0, 0.50, 7.0, 0.8, 0.4),
    (434, 0.86, 1, 2.8, 0.58, 5.0, 1.0, 1.4), (459, 0.23, 1, 2.0, 0.55, 4.0, 1.3, 2.8),
    (30, 0.41, 2, 1.9, 0.44, 3.0, 1.1, 1.7), (462, 0.60, 2, 1.8, 0.46, 3.0, 1.0, 0.5),
    (85, 0.20, 2, 1.6, 0.42, 3.0, 1.4, 2.4), (371, 0.30, 2, 1.7, 0.42, 3.0, 1.2, 0.9),
    (116, 0.62, 2, 1.4, 0.40, 2.5, 1.1, 0.2), (341, 0.85, 2, 1.5, 0.40, 2.5, 1.3, 2.9),
    (210, 0.72, 1, 1.8, 0.42, 3.0, 1.0, 1.9), (280, 0.45, 1, 2.2, 0.44, 4.0, 1.1, 0.6),
]
FLOATERS = [
    (48, 365, 9.0, 0.30, 5.0, 7.0, 1, 0.4), (434, 118, 12.0, 0.20, 6.0, 9.0, 1, 2.1),
    (425, 342, 5.5, 0.42, 4.0, 6.0, 1, 4.0), (65, 148, 6.5, 0.38, 4.0, 8.0, 1, 1.3),
    (235, 36, 3.6, 0.48, 4.0, 4.0, 1, 3.2), (100, 428, 4.2, 0.40, 4.0, 4.0, 1, 5.1),
    (379, 44, 4.4, 0.38, 5.0, 4.0, 1, 0.8), (304, 446, 6.0, 0.24, 5.0, 4.0, 1, 2.7),
]
SPARKLES = [
    (58, 95, 10.0, 0.2, 1, 0.95), (421, 78, 12.0, 2.1, 1, 0.95),
    (44, 286, 7.0, 4.1, 1, 0.75), (434, 300, 8.0, 1.35, 1, 0.85),
    (192, 32, 6.0, 3.4, 1, 0.7), (308, 28, 7.0, 5.0, 1, 0.8),
    (82, 422, 6.0, 2.7, 1, 0.75), (407, 430, 7.0, 0.9, 1, 0.8),
    (36, 190, 4.5, 3.0, 2, 0.7), (447, 205, 4.5, 1.1, 2, 0.7),
]


def draw_bubble(im, cx, cy, r, alpha, tint=(128, 205, 255), fill=(55, 130, 215)):
    if alpha <= 0.002 or r < 0.4:
        return
    pad = 2.5
    x0 = max(0, int(math.floor(cx - r - pad))); x1 = min(W, int(math.ceil(cx + r + pad)) + 1)
    y0 = max(0, int(math.floor(cy - r - pad))); y1 = min(H, int(math.ceil(cy + r + pad)) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    x = XX[y0:y1, x0:x1] - cx; y = YY[y0:y1, x0:x1] - cy
    d = np.sqrt(x * x + y * y)
    inside = np.clip((r - d) / 1.2 + 0.5, 0.0, 1.0)
    region = im[y0:y1, x0:x1]
    region += (inside * alpha * 0.13)[..., None] * np.asarray(fill, np.float32)
    rim = np.exp(-((d - (r - 0.35)) / (0.62 + r * 0.065)) ** 2) * alpha * 0.82
    region += rim[..., None] * np.asarray(tint, np.float32)
    if r >= 2.4:
        hx = x + r * 0.36; hy = y + r * 0.42
        hi = np.exp(-(hx * hx / (2 * (r * 0.22) ** 2) + hy * hy / (2 * (r * 0.165) ** 2)))
        region += (hi * alpha * 0.75)[..., None] * np.array([245, 250, 255], np.float32)
        hx2 = x - r * 0.38; hy2 = y - r * 0.46
        hi2 = np.exp(-(hx2 * hx2 / (2 * (r * 0.30) ** 2) + hy2 * hy2 / (2 * (r * 0.12) ** 2)))
        region += (hi2 * alpha * 0.28)[..., None] * np.asarray(tint, np.float32)


def draw_sparkle(im, cx, cy, size, strength, color=(190, 235, 255)):
    if strength <= 0.02:
        return
    lim = size * 1.8
    x0 = max(0, int(cx - lim)); x1 = min(W, int(cx + lim) + 1)
    y0 = max(0, int(cy - lim)); y1 = min(H, int(cy + lim) + 1)
    x = XX[y0:y1, x0:x1] - cx; y = YY[y0:y1, x0:x1] - cy
    core_w = max(0.8, size * 0.10)
    core = np.exp(-(x * x + y * y) / (2 * core_w ** 2))
    arm_w = max(0.55, size * 0.055)
    h_arm = np.exp(-(y * y) / (2 * arm_w ** 2)) * np.exp(-(x * x) / (2 * (size * 0.62) ** 2))
    v_arm = np.exp(-(x * x) / (2 * arm_w ** 2)) * np.exp(-(y * y) / (2 * (size * 0.62) ** 2))
    halo = np.exp(-(x * x + y * y) / (2 * (size * 0.62) ** 2)) * 0.18
    g = (core * 0.9 + (h_arm + v_arm) * 0.75 + halo) * strength
    im[y0:y1, x0:x1] += g[..., None] * np.asarray(color, np.float32)


def dynamic_background(t, n):
    im = BG_STATIC.copy()
    ph = TAU * t / float(n)
    d = np.sqrt((XX - CIRC_CX) ** 2 + (YY - CIRC_CY) ** 2)
    theta = np.arctan2(YY - CIRC_CY, XX - CIRC_CX)
    sheen = 0.70 + 0.30 * np.cos(2.0 * theta - 2.0 * ph + 1.2)
    pulse = 0.92 + 0.08 * math.sin(2 * ph + 0.4)
    rim = np.exp(-((d - (CIRC_R - 0.4)) / 1.05) ** 2) * 0.78
    rim2 = np.exp(-((d - (CIRC_R + 5.5)) / 5.0) ** 2) * 0.11
    inner = np.exp(-((d - (CIRC_R - 13.0)) / 0.8) ** 2) * 0.22 * (0.6 + 0.4 * np.cos(2.0 * theta - 2.0 * ph - 0.7))
    im += ((rim + rim2) * sheen * pulse + inner)[..., None] * np.array([110, 205, 255], np.float32)

    for (cx, cy, r, alpha, ax, ay, cycles, phase) in FLOATERS:
        a = alpha * (0.72 + 0.28 * math.sin(cycles * ph + phase))
        draw_bubble(im, cx + ax * math.sin(ph + phase * 0.7), cy + ay * math.cos(ph + phase), r, a)
    for (bx, phase, cycles, r, alpha, wob, wobk, wobph) in RISE:
        p = (t / float(n) * cycles + phase) % 1.0
        y = H + 24.0 - p * (H + 48.0)
        x = bx + wob * math.sin(TAU * p * wobk + wobph)
        rr = r * (0.78 + 0.22 * math.sin(math.pi * p))
        draw_bubble(im, x, y, rr, alpha * (math.sin(math.pi * p) ** 1.1))
    for (cx, cy, size, phase, cycles, amp) in SPARKLES:
        s = 0.5 + 0.5 * math.sin(cycles * ph + phase)
        draw_sparkle(im, cx, cy, size, (s ** 4) * amp)

    pool = np.exp(-((XX - 244.0) / 106.0) ** 2 - ((YY - 428.0) / 9.0) ** 2)
    im += pool[..., None] * np.array([10, 42, 72], np.float32) * (0.9 + 0.1 * math.sin(2 * ph + 0.3))
    for k, ry in enumerate([428.0, 438.0]):
        e = np.sqrt(((XX - 244.0) / (100.0 + 22.0 * k)) ** 2 + ((YY - ry) / (5.0 + 2.0 * k)) ** 2)
        ripple = np.exp(-((e - 1.0) / 0.02) ** 2) * (0.10 if k == 0 else 0.055)
        im += ripple[..., None] * np.array([110, 190, 250], np.float32)
    return im


def load_char(path: Path):
    frame = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    alpha = np.clip((frame.max(axis=2) - 3.0) / 11.0, 0.0, 1.0)
    sq = np.zeros((CROP_SIDE, CROP_SIDE, 3), np.uint8)
    al = np.zeros((CROP_SIDE, CROP_SIDE), np.uint8)
    sq[CROP_PAD_TOP:CROP_PAD_TOP + 360, :, :] = np.clip(frame[:, CROP_LEFT:CROP_LEFT + CROP_SIDE, :], 0, 255).astype(np.uint8)
    al[CROP_PAD_TOP:CROP_PAD_TOP + 360, :] = np.clip(alpha[:, CROP_LEFT:CROP_LEFT + CROP_SIDE] * 255 + 0.5, 0, 255).astype(np.uint8)
    rgb = Image.fromarray(sq, "RGB").resize((W, H), Image.Resampling.LANCZOS)
    a = Image.fromarray(al, "L").resize((W, H), Image.Resampling.LANCZOS)
    return np.asarray(rgb, dtype=np.float32), np.asarray(a, dtype=np.float32) / 255.0


def render_state(tag: str, n: int):
    src = sorted((SRC / tag).glob("*.png"))
    if len(src) < 2:
        raise SystemExit(f"missing source frames for {tag}")
    n = min(n, len(src))
    out = DST / tag
    out.mkdir(parents=True, exist_ok=True)
    frames = np.empty((n, H, W, 3), dtype=np.uint8)
    t0 = time.time()
    for i in range(n):
        rgb, a = load_char(src[i])
        bg = dynamic_background(i, n)
        blur = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9)), dtype=np.float32)
        lum = blur @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        bg += lum[..., None] * np.array([0.22, 0.42, 0.62], np.float32) * 0.55
        frames[i] = np.clip(rgb + bg * (1.0 - a[..., None]) + 0.5, 0, 255).astype(np.uint8)

    # loop seam polish: dissolve the last W frames into the first W frames
    # pick W so the wrap step looks like ordinary adjacent-frame motion
    def mae(a, b): return float(np.abs(a.astype(np.float32) - b.astype(np.float32)).mean())
    adj = np.median([mae(frames[i], frames[i + 1]) for i in range(n - 1)])
    chosen = 4
    for w in (2, 3, 4, 5, 6, 8):
        if w * 3 > n: break
        seam = mae(frames[n - 1], frames[0])
        # predicted seam after crossfade (last out frame becomes original frame w-1)
        predicted = mae(frames[w - 1], frames[0])
        chosen = w
        if predicted <= max(2.5, adj * 1.8):
            break
    w = chosen
    head = frames[:w].astype(np.float32).copy()
    for k in range(w):
        a = (k + 1) / w
        a = a * a * (3 - 2 * a)
        frames[n - w + k] = np.clip((1 - a) * frames[n - w + k].astype(np.float32) + a * head[k] + 0.5, 0, 255).astype(np.uint8)

    for i in range(n):
        Image.fromarray(frames[i], "RGB").save(out / f"{i:04d}.jpg", quality=88, subsampling=0, optimize=True)
    seam = mae(frames[n - 1], frames[0])
    print(f"{tag}: {n} frames, crossfade W={w}, seam MAE={seam:.2f}, median adj={adj:.2f}, build {time.time()-t0:.1f}s", flush=True)


def main():
    DST.mkdir(parents=True, exist_ok=True)
    counts = {"idle": 150, "thinking": 150, "working": 150, "result": 150, "waiting": 150,
              "success": 150, "error": 74}
    only = sys.argv[1:] if len(sys.argv) > 1 else list(counts)
    for tag in only:
        render_state(tag, counts[tag])


if __name__ == "__main__":
    main()
