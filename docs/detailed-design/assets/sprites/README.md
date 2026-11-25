# 윷토체스 객체별 스프라이트 시트

## 첫 라운드 UX 스프라이트

현재 공통 JSON의 `*Play.png` 37장은 게임 전용 생성 아트로 제작했다. 두 장의 투명 ImageGen 원본을 윷·덱·칩과 말·칸·몬스터·VFX로 나눠 48×48px 셀에 배치했다. 기존 PNG는 이전 데이터와 기록에서 열 수 있다. 배경 `felt.png`는 프로젝트에서 먼저 생성한 공용 배경을 사용한다.

| 파일 | 행과 프레임 |
| --- | --- |
| `coinPlay`, `coin1Play`~`coin6Play`, `markedPlay`, `jokerPlay`, `gemPlay`, `ironPlay`, `goldPlay`, `starPlay`, `anvilPlay`, `bambooPlay`, `featherPlay` | 앞면 1 · 뒷면 1 · 뒤집기 8 |
| `pawnPlay`, `scoutPlay`, `trailScoutPlay`, `goblinPlay`, `tigerPlay`, `reaperPlay`, `shortcutKeeperPlay`, `finishKeeperPlay` | 대기 · 이동 · 공격 · 피격 · 쓰러짐, 각 8 |
| `wellPlay`, `fortunePlay`, `taxPlay`, `hastePlay`, `thornsPlay` | 대기 1 · 발동 8 |
| `nodePlay`, `deckPlay`, `chipPlay` | 대기 1 |
| `selectPlay`, `impactPlay`, `scorePlay`, `tilePlay`, `warningPlay` | 효과 8 |

원본은 `exec-c32b188b-524e-40be-a0ee-84492419fdbc.png`와 `exec-84cdbeab-0cd2-4a93-a358-db6e95e319b6.png`다. 지시한 요소는 조선 민속 보드게임의 윷 문양과 조커 탈, 먹색·청록·황동 계열, 도깨비·호랑이·수문장, 체력 샘과 축복 칸, 중앙이 빈 경고와 배율 효과다. 이미지 속 숫자·텍스트를 비워 화면 코드에서 렌더링한다. 명암, 이동, 축소, 페이드의 프레임은 생성 원화에서 구성했다.

## 이전 시트 규격

모든 칸은 48×48px이다. 행은 아래 표의 동작 순서이고, 프레임은 왼쪽부터 읽는다. 열 수는 해당 시트에서 가장 긴 동작으로 정한다. 소스 좌표는 행 0을 이미지 위쪽으로 정의한다. 게임은 [공통 데이터](../../game-data.json)의 presentation.sprites에서 파일과 행 번호, 프레임 수를 읽는다.

| 시트 | 위에서 아래 순서와 프레임 수 |
| --- | --- |
| coin.png | 앞면 1 · 뒷면 1 · 뒤집기 8 |
| joker.png | 앞면 1 · 뒷면 1 · 뒤집기 8 |
| pawn.png | 대기 1 · 이동 6 · 공격 6 · 피격 4 · 쓰러짐 6 |
| scout.png | 대기 4 · 이동 6 · 공격 6 · 피격 4 · 쓰러짐 6 |
| goblin.png | 대기 4 · 공격 8 · 피격 4 · 쓰러짐 6 |
| tiger.png | 대기 4 · 공격 8 · 피격 4 · 쓰러짐 6 |
| reaper.png | 대기 4 · 공격 8 · 피격 4 · 쓰러짐 6 |
| shortcutKeeper.png | 대기 4 · 공격 8 · 피격 4 · 쓰러짐 6 |
| finishKeeper.png | 대기 4 · 공격 8 · 피격 4 · 쓰러짐 6 |
| fortune.png | 축복 대기 1 · 발동 6 |
| well.png | 샘 대기 1 · 발동 6 |
| tax.png | 통행세 대기 1 · 발동 6 |
| haste.png | 질주 대기 1 · 발동 6 |
| thorns.png | 가시 보물 대기 1 · 발동 6 |
| node.png | 보드 칸 1 |
| felt.png | 반복 보드 배경 1 |
| deck.png | 덱 뒷면 1 |
| impact.png | 타격 이펙트 8 |
| score.png | 점수 이펙트 8 |
| tile.png | 칸 이펙트 6 |

ImageGen으로 투명 배경의 4×3 원본을 제작했다. 생성 요청은 한국 민속 보드 게임용 16비트 픽셀아트, 먹색·청록·황동 팔레트, 윷코인 앞뒤와 조커, 나무 말, 도깨비·호랑이·수문장, 샘·축복·보드 칸, 타격과 득점 효과였다. 원본을 자르고 같은 픽셀 격자에 맞춘 뒤 변형·이동·투명도 프레임을 구성했다. 배경은 별도의 반복 타일로 제작했다.
