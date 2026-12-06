# 윷토체스 코인 v6 검토

[리뷰 시트 PNG](coin-v6-sheet.png) · [매니페스트](../detailed-design/assets/pixel-v2/manifest-coin-v6.json) · [후처리 스크립트](process-coin-v6.py)

[규칙 v5](../rules-v5.md)의 코인 면, 금색 보너스 상자, 레버 선택 버튼, 상점 물건을 PNG 18종으로 정리했습니다. [덱 뒷면](../../run-test/assets/yut-card-back.png)의 청록·민트·금색과 매듭을 기준으로 삼았습니다. 리뷰 시트는 최근접 보간으로 확대했습니다.

## 납품 파일

| 파일 | 원본 크기 | 사용 |
|---|---:|---|
| [coin-v6-face.png](../detailed-design/assets/pixel-v2/coin-v6-face.png) | 14×14 | 카드 v5 O/X와 함께 투척 결과 표시 |
| [coin-v6-reel.png](../detailed-design/assets/pixel-v2/coin-v6-reel.png) | 32×32 | 릴 결과가 코인일 때 표시 |
| [coin-v6-reel-stop.png](../detailed-design/assets/pixel-v2/coin-v6-reel-stop.png) | 264×40 | 44×40 셀 6장, 16fps, 1회 |
| [coin-v6-spin.png](../detailed-design/assets/pixel-v2/coin-v6-spin.png) | 96×12 | 12×12 셀 8장, 16fps, 반복 |
| [coin-v6-spin-big.png](../detailed-design/assets/pixel-v2/coin-v6-spin-big.png) | 192×24 | 24×24 셀 8장, 16fps, 반복 |
| [bonus-v6-box.png](../detailed-design/assets/pixel-v2/bonus-v6-box.png) | 48×24 | 평소, 기본 ×1 |
| [bonus-v6-box-hot.png](../detailed-design/assets/pixel-v2/bonus-v6-box-hot.png) | 48×24 | 보너스 배율이 있음 |
| [bonus-v6-box-jackpot.png](../detailed-design/assets/pixel-v2/bonus-v6-box-jackpot.png) | 48×24 | 코인 4개, 잭팟 |
| [btn-v6-throw-all.png](../detailed-design/assets/pixel-v2/btn-v6-throw-all.png), [btn-v6-throw-all-hover.png](../detailed-design/assets/pixel-v2/btn-v6-throw-all-hover.png) | 각 52×26 | [한번에 던지기] 기본·가리킴 |
| [btn-v6-throw-one.png](../detailed-design/assets/pixel-v2/btn-v6-throw-one.png), [btn-v6-throw-one-hover.png](../detailed-design/assets/pixel-v2/btn-v6-throw-one-hover.png) | 각 52×26 | [하나씩 던지기] 기본·가리킴 |
| [item-v6-clover.png](../detailed-design/assets/pixel-v2/item-v6-clover.png) | 24×24 | 네잎클로버 |
| [item-v6-gold-coin.png](../detailed-design/assets/pixel-v2/item-v6-gold-coin.png) | 24×24 | 황금 엽전 |
| [item-v6-pouch.png](../detailed-design/assets/pixel-v2/item-v6-pouch.png) | 24×24 | 복주머니 |
| [item-v6-twin-coin.png](../detailed-design/assets/pixel-v2/item-v6-twin-coin.png) | 24×24 | 쌍엽전 부적 |
| [coin-v6-danger.png](../detailed-design/assets/pixel-v2/coin-v6-danger.png) | 20×16 | 코인 3개일 때 게임마스터 경고 |
| [coin-v6-jackpot-banner.png](../detailed-design/assets/pixel-v2/coin-v6-jackpot-banner.png) | 128×34 | 잭팟 명패 |

## 배치와 재생

- 보너스 상자의 9-slice 모서리는 6px입니다. 기존 `scoremorph-v5x` 상자들의 56×60px 캔버스에서 실제 색 면은 48×24px입니다. 리뷰 시트는 그 부분을 잘라 보너스 상자와 같은 배율로 배치했습니다. B 비교에는 기존 청록 상자를 사용했습니다.
- 버튼의 9-slice 모서리는 7px입니다. 같은 좌표에서 기본·가리킴 상태를 바꿀 수 있게 투명 외곽을 정렬했습니다. 배율, 버튼 이름, 명패의 ‘잭팟’은 시트에 합성했습니다. PNG 내 글자 영역은 매니페스트의 `text_area`에 있습니다.
- 애니메이션 프레임은 왼쪽에서 오른쪽 순서입니다. 릴 정지 셀에 정지 코인이 포함됩니다. 44×40 셀 중심을 32×32 릴 코인 중심에 맞춰 교체하면 위치가 이어집니다. 분출 코인의 프레임 중심은 각 셀의 가운데입니다.
- 규칙 v5는 하나씩 던지기와 윷 한 개만 다시 던지는 경우에 코인을 허용합니다. 코인 3개에는 붉은 경고를, 4개에는 잭팟 상자·명패·큰 분출 코인을 사용합니다. 박스의 상승과 복귀, 득점량별 입자 수, 소리 시점은 게임에서 정합니다.

## 제작 기록

내장 ImageGen으로 원화 18개를 생성했습니다. PNG 원화마다 생성 프롬프트, 캐시 파일명, SHA-256을 매니페스트에 기록했습니다. 스크립트에서 배경을 잘라내고 원본을 고정 팔레트와 이진 알파로 줄였습니다. 점수 상자·버튼의 늘어나는 변을 정렬하고, 원화의 코인 회전과 반짝임을 가로 시트로 조립했습니다. 잭팟 모서리의 민트 원화는 2×2px로 등록했습니다.

스크립트는 저장소 루트에서 매니페스트, 원화가 있는 `--source-dir`, 비어 있는 `--out-root`를 받아 PNG와 매니페스트를 생성합니다. 캐시 ID는 매니페스트에 있습니다. 완성 PNG와 시트는 원화 캐시 없이 열 수 있습니다.

## 사용자 검토

1. 코인 면이 O/X와 함께 놓였을 때 구분되는지 봐 주세요. 릴 코인의 구멍과 정지 반짝임도 확인해 주세요.
2. 기본·보너스·잭팟 상자와 버튼의 기본·가리킴 차이를 봐 주세요. 실제 HUD에서 배율과 버튼 글자 여백을 확인해 주세요.
3. 코인 3개 경고와 4개 명패를 구분할 수 있는지, 상점의 두 엽전 아이콘이 이름 없이도 구분되는지 봐 주세요.
4. 게임 연결 후 릴 정지, 일반·잭팟 분출, 득점량별 입자 수와 소리 타이밍을 확인해 주세요.

현재 [UI 소스](../../run-test/ui_v2.py)는 릴 코인·분출 시트·보너스 상자·하나씩 던지기 버튼의 파일명을 참조합니다. 릴 정지 시트, 붉은 경고, 잭팟 명패와 한번에 던지기 버튼은 별도 연결이 필요합니다. 확인 범위는 이미지와 소스의 파일 참조입니다. 빌드, 게임 실행, 테스트, Git 커밋은 수행하지 않았습니다.

## 중간 산출물

아래 작업 파일은 `%TEMP%/yuto-coin-v6-01a24b98/`에 보존했습니다. 완성 리소스에 필요한 파일은 아닙니다.

| 상대 경로 | 바이트 | 보존 사유 |
|---|---:|---|
| `first/`, `first-review.png` | 34,826 / 133,521 | 첫 시안 비교 |
| `final-stage/`, `final-review.png` | 34,837 / 133,465 | 명패 테두리 수정 전 비교 |
| `delivery/`, `delivery-review.png` | 34,397 / 133,462 | 최종 복사 원본 |
| `generation.json`, `compose-review.ps1` | 22,428 / 7,876 | 생성 목록과 시트 조립 기록 |

ImageGen 캐시의 원화 18개는 총 11,239,219바이트입니다. 원화 해시와 재후처리 근거로 보존했습니다.
