# [Claude Code 스레드 1] 윷토체스 v6 코어 아키텍처 · 엔진 구현 (중간관리자 포함)

- **배정 주체**: Neon (오케스트레이터)
- **담당 모델**: Claude Code (Opus 5.5) — 코어 아키텍처·엔진 구현 + 필요 시 `codex_run` MCP(`gpt-6.1-sol` / `gpt-6.2-sol`)로 데이터 표·테스트 초안 분배
- **작업 디렉터리**: `C:\Users\변준영\바탕 화면\college\2d-GameProgramming\2DGP_2026_Term-Proj-2024184011`
- **필독 문서**:
  - `docs/handoff-codex-2026-12-07.md` (현재 규칙·코드 지도·제약)
  - `docs/review/moonshot-v6-2026-12-11.md` (채택된 v6 1막 설계안 및 수치 초안)
  - `run-test/engine.py`, `run-test/game-data.json`

## 1. 절대 규칙
1. **게임 창(`main.py`)을 띄우지 않는다.** 검증은 `python run-test/precheck.py`와 `python run-test/edge_sim.py 30`만 실행한다.
2. **UTF-8 BOM (`\xef\xbb\xbf`) + LF 줄바꿈**을 모든 신규/수정 텍스트 파일에 유지한다.
3. **`run-test/game-data.json`과 `docs/detailed-design/game-data.json`은 바이트 단위로 항상 동일하게 유지한다.**
4. **기존 199개 테스트가 100% 통과하도록 하위 호환을 지킨다.** 새 v6 시스템은 독립 모듈로 분리하고, 기존 `engine.py`의 기본 동작을 깨지 않으면서 연동 훅을 추가한다.
5. **파일 소유 경계 (스레드 2와 충돌 금지)**:
   - 이 스레드 소유: `run-test/units_v6.py`, `run-test/loot_skills.py`, `run-test/waves_v6.py`, `run-test/engine.py`, `run-test/game-data.json`, `docs/detailed-design/game-data.json`, `run-test/tests/test_v6_units.py`, `run-test/tests/test_v6_loot_waves.py`
   - 건드리지 말 것(스레드 2 소유): `run-test/combat_juice.py`, `run-test/ui_v2.py`, `run-test/app.py` (단, 스레드 2가 읽을 명확한 상태 필드·이벤트 딕셔너리 계약은 `engine.py`와 `docs/architecture/v6-contract.md`에 고정할 것)

## 2. 구현 범위 (한국 전통 나전칠기 윷놀이 v6 독자 코어 시스템)

### A. `run-test/units_v6.py` — 점수 소비 슬롯 소환 · 상점 육성 · 슬롯 확률 조작
1. **등급별 유닛 소환 슬롯**:
   - 1막 기준 3등급(`common` 70%, `rare` 25%, `epic` 5%) × 2계열(`jangdan` 장단, `suho` 수호) + 도감 지정.
   - 라운드 정산 초과점 소비로 소환(1회 40점, 2회 80점, 첫 체험 1회 무료). 출전 2명·대기 2명 상한, 빈자리 없을 시 교체 대상 지정.
   - 원형 ID(`archetype_id`)와 개체 ID(`uid`)를 분리해 합성/제물 후 스킬 귀속이 꼬이지 않게 설계.
2. **상점 육성 4종**:
   - **제물 강화 (`sacrifice_unit`)**: 다른 유닛 1명 + 1냥 → 주력 유닛 지정 스킬 숙련 +1 (최대 2), 재료 장비 가방 반환, 마지막 출전 유닛 제물 방지.
   - **합성 (`merge_units`)**: 동일 원형·동일 성급 2명 + 2냥 → 확정 승급(2성), 귀속 증강특성 선택(나머지 소멸 목록 반환).
   - **분기형 전직 (`promote_unit`)**: 2성 또는 숙련 2 도달 시 2갈래 무료 전직 (예: 장단꾼 → 소고잡이 / 상쇠, 장승지기 → 돌장승 / 서낭지기; 추가 히어로 원형 `dokkaebi_warlord`, `flame_shaman`, `jade_tiger` 지원).
   - **증강특성 부여 (`imprint_augment`)**: 유닛당 1칸, 교체 시 기존 효과 소멸 예고 데이터 반환.
3. **슬롯 확률 조작 (RNG 제어)**:
   - **길잡이 점수 베팅 (`bet_target_tile`)**: 이동 전 보유점 10점 소모 → 선택한 목표 칸에 도달하는 윷 결과 가중치 ×2 (기존 `conditional_outcomes` 조건부 분포 위에 일반 결과만 재배분, 꽝·잭팟 전체 확률 불변, 불가능한 족보 0% 유지).
   - **상점 아이템 `장단패`**(계열 릴 고정), **칸 드롭 `은가락지`**(일반→희귀 +15%p), **증강 `점지`**(라운드 첫 길잡이 무료), **소환 천장**(동일 목표 2연속 불발 시 다음 유료 소환 계열 고정권).
   - 점수 차감은 기존 `spend_rethrow_score`와 동일한 정산 경계(`before_carry`/`before_score` 동기화)를 준수한다.

### B. `run-test/loot_skills.py` — 루팅슈터 칸 드롭템 · 윷 족보×스킬 조합 전투
1. **보드 칸 드롭템 & 스킬**:
   - 라운드 시작 시 지도에 희귀도(`common`/`rare`/`epic`/`legendary`) 드롭 노드 배치(샘=방울 계열, 가시 보물=은가락지·공격 기술 계열), 1회 방문 소비.
   - 유닛당 대표 기술 1 + 습득 기술 1, 가방 2칸(가득 차면 장착/교체/포기 선택).
2. **윷 족보 × 스킬 조합 발동**:
   - 전투 1합 처리 순서: 꽝 방지 → 윷·숫자 확정 → 공격/방어 선택 → 주인 대표·습득 기술 → 업힌 동료 지원 → 적 의도.
   - 조합 족보(삼연·사방 일치·로얄 스트레이트 등)는 기본 기술을 1회 강화(무한 연쇄/복사 금지, 확정 꽝에는 도 기술 미발동).
   - 발동 시 스레드 2(UI)가 전용 이펙트를 재생할 수 있도록 `skill_events` 리스트 반환 (`skill_id`, `vfx`: `vfx-flame-burst` / `vfx-jade-pierce` / `vfx-gold-chain` / `vfx-crimson-cleave`, `hitstop_ms`, `label`, `delta`).

### C. `run-test/waves_v6.py` — 적 패턴·특성 다양화 + 보스·웨이브 시스템
1. **웨이브 시계**: 이동 확정 1회 = 웨이브 시계 1칸 (전투 합·재투척은 시계 정지). 다음 증원 노드와 남은 이동 턴 예고, 빈 외곽 노드에 최대 1기 증원.
2. **신규 적 특성 & 의도 패턴**:
   - `길목 도깨비`(갈림길 발자국 예고, 처치 시 기술 드롭)
   - `철갑 장승`(갑옷 2겹: 기본 공격 1겹 파괴, 삼연 추가 파괴)
   - 관문 보스 `탈문지기`(북 1타 표식 → 북 2타 강공[걸로 차단 가능] → 숨 고르기 1합; HP 50% 이하 가면 뒤집기 + 증원 예고, 합 종료 후 단 1회 전환).
   - 의도 타입: `attack`, `heavy`, `aoe`, `shield`, `summon`, `curse` (대응 아이콘 `docs/detailed-design/assets/pixel-v2/v6/intent-*.png`).

## 3. 중간관리자 위임 지침 (선택 활용)
- 데이터 JSON 확장(`unitsV6`, `skillsV6`, `wavesV6`, `lootTablesV6`)이나 반복적인 단위 테스트 작성은 `codex_run` MCP(`model: "gpt-6.1-sol"` 또는 `"gpt-6.2-sol"`)에 위임하고, 코어 엔진 설계와 최종 검증은 Claude Code가 직접 수행하라.

## 4. 완료 기준
- `docs/architecture/v6-contract.md` (스레드 2 연동용 이벤트·필드 계약서) 작성.
- 신규 단위 테스트(`test_v6_units.py`, `test_v6_loot_waves.py`) 포함 `python run-test/precheck.py` 전체 통과, `edge_sim.py 30` 0건.
- 모든 수정/신규 파일 UTF-8 BOM + LF 확인, `game-data.json` 두 사본 일치 확인.
