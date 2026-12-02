# Codex 인계 작업 보고 — 2026-12-01

이 채팅에서 CLI 후속 작업을 인계받았다. 화면·리소스·점수 연출·세부 수정·HTML 동기화 코드를 작성했다. **빌드, 컴파일 검사, 단위 테스트, 시뮬레이션, 게임 실행, 화면 캡처와 브라우저 검사는 실행하지 않았다.** 인수 기준 통과 판정은 사용자 실행 뒤에 한다.

## 예약 명령 인계

- 1번은 예약 시스템의 항목이 아니라 Claude가 시작한 Bash 백그라운드 명령이었다. scratchpad의 네 프롬프트와 출력 로그를 읽었다. morph·digits·misc는 최종 응답이 있었고, ui2는 확인 도중 완료됐다. 기존 산출물을 보존했다.
- 2번 후속 실행 대기 Bash PID 21500·9984와 해당 대기 자식만 중지했다. 작업용 Codex 서버 PID 23688이나 Claude 본체는 종료하지 않았다. 기존 명령을 다시 실행하거나 출력 로그를 덮어쓰지 않았다.
- 앞선 채팅 상태 조회는 CLI 프로세스를 포함하지 못했다. 이후 프로세스 목록과 실제 로그로 확인 범위를 보완했다.
- 참고한 파일: `docs/handoff-codex.md`, `docs/layout-v2.md`, `docs/art-spec-v2.md`, `docs/rules-v2.md`, 프로젝트 AGENTS와 ux-review.

## 이번 변경

| 범위 | 파일 | 반영 내용 |
|---|---|---|
| 화면 틀 | `run-test/layout.py`, `run-test/ui_v2.py`, `run-test/app.py` | 왼쪽 6×6 윷판·아래 손패·오른쪽 HUD, 사이드바와 세 카드, 중앙 정산·종료 패널 |
| 리소스 | `ui_v2.py` | pixel-v2 배경·칸·길·특수칸·말·적·패·트레이·버튼·아이콘·효과 연결. 원본은 nearest 3배, 9분할 모서리도 3배 |
| 점수 | `layout.py`, `ui_v2.py`, `app.py` | 상자→점화→8프레임 연소→진정→상자. 0.4초 카운트업과 2px 반동, 고정 숫자 영역, 픽셀 글리프와 길이 축약 |
| 세부 수정 | `ui_v2.py` | 실제 정찰병 위치 안내, DRAW 점수 미리보기 초기화, 무한 모드 패배 요약·타이틀 이동 |
| 사용자 점검 코드 | `ui_review_scenes.py`, `capture_screens.py`, `tests/test_layout_overlap.py`, `tests/test_ux_heuristics.py` | 19개 고정 장면, 실 폰트 영역·버튼·필수 정보·빈 직사각형 점검. 작성만 했음 |
| HTML | `boxing-core.js`, `boxing-game.js`, 공용·로컬 JSON, `index.html`, `export_maps_v2.py` | TOML 6×6 맵 복사, 4개 투척·고정·다시 던지기, 확률 보정, 두 요소 점수, 잡힘, 정찰병 1칸 이동, 마스터 예고, 데모 종료·무한 모드 분기 |
| 불꽃 재수정 | `make_flame_v5.py`, `scoremorph-v5-*.png`, `manifest-flame.json`, 아트 시트 | 재첨부 레퍼런스로 imagegen 원화를 생성하고 비대칭 말림을 반영. v4 파일은 보존하고 v5를 우선 사용 |

새 파일과 수정한 텍스트는 UTF-8 BOM으로 저장한다. 새 의존성은 설치하지 않았다.

## 보존 및 문서와 다른 처리

- 기존 Game 규칙과 Python 입력 처리는 유지했다. 도움말·상세 보기·덱 편집·개발자 화면과 지도 확대는 기존 화면 경로로 들어간다. 이 화면들은 이번 v2 자동 점검 범위에 포함하지 않는다.
- 실제 손패 규칙은 8장이다. 문서의 화면당 최대 7장을 지키면서 마지막 패도 고를 수 있도록 겹치는 페이지를 제공한다. 8장을 7장으로 줄이지 않았다.
- 관문·완주 꼬리는 논리 경로를 유지하고 격자 안의 별도 표시 위치를 사용한다. 일반 19번 칸과 완주 표시가 겹치지 않게 했다.
- 44px 숫자 영역에는 `12,345` 6칸이 들어가지 않는다. 쉼표를 뺀 5자리 또는 `1.2만`을 사용하며 글리프를 축소하지 않는다.
- 인계 문서의 테스트 실행 지시보다 현재 사용자 지침의 빌드·테스트 금지를 우선했다. 테스트 통과나 30판 무오류를 이번 작업 결과로 주장하지 않는다.
- HTML은 같은 규칙을 적용하는 코드를 작성했으나 Python과 RNG·경로·전투·정산의 실제 동등성은 미확인이다. HTML 점수 상자는 정적 v5 상자를 사용하며 전체 변형 애니메이션은 Pico2D에 연결했다.

## 화면별 인수 상태

아래는 작성한 캡처 장면이다. 모든 장면의 실제 캡처·조작 평가는 **미실행**이다. 고정 장면은 점수를 강제로 정산하므로 실제 3라운드 완주 검사를 대신하지 않는다.

| 장면 | 사용자 확인 항목 |
|---|---|
| 01-title | 이름과 시작 버튼의 우선순위 |
| 02-deck | 덱 세 장·구성 보기·페이지 전환 |
| 03-round-select | 목표·보상·해금·주 행동 |
| 04-risk | 목표와 보상 배율 비교 |
| 05-deck-reveal | 출전 덱 확인과 첫 드로우 |
| 06-play-draw | 두 점수 상자에 직전 턴 값이 남지 않음 |
| 07-play-reveal | 공개 대기와 공개 동작 |
| 08-play-select | 전체 손패와 선택 강조 |
| 08b-play-select-last-card | 여덟 번째 패의 표시와 선택 |
| 09-play-selected | 4개 선택 후 투척 활성화 |
| 10-play-rethrow | 고정 표시·다시 던지기·확정 |
| 11-play-move | 도착 칸 선택과 입력 일치 |
| 12-score-burn | 불꽃과 숫자의 가독성·변형 연결 |
| 13-reward | 받을 금액·잔액·다음 행동 |
| 14-shop | 가격·구매 후 잔액·적용 시점 |
| 15-demo-end | 세 라운드 요약·계속하기·타이틀 |
| 16-infinite-round | 회차와 목표 증가 |
| 17-infinite-play | 무한 모드 HUD와 첫 턴 |
| 18-infinite-lose | 패배 요약과 타이틀 복귀 |

Game Studios는 프로젝트에 선별 포팅한 ux-review 스킬과 studio-ux-reviewer 역할 파일 범위다. 독립 역할은 호출하지 않았고 실 화면도 보지 않았으므로 UX 전체 판정은 **NOT ASSESSED**다. 아트 PNG 시트 확인과 게임 화면 검증은 구분한다.

## 사용자 실행 절차

프로젝트 루트의 PowerShell에서 실행한다. 기존 pico2d 의존성이 있는 Python을 사용한다.

```powershell
python -B run-test/main.py --seed 20261109
```

1막 1-1→정산→상점→1-2→정산→상점→1-3→데모 종료를 직접 진행한다. 무한 모드 진입 후 패배와 타이틀 복귀도 확인한다. 불꽃은 동작 줄이기를 끈 상태에서 점화·연소 7→0·진정·숫자 카운트업을 확인한다.

```powershell
Push-Location run-test
python -B -m unittest discover -s tests -t .
Pop-Location
python -B run-test/edge_sim.py 30
python -B run-test/capture_screens.py "$env:TEMP\yutochess-v2-review" --v2
```

단독 HTML `docs/detailed-design/index.html`에서도 투척·고정·재투척·잡힘·정산·무한 모드를 확인한다. 테스트 실패·실제 겹침·프레임 튐이 나오면 그 결과를 기준으로 수정한다.

## Git·전달 상태

- 이번 변경은 로컬 작업 트리에 있다. 인계 문서 규칙에 따라 Git 쓰기·커밋·push를 하지 않았다. 단계별 한글 커밋 문안은 `handoff-codex-commits.md`에 기록했다.
- 작업 전부터 있던 아트 변경과 미추적 파일을 보존했다. 다른 작업자의 결과를 이번 커밋으로 묶지 않았다.
- 원격 GitHub 업로드·Public 설정·원격 커밋 수·e-Class 제출은 확인하지 않았다.
- 새 원화·시트·manifest는 재생성 근거이므로 보존한다. 이번 작업에서 삭제할 더미 파일은 지정하지 않았다.
