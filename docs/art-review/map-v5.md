# 윷토체스 맵 부품 v5 검토

`map-v5-*.png` 55개를 제작했다. [리뷰 시트](map-v5-sheet.png)의 상단에는 같은 1-3 성문 배치를 화면 3배 크기로 나란히 놓았다. 하단에는 55개 부품과 도착 표시의 4프레임을 원본의 4배로 확대했다. 시트 상단의 선택지 A·B·C는 레이어 배치를 보여 주기 위한 정적 예시다.

## 파일과 규격

| 부품 | PNG | 원본 규격 |
|---|---:|---|
| 기본·시작·중앙·모서리·관문·벽 칸 | 6 | 12×12 |
| 함정·보물·보너스 오버레이 | 3 | 12×12 |
| 기본 길 4방향 | 4 | 12×12 |
| 선택지별 화살표 8방향 | 24 | 12×12 |
| 선택지별 도착 표시 | 3 | 48×12, 가로 4프레임 |
| 선택지별 미리보기 4방향 | 12 | 12×12 |
| 선택지별 고리 | 3 | 12×12 |

판과 테두리는 해시가 일치하는 v4 PNG를 사용했다. 부품은 v4의 프레임 크기, 3배 배율, 중앙 피벗을 따른다. 화면에서는 한 프레임이 36×36이며, 피벗은 프레임 왼쪽 위를 기준으로 `(6, 6)`이다. [파일 목록과 규격](../detailed-design/assets/pixel-v2/manifest-map-v5.json)

## 이미지 처리

- 기본 칸은 평면으로 두고, 나머지 칸에는 시작 삼각형·중앙 마름모·모서리 L·관문 아치·벽돌 무늬를 넣었다. 오버레이는 X·상자·십자형 별을 각각 쓴다.
- 선택지 A는 민트, B는 주황, C는 금색이다. 화살표와 표시의 외곽선은 `#0E101A` 한 겹이다. 화살표 8방향은 동쪽 원본 한 장을 회전했다. 45° 회전은 12×12 이진 알파에 맞춰 재표본화했으므로 대각선 픽셀 계단은 남는다. 축 대칭은 유지된다.
- 도착 표시는 같은 네 모서리 기호를 사용한다. 1–4번 순서대로 `10px 기본 → 12px 기본 → 12px 밝음 → 10px 밝음`이다. 외곽 경계가 커질 때 각 모서리를 1px씩 바깥으로 이동한다.
- 미리보기 PNG 한 장에는 점선 조각 하나가 들어 있다. 게임과 시트는 경로 구간마다 이 조각을 일정 간격으로 반복한다. 시트에서는 현재 레이어 순서를 따르므로 위·아래 가장자리 칸 일부가 v4 테두리에 가려진다.

## 픽셀 측정

| 64프레임 합계 | v4 | v5 |
|---|---:|---:|
| 같은 색의 상하좌우 이웃이 없는 픽셀 | 262 | 0 |
| 같은 색의 주변 8방향 이웃이 없는 픽셀 | 63 | 0 |
| 반투명 픽셀 | 0 | 0 |
| 팔레트 밖 픽셀 | 0 | 0 |

투명 픽셀을 제외했고 프레임 경계 너머는 이웃에 포함하지 않았다. v5의 프레임별 불투명 색상은 2–3색이다. 화살표의 90° 회전 복제와 기준 축 대칭 불일치는 A·B·C 모두 0건이다. [프레임별 측정값](map-v5-metrics.json)

## 원본과 후처리

이전 Codex 세션에서 내장 imagegen으로 생성한 원본 세 장을 이어받았다. [칸·오버레이 원본](sources/map-v5-generated-cells.png), [표시 원본](sources/map-v5-generated-markers.png), [길 원본](sources/map-v5-generated-paths.png)을 보존했다. 후처리에는 잘라내기, 알파 임계값 적용, 면과 외곽선의 팔레트 정규화, 회전, 프레임 배치, 시트 합성을 사용했다. [후처리 스크립트](process-map-v5.py)

<details>
<summary>Imagegen 프롬프트</summary>

**칸·오버레이**

> Create ONE production source atlas for a Korean yut board game's small tile and overlay sprites, no board art. A square 3 columns by 3 rows grid of 9 isolated sprites. Slots have equal dimensions and exact expected centers at x and y 1/6, 1/2, 5/6 of canvas. Generous transparent gutters, no grid, no words or labeling. Render actual transparency. Treat each tile as a 12×12 pixel art sprite enlarged to fill exactly 70% of its slot. Hard edged chunky block pixels, in the style of an early 8-bit UI inventory sprite, straight-on top down flat solid color. Tile silhouettes are all exact same size perfect squares, straight edges sharp corners. The tile has one native pixel wide very dark #0E101A outline, then completely flat lighter teal #215950 face, centered large single color emblem occupying 55%-65% of the inner face for readability, even empty space around it. No shading, no bevel, no textures, no dithering, no accents, no additional line. Looming unnecessary details must be absent. Fill each slot only with the requested item. Row 1 left to right: blank teal tile with no emblem; teal tile with a big simple squat upward pointing mint #ABE2B9 solid triangle; teal tile with big solid gold #FDC749 diamond emblem. Row 2: teal tile with centered chunky mint L shape; teal tile with big gold gate arch shaped as an upside-down U with negative space visible beneath arch; dark desaturated teal #014346 tile with a centered solid slate #787F96 brick emblem made from two offset large rows, no seams thinner than a pixel. Row 3 are three isolated overlays without tiles: thick coral #E85C34 X with dark 1 pixel outline; gold #FDC749 very simple facing-front treasure chest icon with a contrasting amber lid #CFA24C and dark 1 pixel outline, one latch shape at most; bold cream #F6EEDC four-point star with broad solid arms and dark 1 pixel outline. Overlays are centered and sit well inside cell faces when composited. No gradients, shadows, opacity effects, reflections, fake checkerboard, lettering, numbers or decorative marks. Crisp and extremely restrained. Use the supplied board image solely as a palette reference for the original Korean board game.

**화살표·도착 표시·선택 고리**

> Create ONE production source atlas of three distinctly separated tiny map UI pixel-art sprites for a Korean yut game, transparent square canvas. All three are in one horizontal row centered at x about 1/6, 1/2, 5/6 and at y about 1/2. Very large transparent margins between sprites. No annotation or grid. Each sprite must remain instantly readable after reduction to 12×12. Native pixel art single flat mint #82BB9D face bounded on each exposed edge by one layer of dark navy #0E101A outline. LEFT: a simple chunky flat east/right pointing video game arrow, bold rectangular shaft and broad triangular head, exactly symmetric above and below its horizontal axis, point at right center, left edge flat, broad filled area instead of thin strokes. CENTER: a destination reticle made from FOUR identical wide right-angle L-shaped corner brackets at the four corners of a square. Big completely transparent center and completely transparent gaps (no crosshair). Each bracket has straight orthogonal strokes that are thick, and a thick pair of equal arms. Precise horizontal and vertical symmetry. RIGHT: selected route marker shaped like a bold low-resolution octagonal O ring, exact 4-fold symmetry on the canvas, broad mint stroke and dark inner and outer edge, a completely empty TRANSPARENT center, NO center image. The center blank should be approximately 50% of its full width. For all three icons no shadows, no glows, no highlights, no gray anti-aliasing, no extra pixels, no thin strokes, no fake checkerboard, no lettering. Coarse silhouettes, simple enough for 12×12 pixel art, all in the same exact UI style.

**기본 길·미리보기**

> Create ONE transparent production source atlas of two simple horizontal map-path sprites for a Korean yut board game, as low-resolution flat chunky pixel art enlarged crisply. Square transparent canvas, two isolated assets along center y, with centers x=1/4 and x=3/4, with lots of transparent distance between them. LEFT: a single simple horizontal rectangular connector bar, overall shape roughly four times as wide as high. Face is uniform desaturated mint teal #82BB9D, bounded on all four sides by one layer of very dark navy outline #0E101A. Ends square and flat, all sides straight with sharp square corners. RIGHT: a preview path made of exactly TWO short identical rectangular horizontal dash blocks, at the very same height and exactly equal in size, separated by one small entirely transparent gap. Together the pair is about four times as wide as high. Each block has one dark navy #0E101A stroke around its flat mint #82BB9D interior. Emptiness stays transparent between and around the pair. No rounded ends, no extra graphic or axis, no gradients, no shadow, no grid, no lettering, no labels, no scenery, no lines between dashes, no fake checkerboard. The assets are very small 12×12 game sprites meant to read as a short bar and a repeated short dash respectively.

</details>

## 검토 선택지

1. v5 부품 전체 채택
2. 칸·오버레이 채택 후 길·이동 표시의 수정 범위 지정
3. 이동 표시 채택 후 칸·오버레이의 수정 범위 지정

게임에서의 재생과 테스트는 사용자 검토 항목이다. 이 문서에는 픽셀 측정과 정적 시트만 기록했다.
