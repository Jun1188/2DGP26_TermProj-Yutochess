# 윷토체스 오디오 v6 검토

메인 BGM 71.111초, 타이틀 BGM 17.778초, 효과음 WAV 10개를 제작했습니다. 점수 연산음은 작은 득점부터 큰 득점까지 동전 2타·6타·13타로 늘렸습니다. 규칙 v5의 코인 3개 경고, 보너스 몰수, 코인 4개 잭팟에는 각각 별도 소리를 배정했습니다. [규칙 v5](../rules-v5.md) · [파형 리뷰 시트](audio-v6-sheet.png)

## BGM

| 파일 | 길이 | 권장 게인 | 용도 |
|---|---:|---:|---|
| [bgm-main-loop.wav](../../run-test/assets/bgm/bgm-main-loop.wav) | 71.111초 | 0.38 | 게임 시작부터 재생, 32마디 |
| [bgm-title-loop.wav](../../run-test/assets/bgm/bgm-title-loop.wav) | 17.778초 | 0.34 | 타이틀용 변형, 8마디 |

108 BPM에 D 단조 오음계 중심으로 작곡했습니다. 현을 뜯는 가야금풍 선율, 장구풍 저음과 마른 채 소리, 해금풍 활현 응답을 합성했습니다. 짧은 나무 타격을 엇박에 두어 릴의 리듬을 살렸습니다. 타이틀 버전은 같은 선율과 간단한 타격 패턴을 사용합니다.

두 트랙 모두 전체 파일 구간을 반복합니다. 마지막 마디에서 경계를 넘는 현과 짧은 반향은 첫 마디에 이어 붙여 PCM으로 합성했습니다. 44.1kHz 스테레오 16비트 WAV이고 최대 피크는 약 -6dBFS입니다. 현지에서 OGG 인코더를 찾지 못해 WAV로 납품했습니다. [BGM 명세](../../run-test/assets/bgm/manifest.json)

## 효과음

| 파일 | 길이 | 권장 게인 | 재생 시점과 소리 |
|---|---:|---:|---|
| [button-select.wav](../../run-test/assets/sfx/button-select.wav) | 104ms | 0.52 | 버튼 누름, 나무 딸깍과 맑은 짧은 음 |
| [button-hover.wav](../../run-test/assets/sfx/button-hover.wav) | 38ms | 0.25 | 커서가 버튼에 들어갈 때, 약한 톡 |
| [coin-gain-s.wav](../../run-test/assets/sfx/coin-gain-s.wav) | 245ms | 0.47 | 작은 득점, 짧은 동전 2타 |
| [coin-gain-m.wav](../../run-test/assets/sfx/coin-gain-m.wav) | 435ms | 0.55 | 중간 득점, 높낮이가 섞인 동전 6타 |
| [coin-gain-l.wav](../../run-test/assets/sfx/coin-gain-l.wav) | 715ms | 0.64 | 큰 득점, 빠르게 쏟아지는 동전 13타 |
| [coin-reel-stop.wav](../../run-test/assets/sfx/coin-reel-stop.wav) | 364ms | 0.58 | 릴이 코인 면에서 정지, 멈춤 소리와 두 번 울리는 금속음 |
| [coin-danger.wav](../../run-test/assets/sfx/coin-danger.wav) | 600ms | 0.51 | 코인 3개 상태 진입, 낮은 타격과 긴장음을 두 차례 |
| [jackpot.wav](../../run-test/assets/sfx/jackpot.wav) | 2,450ms | 0.69 | 코인 4개 잭팟, 올라가는 현과 동전음에 북을 섞은 짧은 축제음 |
| [gm-bust.wav](../../run-test/assets/sfx/gm-bust.wav) | 506ms | 0.56 | 게임마스터가 보너스를 몰수할 때, 음이 꺾여 내려가고 마지막에 툭 |
| [box-bump.wav](../../run-test/assets/sfx/box-bump.wav) | 122ms | 0.39 | 점수 상자가 튀어 오를 때, 낮고 짧은 퉁 |

효과음은 44.1kHz 모노 16비트 PCM입니다. 최대 피크는 -3dBFS입니다. 동전 3단계의 원본 피크는 약 -8, -5, -3dBFS입니다. 권장 게인은 0~1 범위의 상대 진폭입니다. 새 명세에는 기존 59개 항목과 이번 효과음 10개를 넣었습니다. 오디오의 `frames`는 PCM 샘플 프레임 수입니다. 픽셀 크기, 9-slice, FPS, 글자 영역 필드는 `null`입니다. [효과음 명세 v6](../../run-test/assets/sfx/manifest-v6.json)

## 제작 및 재현

- 오디오는 외부 음원 없이 시드 `20261206`으로 합성했습니다. 각 파일의 길이, 게인, 파일 및 합성 PCM의 SHA-256을 manifest에 넣었습니다.
- 내장 ImageGen으로 덱 뒷면을 참조한 장구와 매듭 삽화를 만들었습니다. 스크립트로 32px 이내로 줄이고 팔레트와 알파를 정리했습니다. 원화 파일, 생성 프롬프트와 SHA-256은 BGM manifest에 기록했습니다. [삽화 원화](sources/audio-v6-generated.png) · [BGM 명세](../../run-test/assets/bgm/manifest.json)
- NumPy, Pillow와 맑은 고딕이 있는 환경에서 저장소 루트를 열고 `python -B docs/art-review/make_audio_v6.py --out-root ./audio-v6-render`를 실행하면 빈 출력 경로에 재현할 수 있습니다. OGG가 필요한 경우 libvorbis를 포함한 FFmpeg를 `--ffmpeg`로 지정합니다. [생성기](make_audio_v6.py)

## 사용자 검토

1. 메인 BGM을 두 번 이상 반복해 마디 이음새에서 딱 소리나 쉼이 느껴지는지, 악기 톤과 반복 리듬이 편한지 확인합니다.
2. 버튼 선택음과 호버음을 번갈아 듣습니다. BGM을 켠 상태에서 코인 S → M → L의 밀도와 음량 차이를 확인합니다. 상자음과 코인음을 동시에 들었을 때 각각 구분되는지 확인합니다.
3. 릴 정지 → 코인 3개 경고 → 보너스 몰수 순서와 코인 4개 잭팟을 비교합니다. 경고와 몰수의 구분, 잭팟의 길이와 강도를 확인합니다.

이번 작업에서는 리소스 생성과 정적 산출물 확인을 했습니다. Pico2D 재생, 청취, 빌드, 게임 실행과 테스트는 사용자 검토 항목입니다.
