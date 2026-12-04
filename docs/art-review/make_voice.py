"""Render the GM voice draft and offline listening samples from local originals."""

import argparse
import ctypes
import io
import json
import math
import wave
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
ORIGINALS = ROOT / "docs/art-review/sources/voice"
RATE = 44100
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
PHRASE = "잠깐. 이번 판은 내가 판을 흔들지!"
ORDER = [1, 4, 2, 6, 3, 7, 5, 8]
HOLDS = {",": 100, "，": 100, "、": 100, ".": 180, "!": 180, "?": 180, "…": 180}
TALK_GAIN = 0.35
CUE_GAIN = 0.50
PITCH_OFFSETS = [-1, 0, 1, -0.5, 0.5, -1, 1, 0]
LENGTH_OFFSETS = [0, 8, 4, 10, 2, 12, 6, 14]
GRUNT_CENTERS = [142, 318, 285, 340, 175, 377, 685, 751]
PRIMARY_CLIPS = [
    f"male_{tone}_{index}.ogg"
    for tone in ("standard", "deep")
    for index in range(1, 5)
]
RECORDING_CLIPS = [f"ORC GRUNT {index}.wav" for index in range(1, 5)]
MIXED_WEIGHT = 0.40
MIXED_PITCH_BASE = 1.5
MIXED_CENTER_OFFSETS = (-5, 9)
MIXED_HIGHPASS_HZ = 60
MIXED_LOWPASS_HZ = 3600
MIXED_SOURCE_NOTES = (
    "\n## M · A + 남성 표준 음절\n\n"
    "- `gm-babble-m-1.wav`~`gm-babble-m-8.wav`는 A 시안의 음절을 바탕으로 "
    "Dialog vocal samples의 `male_standard_1.ogg`~`male_standard_4.ogg`를 각각 두 구간씩 섞었다.\n"
    "- A에서 이어진 원본은 위의 Dialog vocal samples와 orc voice다. "
    "M에 별도의 `male_deep` 층을 추가하지 않았다. 두 원본과 M 가공분은 CC0 1.0이다.\n"
    "- 혼합 계수는 RMS를 맞춘 A 0.60, 남성 표준 음절 0.40이다. "
    "파일별 원본 구간·피치·게인은 [manifest.json](../../../../run-test/assets/voice/manifest.json)에 있다.\n"
    "- `ORC LAUGH.wav`, `ORC FIGHT.wav`, `ORC FIGHT 2.wav`는 미채택 보관 중인 "
    "`gm-laugh-1/2.wav`, `gm-warning-1/2.wav`에만 쓰였으며, 실제 게임의 웃음·경고는 기존 합성음"
    "(`run-test/assets/sfx/gm-laugh.wav`, `gm-warning.wav`)을 사용한다.\n"
)
CUE_PROCESSING_NOTE = (
    "미채택 녹음 웃음·경고 시안(gm-laugh-1/2, gm-warning-1/2) 생성: "
    "녹음의 고정 구간 추출, B 필터 및 약한 리샘플링. "
    "실제 재생은 기존 합성음(run-test/assets/sfx/gm-laugh.wav, gm-warning.wav)을 사용"
)
REVIEW_DECISIONS = {
    "babble_abc": "녹음을 섞은 시안 채택(a, b, c 모두 기존 합성음 대비 우세)",
    "babble_m": "사용자 청취 검토 대기",
    "cues": "기존 합성음 채택(run-test/assets/sfx/gm-laugh.wav, gm-warning.wav); 녹음 시안 gm-laugh-1/2, gm-warning-1/2는 미채택 보관",
}
PACKS = {
    "dialog": {
        "title": "Dialog vocal samples",
        "author": "MirceaKitsune",
        "url": "https://opengameart.org/content/dialog-vocal-samples",
        "archive": "vocal_samples.zip",
        "archive_sha256": "89ec34705f4e583dc6f9d98f99b39ed385ba60cd037a9a0531b829fbc811942f",
        "folder": "mirceakitsune-dialog-vocal-samples",
        "origin": "eSpeak와 Audacity로 제작한 합성 음절. 주 원본으로 음절의 윤곽과 레이어에 사용한다.",
        "credit": "Dialog vocal samples by MirceaKitsune (CC0 1.0).",
        "filenames": PRIMARY_CLIPS,
    },
    "orc": {
        "title": "orc voice",
        "author": "Tim Rockk",
        "url": "https://opengameart.org/content/orc-voice",
        "archive": "all_orc_commander_audio_files_0.zip",
        "archive_sha256": "8788c3eb3c9e82a500314d149a158a5d12b8578de6f5277447bc1c5e761dbde5",
        "folder": "tim-rockk-orc-voice",
        "origin": "작성자가 Audacity로 작업한 오크 연기 녹음. 발성 조각과 미채택 녹음 웃음·경고 시안에 사용한다.",
        "credit": "orc voice by Tim Rockk (CC0 1.0).",
        "filenames": RECORDING_CLIPS + ["ORC FIGHT.wav", "ORC FIGHT 2.wav", "ORC LAUGH.wav"],
    },
}
# The pitch change and longer tails distinguish the three mask treatments.
PROFILES = {
    "a": {"label": "밝고 가벼운 탈", "pitch_base": 4, "base_ms": 49, "interval_ms": 64,
          "lowpass_hz": 4200, "resonance_gain": 0.14, "reflection_gain": 0.10, "dialog_weight": 0.38},
    "b": {"label": "중간 높이의 나무 탈", "pitch_base": 1, "base_ms": 55, "interval_ms": 70,
          "lowpass_hz": 3300, "resonance_gain": 0.23, "reflection_gain": 0.17, "dialog_weight": 0.27},
    "c": {"label": "낮고 울림이 남는 탈", "pitch_base": -2.5, "base_ms": 61, "interval_ms": 76,
          "lowpass_hz": 2500, "resonance_gain": 0.30, "reflection_gain": 0.24, "dialog_weight": 0.22},
}
CUES = [
    ("laugh", "장난스러운 웃음", "ORC LAUGH.wav", 275, 460, 0.5),
    ("laugh", "길게 이어지는 웃음", "ORC LAUGH.wav", 625, 560, -1.0),
    ("warning", "짧고 단호한 경고", "ORC FIGHT.wav", 112, 295, 0.5),
    ("warning", "더 짧게 끊는 경고", "ORC FIGHT 2.wav", 100, 260, 1.5),
]


def frames(milliseconds):
    return round(milliseconds * RATE / 1000)


def read_audio(path):
    import soundfile as sf

    audio, rate = sf.read(path, dtype="float64", always_2d=True)
    mono = audio.mean(axis=1)
    if rate == RATE:
        return mono
    positions = np.arange(round(len(mono) * RATE / rate)) * rate / RATE
    return np.interp(positions, np.arange(len(mono)), mono, right=0)


def lowpass(samples, cutoff_hz):
    weight = 1 - math.exp(-2 * math.pi * cutoff_hz / RATE)
    result = np.empty_like(samples)
    previous = 0
    for index, sample in enumerate(samples):
        previous += weight * (sample - previous)
        result[index] = previous
    return result


def mask_filter(samples, profile):
    body = samples - lowpass(samples, 135)
    body = lowpass(body, profile["lowpass_hz"])
    resonance = lowpass(body, 1400) - lowpass(body, 680)
    result = body + profile["resonance_gain"] * resonance
    delay = frames(7)
    result[delay:] += profile["reflection_gain"] * body[:-delay]
    return result


def rms(samples):
    return float(np.sqrt(np.mean(samples * samples)))


def pitch_slice(samples, start_ms, length_ms, semitones):
    rate_ratio = 2 ** (semitones / 12)
    positions = start_ms * RATE / 1000 + np.arange(frames(length_ms)) * rate_ratio
    return np.interp(positions, np.arange(len(samples)), samples, left=0, right=0)


def centered_start(center_ms, length_ms, semitones):
    return center_ms - 0.5 * length_ms * 2 ** (semitones / 12)


def active_center(samples):
    power = np.convolve(samples ** 2, np.ones(frames(16)) / frames(16), mode="same")
    return round(np.argmax(power) * 1000 / RATE, 3)


def apply_fades(samples, attack_ms, release_ms):
    attack = frames(attack_ms)
    release = frames(release_ms)
    samples[:attack] *= np.sin(np.linspace(0, np.pi / 2, attack)) ** 2
    samples[-release:] *= np.cos(np.linspace(0, np.pi / 2, release)) ** 2
    samples[0] = samples[-1] = 0


def level_gain(samples, target_rms, peak_db):
    return min(target_rms / max(rms(samples), 1e-9),
               10 ** (peak_db / 20) / max(float(np.max(np.abs(samples))), 1e-9))


def shape_clip(samples, attack_ms, release_ms, target_rms, peak_db):
    apply_fades(samples, attack_ms, release_ms)
    return samples * level_gain(samples, target_rms, peak_db)


def pcm16(samples):
    return np.rint(np.clip(samples, -1, 1) * 32767).astype("<i2")


def wav_bytes(samples):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        wav.writeframes(pcm16(samples).tobytes())
    return buffer.getvalue()


def describe(samples, use, layers, gain):
    return {
        "use": use, "frames": len(samples), "duration_ms": round(1000 * len(samples) / RATE, 3),
        "rms": round(rms(samples), 5), "peak_dbfs": round(20 * math.log10(np.max(np.abs(samples))), 2),
        "loop": False, "suggested_gain_linear": gain, "sources": layers,
    }


def layer(pack, source, start_ms, pitch, weight):
    return {
        "pack": pack, "file": source, "start_ms": round(start_ms, 3),
        "resampling_pitch_semitones": pitch, "rms_matched_mix_weight": weight,
    }


def draft(originals):
    clips = {}
    entries = {}
    for bank, profile in PROFILES.items():
        for index, primary_name in enumerate(PRIMARY_CLIPS):
            name = f"gm-babble-{bank}-{index + 1}.wav"
            length = profile["base_ms"] + LENGTH_OFFSETS[index]
            pitch = profile["pitch_base"] + PITCH_OFFSETS[index]
            primary = originals[primary_name]
            primary_start = centered_start(active_center(primary) + 3, length, pitch)
            voice_name = RECORDING_CLIPS[index % len(RECORDING_CLIPS)]
            voice_start = centered_start(GRUNT_CENTERS[index], length, pitch)
            guide = mask_filter(pitch_slice(primary, primary_start, length, pitch), profile)
            voice = mask_filter(pitch_slice(originals[voice_name], voice_start, length, pitch), profile)
            guide /= max(rms(guide), 1e-9)
            voice /= max(rms(voice), 1e-9)
            contour = lowpass(np.abs(guide), 45)
            contour /= max(float(np.max(contour)), 1e-9)
            voice *= 0.72 + 0.28 * contour
            weight = profile["dialog_weight"]
            audio = shape_clip(weight * guide + (1 - weight) * voice, 5, 13, 0.105, -6)
            clips[name] = audio
            entries[name] = describe(audio, profile["label"] + "의 글자당 음절",
                                     [layer("dialog", primary_name, primary_start, pitch, weight),
                                      layer("orc", voice_name, voice_start, pitch, 1 - weight)], TALK_GAIN)

    for index, (kind, label, original, start, length, pitch) in enumerate(CUES):
        variation = index % 2 + 1
        name = f"gm-{kind}-{variation}.wav"
        audio = pitch_slice(originals[original], start, length, pitch)
        audio = shape_clip(mask_filter(audio, PROFILES["b"]), 7, 36, 0.12, -5)
        clips[name] = audio
        entries[name] = describe(audio, f"{label} (미채택 녹음 시안)", [layer("orc", original, start, pitch, 1)], CUE_GAIN)
        entries[name]["status"] = "unadopted"
        entries[name]["replaced_by"] = f"run-test/assets/sfx/gm-{kind}.wav"
    return clips, entries


def read_standard_male():
    import sdl2
    from sdl2 import sdlmixer

    folder = ORIGINALS / PACKS["dialog"]["folder"]
    sdl2.SDL_SetHintWithPriority(b"SDL_AUDIODRIVER", b"dummy", sdl2.SDL_HINT_OVERRIDE)
    if sdl2.SDL_InitSubSystem(sdl2.SDL_INIT_AUDIO) < 0:
        raise RuntimeError(sdl2.SDL_GetError().decode(errors="replace"))
    try:
        if sdlmixer.Mix_OpenAudioDevice(RATE, sdl2.AUDIO_F32SYS, 1, 1024, None, 0) < 0:
            raise RuntimeError(sdl2.SDL_GetError().decode(errors="replace"))
        try:
            originals = {}
            for name in PRIMARY_CLIPS[:4]:
                chunk = sdlmixer.Mix_LoadWAV(str(folder / name).encode("utf-8"))
                if not chunk:
                    raise RuntimeError(f"{name}: {sdl2.SDL_GetError().decode(errors='replace')}")
                try:
                    raw = ctypes.string_at(chunk.contents.abuf, chunk.contents.alen)
                    originals[name] = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
                finally:
                    sdlmixer.Mix_FreeChunk(chunk)
            return originals
        finally:
            sdlmixer.Mix_CloseAudio()
    finally:
        sdl2.SDL_QuitSubSystem(sdl2.SDL_INIT_AUDIO)


def mixed_draft(a_clips):
    originals = read_standard_male()
    centers = {name: active_center(audio) for name, audio in originals.items()}
    clips = {}
    entries = {}
    for index, pitch_offset in enumerate(PITCH_OFFSETS):
        number = index + 1
        a_name = f"gm-babble-a-{number}.wav"
        a = a_clips[a_name]
        length_ms = 1000 * len(a) / RATE
        name = PRIMARY_CLIPS[index % 4]
        original = originals[name]
        pitch = MIXED_PITCH_BASE + pitch_offset
        source_span_ms = length_ms * 2 ** (pitch / 12)
        center = centers[name] + MIXED_CENTER_OFFSETS[index // 4]
        start_ms = max(0, min(centered_start(center, length_ms, pitch),
                              1000 * len(original) / RATE - source_span_ms))
        body = pitch_slice(original, start_ms, length_ms, pitch)
        body = lowpass(body - lowpass(body, MIXED_HIGHPASS_HZ), MIXED_LOWPASS_HZ)
        apply_fades(body, 5, 13)
        a_gain = 1 / max(rms(a), 1e-9)
        body_gain = 1 / max(rms(body), 1e-9)
        mix = (1 - MIXED_WEIGHT) * a_gain * a + MIXED_WEIGHT * body_gain * body
        gain = level_gain(mix, 0.105, -6)
        audio = mix * gain
        output_name = f"gm-babble-m-{number}.wav"
        clips[output_name] = audio
        layers = [
            {**layer("generated", a_name, 0, 0, 1 - MIXED_WEIGHT),
             "end_ms": round(length_ms, 3), "rms_matching_gain_linear": round(a_gain, 6)},
            {**layer("dialog", name, start_ms, pitch, MIXED_WEIGHT),
             "end_ms": round(start_ms + source_span_ms, 3), "rms_matching_gain_linear": round(body_gain, 6)},
        ]
        entries[output_name] = describe(audio, "A와 남성 표준 음절을 섞은 글자당 음절", layers, TALK_GAIN)
        entries[output_name]["mix_gain_linear"] = round(gain, 6)
    return clips, entries


def phrase_samples(clips, bank, interval_ms):
    hits = []
    cursor_ms = 120
    spoken = 0
    for char in PHRASE:
        if char.isalnum():
            index = ORDER[spoken % len(ORDER)]
            hits.append((frames(cursor_ms), clips[f"gm-babble-{bank}-{index}.wav"]))
            spoken += 1
        cursor_ms += max(interval_ms, HOLDS.get(char, 0))
    length = max(frames(cursor_ms), max(start + len(clip) for start, clip in hits))
    result = np.zeros(length + frames(180))
    for start, clip in hits:
        result[start:start + len(clip)] += clip
    return result * min(0.75 / np.max(np.abs(result)), 0.75)


def build_sources():
    sources = {}
    audio = {}
    for key, pack in PACKS.items():
        record = {k: v for k, v in pack.items() if k != "filenames"}
        record.update({
            "download_url": "https://opengameart.org/sites/default/files/" + pack["archive"],
            "downloaded_at": "2026-12-05",
            "license": "CC0-1.0", "license_url": LICENSE_URL, "attribution_required": False,
            "files": {},
        })
        for name in pack["filenames"]:
            path = ORIGINALS / pack["folder"] / name
            raw = path.read_bytes()
            record["files"][name] = {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}
            audio[name] = read_audio(path)
        sources[key] = record
    return sources, audio


def source_notes(sources):
    paragraphs = [
        "# 윷토체스 GM 음성 원본", "",
        "2026-12-05(KST)에 OpenGameArt의 ZIP에서 사용한 오디오 파일만 추출했다. 압축 내부 파일은 실행하지 않았다.",
        f"두 음원의 원본과 이번 시안의 가공분은 [CC0 1.0 Universal]({LICENSE_URL})로 제공한다.",
        "복제·가공·재배포가 가능하다. 의무 출처 표기, 동일조건변경허락, 비상업 제한은 없다.",
        "선택 표기 문구를 아래에 적었다. 기존 합성음으로 만든 비교 청취 파일에는 원본 프로젝트 자산의 조건이 적용된다.",
    ]
    for entry in sources.values():
        paragraphs += [
            "", f"## {entry['title']}", "",
            f"- 작성자 {entry['author']}. {entry['origin']} [원본 페이지]({entry['url']})",
            f"- 라이선스 CC0 1.0. 다운로드 {entry['downloaded_at']}(KST). "
            f"[{entry['archive']}]({entry['download_url']})",
            f"- 원본 ZIP SHA-256 `{entry['archive_sha256']}`",
            f"- 선택 표기 문구 `{entry['credit']}`",
            "", "| 보관 파일 | 바이트 | SHA-256 |", "|---|---:|---|",
        ]
        for filename, details in entry["files"].items():
            path = quote(f'{entry["folder"]}/{filename}')
            paragraphs.append(f"| [{filename}]({path}) | {details['bytes']} | `{details['sha256']}` |")
    return "\n".join(paragraphs) + "\n" + MIXED_SOURCE_NOTES


def playback_spec():
    return {
        "events": {
            "preview": "이벤트 예고", "tile_adjust": "칸 조정", "piece_place": "말 배치",
            "piece_push": "말 조종 및 뒤로 밀기", "combo_ban": "족보 금지",
            "card_seal": "패 봉인", "luck_decrease": "운 감소",
        },
        "talk": {
            "file_pattern": "gm-babble-{bank}-{1..8}.wav",
            "default_bank": "b", "choose_one_bank_per_overlay": True, "sequence": ORDER,
            "start_at_sequence_index": 0, "repeat_sequence": True,
            "units": "NFC로 정규화한 뒤 화면에 나타나는 문자·숫자당 음절 파일 1개",
            "interval_ms": {bank: profile["interval_ms"] for bank, profile in PROFILES.items()},
            "silence": "공백·줄바꿈·기호·문장부호는 무성. 나머지 무성 문자는 기본 1칸.",
            "punctuation_interval_ms": HOLDS,
            "punctuation_rule": "문장부호 슬롯은 기본 간격 대신 지정값을 사용한다.",
            "runtime_pitch_semitones": [0, 0],
            "fast_forward": "글자 일괄 표시로 건너뛴 음절은 재생하지 않는다. 한 프레임에 여러 글자가 나오면 마지막 발성 문자만 재생한다.",
            "stop": "대사를 닫거나 넘기면 대기 중인 음절을 버린다. 재생 중인 짧은 음절은 한 번 끝난다.",
            "gain_linear": TALK_GAIN,
        },
        "cues": {
            "source": "existing_synthetic_sfx",
            "laugh": {"file": "run-test/assets/sfx/gm-laugh.wav", "gain_linear": 0.35,
                      "trigger": "웃음 연출에 맞춰 첫 글자 전에 1회 재생하고 끝난 뒤 대사 시작",
                      "unadopted_recorded_drafts": ["gm-laugh-1.wav", "gm-laugh-2.wav"]},
            "warning": {"file": "run-test/assets/sfx/gm-warning.wav", "gain_linear": 0.4,
                        "trigger": "경고 오버레이가 열릴 때 첫 글자 전에 1회 재생하고 끝난 뒤 대사 시작",
                        "unadopted_recorded_drafts": ["gm-warning-1.wav", "gm-warning-2.wav"]},
            "variation": "기존 합성음 단일 파일을 사용한다. 녹음 시안 1·2번 번갈아 재생은 미채택.",
            "priority": "같은 오버레이에 웃음과 경고가 함께 있으면 경고 1개를 우선한다.",
        },
    }


def mixed_outputs(root, a_clips, manifest):
    voice = root / "run-test/assets/voice"
    review = root / "docs/art-review/voice-review-audio"
    interval = PROFILES["a"]["interval_ms"]
    clips, entries = mixed_draft(a_clips)
    recorded = phrase_samples(clips, "m", interval)
    draft_path = review / "recorded-m.wav"

    manifest["files"].update(entries)
    playback = manifest["playback"]
    playback["talk"]["default_bank"] = "m"
    playback["talk"]["interval_ms"]["m"] = interval
    playback["cues"] = playback_spec()["cues"]
    manifest["sources"]["orc"]["origin"] = PACKS["orc"]["origin"]
    manifest["processing"]["cues"] = CUE_PROCESSING_NOTE
    for index, (kind, label, _, _, _, _) in enumerate(CUES):
        entry = manifest["files"].get(f"gm-{kind}-{index % 2 + 1}.wav")
        if entry is not None:
            entry["use"] = f"{label} (미채택 녹음 시안)"
            entry["status"] = "unadopted"
            entry["replaced_by"] = f"run-test/assets/sfx/gm-{kind}.wav"
    manifest["review"]["decisions"] = REVIEW_DECISIONS
    manifest["processing"]["profile_settings"]["m"] = {
        "label": "A + 남성 표준 음절",
        "interval_ms": interval,
        "duration_range_ms": [49, 63],
        "a_baked_pitch_range_semitones": [3, 5],
        "male_standard_pitch_range_semitones": [MIXED_PITCH_BASE - 1, MIXED_PITCH_BASE + 1],
        "rms_matched_mix_weights": {"a": 1 - MIXED_WEIGHT, "male_standard": MIXED_WEIGHT},
        "male_standard_band_limits_hz": [MIXED_HIGHPASS_HZ, MIXED_LOWPASS_HZ],
        "male_standard_center_offsets_ms": MIXED_CENTER_OFFSETS,
        "male_standard_decoder": "SDL2_mixer",
        "fade_ms": [5, 13],
        "rms_target": 0.105,
        "peak_ceiling_dbfs": -6,
    }
    previews = manifest["review"]["phrase_previews"]
    previews["m"] = {
        "draft": draft_path.relative_to(root).as_posix(),
        "baseline": previews["a"]["draft"],
        "draft_duration_ms": round(1000 * len(recorded) / RATE, 3),
        "baseline_duration_ms": previews["a"]["draft_duration_ms"],
        "interval_ms": interval,
    }
    output = {voice / name: wav_bytes(audio) for name, audio in clips.items()}
    output[draft_path] = wav_bytes(recorded)
    return output


def manifest_bytes(manifest):
    return (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8-sig")


def render_mixed(root):
    voice = root / "run-test/assets/voice"
    manifest_path = voice / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    sources_doc = root / manifest["source_notes"]
    notes = sources_doc.read_text(encoding="utf-8-sig")
    a_clips = {}
    for n in range(1, 9):
        name = f"gm-babble-a-{n}.wav"
        with wave.open(str(voice / name), "rb") as wav:
            if (wav.getframerate(), wav.getsampwidth(), wav.getnchannels()) != (RATE, 2, 1):
                raise ValueError(f"{name}: expected 44.1 kHz, mono, 16-bit PCM")
            a_clips[name] = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2") / 32768

    output = mixed_outputs(root, a_clips, manifest)
    pending = {}
    for path, contents in output.items():
        if not path.exists():
            pending[path] = contents
        elif path.read_bytes() != contents:
            raise FileExistsError(f"기존 WAV를 보존하기 위해 중단합니다: {path}")
    for path, contents in pending.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(contents)
    manifest_path.write_bytes(manifest_bytes(manifest))
    if "\n## M · A + 남성 표준 음절\n" not in notes:
        sources_doc.write_text(notes.rstrip("\n") + "\n" + MIXED_SOURCE_NOTES, encoding="utf-8-sig")
    print(f"{len(pending)} new M WAVs ({len(output)} total), manifest.json, and SOURCES.md")


def render(root):
    voice = root / "run-test/assets/voice"
    review = root / "docs/art-review/voice-review-audio"
    comparison = root / "run-test/assets/sfx"
    sources_doc = root / "docs/art-review/sources/voice/SOURCES.md"
    for item in (voice, review, sources_doc):
        if item.exists():
            raise FileExistsError(f"기존 산출물을 보존하기 위해 중단합니다: {item}")

    sources, originals = build_sources()
    clips, entries = draft(originals)
    output = {voice / name: wav_bytes(audio) for name, audio in clips.items()}
    previews = {}
    for bank, profile in PROFILES.items():
        keys = [f"gm-babble-{bank}-{index}.wav" for index in ORDER]
        baseline = {name: read_audio(comparison / name) for name in keys}
        draft_path = review / f"recorded-{bank}.wav"
        baseline_path = review / f"synthetic-{bank}.wav"
        recorded = phrase_samples(clips, bank, profile["interval_ms"])
        synthetic = phrase_samples(baseline, bank, profile["interval_ms"])
        output[draft_path] = wav_bytes(recorded)
        output[baseline_path] = wav_bytes(synthetic)
        previews[bank] = {
            "draft": draft_path.relative_to(root).as_posix(),
            "baseline": baseline_path.relative_to(root).as_posix(),
            "draft_duration_ms": round(1000 * len(recorded) / RATE, 3),
            "baseline_duration_ms": round(1000 * len(synthetic) / RATE, 3),
            "interval_ms": profile["interval_ms"],
        }

    manifest = {
        "status": "listening_draft",
        "audio": {"container": "WAV", "encoding": "PCM signed little-endian",
                  "sample_rate_hz": RATE, "bit_depth": 16, "channels": 1},
        "license": {"id": "CC0-1.0", "url": LICENSE_URL, "attribution_required": False,
                    "share_alike_required": False, "noncommercial_only": False},
        "source_notes": sources_doc.relative_to(root).as_posix(),
        "source_root": ORIGINALS.relative_to(ROOT).as_posix(),
        "sources": sources,
        "processing": {
            "talk": "에너지 중심의 짧은 구간 추출, 리샘플링에 의한 피치 및 포먼트 동반 이동, "
                    "합성 원본의 진폭 윤곽을 녹음 층에 적용한 후 RMS를 맞춘 두 층을 혼합",
            "cues": CUE_PROCESSING_NOTE,
            "mask": "135 Hz 저역 제거, 음색별 저역 통과 필터, 680~1400 Hz 부근의 공명 및 7 ms 반사",
            "talk_fade_ms": [5, 13], "cue_fade_ms": [7, 36],
            "talk_rms_target": 0.105, "talk_peak_ceiling_dbfs": -6,
            "cue_rms_target": 0.12, "cue_peak_ceiling_dbfs": -5,
            "profile_settings": {
                bank: {**profile, "baked_pitch_range_semitones": [profile["pitch_base"] - 1,
                                                                profile["pitch_base"] + 1],
                       "duration_range_ms": [profile["base_ms"], profile["base_ms"] + 14]}
                for bank, profile in PROFILES.items()
            },
        },
        "playback": playback_spec(),
        "files": entries,
        "review": {"phrase": PHRASE, "initial_silence_ms": 120, "final_silence_ms": 180,
                   "phrase_previews": previews, "decisions": REVIEW_DECISIONS, "in_game": False},
    }
    a_clips = {name: pcm16(audio) / 32768 for name, audio in clips.items()
               if name.startswith("gm-babble-a-")}
    output.update(mixed_outputs(root, a_clips, manifest))
    output[voice / "manifest.json"] = manifest_bytes(manifest)
    output[sources_doc] = source_notes(sources).encode("utf-8-sig")
    for path, contents in output.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(contents)
    print(f"{len(manifest['files'])} voice WAVs, {len(previews) * 2 - 1} listening WAVs, manifest.json, and SOURCES.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=ROOT,
                        help="Checkout or staging root with run-test/assets/sfx. Output paths must be empty.")
    parser.add_argument("--mixed-only", action="store_true",
                        help="Add M to existing A WAVs and manifest without overwriting any WAV.")
    args = parser.parse_args()
    output_root = args.output_root.resolve()
    if args.mixed_only:
        render_mixed(output_root)
    else:
        render(output_root)
