#!/usr/bin/env python3
"""generate_video.py -- build the Astral Age Sprint pilot video.

This program assembles ``video.mp4`` (1080x1920, 24 fps, exactly
60.0 seconds) from the eight scene stills in ``assets/scenes/`` and an
original 1980s New Age synth soundtrack that is synthesized from
scratch with numpy -- no audio samples are used.

Each still gets a slow Ken Burns style zoom (1.00 -> 1.08 over its
180 frames) and the shots are chained with 0.5 second crossfades.
The soundtrack is four slow detuned-sawtooth pad chords (Cmaj9, Am9,
Fmaj9, G6) softened by a one-pole lowpass, FM bell arpeggios playing
a pentatonic pattern over the chords, and a deep sine sub-bass that
follows each chord root, finished with a touch of stereo echo.

Usage:
    python3 generate_video.py            # full build, prints the path
    python3 generate_video.py --force    # full build, replacing an
                                         # existing video.mp4
    python3 generate_video.py --check    # verify inputs, print the
                                         # planned ffmpeg command only

Only numpy is required beyond the standard library; the video encode
itself is delegated to the external ``ffmpeg`` tool.
"""

import argparse
import math
import os
import shlex
import shutil
import subprocess
import sys
import wave

import numpy as np

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

WIDTH = 1080                    # output frame width  (portrait)
HEIGHT = 1920                   # output frame height (portrait)
FPS = 24                        # output frame rate
SHOT_SECONDS = 7.5              # screen time of each of the 8 shots
FRAMES_PER_SHOT = int(FPS * SHOT_SECONDS)   # 180 frames per shot
XFADE_SECONDS = 0.5             # crossfade length between shots
TOTAL_SECONDS = 60.0            # the finished piece is exactly a minute
SAMPLE_RATE = 48000             # soundtrack sample rate (Hz)
OUTPUT_NAME = "video.mp4"
WAV_NAME = "soundtrack.wav"     # intermediate file, written next to us

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SCENES_DIR = os.path.join(BASE_DIR, "assets", "scenes")

# The eight scene stills, in story order.
SCENES = [
    "shot_01_hook.jpg",
    "shot_02_citadel.jpg",
    "shot_03_crystal_key.jpg",
    "shot_04_guardian.jpg",
    "shot_05_sigils.jpg",
    "shot_06_starbridge.jpg",
    "shot_07_astral_gate.jpg",
    "shot_08_finale.jpg",
]

ZOOM_START = 1.00               # zoompan start factor
ZOOM_END = 1.08                 # zoompan end factor (slow push-in)
PAD_CUTOFF_HZ = 1200.0          # one-pole lowpass cutoff for the pads
TARGET_PEAK_DB = -1.5           # soundtrack is normalised to this peak

# ---------------------------------------------------------------------------
# Music data
#
# Four chords, fifteen seconds each.  ``pad`` notes are MIDI numbers in
# the octave around middle C, ``bells`` are chord tones one to two
# octaves up used by the FM arpeggio, and ``bass`` is the sub-bass root.
# ---------------------------------------------------------------------------

CHORDS = [
    {
        "name": "Cmaj9",
        "bass": 36,                              # C2
        "pad": [60, 64, 67, 71, 74],             # C E G B D
        "bells": [72, 76, 79, 83, 86, 88],       # C E G B D E
    },
    {
        "name": "Am9",
        "bass": 33,                              # A1
        "pad": [57, 60, 64, 67, 71],             # A C E G B
        "bells": [69, 72, 76, 79, 83, 85],       # A C E G B C
    },
    {
        "name": "Fmaj9",
        "bass": 29,                              # F1
        "pad": [53, 57, 60, 64, 67],             # F A C E G
        "bells": [65, 69, 72, 76, 79, 81],       # F A C E G A
    },
    {
        "name": "G6",
        "bass": 31,                              # G1
        "pad": [55, 59, 62, 64, 67],             # G B D E G
        "bells": [67, 71, 74, 76, 79, 83],       # G B D E G B
    },
]

CHORD_SECONDS = TOTAL_SECONDS / len(CHORDS)      # 15.0 s per chord
BELL_STEPS = 32                                  # arpeggio notes total
BELL_PATTERN = [0, 3, 2, 4, 1, 5, 3, 2]          # degrees, repeats
BELL_PANS = [-0.35, 0.20, 0.35, -0.20, 0.0, 0.30, -0.30, 0.15]


# ---------------------------------------------------------------------------
# Small audio helpers
# ---------------------------------------------------------------------------

def midi_to_freq(midi):
    """Return the equal-temperament frequency of a MIDI note number."""
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def sawtooth(freq, n, sample_rate):
    """A naive (aliasing, hence 'analog') sawtooth of ``n`` samples."""
    t = np.arange(n, dtype=np.float64) / sample_rate
    phase = (t * freq) % 1.0
    return 2.0 * phase - 1.0


def one_pole_lowpass(samples, cutoff_hz, sample_rate):
    """Single-pole IIR lowpass; the classic cheap synth smoother."""
    alpha = 1.0 - math.exp(-2.0 * math.pi * cutoff_hz / sample_rate)
    out = np.empty(samples.shape, dtype=np.float64)
    y = 0.0
    for i, x in enumerate(samples):
        y += alpha * (float(x) - y)
        out[i] = y
    return out


def swell_envelope(n, sample_rate, attack_s, release_s):
    """Raised-cosine fade-in / fade-out envelope of length ``n``."""
    env = np.ones(n, dtype=np.float64)
    attack = min(n, int(attack_s * sample_rate))
    release = min(n, int(release_s * sample_rate))
    if attack > 0:
        env[:attack] = 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, attack))
    if release > 0:
        env[-release:] = 0.5 + 0.5 * np.cos(np.linspace(0.0, np.pi, release))
    return env


# ---------------------------------------------------------------------------
# Soundtrack synthesis
# ---------------------------------------------------------------------------

def render_pad_chord(chord, n, sample_rate):
    """One pad chord: detuned saws per note, lowpassed, gently swelled.

    Each note is three sawtooth oscillators detuned by -7/0/+7 cents,
    which gives the slow chorus-like beating of an analog polysynth.
    Returns a mono float64 buffer of ``n`` samples.
    """
    buf = np.zeros(n, dtype=np.float64)
    for midi in chord["pad"]:
        freq = midi_to_freq(midi)
        for cents in (-7.0, 0.0, 7.0):
            detuned = freq * (2.0 ** (cents / 1200.0))
            buf += sawtooth(detuned, n, sample_rate)
    buf /= float(len(chord["pad"]) * 3)
    buf = one_pole_lowpass(buf, PAD_CUTOFF_HZ, sample_rate)
    buf *= swell_envelope(n, sample_rate, attack_s=2.5, release_s=3.5)
    return buf


def render_bell(freq, n, sample_rate):
    """One FM bell: sine carrier modulated by a decaying sine modulator.

    The inharmonic modulator ratio (2.76x) and the fast-decaying
    modulation index give the glassy, celestial bell attack; the
    amplitude itself decays exponentially over about three seconds.
    """
    t = np.arange(n, dtype=np.float64) / sample_rate
    index = 4.0 * np.exp(-t / 0.9)
    modulator = np.sin(2.0 * np.pi * (freq * 2.76) * t)
    envelope = np.exp(-t / 1.1)
    return np.sin(2.0 * np.pi * freq * t + index * modulator) * envelope


def render_bass(chord, n, sample_rate):
    """Sub-bass: the chord root as a sine, plus a whisper of 2nd harmonic."""
    freq = midi_to_freq(chord["bass"])
    t = np.arange(n, dtype=np.float64) / sample_rate
    tone = np.sin(2.0 * np.pi * freq * t)
    tone += 0.25 * np.sin(2.0 * np.pi * freq * 2.0 * t)
    tone *= swell_envelope(n, sample_rate, attack_s=0.8, release_s=2.0)
    return tone


def add_stereo_echo(mix, sample_rate):
    """Feed two quiet, delayed copies of the mono sum into the right side."""
    mono = mix[:, 0] + mix[:, 1]
    for delay_s, gain in ((0.27, 0.32), (0.54, 0.16)):
        delay = int(delay_s * sample_rate)
        echo = np.zeros_like(mono)
        echo[delay:] = mono[:-delay] * gain
        mix[:, 1] += echo
    return mix


def synthesize_soundtrack(sample_rate=SAMPLE_RATE):
    """Render the full 60-second stereo soundtrack as float32 in [-1, 1].

    Layout per chord slot (15 s each): the pad fills the slot, the
    sub-bass sits underneath it, and eight FM bells are sprinkled over
    the slot from the chord's bell tones.  A short delay echo on the
    right channel and peak normalisation finish the mix.
    """
    total = int(TOTAL_SECONDS * sample_rate)
    mix = np.zeros((total, 2), dtype=np.float64)
    chord_n = int(CHORD_SECONDS * sample_rate)

    for slot, chord in enumerate(CHORDS):
        start = slot * chord_n
        pad = render_pad_chord(chord, chord_n, sample_rate)
        # Stereo pad: right channel is the same signal nudged a few
        # milliseconds later, a poor man's chorus width.  The pad's
        # envelope is ~0 at both ends, so the wrap-around is inaudible.
        mix[start:start + chord_n, 0] += pad * 0.50
        mix[start:start + chord_n, 1] += np.roll(pad, 173) * 0.50
        bass = render_bass(chord, chord_n, sample_rate)
        mix[start:start + chord_n, 0] += bass * 0.55
        mix[start:start + chord_n, 1] += bass * 0.55

    step_n = int(TOTAL_SECONDS * sample_rate) // BELL_STEPS
    bell_n = int(2.8 * sample_rate)
    for step in range(BELL_STEPS):
        chord = CHORDS[(step * len(CHORDS)) // BELL_STEPS]
        degree = BELL_PATTERN[step % len(BELL_PATTERN)]
        freq = midi_to_freq(chord["bells"][degree])
        bell = render_bell(freq, bell_n, sample_rate) * 0.30
        pan = BELL_PANS[step % len(BELL_PANS)]
        left = math.cos((pan + 1.0) * math.pi / 4.0)
        right = math.sin((pan + 1.0) * math.pi / 4.0)
        start = step * step_n
        end = min(total, start + bell_n)
        mix[start:end, 0] += bell[:end - start] * left
        mix[start:end, 1] += bell[:end - start] * right

    mix = add_stereo_echo(mix, sample_rate)

    peak = float(np.max(np.abs(mix)))
    if peak > 0.0:
        mix *= (10.0 ** (TARGET_PEAK_DB / 20.0)) / peak
    return mix.astype(np.float32)


def write_wav(path, mix, sample_rate):
    """Write a float32 stereo mix to ``path`` as 16-bit PCM WAV."""
    pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(path, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------------------
# Video assembly
# ---------------------------------------------------------------------------

def scene_paths():
    """Absolute paths of the eight scene stills, in story order."""
    return [os.path.join(SCENES_DIR, name) for name in SCENES]


def build_filter_graph():
    """Assemble the ffmpeg filter graph string from the shot list.

    Per shot: upscale 2x with crop to the portrait frame (so zoompan
    has pixels to spare), then zoompan from ZOOM_START to ZOOM_END
    over FRAMES_PER_SHOT frames at the output size.  Shots are then
    chained with xfade; because each crossfade eats XFADE_SECONDS of
    runtime, the assembled video is a few seconds short of a minute,
    so the final frame is held (tpad clone) under the closing chord
    to land on exactly TOTAL_SECONDS.
    """
    parts = []
    for i in range(len(SCENES)):
        parts.append(
            "[{i}:v]scale={w2}:{h2}:force_original_aspect_ratio=increase,"
            "crop={w2}:{h2},"
            "zoompan=z='{zs}+{zd:.2f}*on/{last}':"
            "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            "d={frames}:s={w}x{h}:fps={fps},setsar=1[v{i}]".format(
                i=i,
                w2=WIDTH * 2,
                h2=HEIGHT * 2,
                zs=ZOOM_START,
                zd=ZOOM_END - ZOOM_START,
                last=FRAMES_PER_SHOT - 1,
                frames=FRAMES_PER_SHOT,
                w=WIDTH,
                h=HEIGHT,
                fps=FPS,
            )
        )

    label = "v0"
    elapsed = SHOT_SECONDS
    for k in range(1, len(SCENES)):
        out_label = "x{}".format(k) if k < len(SCENES) - 1 else "xlast"
        offset = elapsed - XFADE_SECONDS
        parts.append(
            "[{a}][v{k}]xfade=transition=fade:duration={d}:"
            "offset={o:.3f}[{b}]".format(
                a=label, k=k, d=XFADE_SECONDS, o=offset, b=out_label
            )
        )
        label = out_label
        elapsed += SHOT_SECONDS - XFADE_SECONDS

    pad_seconds = TOTAL_SECONDS - elapsed
    parts.append(
        "[{a}]tpad=stop_mode=clone:stop_duration={p:.3f},"
        "format=yuv420p,setsar=1[vout]".format(a=label, p=pad_seconds)
    )
    return ";".join(parts)


def build_ffmpeg_command(stills, wav_path, output_path):
    """Build the full ffmpeg argument list (no shell involved)."""
    cmd = ["ffmpeg", "-y"]
    for still in stills:
        cmd += ["-i", still]
    cmd += ["-i", wav_path]
    cmd += [
        "-filter_complex", build_filter_graph(),
        "-map", "[vout]",
        "-map", "{}:a".format(len(stills)),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-ar", str(SAMPLE_RATE),
        "-ac", "2",
        "-t", "{:.3f}".format(TOTAL_SECONDS),
        output_path,
    ]
    return cmd


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def check_inputs():
    """Verify the scene stills exist; print sizes and the planned command.

    Returns 0 when every still is present, 2 otherwise.  Nothing is
    rendered and no files are written in check mode.
    """
    stills = scene_paths()
    missing = []
    print("Scene stills ({} expected):".format(len(stills)))
    for name, path in zip(SCENES, stills):
        if os.path.isfile(path):
            print("  OK   {:28s} {:>9,} bytes".format(name, os.path.getsize(path)))
        else:
            print("  MISS {:28s} not found".format(name))
            missing.append(name)

    wav_path = os.path.join(BASE_DIR, WAV_NAME)
    output_path = os.path.join(BASE_DIR, OUTPUT_NAME)
    cmd = build_ffmpeg_command(stills, wav_path, output_path)
    print("\nPlanned ffmpeg command:")
    print("  " + shlex.join(cmd))

    if shutil.which("ffmpeg") is None:
        print("\nWarning: ffmpeg was not found on PATH.")
    if missing:
        print("\n{} still(s) missing -- cannot build.".format(len(missing)))
        return 2
    print("\nAll inputs present; ready to build.")
    return 0


def run_build(force=False):
    """Synthesize the soundtrack, run ffmpeg, print the output path.

    An existing ``video.mp4`` is never silently overwritten: without
    ``force`` the build refuses to run and returns 1, so a finished
    render cannot be destroyed by an accidental re-run.
    """
    stills = scene_paths()
    missing = [p for p in stills if not os.path.isfile(p)]
    if missing:
        for path in missing:
            print("error: missing scene still: {}".format(path), file=sys.stderr)
        return 2
    if shutil.which("ffmpeg") is None:
        print("error: ffmpeg was not found on PATH", file=sys.stderr)
        return 2

    wav_path = os.path.join(BASE_DIR, WAV_NAME)
    output_path = os.path.join(BASE_DIR, OUTPUT_NAME)
    if os.path.exists(output_path) and not force:
        print("error: {} already exists; pass --force to overwrite it".format(
            output_path), file=sys.stderr)
        return 1

    print("Synthesizing soundtrack ...")
    write_wav(wav_path, synthesize_soundtrack(), SAMPLE_RATE)

    cmd = build_ffmpeg_command(stills, wav_path, output_path)
    print("Running: " + shlex.join(cmd))
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("error: ffmpeg exited with {}".format(result.returncode),
              file=sys.stderr)
        return result.returncode

    print(output_path)
    return 0


def main(argv=None):
    """Entry point: --check verifies inputs, otherwise build the video."""
    parser = argparse.ArgumentParser(
        description="Build the Astral Age Sprint pilot video (video.mp4) "
                    "from the scene stills in assets/scenes/.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the scene stills and print the planned ffmpeg "
             "command without rendering anything",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite an existing video.mp4 (by default the build "
             "refuses to replace one)",
    )
    args = parser.parse_args(argv)

    if args.check:
        return check_inputs()
    return run_build(force=args.force)


if __name__ == "__main__":
    sys.exit(main())
