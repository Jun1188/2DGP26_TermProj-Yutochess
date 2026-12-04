# 월드 리소스 v4 — 작업 B 납품 목록

imagegen 내장 생성 모델로 원화 5종을 생성했다. v5 불꽃 생성 원본·v5 리뷰 시트·덱 뒷면을 불꽃 생성 요청에 직접 첨부했다. 프롬프트 전체와 생성 원본 경로·해시는 [manifest-v4-world.json](manifest-v4-world.json)의 `sources`에 있다.

최종 게임용 PNG는 **93개 / 총 279프레임**이다. 새 자산은 게임 코드에 연결하지 않았다. 기존 게임 코드·자산은 수정하지 않았다. 이 작업에서 만든 정렬 전 초안은 `world-v4-drafts/`에 보존했다.

## 수치 기록

- 모든 최종 프레임은 지정 크기로 저장했다. 가로 스트립이다. 화면 배율은 3배 nearest다.
- 최종 게임용 PNG의 팔레트 밖 색: 0개. 알파 0/255 이외 픽셀: 0개.
- 불꽃: 56×60, 상자 1프레임, 점화 8프레임, 연소 12프레임, 진정 8프레임. cell/yut 각각 t1·t2·t3.
- 하단 숫자 영역: 좌상단 원점 기준 x=6, y=44, w=44, h=16. 모든 프레임의 영역은 단색이며 프레임 간 다른 픽셀은 0개.
- 불꽃 t1/t2/t3의 불투명 최상단 y는 각각 22/12/0이다. 하단은 y=59다. 단계별 높이는 38/48/60이다.
- 연소는 각 스트립에 서로 다른 12프레임을 포함한다. 마지막→첫 프레임의 변경 픽셀은 t1/t2/t3 각각 334/477/639이다. 내부 이웃 프레임 최대 차이보다 작다. 이 값은 시각적 심리스 판정이 아니다.
- 맵 칸 여섯 종류의 실제 불투명 윤곽을 12×12로 통일했다. 대각선용 칸도 동일한 사각형 자산을 사용한다.
- 이동 화살표는 8방향 × 3색이다. 방향 이름은 이미지 좌표(+y 아래) 기준이다. 예정 경로는 가로·세로·상승 대각·하강 대각 × 3색이다.
- 도착지 표시는 세 색상 각각 서로 다른 4프레임이다.
- 각시탈 동작별 프레임 수는 대기 4, 말하기 4, 웃음 4, 칸 조정 6, 말 조종 6, 페어 봉인 6, 경고 4다. 각 프레임은 48×48이며 밑면은 y=47에 맞췄다.
- 생성 원본 5장은 재가공 전 자료다. 16색·이진 알파 집계에 포함하지 않는다. 리뷰 시트의 글자·배경도 게임용 자산 집계에서 제외한다.

## 리뷰 시트

| 파일 | 시트 크기 | 표시 |
|---|---:|---|
| [flame-v5x-sheet.png](../../../art-review/flame-v5x-sheet.png) | 2300×4590 | 각 프레임 3배 nearest |
| [flame-v5x-compare.png](../../../art-review/flame-v5x-compare.png) | 1700×1435 | 각 프레임 3배 nearest |
| [map-v4-sheet.png](../../../art-review/map-v4-sheet.png) | 1260×1180 | 각 프레임 3배 nearest |
| [gm-v4-sheet.png](../../../art-review/gm-v4-sheet.png) | 1260×1900 | 각 프레임 3배 nearest |

## 최종 PNG 전체 목록

원본 크기는 프레임 1장 기준이다. 파일 크기는 가로 스트립 전체의 픽셀 크기다. 모든 경로는 이 문서가 있는 `docs/detailed-design/assets/pixel-v2/` 아래다.

| 경로 | 원본 프레임 | 프레임 수 | 파일 크기 | 화면 3배 |
|---|---:|---:|---:|---:|
| [scoremorph-v5x-yut-box.png](scoremorph-v5x-yut-box.png) | 56×60 | 1 | 56×60 | 168×180 |
| [scoremorph-v5x-yut-ignite-t1.png](scoremorph-v5x-yut-ignite-t1.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-yut-burn-t1.png](scoremorph-v5x-yut-burn-t1.png) | 56×60 | 12 | 672×60 | 168×180 |
| [scoremorph-v5x-yut-settle-t1.png](scoremorph-v5x-yut-settle-t1.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-yut-ignite-t2.png](scoremorph-v5x-yut-ignite-t2.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-yut-burn-t2.png](scoremorph-v5x-yut-burn-t2.png) | 56×60 | 12 | 672×60 | 168×180 |
| [scoremorph-v5x-yut-settle-t2.png](scoremorph-v5x-yut-settle-t2.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-yut-ignite-t3.png](scoremorph-v5x-yut-ignite-t3.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-yut-burn-t3.png](scoremorph-v5x-yut-burn-t3.png) | 56×60 | 12 | 672×60 | 168×180 |
| [scoremorph-v5x-yut-settle-t3.png](scoremorph-v5x-yut-settle-t3.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-cell-box.png](scoremorph-v5x-cell-box.png) | 56×60 | 1 | 56×60 | 168×180 |
| [scoremorph-v5x-cell-ignite-t1.png](scoremorph-v5x-cell-ignite-t1.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-cell-burn-t1.png](scoremorph-v5x-cell-burn-t1.png) | 56×60 | 12 | 672×60 | 168×180 |
| [scoremorph-v5x-cell-settle-t1.png](scoremorph-v5x-cell-settle-t1.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-cell-ignite-t2.png](scoremorph-v5x-cell-ignite-t2.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-cell-burn-t2.png](scoremorph-v5x-cell-burn-t2.png) | 56×60 | 12 | 672×60 | 168×180 |
| [scoremorph-v5x-cell-settle-t2.png](scoremorph-v5x-cell-settle-t2.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-cell-ignite-t3.png](scoremorph-v5x-cell-ignite-t3.png) | 56×60 | 8 | 448×60 | 168×180 |
| [scoremorph-v5x-cell-burn-t3.png](scoremorph-v5x-cell-burn-t3.png) | 56×60 | 12 | 672×60 | 168×180 |
| [scoremorph-v5x-cell-settle-t3.png](scoremorph-v5x-cell-settle-t3.png) | 56×60 | 8 | 448×60 | 168×180 |
| [map-v4-cell-normal.png](map-v4-cell-normal.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-cell-start.png](map-v4-cell-start.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-cell-center.png](map-v4-cell-center.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-cell-corner.png](map-v4-cell-corner.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-cell-gate-finish.png](map-v4-cell-gate-finish.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-cell-wall.png](map-v4-cell-wall.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-overlay-trap.png](map-v4-overlay-trap.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-overlay-treasure.png](map-v4-overlay-treasure.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-overlay-bonus.png](map-v4-overlay-bonus.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-path-h.png](map-v4-path-h.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-path-v.png](map-v4-path-v.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-path-ne.png](map-v4-path-ne.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-path-se.png](map-v4-path-se.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-a-e.png](map-v4-arrow-a-e.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-a-se.png](map-v4-arrow-a-se.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-a-s.png](map-v4-arrow-a-s.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-a-sw.png](map-v4-arrow-a-sw.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-a-w.png](map-v4-arrow-a-w.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-a-nw.png](map-v4-arrow-a-nw.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-a-n.png](map-v4-arrow-a-n.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-a-ne.png](map-v4-arrow-a-ne.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-a-h.png](map-v4-preview-a-h.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-a-v.png](map-v4-preview-a-v.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-a-ne.png](map-v4-preview-a-ne.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-a-se.png](map-v4-preview-a-se.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-destination-a.png](map-v4-destination-a.png) | 12×12 | 4 | 48×12 | 36×36 |
| [map-v4-route-a.png](map-v4-route-a.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-b-e.png](map-v4-arrow-b-e.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-b-se.png](map-v4-arrow-b-se.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-b-s.png](map-v4-arrow-b-s.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-b-sw.png](map-v4-arrow-b-sw.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-b-w.png](map-v4-arrow-b-w.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-b-nw.png](map-v4-arrow-b-nw.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-b-n.png](map-v4-arrow-b-n.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-b-ne.png](map-v4-arrow-b-ne.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-b-h.png](map-v4-preview-b-h.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-b-v.png](map-v4-preview-b-v.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-b-ne.png](map-v4-preview-b-ne.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-b-se.png](map-v4-preview-b-se.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-destination-b.png](map-v4-destination-b.png) | 12×12 | 4 | 48×12 | 36×36 |
| [map-v4-route-b.png](map-v4-route-b.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-c-e.png](map-v4-arrow-c-e.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-c-se.png](map-v4-arrow-c-se.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-c-s.png](map-v4-arrow-c-s.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-c-sw.png](map-v4-arrow-c-sw.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-c-w.png](map-v4-arrow-c-w.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-c-nw.png](map-v4-arrow-c-nw.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-c-n.png](map-v4-arrow-c-n.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-arrow-c-ne.png](map-v4-arrow-c-ne.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-c-h.png](map-v4-preview-c-h.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-c-v.png](map-v4-preview-c-v.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-c-ne.png](map-v4-preview-c-ne.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-preview-c-se.png](map-v4-preview-c-se.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-destination-c.png](map-v4-destination-c.png) | 12×12 | 4 | 48×12 | 36×36 |
| [map-v4-route-c.png](map-v4-route-c.png) | 12×12 | 1 | 12×12 | 36×36 |
| [map-v4-board.png](map-v4-board.png) | 248×200 | 1 | 248×200 | 744×600 |
| [map-v4-border.png](map-v4-border.png) | 248×200 | 1 | 248×200 | 744×600 |
| [gm-v4-idle.png](gm-v4-idle.png) | 48×48 | 4 | 192×48 | 144×144 |
| [gm-v4-talk.png](gm-v4-talk.png) | 48×48 | 4 | 192×48 | 144×144 |
| [gm-v4-laugh.png](gm-v4-laugh.png) | 48×48 | 4 | 192×48 | 144×144 |
| [gm-v4-tile-adjust.png](gm-v4-tile-adjust.png) | 48×48 | 6 | 288×48 | 144×144 |
| [gm-v4-piece-control.png](gm-v4-piece-control.png) | 48×48 | 6 | 288×48 | 144×144 |
| [gm-v4-pair-seal.png](gm-v4-pair-seal.png) | 48×48 | 6 | 288×48 | 144×144 |
| [gm-v4-warning.png](gm-v4-warning.png) | 48×48 | 4 | 192×48 | 144×144 |
| [gm-v4-event-panel.png](gm-v4-event-panel.png) | 48×48 | 1 | 48×48 | 144×144 |
| [gm-v4-speech-bubble.png](gm-v4-speech-bubble.png) | 48×48 | 1 | 48×48 | 144×144 |
| [gm-v4-speech-tail.png](gm-v4-speech-tail.png) | 12×12 | 1 | 12×12 | 36×36 |
| [gm-v4-icon-tile-adjust.png](gm-v4-icon-tile-adjust.png) | 24×24 | 1 | 24×24 | 72×72 |
| [gm-v4-icon-piece-move.png](gm-v4-icon-piece-move.png) | 24×24 | 1 | 24×24 | 72×72 |
| [gm-v4-icon-pair-seal.png](gm-v4-icon-pair-seal.png) | 24×24 | 1 | 24×24 | 72×72 |
| [gm-v4-icon-probability.png](gm-v4-icon-probability.png) | 24×24 | 1 | 24×24 | 72×72 |
| [gm-v4-icon-reward.png](gm-v4-icon-reward.png) | 24×24 | 1 | 24×24 | 72×72 |
| [gm-v4-mask-badge.png](gm-v4-mask-badge.png) | 24×24 | 1 | 24×24 | 72×72 |

## 생성 원본

| 경로 | 원본 크기 | 원화 프레임·구성 |
|---|---:|---|
| [world-v4-source-flame.png](world-v4-source-flame.png) | 1312×1199 | 4열×3행 / 12포즈 / 화면 직접 사용 안 함 |
| [world-v4-source-map.png](world-v4-source-map.png) | 1774×887 | 8열×4행 / 32요소 / 화면 직접 사용 안 함 |
| [world-v4-source-board.png](world-v4-source-board.png) | 1396×1127 | 보드 바탕 1장 / 화면 직접 사용 안 함 |
| [world-v4-source-gm.png](world-v4-source-gm.png) | 1073×1466 | 6열×7행 / 42포즈 중 34포즈 사용 / 화면 직접 사용 안 함 |
| [world-v4-source-ui.png](world-v4-source-ui.png) | 1254×1254 | 3열×3행 / 9요소 / 화면 직접 사용 안 함 |

## 패널과 연결 정보

- 이벤트 패널: 48×48, 9-slice inset 16px. 화면에서 전체 opacity를 **192/255**로 설정하는 사용 규약이다. PNG 자체의 알파는 0/255다.
- 말풍선: 48×48, 9-slice inset 8px, opacity 255. 꼬리는 별도 12×12다.
- 아바타는 원본 48×48 / 화면 144×144다. 이벤트 아이콘·마스크 배지는 24×24 / 화면 72×72다.
- 보드 바탕과 분리 테두리는 각각 248×200 / 화면 744×600이다. 보드 바탕 자체에도 테두리 장식이 포함된다.
- 권장 재생 속도는 불꽃 12fps, 각시탈·도착지 6fps로 manifest에 기록했다. 이 값은 실행 확인을 거치지 않은 제안이다.

## 불확실점과 사용자 확인

미감 합격·불합격 판정은 하지 않았다. 불꽃 질감 계승 정도, 측면 일렁임의 강도, 시각적 루프 연결, 맵 표시의 식별성, 각시탈 형태·동작의 의미는 사용자가 리뷰 시트와 실제 연결 후 재생으로 판단한다. 모델이 생성한 프레임을 재정렬했으며 수치상 연결 차이만 기록했다.

알파 0/255 규칙을 우선하므로 반투명 이벤트 패널을 이미지 파일에 중간 알파로 넣지 않았다. 실제 반투명 표시는 통합 시 opacity 설정이 필요하다. 게임 코드는 변경하지 않았으므로 현재 게임에 자동 반영되지 않는다.

사용자가 게임에 연결한 뒤 확인할 항목: ① ignite→burn→settle 전환과 숫자 가독성 ② 경로 세 색과 도착지 4프레임 식별 ③ 각시탈 7동작 재생 ④ 9-slice 모서리와 opacity 192 적용. 게임 실행·빌드·테스트·커밋은 수행하지 않았다.

## 보존한 이번 작업 초안

아래 파일은 중간 생성 결과를 남긴 자료다. 삭제하지 않았다. 현재 기능에 연결되지 않은 정리 후보이며, 삭제에는 별도 범위 승인이 필요하다. 원본·생성 프롬프트·후처리 스크립트는 재현 자료로 보존한다.

| 경로 | 바이트 | 보존 이유 |
|---|---:|---|
| [world-v4-drafts/map-v4-cell-normal.png](world-v4-drafts/map-v4-cell-normal.png) | 115 | 이번 작업의 최초 12x12 캔버스 초안. 정렬 전 생성 결과 보존. |
| [world-v4-drafts/map-v4-cell-start.png](world-v4-drafts/map-v4-cell-start.png) | 159 | 이번 작업의 최초 12x12 캔버스 초안. 정렬 전 생성 결과 보존. |
| [world-v4-drafts/map-v4-cell-center.png](world-v4-drafts/map-v4-cell-center.png) | 135 | 이번 작업의 최초 12x12 캔버스 초안. 정렬 전 생성 결과 보존. |
| [world-v4-drafts/map-v4-cell-corner.png](world-v4-drafts/map-v4-cell-corner.png) | 129 | 이번 작업의 최초 12x12 캔버스 초안. 정렬 전 생성 결과 보존. |
| [world-v4-drafts/map-v4-cell-gate-finish.png](world-v4-drafts/map-v4-cell-gate-finish.png) | 158 | 이번 작업의 최초 12x12 캔버스 초안. 정렬 전 생성 결과 보존. |
| [world-v4-drafts/map-v4-cell-wall.png](world-v4-drafts/map-v4-cell-wall.png) | 123 | 이번 작업의 최초 12x12 캔버스 초안. 정렬 전 생성 결과 보존. |
| [world-v4-drafts/map-v4-sheet-first-draft.png](world-v4-drafts/map-v4-sheet-first-draft.png) | 71046 | 실제 칸 윤곽 통일 전 리뷰 시트 초안 보존. |
| [world-v4-drafts/manifest-v4-world-first-draft.json](world-v4-drafts/manifest-v4-world-first-draft.json) | 80055 | 최초 출력 manifest 보존. 최종본은 상위 폴더 manifest-v4-world.json. |

초안 전체 크기: 151920바이트. 삭제·회수한 용량: 0바이트.

## 후처리 자료

- [process-world-v4.py](../../../art-review/process-world-v4.py): 원화 복사, 프레임 추출, 축소, 양자화, 배경 제거, 위치 고정, 스트립 출력.
- [align-world-v4-cells.py](../../../art-review/align-world-v4-cells.py): 이번 작업 초안 보존과 여섯 맵 칸 윤곽 정렬.
- [compose-world-v4-reviews.ps1](../../../art-review/compose-world-v4-reviews.ps1): 리뷰 시트 합성. 새 그림을 생성하는 용도로 사용하지 않음.
- [world-v4-generation.json](../../../art-review/world-v4-generation.json): 내장 imagegen에 전달한 전체 프롬프트와 입력 경로.
- [document-world-v4.py](../../../art-review/document-world-v4.py): 이 목록을 manifest에서 작성.

모든 새 JSON·Markdown·후처리 스크립트는 UTF-8 BOM으로 저장했다. 기존 파일은 덮어쓰거나 삭제하지 않았다.
