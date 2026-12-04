"""기존 manifest에서 파일 목록과 수치 보고서만 작성한다. 게임을 실행하지 않는다."""
from collections import Counter
import json
from pathlib import Path
import struct

ROOT=Path(__file__).resolve().parents[2]
DEST=ROOT/'docs/detailed-design/assets/pixel-v2'
m=json.loads((DEST/'manifest-v4-world.json').read_text(encoding='utf-8-sig'))
lines=['# 월드 리소스 v4 — 작업 B 납품 목록','',
'imagegen 내장 생성 모델로 원화 5종을 생성했다. v5 불꽃 생성 원본·v5 리뷰 시트·덱 뒷면을 불꽃 생성 요청에 직접 첨부했다. 프롬프트 전체와 생성 원본 경로·해시는 [manifest-v4-world.json](manifest-v4-world.json)의 `sources`에 있다.','',
'최종 게임용 PNG는 **93개 / 총 279프레임**이다. 새 자산은 게임 코드에 연결하지 않았다. 기존 게임 코드·자산은 수정하지 않았다. 이 작업에서 만든 정렬 전 초안은 `world-v4-drafts/`에 보존했다.','',
'## 수치 기록','',
'- 모든 최종 프레임은 지정 크기로 저장했다. 가로 스트립이다. 화면 배율은 3배 nearest다.',
'- 최종 게임용 PNG의 팔레트 밖 색: 0개. 알파 0/255 이외 픽셀: 0개.',
'- 불꽃: 56×60, 상자 1프레임, 점화 8프레임, 연소 12프레임, 진정 8프레임. cell/yut 각각 t1·t2·t3.',
'- 하단 숫자 영역: 좌상단 원점 기준 x=6, y=44, w=44, h=16. 모든 프레임의 영역은 단색이며 프레임 간 다른 픽셀은 0개.',
'- 불꽃 t1/t2/t3의 불투명 최상단 y는 각각 22/12/0이다. 하단은 y=59다. 단계별 높이는 38/48/60이다.',
'- 연소는 각 스트립에 서로 다른 12프레임을 포함한다. 마지막→첫 프레임의 변경 픽셀은 t1/t2/t3 각각 334/477/639이다. 내부 이웃 프레임 최대 차이보다 작다. 이 값은 시각적 심리스 판정이 아니다.',
'- 맵 칸 여섯 종류의 실제 불투명 윤곽을 12×12로 통일했다. 대각선용 칸도 동일한 사각형 자산을 사용한다.',
'- 이동 화살표는 8방향 × 3색이다. 방향 이름은 이미지 좌표(+y 아래) 기준이다. 예정 경로는 가로·세로·상승 대각·하강 대각 × 3색이다.',
'- 도착지 표시는 세 색상 각각 서로 다른 4프레임이다.',
'- 각시탈 동작별 프레임 수는 대기 4, 말하기 4, 웃음 4, 칸 조정 6, 말 조종 6, 페어 봉인 6, 경고 4다. 각 프레임은 48×48이며 밑면은 y=47에 맞췄다.',
'- 생성 원본 5장은 재가공 전 자료다. 16색·이진 알파 집계에 포함하지 않는다. 리뷰 시트의 글자·배경도 게임용 자산 집계에서 제외한다.','',
'## 리뷰 시트','',
'| 파일 | 시트 크기 | 표시 |',
'|---|---:|---|']
for name in ['flame-v5x-sheet.png','flame-v5x-compare.png','map-v4-sheet.png','gm-v4-sheet.png']:
    p=ROOT/'docs/art-review'/name
    w,h=struct.unpack('>II',p.read_bytes()[16:24])
    lines.append(f'| [{name}](../../../art-review/{name}) | {w}×{h} | 각 프레임 3배 nearest |')
lines += ['', '## 최종 PNG 전체 목록','',
'원본 크기는 프레임 1장 기준이다. 파일 크기는 가로 스트립 전체의 픽셀 크기다. 모든 경로는 이 문서가 있는 `docs/detailed-design/assets/pixel-v2/` 아래다.','',
'| 경로 | 원본 프레임 | 프레임 수 | 파일 크기 | 화면 3배 |','|---|---:|---:|---:|---:|']
for e in m['resources']:
    name=Path(e['file']).name
    fw,fh=e['source_frame_size']; sw,sh=e['strip_size']; dw,dh=e['screen_frame_size']
    lines.append(f'| [{name}]({name}) | {fw}×{fh} | {e["frames"]} | {sw}×{sh} | {dw}×{dh} |')
lines += ['', '## 생성 원본','', '| 경로 | 원본 크기 | 원화 프레임·구성 |','|---|---:|---|']
desc=dict(flame='4열×3행 / 12포즈',map='8열×4행 / 32요소',board='보드 바탕 1장',gm='6열×7행 / 42포즈 중 34포즈 사용',ui='3열×3행 / 9요소')
for g in m['sources']['generations']:
    w,h=g['source_size']; name=Path(g['project_copy']).name
    lines.append(f'| [{name}]({name}) | {w}×{h} | {desc[g["kind"]]} / 화면 직접 사용 안 함 |')
lines += ['', '## 패널과 연결 정보','',
'- 이벤트 패널: 48×48, 9-slice inset 16px. 화면에서 전체 opacity를 **192/255**로 설정하는 사용 규약이다. PNG 자체의 알파는 0/255다.',
'- 말풍선: 48×48, 9-slice inset 8px, opacity 255. 꼬리는 별도 12×12다.',
'- 아바타는 원본 48×48 / 화면 144×144다. 이벤트 아이콘·마스크 배지는 24×24 / 화면 72×72다.',
'- 보드 바탕과 분리 테두리는 각각 248×200 / 화면 744×600이다. 보드 바탕 자체에도 테두리 장식이 포함된다.',
'- 권장 재생 속도는 불꽃 12fps, 각시탈·도착지 6fps로 manifest에 기록했다. 이 값은 실행 확인을 거치지 않은 제안이다.','',
'## 불확실점과 사용자 확인','',
'미감 합격·불합격 판정은 하지 않았다. 불꽃 질감 계승 정도, 측면 일렁임의 강도, 시각적 루프 연결, 맵 표시의 식별성, 각시탈 형태·동작의 의미는 사용자가 리뷰 시트와 실제 연결 후 재생으로 판단한다. 모델이 생성한 프레임을 재정렬했으며 수치상 연결 차이만 기록했다.',
'',
'알파 0/255 규칙을 우선하므로 반투명 이벤트 패널을 이미지 파일에 중간 알파로 넣지 않았다. 실제 반투명 표시는 통합 시 opacity 설정이 필요하다. 게임 코드는 변경하지 않았으므로 현재 게임에 자동 반영되지 않는다.',
'',
'사용자가 게임에 연결한 뒤 확인할 항목: ① ignite→burn→settle 전환과 숫자 가독성 ② 경로 세 색과 도착지 4프레임 식별 ③ 각시탈 7동작 재생 ④ 9-slice 모서리와 opacity 192 적용. 게임 실행·빌드·테스트·커밋은 수행하지 않았다.','',
'## 보존한 이번 작업 초안','',
'아래 파일은 중간 생성 결과를 남긴 자료다. 삭제하지 않았다. 현재 기능에 연결되지 않은 정리 후보이며, 삭제에는 별도 범위 승인이 필요하다. 원본·생성 프롬프트·후처리 스크립트는 재현 자료로 보존한다.','',
'| 경로 | 바이트 | 보존 이유 |','|---|---:|---|']
for d in m['preserved_task_drafts']:
    name=Path(d['file']).name
    lines.append(f'| [world-v4-drafts/{name}](world-v4-drafts/{name}) | {d["bytes"]} | {d["reason"]} |')
lines += ['',f'초안 전체 크기: {sum(d["bytes"] for d in m["preserved_task_drafts"])}바이트. 삭제·회수한 용량: 0바이트.','',
'## 후처리 자료','',
'- [process-world-v4.py](../../../art-review/process-world-v4.py): 원화 복사, 프레임 추출, 축소, 양자화, 배경 제거, 위치 고정, 스트립 출력.',
'- [align-world-v4-cells.py](../../../art-review/align-world-v4-cells.py): 이번 작업 초안 보존과 여섯 맵 칸 윤곽 정렬.',
'- [compose-world-v4-reviews.ps1](../../../art-review/compose-world-v4-reviews.ps1): 리뷰 시트 합성. 새 그림을 생성하는 용도로 사용하지 않음.',
'- [world-v4-generation.json](../../../art-review/world-v4-generation.json): 내장 imagegen에 전달한 전체 프롬프트와 입력 경로.',
'- [document-world-v4.py](../../../art-review/document-world-v4.py): 이 목록을 manifest에서 작성.',
'',
'모든 새 JSON·Markdown·후처리 스크립트는 UTF-8 BOM으로 저장했다. 기존 파일은 덮어쓰거나 삭제하지 않았다.','']
path=DEST/'manifest-v4-world.md'
with path.open('x',encoding='utf-8-sig',newline='\n') as f:
    f.write('\n'.join(lines))
print(json.dumps(dict(report=str(path),groups=dict(Counter(e['group'] for e in m['resources'])),runtime_pngs=len(m['resources']),total_frames=sum(e['frames'] for e in m['resources']),outside_palette=sum(e['outside_palette'] for e in m['resources']),partial_alpha_pixels=sum(e['partial_alpha_pixels'] for e in m['resources'])),ensure_ascii=True))
