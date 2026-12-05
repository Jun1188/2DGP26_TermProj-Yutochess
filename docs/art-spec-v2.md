# 윷토체스 아트 명세 v2 — 하나로 통일한 2D 픽셀 아트 (2026-12-01)

화면 배치는 [레이아웃 명세](layout-v2.md)를 따른다. 현재 Pico2D 규칙 v4 연결은 [8절](#8-규칙-v4-연결-목록)에 적었다. 1~7절은 기존 규격과 제작 이력이다.

목표: 3라운드 루프가 **제대로 된 2D 픽셀 게임**처럼 보이게 한다. 번쩍이는 도박 사이트 느낌(네온, 과한 불꽃, 금색 남발, 그라데이션)을 없앤다.
담당: 리소스·이펙트 생성은 Codex(`gpt-6.1-sol`, 추론 high)가 `imagegen` 스킬과 `sprite-animation-routing` 스킬로 만든다. Claude는 명세와 점검만 한다.

## 1. 고정 규칙 (모든 리소스 공통)

- **스타일 기준**: `run-test/assets/yut-card-back.png`(청록 바탕, 금색 매듭, 주황 윷가락). 모든 리소스는 이 그림과 같은 게임에서 나온 것처럼 보여야 한다. 2026-12-04 사용자 결정으로 손패는 예전 옻칠 트레이·카드·덱 커버를 복원하며 아래 픽셀 고정 규칙의 예외다.
- **픽셀 배율**: 화면 1280×900에서 원본 1픽셀 = 화면 **3픽셀**. 원본 해상도는 이 표의 크기이며, 게임은 보간 없이(nearest) 3배로 그린다. 원본에 반투명 가장자리·중간색·안티에일리어싱 금지.
- **팔레트**: 16색 고정(`docs/detailed-design/assets/pixel-v2/palette.json`, 아래 값). 이 밖의 색 금지.
  - 어둠: `#0E101A` `#181E2E` `#22304A`
  - 청록: `#014346` `#02464A` `#215950` `#447058`
  - 민트·크림: `#82BB9D` `#ABE2B9` `#F6EEDC`
  - 금·주황: `#7A5A2A` `#CFA24C` `#FDC749` `#E85C34`
  - 강조: `#962828` `#787F96`
- **외곽선**: 캐릭터·아이콘은 1픽셀 `#0E101A` 외곽선. 틀·패널은 외곽선 없이 2톤 경계.
- **광원**: 왼쪽 위. 밝은 면 1단, 그림자 1단만. 디더링 금지.
- **글자 없음**: 리소스에 글자·숫자를 넣지 않는다(게임이 TTF로 쓴다).

## 2. 리소스 목록 (원본 픽셀 크기)

| 분류 | 파일 | 원본 크기 | 비고 |
|---|---|---|---|
| 배경 | `bg-play.png`, `bg-menu.png` | 427×300 | 낮은 대비 무늬, 중앙은 비움 |
| 윷판 | `board-cell.png`, `board-cell-wall.png`, `board-cell-corner.png`, `board-cell-center.png`, `board-cell-start.png` | 16×16 | 6×6 격자 칸 |
| 윷판 길 | `path-h.png`, `path-v.png`, `path-diag.png` | 16×16 | 칸 사이 길 조각 |
| 특수칸 아이콘 | `special-treasure.png`, `special-trap.png`, `special-bonus.png`, `special-gate.png` | 16×16 | 칸 위에 얹음 |
| 말 | `piece-a..d.png` | 16×16 ×4프레임(대기) | 4색: 금·민트·청록·주황 |
| 적 | `enemy-scout.png`, `enemy-elite.png`, `enemy-boss.png`, `enemy-gatekeeper.png` | 24×24 ×4프레임(대기) | 도깨비·호랑이·저승사자 모티프 |
| 윷가락 | `stick-front.png`, `stick-back.png`, `stick-marked.png` | 8×32 | 던지기 화면용 |
| 손패 카드 | `ui-round-ready.png`, `yut-card-back.png`, `ui-hand-tray.png` | 기존 App 자산 | 옻칠 카드 9-slice, 기본 8장 각 126×122(x=168부터 134 간격), 덱 커버 94×130, 전체 폭 트레이 1232×256. 픽셀 카드(`card-face-s*`) 연결 제거 |
| 손패 후광 | `fx-card-glow.png` | 기존 App 자산 | 카드 사방 10px, 선택·추천 테두리와 위 꼬리표 |
| 패널·틀 | `panel.png`, `panel-dark.png`, `frame-round.png`, `frame-risk.png`, `frame-shop.png` | 48×48 | 9분할 모서리 8px, 안쪽 단색 |
| 버튼 | `btn.png`, `btn-hot.png`, `btn-disabled.png`, `btn-primary.png` | 48×16 | 9분할 모서리 4px |
| 점수 상자 | `scoremorph-v5-yut-box.png`(곱 배율), `scoremorph-v5-cell-box.png`(더하기) | v5 manifest 기준 | 고정 숫자 영역 44×16, 기존 score-*는 보존 |
| 멍석 트레이 | `tray.png` | 96×48 | 정면, 9분할 모서리 8px |
| 던지기 행동 | `btn.png`, `btn-hot.png`, `btn-disabled.png`, `btn-primary.png` | 48×16 | 직사각 9-slice, 행동 줄 194×40·간격 12. 둥근 버튼 자산은 현재 행동 줄에서 사용하지 않음 |
| 이펙트 | `fx-hit.png`(6프레임), `fx-coin.png`(6), `fx-sparkle.png`(6), `fx-dust.png`(6), `fx-score-pop.png`(6) | 32×32/프레임 | 가로 시트, 루프 아님 |
| 아이콘 | `icon-lock.png`, `icon-coin.png`, `icon-reroll.png`, `icon-target.png` | 12×12 | |
| 점수 상자 불꽃 | `scoremorph-v5-{cell,yut}-{ignite,burn,settle}-t1..t3.png` | 점화·진정 6프레임, 연소 8프레임 | 아래 2-1절, 기존 flame-*는 보존 |

### 2-1. 점수 상자 불꽃 (사용자 요구사항·레퍼런스 고정)

- **상자와 한 덩어리**: 불꽃은 점수 상자(`scoremorph-v5-yut`, `scoremorph-v5-cell`) 윗변에서 그대로 솟는 하나의 모양이다. 불꽃 아랫부분은 상자 윗변 색과 이어지고, 상자 좌우 윗모서리를 감싼다. 상자 뒤에 따로 떠 있는 불꽃 금지.
- **레퍼런스 질감**: 발라트로 점수 상자의 불꽃처럼 외곽선·잔선·노이즈 없는 매끈한 단색 덩어리, 2~3톤(바깥 톤·안쪽 심지 톤·선택적 끝 밝은 톤)만 쓴다. 가는 털 같은 선, 검은 테두리, 연기·입자 금지.
- **색**: 파랑·빨강에 묶지 않고 16색 팔레트 안에서 고른다. 윷 배율 상자 = 청록 상자 + 민트 불꽃, 칸 결과 상자 = 주황 상자 + 금빛 불꽃.
- **단계**: t1(작게, 상자 윗변 위 1/3), t2(중간), t3(크게, 상자 높이만큼). 더하기 100/300, 곱 배율 2.0/4.0 이상에서 단계가 올라간다. 잭팟은 t3다.
- **움직임**: 8프레임 루프, 혀 모양이 좌우로 일렁인다. 프레임마다 바닥선·폭이 같아 이어 재생해도 튀지 않는다. 숫자를 가리지 않도록 불꽃은 상자 안쪽을 덮지 않는다.
- **원래 요구**: 불꽃이 상자 가장자리에서 움직이고 숫자는 읽기 쉬워야 한다.

## 3. 제작 절차 (Codex)

1. `imagegen`으로 기준 그림을 참고해 크게 생성한다.
2. 픽셀 격자·팔레트 정리: `run-test/pixelize.py`(또는 환경에 있으면 PixelOE)로 표의 원본 크기와 16색 팔레트에 맞춘다. 생성 설정과 변환 값(격자, 팔레트)을 `docs/detailed-design/assets/pixel-v2/manifest.json`에 리소스마다 기록한다.
3. 애니메이션은 `sprite-animation-routing` 절차를 따른다: 프레임마다 셀 경계·발 위치·투명 가장자리 검사, 마지막→첫 프레임 연결 확인.
4. 검수 시트: 모든 리소스를 3배 nearest로 확대해 한 장에 모은 `docs/art-review/pixel-v2-sheet.png`를 만든다.

## 4. 검수 기준 (Claude 점검)

- 팔레트 밖 색 0, 반투명 픽셀 0(완전 투명/불투명만).
- 잔선·노이즈·기울어짐 없음. 9분할 리소스는 모서리 크기가 명세와 같다.
- 같은 화면의 픽셀 리소스는 3배다. 복원한 옻칠 손패의 가변 9-slice·덱 커버는 예외다.
- 게임 스크린샷에서: 정보가 한눈에 읽히고, 도박 사이트 같은 번쩍임이 없다.

## 5. 추가 리소스 목록 (화면 틀 v2·규칙 v2에 필요한 것, 2026-12-01)

| 분류 | 파일 | 원본 크기 | 쓰임 |
|---|---|---|---|
| 타이틀 로고 | `logo.png` | 160×64 | 타이틀 화면 "윷토체스"(글자 대신 그림 로고: 윷가락·말·매듭 문장, 글자 없는 문장형) |
| 라운드 엠블럼 | `emblem-normal.png`, `emblem-elite.png`, `emblem-boss.png` | 48×48 | 라운드 선택 카드 가운데(화면 144×144) |
| 라운드 카드 띠 | `card-band-normal.png`, `card-band-elite.png`, `card-band-boss.png` | 48×12 | 라운드 카드 머리 색 띠(9분할, 라운드별 색 구분) |
| 사이드바 | `sidebar.png` | 48×96 | 라운드 선택·상점 왼쪽 사이드바 판(9분할 모서리 8px) |
| 오른쪽 HUD 판 | `hud-column.png` | 48×96 | 플레이 화면 오른쪽 열 판(9분할) |
| 족보 칩 | `chip.png`, `chip-hot.png` | 24×10 | 적용된 윷 족보 칩 바탕(9분할 3px) |
| 알림 띠 | `banner-alert.png`, `banner-info.png` | 48×12 | 잡힘·게임마스터 예고·점수 팝 한 줄 띠(9분할) |
| 상점 아이콘 | `shop-stick.png`, `shop-charm.png`, `shop-trait.png`, `shop-piece.png`, `shop-remove.png` | 16×16 | 상점 상품 종류 |
| 윷가락 종류 | `stick-num-1..6.png`, `stick-joker.png`, `stick-wood.png` | 8×32 | 손패 카드·트레이 위 윷가락(숫자는 가락에 새긴 점 개수로, 글자 없음) |
| 게임마스터 | `gm-icon.png` | 16×16 | 예고 줄 앞 아이콘 |
| 적 다음 칸 표시 | `fx-next-step.png` | 16×16 ×4프레임 | 정찰병이 다음에 갈 칸 표시(발자국·화살) |
| 잡힘 연출 | `fx-caught.png` | 32×32 ×6프레임 | 말이 잡혀 출발로 돌아갈 때 |
| 데모 종료 | `demo-end-panel.png` | 64×48 | 데모 종료 중앙 패널(9분할) |
| 무한 모드 표식 | `icon-infinite.png` | 12×12 | HUD 회차 표시 앞 |
| 커서·선택 | `cursor-select.png` | 16×16 ×2프레임 | 칸·카드 선택 강조 테두리 |

## 6. 규칙 v3 리소스 (전투·더하기×곱 점수·말 영입, 2026-12-02)

`docs/rules-v3.md` 4·5절의 전투 화면과 점수 표시에 필요한 것이다. 1절 고정 규칙(16색 팔레트, 3배 nearest, 외곽선, 글자 없음)을 그대로 따른다.

| 분류 | 파일 | 원본 크기 | 쓰임 |
|---|---|---|---|
| 전투 판 | `battle-panel.png` | 64×64 | 윷판 영역(화면 744×600, x=16/y=284) 위에 덮는 전투 판(9분할 모서리 8px, 안쪽 단색) |
| 전투 무대 | `battle-stage.png` | 120×56 | 전투 판 위쪽 말·적이 마주 선 바닥(낮은 대비) |
| 적 큰 그림 | `enemy-scout-big.png`, `enemy-elite-big.png`, `enemy-boss-big.png`, `enemy-gatekeeper-big.png` | 48×48 ×4프레임(대기) | 전투 화면 적. 기존 24×24 적과 같은 모티프·색 |
| 말 큰 그림 | `piece-a-big.png` .. `piece-d-big.png` | 32×32 ×4프레임(대기) | 전투 화면 말 |
| 적 의도 아이콘 | `intent-attack.png`, `intent-defend.png`, `intent-heavy.png` | 16×16 | 적 머리 위 다음 행동(숫자는 게임이 씀) |
| 상태 아이콘 | `icon-heart.png`, `icon-sword.png`, `icon-shield.png`, `icon-buff.png` | 12×12 | 체력·공격력·방어·일시 공격력 |
| 체력 막대 | `bar-hp.png`, `bar-hp-fill.png` | 48×6 | 9분할 2px, 적·말 공통 |
| 전투 버튼 | `btn-attack.png`, `btn-defend.png` (+ `-hot`, `-disabled`) | 48×16 | 9분할 모서리 4px, 공격=주황 계열, 방어=청록 계열 |
| 이펙트 | `fx-slash.png`, `fx-guard.png`, `fx-heal.png`, `fx-buff.png` | 32×32 ×6프레임 | 공격 적중·방어·회복·공격력 상승. 루프 아님 |
| 잭팟 | `fx-jackpot.png` | 64×32 ×8프레임 | 윷 4개가 한 면일 때 트레이 위 한 번. 번쩍임·금색 남발 금지, 매듭·윷가락 모티프 |
| 곱 배율 상승 | `fx-mult-up.png` | 32×32 ×6프레임 | 곱 배율 상자 위 한 번 |
| 말 영입 | `shop-recruit.png` | 16×16 | 상점 말 영입 버튼 아이콘 |

- 점수 상자는 기존 scoremorph-v5를 쓴다: 더하기 점수 = `cell` 계열(주황), 곱 배율 = `yut` 계열(청록). 새로 그리지 않는다.
- 검수 시트 `docs/art-review/v3-battle-sheet.png`에 전투 판을 실제 화면 크기로 조립한 예(판·무대·적·말·의도·막대·버튼)를 함께 넣는다.

## 7. 복구된 손패·불꽃의 화면 적용 (2026-12-04)

당시 Pico2D 좌표와 당시 확인 사항은 [화면 명세의 복원 이력](layout-v2.md#2026-12-04-복원-이력)에 남겼다. `App.hand_cards()`의 옻칠 카드·추천 꼬리표·선택 들림과 덱 커버 비행을 사용했다. 페이지 없이 모든 패를 8장/줄로 표시했다. 트레이 배경(`hand-tray`)·비행 집계(`deal-flight`)만 역할 기반 겹침 예외로 뒀다. 카드 글자·꼬리표·후광은 v2 trace 밖이므로 좌표 검사와 사용자 캡처 확인이 필요하다.

행동 버튼은 하단 한 줄 194×40, 간격 12다(`btn-throw*` 둥근 던지기 버튼과 `card-face-s*` 픽셀 카드 연결 제거). 보드는 744×600, 칸 간격 100이다. 8장 선택 꼬리표와 알림은 3px 떨어진다. 9~16장 두 줄 확장·전투 장면의 꼬리표·윗행 카드·알림 겹침과 전투 `hp()` 좌표 겹침은 미해결이며 수치는 화면 명세 8절에 기록한다.

유효한 패를 고르는 동안 scoremorph-v5 점수 상자의 연소를 유지하며, 해제 시 연소 루프 끝 → 진정 → 상자로 복귀한다. 불꽃 자산은 변경하지 않는다. 사용자 테스트에서는 예전 트레이 배치, 덱 커버 클릭 뽑기, 드로우 비행, 옻칠 카드·추천 꼬리표, 버튼 줄, 보드 축소 후 가독성, 패 선택 중 불꽃 유지·해제 시 복귀를 확인한다. 이번 문서 동기화는 자산 생성이나 실행 검수 완료를 뜻하지 않는다.

## 8. 규칙 v4 연결 목록

아래 이미지와 음성은 **사용자 최종 검토 전 시안**이다. 이미지 경로는 별도 표기가 없으면 `docs/detailed-design/assets/pixel-v2/` 기준이다. 픽셀 시트는 가로로 프레임을 나눈다.

| 표시 | 코드에서 요청하는 파일 | 배치와 재생 |
|---|---|---|
| 덱과 손패 | `ui-round-ready.png`, `ui-hand-tray.png`, `yut-card-back.png`, `fx-card-glow.png` | 기존 `App` 옻칠 카드·트레이와 덱 뒷면. 리롤 비행은 덱 뒷면을 재사용한다. |
| DRAW 덱 강조 | `v4-fx-deck-ready.png` | `View.hand()`는 `pixel-v2/`에서 4프레임·1배를 요청한다. 현재 파일은 `lacquer/`에 있으므로 해당 로딩 경로에서는 코드 외곽선이 표시된다. |
| 패 위 작은 버튼 | `v4-hand-btn-{select,reroll,lock,unlock}{,-hot,-disabled}.png` | 66×27로 늘려 그린다. 해제도 `select` 계열을 사용한다. |
| 던진 패·봉인 | `v4-icon-lock.png`, `v4-icon-unlock.png`, `lock-seal.png`(기존 App 경로) | 던진 패의 O/X는 글자로 그린다. 잠금 아이콘을 패 위에 두고 GM 봉인은 덮개로 표시한다. |
| 슬롯 본체와 릴 | `v4-slot-body.png`, `v4-slot-{empty,filled,front-o,back-x,locked,reel-spin}.png` | 본체 162×52, 릴 프레임 21×32, 3배 표시. 회전 시트 8프레임, 잠금은 결과 위에 합성한다. |
| 레버 | `v4-slot-lever-{idle,ready,grab,pull,return}.png` | 프레임 24×48을 3배 표시. 준비 4·당기기 8·복귀 2프레임, 대기·가리킴은 단일 이미지. |
| 점수 상자 | `scoremorph-v5x-{cell,yut}-box.png`, `scoremorph-v5x-{cell,yut}-{ignite,burn,settle}-t1..t3.png`, `digits-{ink,cream}.png` | 왼쪽 `cell` 빨강 A, 오른쪽 `yut` 파랑 B. 프레임 56×60, 점화 8·연소 12·잦아듦 8, 12fps. `v5x-cell-box`가 없으면 동일 이름 구조의 `scoremorph-v5`로 대체한다. |
| 지도 | `map-v4-board.png`, `map-v4-border.png`, `map-v4-cell-{normal,start,wall,center,corner,gate-finish}.png`, `map-v4-path-{h,v,ne,se}.png`, `map-v4-overlay-{bonus,trap,treasure}.png` | 판 원본 248×200, 3배 표시. 칸 원본 12×12, 화면 36×36. 테두리와 특수칸을 겹쳐 표시한다. 판·테두리를 뺀 `map-v4-*` 부품은 같은 이름의 `map-v5-*`가 있으면 그것을 쓴다(`View.image()`). 현재 `pixel-v2/`에 `map-v5-*` 파일은 없다. |
| 이동 후보 | `map-v4-arrow-{a,b,c}-<방향>.png`, `map-v4-destination-{a,b,c}.png`, `map-v4-route-{a,b,c}.png`, `map-v4-preview-{a,b,c}-{h,v,ne,se}.png` | 화살표는 첫 걸음 8방향, 도착은 4프레임. 고르거나 가리킨 후보의 도착 테두리와 점선 미리보기를 그린다. |
| GM 오버레이 | `gm-v4-event-panel.png`, `gm-v4-speech-{bubble,tail}.png`, `gm-v4-{idle,talk,warning,tile-adjust,piece-control,pair-seal}.png` | 패널(투명도 192/255)·말풍선은 v4 고정. 그림 시트는 `View.gm_sheet()`가 `gm-v6-*`(하회탈 남자, 광대 모자 없음, 미소·카드 무늬, 제작 중) → `gm-v5-*`(각시탈+광대, 미채택) → `gm-v4-*` 순으로 고른다. 48×48 프레임 4배, 6fps. 대기·대화·경고 4프레임 반복, 칸 조정·말 조종·봉인 6프레임 1회. 현재 `gm-v6-*` 파일은 없어 `gm-v5-*`가 표시된다. |
| GM 아이콘 | `gm-v4-icon-{tile-adjust,piece-move,pair-seal,probability}.png`, `gm-v6-icon.png` → `gm-v5-icon.png` → `gm-icon.png` | 앞의 네 아이콘은 이벤트 말풍선용이다(3배). 알림 띠는 있는 GM 아이콘을 2배로 그린다. |
| 소지품과 상점 | `v4-inventory-panel.png`, `v4-inventory-slot.png`, `v4-item-{potion,potion-large,luck,attack-charm,defense-charm}{,-shop}.png`, `v4-fx-use-{heal,luck,attack}.png` | 창과 6칸, 아이템 아이콘, 상점 `item` 이미지, 사용 효과 6프레임. |
| 전투 | `battle-panel.png`, `battle-stage.png`, `bar-hp*.png`, `icon-heart.png`, `intent-*.png`, `btn-attack*.png`, `btn-defend*.png` | 기존 전투 자산을 연결한다. 확정 뒤 공격·방어 버튼 활성 상태와 각 막대 기준의 체력 아이콘을 확인한다. |
| 효과음과 음성 | `run-test/assets/sfx/*.wav`(합성), `run-test/assets/voice/gm-babble-m-1..8.wav`(녹음 혼합), `sfx/gm-laugh.wav`, `sfx/gm-warning.wav` | `App.sfx()`와 `Sound`가 재생한다. 조잘거림 기본 음색은 `m`(A 60% + 남성 음절 40%), 한 글자 0.064초, `m`이 없으면 `a`, `voice`에 없으면 `sfx`로 대신한다. 웃음·경고는 기존 합성음을 먼저 쓰고 없을 때만 `voice/gm-{laugh,warning}-1.wav`를 쓴다. [CC0 음성 원본](art-review/sources/voice/SOURCES.md) |

| 조작 패널 (2026-12-05) | `v5-ctrl-panel.png`(48×48, 모서리 12), `v5-ctrl-reel-{empty,filled,front-o,back-x,locked}.png`(28×40), `v5-ctrl-reel-spin.png`(4프레임), `v5-ctrl-lever-{idle,grab}.png`(24×76), `v5-ctrl-lever-ready.png`(4프레임 6fps), `-pull.png`(8프레임 16fps), `-return.png`(2프레임), `v5-ctrl-btn-{select,reroll,confirm}-{normal,hot,pressed,disabled}.png`(38×17), `v5-ctrl-btn-glow.png`(40×19 4프레임 6fps) | 모두 3배. 없으면 v4 슬롯 그림과 기본 버튼 틀로 대신한다. [리뷰 시트](art-review/ctrl-v5-sheet.png) |
| 손패 카드 앞면 (2026-12-05) | `card-v5-{base,picked,selected,sealed,joker,marked,t2,t3,t4}.png`(32×32 9-slice, 모서리 8), `card-v5-badge-{recommend,pair}.png`(16×16), `card-v5-badge-star.png`(10×10), `card-v5-glow-recommend.png`(40×40 9-slice 모서리 12, 4프레임 6fps), `card-v5-face-{o,x}.png`(14×14) | `App.draw_pixel9()`가 모서리를 3·2·1배 중 들어가는 정수배로 그린다. 배지는 카드 높이 96 이상 2배, 그 아래 1배. 없으면 예전 `ui-round-ready` 틀과 테두리 색으로 대신한다. |

우선순위 요약: 불꽃 `scoremorph-v5x`(채택) > `scoremorph-v5`. 맵 부품 `map-v5` > `map-v4`(판·테두리는 v4 고정). 게임마스터 `gm-v7` > `gm-v6` > `gm-v5` > `gm-v4`. 조작 패널 `v5-ctrl` > `v4-slot`. 카드 앞면 `card-v5` > `ui-round-ready`.

`card-v4-*`, `v4-combo-*`, `v4-fx-card-land.png`, `v4-fx-recommend-ribbon.png`, `gm-v4-laugh.png`, `gm-v4-mask-badge.png`, `gm-v4-icon-reward.png`, 불꽃 v6·v7(미채택)은 검토용 파일로 보관한다. 현재 기본 Pico2D 화면의 연결 목록은 위 표를 기준으로 한다.

검토 시트와 제작 기록은 [손패·슬롯머신 목록](art-review/v4-hand-files.md), [지도·GM 목록](detailed-design/assets/pixel-v2/manifest-v4-world.md), [불꽃 비교](art-review/flame-v5x-compare.png), [효과음 시안](art-review/sfx-review.md), [음성 시안](art-review/voice-review.md)에 있다.
