﻿
# Meshy 2D UI · 지도 · FX · 3단계 전면 화염 자산 규격 (2026-11-30)

본 문서는 Meshy 공식 로컬 MCP(`meshy_text_to_image`, `ai_model="nano-banana"`, `meshy_download_model`)로 직접 생성·다운로드하고 육안 검수를 마친 17종 원본 PNG의 정확한 출처, 후처리(크롭·슬라이스·알파 추출·리사이즈) 규격, 텍스트 안전 영역, 그리고 `run-test/app.py`의 적용 지점을 기록한다.

- **원본 보존 원칙**: 기존 `docs/detailed-design/assets/*.png` 원본 파일은 일절 덮어쓰지 않는다.
- **v2 파일 연결 원칙**: 후처리 산출물은 `run-test/assets/*-v2.png` (또는 `docs/detailed-design/assets/*-v2.png`)에 저장한다. `run-test/app.py`의 `_UI_V2_PREFERRED`·`_board_tile_asset`·`_draw_flame_box`가 해당 파일 존재 시 자동 우선 로드하고, 부재 시 기존 자산으로 안전 폴백한다.
- **텍스트 무첨가 검증**: 아래 채택본 17종 모두 육안 검수 완료(텍스트·숫자·워터마크 0건).

---

## 1. 채택 완료 Meshy 원본 목록 및 후처리 규격 (총 17건 채택, 2건 폐기)

> 폐기 2건(육안 검수 불합격):
> - `01a22c32-e3dd-7719-be07-eb8c5d6e3ae9` (`meshy_output/20261130_202422_top-down-flat-2d-game-ui-backg_01a22c32/model.png`): 회색 배경 위 사각 소품 형태로 출력되어 폐기 → `01a22c40-f494`로 재생성 채택.
> - `01a22c33-587d-7569-901f-268a3aa9870a` (`meshy_output/20261130_202452_top-down-flat-2d-game-board-ta_01a22c33/model.png`): 원형 테이블로 출력되어 폐기 → `01a22c40-f9c3`으로 재생성 채택.

### A. 배경 · UI 프레임 · 카드 · 버튼 · HUD · 기본 점수 상자

| # | Meshy Task ID | 로컬 원본 경로 (`meshy_output/...`) | 출력 대상 파일명 (`run-test/assets/`) | 목표 해상도 · 종횡비 | 투명도 · 크롭/슬라이스 규격 | 텍스트 안전 영역 | `app.py` 적용 지점 |
|---|---|---|---|---|---|---|---|
| 1 | `01a22c40-f494-73bf-a441-614546c1b47a` | `meshy_output/20261130_203944_full-bleed-edge-to-edge-seamle_01a22c40/model.png` | `ui-bg-main-v2.png` | `1280×900` (16:11.25, 센터 크롭 후 리사이즈) | 불투명 RGB/RGBA, 풀블리드(여백 없음) | 전역 저대비 배경 | `render()` `bg_asset` (`ui-bg-main.png`) |
| 2 | `01a22c33-368b-779d-8ce1-91df9da62986` | `meshy_output/20261130_202443_flat-2d-game-ui-menu-backgroun_01a22c33/model.png` | `ui-bg-menu-v2.png` | `1280×900` (센터 크롭 후 리사이즈) | 불투명 RGB/RGBA, 풀블리드 | 중앙 어두운 무대(12%~88%) | `render()` `title/deck/round/trait/shop` |
| 3 | `01a22c33-3cce-7487-9807-694363f17244` | `meshy_output/20261130_202445_clean-2d-game-ui-9-slice-recta_01a22c33/model.png` | `ui-panel-frame-v2.png` | `960×540` (16:9) | 순흑 배경(`RGB<=12`) flood-fill 투명화 + 타이트 바운딩 크롭(여백 2px), 9-slice 코너 48px | 내측 10%~90% | `panel_box()` |
| 4 | `01a22c33-4301-7617-af1b-8b06267de4be` | `meshy_output/20261130_202447_clean-2d-vertical-game-card-fr_01a22c33/model.png` | `ui-card-surface-v2.png` | `360×450` (4:5) | 순흑 배경 flood-fill 투명화 + 타이트 바운딩 크롭, 코너 40px | 내측 12%~88% | `draw_splash`, `round_picker`, `compact_risk`, `compact_shop`, `compact_coin_tile` |
| 5 | `01a22c33-4a6b-703f-9197-83fb72dfd221` | `meshy_output/20261130_202448_clean-2d-vertical-playing-card_01a22c33/model.png` | `ui-yut-card-v2.png` | `160×152` (손패 카드 비율 128×122 매칭) | 순흑 배경 flood-fill 투명화 + 타이트 바운딩 크롭 | 내측 10%~90% 한지 영역 | `hand_cards()` |
| 6 | `01a22c33-522e-72c0-bff1-54db22343563` | `meshy_output/20261130_202450_2d-game-ui-sprite-sheet-of-thr_01a22c33/model.png` | `ui-btn-primary-v2.png` (상단)<br>`ui-btn-secondary-v2.png` (중단)<br>`ui-btn-disabled-v2.png` (하단) | 각 `320×56` (수평 스트레치, 좌우 엔드캡 28px) | 순흑 배경 flood-fill 투명화 후 수직 3분할(상/중/하 각 컴포넌트 타이트 크롭) | 좌우 28px, 상하 10px 안전 | `button()` |
| 7 | `01a22c33-b8a7-7013-b78c-17a838061f69` | `meshy_output/20261130_202517_2d-game-ui-sprite-sheet-on-pur_01a22c33/model.png` | `ui-hud-plaque-v2.png` (상단)<br>`ui-score-blue-v2.png` (좌하)<br>`ui-score-red-v2.png` (우하) | HUD `360×64`, 점수 상자 각 `160×92` | 순흑 배경 flood-fill 투명화 후 3개 연결 요소(상단 명판 / 좌하 파랑 / 우하 빨강) 타이트 크롭 | 중앙 76% 숫자 안전 | `metrics()`, `render_compact()`, `_draw_flame_box()` (tier 0) |
| 8 | `01a22c40-f9c3-703a-8b9b-66008d4f01c5` | `meshy_output/20261130_203945_full-bleed-edge-to-edge-rectan_01a22c40/model.png` | `ui-board-frame-v2.png` | `920×540` (1.70:1) | 밝은 회색 외곽 배경 제거 후 목판 프레임 외곽선 기준 정확 사각 크롭(`x≈15.2%..83.4%, y≈15.2%..84.8%`) → `920×540` | 내측 90% 펠트 면 | `draw_board()` (`ui-board-frame.png`) |

### B. 3단계 전면 화염 점수 상자 시트 (Req 4 — 4프레임 수평 스트립 변환)

모든 화염 원본은 순흑 배경 위 `2×2` 균등 4프레임(좌상→우상→좌하→우하)으로 생성됐다. 후처리 시:
1. 각 `2×2` 셀을 4등분(`W/2 × H/2`) 추출해 **수평 `4×1` 스트립**(`1024×256`, 셀당 `256×256` 또는 `640×160`, 셀당 `160×160`)으로 재배열한다.
2. 순흑 배경은 루미넌스/최대채널 기반 소프트 알파(또는 flood-fill + 발광 가장자리 페더링)로 투명화하되 **상자 내부 어두운 파랑/빨강 바탕(중앙 숫자 가독 영역)은 불투명 유지**한다.
3. 4프레임 모두 상자 외곽 기준 중심을 ±1px 이내로 정렬한다. `_draw_flame_box()`는 `fw = img.w // 4, fh = img.h`로 동적 슬라이싱하므로 `512×128`, `640×160`, `1024×256` 어느 해상도든 자동 정합한다.

| # | Meshy Task ID | 로컬 원본 경로 | 출력 대상 파일명 (`run-test/assets/`) | 목표 규격 (4×1 스트립) | 단계 · FPS (`uiSpec.flameTiers`) | `app.py` 적용 지점 |
|---|---|---|---|---|---|---|
| 9 | `01a22c33-cedd-7542-b171-f41929ab482c` | `meshy_output/20261130_202522_clean-2x2-grid-4-frame-2d-game_01a22c33/model.png` | `flame-full-blue-1-v2.png` | `640×160` (`160×160 × 4`) | Blue Tier 1 · 6.0 FPS | `_draw_flame_box('blue', 1, ...)` |
| 10 | `01a22c33-d5c4-762b-afb1-8c364ef6f970` | `meshy_output/20261130_202524_clean-2x2-grid-4-frame-2d-game_01a22c33/model.png` | `flame-full-blue-2-v2.png` | `640×160` (`160×160 × 4`) | Blue Tier 2 · 8.0 FPS | `_draw_flame_box('blue', 2, ...)` |
| 11 | `01a22c34-0ecf-7049-8bf1-9c4f2ee6260d` | `meshy_output/20261130_202539_clean-2x2-grid-4-frame-2d-game_01a22c34/model.png` | `flame-full-blue-3-v2.png` | `640×160` (`160×160 × 4`) | Blue Tier 3 · 10.5 FPS | `_draw_flame_box('blue', 3, ...)` |
| 12 | `01a22c34-152e-7125-9a8b-50d6ca4974a8` | `meshy_output/20261130_202540_clean-2x2-grid-4-frame-2d-game_01a22c34/model.png` | `flame-full-red-1-v2.png` | `640×160` (`160×160 × 4`) | Red Tier 1 · 6.0 FPS | `_draw_flame_box('red', 1, ...)` |
| 13 | `01a22c34-1bce-72df-9373-53c37cf4ab98` | `meshy_output/20261130_202542_clean-2x2-grid-4-frame-2d-game_01a22c34/model.png` | `flame-full-red-2-v2.png` | `640×160` (`160×160 × 4`) | Red Tier 2 · 8.0 FPS | `_draw_flame_box('red', 2, ...)` |
| 14 | `01a22c34-2390-7772-96fe-2077da31323b` | `meshy_output/20261130_202544_clean-2x2-grid-4-frame-2d-game_01a22c34/model.png` | `flame-full-red-3-v2.png` | `640×160` (`160×160 × 4`) | Red Tier 3 · 10.5 FPS | `_draw_flame_box('red', 3, ...)` |

### C. 지도 타일 10종 & 비가림 보드/전투/완주 FX 7종 (Req 6a)

| # | Meshy Task ID | 로컬 원본 경로 | 그리드 · 셀 매핑 → 출력 파일명 (`run-test/assets/`) | 목표 해상도 | 알파 추출 규격 | `app.py` 적용 지점 |
|---|---|---|---|---|---|---|
| 15 | `01a22c33-c0a6-72af-9dab-5a998d72136b` | `meshy_output/20261130_202519_clean-3x3-grid-game-sprite-atl_01a22c33/model.png` | `3×3` 균등 분할:<br>• (0,0) `tile-outer-v2.png` (외곽 청자돌)<br>• (1,0) `tile-corner-v2.png` (모서리 팔각)<br>• (2,0) `tile-shortcut-v2.png` (지름길 황동)<br>• (0,1) `tile-bridge-v2.png` (십자 다리 목판)<br>• (1,1) `tile-start-v2.png` (출발 0 연꽃)<br>• (2,1) `tile-center-v2.png` (중앙 C 팔각전)<br>• (0,2) `tile-gate-v2.png` (관문 G 성문)<br>• (1,2) `tile-finish-v2.png` (완주 END 정자)<br>• (2,2) `tile-loss-v2.png` (감점 -5 균열석) | 각 `96×96` (1:1, 투명 여백 4px) | 순흑 배경 flood-fill 투명화 + 셀별 타이트 센터 크롭 | `_board_tile_asset()` → `draw_board()` Layer 3 |
| 16 | `01a22c33-c70a-7156-9f43-8de615585bd1` | `meshy_output/20261130_202520_clean-3x2-grid-game-vfx-sprite_01a22c33/model.png` | `3×2` 균등 분할:<br>• (0,0) `fx-aura-ally-v2.png` (아군 활성)<br>• (1,0) `fx-aura-enemy-v2.png` (적 위협)<br>• (2,0) `fx-aura-special-v2.png` (특수칸 후광)<br>• (0,1) `fx-dest-ring-v2.png` (도착점 조준)<br>• (1,1) `fx-aura-stack-v2.png` (업기 이중링)<br>• (2,1) `fx-combat-clash-v2.png` (전투 충돌) | 각 `128×128` (1:1, 중앙 중공 유지) | 순흑→투명(`alpha = clamp((max(R,G,B)-8)*1.35, 0, 255)`) 가산형 글로우 보존, 중앙 중공 완전 투명 | `draw_board()` Layers 4/7/11, `draw_battle_arena()` |
| 17 | `01a22c35-0d8b-73dc-90fc-6bbcde050372` | `meshy_output/20261130_202644_clean-2x1-horizontal-2d-game-s_01a22c35/model.png` | `2×1` 수평 2분할:<br>• (좌) `tile-obstacle-v2.png` (봉인 장애물, `96×96`)<br>• (우) `fx-finish-settle-v2.png` (완주/정산 황금 인장, `128×128`) | 좌 `96×96`, 우 `128×128` | 좌: 순흑 flood-fill 투명화 / 우: 소프트 루미넌스 알파(중앙 중공 완전 투명) | `_board_tile_asset()`, `draw_board()` Layer 11, `draw_battle_arena()` |

---

## 2. 최종 인수 절 — 실제 적용 산출물 35종 (2026-11-30)

위 1절의 규격은 초기 목표치이며, 채택된 Meshy 원본 17건(밝고 균일한 목판 프레임과 검은 배경의 신규 재생성 원본 2건 포함)을 후처리해 `run-test/assets/`에 실제 배치·연결한 최종 35종 산출물 규격은 아래와 같다.

| 분류 | 파일명 (`run-test/assets/`) | 개수 | 실제 해상도 | 코드 연결 및 정렬 기준 (`run-test/app.py`) |
|---|---|---|---|---|
| 배경 | `ui-bg-main-v2.png`, `ui-bg-menu-v2.png` | 2 | `1280×900` | `_UI_V2_PREFERRED` → `render()` |
| 보드 프레임 | `ui-board-frame-v2.png` | 1 | `920×540` | `_UI_V2_PREFERRED` → `draw_board()` |
| 패널 | `ui-panel-frame-v2.png` | 1 | `640×400` | `_UI_V2_PREFERRED` → `panel_box()` |
| 카드 | `ui-card-surface-v2.png` (`320×450`), `ui-yut-card-v2.png` (`224×340`) | 2 | `320×450` / `224×340` | 어두운 카드 프레임은 밝은 텍스트, 밝은 한지 윷 카드(`ui-yut-card-v2.png`)는 어두운 잉크 텍스트만 사용 |
| 버튼 | `ui-btn-primary-v2.png`, `ui-btn-secondary-v2.png`, `ui-btn-disabled-v2.png` | 3 | `460×88` | `_UI_V2_PREFERRED` → `button()` |
| HUD 명판 | `ui-hud-plaque-v2.png` | 1 | `640×194` | `_UI_V2_PREFERRED` → `metrics()`, `render_compact()` |
| 점수 기본 상자 | `ui-score-blue-v2.png`, `ui-score-red-v2.png` | 2 | `228×124` | `_UI_V2_PREFERRED` → `_draw_flame_box()` (tier 0) |
| 3단계 전면 화염 | `flame-full-blue-{1,2,3}-v2.png`, `flame-full-red-{1,2,3}-v2.png` | 6 | `512×128` (`128×128 × 4` 좌→우) | 프레임별 본체 `104×54`(셀 중심 `x=64, y=85` 위 원점) 기준 `128/104`·`128/54` 비율 및 `(85-64)/54 × bh` 상향 오프셋 적용(v1 폴백 미적용), 텍스트 최상단 렌더 |
| 지도 타일 | `tile-normal-v2.png`, `tile-corner-v2.png`, `tile-shortcut-v2.png`, `tile-bridge-v2.png`, `tile-special-v2.png`, `tile-center-v2.png`, `tile-gate-v2.png`, `tile-finish-v2.png`, `tile-hazard-v2.png`, `tile-blocked-v2.png` | 10 | `128×128` | `_board_tile_asset()`에서 구 `obstacle/start/loss/outer` 참조를 `blocked/special/hazard/normal` 실제 파일로 정합, 기존 특수칸 스프라이트·색·라벨 유지 |
| 비가림 FX | `fx-aura-ally-v2.png`, `fx-aura-enemy-v2.png`, `fx-aura-special-v2.png`, `fx-dest-ring-v2.png`, `fx-aura-stack-v2.png`, `fx-combat-clash-v2.png`, `fx-finish-settle-v2.png` | 7 | `160×160` | `_UI_V2_PREFERRED` → `draw_board()` Layers 4/7/8/9/11, `draw_battle_arena()` |

- **검증 상태**: 35종 파일명과 `run-test/app.py` 로드 경로·정렬 수식의 정적 일치만 확인했으며, 실제 pico2d 창 실행·렌더·플레이 테스트는 미실행(사용자 수동 확인 항목)이다.
