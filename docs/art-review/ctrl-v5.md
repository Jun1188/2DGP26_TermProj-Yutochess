# 윷토체스 전용 조작 패널 v5

[리뷰 시트](ctrl-v5-sheet.png)에서 1280×900 배치 예시와 부품 확대를 볼 수 있다. 화면 예시의 상태 문구, 숫자, 버튼 이름은 시트에서 합성한 샘플이다. 부품 상태는 한 화면에 섞어 표시했다.

## 리소스

모든 PNG는 원본 픽셀 기준이다. 화면에서는 최근접 필터로 3배 표시한다. 파일명은 아래 목록의 각 항목 앞에 `v5-ctrl-`을 붙인다. 전체 파일명과 프레임 순서는 [매니페스트](../detailed-design/assets/pixel-v2/manifest-ctrl-v5.json)에 있다.

| 부품 | 파일 묶음 | 원본 프레임 | 프레임 수 및 속도 |
| --- | --- | --- | --- |
| 몸체 | `panel.png` | 48×48 | 1장, 9-slice 모서리 12px |
| 릴 | `reel-{empty,filled,front-o,back-x,locked}.png` | 28×40 | 각각 1장 |
| 릴 회전 | `reel-spin.png` | 28×40 | 4장, 20fps |
| 레버 대기·호버 | `lever-{idle,grab}.png` | 24×76 | 각각 1장 |
| 레버 당길 차례 | `lever-ready.png` | 24×76 | 4장, 6fps |
| 레버 당김·복귀 | `lever-{pull,return}.png` | 24×76 | 당김 8장 16fps, 복귀 2장 12fps |
| 버튼 | `btn-{select,reroll,confirm}-{normal,hot,pressed,disabled}.png` | 38×17 | 각각 1장 |
| 버튼 빛 테두리 | `btn-glow.png` | 40×19 | 4장, 6fps |

스트립은 왼쪽에서 오른쪽으로 읽는다. 릴 회전 20fps와 레버 복귀 12fps는 기존 v4 매니페스트의 값을 사용했다. 버튼과 레버의 맥동은 어두운 황동에서 금빛으로 밝아졌다가 되돌아온다.

## 배치와 겹침

- Pico2D 화면 좌표는 왼쪽 아래 원점이다. 몸체는 `(776, 284, 488, 256)`에 그린다. 화면에서 9-slice 모서리 4개는 각각 36×36px이다.
- 상태 문구는 `x=792~1160, y=506~528`에 배치한다. 릴은 `(792 + i×94, 380, 84, 120)`, 버튼은 `(792 + i×127, 300, 114, 51)`, 레버는 `(1172, 296, 72, 228)`에 그린다.
- 숫자는 `filled` 릴의 아래쪽 28×10px에 쓴다. 이 구역에는 릴의 외곽 테두리만 이어진다. 버튼의 가운데 26×9px은 글자 영역이다.
- 잠금 덮개는 O/X 릴과 같은 좌표에서 그린다. 버튼 빛 테두리는 버튼보다 왼쪽과 아래로 화면 3px씩 옮겨 그린다. `lever-ready` 프레임에는 레버와 빛이 함께 들어 있다.

## 픽셀 수치

[픽셀 지표](ctrl-v5-metrics.json)는 PNG 25개와 프레임 42장의 치수, 해시, 픽셀 수를 기록한다. 프레임별로 불투명 픽셀에 상하좌우 같은 색 이웃이 없으면 고립 픽셀 1개로 센다. 반투명 및 팔레트 밖 색도 픽셀 단위로 집계한다.

## 사용자 검토 선택지

1. 현재 시안으로 적용한다.
2. 버튼과 레버 맥동의 최고 밝기를 한 단계 낮춘다.
3. 선택·리롤·확정의 왼쪽 아이콘을 다시 다듬는다.

조작 가능 시점의 강조 표시와 레버 당김·복귀는 사용자가 게임에서 확인한다.

## 원화와 후처리

내장 imagegen으로 몸체, 릴 부품, 레버 부품, 버튼 부품, 빛 테두리를 생성했다. [후처리 스크립트](process-ctrl-v5.py)는 생성 원화에서 부품을 잘라 배경을 제거하고, 축소·팔레트 양자화·고립 픽셀 정리를 한 뒤 상태별 색과 프레임 위치를 맞춘다. 원화 작업 폴더는 `%USERPROFILE%/.codex/generated_images/01a24555-6477-7b32-aa9b-e4cccc28ed8d/`이며 파일명과 SHA-256은 픽셀 지표에 기록했다.

<details>
<summary>몸체 생성 프롬프트</summary>

```text
Use case: game pixel art sprites. Match the supplied Yutochess Korean lacquer UI style reference in clean, coarse pixel clusters. Straight-on orthographic, face camera. Use midnight navy #181E2E and #0E101A, deep lacquer teal #014346, muted jade #215950 #447058 #82BB9D, aged bronze #7A5A2A and #CFA24C, clear gold #FDC749, warm ivory #F6EEDC, cinnabar #962828 #E85C34 when relevant. Flat hard-edged colors only, no pixel noise, dithering, scanlines, gradients, normals, slanted perspective, or text labels. Solid flat pure magenta #FF00FF wherever no sprite exists, for keyed extraction, with no ground shadow or tint. Make large and clean, final art is drastically downsampled.
Input image: style reference only.
One centered square pixel-art UI body faceplate only, for a transparent-corner 48×48 NES 9-slice with 12px corner caps. Fill about 82% of the square source canvas, exact square silhouette including small stepped/chamfered corners and entire body visible. Completely flat solid dark teal lacquer across entire center (at least inner ~80% of body) to carry separate pieces. Border only: a slim aged bronze and muted gold band and deep ink edge, Korean squared corner joinery inspired by the reference, all detail confined to small corners and straight frame no wider than 4 target pixels. Long uninterrupted perfectly straight flat bands; no dot rivets, no center/seam decoration, no repeating dots, no markings, no holes, empty filled body. Almost rectangular long stretches with small corner steps. Uniform thickness along each side. No art or extras outside panel.
```

</details>

<details>
<summary>릴 생성 프롬프트</summary>

```text
Use case: game pixel art sprites. Match the supplied Yutochess Korean lacquer UI style reference in clean, coarse pixel clusters. Straight-on orthographic, face camera. Use midnight navy #181E2E and #0E101A, deep lacquer teal #014346, muted jade #215950 #447058 #82BB9D, aged bronze #7A5A2A and #CFA24C, clear gold #FDC749, warm ivory #F6EEDC, cinnabar #962828 #E85C34 when relevant. Flat hard-edged colors only, no pixel noise, dithering, scanlines, gradients, normals, slanted perspective, or text labels. Solid flat pure magenta #FF00FF wherever no sprite exists, for keyed extraction, with no ground shadow or tint. Make large and clean, final art is drastically downsampled.
Input image: style reference only.
Generate a production source atlas on one square pure magenta canvas. Six isolated sprites centered in an evenly spaced 3-column by 2-row grid with wide empty gutters, all fully visible. Read left to right: first row (1) an empty slot-machine reel well, vertical rectangle in exact aspect 28w:40h, nearly square tiny stepped corners, narrow dull-jade bevel & deep dark navy totally flat interior, subtly aged brass only on lip, no center decor; (2) a single narrow upright solid wooden Yut stick, front-facing large clean chunk of warm honey bronze with warm highlight broad stripe and dark carved edge; (3) plain warm ivory pixel O glyph, thick hollow oval, centered. Second row (4) plain warm ivory thick diagonal pixel X glyph; (5) small recognizable closed bronze padlock front with cutout shackle and dark keyhole, no animation or enclosure; (6) three short graphic vertical broadly stepped bronze motion streaks of different lengths aligned as one compact cluster. Keep the entire shapes separated by wide pure magenta gutters. No numbers or other markings. Very simple silhouette per tile, thick blocks to work on a 28x40 grid.
```

</details>

<details>
<summary>레버 생성 프롬프트</summary>

```text
Use case: game pixel art sprites. Match the supplied Yutochess Korean lacquer UI style reference in clean, coarse pixel clusters. Straight-on orthographic, face camera. Use midnight navy #181E2E and #0E101A, deep lacquer teal #014346, muted jade #215950 #447058 #82BB9D, aged bronze #7A5A2A and #CFA24C, clear gold #FDC749, warm ivory #F6EEDC, cinnabar #962828 #E85C34 when relevant. Flat hard-edged colors only, no pixel noise, dithering, scanlines, gradients, normals, slanted perspective, or text labels. Solid flat pure magenta #FF00FF wherever no sprite exists, for keyed extraction, with no ground shadow or tint. Make large and clean, final art is drastically downsampled.
Input image: style reference only.
Generate a lever part atlas, 2 columns × 2 rows, separate by wide pure magenta gutters, shapes isolated, centered in each cell. Parts to assemble one tall slot lever front view in a 24×76 target frame. Top left: rich cinnabar round knob with stepped silhouette (10×11 target), dark red lower right shading, amber small chunky planar glint, and very short bronze ferrule attached to its center beneath. Top right: long thin perfectly vertical straight bronze shaft, exact straight side edges, width about 1/11 its height, simple lengthwise strips of dark bronze + ochre, flush flat ends, no caps; rod alone. Bottom left: one wide shallow fixed mechanism pedestal (22×21 target) with its visible socket at center top, rectangular subtly chamfered bronze rim, inky teal lacquer, dark bronze feet, socket made of large jade highlights. Bottom right: one isolated empty, thin warm muted gold circular ready-pulse halo outline for the knob, clean stepped arc shapes, ideally two symmetric arcs with small break at top and bottom, no rays or sparks, center transparent key. Assets must match the simple flat block style and fit together at low resolution, floor-facing bottom edge on pedestal is horizontal. No accessories.
```

</details>

<details>
<summary>버튼 생성 프롬프트</summary>

```text
Use case: game pixel art sprites. Match the supplied Yutochess Korean lacquer UI style reference in clean, coarse pixel clusters. Straight-on orthographic, face camera. Use midnight navy #181E2E and #0E101A, deep lacquer teal #014346, muted jade #215950 #447058 #82BB9D, aged bronze #7A5A2A and #CFA24C, clear gold #FDC749, warm ivory #F6EEDC, cinnabar #962828 #E85C34 when relevant. Flat hard-edged colors only, no pixel noise, dithering, scanlines, gradients, normals, slanted perspective, or text labels. Solid flat pure magenta #FF00FF wherever no sprite exists, for keyed extraction, with no ground shadow or tint. Make large and clean, final art is drastically downsampled.
Input image: style reference only.
Generate one 2-column by 2-row source atlas of four independent sprites centered in each cell, all separated by wide pure magenta gutters. Top left: blank button plate, very wide 38w:17h, exactly horizontal edges, small 2-pixel target stepped corners, dark teal lacquer face entirely flat and featureless, restrained dull brass trim slim along top and sides, dark underside. No decoration inside. Top right: one isolated warm ivory check/tick icon, chunky and unmistakable, solid. Bottom left: one isolated aged gold clockwise circular reroll arrow icon, one tip, thick very simple group of pixels. Bottom right: one isolated warm gold traditional square seal stamp icon, broad top knob and thick foot, simple solid silhouette. Icons must stay readable reduced to about 5×6 pixels, no ornament, no tile backgrounds. Use strong negative space. No words, letters or decoration inside the plate.
```

</details>

<details>
<summary>빛 테두리 생성 프롬프트</summary>

```text
Use case: game pixel art sprites. Match the supplied Yutochess Korean lacquer UI style reference in clean, coarse pixel clusters. Straight-on orthographic, face camera. Use midnight navy #181E2E and #0E101A, deep lacquer teal #014346, muted jade #215950 #447058 #82BB9D, aged bronze #7A5A2A and #CFA24C, clear gold #FDC749, warm ivory #F6EEDC, cinnabar #962828 #E85C34 when relevant. Flat hard-edged colors only, no pixel noise, dithering, scanlines, gradients, normals, slanted perspective, or text labels. Solid flat pure magenta #FF00FF wherever no sprite exists, for keyed extraction, with no ground shadow or tint. Make large and clean, final art is drastically downsampled.
Input image: style reference only.
One isolated hollow rectangular pixel-art brass focus outline for the perimeter of a lacquer UI button, 40:19 width-to-height aspect, entirely empty center, 2-step chamfered corners, straight horizontal and vertical edges. One slender color strand, very low-key gold, small differences in gold value permitted in broad continuous blocks. Render the outer rectangle large, about 86% source canvas width, centered with all edges visible. The interior and exterior are both perfectly pure magenta. No dark occlusion, no mist, no second rings, no icons, no starbursts. Hard-edged stepped pixel art intended for the outline of a 40×19 sprite. The outline must read as a continuous single gold filament.
```

</details>

