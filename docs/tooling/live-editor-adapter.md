# Chaos 라이브 에디터 공용화 — 윷토체스 적용 설계 (초안)

- 작성: 2026-12-03, agy(gemini-4-neon-high, 읽기 전용) 분석 → Claude 검토·요약
- 원본 프로토콜: Chaos_Tank_Arena_OpenGL `docs/editor/LIVE_PROTOCOL.md`(v1), 게임 측 구현 예 `src/game/LiveLink.cpp`
- 상태: **설계만**. 코드 변경 없음. 적용은 사용자 승인 후 단계별로 진행.
- 라인 번호는 분석 시점 기준이므로 적용 전에 다시 확인한다.

## 1. 기능별 3분류

| 에디터 기능 | 분류 | 윷토체스 대응 | 주요 위치 |
|---|---|---|---|
| 주요 수치 조정 (`param_defs`↔`tuning.json`) | 에디터 UI 그대로 공용 + Python 바인딩 어댑터 | 난이도 배율, 말 weight·HP·공격 계수, 전투 배율, 경제·이자, 점수, 게임마스터 주기·MCTS 예산, 연출 시간 | `docs/detailed-design/game-data.json`(rules.scoring, boxing, difficulty, economy, gameMaster, presentation.motion), `run-test/engine.py`(`set_difficulty`, `stats`, `edit_unit`, `interest`) |
| 보간 함수 조정 (`curves`) | 곡선 미리보기 공용 + 평가기 어댑터 | 말 칸 이동(현재 선형), 카드 드로우 `cubic_out`, 점수 상자 `smoothstep`, 카드 리프트(선형 0.15s) | `run-test/app.py`(`motion_position`, `draw_motion`, `DEAL_FLIGHT`), `run-test/ui_v2.py`(`motion_xy`, 점수 상자) |
| 그래픽 디버깅 | 프레임 그래프 공용 + 2D 전용 신규 | 프레임 avg/p95/max, pico2d 드로우 수, 텍스트 캐시 크기, 7개 레이어(board/pieces/bosses/specials/path/ui/fx) 토글, 히트박스·영역 오버레이 | `run-test/app.py` 메인 루프(`App.run`), `run-test/view_model.py` 레이어, `ui_v2.py` 트레이스 |
| 객체 관리 | 목록·이동·제거는 어댑터 / 윷·손패·업기는 전용 신규 | 말·업기 그룹, 보스·수문장·몬스터, 특수칸, 윷 코인·손패 | `run-test/engine.py`(pieces/groups/guards), `run-test/scenes.py`, `run-test/tester.py` 텔레포트·편집 |
| BT 조정 | BT JSON 형식·트리 UI 공용 + Python 해석기 어댑터 | 정찰 몬스터 시야·추적, 게임마스터 `direct_round`(BT 분기+Bounded MCTS), 보스 기믹 조건 | `run-test/engine.py`(`_scout_plan`, `update_enemy_intents`, `direct_round`, `master_phase`), `run-test/master_search.py` |
| 맵 디자인 | 윷토체스 전용 신규(맵 패널은 게임별 플러그인) | 6×6 윷판 골격, 벽, 특수칸, 적 배치, 도달성 검사 | `run-test/maps.py`(TOML 로더·도달성), `run-test/maps/*.toml`, `run-test/editor_data.py`, `game-data.json`(board/bigBoard/mapsV2), `boxing-game.js` 드래그 편집 |

요약
- **그대로 공용**: 프로토콜 v1(원자적 쓰기, seq, 0.25 s 폴링), ChaosLiveEditor의 연결 상태·성능 그래프·`param_defs` 자동 슬라이더·곡선 미리보기·BT 트리 편집기.
- **어댑터만 필요**: `run-test/live_link.py`(LiveLink.cpp의 Python 포팅), 가상 시뮬레이션 시계(pause/step/time_scale), `eval_curve`, 엔티티↔노드 ID 변환, `bt_runtime.py`와 check/do 바인딩, pico2d 드로우 카운터.
- **윷토체스 전용 신규**: 윷판 맵 플러그인, 2D 레이어 디버그 패널, 윷·손패·업기 인스펙터, `live/tuning.json` → `game-data.json` 영속 내보내기 브리지.

## 2. `run-test/live_link.py` 어댑터

삽입 위치
1. 신규 `run-test/live_link.py`: 표준 라이브러리만 사용(pico2d 비의존). `LiveLink`, `ParamDef`, `CurveDef`, `eval_curve`, `os.replace` 원자적 쓰기, 240프레임 통계.
2. `run-test/main.py`, `run-test/tester.py`: `--live`(기본 꺼짐), `--live-dir` 인자. `diagnose.py` 무창 테스트에는 개입하지 않는다.
3. `App.__init__`: `live_link`, `sim_paused`, `sim_time_scale`, `sim_step_budget`, `sim_now`, `debug_view`, `_draw_calls`, `selected_entity_id`.
4. 애니메이션이 직접 부르는 `time.monotonic()`을 `self.sim_now`로 바꾼다. UI 알림·더블클릭·폴링은 `wall_now` 유지.
5. `App.run()` 루프: 이벤트 처리 뒤 `poll` → 명령 반영, `render` 전에 `_draw_calls=0`, `render` 뒤 sleep 전에 `work_ms` 기록과 `publish`.

param_defs 후보 (이름 / 기본값 / 범위)

| 그룹 | 파라미터 |
|---|---|
| Difficulty | `difficulty.enemy_hp_scale` 1.0 (0.5–3), `difficulty.enemy_attack_scale` 1.0 (0.5–3), `difficulty.target_scale` 1.0 (0.5–3), `difficulty.reward_scale` 1.0 (0.5–3) |
| Combat | `piece.base_weight` 100 (10–1000), `piece.base_health` 40 (10–300), `piece.base_attack` 8 (1–100), `piece.hp_weight_coeff` 0.25 (0–1), `piece.atk_weight_coeff` 0.18 (0–1), `combat.pressure` 0.8 (0.2–2), `combat.shortcut_solo_dmg_x` 0.6 (0.2–1.5), `combat.gate_dmg_x` 0.75 (0.2–1.5) |
| AI | `ai.vision_range` 3 (0–15), `master.cycle_turns` 3 (1–9), `master.mcts_iterations` 40 (16–160), `master.mcts_horizon` 3 (1–5) |
| Scoring | `scoring.normal_per_step` 10 (1–100), `scoring.finish_reward` 100 (20–500), `scoring.fast_finish_per_toss` 0.1 (0–0.5) |
| Economy | `economy.interest_per` 5 (1–20, 정수), `economy.interest_cap` 3 (0–15), `economy.per_remaining_toss` 0.25 (0–2) |
| Motion | `motion.step.duration` 0.46 (0.08–1.5), `motion.toss.duration` 0.52 (0.1–1.5), `motion.draw.duration` 0.34 (0.06–1.5), `motion.draw.stagger_ms` 45 (0–300), `motion.draw.arc_px` 24 (0–120), `motion.draw.angle_deg` -8 (-90–90) |
| Sim | `sim.time_scale` 1.0 (0.05–3) |

곡선 후보: `motion.step`(linear), `motion.draw`(cubic_out), `hud.score_box`(smoothstep 0.4 s), `hud.card_lift`(linear 0.15 s).

규칙: 값은 `[min,max]`로 자르고 정수 항목은 반올림한다. 반영은 반드시 기존 `set_difficulty`/`grow`/`edit_unit` 경로를 거친다(불변식 보호).

### 기존 편집 경로와의 관계

| 기존 경로 | 겹치는 부분 | 방안 |
|---|---|---|
| `tester.py` 인게임 편집 탭(unit/difficulty/motion) | 거의 100% 중복 | 라이브 에디터를 외부 튜닝 창으로 쓴다. tester는 장면 선택·단계 실행·F5 스냅샷에 집중하고, +/- 버튼은 경량 폴백으로 두되 같은 mutation 함수를 공유한다. |
| `tester.py` tkinter JSON 편집기 / `editor_data.py` | difficulty·motion·board 편집과 1.8 JSON 내보내기 | `live/tuning.json`은 휘발성 실험 채널. 영속 저장은 `export_game_data` 명령 → `editor_data.write_data()`(검증 포함). |
| HTML 박싱 편집 모드 | 보드 드래그·배치·난이도 | 브라우저는 `live/`에 쓸 수 없으므로 SSOT는 `game-data.json`. Python+에디터 튜닝 → 검증 저장 → `sync_embedded.py` → HTML 반영. |
| `maps/*.toml` vs `game-data.json` mapsV2 | 이중 맵 소스 | `maps.py`의 TOML 빌더를 dict 공통 빌더로 일반화해 두 형식을 같은 검증으로 다시 불러온다. |

의사코드 요지

```python
def eval_curve(kind, t, rate=6.0):
    t = max(0.0, min(1.0, t))
    if kind == "smoothstep":   return t*t*(3-2*t)
    if kind == "smootherstep": return t*t*t*(t*(t*6-15)+10)
    if kind == "cubic_out":    return 1-(1-t)**3
    if kind == "exp_decay":    return 1-math.exp(-max(0.01, rate)*t)
    if kind == "spring":       w = max(1.0, rate); return 1-math.exp(-0.5*w*t)*math.cos(w*t)
    return t

# App.run()
wall_now = time.monotonic(); raw_dt = min(0.1, wall_now - prev_wall)
if not self.sim_paused: self.sim_now += raw_dt * self.sim_time_scale
elif self.sim_step_budget > 0: self.sim_now += self.sim_time_scale / 60; self.sim_step_budget -= 1
# ...SDL 이벤트...
publish_now = self.live_link and self.live_link.poll(wall_now)
if publish_now:
    for cmd in self.live_link.take_commands(): self._apply_live_command(cmd)
self._draw_calls = 0; self.render()
work_ms = (time.perf_counter() - frame_t0) * 1000
if self.live_link:
    self.live_link.record_frame(work_ms, self.sim_time_scale)
    if publish_now: self.live_link.publish(wall_now, self._draw_calls)
```

텔레메트리 엔티티는 v1 스키마를 지킨다(`pos:[x,y,0]`, `state: ground|dead`). 윷토체스 전용 값(`node`, `weight`, `render.layers`)은 추가 키로 넣어 에디터가 무시해도 되게 한다.

## 3. 적용 순서 (반나절 단위)

| 단계 | 내용 | 확인 기준 |
|---|---|---|
| 1 | live_link 골격, `--live`, sim 시계, pause/step/time_scale, 드로우 카운터, `.gitignore`에 `live/` | 에디터 Connected, FPS 그래프, 일시정지·한 틱·0.25× 반영 |
| 2 | param_defs 28개·곡선 4개, `eval_curve` 연결, `export_game_data` | 슬라이더·곡선 즉시 반영, reset 복원, 내보낸 JSON이 `validate_data` 통과 |
| 3 | 엔티티 선택·노드 스냅 이동·생성·제거, 레이어 토글, 히트박스 오버레이 | 선택 강조, 이동 후 적 의도 갱신, 드로우 수 변화 |
| 4 | `bt_runtime.py`, `assets/ai/scout_bt.json`·`master_bt.json`, `reload_bt`(실패 시 이전 트리 유지) | 재시작 없이 정찰 거리·노드 강조 변경 |
| 5 | 맵 공통 빌더, `reload_map`(도달성 실패 시 롤백), 윷판 플러그인(1차는 HTML/JSON 브리지) | 벽·특수칸 수정 즉시 반영, 차단 배치는 로그 후 기존 맵 유지 |

위험
- `time.monotonic()` 직접 호출이 많아 일부 애니메이션이 pause를 무시할 수 있다 → `App.now()`로 단일화.
- Windows 공유 위반으로 `os.replace`가 실패할 수 있다 → 예외를 삼키고 다음 주기에 재시도.
- 런타임 수치로 불변식이 깨질 수 있다(이자 0 나눗셈 등) → 범위·정수 강제와 기존 재계산 함수 경유.
- 에디터가 3D 필드·고정 상태 문자열을 가정한다 → v1 필드는 호환값으로 채우고 확장은 추가 키로.
- TOML/JSON 맵 드리프트 → 5단계 전에 단일 소스 결정.
- 테스트 오염 → `--live`일 때만 켠다.

## 4. FerrialDrive 참고 패턴 (양쪽 차용)

| 패턴 | 원칙 | 윷토체스 | Chaos 에디터 |
|---|---|---|---|
| 공통 `theme.json` | 역할 기반 색·간격 JSON 1개, 게임 코드 비의존, 색 외 배지 병행 | 흩어진 도구 색 상수를 `tools/theme.json`으로 | ImGui 팔레트를 공용 `editor_theme.json`에서 로드 |
| 게임 비의존 진단(TimingRecorder) | 표준 라이브러리만, 기본 비활성(no-op), scope/wrap/benchmark | `diagnostics_timing.py`로 draw_board·hand_cards 등 opt-in 측정 | CPU 구간 스코프(render/physics/ai), 꺼지면 파일 I/O 생략 |
| 안전한 핫 로드 | 후보를 먼저 만들고 검증 성공 시에만 교체, 실패 시 직전 자원 유지 | reload_map/bt/스프라이트에 적용 | BT·맵·셰이더 프리셋 핫 로드에 동일 규약 |
| 측정 JSON 로그 | 측정 중 디스크 쓰기 금지, 원자적 저장, sleep·제출·present 분리, 계측 켬/끔 비교 금지 | `work_ms`와 sleep 분리, `diagnose.py --profile` | 성능 스냅샷 내보내기에 계측 조건 메타 포함 |
| 독립 프로세스 테스트 실행기 | 실행기는 게임을 import하지 않고 AST로 프리셋 파싱, 자식 프로세스로 실행 | `--frames N` 자동 연기 테스트, 프리셋 런처 | 에디터에 게임 프로세스 시작/재시작 런처(프리셋) |
