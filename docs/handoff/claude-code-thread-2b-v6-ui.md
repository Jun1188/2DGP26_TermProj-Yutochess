# [Claude Code 스레드 2-B] v6 인터랙션 UI 전면 통합 (상점 육성/소환 · 길잡이 저격 · 드롭 장착 · 웨이브 HUD)

- **배정 주체**: Neon (오케스트레이터)
- **담당 모델**: Claude Code (Opus 5.5 High)
- **작업 디렉터리**: `C:\Users\변준영\바탕 화면\college\2d-GameProgramming\2DGP_2026_Term-Proj-2024184011`
- **필독 문서**:
  - `docs/architecture/v6-contract.md` (스레드 1이 확정한 정확한 API·필드·사건 계약서)
  - `docs/handoff-codex-2026-12-07.md` (UI/UX 원칙: 18px 이상 한글, `'..'` 잘림 금지, 클릭 조작, 튜토리얼 구멍 비겹침)
  - `run-test/app.py`, `run-test/ui_v2.py`, `run-test/combat_juice.py`, `run-test/ui_review_scenes.py`, `run-test/layout.py`

## 1. 절대 규칙
1. **게임 창(`main.py`)을 띄우지 않는다.** 검증은 `python run-test/precheck.py` (헤드리스 SDL)로만 수행한다.
2. **UTF-8 BOM (`\xef\xbb\xbf`) + LF 줄바꿈**을 모든 수정/신규 파일에 유지한다.
3. **글자 `'..'` 잘림 금지** (`test_no_text_is_clipped_with_ellipsis_in_any_scene`), **18px 이상 한글**, **클릭 조작(키 표기 금지)**.
4. **파일 소유 경계 (코어 엔진 건드리지 말 것)**:
   - 이 스레드 소유: `run-test/app.py`, `run-test/ui_v2.py`, `run-test/ui_review_scenes.py`, `run-test/tests/test_v6_ui_flow.py` (필요 시 `run-test/combat_juice.py`)
   - 건드리지 말 것: `run-test/engine.py`, `run-test/units_v6.py`, `run-test/loot_skills.py`, `run-test/waves_v6.py`, `game-data.json`

## 2. 구현 범위

### A. `v6-contract.md` 계약 100% 정렬 & 앱 v6 활성화
1. `app.py`에서 새 판 시작 시 `Game(v6=True)` (또는 `enable_v6()`)로 v6를 켠다. (기존 `test_screen_flow.py` 등이 깨지지 않도록 하위 호환 유지!)
2. `app.py` 이동 사건 소비 루프에서 v6 신규 사건 `loot`, `wave_warning`, `wave_spawn`을 처리해 알림/팝업/드롭 대기 UI를 띄운다.
3. `ui_v2.py`의 `tile_drops`, `summon`, `wave_view`, `armor`, `archetype_id` 읽기를 `v6-contract.md`의 실제 함수·키(`loot_skills.drops_view(game)`, `waves_v6.wave_view(game)`, `state['v6']['units']`, `guard['v6']['armor']`, `guard['v6']['footprints']`)에 정확히 맞춘다.

### B. 상점 v6 유닛 소환 & 공방 클릭 UI (`ui_v2.py`, `app.py`)
1. 상점 화면에 기존 윷가락/부적 구매와 함께 v6 유닛 패널/탭(또는 구역)을 클릭으로 조작할 수 있게 연결한다:
   - **유닛 소환**: `v6-summon-slot-frame.png` 활용, 남은 초과점 예산(`summon['budget']`), 현재 비용(무료 → 40점 → 80점 → 마감), 도감 목표 지정(`set_codex_target`), `장단패`(2냥 구매/사용)·`은가락지` 토글, `summon_odds` 확률 표시, `[유닛 소환]`(`summon_unit`), 빈자리 부족 시 교체 대상 선택(`need_replace`).
   - **공방 육성 4종** (유닛 카드 선택 후 실행):
     - `[제물 강화]` (`sacrifice_unit`, 마지막 출전 유닛 제외, 소멸/숙련 +1 안내)
     - `[합성]` (`merge_preview` → `merge_units`, 동일 원형·성급 2명, 2성 승급 및 남길 특성 선택/소멸 목록 표시)
     - `[분기 전직]` (`promote_options` → `promote_unit`, 2갈래 무료 전직 선택)
     - `[증강 각인]` (`offer_augments`/`augment_tokens` → `pick_augment` → `imprint_augment`, 교체 시 기존 효과 소멸 확인)
     - `[출전/대기 교체]` (`swap_slot`)
   - 히어로 3종(`unit-dokkaebi-warlord.png`, `unit-flame-shaman.png`, `unit-jade-tiger.png`) 및 `haetae_guard` 폴백 스프라이트 연결.

### C. 보드 길잡이 칸 저격(확률 조작) 클릭 UI
1. 이동 선택 단계(`SELECT`)에서 보드 칸 또는 도착 후보를 클릭해 목표 칸을 지정하면 `units_v6.bet_preview(game, pos)`를 조회해 조작 전/후 적중률(%), 비용(10점 또는 점지 무료), 잔액을 표시하고 `[길잡이 베팅]` 버튼으로 `units_v6.bet_target_tile(game, pos)`를 실행한다.

### D. 루팅슈터 드롭템·스킬 장착 UI & 웨이브/갑옷 HUD
1. 착지 시 가방이 가득 차 `state['v6']['pending_loot']`가 생기면 `[장착 / 교체 / 포기]` 클릭 팝업/패널을 띄워 `loot_skills.resolve_pending`을 호출한다. 가방 2칸 클릭 장착(`equip_from_bag`)도 지원.
2. 유닛별 대표 기술·습득 기술 이름과 발동 족보를 잘림 없이 표시한다.
3. 보드 테두리/상단에 `waves_v6.wave_view(game)` 기반 다음 증원 노드·남은 이동 턴 예고를, 전투 적 HP 아래에 `guard['v6']['armor']` 갑옷 겹을 그린다.
4. `ui_review_scenes.py`에 v6 상점 육성/소환 및 드롭 장착 검토 장면(필요 시 파생 장면)을 추가하고, `run-test/tests/test_v6_ui_flow.py`를 작성해 클릭 흐름·장착·길잡이·상점 소환/육성을 검증한다.

## 3. 완료 기준
- `python run-test/precheck.py` 전체 통과 (실패 0, 오류 0, 정적 문제 0, `'..'` 잘림 0).
- `python run-test/edge_sim.py 30` 문제 0건.
- 모든 수정/신규 파일 UTF-8 BOM + LF 확인.
