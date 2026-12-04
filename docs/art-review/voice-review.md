# 윷토체스 게임마스터 음성 시안

[청취 시트](voice-review.html)를 브라우저에서 연다. A·B·C는 녹음을 섞은 시안을 채택했고, 웃음·경고는 기존 합성음(`run-test/assets/sfx/gm-laugh.wav`, `gm-warning.wav`)을 채택했다. 이번 검토는 M 행에서 A 시안과 M 시안을 차례로 재생해 비교한다. 각 행의 두 버전은 “잠깐. 이번 판은 내가 판을 흔들지!”에 같은 음절 순서와 글자 간격을 적용했다. 글자가 나타나는 박자에 짧은 소리를 재생한다.

| 음색 | 시안 음절 길이 | 글자 간격 | 파일에 적용한 피치 | 같은 문장 청취 |
|---|---:|---:|---:|---|
| A · 밝고 가벼운 탈 | 49–63 ms | 64 ms | +3~+5 반음 | [기존 합성음](voice-review-audio/synthetic-a.wav) · [녹음을 섞은 시안](voice-review-audio/recorded-a.wav) |
| B · 중간 높이의 나무 탈 | 55–69 ms | 70 ms | 0~+2 반음 | [기존 합성음](voice-review-audio/synthetic-b.wav) · [녹음을 섞은 시안](voice-review-audio/recorded-b.wav) |
| C · 낮고 울림이 남는 탈 | 61–75 ms | 76 ms | −3.5~−1.5 반음 | [기존 합성음](voice-review-audio/synthetic-c.wav) · [녹음을 섞은 시안](voice-review-audio/recorded-c.wav) |
| M · 밝은 A + 남성 표준 음절 | 49–63 ms | 64 ms | A의 +3~+5 반음 유지 · 남성 층 +0.5~+2.5 반음 | [A 시안](voice-review-audio/recorded-a.wav) · [M 시안](voice-review-audio/recorded-m.wav) |

음색별로 `gm-babble-{a,b,c,m}-{1..8}.wav` 8개씩을 쓴다. A·B·C는 기존 합성음 대신 녹음을 섞은 시안을 채택했고, 기본 음색 후보는 M이다. 예고·칸 조정·말 배치·뒤로 밀기·족보 금지·패 봉인·운 감소에는 같은 음절 규칙을 적용한다. HTML의 **음절별 비교**에서 A·B·C·M 음절 32개를 들어볼 수 있다.

### A와 M 음절 비교

| 음절 | A 시안 | M 시안 |
|---:|---|---|
| 1 | [A 1](../../run-test/assets/voice/gm-babble-a-1.wav) | [M 1](../../run-test/assets/voice/gm-babble-m-1.wav) |
| 2 | [A 2](../../run-test/assets/voice/gm-babble-a-2.wav) | [M 2](../../run-test/assets/voice/gm-babble-m-2.wav) |
| 3 | [A 3](../../run-test/assets/voice/gm-babble-a-3.wav) | [M 3](../../run-test/assets/voice/gm-babble-m-3.wav) |
| 4 | [A 4](../../run-test/assets/voice/gm-babble-a-4.wav) | [M 4](../../run-test/assets/voice/gm-babble-m-4.wav) |
| 5 | [A 5](../../run-test/assets/voice/gm-babble-a-5.wav) | [M 5](../../run-test/assets/voice/gm-babble-m-5.wav) |
| 6 | [A 6](../../run-test/assets/voice/gm-babble-a-6.wav) | [M 6](../../run-test/assets/voice/gm-babble-m-6.wav) |
| 7 | [A 7](../../run-test/assets/voice/gm-babble-a-7.wav) | [M 7](../../run-test/assets/voice/gm-babble-m-7.wav) |
| 8 | [A 8](../../run-test/assets/voice/gm-babble-a-8.wav) | [M 8](../../run-test/assets/voice/gm-babble-m-8.wav) |

| 효과 | 채택 (기존 합성음) | 미채택 보관 (녹음 시안) |
|---|---|---|
| 웃음 | [440 ms](../../run-test/assets/sfx/gm-laugh.wav) | [1번 · 460 ms](../../run-test/assets/voice/gm-laugh-1.wav) · [2번 · 560 ms](../../run-test/assets/voice/gm-laugh-2.wav) |
| 경고 | [320 ms](../../run-test/assets/sfx/gm-warning.wav) | [1번 · 295 ms](../../run-test/assets/voice/gm-warning-1.wav) · [2번 · 260 ms](../../run-test/assets/voice/gm-warning-2.wav) |

## 재생 규격

- `run-test/assets/voice/`의 WAV 36개(음절 32개 + 미채택 녹음 웃음·경고 4개)는 44.1 kHz, 16비트 PCM, 모노다. 파일별 용도, 길이, 원본 구간, 피치, 게인, 채택 여부와 M의 혼합 계수를 기록했다. Python에서 manifest를 읽을 때 `encoding="utf-8-sig"`를 사용한다. [manifest.json](../../run-test/assets/voice/manifest.json)
- 오버레이마다 음색 하나를 고른다. 글자·숫자에 한 음절씩 `1 → 4 → 2 → 6 → 3 → 7 → 5 → 8` 순서로 재생한다. 한글은 NFC로 정규화한다. 공백과 기호는 소리 없이 지나간다. 쉼표는 100 ms, 마침표·느낌표·물음표·줄임표는 180 ms를 쓴다.
- 피치 변화는 WAV에 적용했다. 재생할 때 추가 피치 변화는 0반음이며, 시작 게인은 음절 0.35, 기존 합성 웃음 0.35, 기존 합성 경고 0.40을 제안한다. 게인은 0–1 선형 범위다. 빨리 넘겨 여러 글자가 한 번에 나타나도 해당 프레임에서는 마지막 발성 글자만 소리 낸다.
- 웃음과 경고는 해당 연출에서 첫 글자 전에 기존 합성음(`run-test/assets/sfx/gm-laugh.wav`, `gm-warning.wav`)을 1회 재생한다. 녹음 시안 `gm-laugh-1/2.wav`, `gm-warning-1/2.wav`는 삭제하지 않고 미채택으로 보관하며 번갈아 재생하지 않는다. 웃음과 경고가 동시에 지정되면 경고를 우선한다.

## 원본과 재현

MirceaKitsune의 eSpeak 합성 음절을 주 원본으로 두고, Tim Rockk의 오크 발성 녹음을 섞었다. 미채택 녹음 웃음·경고 시안도 같은 연기자의 녹음을 잘라 만들었으며, 실제 게임의 웃음·경고는 기존 합성음을 쓴다. 두 원본은 CC0 1.0이다. [원본 파일과 라이선스](sources/voice/SOURCES.md)

M은 A 시안과 `male_standard_1.ogg`~`male_standard_4.ogg`의 짧은 구간을 섞는다. 각 층의 RMS를 맞춘 뒤 A 60%, 남성 표준 음절 40%의 계수를 적용한다. A 길이와 피치는 그대로 쓴다. 남성 층은 +0.5~+2.5 반음 이동하고, 60 Hz 저역 차단과 3.6 kHz 저역 통과 필터를 거친다. 양 끝에 5 ms와 13 ms 페이드를 사용한다. 혼합 후 RMS 목표는 0.105, 피크 상한은 −6 dBFS다.

전체 재현에는 Python 3.13, `soundfile==0.13.1`, `numpy==2.2.6`을 사용한다. M 원본의 OGG 디코딩에는 Windows에서 `PySDL2==0.9.17`과 `pysdl2-dll==2.32.10`을 사용한다. 별도 빈 폴더의 `run-test/assets/sfx/`에 이 프로젝트의 기존 합성 음절 WAV 24개를 복사한 뒤, 프로젝트 루트에서 실행한다. 스크립트는 프로젝트의 `docs/art-review/sources/voice/`에서 원본을 읽는다.

```powershell
python -m pip install soundfile==0.13.1 numpy==2.2.6 PySDL2==0.9.17 pysdl2-dll==2.32.10
python docs/art-review/make_voice.py --output-root "D:/yutochess-voice-review-rebuild"
```

스크립트는 지정 폴더에 게임용 WAV, manifest, 비교용 문장 WAV, SOURCES.md를 생성한다. 대상 경로에 해당 산출물이 있으면 중단한다. [가공 스크립트](make_voice.py)

기존 A 시안과 manifest가 있는 폴더에 M만 추가하려면 다음 명령을 쓴다. 이 모드는 같은 WAV가 이미 있으면 건너뛰고, 내용이 다른 WAV가 있으면 중단한다.

```powershell
python docs/art-review/make_voice.py --mixed-only
```

## 검토 메모

- 확정 사항: A·B·C는 녹음을 섞은 시안 채택, 웃음·경고는 기존 합성음(`gm-laugh.wav`, `gm-warning.wav`) 채택(녹음 1·2번은 미채택 보관)
- M을 기본 음색으로 채택할지 / A·B·C 중 다른 음색을 기본으로 둘지
- M의 남성 음절 비중 40% 유지 / 줄이기 / 높이기
- 글자 리듬 유지 / 더 빠르게 / 더 느리게
- 탈 울림 유지 / 줄이기 / 늘리기

음색 판정과 브라우저·pico2d 청취 확인은 사용자가 진행한다.
