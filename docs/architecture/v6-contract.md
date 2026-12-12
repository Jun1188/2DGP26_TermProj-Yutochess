# v6 코어 연동 계약 (스레드 1 → 스레드 2)

2026-12-11 · 기준 리비전 `f47a0c1` · 설계: [moonshot-v6](../review/moonshot-v6-2026-12-11.md)

이 문서는 화면(`app.py`·`ui_v2.py`·`combat_juice.py`)이 읽는 **상태 필드와 사건 딕셔너리**를 고정한다. 엔진 쪽 이름을 바꿀 때는 이 문서를 먼저 고친다. 코드와 다르면 코드·테스트(`tests/test_v6_units.py`, `tests/test_v6_loot_waves.py`)가 기준이다.

## 1. 켜기와 하위 호환

| 항목 | 내용 |
| --- | --- |
| 켜기 | `Game(v6=True)` 또는 판 시작 뒤 `game.enable_v6()`. 기본값은 꺼짐. |
| 꺼짐일 때 | `state`에 `'v6'` 키가 없고, 엔진 동작·난수열·사건이 v6 이전과 같다(기존 199개 테스트). |
| 켜짐일 때 난수 | 소환·드롭 배치·증원 노드는 `state['v6']['rng']` 별도 난수열. 지도·전투·일반 투척 난수열은 v6 끄기와 같다(길잡이 베팅이 걸린 투척만 다르게 뽑는다). |
| 데이터 | `game-data.json` 최상위 `unitsV6`, `skillsV6`, `lootTablesV6`, `wavesV6`. 기존 키는 바꾸지 않았다. |
| 모듈 | `units_v6.py`(유닛·소환·공방·길잡이), `loot_skills.py`(드롭·가방·기술), `waves_v6.py`(시계·증원·적 의도·갑옷·보스 단계). |

## 2. `state['v6']` 필드

| 필드 | 형식 | 설명 |
| --- | --- | --- |
| `units` | `[unit]` | 보유 유닛 전부. |
| `field` / `bench` | `[uid]` | 출전 2칸·대기 2칸 순서. 출전 순서 = 말 템플릿 순서(`templates[i]['unit_uid']`). |
| `bag` | `[gear]` | 가방 2칸(습득 기술). |
| `pending_loot` | `gear \| None` | 가방이 찼을 때 착지 화면이 고를 물건. `loot_skills.resolve_pending(game, 'equip'\|'replace'\|'leave', unit_uid, bag_index)`. |
| `items` | `[id]` | 소모품: `'jangdanpae'`(장단패), `'silver_ring'`(은가락지). |
| `augment_offer` / `augment_tokens` | `[id]` | 정예·보스 처치 후 2개 선택지 / 고른 무료 각인권. |
| `summon` | dict | `free_used`, `paid`, `budget`(남은 초과점), `codex`(도감 목표), `misses`, `lock`(천장 고정 계열), `history`. |
| `bet` | dict \| None | 길잡이: `target`, `hands`, `weight`, `cost`, `free`, `before`, `after`, `active`(재투척·패 교체 뒤 False). 확정하면 None. |
| `bet_stats` | dict | `tries`, `hits` (적중 횟수/시도 횟수 기록용). |
| `drops` | `[drop]` | 이번 라운드 드롭 노드. 화면은 `loot_skills.drops_view(game)`을 쓴다(착지 전 `attr` 숨김). |
| `wave` | dict | 시계 원본. 화면은 `waves_v6.wave_view(game)`을 쓴다. |
| `events` / `seq` | list / int | v6 사건(최근 40개). 각 사건에 단조 증가 `seq`가 있어 화면은 마지막으로 본 seq 이후만 처리한다. |

**unit**: `uid`(개체, 불변), `archetype_id`(원형, 전직 시 바뀜), `name`, `family`(`jangdan`·`suho`), `rarity`(`common`·`rare`·`epic`), `star`(1~2), `mastery`{skill_id: 0~2}, `signature`(대표 기술 id), `learned`(gear \| None), `augment`(id \| None), `promoted_from`. 그림 경로는 `unitsV6.archetypes[].sprite`(없으면 기존 말 그림으로 대체).

**gear**: `kind`(`skill`·`item`), `skill` 또는 `item`, `name`, `rarity`, `attr`(`echo`·`keen`·`sturdy` \| None), 획득 사건에서는 `where`(`bag`·`items`·`pending`).

**drop**(`drops_view`): `id`, `pos`, `source`(`well` 샘·`thorns` 가시 보물), `rarity`(`common`·`rare`·`epic`·`legendary`), `kind`, `ref`, `name`, `attr`, `attr_hidden`, `revealed`, `consumed`(소비된 칸은 빈 받침으로), `icon`(`v6/drop-*.png`), `beam`(전설만 `v6/v6-legendary-loot-beam.png`).

**wave_view**: `clock`, `spawned`, `upcoming`=[{`node`, `enemy`, `name`, `remaining`(남은 이동 턴)}], `next`(가장 가까운 것 \| None). 보드 테두리 예고에 쓴다.

## 3. 적(`state['guards'][i]['v6']`)

v6 특성이 붙은 적만 `v6` 딕셔너리가 있다. `guard['name']`도 v6 이름으로 바뀐다.

| 필드 | 설명 |
| --- | --- |
| `enemy` | `alleyDokkaebi`(길목 도깨비), `ironJangseung`(철갑 장승), `talmunjigi`(탈문지기). |
| `armor` / `armor_max` | 철갑 겹수. HP 아래 표시. |
| `phase` / `flipped` | 탈문지기 단계(1→2, 단 1회). |
| `footprints` | 길목 도깨비 발자국 노드 2개(추적 경로 앞 칸). |
| `pattern` | 현재 의도 순환. |
| `reinforcement` | 증원으로 들어온 적이면 True. |

라운드 배치(1막): 1-1 길잡이 → 길목 도깨비, 1-2 4번째 이동 뒤 철갑 장승 증원(3번째 이동 뒤 예고), 1-3 완주 수문장 → 탈문지기, 4이동마다 길목 도깨비 증원(최대 2).

## 4. 전투 필드

`state['combat']['intent']`: `kind`, `value`, 그리고 v6 적이면 `icon`, `name`, `v6=True`. 강공이 끊기면 `kind='attack'`, `cancelled`=`'skill'`·`'geol'`·`'defend'`·`'no_mark'`. 경직되면 `kind='rest'`, `staggered=True`.

| `kind` | 아이콘 | 동작 |
| --- | --- | --- |
| `attack` | `intent-attack.png` | 기존 공격. |
| `heavy` | `v6/intent-heavy.png` | 공격 × heavyX. 탈문지기는 북 표식이 있어야 강공(없으면 일반 공격). |
| `aoe` | `v6/intent-aoe.png` | 무리의 모든 말에 같은 피해. 적 strike 사건에 `aoe=True`. |
| `shield` | `v6/intent-shield.png` | 적 방패(`enemy_block`). |
| `summon` | `v6/intent-summon.png` | 다음 이동 뒤 증원 예약(`wave_warning` 사건). |
| `curse` | `v6/intent-curse.png` | 북 표식: 내 말에 표식 +1(`combat['v6']['player_marks']`). 방어하면 지워진다. |
| `rest` | 없음 | 숨 고르기·경직. 피해 0. |

`state['combat']['v6']`: `enemy_marks`(첫채 표식), `player_marks`(북 표식), `cleansed`, `echo`, `eotbak_ready`, `staggered`, `skill_events`(이번 합).

`combat_action()`이 돌려주는 action(전투가 이어질 때, 끝나면 `_end_combat` 결과의 `last_action`)에 v6 키가 더해진다.

| 키 | 설명 |
| --- | --- |
| `skill_events` | 아래 skill_event 목록(발동 순서 = 재생 순서). |
| `armor` | `{before, after, absorbed, broken}` \| None. |
| `fixed_damage` | 표식 폭발 같은 고정 피해(갑옷 무시). 이 타격은 `combat['events']`에 `skill=True` strike로도 들어간다. |
| `boss_phase` | 탈문지기 가면 뒤집기 사건(아래 `boss_phase`)이 이번 합 끝에 일어났으면. |

**skill_event** (스레드 2 이펙트 재생 단위):

```python
dict(skill_id='flame_rite',            # 증강 엇박은 'eotbak', 동료 지원은 None
     name='불꽃 굿', source='signature',  # 'signature' | 'learned' | 'support' | 'augment'
     owner_uid=1,                        # 발동한 유닛 uid
     vfx='vfx-flame-burst',              # vfx-flame-burst | vfx-jade-pierce | vfx-gold-chain | vfx-crimson-cleave | None(지원)
     hitstop_ms=65,                      # 일반 35, 강공·조합 65. 한 합 합계는 90 이하로 이미 잘라 둠
     label='불꽃 굿 · 삼연',              # 화면 글자(조합이면 ' · 조합 이름')
     combo='triad',                      # royal | square | triad | twinUpper | None
     delta={'damage': 12})               # damage·block·shield·allyShield·heal·mark·detonate·armorBreak(수치), cancelHeavy·cleanse·stagger·echo(True), cleansedBonus(dict)
```

처리 순서: 꽝 방지 → 윷·숫자 확정 → 공격/방어 → 주인 대표 기술 → 주인 습득 기술 → 엇박 → 업힌 동료 지원 → 적 의도 반응. 확정 꽝이면 빈 목록. 조합 강화는 기술마다 1회.

## 5. 이동 생성기 사건(`move_steps` 등이 yield)

v6가 켜졌을 때만 새 `type`이 나온다. 모두 `title`, `delta=0`, `pos`를 갖는다.

| type | 시점 | 추가 키 |
| --- | --- | --- |
| `loot` | 드롭 칸 착지(완주 칸 제외, 1회) | `drop_id`, `source`, `rarity`, `gear`, `where`, `icon`, `beam`, `seq` |
| `wave_warning` | 이동 확정 뒤 증원 1턴 전 | `node`, `enemy`, `name`, `remaining`, `seq` |
| `wave_spawn` | 이동 확정 뒤 증원 진입 | `node`, `enemy`, `name`, `guard_id`, `seq` |

## 6. `state['v6']['events']` 사건 종류

생성기로 나오지 않는 사건(상점·전투 중)은 여기에만 쌓인다. 공통 키 `type`, `seq`.

| type | 키 |
| --- | --- |
| `summon` | `uid`, `archetype_id`, `rarity`, `family`, `free`, `cost`, `pity`(새로 얻은 고정 계열 \| None) |
| `workshop` | `op`(`sacrifice`·`merge`·`promote`·`imprint`)와 연산별 키 |
| `guide` / `guide_result` | 길잡이 걸기(`target`, `cost`, `free`, `before`, `after`) / 확정 결과(`hit`, `hand`) |
| `loot` | 위 5절과 같음. 적 처치 드롭이면 `from_enemy` |
| `augment_offer` | `options`(증강 id 2개) |
| `wave_warning` / `wave_spawn` | 위 5절과 같음. summon 의도 예고면 `summoned_by` |
| `mark` / `mark_cleared` | 북 표식 생김(`marks`) / 방어로 지움 |
| `heavy_broken` | `reason`(`skill`·`geol`·`defend`) |
| `armor` | `before`, `after`, `absorbed`, `broken` |
| `boss_phase` | `phase=2`, `candidates`(두 길 후보 노드), `node`(예고된 쪽), `enemy` |
| `skill` | 되울림 회복 등 전투 밖 기술 알림(`skill_id`, `label`) |

## 7. 화면이 부를 함수

| 화면 | 함수 | 돌려주는 값 |
| --- | --- | --- |
| 시작 | `units_v6.choose_starter(game, 'jangdan_kkun'\|'jangseung_jigi')` | bool |
| 이동 전 | `units_v6.bet_preview(game, pos)` → `bet_target_tile(game, pos)` | `reachable`, `hands`, `before`, `after`, `cost`, `free`, `pool`, `pool_after`, `affordable` (+`ok`, `reason`: `unreachable`·`score`·`phase`) |
| 상점 소환 | `summon_cost`, `summon_odds(game, codex_target, use_jangdanpae, use_silver_ring)`, `set_codex_target`, `summon_unit(game, replace_uid, ...)` | `summon_unit`: `ok`, `reason`(`need_replace`·`budget`·`closed`·`last_field`…), `unit`, `rarity`, `family`, `cost`, `free`, `slot`, `replaced`, `pity`, `budget` |
| 상점 공방 | `sacrifice_unit`, `merge_preview`/`merge_units`, `promote_options`/`promote_unit`, `pick_augment`, `imprint_augment(…, confirm)`, `swap_slot`, `buy_jangdanpae` | `ok`와 결과. 증강 교체는 먼저 `needs_confirm=True, lost, lost_name`을 돌려준다. |
| 가방 | `loot_skills.equip_from_bag`, `resolve_pending` | bool |
| 보드 | `loot_skills.drops_view`, `waves_v6.wave_view`, `guard['v6']['footprints']` | 위 2절 |

## 8. 수치(시제품 시작값, 미검증)

소환 70/25/5%·계열 50/50, 무료 1회 → 40점 → 80점 → 마감. 길잡이 10점·가중치 ×2. 장단패 2냥, 은가락지 일반 → 희귀 15%p. 제물 1냥(숙련 최대 2), 합성 2냥(최대 2성, 성급당 HP·공격 ×1.35), 전직 무료. 표식당 공격 +2. 철갑 2겹·겹당 흡수 6. 탈문지기 HP 50%에서 1회 전환. 웨이브 4이동·예고 1턴 전·라운드당 최대 3기. 조정은 `game-data.json` 두 사본을 함께 고친다.
