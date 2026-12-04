"""Original procedural SFX. Run from the project root; never overwrites files.

Only wave, math and random are imported. Create run-test/assets/sfx first.
All output paths are relative to the project root. No playback or game imports.
"""

import wave
import math
import random


RATE = 44100
SEED = 20261204
PEAK = int(32768 * 10 ** (-3 / 20))
SFX = "run-test/assets/sfx/"
REVIEW = "docs/art-review/"
TAU = 2 * math.pi
rng = random.Random(SEED)


def silence(ms):
    return [0.0] * round(RATE * ms / 1000)


def fade(samples, attack=4, release=8):
    """Raised cosine edges; the first and last samples are exactly zero."""
    a = min(len(samples) // 2, max(2, round(RATE * attack / 1000)))
    r = min(len(samples) // 2, max(2, round(RATE * release / 1000)))
    for i in range(a):
        samples[i] *= 0.5 - 0.5 * math.cos(math.pi * i / (a - 1))
    for i in range(r):
        samples[-1 - i] *= 0.5 - 0.5 * math.cos(math.pi * i / (r - 1))
    return samples


def tone(ms, hz, end=None, decay=3.5, harmonics=(1.0, 0.25, 0.08)):
    result = silence(ms)
    phase = 0.0
    for i in range(len(result)):
        u = i / max(1, len(result) - 1)
        frequency = hz if end is None else hz * (end / hz) ** u
        phase += TAU * frequency / RATE
        result[i] = sum(weight * math.sin(phase * (h + 1))
                        for h, weight in enumerate(harmonics)) * math.exp(-decay * u)
    return fade(result)


def noise(ms, color="band", decay=4.0):
    result = silence(ms)
    low = 0.0
    slow = 0.0
    for i in range(len(result)):
        white = rng.uniform(-1.0, 1.0)
        low += 0.22 * (white - low)
        slow += 0.025 * (white - slow)
        value = low - slow if color == "band" else slow
        result[i] = value * math.exp(-decay * i / max(1, len(result) - 1))
    return fade(result, 3, 12)


def layer(ms, *parts):
    """Each part is (start in ms, samples, relative amplitude)."""
    result = silence(ms)
    for at, samples, gain in parts:
        start = round(at * RATE / 1000)
        for i in range(min(len(samples), len(result) - start)):
            result[start + i] += samples[i] * gain
    return result


def wood(ms, hz=480):
    return layer(ms, (0, tone(ms, hz, decay=7), 1.0),
                 (0, tone(ms, hz * 2.73, decay=10, harmonics=(1.0,)), 0.25),
                 (0, noise(ms, decay=10), 0.55))


def melody(frequencies, step, tail=160, harmonics=(1.0, 0.18, 0.04)):
    return layer((len(frequencies) - 1) * step + tail,
                 *((i * step, tone(tail, hz, decay=3, harmonics=harmonics), 1.0)
                   for i, hz in enumerate(frequencies)))


def babble(ms, hz, formants, variant):
    """Harmonic source with three vowel resonances, not a sampled voice."""
    voice_rng = random.Random(SEED + variant)
    harmonics = []
    for h in range(1, 25):
        frequency = h * hz
        weight = 0.045 / h
        for center, width, amplitude in formants:
            weight += amplitude * math.exp(-0.5 * ((frequency - center) / width) ** 2)
        harmonics.append((h, weight))
    result = silence(ms)
    phase = 0.0
    breath = 0.0
    for i in range(len(result)):
        u = i / max(1, len(result) - 1)
        pitch = hz * (1.045 - 0.085 * u + 0.01 * math.sin(TAU * 2 * u))
        phase += TAU * pitch / RATE
        breath += 0.18 * (voice_rng.uniform(-1.0, 1.0) - breath)
        value = sum(weight * math.sin(h * phase) for h, weight in harmonics)
        result[i] = (value + 0.055 * breath) * math.sin(math.pi * u) ** 0.65
    return fade(result, 5, 8)


def reel_loop():
    """Exactly 1 second, 24 pulses; all oscillators have integer cycle counts.

    The periodic cosine gate supplies the same fade to every pulse, including
    the loop boundary. No independently randomized seam or silent tail.
    """
    frequencies = [(hz, rng.uniform(0, TAU)) for hz in range(900, 3601, 113)]
    result = silence(1000)
    for i in range(len(result)):
        t = i / RATE
        gate = (0.5 - 0.5 * math.cos(TAU * 24 * t)) ** 2
        motor = 0.35 * math.sin(TAU * 96 * t) + 0.14 * math.sin(TAU * 192 * t)
        texture = sum(math.sin(TAU * hz * t + phase) for hz, phase in frequencies) / len(frequencies)
        result[i] = gate * (motor + 0.28 * texture)
    result[0] = result[-1] = 0.0
    return result


def make_sounds():
    sounds = []

    def add(name, purpose, samples, category="game", loop=False, gain=0.5, **details):
        sounds.append(dict(file=name + ".wav", purpose=purpose, samples=samples,
                           category=category, loop=loop, suggested_gain=gain, **details))

    vowels = ((560, 1120), (360, 1840), (300, 2340), (640, 1480),
              (420, 960), (720, 1640), (340, 2100), (520, 1340))
    durations = (48, 54, 60, 66, 72, 78, 84, 88)
    for voice, base, shift, width in (("a", 180, 0.85, 130),
                                     ("b", 255, 1.0, 105),
                                     ("c", 345, 1.22, 160)):
        for i, (ms, centers) in enumerate(zip(durations, vowels)):
            hz = base * (0.94 + i * 0.018)
            formants = ((centers[0] * shift, width, 0.85),
                        (centers[1] * shift, width * 1.4, 0.45),
                        (2900 * shift, width * 2, 0.14))
            add(f"gm-babble-{voice}-{i + 1}", f"GM 음색 {voice.upper()} 음절 {i + 1}",
                babble(ms, hz, formants, 100 * ord(voice) + i), "gm", gain=0.16,
                fundamental_hz=round(hz, 2), formants_hz=[round(f[0], 2) for f in formants])

    laugh_parts = []
    for i, (at, ms, hz, gain) in enumerate(((0, 80, 235, 1), (100, 75, 275, 0.9),
                                          (200, 70, 300, 0.8), (300, 90, 245, 0.7))):
        laugh_parts.append((at, babble(ms, hz, ((650, 140, 0.9), (1250, 220, 0.5)), 700 + i), gain))
    add("gm-laugh", "게임마스터 웃음", layer(440, *laugh_parts), "gm", gain=0.35)
    add("gm-warning", "게임마스터 경고", layer(320,
        (0, babble(125, 165, ((420, 100, 1), (980, 190, 0.45)), 800), 1),
        (155, babble(145, 138, ((350, 100, 1), (840, 190, 0.4)), 801), 0.9)), "gm", gain=0.4)

    add("deck-draw", "덱 클릭 및 카드 뽑기", layer(150,
        (0, wood(65, 620), 0.7), (25, noise(120, decay=2.8), 1.4),
        (10, tone(120, 720, 340, decay=4), 0.22)))
    add("card-land", "카드 착지", layer(110,
        (0, wood(110, 240), 1), (0, noise(70, decay=6), 0.8)))
    add("card-select", "카드 선택", tone(65, 780, 1040, decay=3), gain=0.3)
    add("card-reroll", "카드 리롤 및 덱으로 복귀", layer(280,
        (0, tone(230, 350, 1250, decay=1.7), 0.4), (0, noise(240, decay=1.4), 1.6),
        (220, wood(60, 610), 0.8)))
    add("card-lock", "카드 잠금", layer(100,
        (0, wood(45, 720), 0.6), (30, wood(70, 380), 1)), gain=0.35)
    add("card-unlock", "카드 잠금 해제", layer(130,
        (0, wood(50, 380), 0.6), (35, tone(95, 720, 980), 1)), gain=0.35)
    add("slot-insert", "슬롯에 카드 투입", layer(160,
        (0, noise(100, decay=2.5), 1.6), (65, wood(95, 290), 1)))
    add("lever-pull", "레버 당김", layer(300,
        (0, wood(65, 280), 0.7), (30, tone(200, 180, 90, decay=1.5), 0.8),
        (45, noise(210, "low", decay=1), 1), (220, wood(80, 350), 1)))
    add("reel-spin-loop", "릴 회전 반복", reel_loop(), loop=True, gain=0.3)
    add("reel-stop-o", "릴 정지 O", layer(210,
        (0, wood(60, 550), 0.6), (20, tone(190, 880, decay=3), 1),
        (35, tone(175, 1320, decay=3), 0.4)))
    add("reel-stop-x", "릴 정지 X", layer(230,
        (0, wood(65, 280), 1), (20, tone(210, 290, 190, decay=3), 0.65),
        (25, noise(150, decay=5), 0.55)))

    for name, purpose, notes, step, tail in (
        ("pair", "페어", (392, 494), 110, 210),
        ("triple", "트리플", (392, 494, 587), 110, 220),
        ("straight", "스트레이트", (392, 440, 494, 587), 110, 230),
        ("four-kind", "포카드", (392, 494, 587, 784, 988), 125, 260)):
        add("combo-" + name, f"족보 성립: {purpose}", melody(notes, step, tail), gain=0.6)

    add("score-tick", "점수 상승 틱", tone(45, 1160, 1320, decay=4), gain=0.22)
    add("flame-ignite", "점수 불꽃 점화", layer(220,
        (0, noise(220, decay=2), 1.7), (0, tone(190, 160, 420, decay=3), 0.6)))
    for stage, length, low, high in ((1, 280, 220, 550), (2, 360, 280, 740), (3, 460, 350, 990)):
        add(f"flame-level-up-{stage}", f"불꽃 {stage}단계 진입", layer(length,
            (0, noise(length, decay=2.7), 1.4), (0, tone(length, low, high, decay=2), 0.7),
            (length - 150, tone(150, high, decay=3), 0.55)), gain=0.55 + stage * 0.05)

    add("multiplier-up", "곱 배율 상승", layer(850,
        (0, tone(580, 90, 280, decay=2, harmonics=(1, 0.4, 0.15)), 0.85),
        (0, noise(350, decay=2), 0.9), (90, tone(760, 392, decay=2), 0.6),
        (150, tone(700, 587, decay=2), 0.5), (220, tone(630, 784, decay=2), 0.55),
        (290, tone(560, 1175, decay=2), 0.45), (100, noise(550, decay=3), 0.7)), gain=0.85)
    add("piece-step", "말 한 칸 이동", wood(85, 420), gain=0.35)
    add("arrival-confirm", "말 도착 확정", melody((523, 784), 90, 210), gain=0.55)
    add("battle-hit", "전투 타격", layer(160,
        (0, tone(150, 150, 55, decay=5), 1), (0, noise(110, decay=5), 1.6)), gain=0.65)
    add("battle-guard", "전투 방어", layer(220,
        (0, tone(220, 440, decay=5), 1), (0, tone(200, 980, decay=6), 0.45),
        (0, noise(70, decay=7), 0.8)), gain=0.6)
    add("battle-victory", "전투 승리", melody((392, 494, 587, 784), 170, 390), gain=0.7)
    add("battle-defeat", "전투 패배", melody((392, 349, 294, 196), 150, 350,
        harmonics=(1, 0.14, 0.03)), gain=0.55)
    add("hp-heal", "체력 회복", melody((523, 659, 784), 90, 180), gain=0.45)
    add("potion-use", "물약 사용", layer(300,
        (0, tone(100, 310, 580, decay=2), 0.9),
        (85, tone(110, 420, 850, decay=2), 0.75),
        (175, tone(125, 560, 1120, decay=2), 0.6), (0, noise(240, "low", decay=3), 0.5)))
    add("shop-buy", "상점 구매", melody((1046, 1318), 70, 160), gain=0.4)
    add("button-click", "버튼 클릭", wood(50, 690), gain=0.25)
    add("gm-event-open", "게임마스터 이벤트 오버레이 열림", layer(500,
        (0, tone(450, 196, 294, decay=2), 0.7),
        (100, tone(400, 392, decay=2), 0.6), (180, tone(320, 466, decay=2), 0.45),
        (0, noise(400, decay=2), 1)), gain=0.5)
    add("hand-seal", "패 봉인 이벤트", layer(430,
        (0, tone(350, 330, 82, decay=2), 0.85),
        (90, noise(250, decay=3), 1.5), (230, wood(200, 135), 1),
        (235, tone(195, 190, 125, decay=4), 0.6)), gain=0.6)
    return sounds


def json_value(value):
    # Only the fixed, controlled manifest schema is serialized here.
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "{" + ", ".join(json_value(k) + ": " + json_value(v) for k, v in value.items()) + "}"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(json_value(v) for v in value) + "]"
    return str(value)


def ensure_new(paths):
    for path in paths:
        try:
            with open(path, "rb"):
                pass
        except FileNotFoundError:
            continue
        raise FileExistsError("Existing file preserved: " + path)


def write_wav(path, samples):
    samples = fade(samples) if not path.endswith("reel-spin-loop.wav") else samples
    scale = PEAK / max(abs(x) for x in samples)
    pcm = [round(x * scale) for x in samples]
    data = bytearray()
    for value in pcm:
        data.extend(int(value).to_bytes(2, "little", signed=True))
    with open(path, "xb") as raw:
        with wave.open(raw, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(RATE)
            wav.writeframes(data)
    peak = max(abs(v) for v in pcm)
    rms = math.sqrt(sum(v * v for v in pcm) / len(pcm))
    return dict(duration_ms=round(1000 * len(pcm) / RATE, 4),
                sample_frames=len(pcm), bytes=44 + len(data),
                peak_dbfs=round(20 * math.log10(peak / 32768), 6),
                rms_dbfs=round(20 * math.log10(rms / 32768), 4),
                first_sample=pcm[0], last_sample=pcm[-1],
                boundary_delta=abs(pcm[0] - pcm[-1]))


def main():
    sounds = make_sounds()
    paths = [SFX + s["file"] for s in sounds]
    paths += [SFX + "manifest.json", REVIEW + "sfx-review.md", REVIEW + "sfx-review.html"]
    ensure_new(paths)
    entries = []
    for sound in sounds:
        samples = sound.pop("samples")
        sound.update(write_wav(SFX + sound["file"], samples))
        entries.append(sound)

    manifest = dict(schema_version=1, title="윷토체스 합성 효과음", seed=SEED,
        generator=REVIEW + "make_sfx.py", sample_rate_hz=RATE, channels=1,
        bits_per_sample=16, encoding="signed little-endian PCM WAV",
        file_count=len(entries), peak_ceiling_dbfs=-3.0,
        dbfs_reference="absolute PCM amplitude / 32768",
        external_audio_used=False, subjective_review="사용자 청취 판단 대기",
        game_playback_tested=False, suggested_gain_range="0..1 relative amplitude; advisory only",
        normalization="Each file peak-normalized independently; loudness is not LUFS normalized.",
        fade="Raised cosine attack/release; periodic pulse gate on reel loop; endpoints zero.",
        loop_notes="Only reel-spin-loop.wav loops. Stop loop before O/X stop sound; fade at runtime for interruptions.",
        babble_notes="Choose one timbre per GM. Randomize its 8 syllables per printed character; overlap/rate policy is not integrated.",
        files=entries)
    with open(SFX + "manifest.json", "x", encoding="utf-8-sig", newline="\n") as out:
        out.write("{\n" + ",\n".join("  " + json_value(k) + ": " + json_value(v)
                                      for k, v in manifest.items()) + "\n}\n")

    total_ms = sum(e["duration_ms"] for e in entries)
    md = ["# 윷토체스 효과음 리소스 리뷰", "",
          "사용자가 음색을 판단하기 위한 목록이다. 미감 합격/불합격 판정을 하지 않았다.", "",
          "- WAV 59개: GM 음절 24개, 웃음/경고 2개, 게임 효과음 33개(불꽃 단계별 3개 포함).",
          f"- 전체 길이 합계: {total_ms / 1000:.3f}초. 프레임/화면 배율: 오디오이므로 해당 없음.",
          "- 전 파일: 44,100Hz, 16bit signed little-endian PCM, 모노, 압축 없음.",
          f"- 합성 PCM 피크 범위: {min(e['peak_dbfs'] for e in entries):.6f} ~ {max(e['peak_dbfs'] for e in entries):.6f}dBFS.",
          "- 모든 파일의 첫/끝 PCM 샘플은 0. 루프 경계 샘플 차이는 0.",
          "- 파일별 피크 정규화다. 체감 음량/LUFS 정규화가 아니다. suggested_gain은 조정용 제안값이다.",
          "- 고정 시드: 20261204. 원본 파형은 wave/math/random으로 합성했다. 외부 음원은 쓰지 않았다.",
          "- 게임 코드 수정, 빌드, 게임 실행, 재생 테스트, git commit을 하지 않았다.", "",
          "## 전체 파일과 길이", "",
          "아래 경로는 `run-test/assets/sfx/` 기준이다. 길이는 샘플 수에서 계산했다.", "",
          "| 파일 | 용도 | 길이(ms) | PCM 샘플 프레임 | 반복 | 권장 상대 게인 |",
          "|---|---|---:|---:|---|---:|"]
    for e in entries:
        md.append(f"| `{e['file']}` | {e['purpose']} | {e['duration_ms']:g} | {e['sample_frames']} | {'예' if e['loop'] else '아니오'} | {e['suggested_gain']:g} |")
    md += ["", "## 청취 시트", "",
           "[sfx-review.html](sfx-review.html)을 브라우저로 직접 열어 파일별 재생 버튼을 누른다. 자동 재생은 없다.",
           "릴 회전 행의 반복 체크박스로 루프를 켤 수 있다. 이 페이지 재생은 브라우저 청취용이다.", "",
           "## 재현", "",
           "프로젝트 루트에서 `python docs/art-review/make_sfx.py`로 합성한다.",
           "필수 폴더: `run-test/assets/sfx/`, `docs/art-review/`. 별도 패키지/외부 도구가 필요 없다.",
           "기존 출력이 하나라도 있으면 생성 전에 중단한다. 재생성은 별도 복제본의 빈 출력 경로에서 한다.",
           "Python 실행 환경에 따라 부동소수점의 최하위 비트 차이가 생길 수 있다.", "",
           "## 사용자에게 맡긴 확인과 불확실점", "",
           "- 음색 선호와 동물의 숲 같은 발화 인상은 사용자가 직접 판단한다. 실제 발음/단어 음성은 아니다.",
           "- GM 글자 출력 간격이 48~88ms보다 짧으면 겹칠 수 있다. 음절별 채널/중단/빈도 정책은 게임 담당자가 정한다.",
           "- 릴 루프는 1,000ms/24펄스다. 파일 경계는 0이지만 실제 pico2d/SDL의 반복 지연 여부는 확인하지 않았다.",
           "- WAV 포맷은 요청대로 만들었다. load_wav/load_music 로드·재생과 동시 재생 헤드룸은 사용자 확인이 필요하다.",
           "- 곱 배율 상승음은 850ms의 저음·상승음·화음으로 구성했다. 크고 시원한 인상의 충족 여부는 사용자 판단이다.",
           "- 수치 범위/끝점은 합성 PCM에서 산출했다. 무클릭 청감은 보장하지 않는다. 재생 중간 강제 중단 시 별도 페이드가 필요하다.",
           "- 불꽃 진입음은 t1/t2/t3용 3종이다. 게임의 이벤트 연결과 게인 조정은 아직 하지 않았다.",
           "- 기존 파일을 덮어쓰거나 삭제하지 않았다. 이번 작업의 더미/임시 산출물은 없다.", ""]
    with open(REVIEW + "sfx-review.md", "x", encoding="utf-8-sig", newline="\n") as out:
        out.write("\n".join(md))

    rows = []
    for e in entries:
        src = "../../run-test/assets/sfx/" + e["file"]
        repeat = '<label><input type="checkbox" onchange="this.closest(\'tr\').querySelector(\'audio\').loop=this.checked"> 반복</label>' if e["loop"] else ""
        rows.append(f'<tr><td><a href="{src}">{e["file"]}</a><br><small>{e["purpose"]}</small></td>'
                    f'<td>{e["duration_ms"]:g}ms</td><td><audio controls preload="none" src="{src}"></audio>{repeat}</td></tr>')
    html = '''<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>윷토체스 효과음 청취 시트</title>
<style>body{font:16px/1.6 system-ui,sans-serif;max-width:1100px;margin:36px auto;padding:0 20px;background:#f6eedc;color:#181e2e}h1{font-size:26px}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:12px;border-bottom:1px solid #b5baa9}small{color:#215950}a{color:#014346}audio{max-width:100%;vertical-align:middle}label{display:block}button{font:inherit;padding:6px 16px;background:#014346;color:#f6eedc;border:0;border-radius:4px}caption{text-align:left;margin:20px 0} @media(max-width:650px){td,th{padding:8px;font-size:13px}audio{width:180px}}</style>
<h1>윷토체스 효과음 청취 시트</h1>
<p>GM 음절 24개 · 웃음/경고 2개 · 게임 효과음 33개(불꽃 3단계 포함). 음색 평가는 사용자에게 맡깁니다.<br>
44.1kHz · 16bit PCM · 모노 · 파일별 피크 -3dBFS 이하. 프레임/화면 배율은 해당 없습니다.</p>
<p>재생 버튼을 직접 누르세요. 동시에 한 파일만 재생합니다. 각 플레이어의 초기 볼륨은 manifest의 권장 상대 게인입니다.
브라우저 볼륨과 게임 음량의 체감은 다를 수 있습니다. GM A/B/C는 각각 8개 변형입니다.</p>
<button onclick="document.querySelectorAll('audio').forEach(a=>{a.pause();a.currentTime=0})">모두 정지</button>
<table><caption>파일별 재생 및 길이. 릴 회전은 반복 체크박스 제공.</caption><thead><tr><th>파일 / 용도</th><th>길이</th><th>청취</th></tr></thead><tbody>'''
    html += "\n".join(rows) + "</tbody></table>"
    html += '<p>게임 실행/재생 테스트 미실시. <a href="sfx-review.md">전체 목록·재현 방법·불확실점</a> · <a href="../../run-test/assets/sfx/manifest.json">manifest</a></p>'
    gains = json_value({e["file"]: e["suggested_gain"] for e in entries})
    html += "<script>const gains=" + gains + ";document.querySelectorAll('audio').forEach(a=>{a.volume=gains[a.getAttribute('src').split('/').pop()];a.addEventListener('play',()=>document.querySelectorAll('audio').forEach(b=>{if(a!==b)b.pause()}))})</script></html>\n"
    with open(REVIEW + "sfx-review.html", "x", encoding="utf-8-sig", newline="\n") as out:
        out.write(html)
    print(f"Created {len(entries)} WAV files, {total_ms / 1000:.3f}s total.")
    print(f"PCM: {RATE} Hz / 16 bit / mono. Peak: {entries[0]['peak_dbfs']} dBFS.")
    print("Manifest: " + SFX + "manifest.json")
    print("Review: " + REVIEW + "sfx-review.html")


if __name__ == "__main__":
    main()
