# 작업 A 리소스 v4

미감 판정은 포함하지 않는다. 이 문서는 파일·치수·프레임과 표시 제안만 기록한다.

생성: image_gen.imagegen 기본 도구, 원화 11장. 프롬프트: `v4-hand-generation.json`.
리뷰 시트: `v4-hand-slot-sheet.png`. 게임 실행 화면이 아닌 정적 리소스 조립이다.

| 파일 | 원본 PNG 크기 | 프레임 크기 | 프레임 수 | 화면 배율 | 프레임 화면 크기 |
|---|---:|---:|---:|---:|---:|
| [card-v4-base.png](../../docs/detailed-design/assets/lacquer/card-v4-base.png) | 126×122 | 126×122 | 1 | 1 | 126×122 |
| [card-v4-joker.png](../../docs/detailed-design/assets/lacquer/card-v4-joker.png) | 126×122 | 126×122 | 1 | 1 | 126×122 |
| [card-v4-marked.png](../../docs/detailed-design/assets/lacquer/card-v4-marked.png) | 126×122 | 126×122 | 1 | 1 | 126×122 |
| [card-v4-selected.png](../../docs/detailed-design/assets/lacquer/card-v4-selected.png) | 126×122 | 126×122 | 1 | 1 | 126×122 |
| [card-v4-t2.png](../../docs/detailed-design/assets/lacquer/card-v4-t2.png) | 126×122 | 126×122 | 1 | 1 | 126×122 |
| [card-v4-t3.png](../../docs/detailed-design/assets/lacquer/card-v4-t3.png) | 126×122 | 126×122 | 1 | 1 | 126×122 |
| [card-v4-t4.png](../../docs/detailed-design/assets/lacquer/card-v4-t4.png) | 126×122 | 126×122 | 1 | 1 | 126×122 |
| [card-v4-recommended.png](../../docs/detailed-design/assets/lacquer/card-v4-recommended.png) | 126×122 | 126×122 | 1 | 1 | 126×122 |
| [v4-hand-btn-select.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-select.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-reroll.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-reroll.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-lock.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-lock.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-unlock.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-unlock.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-select-hot.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-select-hot.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-reroll-hot.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-reroll-hot.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-lock-hot.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-lock-hot.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-unlock-hot.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-unlock-hot.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-select-disabled.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-select-disabled.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-reroll-disabled.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-reroll-disabled.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-lock-disabled.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-lock-disabled.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-hand-btn-unlock-disabled.png](../../docs/detailed-design/assets/pixel-v2/v4-hand-btn-unlock-disabled.png) | 19×9 | 19×9 | 1 | 3 | 57×27 |
| [v4-combo-current-g1-enter.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-current-g1-enter.png) | 576×24 | 96×24 | 6 | 3 | 288×72 |
| [v4-combo-current-g1.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-current-g1.png) | 96×24 | 96×24 | 1 | 3 | 288×72 |
| [v4-combo-current-g2-enter.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-current-g2-enter.png) | 576×24 | 96×24 | 6 | 3 | 288×72 |
| [v4-combo-current-g2.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-current-g2.png) | 96×24 | 96×24 | 1 | 3 | 288×72 |
| [v4-combo-current-g3-enter.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-current-g3-enter.png) | 576×24 | 96×24 | 6 | 3 | 288×72 |
| [v4-combo-current-g3.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-current-g3.png) | 96×24 | 96×24 | 1 | 3 | 288×72 |
| [v4-combo-recommended-g1-enter.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-recommended-g1-enter.png) | 576×24 | 96×24 | 6 | 3 | 288×72 |
| [v4-combo-recommended-g1.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-recommended-g1.png) | 96×24 | 96×24 | 1 | 3 | 288×72 |
| [v4-combo-recommended-g2-enter.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-recommended-g2-enter.png) | 576×24 | 96×24 | 6 | 3 | 288×72 |
| [v4-combo-recommended-g2.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-recommended-g2.png) | 96×24 | 96×24 | 1 | 3 | 288×72 |
| [v4-combo-recommended-g3-enter.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-recommended-g3-enter.png) | 576×24 | 96×24 | 6 | 3 | 288×72 |
| [v4-combo-recommended-g3.png](../../docs/detailed-design/assets/pixel-v2/v4-combo-recommended-g3.png) | 96×24 | 96×24 | 1 | 3 | 288×72 |
| [v4-slot-body.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-body.png) | 162×52 | 162×52 | 1 | 3 | 486×156 |
| [v4-slot-lever-idle.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-lever-idle.png) | 24×48 | 24×48 | 1 | 3 | 72×144 |
| [v4-slot-lever-grab.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-lever-grab.png) | 24×48 | 24×48 | 1 | 3 | 72×144 |
| [v4-slot-lever-pull.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-lever-pull.png) | 192×48 | 24×48 | 8 | 3 | 72×144 |
| [v4-slot-lever-return.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-lever-return.png) | 48×48 | 24×48 | 2 | 3 | 72×144 |
| [v4-slot-lever-ready.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-lever-ready.png) | 96×48 | 24×48 | 4 | 3 | 72×144 |
| [v4-slot-reel-spin.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-reel-spin.png) | 168×32 | 21×32 | 8 | 3 | 63×96 |
| [v4-slot-empty.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-empty.png) | 21×32 | 21×32 | 1 | 3 | 63×96 |
| [v4-slot-filled.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-filled.png) | 21×32 | 21×32 | 1 | 3 | 63×96 |
| [v4-slot-locked.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-locked.png) | 21×32 | 21×32 | 1 | 3 | 63×96 |
| [v4-slot-front-o.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-front-o.png) | 21×32 | 21×32 | 1 | 3 | 63×96 |
| [v4-slot-back-x.png](../../docs/detailed-design/assets/pixel-v2/v4-slot-back-x.png) | 21×32 | 21×32 | 1 | 3 | 63×96 |
| [v4-icon-lock.png](../../docs/detailed-design/assets/pixel-v2/v4-icon-lock.png) | 12×12 | 12×12 | 1 | 3 | 36×36 |
| [v4-icon-unlock.png](../../docs/detailed-design/assets/pixel-v2/v4-icon-unlock.png) | 12×12 | 12×12 | 1 | 3 | 36×36 |
| [v4-icon-joker-knot.png](../../docs/detailed-design/assets/pixel-v2/v4-icon-joker-knot.png) | 12×12 | 12×12 | 1 | 3 | 36×36 |
| [v4-inventory-panel.png](../../docs/detailed-design/assets/pixel-v2/v4-inventory-panel.png) | 64×64 | 64×64 | 1 | 3 | 192×192 |
| [v4-inventory-slot.png](../../docs/detailed-design/assets/pixel-v2/v4-inventory-slot.png) | 24×24 | 24×24 | 1 | 3 | 72×72 |
| [v4-item-potion-shop.png](../../docs/detailed-design/assets/pixel-v2/v4-item-potion-shop.png) | 32×32 | 32×32 | 1 | 3 | 96×96 |
| [v4-item-potion.png](../../docs/detailed-design/assets/pixel-v2/v4-item-potion.png) | 16×16 | 16×16 | 1 | 3 | 48×48 |
| [v4-item-potion-large-shop.png](../../docs/detailed-design/assets/pixel-v2/v4-item-potion-large-shop.png) | 32×32 | 32×32 | 1 | 3 | 96×96 |
| [v4-item-potion-large.png](../../docs/detailed-design/assets/pixel-v2/v4-item-potion-large.png) | 16×16 | 16×16 | 1 | 3 | 48×48 |
| [v4-item-luck-shop.png](../../docs/detailed-design/assets/pixel-v2/v4-item-luck-shop.png) | 32×32 | 32×32 | 1 | 3 | 96×96 |
| [v4-item-luck.png](../../docs/detailed-design/assets/pixel-v2/v4-item-luck.png) | 16×16 | 16×16 | 1 | 3 | 48×48 |
| [v4-item-attack-charm-shop.png](../../docs/detailed-design/assets/pixel-v2/v4-item-attack-charm-shop.png) | 32×32 | 32×32 | 1 | 3 | 96×96 |
| [v4-item-attack-charm.png](../../docs/detailed-design/assets/pixel-v2/v4-item-attack-charm.png) | 16×16 | 16×16 | 1 | 3 | 48×48 |
| [v4-item-defense-charm-shop.png](../../docs/detailed-design/assets/pixel-v2/v4-item-defense-charm-shop.png) | 32×32 | 32×32 | 1 | 3 | 96×96 |
| [v4-item-defense-charm.png](../../docs/detailed-design/assets/pixel-v2/v4-item-defense-charm.png) | 16×16 | 16×16 | 1 | 3 | 48×48 |
| [v4-fx-use-heal.png](../../docs/detailed-design/assets/pixel-v2/v4-fx-use-heal.png) | 192×32 | 32×32 | 6 | 3 | 96×96 |
| [v4-fx-use-luck.png](../../docs/detailed-design/assets/pixel-v2/v4-fx-use-luck.png) | 192×32 | 32×32 | 6 | 3 | 96×96 |
| [v4-fx-use-attack.png](../../docs/detailed-design/assets/pixel-v2/v4-fx-use-attack.png) | 192×32 | 32×32 | 6 | 3 | 96×96 |
| [v4-fx-recommend-ribbon.png](../../docs/detailed-design/assets/pixel-v2/v4-fx-recommend-ribbon.png) | 384×16 | 64×16 | 6 | 3 | 192×48 |
| [v4-fx-card-land.png](../../docs/detailed-design/assets/pixel-v2/v4-fx-card-land.png) | 288×24 | 48×24 | 6 | 3 | 144×72 |
| [v4-fx-deck-ready.png](../../docs/detailed-design/assets/lacquer/v4-fx-deck-ready.png) | 408×138 | 102×138 | 4 | 1 | 102×138 |

## 표시·통합 메모

- 카드 9-slice 모서리: 좌/우 25px, 위/아래 20px. 원본 126×122, 2줄 표시 126×60. 이미지 중앙에 글자·윷가락·숫자는 없다.
- 인벤토리 패널 9-slice 14px, 아이템 칸 4px. 배너 9-slice 좌/우 17px, 위/아래 6px.
- 버튼 선택·리롤·잠금·해제는 동작 아이콘만 포함한다. 글자는 코드가 얹어야 한다.
- 조합: 페어/투페어 g1, 트리플/스트레이트 g2, 포카드/조커 포함 g3의 기본 연결. 등급은 코드에서 재지정 가능하다.
- 슬롯 창의 실측 좌표는 manifest의 reel_windows_native를 따른다. 모든 좌표는 왼쪽 위 기준이다.
- 정적 리뷰 시트는 코드 글자의 위치 예시만 제공한다. 게임의 실제 폰트·좌표·스케일 검증은 사용자에게 맡긴다.

## 수치

- 최종 PNG 65개, 총 141프레임.
- 팔레트 밖 픽셀 0개, 반투명 픽셀 0개.
- 알파는 0/255만 사용한다. 원화는 이 집계에서 제외한다.

## 불확실점

- 9-slice 모서리는 제안값이다. 실제 게임에서 글자·윷 아이콘과 겹치는지 사용자가 확인해야 한다.
- 126x60 compact 카드의 제안 안전영역 높이는 16px뿐이다. 이름·아이콘·숫자 동시 배치는 통합 담당자가 조정해야 한다.
- 슬롯 몸체는 162x52 원본을 3배 표시해 486x156이다. 지정 488px 영역 안에 좌우 1px 여백이 남는다. 릴은 21x32 원본으로 63x96이다.
- 미니 버튼은 19x9 원본을 3배 표시해 57x27이다. 버튼 글자는 포함하지 않으며 코드 오버레이가 필요하다.
- 조합 6종은 3등급 바탕을 공유한다. 조합 이름 글자는 없으며 O/X만 예외적으로 이미지에 포함했다.
- 모델 프레임의 실제 재생, 마지막-첫 프레임 연결, 텍스트 가독성, 9-slice 통합은 실행 확인하지 않았다.
- 원화는 팔레트/반투명 제한 전 자료이며 raw_sources에 별도 구분한다. 수치 집계 대상은 assets의 최종 PNG뿐이다.

## 사용자 확인 항목

- 각 스트립을 manifest의 제안 FPS로 재생하고 정렬·루프 연결을 확인한다.
- 카드 126×122/126×60과 버튼 57×27에서 실제 코드 글자의 겹침을 확인한다.
- 슬롯 영역 488×156에서 창·O/X·잠금·레버 위치를 확인한다.
- 테스트·게임 실행·빌드·Git 커밋은 수행하지 않았다.

원화는 재현을 위한 보존 자료다. 임시·더미 파일은 만들지 않았으며 삭제 작업은 수행하지 않았다.
