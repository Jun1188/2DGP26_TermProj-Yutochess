# 윷토체스 아트 명세 v2 — 하나로 통일한 2D 픽셀 아트 (2026-12-01)

화면 배치는 `docs/layout-v2.md`의 영역·크기를 따른다.

목표: 3라운드 루프가 **제대로 된 2D 픽셀 게임**처럼 보이게 한다. 번쩍이는 도박 사이트 느낌(네온, 과한 불꽃, 금색 남발, 그라데이션)을 없앤다.
담당: 리소스·이펙트 생성은 Codex(`gpt-6.1-sol`, 추론 high)가 `imagegen` 스킬과 `sprite-animation-routing` 스킬로 만든다. Claude는 명세와 점검만 한다.

## 1. 고정 규칙 (모든 리소스 공통)

- **스타일 기준**: `run-test/assets/yut-card-back.png`(청록 바탕, 금색 매듭, 주황 윷가락). 모든 리소스는 이 그림과 같은 게임에서 나온 것처럼 보여야 한다.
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
| 손패 카드 | `card-face.png`, `card-back.png`(기준 그림을 원본 크기로 정리) | 32×48 | 9분할 모서리 6px |
| 패널·틀 | `panel.png`, `panel-dark.png`, `frame-round.png`, `frame-risk.png`, `frame-shop.png` | 48×48 | 9분할 모서리 8px, 안쪽 단색 |
| 버튼 | `btn.png`, `btn-hot.png`, `btn-disabled.png`, `btn-primary.png` | 48×16 | 9분할 모서리 4px |
| 점수 상자 | `score-yut.png`(윷 배율), `score-cell.png`(칸 결과) | 48×24 | 9분할, 차분한 색 |
| 멍석 트레이 | `tray.png` | 96×48 | 정면, 9분할 모서리 8px |
| 던지기 버튼 | `btn-throw.png`, `btn-throw-hot.png`, `btn-throw-disabled.png` | 64×64 | 큰 둥근 버튼(화면 192×192), 글자 없음 |
| 이펙트 | `fx-hit.png`(6프레임), `fx-coin.png`(6), `fx-sparkle.png`(6), `fx-dust.png`(6), `fx-score-pop.png`(6) | 32×32/프레임 | 가로 시트, 루프 아님 |
| 아이콘 | `icon-lock.png`, `icon-coin.png`, `icon-reroll.png`, `icon-target.png` | 12×12 | |
| 점수 상자 불꽃 | `flame-yut-t1..t3.png`, `flame-cell-t1..t3.png` | 64×40 ×8프레임(루프) | 아래 2-1절 |

### 2-1. 점수 상자 불꽃 (사용자 요구사항·레퍼런스 고정)

- **상자와 한 덩어리**: 불꽃은 점수 상자(`score-yut`, `score-cell`) 윗변에서 그대로 솟는 하나의 모양이다. 불꽃 아랫부분은 상자 윗변 색과 이어지고, 상자 좌우 윗모서리를 감싼다. 상자 뒤에 따로 떠 있는 불꽃 금지.
- **레퍼런스 질감**: 발라트로 점수 상자의 불꽃처럼 외곽선·잔선·노이즈 없는 매끈한 단색 덩어리, 2~3톤(바깥 톤·안쪽 심지 톤·선택적 끝 밝은 톤)만 쓴다. 가는 털 같은 선, 검은 테두리, 연기·입자 금지.
- **색**: 파랑·빨강에 묶지 않고 16색 팔레트 안에서 고른다. 윷 배율 상자 = 청록 상자 + 민트 불꽃, 칸 결과 상자 = 주황 상자 + 금빛 불꽃.
- **단계**: t1(작게, 상자 윗변 위 1/3), t2(중간), t3(크게, 상자 높이만큼). 점수가 오를수록 단계가 올라간다.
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
- 같은 화면에 놓았을 때 픽셀 크기가 모두 같다(3배).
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
| 전투 판 | `battle-panel.png` | 64×64 | 윷판 영역(화면 744×688) 위에 덮는 전투 판(9분할 모서리 8px, 안쪽 단색) |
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
