"""Render the audio-v6 assets and waveform sheet into new files only."""

import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import wave
from collections import Counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.dont_write_bytecode = True
import make_sfx as sfx


ROOT = Path(__file__).resolve().parents[2]
REVIEW = Path("docs/art-review")
BGM = Path("run-test/assets/bgm")
SFX = Path("run-test/assets/sfx")
EMBLEM = REVIEW / "sources/audio-v6-generated.png"
DECK = Path("run-test/assets/yut-card-back.png")
GENERATOR = (REVIEW / "make_audio_v6.py").as_posix()
RATE = sfx.RATE
SEED = 20261206
BPM = 108
SUBDIVISION_MS = 60_000 / BPM / 3
TAU = math.tau
DESIGN_BRIEF = (
    "Korean yut tabletop music with a light reel rhythm, a D-minor pentatonic "
    "pluck motif, two-headed drum accents, and a restrained bowed response. "
    "Separate dry UI taps, three increasing coin showers, the third-coin "
    "warning, the GM's falling sting, and a four-coin festival cadence."
)
EMBLEM_PROMPT = (
    "Use case: game asset. Generate one isolated square pixel-art emblem for the audio review sheet of a Korean Yut game. "
    "The input deck-back image is a palette and style reference. Show a small stylized Korean hourglass drum janggu in warm honey brass and muted burnt orange with one jade knot below it. "
    "Front view, centered, strong connected silhouette and broad readable color clusters on a transparent background. "
    "Match the reference's dark teal outlines, mint jade knot, antique gold and orange accents. "
    "Design at an apparent 32 by 32 logical pixel grid with sharp stepped edges. "
    "Keep the entire emblem connected, with no detached details, no thin cords, no gradients, no dither, no texture, no glow, no highlights that look like a casino, no text, no numbers, no frame, no shadows around the emblem."
)

# Each bar has twelve subdivisions. Each note gives onset, MIDI pitch, and length.
PLUCK_BARS = (
    ((0, 62, 2), (3, 65, 1.5), (5, 67, 1.5), (6, 69, 3), (10, 67, 1.7)),
    ((0, 65, 3), (4, 62, 1.5), (6, 60, 3), (9, 62, 2)),
    ((0, 67, 2.5), (3, 69, 2), (6, 72, 2.5), (10, 69, 1.6)),
    ((0, 67, 2), (2, 65, 1.5), (5, 62, 2), (8, 57, 4.1)),
    ((0, 62, 2.5), (4, 65, 1.5), (6, 67, 2), (9, 69, 2.6)),
    ((0, 72, 2.5), (3, 69, 2), (6, 67, 2), (8, 65, 2), (11, 67, 2.4)),
    ((1, 65, 2), (4, 69, 2), (6, 67, 2), (9, 65, 2.7)),
    ((0, 62, 4), (6, 60, 2), (9, 57, 3.4)),
    ((0, 65, 3), (5, 57, 2), (8, 60, 2.4)),
    ((1, 62, 2), (5, 67, 3), (10, 65, 1.6)),
    ((0, 60, 3), (4, 65, 2), (8, 69, 3)),
    ((0, 67, 2), (5, 62, 2), (8, 57, 3)),
    ((2, 60, 2.5), (6, 65, 2.5), (10, 69, 1.7)),
    ((0, 67, 2.5), (3, 72, 2), (8, 67, 2.8)),
    ((0, 65, 2.3), (3, 62, 2), (7, 60, 2.7)),
    ((1, 57, 3), (5, 60, 2), (9, 62, 3.6)),
)
BOW_BARS = (
    ((1, 69, 4.5), (7, 72, 4.8)), ((0, 74, 7), (8, 69, 3.3)),
    ((0, 72, 4.5), (6, 69, 5)), ((1, 67, 4.5), (7, 65, 3.7)),
    ((0, 69, 4.5), (6, 72, 5)), ((0, 74, 5), (6, 77, 4.4)),
    ((1, 76, 3.4), (5, 72, 3), (9, 69, 3)), ((1, 67, 4), (6, 65, 4.5)),
)
ROOT_NOTES = (38, 38, 43, 45, 38, 48, 41, 45, 41, 43, 48, 45, 41, 43, 38, 45)


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def timebase(ms):
    return np.arange(round(ms * RATE / 1000)) / RATE


def pluck(ms, midi):
    t = timebase(ms)
    phase = TAU * hz(midi) * (t + 0.0016 * (1 - np.exp(-t / 0.065)))
    string = np.sin(phase) + 0.34 * np.sin(phase * 2.003) * np.exp(-t * 4)
    string += 0.22 * np.sin(phase * 3.009) * np.exp(-t * 8)
    string += 0.12 * np.sin(phase * 5.03) * np.exp(-t * 17)
    body = 0.11 * np.sin(TAU * 412 * t) * np.exp(-t * 25)
    return sfx.fade(string * np.exp(-t * 5.8) + body, 2, 31)


def bow(ms, midi, vibrato_phase):
    t = timebase(ms)
    onset = -0.014 * np.exp(-t / 0.060)
    vibrato = 0.0065 * np.sin(TAU * 4.6 * t + vibrato_phase) * (1 - np.exp(-t / 0.13))
    phase = TAU * np.cumsum(hz(midi) * (1 + onset + vibrato)) / RATE
    timbre = (0.75 * np.sin(phase) + 0.27 * np.sin(phase * 2 + 0.17)
              + 0.20 * np.sin(phase * 3) + 0.10 * np.sin(phase * 4 + 0.45)
              + 0.052 * np.sin(phase * 5))
    pressure = 0.87 + 0.13 * np.sin(TAU * 2.15 * t)
    return sfx.fade(timbre * pressure, 79, 126)


def janggu(bass):
    if bass:
        return sfx.layer(255, (0, sfx.tone(250, 116, 74, 5.9), 0.73),
                         (0, sfx.tone(125, 211, 180, 6), 0.19),
                         (0, sfx.noise(86, "low", 6), 0.30))
    return sfx.layer(112, (0, sfx.tone(107, 391, 254, 7), 0.45),
                     (0, sfx.tone(68, 672, 586, 7), 0.17),
                     (0, sfx.noise(76, decay=6), 0.57))


def ring(ms, midi):
    t = timebase(ms)
    phase = TAU * hz(midi) * t
    weight_and_decay = ((1, 0.68, 17), (1.61, 0.28, 27), (2.38, 0.19, 40), (3.07, 0.08, 74))
    metal = sum(weight * np.sin(phase * ratio) * np.exp(-decay * t)
                for ratio, weight, decay in weight_and_decay)
    return sfx.fade(metal, 1.4, 19)


def make_music(title=False):
    bars = 8 if title else 32
    mix = np.zeros((round(bars * 12 * SUBDIVISION_MS * RATE / 1000), 2))
    rng = np.random.default_rng(SEED + int(title))

    def hit(at, sound, gain, pan=0, echo=False):
        start = round(at * RATE / 1000) % len(mix)
        stereo = np.asarray(sound)[:, None] * (gain * np.array([1 - pan, 1 + pan]))
        # Fold drum, string and echo tails into the first bar rather than cutting the loop.
        updates = [(start, stereo)]
        if echo:
            delay = round(0.187 * RATE)
            updates.append(((start + delay) % len(mix), stereo[:, ::-1] * 0.12))
        for offset, values in updates:
            count = min(len(mix) - offset, len(values))
            mix[offset:offset + count] += values[:count]
            mix[:len(values) - count] += values[count:]

    low, high, click = janggu(True), janggu(False), sfx.wood(34, 740)
    for bar in range(bars):
        phrase = bar % len(PLUCK_BARS)
        variation = bar // 8
        for division, note, length in PLUCK_BARS[phrase]:
            at = (bar * 12 + division) * SUBDIVISION_MS
            gain = (0.23 if phrase < 8 else 0.17) * rng.uniform(0.88, 1.10)
            hit(at, pluck(SUBDIVISION_MS * length, note), gain, -0.30, echo=True)
            if variation == 2 and division in (0, 6):
                hit(at + 13, pluck(275, note + 12), gain * 0.22, 0.34)

        bass = ROOT_NOTES[phrase]
        for division, note, gain in ((0, bass, 0.23), (6, bass, 0.14), (10, bass + 7, 0.085)):
            if not title or division != 10:
                at = (bar * 12 + division) * SUBDIVISION_MS
                hit(at, sfx.tone(430, hz(note), decay=3.0, harmonics=(1, 0.43, 0.10)), gain)

        drum_hits = ((0, low, 0.34, -0.08), (3, high, 0.27, 0.18),
                     (6, low, 0.24, -0.08), (8, high, 0.11, 0.18),
                     (9, high, 0.30, 0.18), (11, click, 0.09, 0.37))
        for division, drum, gain, pan in drum_hits:
            if not title or division in (0, 3, 9):
                at = (bar * 12 + division) * SUBDIVISION_MS
                hit(at, drum, gain * rng.uniform(0.90, 1.06), pan)
        if not title and bar % 4 == 3:
            hit((bar * 12 + 10.5) * SUBDIVISION_MS, high, 0.17, 0.19)

        bowed_notes = ()
        if variation in (1, 3):
            bowed_notes = BOW_BARS[bar % 8]
        elif bar % 4 == 2:
            bowed_notes = ((7, 69, 3.8),)
        for division, note, length in bowed_notes:
            at = (bar * 12 + division) * SUBDIVISION_MS
            hit(at, bow(length * SUBDIVISION_MS, note, rng.uniform(0, TAU)),
                0.13 if variation != 3 else 0.15, 0.31, echo=True)
    return mix


def make_effects():
    def sound(name, purpose, gain, peak, samples):
        return (name + ".wav", purpose, gain, peak, samples)

    yield sound("button-select", "버튼 누름", 0.52, -4, sfx.layer(
        104, (0, sfx.wood(28, 575), 0.71), (13, sfx.tone(91, hz(81)), 0.47)))
    yield sound("button-hover", "버튼에 커서 진입", 0.25, -10, sfx.layer(
        38, (0, sfx.wood(26, 800), 0.38), (4, sfx.tone(34, hz(74), decay=5), 0.40)))

    coin_runs = (
        ("s", "작은 득점 · 동전 2타", 0.47, -8, 245, (0, 56), (81, 86)),
        ("m", "중간 득점 · 동전 6타", 0.55, -5, 435, (0, 33, 67, 108, 162, 231),
         (79, 84, 81, 86, 84, 89)),
        ("l", "큰 득점 · 동전 13타", 0.64, -3, 715,
         (0, 23, 47, 68, 99, 129, 158, 185, 222, 268, 319, 386, 480),
         (74, 79, 81, 84, 77, 86, 81, 89, 84, 86, 93, 89, 86)),
    )
    rng = np.random.default_rng(SEED + 8)
    for tier, purpose, gain, peak, duration, onsets, notes in coin_runs:
        impacts = []
        for i, (at, note) in enumerate(zip(onsets, notes)):
            strength = 1.0 if i == 0 else rng.uniform(0.46, 0.84) * (1 - 0.27 * i / len(onsets))
            impacts.append((at, ring(min(duration - at, 230), note), strength))
            impacts.append((at, sfx.wood(24, hz(note) * 0.40), strength * 0.22))
        yield sound(f"coin-gain-{tier}", purpose, gain, peak, sfx.layer(duration, *impacts))

    yield sound("coin-reel-stop", "릴이 코인 면에서 정지", 0.58, -4, sfx.layer(
        364, (0, sfx.wood(62, 315), 0.81), (27, ring(184, 74), 0.73), (117, ring(247, 81), 0.74)))
    yield sound("coin-danger", "코인 3개 경고", 0.51, -4, sfx.layer(
        600, (0, janggu(True), 0.63), (86, sfx.tone(168, hz(55), decay=2.6), 0.56),
        (245, janggu(True), 0.39), (272, sfx.tone(280, hz(61), hz(60), 2.7), 0.69)))

    festival = []
    for at, note in ((0, 74), (130, 77), (265, 79), (405, 81), (560, 84), (735, 86),
                     (910, 89), (1080, 93), (1320, 86), (1525, 89), (1720, 93), (1855, 98)):
        festival += [(at, pluck(490, note - 12), 0.63), (at + 18, ring(285, note), 0.38)]
    for at, drum in ((0, True), (252, False), (538, True), (723, False), (1060, True),
                     (1310, False), (1505, False), (1710, True)):
        festival.append((at, janggu(drum), 0.49))
    for note, gain in ((62, 0.39), (65, 0.27), (69, 0.32), (74, 0.28)):
        festival.append((1710, pluck(740, note), gain))
    festival += [(640, bow(580, 74, 0), 0.34), (1710, bow(610, 77, 0), 0.24)]
    yield sound("jackpot", "코인 4개 · 잭팟 축제", 0.69, -3, sfx.layer(2450, *festival))

    yield sound("gm-bust", "게임마스터의 보너스 몰수", 0.56, -3, sfx.layer(
        506, (0, sfx.tone(155, hz(64), hz(61), 3.0), 0.48),
        (99, sfx.tone(228, hz(60), hz(48), 2.1, (1, 0.47, 0.24)), 0.68),
        (240, pluck(266, 43), 0.30), (277, sfx.wood(107, 194), 0.68)))
    yield sound("box-bump", "점수 상자의 짧은 퉁", 0.39, -6, sfx.layer(
        122, (0, sfx.tone(120, 210, 108, 5.4), 0.80), (3, sfx.wood(67, 303), 0.30)))


def quantize(samples, peak_dbfs):
    values = np.asarray(samples)
    peak = math.floor(32768 * 10 ** (peak_dbfs / 20))
    return np.rint(values * (peak / np.max(np.abs(values)))).astype("<i2")


def encode(pcm, ffmpeg):
    pcm_bytes = pcm.tobytes()
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setparams((1 if pcm.ndim == 1 else 2, 2, RATE, 0, "NONE", "not compressed"))
        wav.writeframes(pcm_bytes)
    if not ffmpeg:
        return stream.getvalue()
    return subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "wav", "-i", "pipe:0",
         "-map_metadata", "-1", "-c:a", "libvorbis", "-q:a", "5", "-flags:a", "+bitexact",
         "-fflags", "+bitexact", "-f", "ogg", "pipe:1"],
        input=stream.getvalue(), stdout=subprocess.PIPE, check=True,
    ).stdout


def dbfs(level):
    return 20 * math.log10(level / 32768)


def render(name, purpose, gain, ceiling, samples, loop=False, ffmpeg=None):
    pcm = quantize(samples, ceiling)
    data = encode(pcm, ffmpeg)
    first, last = pcm[0].tolist(), pcm[-1].tolist()
    return data, pcm, dict(
        file=name, size=None, slice_corner=None, frames=len(pcm), fps=None, text_area=None,
        purpose=purpose, suggested_gain=gain, loop=loop, sample_frames=len(pcm),
        duration_ms=round(len(pcm) * 1000 / RATE, 4), bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(), pcm_sha256=hashlib.sha256(pcm.tobytes()).hexdigest(),
        peak_dbfs=round(dbfs(int(np.max(np.abs(pcm)))), 6),
        rms_dbfs=round(dbfs(float(np.sqrt(np.mean(np.square(pcm, dtype=np.float64))))), 4),
        first_sample=first, last_sample=last,
        boundary_delta=np.abs(pcm[0].astype(np.int32) - pcm[-1]).tolist(),
    )


BACKGROUND, PANEL, BORDER = "#071F26", "#0B2B35", "#24505B"
CREAM, MUTED = "#F2E7CF", "#A9C5BF"
MINT, GOLD, ORANGE, CORAL = "#89D8B1", "#F6C56D", "#F49C64", "#EF9082"


def prepare_emblem():
    with Image.open(ROOT / EMBLEM) as source:
        rgba = source.convert("RGBA")
    rgba = rgba.crop(rgba.getchannel("A").getbbox())
    rgba.thumbnail((32, 32), Image.Resampling.BOX)
    colors = ["#05353B", "#087681", "#49A88B", MINT, "#A65733", ORANGE, GOLD, CREAM]
    palette = Image.new("P", (1, 1))
    palette.putpalette([int(color[i:i + 2], 16) for color in colors + [colors[-1]] * (256 - len(colors))
                        for i in (1, 3, 5)])
    icon = rgba.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE).convert("RGBA")
    icon.putalpha(rgba.getchannel("A").point(lambda value: 255 if value >= 128 else 0))
    pixels = icon.load()
    for y in range(icon.height):
        for x in range(icon.width):
            if not pixels[x, y][3]:
                continue
            neighbors = Counter(
                pixels[nx, ny] for ny in range(max(0, y - 1), min(icon.height, y + 2))
                for nx in range(max(0, x - 1), min(icon.width, x + 2))
                if (nx, ny) != (x, y) and pixels[nx, ny][3]
            )
            if not neighbors[pixels[x, y]]:
                pixels[x, y] = neighbors.most_common(1)[0][0] if neighbors else (0, 0, 0, 0)
    return icon.resize((icon.width * 2, icon.height * 2), Image.Resampling.NEAREST)


def draw_wave(draw, data, x, y, width, half_height, color):
    draw.line((x, y, x + width - 1, y), fill=BORDER)
    bounds = np.linspace(0, len(data), width + 1, dtype=int)
    for column, (start, end) in enumerate(zip(bounds[:-1], bounds[1:])):
        chunk = data[start:end]
        top = y - round(int(chunk.max()) * half_height / 32768)
        bottom = y - round(int(chunk.min()) * half_height / 32768)
        draw.line((x + column, top, x + column, bottom), fill=color)


def make_sheet(rows, font_dir):
    text_font = ImageFont.truetype(str(font_dir / "malgun.ttf"), 15)
    bold_font = ImageFont.truetype(str(font_dir / "malgunbd.ttf"), 17)
    title_font = ImageFont.truetype(str(font_dir / "malgunbd.ttf"), 40)
    width, height = 1460, 1138
    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.rectangle((28, 26, 1431, 128), fill=PANEL, outline=BORDER, width=2)
    icon = prepare_emblem()
    image.paste(icon, (47, 48), icon)
    draw.text((134, 40), "윷토체스 오디오 v6", font=title_font, fill=CREAM)
    draw.text((136, 97), "메인·타이틀 루프와 효과음 10종", font=text_font, fill=MUTED)
    draw.text((52, 151), "파일 / 재생 시점", font=bold_font, fill=MUTED)
    draw.text((419, 151), "파형 · 행별 전체 길이, 공통 진폭 눈금", font=bold_font, fill=MUTED)
    draw.text((1155, 151), "길이", font=bold_font, fill=MUTED)
    draw.text((1287, 151), "권장 게인", font=bold_font, fill=MUTED)

    colors = (MINT, MINT, MINT, MINT, GOLD, GOLD, GOLD, GOLD, CORAL, ORANGE, CORAL, MINT)
    for index, ((pcm, entry), color) in enumerate(zip(rows, colors)):
        y = 182 + index * 60
        draw.rectangle((28, y, 1431, y + 54), fill=PANEL, outline=BORDER)
        draw.rectangle((28, y, 32, y + 54), fill=color)
        draw.text((52, y + 5), entry["file"], font=bold_font, fill=CREAM)
        draw.text((52, y + 30), entry["purpose"], font=text_font, fill=MUTED)
        draw_wave(draw, pcm, 419, y + 27, 672, 24, color)
        draw.text((1155, y + 16), f"{entry['duration_ms'] / 1000:6.3f} s", font=bold_font, fill=CREAM)
        draw.text((1290, y + 16), f"{entry['suggested_gain']:.2f}", font=bold_font, fill=CREAM)

    pcm = rows[0][0]
    span = round(RATE * 0.125)
    seam = np.concatenate([pcm[-span:], pcm[:span]])
    draw.rectangle((28, 920, 1431, 1083), fill=PANEL, outline=BORDER, width=2)
    draw.text((52, 943), "메인 루프 이음새", font=bold_font, fill=CREAM)
    draw.text((52, 974), "마지막 125ms와 처음 125ms", font=text_font, fill=MUTED)
    draw_wave(draw, seam, 420, 993, 672, 43, MINT)
    draw.line((756, 940, 756, 1041), fill=GOLD, width=2)
    draw.text((420, 1047), "-125ms", font=text_font, fill=MUTED)
    draw.text((725, 1047), "이음새", font=text_font, fill=GOLD)
    draw.text((1037, 1047), "+125ms", font=text_font, fill=MUTED)
    draw.text((30, 1099), "44.1kHz · BGM 스테레오 / SFX 모노 · 파형은 합성 PCM 기준", font=text_font, fill=MUTED)
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue(), [width, height]


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8-sig")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-root", type=Path, default=ROOT)
    parser.add_argument("--ffmpeg", help="FFmpeg with libvorbis. Without this option, writes WAV.")
    parser.add_argument("--font-dir", type=Path, default=Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts")
    args = parser.parse_args()
    ffmpeg = shutil.which(args.ffmpeg) if args.ffmpeg else None
    if args.ffmpeg and not ffmpeg:
        parser.error(f"FFmpeg executable not found: {args.ffmpeg}")

    extension = "ogg" if ffmpeg else "wav"
    sfx.rng.seed(SEED)
    effects = list(make_effects())
    tracks = [
        (f"bgm-main-loop.{extension}", "게임 시작부터 반복 · 32마디", 0.38, -6, False),
        (f"bgm-title-loop.{extension}", "타이틀 반복 · 8마디", 0.34, -6, True),
    ]
    output_names = [SFX / effect[0] for effect in effects]
    output_names += [BGM / track[0] for track in tracks]
    output_names += [BGM / "manifest.json", SFX / "manifest-v6.json", REVIEW / "audio-v6-sheet.png"]
    sfx.ensure_new([str(args.out_root / path) for path in output_names])

    outputs, rows, bgm_files, new_sfx = {}, [], [], []
    for name, purpose, gain, ceiling, title in tracks:
        data, pcm, entry = render(name, purpose, gain, ceiling, make_music(title), True, ffmpeg)
        entry.update(bpm=BPM, bars=8 if title else 32, loop_start_frame=0, loop_end_frame_exclusive=len(pcm))
        outputs[BGM / name] = data
        rows.append((pcm, entry))
        bgm_files.append(entry)
    for name, purpose, gain, ceiling, samples in effects:
        data, pcm, entry = render(name, purpose, gain, ceiling, sfx.fade(samples, 1.5, 9))
        entry.update(category="game", generator=GENERATOR, asset_revision=6)
        outputs[SFX / name] = data
        rows.append((pcm, entry))
        new_sfx.append(entry)

    sheet, sheet_size = make_sheet(rows, args.font_dir)
    outputs[REVIEW / "audio-v6-sheet.png"] = sheet
    bgm_manifest = dict(
        schema_version=1, title="윷토체스 BGM v6", seed=SEED, generator=GENERATOR,
        sample_rate_hz=RATE, channels=2, bits_per_sample=16 if not ffmpeg else None,
        encoding="Ogg Vorbis" if ffmpeg else "signed little-endian PCM WAV",
        pcm_metrics="Measurements and PCM hash use the signed 16-bit synthesis master.",
        loop_notes="Both tracks loop over the entire file. Voices and short echoes wrap across the sample boundary.",
        external_audio_used=False, game_playback_tested=False, suggested_gain_range="0..1 relative amplitude",
        generation=dict(tool="procedural synthesis", prompt=DESIGN_BRIEF, seed=SEED),
        file_count=len(bgm_files), files=bgm_files,
        review_sheet=dict(
            file=(REVIEW / "audio-v6-sheet.png").as_posix(), size=sheet_size,
            slice_corner=None, frames=1, fps=None, text_area=None,
            generation=dict(tool="built-in ImageGen", file=EMBLEM.as_posix(), prompt=EMBLEM_PROMPT,
                            references=[DECK.as_posix()], sha256=hashlib.sha256((ROOT / EMBLEM).read_bytes()).hexdigest()),
        ),
    )
    outputs[BGM / "manifest.json"] = json_bytes(bgm_manifest)

    old = json.loads((ROOT / SFX / "manifest.json").read_text(encoding="utf-8-sig"))
    old.update(
        title="윷토체스 합성 효과음 v6", base_manifest=(SFX / "manifest.json").as_posix(),
        base_seed=old["seed"], base_generator=old["generator"], seed=SEED, generator=GENERATOR,
        file_count=len(old["files"]) + len(new_sfx), new_file_count=len(new_sfx),
        normalization="Legacy WAVs retain independent -3 dBFS peaks. New WAVs use role-specific peaks up to -3 dBFS.",
        generation=dict(tool="procedural synthesis", prompt=DESIGN_BRIEF, seed=SEED),
        files=old["files"] + new_sfx,
    )
    outputs[SFX / "manifest-v6.json"] = json_bytes(old)

    for path, data in outputs.items():
        destination = args.out_root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as file:
            file.write(data)
        print(f"{path.as_posix()} ({len(data):,} bytes)")


if __name__ == "__main__":
    main()
