> 최신 인계는 [handoff-codex-2026-12-07.md](handoff-codex-2026-12-07.md)를 본다. 이 문서는 2026-12-01 규칙 v2 시절 기록이다.

# Codex 인계 — 데모 루프 이후 남은 작업 (2026-12-01)

현재 상태(main `eef574c`): 1막 3라운드 데모 루프·데모 종료·무한 모드 완성, 테스트 88개 통과, `run-test/edge_sim.py` 30판 막힘·예외 0.
기준 문서: `docs/rules-v2.md`(규칙), `docs/art-spec-v2.md`(아트), `docs/layout-v2.md`(화면 틀·점수 글자·자동 점검), `AGENTS.md`(작업 규칙).

## 작업 규칙
- 게임 창을 띄우지 않는다. 확인은 `python -m py_compile`, `cd run-test && PYTHONPATH=. python -m unittest discover -s tests -t .`, `python run-test/edge_sim.py 30`, `python run-test/capture_screens.py <임시폴더>`(창 없는 스크린샷)로 한다. 스크린샷을 직접 열어 보고 판단한다.
- 아트는 새로 그리지 않는다(이미 `docs/detailed-design/assets/pixel-v2/`에 있는 리소스만 연결). 없는 리소스는 대체 그리기를 유지한다.
- 파일 인코딩(UTF-8 BOM)을 유지한다. Git은 쓰지 않는다(샌드박스 제약). 대신 의미 있는 단계마다 `docs/handoff-codex-commits.md`에 한글 커밋 제목·본문을 적어 둔다(Claude가 확인 후 커밋).

## 작업 목록 (우선순위 순)
1. **화면 틀 v2 적용** — `docs/layout-v2.md` 1~4절의 영역을 `run-test/layout.py` 상수로 두고 화면을 맞춘다.
   - 플레이: 왼쪽 윷판(6×6 격자 중앙), 아래 손패, 오른쪽 열 HUD(라운드 머리 → 점수 → 점수 상자 2개 → 족보 칩 → 멍석 트레이(고정한 윷 4개) → 자원 → 큰 둥근 던지기 버튼).
   - 라운드 선택·리스크·상점: 왼쪽 사이드바 상시 + 카드 3장(띠·틀·엠블럼). 정산·데모 종료: 중앙 패널.
2. **pixel-v2 리소스 연결** — 배경, 윷판 칸·길·특수칸, 말·적(대기 애니메이션), 윷가락, 카드 앞·뒷면, 틀·패널·버튼(9분할), 트레이, 이펙트(fx-*), 아이콘, 추가 UI(`manifest-ui2.json`). 3배 nearest, 정수 좌표.
3. **점수 표시** — `scoremorph-<kind>-box/ignite-tN/burn-tN/settle-tN.png`로 상자 → 점화 → 불꽃 루프 → 진정 → 상자 상태 기계를 점수 장면에 맞춰 재생(파일이 없으면 현재 그리기 유지). 점수 글자는 `docs/layout-v2.md` 7절(숫자 영역 고정, 대비 색, `digits-*.png` 픽셀 숫자, 5칸·`1.2만`, 카운트업).
4. **자동 점검 테스트** — `docs/layout-v2.md` 5·6절: `test_layout_overlap.py`(글자 겹침·화면 밖·18px 미만·영역 이탈 0), `test_ux_heuristics.py`(빈 구석·필수 정보·주 버튼 1개·버튼 44px). 실패하면 UI를 고친다.
5. **세부 수정** — 첫 턴 안내 "! 1번 칸 도깨비"를 실제 정찰병 위치로 바꾸기, DRAW 단계 점수 상자에 직전 턴 값이 남는 문제, 무한 모드 패배 시 요약과 '타이틀로'.
6. **단독 HTML 판 동기화** — `docs/detailed-design/boxing-core.js`·`boxing-game.js`를 규칙 v2·6×6 맵·데모 종료·무한 모드에 맞춘다(가능한 범위).

## 완료 기준
- 단위 테스트 전부 통과, edge_sim 30판 1-1~1-3 막힘·예외 0, 겹침·UX 테스트 통과.
- `capture_screens.py` 스크린샷(타이틀~데모 종료~무한 모드) 13장 이상을 직접 확인하고, 화면마다 한 줄 평가를 `docs/handoff-codex-report.md`에 적는다.
- 하지 않은 것과 이유를 보고서에 남긴다.
