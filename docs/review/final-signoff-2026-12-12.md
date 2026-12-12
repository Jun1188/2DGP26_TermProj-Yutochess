# 윷토체스 v6 · 3라운드 시드 절차생성 최종 사인오프 (2026-12-12)

- **기준 문서**: [astra63-full-loop-audit-2026-12-12.md](astra63-full-loop-audit-2026-12-12.md), [v6-procgen-contract.md](../architecture/v6-procgen-contract.md)
- **검토 기준**: `.agents/skills/ux-review/SKILL.md`
- **최종 판정 (정적·헤드리스 범위)**: **APPROVED (단, 실제 게임 창 실행 화면은 `NOT ASSESSED`)**
  - 치명 이슈 0건 남음 (B01~B09, U01~U05 전 항목 코드·회귀 테스트 반영)
  - 게임 창(`main.py`) 직접 플레이·타격감·소리·픽셀아트 미적 판단은 사용자 확인 항목(`NOT ASSESSED`)

## 1. Astra 6.3 감사 이슈 해결 대조표

| ID | 심각도 | 해결 근거 |
| --- | --- | --- |
| B01 | [치명] | `run-test/app.py`: `begin_loading(basic_board=False)`·`load_error` 복구 및 `'기본 판으로 시작'` 버튼(`seeded_match=False`) 제공. |
| B02 | [높음] | `run-test/engine.py:86-102,2535-2560`: `continue_infinite()`/`claim_reward()`에서 `procgen.prepare()`를 먼저 성공시킨 뒤 회차·냥·총점·단계를 원자적으로 반영. |
| B03 | [높음] | `run-test/engine.py:2952-2956` 및 `run-test/ui_v2.py:437-441`: v6에서 `buy_piece()` 차감 전 차단, 상점 `'유닛 영입'`을 유닛 공방 탭으로 연결. |
| B04 | [높음] | `run-test/app.py:5206-5208`: 공방 탭(`tab != 'goods'`)에서 숫자키 1~8 입력 차단 (`test_workshop_and_pending_loot_block_background_number_keys`). |
| B05 | [높음] | `run-test/app.py:5183,5199-5205`: `pending_loot` 열림 시 `loot_buttons` 전용 포커스 목록과 배경 단축키 차단 (`test_workshop_and_pending_loot_block_background_number_keys`). |
| B06 | [높음] | `run-test/units_v6.py:717-720` 및 `run-test/app.py:2310-2313`: 유효 길잡이 베팅 중 말 변경 차단 및 `group_id`·`origin` 일치 검증. |
| B07 | [높음] | `run-test/app.py:1074-1076,4225-4247` 및 `run-test/ui_v2.py` `v6_guide_bar`: 투척 모드(`all`/`one`) 공유 + `estimated=True` 시 `'예상 '` 표기 (`test_starter_choice_and_match_view_hud_in_seeded_match`). |
| B08 | [높음] | `run-test/engine.py:1884-1886` 및 `run-test/waves_v6.py:386`: 실제 공격/강공/광역이 막힌 양만 `blocked`에 기록. |
| B09 | [보통] | `run-test/ui_review_scenes.py`: `19b-v6-guide-active`에서 `queue` 사용 시 `warned_at` 설정으로 실제 경고 완료 상태 검증. |
| U01 | [높음] | `run-test/app.py` `v6_choose_starter` + `run-test/ui_v2.py` `rounds()`: 첫 라운드(완료 0·무한 아님)에 무료 시작 유닛 2종(`장단꾼`·`장승지기`) 선택 UI (`test_starter_choice_and_match_view_hud_in_seeded_match`). |
| U02 | [높음] | `run-test/ui_v2.py` `rounds()`/`shop()`/`v6_trait_badge()`: `procgen_v6.match_view(g)` 조회로 `seed_hex` 8자리·`act_index`·카드별 고유 특성 배지/드롭 예고·상점 다음 판 예고·플레이 배지/잔여 횟수·클릭 시 효과 펼침 연동. |
| U03 | [높음] | `run-test/ui_v2.py` `v6_board_overlays()` + `test_unwarned_queue_wave_is_not_highlighted`: `upcoming` 중 `warned=True` & `node`가 있는 칸만 강조. |
| U04 | [보통] | `run-test/app.py:4124` `v6_merge_keep()`: 합성 시 한쪽만 증강 보유하면 해당 유닛을 기본 선택. |
| U05 | [보통] | `run-test/app.py:1371-1376`: 광역(`aoe`) 피격 예약 및 `fixed_damage` 분리 팝업. |

## 2. 검증 결과

- 헤드리스 검증: `precheck.py` (검토 장면 64개 · 정적 문제 0건 · `'..'` 잘림 0건 · 테스트 305개 통과) 및 `edge_sim.py 30` (문제 0건).
- 절차생성: 100시드·300라운드 BFS/0-1 BFS 소프트락 0건, 3라운드 연속 중복 특성 0건, 대체 배치 사용 0건.
- 데이터 동기화: `run-test/game-data.json` == `docs/detailed-design/game-data.json` 바이트 동일.

## 3. 미실행·사용자 확인 항목 (`NOT ASSESSED`)

1. 실제 Pico2D 게임 창(`main.py`)에서의 프레임레이트·레이아웃·18px 가독성 체감.
2. 전투 HP Damage Trail 잔상(70ms 유지 + 260ms 로그 스플라인)·히트스탑(35/65/90ms)·소리 피드백.
3. 24종 v6 픽셀아트 리소스의 미적 품질 판단(사용자 몫).
4. 첫 라운드 시작 유닛 선택 → 1-1 → 상점 공방 → 1-2 웨이브 → 1-3 관문 보스 → 무한 모드 실전 완주.
