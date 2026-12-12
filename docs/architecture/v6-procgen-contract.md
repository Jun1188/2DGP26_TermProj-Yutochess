# 윷토체스 v6 시드 매치 연동 계약

Stage 3B · [설계](../review/astra63-procgen-moonshot-2026-12-12.md) · [기존 v6 계약](v6-contract.md)

## 새 런과 회차

```python
import procgen_v6
from engine import Game

game = Game(v6=True, seed=0x00A63F12)
game.start(prepare=True, select_rounds=True, seeded_match=True)
view = procgen_v6.match_view(game)
```

- 새 v6 런은 인덱스를 생략하면 자동 생성한다. 특정 장면을 여는 `start(round_index=...)`는 0도 고정 맵이다. 1막의 특정 시드 판을 열려면 `seeded_match=True`를 명시한다. 연습, 정식 2·3막, 진행 중 `enable_v6()`, 구형 데이터, `v6=False`는 생성하지 않는다.
- 같은 시드는 같은 초기 인자로 `start(seed=view['match_seed'], ...)`를 다시 호출한다. 새 시드는 다른 정수를 전달한다. 시드는 하위 32비트이고 회차는 0부터 다시 시작한다. 시작 유닛은 출전 전 `units_v6.choose_starter`로 선택한다.
- 데모 1-3 정산 후 `DEMO_END`에서만 `continue_infinite()`를 호출한다. 이후 1-3은 `claim_reward`에서 회차가 오른다. 상점은 다음 계획을 보여 주고 이전 정산의 초과점을 쓴다. 조건 변경·소환·미리보기는 계획을 다시 뽑지 않는다.
- `generate_match(match_seed, act_index, catalog=game.data, maps_dir=...)`는 TOML 골격을 읽는다. 버전·카탈로그·시드·회차가 같으면 계획 해시가 같다. 플레이 중 전투 결과와 실제 증원 칸은 행동에 따라 달라진다. 대체 세트까지 실패하면 `ValueError` 사유를 표시하고 `seeded_match=False`로 기본 판을 열 수 있다.

## HUD가 읽을 값

`match_view(game)`는 매치가 없으면 `None`, 있으면 상태와 분리된 사본을 반환한다. 잠긴 행도 읽을 수 있다. 조회로 난수·시계·사건을 소비하지 않는다.

| 필드 | 의미 |
| --- | --- |
| `match_seed, seed_hex, act_index, plan_hash` | 정수 시드, 대문자 8자리 표시 문자열, 데모 0 또는 무한 회차, SHA-256 |
| `current_rid, rounds` | 현재 판 ID와 R1→R3 순서의 세 행. 상점은 다음 판을 가리키고 데모 종료 때는 현재 판이 없다. |
| `opening_hint` | R1 첫 도로 1번에 멈췄을 때 1번부터 샘까지의 노드열. 그 외에는 `None`. |
| 행의 `rid, role, current, done, locked` | 맵 ID, 1~3, 현재·완료·잠김. 실제 출전 가능 여부와 목표는 `round_cards()`에서 확인한다. |
| `trait_id, name, badge, effect, uses_left` | 특성 ID, 한글 이름, 짧은 배지, 상세 효과, 남은 횟수. 횟수 제한이 없으면 `None`. 맞장단은 전투마다 갱신한다. |
| `drops, routes, pressure` | 공개 예정품과 위치·출처·등급·회복·피해, 경로 증거, 배치 압박 점수. `routes.inner / outer`는 R2·R3에서 5→J, `finish / safe`는 0→G이다. |
| `pair` | 맞장단에서 보유한 대표·습득 기술의 공통 `uid, action, hand` 한 쌍. 없으면 `None`. |

실제 착지·소비는 `loot_skills.drops_view(game)`, 이동은 `game.destinations()`, 증원은 `waves_v6.wave_view(game)['upcoming']`을 사용한다. `warned`가 참인 칸만 예고로 강조한다. 점유로 밀리면 `node`가 비거나 `remaining`이 늘 수 있다. 길잡이는 `units_v6.bet_preview(game, target, mode)`와 결제·실제 투척에 같은 모드를 전달한다. `estimated`가 참이면 빈 슬롯을 50%로 가정한 예상치다. 확정 적중은 `guide_result.hit`, 착지는 `roll_detail.guide_landed`로 구분한다.

## 내부 상태와 데이터

- `state['v6']['match']`의 `plan`은 읽기 전용이다. `version, catalog_hash, match_seed, act_index, plan_hash, rounds, fallback, rejected`를 담는다. `rounds`의 실물 속성과 후보 순열은 HUD에 직접 노출하지 않는다.
- 같은 객체의 `act_index`는 `demo_cycle`과 같고 `active`는 출전 중 0~2, 그 외에는 `None`이다. `uses`는 해당 판 사용 기록이다. 전투 한도는 전투 상태, 할인권은 `v6.summon.discount`, 증원 예약은 `v6.wave`에서 관리한다.
- `roundTraitsV6[]`의 `id, name, roles, hook, params, badge, effect, requires, pressure`는 특성 키, 이름, 허용 판 번호, 적용 시점, 수치, 배지, 설명, 출처별 고정품 [등급, ID], 추가 압박이다. 기존 마스터의 `roundTraitId`와 별개다. `procgenV6`는 버전·시도 상한·유사도·거리·압박·증원 한도를 정한다.
