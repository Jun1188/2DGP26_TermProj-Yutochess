# 윷토체스 · Yutochess

윷놀이에 덱 빌딩과 PvE 전투를 더한 2D 게임입니다. 윷을 골라 던지고, 나온 족보로 점수를 쌓고, 말을 완주시켜 라운드 목표를 달성합니다. 2D 게임 프로그래밍 2026 텀 프로젝트입니다.

## 실행하기

Windows에서 Python 3.13을 설치하고, 저장소를 통째로 내려받은 뒤 **저장소 루트**에서 실행하세요. `run-test/`만 복사하면 공용 규칙 데이터와 일부 스프라이트를 찾을 수 없습니다.

```powershell
py -3.13 -m pip install -r run-test/requirements.txt
py -3.13 run-test/main.py
```

특정 장면을 따로 보려면 `py -3.13 run-test/tester.py --list-scenes`로 장면 ID를 확인한 뒤 `py -3.13 run-test/tester.py --scene <장면-ID>`로 실행하세요. 테스터는 본게임과 별개의 장면 확인·편집 도구입니다.

## 플레이 방법 · Python 버전

1. **시작 덱 → 열린 라운드(처음에는 1-1) → 리스크** 순으로 고릅니다. 강조된 덱을 클릭하면 출전하면서 첫 손패를 뽑습니다. 이후에도 덱을 클릭해 손패를 뽑습니다.
2. **손패에서 윷을 집고 [선택]**으로 슬롯에 넣습니다. 레버는 채운 슬롯만 던집니다. 1~3칸만 먼저 던졌다면 결과는 그대로 두고 빈 슬롯을 채워 다시 레버를 당기세요. 빈 슬롯 네 칸을 한 번에 채웠다면 안전한 일괄 투척(레버)과 코인·꽝이 나올 수 있는 **[하나씩]** 중 고를 수 있습니다.
3. **네 칸을 모두 던지면 [확정]**할 수 있습니다. 결과를 바꾸려면 바꿀 윷만 잠금을 풀고 다시 던지세요. 다시 던지기는 턴당 최대 2회, 회당 점수 5점을 사용합니다. 점수가 부족하면 사용할 수 없습니다.
4. **갈림길에서는 도착점이나 경로를 선택**합니다. 적을 만나면 전투에서 윷을 던져 공격하거나 방어합니다. 점수는 **A(윷 족보) × B(숫자 족보) × 보너스**로 계산하며, 말에 쌓인 점수는 완주할 때 라운드 점수로 들어갑니다. 라운드 뒤에는 보상을 정산하고 상점 또는 다음 라운드로 이동합니다.

## 브라우저 검토판

[HTML 박싱](docs/detailed-design/index.html#boxing)은 파일을 내려받아 브라우저에서 여는 별도 프로토타입입니다. 보드와 흐름을 빠르게 살펴볼 때 사용하세요. 최신 투척·전투 조작의 기준은 위 **Python 버전**이며, HTML의 화면과 동작은 다를 수 있습니다.

## 저장소 구조

| 위치 | 역할 |
| --- | --- |
| [`run-test/`](run-test/) | Pico2D 본게임. `main.py` 진입점, `engine.py` 규칙·전투, `app.py`·`ui_v2.py` 조작·화면 |
| [`run-test/tester.py`](run-test/tester.py), [`run-test/tests/`](run-test/tests/) | 장면 테스트·편집 도구와 규칙 테스트. 진단은 [DIAGNOSTICS.md](run-test/DIAGNOSTICS.md) 참고 |
| [`docs/detailed-design/`](docs/detailed-design/) | HTML 박싱, [공용 규칙 데이터](docs/detailed-design/game-data.json), [픽셀 아트 에셋](docs/detailed-design/assets/pixel-v2/) |
| [`docs/`](docs/), [`PRD.md`](PRD.md) | [규칙 v5](docs/rules-v5.md), [12월 7일 구현 인계](docs/handoff-codex-2026-12-07.md), 기획과 개발 기록 |
| [`3차 발표 제출물/`](3%EC%B0%A8%20%EB%B0%9C%ED%91%9C%20%EC%A0%9C%EC%B6%9C%EB%AC%BC/) | 3차 발표 제출 자료 |

[이전 README 및 버전별 개발 기록](https://github.com/Jun1188/2DGP26_TermProj-Yutochess/blob/39c1e105f18cc916e0e9ac8f8835bce537707874/README.md)
