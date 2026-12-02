# 불꽃 v5 생성 프롬프트와 제작 기록

생성 수단: 내장 imagegen. 최종 게임 자산은 `scoremorph-v5-*.png` 20개다. 사용자가 다시 첨부한 다른 게임의 화면은 형태 참고로만 사용했고 저장소에 복사하지 않았다. 원화는 `sources/flame-v5-generated.png`에 보존했다.

## 생성 프롬프트

Use case: stylized-concept. Production game asset: ONE animation sprite contact sheet, 4 columns by 2 rows, eight equal square cells on real TRANSPARENT background. Aim for 2048 x 1024 total, each cell 512 x 512, NO gutters, NO labels, NO text, NO numbers, NO drawn checkerboard. Reading order is frames 0..7 of a seamless loop, frame 7 flowing naturally back to frame 0. The supplied tiny screenshot is the MAIN SHAPE AND MOTION REFERENCE: two score rectangles morph into alive bright billowing fire, with thick irregular upward curling and branching tongues and little shoulder curls. Make ONE TEAL/MINT version per cell. Do not copy the screenshot's numbers or UI. Do NOT make three repeated triangular mountain peaks, a crown, grass, equal-height teeth or a regular sine wave. Use an asymmetrical dense body of fire with about five to seven uneven tongues of differing width and height, broad hooked tips, some short and some tall, interlocking lobes, rounded stepped concave notches and small curls. It must look like FIRE, not terrain or leaves. It should feel as organic as the provided reference, with the flame filling the whole top of the lower rectangle rather than detached flame decals. NO separate lid or horizontal dividing line between body and fire. Each cell uses exact same subject alignment: lower calm rectangle x14%..86%, y56%..92%, width72%, height36%, gently rounded bottom corners, totally flat dark teal #02464A; leave lower interior area x18%..82%, y65%..89% EMPTY and the SAME across frames for the game to draw fixed numbers. From that rectangle grow the flames up to y10%..20%, full object stays x10%..90%, all bottom edges at y92%. Inside the upper flames, broad staggered mint #82BB9D and pale mint #ABE2B9 color regions track the curling shape, dark teal transitions organically into them, no straight horizontal color seam. ONLY these three flat opaque colors plus transparent background. Crisp chunky PIXEL ART using consistent big square pixel steps, no antialiasing, no gradients, no glow, no outlines, no shadow, no particles, no smoke. Across the eight frames, different tongues independently elongate, curl sideways, split, collapse and rise, about 2-4 final-native-pixel movement per frame. Bottom rectangle and central lower number zone stay perfectly aligned and completely still. Preserve a cohesive continuous silhouette in each cell. This is the final organic flame source animation for a muted teal and orange pixel game, not a diagram or poster.

## 56×56 변환

`run-test/make_flame_v5.py`가 실제 원화의 각 셀에서 큰 연결 덩어리를 추출한다. 불꽃의 말림과 높이 변화를 표본화하고 3색으로 정리한다. 상단의 말린 틈은 남기고 밑몸통은 조밀하게 연결한다. 청록 원화에서 주황·금색·크림 버전도 같은 실루엣으로 만든다.

- 프레임 56×56, 피벗 아래 중앙 (28,0), nearest 3배.
- box 1장, 점화 6장·연소 8장·진정 6장씩 t1~t3. 종류별 10개 PNG.
- 숫자 영역은 왼쪽 위 기준 (6,38,44,16). 하단 행은 기존 차분한 상자에서 복사한다.
- 점화 마지막 프레임은 연소 첫 프레임을 사용한다. 진정은 연소 마지막 프레임에서 시작하고 상자로 끝난다.
- `flame-v5-preview.png`는 실제 3배 프레임에 숫자를 얹은 아트 시안이다. 게임 캡처가 아니다.
- 픽셀 수치 감사·루프 재생·게임 실행·테스트는 수행하지 않았다. 실제 자연스러움은 사용자가 확인한다.
