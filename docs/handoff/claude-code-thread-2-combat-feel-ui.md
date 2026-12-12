# [Claude Code 스레드 2] 전투 손맛(HP Damage Trail + 로그함수 스플라인) · 스킬 이펙트 · v6 UI 연동

- **배정 주체**: Neon (오케스트레이터)
- **담당 모델**: Claude Code (Opus 5.5)
- **작업 디렉터리**: `C:\Users\변준영\바탕 화면\college\2d-GameProgramming\2DGP_2026_Term-Proj-2024184011`
- **필독 문서**:
  - `docs/handoff-codex-2026-12-07.md`
  - `docs/review/moonshot-v6-2026-12-11.md` (§4 타격 한 번을 읽을 수 있는 시간)
  - `docs/architecture/v6-contract.md` (스레드 1이 작성한 연동 계약; 아직 없으면 방어적 기본값으로 선행 구현 가능)
  - `run-test/app.py`, `run-test/ui_v2.py`, `run-test/layout.py`

## 1. 절대 규칙
1. **게임 창(`main.py`)을 띄우지 않는다.** 검증은 `python run-test/precheck.py` (헤드리스 SDL)로만 수행한다.
2. **UTF-8 BOM (`\xef\xbb\xbf`) + LF 줄바꿈** 유지.
3. **글자 `'..'` 잘림 금지** (`test_no_text_is_clipped_with_ellipsis_in_any_scene`), **18px 이상 한글**, **클릭 조작(키 표기 금지)**.
4. **파일 소유 경계 (스레드 1과 충돌 금지)**:
   - 이 스레드 소유: `run-test/combat_juice.py`, `run-test/ui_v2.py`, `run-test/app.py`, `run-test/ui_review_scenes.py`, `run-test/tests/test_combat_juice.py`
   - 건드리지 말 것: `run-test/engine.py`, `run-test/units_v6.py`, `run-test/loot_skills.py`, `run-test/waves_v6.py`, `game-data.json`

## 2. 구현 범위

### A. `run-test/combat_juice.py` — 전투 HP Damage Trail + 로그함수 스플라인 엔진
1. **수학 모델**:
   - 피격 즉시 실제 HP 바(`hp_now`)는 새 값으로 잘리고, 이전 HP 위치(`trail_start`)까지 밝은 잔상(`trail_hp`)을 남긴다.
   - `hold_sec = 0.070` (70ms 유지) → `decay_sec = 0.260` (260ms 추적).
   - 정규화 시간 $u \in [0, 1]$에 대해 로그 곡선 $f(u) = \frac{\ln(1 + 7u)}{\ln(8)}$을 기준 노드로 삼고, 노드 $u \in \{0, 0.25, 0.5, 0.75, 1.0\}$를 통과하는 **단조 3차 Hermite 스플라인(Monotone Cubic Hermite Spline, Fritsch-Carlson 또는 양 끝 기울기 0 제약)**으로 보간해 `trail_hp = trail_start - (trail_start - target_hp) * spline(u)`를 계산한다.
   - **불변 조건**: 역주행(증가) 없음, `target_hp` 아래로 언더슈트 없음, $u=0 \Rightarrow 0$, $u=1 \Rightarrow 1$, $u=0.5$에서 약 72% 지점 부근(초반 빠른 낙하 + 끝단 쫀득한 감속).
2. **엣지 케이스 처리**:
   - **연타(다단 피격)**: 현재 진행 중인 `trail_hp`를 새 `trail_start`로 이어 붙이고 홀드 타이머를 리셋.
   - **회복(Heal)**: 잔상을 즉시 끊고(`trail_hp = new_hp`), 회복 하이라이트 타이머를 별도로 켠다.
   - **완전 방어(Shield block)**: HP 잔상 없이 방패 울림(`shield_pulse`)만 트리거.
   - **치명타/처치(0 HP)**: 실제 HP가 0에 먼저 닿고, 기존 `COMBAT_OUTRO`(1.6초) 안에 잔상이 0까지 자연스럽게 수렴.
3. **히트스탑(Hitstop)**:
   - 일반 타격 35ms, 강공·조합 스킬 65ms, 연타 총 정지 90ms 상한.
   - 캐릭터 포즈/흔들림만 멈추고 HP 트레일·입력 상태·적 차례 잠금 시계는 지연시키지 않는다.

### B. `run-test/ui_v2.py` & `run-test/app.py` — 전투 연출 & v6 리소스 연결
1. 전투 화면 아군/적 HP 바에 3단 레이어 렌더링: 배경 → 밝은 잔상(Damage Trail, `#F6EEDC` / `#FDC749`) → 실제 HP 바.
2. `docs/detailed-design/assets/pixel-v2/v6/` 리소스 연결 (파일이 없을 경우 기존 자산으로 안전 폴백):
   - 스킬 이펙트: `vfx-flame-burst.png`, `vfx-jade-pierce.png`, `vfx-gold-chain.png`, `vfx-crimson-cleave.png`
   - 보드 칸 드롭 아이콘: `drop-common.png`, `drop-rare.png`, `drop-epic.png`, `drop-legendary.png`, `v6-legendary-loot-beam.png`
   - 신규 적 의도 아이콘: `intent-heavy.png`, `intent-aoe.png`, `intent-shield.png`, `intent-summon.png`, `intent-curse.png`
   - 히어로 유닛 & 소환 슬롯 프레임: `unit-dokkaebi-warlord.png`, `unit-flame-shaman.png`, `unit-jade-tiger.png`, `v6-summon-slot-frame.png`
3. 전투 HP Damage Trail 검토 장면 1개(`ui_review_scenes.py`) 추가.

## 3. 완료 기준
- `run-test/tests/test_combat_juice.py` 작성(단조성, 경계값, 언더슈트 없음, 연타·회복·치명타·히트스탑 상한 검증).
- `python run-test/precheck.py` 전체 통과 (0 실패, 0 정적 오류, 0 `'..'` 잘림).
