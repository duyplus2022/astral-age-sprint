#!/usr/bin/env python3
"""
Astral Age — Episode 1: The Chrome Astrolabe
Original 60-second vertical 9:16 (1080x1920) 1980s New Age space magic fantasy pilot generator.

Produces:
  - video.mp4     : 60.0s vertical 1080x1920 H.264 + AAC 48kHz stereo MP4
  - keyframes.jpg : Official 1004x886 4x2 contact sheet extracted with exact competition ffmpeg/ffprobe commands

100% original visuals (assets/scenes/shot_01..shot_08) and 100% original synthesized
1980s New Age cosmic synthesizer soundtrack generated from scratch with NumPy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import wave

import cv2
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent
SCENES_DIR = ROOT / "assets" / "scenes"

WIDTH = 1080
HEIGHT = 1920
FPS = 24
SCENE_SEC = 7.5
NUM_SCENES = 8
TOTAL_SEC = SCENE_SEC * NUM_SCENES  # 60.0 seconds exact
SCENE_FRAMES = int(round(SCENE_SEC * FPS))  # 180 frames per scene
TOTAL_FRAMES = SCENE_FRAMES * NUM_SCENES  # 1440 frames total
XFADE_FRAMES = 12  # 0.50s smooth dissolve at scene boundaries (far from 3.75s midpoints)
SAMPLE_RATE = 48000

# 8-shot pilot storyboard + camera choreography + focal glow + musical chord harmony
SCENES = [
    {
        "id": 1,
        "file": "shot_01_hook.jpg",
        "title": "The Hook — Sigil of the Pilgrim",
        "z0": 1.00, "z1": 1.075,
        "x0": 0.00, "x1": 0.00,
        "y0": 0.015, "y1": -0.015,
        "r0": 0.0, "r1": 0.0,
        "glow_xy": (0.24, 0.34),
        "glow_rgb": (100, 235, 255),
        "glow_strength": 0.14,
        "chord_hz": [146.83, 220.00, 277.18, 329.63, 369.99, 440.00],  # Dmaj9
        "bass_hz": 73.42,  # D2
        "arp_hz": [587.33, 739.99, 880.00, 1108.73, 1318.51, 880.00, 739.99, 659.25],
    },
    {
        "id": 2,
        "file": "shot_02_citadel.jpg",
        "title": "The Astral Chrome Citadel",
        "z0": 1.07, "z1": 1.00,
        "x0": -0.012, "x1": 0.012,
        "y0": 0.025, "y1": -0.022,
        "r0": 0.0, "r1": 0.0,
        "glow_xy": (0.50, 0.21),
        "glow_rgb": (255, 210, 110),
        "glow_strength": 0.15,
        "chord_hz": [164.81, 207.65, 246.94, 329.63, 369.99, 493.88],  # E/D Lydian lift
        "bass_hz": 73.42,  # D2 pedal
        "arp_hz": [659.25, 830.61, 987.77, 1174.66, 1318.51, 987.77, 830.61, 739.99],
    },
    {
        "id": 3,
        "file": "shot_03_crystal_key.jpg",
        "title": "Awakening the Crystal Key & Star-Moth",
        "z0": 1.01, "z1": 1.08,
        "x0": -0.018, "x1": 0.016,
        "y0": -0.012, "y1": 0.014,
        "r0": -0.4, "r1": 0.4,
        "glow_xy": (0.78, 0.72),
        "glow_rgb": (255, 130, 245),
        "glow_strength": 0.14,
        "chord_hz": [123.47, 185.00, 220.00, 277.18, 293.66, 369.99],  # Bm9
        "bass_hz": 61.74,  # B1
        "arp_hz": [493.88, 587.33, 739.99, 880.00, 1108.73, 880.00, 739.99, 587.33],
    },
    {
        "id": 4,
        "file": "shot_04_guardian.jpg",
        "title": "The Mirror-Chrome Sentinel Appears",
        "z0": 1.015, "z1": 1.075,
        "x0": -0.014, "x1": 0.014,
        "y0": 0.028, "y1": -0.025,
        "r0": 0.0, "r1": 0.0,
        "glow_xy": (0.67, 0.29),
        "glow_rgb": (255, 110, 235),
        "glow_strength": 0.14,
        "chord_hz": [196.00, 246.94, 293.66, 369.99, 440.00, 554.37],  # Gmaj9(#11)
        "bass_hz": 98.00,  # G2
        "arp_hz": [587.33, 739.99, 987.77, 1108.73, 1479.98, 1108.73, 987.77, 739.99],
    },
    {
        "id": 5,
        "file": "shot_05_sigils.jpg",
        "title": "Symphony of Sigils",
        "z0": 1.08, "z1": 1.01,
        "x0": 0.00, "x1": 0.00,
        "y0": -0.015, "y1": 0.015,
        "r0": -1.1, "r1": 1.1,
        "glow_xy": (0.50, 0.67),
        "glow_rgb": (255, 220, 120),
        "glow_strength": 0.16,
        "chord_hz": [164.81, 196.00, 246.94, 293.66, 369.99, 440.00],  # Em9 -> A13sus4 energy
        "bass_hz": 82.41,  # E2
        "arp_hz": [659.25, 783.99, 987.77, 1174.66, 1479.98, 1318.51, 987.77, 783.99],
    },
    {
        "id": 6,
        "file": "shot_06_starbridge.jpg",
        "title": "Crossing the Prism Starbridge",
        "z0": 1.00, "z1": 1.08,
        "x0": 0.018, "x1": -0.018,
        "y0": -0.016, "y1": 0.018,
        "r0": 0.5, "r1": -0.5,
        "glow_xy": (0.78, 0.13),
        "glow_rgb": (110, 255, 220),
        "glow_strength": 0.15,
        "chord_hz": [185.00, 220.00, 277.18, 329.63, 440.00, 493.88],  # F#m11
        "bass_hz": 92.50,  # F#2
        "arp_hz": [554.37, 659.25, 880.00, 1108.73, 1318.51, 1108.73, 880.00, 659.25],
    },
    {
        "id": 7,
        "file": "shot_07_astral_gate.jpg",
        "title": "The Astral Crescent Gate Opens",
        "z0": 1.00, "z1": 1.085,
        "x0": 0.00, "x1": 0.00,
        "y0": 0.022, "y1": -0.022,
        "r0": 0.0, "r1": 0.0,
        "glow_xy": (0.50, 0.25),
        "glow_rgb": (170, 235, 255),
        "glow_strength": 0.18,
        "chord_hz": [220.00, 277.18, 329.63, 369.99, 493.88, 587.33],  # A6/9 -> celestial peak
        "bass_hz": 110.00,  # A2
        "arp_hz": [659.25, 880.00, 1108.73, 1318.51, 1479.98, 1760.00, 1318.51, 1108.73],
    },
    {
        "id": 8,
        "file": "shot_08_finale.jpg",
        "title": "The Pilgrim Remembered",
        "z0": 1.075, "z1": 1.00,
        "x0": 0.00, "x1": 0.00,
        "y0": -0.014, "y1": 0.014,
        "r0": 0.0, "r1": 0.0,
        "glow_xy": (0.50, 0.36),
        "glow_rgb": (255, 215, 145),
        "glow_strength": 0.14,
        "chord_hz": [146.83, 220.00, 277.18, 369.99, 440.00, 587.33],  # Dmaj9(#11) resolution
        "bass_hz": 73.42,  # D2
        "arp_hz": [587.33, 739.99, 880.00, 1108.73, 1479.98, 1108.73, 880.00, 587.33],
    },
]


def smoothstep(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def synthesize_soundtrack(wav_path: pathlib.Path) -> None:
    """Synthesize an original 60.0s 1980s New Age stereo synth soundtrack from scratch."""
    total_samples = int(round(TOTAL_SEC * SAMPLE_RATE))
    t = np.arange(total_samples, dtype=np.float64) / SAMPLE_RATE
    left = np.zeros(total_samples, dtype=np.float64)
    right = np.zeros(total_samples, dtype=np.float64)

    rng = np.random.default_rng(198408)
    seg_samples = int(round(SCENE_SEC * SAMPLE_RATE))

    for idx, sc in enumerate(SCENES):
        s0 = idx * seg_samples
        s1 = min(total_samples, s0 + seg_samples + int(0.8 * SAMPLE_RATE))
        n = s1 - s0
        lt = np.arange(n, dtype=np.float64) / SAMPLE_RATE

        # Smooth swelling envelope across each 7.5s scene + gentle tail overlap
        attack = np.clip(lt / 1.15, 0.0, 1.0)
        release = np.clip((n / SAMPLE_RATE - lt) / 1.25, 0.0, 1.0)
        env = np.sin(attack * math.pi * 0.5) * np.sin(release * math.pi * 0.5)

        # 1. Lush detuned 1980s analog Juno/Prophet-style string pad
        pad_l = np.zeros(n, dtype=np.float64)
        pad_r = np.zeros(n, dtype=np.float64)
        lfo = 0.5 + 0.5 * np.sin(2.0 * math.pi * 0.17 * lt + idx * 0.9)
        for j, freq in enumerate(sc["chord_hz"]):
            detune_l = freq * (1.0 - 0.0032 - 0.0005 * (j % 3))
            detune_r = freq * (1.0 + 0.0032 + 0.0005 * ((j + 1) % 3))
            ph_l = 2.0 * math.pi * detune_l * lt + j * 0.7
            ph_r = 2.0 * math.pi * detune_r * lt + j * 1.1
            # Warm band-limited saw-triangle blend (harmonics 1..4 with LFO brightness)
            v_l = (
                np.sin(ph_l)
                + (0.38 + 0.14 * lfo) * np.sin(2.0 * ph_l)
                + (0.16 + 0.09 * lfo) * np.sin(3.0 * ph_l)
                + 0.06 * np.sin(4.0 * ph_l)
            )
            v_r = (
                np.sin(ph_r)
                + (0.38 + 0.14 * lfo) * np.sin(2.0 * ph_r)
                + (0.16 + 0.09 * lfo) * np.sin(3.0 * ph_r)
                + 0.06 * np.sin(4.0 * ph_r)
            )
            pan = 0.25 + 0.5 * (j / max(1, len(sc["chord_hz"]) - 1))
            pad_l += v_l * (1.0 - pan * 0.5)
            pad_r += v_r * (0.5 + pan * 0.5)

        pad_scale = 0.055 * env
        left[s0:s1] += pad_l * pad_scale
        right[s0:s1] += pad_r * pad_scale

        # 2. Deep cosmic analog sub-bass drone
        bf = sc["bass_hz"]
        bass_wave = (
            0.78 * np.sin(2.0 * math.pi * bf * lt)
            + 0.22 * np.sin(4.0 * math.pi * bf * lt + 0.3)
        ) * env * 0.18
        left[s0:s1] += bass_wave
        right[s0:s1] += bass_wave

        # 3. Crystalline 1980s DX7-style FM celestial bell arpeggio
        arp = sc["arp_hz"]
        step_sec = 0.46875  # 16 steps per 7.5s scene (128 BPM eighth notes)
        num_steps = int(SCENE_SEC / step_sec)
        for st in range(num_steps):
            note_start = s0 + int(round(st * step_sec * SAMPLE_RATE))
            note_len = int(round(1.65 * SAMPLE_RATE))
            note_end = min(total_samples, note_start + note_len)
            if note_end <= note_start:
                continue
            nt = np.arange(note_end - note_start, dtype=np.float64) / SAMPLE_RATE
            f0 = arp[st % len(arp)]
            # FM bell: carrier + 2:1 & 3.5:1 crystalline modulators with fast index decay
            mod_idx = 2.4 * np.exp(-nt * 4.2) + 0.25
            mod = mod_idx * np.sin(2.0 * math.pi * (f0 * 2.0) * nt)
            bell = np.sin(2.0 * math.pi * f0 * nt + mod)
            bell += 0.22 * np.sin(2.0 * math.pi * (f0 * 3.0) * nt) * np.exp(-nt * 6.5)
            n_env = (1.0 - np.exp(-nt * 120.0)) * np.exp(-nt * 2.35)
            amp = 0.068 * (0.85 if st % 2 == 0 else 0.62)
            # Gentle ping-pong stereo placement
            pan_r = 0.28 + 0.44 * ((st % 4) / 3.0)
            left[note_start:note_end] += bell * n_env * amp * (1.0 - pan_r)
            right[note_start:note_end] += bell * n_env * amp * pan_r

    # 4. Subtle ethereal cosmic starlight shimmer bed (smoothly filtered noise)
    raw_noise_l = rng.standard_normal(total_samples)
    raw_noise_r = rng.standard_normal(total_samples)
    # 2-pass moving-average lowpass + high-frequency shimmer modulation
    k = np.ones(48, dtype=np.float64) / 48.0
    air_l = np.convolve(raw_noise_l, k, mode="same")
    air_r = np.convolve(raw_noise_r, k, mode="same")
    swell = 0.5 + 0.5 * np.sin(2.0 * math.pi * (1.0 / SCENE_SEC) * t - math.pi * 0.5)
    left += air_l * (0.012 + 0.014 * swell)
    right += air_r * (0.012 + 0.014 * swell)

    # 5. Subtle stereo cosmic echo/reverb taps (380ms, 620ms, 910ms)
    for delay_ms, gain_l, gain_r in [(380, 0.22, 0.16), (620, 0.14, 0.20), (910, 0.09, 0.11)]:
        d = int(round(delay_ms * SAMPLE_RATE / 1000.0))
        if d < total_samples:
            left[d:] += right[:-d] * gain_l
            right[d:] += left[:-d] * gain_r

    # 6. Clean fade-in (0.35s) and graceful cosmic fade-out (1.6s)
    fi = int(round(0.35 * SAMPLE_RATE))
    fo = int(round(1.60 * SAMPLE_RATE))
    left[:fi] *= np.linspace(0.0, 1.0, fi)
    right[:fi] *= np.linspace(0.0, 1.0, fi)
    left[-fo:] *= np.linspace(1.0, 0.0, fo) ** 1.5
    right[-fo:] *= np.linspace(1.0, 0.0, fo) ** 1.5

    # Soft tanh saturation + normalize to -1.5 dBFS (0.841)
    left = np.tanh(left * 1.15)
    right = np.tanh(right * 1.15)
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-9)
    gain = 0.841 / peak
    left *= gain
    right *= gain

    stereo = np.empty(total_samples * 2, dtype=np.int16)
    stereo[0::2] = np.clip(left * 32767.0, -32767, 32767).astype(np.int16)
    stereo[1::2] = np.clip(right * 32767.0, -32767, 32767).astype(np.int16)

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(stereo.tobytes())


def load_prepared_scene(scene_path: pathlib.Path) -> np.ndarray:
    """Load scene artwork and resize cleanly to 1.14x overscan of 1080x1920."""
    img = cv2.imread(str(scene_path), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Missing scene image: {scene_path}")
    # Preserve exact 9:16 aspect ratio with center-crop if needed, then Lanczos upscale
    h, w = img.shape[:2]
    target_ar = WIDTH / HEIGHT
    cur_ar = w / h
    if abs(cur_ar - target_ar) > 0.005:
        if cur_ar > target_ar:
            new_w = int(round(h * target_ar))
            x0 = (w - new_w) // 2
            img = img[:, x0 : x0 + new_w]
        else:
            new_h = int(round(w / target_ar))
            y0 = (h - new_h) // 2
            img = img[y0 : y0 + new_h, :]
    ov_w = int(round(WIDTH * 1.14))
    ov_h = int(round(HEIGHT * 1.14))
    return cv2.resize(img, (ov_w, ov_h), interpolation=cv2.INTER_LANCZOS4)


def make_radial_glow(cx_frac: float, cy_frac: float, rgb: tuple[int, int, int]) -> np.ndarray:
    """Precompute a smooth soft radial glow layer (BGR float32, 1/4 res upscaled)."""
    qw, qh = WIDTH // 4, HEIGHT // 4
    yy, xx = np.mgrid[0:qh, 0:qw].astype(np.float32)
    dx = (xx / qw - cx_frac) * (WIDTH / HEIGHT)
    dy = yy / qh - cy_frac
    dist2 = dx * dx + dy * dy
    falloff = np.exp(-dist2 / 0.042) * 0.72 + np.exp(-dist2 / 0.18) * 0.28
    bgr = np.array([rgb[2], rgb[1], rgb[0]], dtype=np.float32)
    small = falloff[:, :, None] * bgr[None, None, :]
    return cv2.resize(small, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR)


class StarDustField:
    """Deterministic shimmering 1980s airbrush stardust & 4-point star sparkles."""

    def __init__(self, seed: int = 1984, count: int = 52) -> None:
        rng = np.random.default_rng(seed)
        self.x0 = rng.uniform(0.04, 0.96, count)
        self.y0 = rng.uniform(0.04, 0.96, count)
        self.vx = rng.uniform(-0.006, 0.006, count)
        self.vy = rng.uniform(-0.018, -0.004, count)
        self.phase = rng.uniform(0.0, 2.0 * math.pi, count)
        self.freq = rng.uniform(0.55, 1.45, count)
        self.size = rng.integers(3, 11, count)
        self.is_cross = rng.random(count) < 0.35
        palette = [
            (255, 245, 220),  # warm starlight (BGR)
            (255, 230, 120),  # electric cyan
            (255, 150, 255),  # neon magenta
            (130, 220, 255),  # astral gold
        ]
        self.colors = [palette[int(i)] for i in rng.integers(0, len(palette), count)]

    def draw(self, frame: np.ndarray, t_sec: float) -> np.ndarray:
        overlay = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
        for i in range(len(self.x0)):
            twinkle = 0.5 + 0.5 * math.sin(2.0 * math.pi * self.freq[i] * t_sec + self.phase[i])
            alpha = 0.18 + 0.72 * (twinkle ** 2.2)
            px = int(((self.x0[i] + self.vx[i] * t_sec) % 1.0) * WIDTH)
            py = int(((self.y0[i] + self.vy[i] * t_sec) % 1.0) * HEIGHT)
            b, g, r = self.colors[i]
            col = (int(b * alpha), int(g * alpha), int(r * alpha))
            rad = max(1, int(round(self.size[i] * (0.45 + 0.55 * twinkle))))
            if self.is_cross[i] and rad >= 4:
                arm = rad * 2
                cv2.line(overlay, (px - arm, py), (px + arm, py), col, 1, cv2.LINE_AA)
                cv2.line(overlay, (px, py - arm), (px, py + arm), col, 1, cv2.LINE_AA)
                cv2.circle(overlay, (px, py), max(1, rad // 3), (255, 255, 255), -1, cv2.LINE_AA)
            else:
                cv2.circle(overlay, (px, py), max(1, rad // 2), col, -1, cv2.LINE_AA)
        # Soft glow on the sparkle overlay before additive screen blend
        glow = cv2.GaussianBlur(overlay, (0, 0), sigmaX=4.0, sigmaY=4.0)
        return cv2.add(frame, cv2.addWeighted(overlay, 0.75, glow, 0.65, 0.0))


def render_scene_frame(
    overscan_img: np.ndarray,
    sc: dict,
    local_u: float,
    glow_layer: np.ndarray,
    t_sec: float,
) -> np.ndarray:
    """Render one crisp 1080x1920 frame with smooth camera motion & subtle 80s optical bloom."""
    e = smoothstep(local_u)
    zoom = sc["z0"] + (sc["z1"] - sc["z0"]) * e
    pan_x = (sc["x0"] + (sc["x1"] - sc["x0"]) * e) * WIDTH
    pan_y = (sc["y0"] + (sc["y1"] - sc["y0"]) * e) * HEIGHT
    rot = sc["r0"] + (sc["r1"] - sc["r0"]) * e

    oh, ow = overscan_img.shape[:2]
    cx, cy = ow * 0.5, oh * 0.5
    # Base scale maps overscan (1.14x) back so zoom=1.00 fills 1080x1920 cleanly with margin for pan/rot
    scale = (WIDTH / ow) * (zoom * 1.055)
    M = cv2.getRotationMatrix2D((cx, cy), rot, scale)
    M[0, 2] += (WIDTH * 0.5 - cx) + pan_x
    M[1, 2] += (HEIGHT * 0.5 - cy) + pan_y

    frame = cv2.warpAffine(
        overscan_img,
        M,
        (WIDTH, HEIGHT),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT_101,
    )

    # Subtle pulsing focal astral light + clean 1980s airbrush highlight bloom (zero noise/glitches)
    pulse = 0.65 + 0.35 * math.sin(2.0 * math.pi * 0.40 * t_sec + sc["id"])
    g_wt = sc["glow_strength"] * pulse

    # Soft optical halation on brightest neon pixels only (> 210)
    small = cv2.resize(frame, (WIDTH // 4, HEIGHT // 4), interpolation=cv2.INTER_AREA)
    bright = np.clip(small.astype(np.float32) - 205.0, 0.0, 50.0) * 4.2
    halation = cv2.GaussianBlur(bright, (0, 0), sigmaX=7.5, sigmaY=7.5)
    halation_full = cv2.resize(halation, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR)

    out = frame.astype(np.float32) + glow_layer * g_wt + halation_full * 0.14
    return np.clip(out, 0.0, 255.0).astype(np.uint8)


def render_video(out_mp4: pathlib.Path, audio_wav: pathlib.Path) -> None:
    """Stream 1440 rendered 1080x1920 frames directly into FFmpeg H.264 + AAC MP4."""
    loaded = [load_prepared_scene(SCENES_DIR / sc["file"]) for sc in SCENES]
    glows = [make_radial_glow(sc["glow_xy"][0], sc["glow_xy"][1], sc["glow_rgb"]) for sc in SCENES]
    dust = StarDustField(seed=198408, count=56)

    cmd = [
        "ffmpeg",
        "-v", "error",
        "-y",
        "-f", "rawvideo",
        "-pix_fmt", "bgr24",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-r", str(FPS),
        "-i", "pipe:0",
        "-i", str(audio_wav),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-profile:v", "high",
        "-level", "4.1",
        "-crf", "20",
        "-preset", "medium",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", str(SAMPLE_RATE),
        "-ac", "2",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for f_idx in range(TOTAL_FRAMES):
            t_sec = f_idx / FPS
            s_idx = min(NUM_SCENES - 1, f_idx // SCENE_FRAMES)
            local_f = f_idx - s_idx * SCENE_FRAMES
            local_u = local_f / max(1, SCENE_FRAMES - 1)

            frame = render_scene_frame(loaded[s_idx], SCENES[s_idx], local_u, glows[s_idx], t_sec)

            # Smooth 0.5s cross-dissolve at scene transitions (frames [SCENE_FRAMES - XFADE_FRAMES .. SCENE_FRAMES - 1])
            if s_idx < NUM_SCENES - 1 and local_f >= SCENE_FRAMES - XFADE_FRAMES:
                blend_u = (local_f - (SCENE_FRAMES - XFADE_FRAMES) + 1) / (XFADE_FRAMES + 1)
                alpha = smoothstep(blend_u)
                next_frame = render_scene_frame(loaded[s_idx + 1], SCENES[s_idx + 1], 0.0, glows[s_idx + 1], t_sec)
                frame = cv2.addWeighted(frame, 1.0 - alpha, next_frame, alpha, 0.0)

            frame = dust.draw(frame, t_sec)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg encoding failed with exit code {ret}")


def build_official_keyframes(video_mp4: pathlib.Path, out_jpg: pathlib.Path) -> dict:
    """Build keyframes.jpg using the EXACT official competition ffprobe/ffmpeg pipeline."""
    dur_str = subprocess.check_output(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0",
            str(video_mp4),
        ],
        text=True,
    ).strip()
    duration = float(dur_str)

    with tempfile.TemporaryDirectory() as td:
        td_path = pathlib.Path(td)
        timestamps = []
        for i in range(8):
            t_val = (i + 0.5) * duration / 8.0
            t_str = f"{t_val:.3f}"
            timestamps.append(t_str)
            still = td_path / f"still-{i}.png"
            subprocess.check_call(
                [
                    "ffmpeg",
                    "-v", "error",
                    "-y",
                    "-ss", t_str,
                    "-i", str(video_mp4),
                    "-frames:v", "1",
                    "-vf",
                    "scale=248:441:force_original_aspect_ratio=decrease,"
                    "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
                    str(still),
                ]
            )

        qv = "3"
        subprocess.check_call(
            [
                "ffmpeg",
                "-v", "error",
                "-y",
                "-i", str(td_path / "still-%d.png"),
                "-vf", "tile=4x2:padding=4:color=black",
                "-frames:v", "1",
                "-q:v", qv,
                str(out_jpg),
            ]
        )
        if out_jpg.stat().st_size > 1_048_576:
            qv = "8"
            subprocess.check_call(
                [
                    "ffmpeg",
                    "-v", "error",
                    "-y",
                    "-i", str(td_path / "still-%d.png"),
                    "-vf", "tile=4x2:padding=4:color=black",
                    "-frames:v", "1",
                    "-q:v", qv,
                    str(out_jpg),
                ]
            )

    return {
        "duration_sec": duration,
        "timestamps_sec": timestamps,
        "jpeg_qv": qv,
        "keyframes_bytes": out_jpg.stat().st_size,
        "keyframes_sha256": hashlib.sha256(out_jpg.read_bytes()).hexdigest()[:12],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Astral Age vertical MP4 pilot and official keyframes.jpg.")
    parser.add_argument("--out", default=str(ROOT / "video.mp4"), help="Output MP4 path (default: ./video.mp4)")
    parser.add_argument("--skip-keyframes", action="store_true", help="Skip generating keyframes.jpg")
    args = parser.parse_args()

    out_mp4 = pathlib.Path(args.out).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        audio_wav = pathlib.Path(td) / "soundtrack.wav"
        synthesize_soundtrack(audio_wav)
        render_video(out_mp4, audio_wav)

    if not args.skip_keyframes:
        build_official_keyframes(out_mp4, out_mp4.parent / "keyframes.jpg")

    print(str(out_mp4))


if __name__ == "__main__":
    main()
