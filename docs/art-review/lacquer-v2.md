# 윷토체스 흑칠 픽셀 아트 v2

사용자 승인 범위의 코드 드로잉이다. 외부 이미지·폰트·라이브러리를 사용하지 않는다. 기존 Pixels 클래스와 팔레트 상수를 그대로 사용한다.

재생성: `python run-test/make_lacquer_art.py`. 이번 실행은 PNG와 이 문서만 생성한다. 기존 main 함수는 보존하며 진입점은 v2_main이다.

## 참조와 적용

| Meshy 참조 | 적용한 형태·모티프 |
|---|---|
| pieces/image_0.png | 원형 말, 말머리 문장, 금·민트·청·적 4색 |
| enemies/image_0.png | 방망이·뿔 도깨비, 줄무늬 호랑이 수호자, 검은 갓 저승사자 |
| tiles/image_0.png | 황동 테두리 원반, 문·분기 등 픽토그램. 글자는 그리지 않음 |
| shop/image_0.png | 등롱·흑칠 카운터·3개 진열 구획 |
| cardframe/image_0.png | 어두운 칠 표면과 황동 모서리, 민트·청색 작은 상감 |
| scorebox/image_0.png | 청·적 점수 상자와 가장자리 불꽃. 숫자 공간은 평면으로 재구성 |

참조 이미지의 회색 배경·검은 결손·노이즈는 복사하지 않았다. 베이지·한지 배경은 사용하지 않는다. LIGHT 상수는 v2에서 사용하지 않는다. GOLD는 금속 장식과 금색 말·호랑이 강조에 사용한다.

## 격자·시트 계약

- 모든 v2 에셋은 논리 픽셀 1개를 2×2 불투명 픽셀로 저장한다. 안티앨리어싱·반투명·보간은 없다.
- 말 시트: 288×192. 행은 GOLD, MINT, SKY, RED. 열은 기본, 호버, 선택, 2개 겹침, 3개 겹침, 4개 겹침. 각 셀 48×48. 겹침 개수는 아래쪽 점으로도 구분한다.
- 적 대기 시트: 96×48, 왼쪽부터 대기 0·1. 초상화: 96×96. 기존 Play 시트는 384×240과 5행·8프레임을 유지한다. 행은 game-data.json의 clips.row를 따른다.
- 기존 말 연결: pawn=MINT, scout=SKY, trailScout=GOLD. RED 말은 통합 시트에 제공하며 연결 코드는 수정하지 않는다.
- 노드 32×32. 분기는 Y 모양, 추가 칸은 + 픽토그램, 완주는 트로피, 출발·관문은 서로 다른 문 형태다.
- 경로 시트: 192×48, 각 셀 48×48. 가로·세로·하향대각·상향대각 순. 외곽길 4px 청색 실선, 빠른길 6px 민트 실선과 밝은 중심, 우회길 2px 황동 점선.
- 점수 바탕 104×66, 불꽃 스트립 576×98 = 144×98 셀 4개. 기존 종횡비와 프레임 수를 유지하고 해상도만 2배로 맞췄다.
- 불꽃 상·하·좌·우 모두 프레임마다 패턴이 바뀐다. 강도 1~3은 불꽃 길이만 바꾼다. 셀 내부 x=36..107, y=30..67은 INK 단색이며 오버레이에서는 투명하다.
- 카드 중앙은 INK 단색 불투명 바탕이다. 투명 창이 필요한 렌더러는 별도 마스크가 필요하다.
- 종합 시트: 2048×8300. 모든 생성 에셋을 원본 PNG의 정확히 2배로 NIGHT 위에 합성했다. 영문 파일 라벨은 검토 시트에만 표시한다.

## 팔레트

색 수는 투명색을 제외한 실제 RGB 수다. 적은 보드 2프레임·초상화 각각 10색 이하로 그린다. 위상 변화는 기존 색만 사용한다.

| 상수 | RGB 또는 RGB 램프 |
|---|---|
| INK | `(18, 21, 33)` |
| NIGHT | `(25, 30, 43)` |
| PANEL | `(35, 43, 58)` |
| RIM | `(74, 89, 114)` |
| DUSK | `(53, 63, 84)` |
| GOLD | `((104, 67, 53), (186, 115, 67), (247, 196, 109), (255, 231, 163))` |
| MINT | `((34, 77, 79), (59, 134, 122), (135, 224, 179), (204, 244, 207))` |
| SKY | `((42, 66, 109), (75, 124, 182), (142, 198, 245), (218, 235, 253))` |
| RED | `((102, 51, 70), (177, 74, 91), (251, 154, 135), (255, 204, 160))` |
| STONE | `((46, 55, 72), (82, 98, 126), (170, 185, 202), (229, 228, 220))` |

## 기록한 파일

루트 경로는 `docs/detailed-design/assets/lacquer/`다. 아래 표는 이번 실행에서 기록한 전체 PNG 목록이다.

| 파일 | 크기 px | 색 수 | 역할 |
|---|---:|---:|---|
| `pieces-disc-v2.png` | 288×192 | 17 | 말 4색 / 열: 기본·호버·선택·2개·3개·4개 / 48×48 셀 |
| `fx-piece-hover.png` | 48×48 | 1 | 말 호버 외곽선 / 내부 투명 |
| `fx-piece-selected.png` | 48×48 | 2 | 말 선택 외곽선 / 내부 투명 |
| `enemy-goblin-idle.png` | 96×48 | 8 | 적 보드 대기 2프레임 / 각 48×48 |
| `enemy-goblin-portrait.png` | 96×96 | 8 | 적 흉상 초상화 / 96×96 |
| `enemy-tiger-idle.png` | 96×48 | 7 | 적 보드 대기 2프레임 / 각 48×48 |
| `enemy-tiger-portrait.png` | 96×96 | 8 | 적 흉상 초상화 / 96×96 |
| `enemy-reaper-idle.png` | 96×48 | 9 | 적 보드 대기 2프레임 / 각 48×48 |
| `enemy-reaper-portrait.png` | 96×96 | 10 | 적 흉상 초상화 / 96×96 |
| `sprites/pawnPlay.png` | 384×240 | 5 | 기존 pawn 동작 시트 / 행·프레임 메타데이터 유지 |
| `sprites/scoutPlay.png` | 384×240 | 5 | 기존 scout 동작 시트 / 행·프레임 메타데이터 유지 |
| `sprites/trailScoutPlay.png` | 384×240 | 5 | 기존 trailScout 동작 시트 / 행·프레임 메타데이터 유지 |
| `sprites/goblinPlay.png` | 384×240 | 8 | 기존 goblin 동작 시트 / 행·프레임 메타데이터 유지 |
| `sprites/tigerPlay.png` | 384×240 | 7 | 기존 tiger 동작 시트 / 행·프레임 메타데이터 유지 |
| `sprites/reaperPlay.png` | 384×240 | 9 | 기존 reaper 동작 시트 / 행·프레임 메타데이터 유지 |
| `tile-normal-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: normal |
| `tile-corner-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: special |
| `tile-blocked-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: blocked |
| `tile-bridge-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: bridge |
| `tile-shortcut-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: shortcut |
| `tile-special-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: special |
| `tile-event-v2.png` | 32×32 | 4 | 보드 노드 픽토그램: special |
| `tile-center-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: special |
| `tile-gate-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: gate |
| `tile-finish-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: finish |
| `tile-hazard-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: hazard |
| `tile-favored-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: favored |
| `tile-start-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: start |
| `tile-extra-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: extra |
| `tile-branch-v2.png` | 32×32 | 7 | 보드 노드 픽토그램: branch |
| `tile-candidate-ring-v2.png` | 96×48 | 3 | 도달 후보 투명 링 2프레임 / 각 48×48 |
| `fx-dest-ring.png` | 36×36 | 3 | 기존 도착 후보 링 / 투명 중심 |
| `route-outer-segments.png` | 192×48 | 1 | 외곽길 / 4px 청색 실선 / 열: 가로·세로·하향대각·상향대각 |
| `route-fast-segments.png` | 192×48 | 2 | 빠른길 / 6px 민트 실선+밝은 중심 / 열: 가로·세로·하향대각·상향대각 |
| `route-detour-segments.png` | 192×48 | 1 | 우회길 / 2px 황동 점선 / 열: 가로·세로·하향대각·상향대각 |
| `ui-score-blue.png` | 104×66 | 4 | 점수판 정적 바탕 / 숫자 영역 INK 단색 |
| `flame-box-blue.png` | 576×98 | 6 | 점수판+네 변 불꽃 / 4프레임 / 각 144×98 |
| `flame-box-blue-1.png` | 576×98 | 6 | 점수판+네 변 불꽃 강도 1 / 4프레임 |
| `flame-overlay-blue-1.png` | 576×98 | 3 | 네 변 불꽃 투명 오버레이 강도 1 / 4프레임 |
| `flame-box-blue-2.png` | 576×98 | 6 | 점수판+네 변 불꽃 강도 2 / 4프레임 |
| `flame-overlay-blue-2.png` | 576×98 | 3 | 네 변 불꽃 투명 오버레이 강도 2 / 4프레임 |
| `flame-box-blue-3.png` | 576×98 | 6 | 점수판+네 변 불꽃 강도 3 / 4프레임 |
| `flame-overlay-blue-3.png` | 576×98 | 3 | 네 변 불꽃 투명 오버레이 강도 3 / 4프레임 |
| `ui-score-red.png` | 104×66 | 4 | 점수판 정적 바탕 / 숫자 영역 INK 단색 |
| `flame-box-red.png` | 576×98 | 6 | 점수판+네 변 불꽃 / 4프레임 / 각 144×98 |
| `flame-box-red-1.png` | 576×98 | 6 | 점수판+네 변 불꽃 강도 1 / 4프레임 |
| `flame-overlay-red-1.png` | 576×98 | 3 | 네 변 불꽃 투명 오버레이 강도 1 / 4프레임 |
| `flame-box-red-2.png` | 576×98 | 6 | 점수판+네 변 불꽃 강도 2 / 4프레임 |
| `flame-overlay-red-2.png` | 576×98 | 3 | 네 변 불꽃 투명 오버레이 강도 2 / 4프레임 |
| `flame-box-red-3.png` | 576×98 | 6 | 점수판+네 변 불꽃 강도 3 / 4프레임 |
| `flame-overlay-red-3.png` | 576×98 | 3 | 네 변 불꽃 투명 오버레이 강도 3 / 4프레임 |
| `ui-shop-counter.png` | 640×200 | 16 | 등롱 상점 카운터 배경 스트립 / 3개 진열 구획 |
| `ui-shop-slot.png` | 128×96 | 9 | 상점 아이템 슬롯 판 / 흑칠·황동 |
| `ui-shelf-card.png` | 158×156 | 9 | 기존 상점 진열 카드 / 슬롯 판과 동일 재료 |
| `ui-card-surface.png` | 160×192 | 8 | 카드 프레임 / 흑칠·황동 모서리 / 중앙 INK 단색 |

추가 산출물: `run-test/make_lacquer_art.py`, `docs/art-review/lacquer-v2-sheet.png`, `docs/art-review/lacquer-v2.md`.

## 기존 이름 → 새 결과

| 기존 경로 | 기록 경로 |
|---|---|
| `sprites/pawnPlay.png` | `sprites/pawnPlay.png` (같은 이름으로 교체) |
| `sprites/scoutPlay.png` | `sprites/scoutPlay.png` (같은 이름으로 교체) |
| `sprites/trailScoutPlay.png` | `sprites/trailScoutPlay.png` (같은 이름으로 교체) |
| `sprites/goblinPlay.png` | `sprites/goblinPlay.png` (같은 이름으로 교체) |
| `sprites/tigerPlay.png` | `sprites/tigerPlay.png` (같은 이름으로 교체) |
| `sprites/reaperPlay.png` | `sprites/reaperPlay.png` (같은 이름으로 교체) |
| `tile-normal-v2.png` | `tile-normal-v2.png` (같은 이름으로 교체) |
| `tile-corner-v2.png` | `tile-corner-v2.png` (같은 이름으로 교체) |
| `tile-blocked-v2.png` | `tile-blocked-v2.png` (같은 이름으로 교체) |
| `tile-bridge-v2.png` | `tile-bridge-v2.png` (같은 이름으로 교체) |
| `tile-shortcut-v2.png` | `tile-shortcut-v2.png` (같은 이름으로 교체) |
| `tile-special-v2.png` | `tile-special-v2.png` (같은 이름으로 교체) |
| `tile-event-v2.png` | `tile-event-v2.png` (같은 이름으로 교체) |
| `tile-center-v2.png` | `tile-center-v2.png` (같은 이름으로 교체) |
| `tile-gate-v2.png` | `tile-gate-v2.png` (같은 이름으로 교체) |
| `tile-finish-v2.png` | `tile-finish-v2.png` (같은 이름으로 교체) |
| `tile-hazard-v2.png` | `tile-hazard-v2.png` (같은 이름으로 교체) |
| `tile-favored-v2.png` | `tile-favored-v2.png` (같은 이름으로 교체) |
| `fx-dest-ring.png` | `fx-dest-ring.png` (같은 이름으로 교체) |
| `ui-score-blue.png` | `ui-score-blue.png` (같은 이름으로 교체) |
| `flame-box-blue.png` | `flame-box-blue.png` (같은 이름으로 교체) |
| `flame-overlay-blue-1.png` | `flame-overlay-blue-1.png` (같은 이름으로 교체) |
| `flame-overlay-blue-2.png` | `flame-overlay-blue-2.png` (같은 이름으로 교체) |
| `flame-overlay-blue-3.png` | `flame-overlay-blue-3.png` (같은 이름으로 교체) |
| `ui-score-red.png` | `ui-score-red.png` (같은 이름으로 교체) |
| `flame-box-red.png` | `flame-box-red.png` (같은 이름으로 교체) |
| `flame-overlay-red-1.png` | `flame-overlay-red-1.png` (같은 이름으로 교체) |
| `flame-overlay-red-2.png` | `flame-overlay-red-2.png` (같은 이름으로 교체) |
| `flame-overlay-red-3.png` | `flame-overlay-red-3.png` (같은 이름으로 교체) |
| `ui-shelf-card.png` | `ui-shelf-card.png` (같은 이름으로 교체) |
| `ui-card-surface.png` | `ui-card-surface.png` (같은 이름으로 교체) |

나머지 표 항목은 새 파일이다. 기존 파일을 삭제하지 않는다. 요청 밖의 배경·버튼·기타 효과·윷·수문장 시트는 다시 생성하지 않는다.

## 수행 범위와 사용자 확인

- 수행: 코드 드로잉, PNG 재생성, 픽셀 산출물의 종합 시트 작성.
- 미수행: 게임 연결 코드·메타데이터 수정, 게임 실행, 빌드, 테스트, 커밋.
- 보호 범위: app.py, boxing-game.js, engine.py, boxing-core.js, game-data.json은 수정하지 않았다. 다른 에이전트의 보드 작업은 보존한다.
- 새 파일은 제공 상태다. 현재 코드에 이름이 없는 적 초상화·말 통합 시트·경로·상점 스트립은 보드 담당 에이전트가 연결해야 한다.
- 현재 app.py에는 선택적 v2 파일 우선 탐색이 있다. 해당 선택 파일이 나중에 추가되면 같은 역할의 기존 이름 PNG보다 우선할 수 있다. 이 작업에서는 별칭이나 연결 코드를 만들지 않는다.
- 사용자가 확인할 항목: 48px에서 말머리·방망이·줄무늬·갓 구분, 선택 외곽선과 후보 링 겹침, 4프레임 불꽃의 네 변 움직임, 숫자·카드 본문 가독성, 기존 시트 클립 방향.
- 삭제 후보 임시 파일: 없음. 참조 이미지와 기존 리소스는 보존한다.

## v2.1 수정

- 대상: `enemy-goblin-idle.png`, `enemy-tiger-idle.png`, `enemy-reaper-idle.png`와 대응하는 `sprites/goblinPlay.png`, `sprites/tigerPlay.png`, `sprites/reaperPlay.png`.
- 원형 플레이어 말과 구분되도록 어깨·몸통·다리 또는 도포를 갖춘 직립형 캐릭터로 수정했다. 발밑에는 26×3px의 작은 먹색 타원 그림자를 고정했다.
- 캐릭터 외곽은 48×48px 셀의 폭·높이 약 80%를 사용한다. 전체 몸체가 두 대기 프레임 사이에서 2px 위아래로 이동하며 그림자는 움직이지 않는다.
- 최종 PNG 해상도에서 2px INK 외곽선과 좌상단 방향의 1px 빛 테두리를 추가했다. 도깨비는 MINT[2], 호랑이는 GOLD[2], 저승사자는 SKY[2]를 사용한다.
- 도깨비의 방망이·뿔, 호랑이의 이마·볼 줄무늬와 금테 청색 갑옷, 저승사자의 검은 갓·창백한 SKY[3] 얼굴·민트색 발광 눈을 유지·강조했다. 흉상 초상화는 변경하지 않았다.
- v2 격자 계약의 예외: 적 보드 PNG는 몸체의 2×2px 격자를 유지하되 외곽선·빛 테두리는 최종 48px 해상도에서 그린다. 안티앨리어싱·반투명·새 색상은 사용하지 않는다.
- 대기 시트 96×48px와 기존 Play 시트 384×240px의 셀 크기·행·프레임 수를 유지했다. 위 v2 표의 적 보드 색 수는 최초 기록이며, 수정본의 실제 RGB 수는 아래 표를 따른다.

| 파일 | 크기 px | 색 수 (투명 제외) |
|---|---:|---:|
| `enemy-goblin-idle.png` | 96×48 | 8 |
| `enemy-tiger-idle.png` | 96×48 | 8 |
| `enemy-reaper-idle.png` | 96×48 | 9 |
| `sprites/goblinPlay.png` | 384×240 | 8 |
| `sprites/tigerPlay.png` | 384×240 | 8 |
| `sprites/reaperPlay.png` | 384×240 | 9 |

- 재생성: `python run-test/make_lacquer_art.py`. 종합 시트 제목은 v2.1로 갱신하고 NIGHT 배경 위에 수정된 적을 합성했다.
- 코드 수정은 `run-test/make_lacquer_art.py` 한 파일에 한정했다. 문서는 UTF-8 BOM을 유지한다. 게임 실행·빌드·테스트·커밋은 수행하지 않았다.
- 사용자 테스트: 게임에서 48px 적 3종을 야간 보드의 원형 말 옆에 놓고, 갓·방망이·줄무늬와 좌상단 빛 테두리의 구분 및 2px 대기 이동을 확인한다.
- 삭제 후보 임시 파일: 없음.
