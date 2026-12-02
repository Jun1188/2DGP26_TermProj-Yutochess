"""생성 원화를 6종 불꽃 시트와 접합 검수 시트로 정리한다. 게임은 실행하지 않는다.

최초 제작: python run-test/flame_sheet_tools.py --source <imagegen PNG>
재제작: python run-test/flame_sheet_tools.py
아트 수치만 확인: python run-test/flame_sheet_tools.py --audit-only
원화의 축소 픽셀은 manifest-flame.json에 저장하므로 재제작에 원본은 필요 없다.
"""
import argparse
import hashlib
import json
import math
import sys
from collections import deque
from pathlib import Path

sys.dont_write_bytecode = True
from process_flame_sheet import read_png, write_png
import pixelize

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'docs/detailed-design/assets/pixel-v2'
REVIEW = ROOT / 'docs/art-review'
MANIFEST = ASSETS / 'manifest-flame.json'
CLEAR = (0, 0, 0, 0)
DARK = (14, 16, 26, 255)
RAMPS = {
    'yut': ('#215950', '#82BB9D', '#ABE2B9'),
    'cell': ('#E85C34', '#CFA24C', '#FDC749'),
}
HEIGHTS = (10, 17, 24)
GENERATION_PROMPT_V21 = "Use case: precise-object-edit. Asset type: revised source sprite for a Korean yut-game score plate with flame, to reduce to a native 48x48 composite. Reference image 1 is the OLD sheet to correct, reference image 2 is palette/style only (yut card). Generate ONE centered isolated flat teal rounded rectangular SCORE PLATE fused with mint flame. Front view, transparent background, NO text, NO decorative card symbols. Plate has width twice its height, flat empty front, only softly rounded corners, NO rim, NO lip, NO ledge, NO handles, NO pot/cauldron, NO projecting sideways top bar, NO perspective top surface. All rows stay inside the same outer plate side bounds. Plate body dark teal #02464A, top edge muted teal #215950. Flame occupies same width as plate, flame height equals plate height. Three LARGE broad smooth irregular flame tongues, separated by wide readable valleys, growing directly from full plate top, seamless base muted teal #215950, main flame mint #82BB9D, compact inner core pale mint #ABE2B9. Left tongue leans left, tallest center tongue rises and bends right, right tongue leans left; create thick rounded hooked lobes that can visibly sway. Each lobe at its very tip is a blunt broad 3-native-pixel cap, not a needle; lobes 8-14 native px wide at roots. No thin lines, no single-pixel tips, no outlines, no noise, no highlights/gradients, no particles/smoke/glow. EXACTLY flat 2-3 tones in flame, empty plate. Flame roots wrap into rounded top corners inside plate's own total width. Bright upper silhouettes and broad airy valleys readable when reduced. Full object occupies central 75% canvas width and 75% height; generous transparent margins. Output ONE large clean isolated sprite source, no sheet or presentation. Keep clean broad blob look of old flame, but correct plate shape and thicker readable tongues. No animation here; controlled lobe sway and rise/fall will be applied in native-pixel postprocess."
# 인접 끝점 거리는 3 또는 sqrt(5)px. 7→0도 같은 타원 위의 한 단계다.
TIP_DX = (0, 3, 4, 3, 0, -3, -4, -3)
TIP_DY = (-2, -2, 0, 2, 2, 2, 0, -2)
LOBE_SLICES = ((0, 16), (16, 33), (33, 48))
TIP_CENTERS = (18, 32, 46)
TIP_PHASES = (2, 0, 5)
TIP_HEIGHT_OFFSETS = (2, 0, 3)
TIP_WINDOWS = ((8, 25), (25, 40), (40, 56))
GENERATION_PROMPT = "Use case: stylized-concept. Asset type: source sprite for a Pico2D score-box flame, later reduced to a 64x64 composite with a 48x24 box. Create ONE front-facing, centered flat graphic on actual transparent background. Treat the score box and its fire as ONE UNBROKEN OBJECT: a wide low teal rectangular box occupies x=12.5%..87.5%, y=50%..87.5% of square canvas; its top edge at exactly y=50% grows directly upwards into broad mint flame tongues, to y=12.5%. Flame roots the SAME color as the box top, teal #215950; the lower roots cover and wrap ONLY the top outside corners, and the box front is totally empty for game-rendered numbers. Flame and top edge must fuse without a visible boundary or detached layer behind. Box body #02464A with top surface #215950, corner radius equivalent 3 native pixels. Flame only THREE flat colors #215950, #82BB9D, #ABE2B9; use broad mint masses with small pale mint inner lobes, no cream. Three or four chunky rounded asymmetric tongues, gently leaning sideways, smooth generous shapes like Balatro's score-box fire. A broad wave-shaped continuous root across the entire box width, NO horizontal stripe separating fire from box. Style reference is a Korean yut card's muted teal and mint pixel-game palette, but this object has NO decorative card pattern. Sharp flat blob shapes, no strokes, no outlines, no hairline shapes, no holes, no noise, no gradients, no glow, no sparks, no smoke, no text, no numbers, no shadows outside, no checkerboard drawn as pixels. Keep 8 native pixels clear on each side and above; box corners softly stepped and suitable for four-pixel 9-slice. Full object visible, square image. This is a flat clean sprite source, not a presentation or scene."


def rgba(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


def blank(width, height, color=CLEAR):
    return [[color for _ in range(width)] for _ in range(height)]


def save(path, pixels):
    write_png(path, len(pixels[0]), len(pixels), pixels)


def nearest(color, ramp):
    return min(range(len(ramp)), key=lambda i: sum(
        (color[c] - ramp[i][c]) ** 2 * (3, 4, 2)[c] for c in range(3)))


def seed_from_image(source):
    """이 원화의 투명 여백과 상자 정면을 잘라내고 생성된 불꽃 윤곽을 남긴다."""
    width, height, pixels = read_png(source)
    if (width, height) != (1448, 1086):
        raise ValueError('v2.1에 사용한 1448x1086 생성 원화를 지정하십시오.')
    crop_box = [154, 208, 1290, 608]
    x0, y0, x1, y1 = crop_box
    crop = [row[x0:x1] for row in pixels[y0:y1]]
    # 별도 임시 파일 대신 이번 작업 소유의 최종 경로를 변환 작업 공간으로 쓴다.
    scratch = ASSETS / 'flame-yut-t3.png'
    save(scratch, crop)
    pixelize.pixelize(scratch, scratch, 48, grid_h=24,
                      palette_file=ASSETS / 'palette.json')
    _, _, native = read_png(scratch)
    ramp = [rgba(c) for c in RAMPS['yut']]
    seed = [[nearest(p, ramp) if p[3] else -1 for p in row] for row in native]
    # 투명 배경의 독립 잡티만 제외한다. 실제 불꽃의 가장 큰 덩어리를 보존한다.
    remaining = {(x, y) for y in range(24) for x in range(48) if seed[y][x] >= 0}
    groups = []
    while remaining:
        first = min(remaining)
        remaining.remove(first)
        group, todo = {first}, deque([first])
        while todo:
            x, y = todo.popleft()
            for point in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if point in remaining:
                    remaining.remove(point)
                    group.add(point)
                    todo.append(point)
        groups.append(group)
    keep = max(groups, key=len)
    for y in range(24):
        for x in range(48):
            if (x, y) not in keep:
                seed[y][x] = -1
    # 접합부는 두 행의 상자 윗변 색. 중앙 숫자 영역은 별도 상자에 남긴다.
    seed[22:] = [[0] * 48, [0] * 48]
    return seed, [width, height], crop_box


def score_box(kind):
    ramp = [rgba(c) for c in RAMPS[kind]]
    body = rgba('#02464A' if kind == 'yut' else '#E85C34')
    box = blank(48, 24)
    # 윗변도 몸통과 같은 둥근 직사각형 안에 둔다. 가로로 돌출된 턱은 없다.
    for y in range(24):
        inset = (4, 2, 1, 0)[min(y, 23 - y, 3)]
        for x in range(inset, 48 - inset):
            box[y][x] = ramp[0] if y == 0 else body
    if kind == 'cell':
        for y in (23,):
            box[y] = [rgba('#962828') if p[3] else p for p in box[y]]
    return box


def frames(seed, kind, height):
    ramp = [rgba(c) for c in RAMPS[kind]]
    profiles = []
    for x0, x1 in LOBE_SLICES:
        rows = []
        for y in range(22):
            xs = [x for x in range(x0, x1) if seed[y][x] >= 1]
            if xs:
                rows.append((y, min(xs), max(xs)))
        if not rows:
            raise ValueError('원화에서 세 혀의 실루엣을 모두 찾을 수 있어야 합니다.')
        profiles.append(rows)
    result = []
    for frame in range(8):
        image = blank(64, 40)
        for lobe, profile in enumerate(profiles):
            phase = (frame + TIP_PHASES[lobe]) % 8
            top = 32 - height + TIP_HEIGHT_OFFSETS[lobe] + TIP_DY[phase]
            tip = TIP_CENTERS[lobe] + TIP_DX[phase]
            source_tip = (profile[0][1] + profile[0][2]) / 2
            previous = None
            for y in range(top, 30):
                depth = (y - top) / max(1, 29 - top)
                sy, left, right = profile[round(depth * (len(profile) - 1))]
                # 원화의 굵은 갈고리 곡선과 심지를 재표본화한다. 뿌리 변위는 0이다.
                center = round(8 + (left + right) / 2
                               + (tip - 8 - source_tip) * (1 - depth))
                width = max(3, right - left + 1)
                if y == top:
                    center, width = tip, 3
                x0, x1 = TIP_WINDOWS[lobe]
                center = min(x1 - 2, max(x0 + 1, center))
                left_out = max(x0, center - width // 2)
                right_out = min(x1 - 1, center + (width - 1) // 2)
                if previous is not None:
                    left_out = min(left_out, previous[1] - 2)
                    right_out = max(right_out, previous[0] + 2)
                previous = left_out, right_out
                for x in range(left_out, right_out + 1):
                    sx = min(right, max(left, round((left + right) / 2 + x - center)))
                    image[y][x] = ramp[max(1, seed[sy][sx])]
                core = [x for x in range(left_out, right_out + 1) if image[y][x] == ramp[2]]
                if 0 < len(core) < 3:
                    for x in core:
                        image[y][x] = ramp[1]
        # 고정 뿌리는 판 폭 안에서 둥근 윗모서리로 좁아지며 이어진다.
        for y, x0, x1 in ((29, 11, 53), (30, 10, 54), (31, 9, 55)):
            for x in range(x0, x1):
                image[y][x] = ramp[0]
        for y, left_end, right_start in ((32, 11, 52), (33, 9, 54), (34, 8, 55)):
            for x in list(range(8, left_end + 1)) + list(range(right_start, 56)):
                image[y][x] = ramp[0]
        result.append(image)
    return result


def paste(target, source, x0, y0):
    for y, row in enumerate(source):
        for x, color in enumerate(row):
            if color[3]:
                target[y0 + y][x0 + x] = color


def composite(flame, box):
    image = blank(64, 64, DARK)
    paste(image, box, 8, 32)
    paste(image, flame, 0, 0)
    return image


def metrics(image, palette):
    return {
        'off_palette_count': sum(p[3] != 0 and p[:3] not in palette for row in image for p in row),
        'semi_transparent_count': sum(p[3] not in (0, 255) for row in image for p in row),
        'transparent_nonzero_rgb_count': sum(p[3] == 0 and p[:3] != (0, 0, 0) for row in image for p in row),
    }


def component_count(image):
    points = {(x, y) for y, row in enumerate(image) for x, p in enumerate(row) if p[3]}
    count = 0
    while points:
        todo = [points.pop()]
        count += 1
        while todo:
            x, y = todo.pop()
            for point in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if point in points:
                    points.remove(point)
                    todo.append(point)
    return count


def audit():
    colors = json.loads((ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))['colors']
    palette = {rgba(color)[:3] for color in colors}
    result = {}
    for kind in RAMPS:
        bw, bh, box = read_png(ASSETS / f'score-{kind}.png')
        if (bw, bh) != (48, 24):
            raise ValueError(f'score-{kind}: 48x24 상자가 필요합니다.')
        result[f'score-{kind}.png'] = metrics(box, palette)
        for tier in range(1, 4):
            name = f'flame-{kind}-t{tier}.png'
            width, height, sheet = read_png(ASSETS / name)
            if (width, height) != (512, 40):
                raise ValueError(f'{name}: 512x40 시트가 필요합니다.')
            animation = [[row[i * 64:(i + 1) * 64] for row in sheet] for i in range(8)]
            details = []
            for i, image in enumerate(animation):
                points = [(x, y) for y, row in enumerate(image) for x, p in enumerate(row) if p[3]]
                xs, ys = zip(*points)
                overlap = sum(image[y + 32][x + 8][3] != 0 and box[y][x][3] != 0
                              for y in range(8) for x in range(48))
                seam_gaps = sum(image[31][x][3] == 0 for x in range(11, 53))
                merge_mismatches = sum(image[31][x + 8] != box[0][x]
                                       for x in range(48) if box[0][x][3])
                composite_pixels = blank(64, 64)
                paste(composite_pixels, box, 8, 32)
                paste(composite_pixels, image, 0, 0)
                details.append({
                    'frame': i, 'bbox_inclusive': [min(xs), min(ys), max(xs), max(ys)],
                    'opaque_bottom_y': max(ys), 'baseline_drift_px': max(ys) - 34,
                    'attachment_y': 32, 'width_px': max(xs) - min(xs) + 1,
                    'edge_touch_count': sum(image[y][x][3] != 0 for y in range(40) for x in (0, 63))
                                        + sum(image[y][x][3] != 0 for y in (0, 39) for x in range(64)),
                    'box_front_overlap_px': overlap, 'seam_gap_px': seam_gaps,
                    'base_merge_color_mismatch_px': merge_mismatches,
                    'flame_components': component_count(image),
                    'box_flame_components': component_count(composite_pixels),
                })
                tips = []
                caps = []
                for x0, x1 in TIP_WINDOWS:
                    tip_y = min(y for y in range(29) for x in range(x0, x1) if image[y][x][3])
                    cap = [x for x in range(x0, x1) if image[tip_y][x][3]]
                    tips.append([(min(cap) + max(cap)) / 2, tip_y])
                    caps.append(len(cap))
                details[-1]['tip_centers_px'] = tips
                details[-1]['tip_cap_widths_px'] = caps
                runs = []
                for row in image[:29]:
                    run = 0
                    for pixel in row + [CLEAR]:
                        if pixel[3]:
                            run += 1
                        elif run:
                            runs.append(run)
                            run = 0
                details[-1]['min_upper_silhouette_run_px'] = min(runs)
            deltas = [sum(p != q for a, b in zip(animation[i], animation[(i + 1) % 8])
                          for p, q in zip(a, b)) for i in range(8)]
            result[name] = {
                **metrics(sheet, palette), 'frames': details,
                'unique_frames': len({bytes(v for row in f for p in row for v in p) for f in animation}),
                'adjacent_rgba_changed_pixels': deltas,
                'last_to_first_changed_pixels': deltas[-1],
                'loop_delta_within_other_adjacent_max': deltas[-1] <= max(deltas[:-1]),
                'tip_displacement_metric': 'Euclidean native px; independently measured from final PNG in three x windows',
                'tip_displacements_px': [
                    [round(math.dist(details[i]['tip_centers_px'][lobe],
                                     details[(i + 1) % 8]['tip_centers_px'][lobe]), 4)
                     for i in range(8)] for lobe in range(3)],
                'loop_method': '8 integer ellipse poses per lobe; staggered phases; 7->0 is one normal step',
            }
    _, _, review = read_png(REVIEW / 'flame-v2-sheet.png')
    result['flame-v2-sheet.png'] = metrics(review, palette)
    return result


def review_sheet(animations, boxes):
    # 8프레임 옆에 마지막→첫 프레임을 한 번 더 붙여 접합을 직접 비교한다.
    sheet = blank(64 * 10 + 9 * 4 + 8, 6 * 72 + 8, DARK)
    for row, (kind, tier, animation) in enumerate(animations):
        for column, frame in enumerate(animation + [animation[7], animation[0]]):
            paste(sheet, composite(frame, boxes[kind]), 4 + column * 68, 4 + row * 72)
        # 숫자는 게임 리소스에 넣지 않고 문서의 행 순서로 대응한다.
    scaled = [[pixel for pixel in row for _ in range(3)] for row in sheet for _ in range(3)]
    save(REVIEW / 'flame-v2-sheet.png', scaled)


def write_notes(data):
    """v2 최초 제작 기록용. v2.1 main은 write_revision_notes만 호출한다."""
    rows = []
    for kind in RAMPS:
        for tier, height in enumerate(HEIGHTS, 1):
            name = f'flame-{kind}-t{tier}.png'
            item = data['acceptance'][name]
            drift = ','.join(str(f['baseline_drift_px']) for f in item['frames'])
            rows.append(f"| {name} | {height} | {item['off_palette_count']} | "
                        f"{item['semi_transparent_count']} | {drift} | "
                        f"{item['last_to_first_changed_pixels']} / {max(item['adjacent_rgba_changed_pixels'][:-1])} |")
    text = '''# 점수 상자 불꽃 v2 제작 기록

48×24 상자 윗변에서 불꽃이 직접 이어지도록 제작했다. 불꽃은 64×40 셀 8개를 가로로 연결한 512×40 PNG이며, 민트/금빛 각각 t1·t2·t3, 총 6시트·48프레임이다.

## 상자와 불꽃의 접합

- 셀 왼쪽 위를 (0,0)으로 볼 때 상자는 (8,32)에 둔다. 상자 파일은 48×24, 9-slice 모서리는 4px이다. 상자 밑면은 셀 아래로 16px 연장된다. 64×40 셀 안에 상자 전체를 넣지 않는다.
- 불꽃 접합선은 y=32이다. y=30·31의 고정 뿌리는 x=6..57이다. 어깨는 y=32..35에서 좌우 윗모서리의 바깥과 투명한 모서리만 감싼다. 불투명한 상자 정면과 겹치는 픽셀은 0이다.
- 윷 상자 윗변과 뿌리는 #215950, 몸통은 #02464A이다. 불꽃의 나머지 2톤은 #82BB9D·#ABE2B9이다.
- 칸 상자 윗변과 뿌리는 #E85C34이다. 불꽃의 나머지 2톤은 #CFA24C·#FDC749이다. 상자 밑면의 2px는 #962828이다. 테두리는 없다.
- 상자를 먼저 그리고 불꽃을 나중에 그린다. 불꽃을 상자 뒤에 두지 않는다. 숫자는 상자 정면에 그린다. 숫자용 안전 영역은 상자 로컬 (4,4)..(43,19)이다.

## 생성·변환

내장 imagegen으로 투명 배경의 상자+민트 불꽃 원화를 생성했다. 정적인 생성 원화의 윤곽을 사용했으며, 애니메이션은 후처리 코드의 주기적 가로 변형이다. 별도 동작 생성 모델이나 pixelfx를 실행한 결과로 표시하지 않는다. pixelfx·sprite-gen의 프로젝트 구성은 찾지 못해 지정한 pixelize.py와 새 flame_sheet_tools.py를 사용했다. 의존성 추가는 없다.

원화의 불꽃 영역을 잘라 pixelize.pixelize의 고정 팔레트·48×24 최빈값 축소를 적용했다. 실제 원화 크기와 자른 좌표는 manifest의 source_size·source_crop_xyxy에 기록한다. 그 결과를 불꽃 3톤으로 정리하고, 가장 큰 연결 성분을 보존했다. 가로 변형 후 윤곽을 수평 1px 보강해 끝부분이 대각선 한 점만으로 붙거나 분리되지 않게 했다. 원화의 중간색과 음영은 최종 PNG에 남기지 않았다. 상자는 생성 원화의 빈 정면·접합 색·둥근 모서리를 48×24의 단색 면과 4px 모서리 규칙으로 정리했다.

t1·t2·t3 높이는 상자 윗변 위 8·16·24px이다. 프레임 위쪽의 여백은 각각 24·16·8px이다. 8개 위상은 2π·frame/8이며, 위쪽만 최대 2px 흔들리고 밑부분 변위는 0이다. 생성 시드는 없으며 후처리 난수도 없다. 원문 프롬프트·원화 해시·축소 원화 픽셀·pixelize.py 해시는 manifest-flame.json에 기록한다. 원본 경로를 잃어도 manifest의 축소 픽셀로 재제작할 수 있다.

## 아트 수치 확인

아래 수치는 PNG를 읽어 계산했다. 게임 실행·빌드·게임 테스트 결과가 아니다. 마지막 열은 마지막→첫 프레임의 바뀐 픽셀 수 / 나머지 인접 전환의 최대값이다.

| 파일 | 높이 px | 팔레트 밖 | 반투명 | 프레임 0..7 바닥선 변화 px | 루프 전환 / 다른 전환 최대 |
|---|---:|---:|---:|---|---:|
'''
    text += '\n'.join(rows)
    text += '''

모든 프레임의 불투명 최하단은 y=35, 접합선은 y=32, 폭은 52px(x=6..57)이다. 셀 경계에 닿는 픽셀·상자 정면 침범·접합 틈은 각각 0이어야 한다. 불꽃 자체와 상자를 합친 결과는 각각 하나의 연결 성분이어야 한다. 각 시트는 중복 없는 8프레임이다. 상세 좌표와 전환량은 manifest의 acceptance에 보존한다.

검수 시트는 원본 1px=3px의 nearest 확대이며 배경은 #0E101A이다. 행은 위에서 윷 t1,t2,t3 → 칸 t1,t2,t3 순서다. 각 행 왼쪽 8칸은 프레임 0..7이고, 오른쪽 2칸은 프레임 7→0의 재배치다. PNG는 정적 비교 자료이며 실제 속도에서의 지각적 루프 검수는 사용자에게 맡긴다.

## Pico2D 전달 및 사용자 확인

- 열 8 / 행 1 / 셀 64×40 / 8fps 권장 / 반복 재생 / nearest / 알파 0 또는 255.
- Pico2D의 아래쪽 기준 clip 좌표는 (frame*64,0,64,40)이다. 셀 중심은 (32,20), 접합선 피벗은 셀 왼쪽 위 기준 (32,32), 아래쪽 기준 (32,8)이다.
- 상자 왼쪽 위를 기준으로 불꽃 셀 왼쪽 위는 (-8,-32)이다. 3배 표시에서는 (-24,-96)이다. 상자 확대 시 불꽃 전체를 단순 9-slice 하지 말고 접합 위치와 폭을 함께 맞춰야 한다. 현재 자산은 48px 폭 상자 기준이다.
- `python run-test/flame_sheet_tools.py --audit-only`로 아트 수치를 다시 확인할 수 있다. `python run-test/flame_sheet_tools.py`는 manifest의 축소 원화로 본 작업 소유 자산을 재생성한다. 기존 상자 파일은 덮어쓰지 않는다.
- 사용자 실행 확인: 두 상자 위에 각 단계의 8프레임을 8fps로 반복한다. 7→0에서 바닥선이나 폭이 튀지 않는지, 숫자와 모서리가 가려지지 않는지 확인한다. 이 작업에서는 게임을 실행하지 않았다.

추가한 중간 임시 파일은 없다. 생성 서비스의 원본은 서비스 기본 저장 위치에 보존했다. 다른 작업자의 파일·pixelize.py·공용 manifest.json은 수정하거나 커밋하지 않는다.
'''
    (REVIEW / 'flame-v2.md').write_text(text, encoding='utf-8-sig')


def write_revision_notes(data):
    """v2 기록은 보존하고 v2.1 절만 추가하거나 갱신한다."""
    path = REVIEW / 'flame-v2.md'
    previous = path.read_text(encoding='utf-8-sig').split('\n## v2.1 수정')[0]
    text = '''

## v2.1 수정

앞의 v2 설명과 수치는 이전 제작 기록이다. 아래 내용이 현재 자산에 적용된다.

### 판과 불꽃

- score-yut·score-cell은 48×24의 평평한 둥근 판이다. 윗면 투시, 손잡이, 좌우 돌출 턱은 없다. 판의 4px 모서리와 숫자 안전 영역 (4,4)..(43,19)은 유지한다.
- 불꽃은 64×40 셀, 8프레임 가로 시트다. 판은 여전히 셀 좌표 (8,32)에 둔다. 접합선 y=32, 고정 최하단 y=34, 전체 폭 48px(x=8..55)이다. 뿌리가 판 폭 밖으로 튀어나오지 않는다.
- 고정 뿌리는 y=29의 x=11..52, y=30의 x=10..53, y=31의 x=9..54이다. 윗모서리 감싸기는 y=32에서 x=8..11와 52..55, y=33에서 x=8..9와 54..55, y=34에서 x=8와 55만 차지한다. 판의 불투명 정면과 숫자 영역을 덮지 않는다.
- 윷 불꽃 3톤은 #215950·#82BB9D·#ABE2B9, 칸 불꽃 3톤은 #E85C34·#CFA24C·#FDC749이다. 판의 접합 색은 불꽃의 첫 번째 톤과 같다. 모든 혀 끝은 최소 3px 폭의 뭉툭한 덩어리다. 외곽선·잔선·입자·연기는 없다.
- 실제 최고 높이는 t1 9~12px, t2 16~19px, t3 23~26px로 상승·하강한다. 정확한 프레임별 최고 높이는 아래 표와 manifest에 기록한다. t3는 판 높이 24px에 가깝다.

### 생성·축소·움직임

내장 imagegen으로 이전 시트와 윷 카드 뒷면을 참조해 판과 굵은 세 혀의 새 원화를 생성했다. 생성 원화의 경로·SHA256·크기·원문 프롬프트는 manifest에 있다. CLI/API나 별도 동작 모델은 사용하지 않았다.

1448×1086 원화에서 (154,208)..(1290,608)을 잘라 pixelize.py의 고정 팔레트 최빈값 축소로 48×24를 만들었다. 이 축소 원화에서 왼쪽·중앙·오른쪽 혀를 나누고, 각 행의 곡선 폭과 내부 심지를 다시 표본화했다. 최소 끝 폭과 행 사이 연결 폭을 3px로 보강했다. 새 그림을 수학 도형으로 대체하지 않았으며, 동작만 결정적인 후처리로 만들었다.

각 혀 끝은 정수 좌표 타원 8점을 돈다. dx=[0,3,4,3,0,-3,-4,-3], dy=[-2,-2,0,2,2,2,0,-2]이며 세 혀의 위상은 [2,0,5]다. 뿌리는 고정하고 위쪽 윤곽과 높이·심지까지 함께 변형한다. 끝점 변위는 진폭이 아니라 인접 프레임의 실제 끝 중심 간 유클리드 거리다. 아래 배열은 모두 0→1,1→2,2→3,3→4,4→5,5→6,6→7,7→0 순서다.

### 최종 PNG 수치

요청한 정적 자산 수치 확인을 수행했다. 게임 테스트·실시간 재생 결과는 아니다. 같은 티어의 민트·금빛 시트는 색만 다르고 좌표는 같다.

| 티어 | 최고 높이 0..7 (px) | 왼쪽 끝 변위 (px) | 중앙 끝 변위 (px) | 오른쪽 끝 변위 (px) |
|---|---|---|---|---|
'''
    for tier in range(1, 4):
        item = data['acceptance'][f'flame-yut-t{tier}.png']
        heights = ', '.join(str(32 - f['bbox_inclusive'][1]) for f in item['frames'])
        moves = [' / '.join(f'{v:g}' for v in values) for values in item['tip_displacements_px']]
        text += f"| t{tier} | {heights} | {' | '.join(moves)} |\n"
    text += '\n| PNG | 팔레트 밖 | 반투명 | 바닥선 변화 0..7 (px) | 폭 0..7 (px) | 7→0 바뀐 픽셀 / 다른 인접 최대 |\n|---|---:|---:|---|---|---|\n'
    for name, item in data['acceptance'].items():
        frames_data = item.get('frames')
        drift = ','.join(str(f['baseline_drift_px']) for f in frames_data) if frames_data else '해당 없음'
        widths = ','.join(str(f['width_px']) for f in frames_data) if frames_data else '해당 없음'
        loop = f"{item['last_to_first_changed_pixels']} / {max(item['adjacent_rgba_changed_pixels'][:-1])}" if frames_data else '해당 없음'
        text += f"| {name} | {item['off_palette_count']} | {item['semi_transparent_count']} | {drift} | {widths} | {loop} |\n"
    text += '''
프레임별 끝 좌표·끝 폭·위쪽 실루엣 최소 폭·연결 성분·상자 정면 침범·접합 틈·셀 경계 접촉·중복 프레임·모든 인접 전환량은 manifest의 acceptance에 기록했다. 7→0도 타원의 한 단계이며, 비교용 시트의 마지막 두 열에 7·0을 다시 배치했다. 정적 수치는 지각적인 재생 판정을 대신하지 않는다.

검수 시트는 위에서 윷 t1,t2,t3 → 칸 t1,t2,t3의 6행이다. 모든 프레임은 자기 판 위에 합성했다. 원본 1px=3px nearest 확대다. 첫 8열은 0..7, 마지막 2열은 7→0이다. 리소스에는 글자·숫자를 넣지 않았다.

### 사용자에게 맡기는 재생 확인

게임 실행·빌드·재생 테스트는 하지 않았다. 사용자는 각 티어를 8fps·nearest·3배로 재생하고 7→0에서 튀지 않는지, 세 혀의 좌우 흔들림과 상승·하강이 보이는지, 판이 솥처럼 보이지 않는지 확인한다. 숫자를 올려 정면 안전 영역도 확인한다. `python run-test/flame_sheet_tools.py --audit-only`는 PNG 수치 재확인용이며, 기본 명령은 현재 manifest의 원화로 판까지 재생성한다.

추가 임시 파일은 없다. 생성 서비스 원본은 기본 저장 위치에 보존한다. 다른 작업자의 자산·공용 manifest·pixelize.py는 수정하지 않는다. 텍스트와 스크립트는 UTF-8 BOM으로 저장한다.
'''
    path.write_text(previous.rstrip() + text, encoding='utf-8-sig')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args()
    if args.audit_only:
        print(json.dumps(audit(), ensure_ascii=False, indent=2))
        return
    ASSETS.mkdir(parents=True, exist_ok=True)
    REVIEW.mkdir(parents=True, exist_ok=True)
    if args.source:
        seed, source_size, source_crop = seed_from_image(args.source)
        data = {
            'schema': 1, 'generator': 'built-in image_gen; deterministic native postprocess',
            'generation_prompt': GENERATION_PROMPT_V21, 'transparent_background': True,
            'source_path': str(args.source),
            'source_sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(),
            'source_size': source_size, 'source_crop_xyxy': source_crop,
            'native_seed_size': [48, 24], 'native_seed_indices': seed,
            'seed_palette': list(RAMPS['yut']), 'transparent_index': -1,
        }
    else:
        data = json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
        seed = data['native_seed_indices']
    animations, boxes = [], {}
    for kind in RAMPS:
        box_path = ASSETS / f'score-{kind}.png'
        save(box_path, score_box(kind))
        _, _, boxes[kind] = read_png(box_path)
        for tier, height in enumerate(HEIGHTS, 1):
            animation = frames(seed, kind, height)
            save(ASSETS / f'flame-{kind}-t{tier}.png', [sum(rows, []) for rows in zip(*animation)])
            animations.append((kind, tier, animation))
    review_sheet(animations, boxes)
    data.update({
        'pixelize_sha256': hashlib.sha256((ROOT / 'run-test/pixelize.py').read_bytes()).hexdigest(),
        'postprocess_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'schema': 2, 'revision': '2.1',
        'generation_prompt': GENERATION_PROMPT_V21, 'transparent_background': True,
        'pixelize_parameters': {'grid_w': 48, 'grid_h': 24, 'palette_file': 'palette.json'},
        'frame_size': [64, 40], 'sheet_size': [512, 40], 'columns': 8, 'rows': 1,
        'fps': 8, 'loop': True, 'filter': 'nearest', 'display_scale': 3,
        'pivot_top_left_px': [32, 32], 'box_top_left_in_frame_px': [8, 32],
        'attachment_y': 32, 'opaque_bottom_y': 34, 'opaque_width_px': 48,
        'tier_heights_px': list(HEIGHTS), 'flame_palettes': RAMPS,
        'tip_dx': TIP_DX, 'tip_dy': TIP_DY, 'tip_phases': TIP_PHASES,
        'tip_centers_x': TIP_CENTERS, 'tip_height_offsets': TIP_HEIGHT_OFFSETS,
        'tip_measurement_x_windows': TIP_WINDOWS, 'minimum_tongue_width_px': 3,
        'reference_images': ['docs/art-review/flame-v2-sheet.png (previous v2)',
                             'run-test/assets/yut-card-back.png (palette/style)'],
        'generation_seed': None, 'postprocess_randomness': False,
        'box_size': [48, 24], 'nine_slice_corners_px': 4,
        'loop_check': 'static frame 7->0 pair in review PNG plus all adjacent pixel deltas; user playback pending',
        'game_launched': False, 'acceptance': audit(),
    })
    data['tier_actual_max_heights_px_per_frame'] = {
        f't{tier}': [32 - frame['bbox_inclusive'][1]
                    for frame in data['acceptance'][f'flame-yut-t{tier}.png']['frames']]
        for tier in (1, 2, 3)
    }
    data['artifact_sha256'] = {
        str(path.relative_to(ROOT)).replace('\\', '/'): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(ASSETS.glob('flame-*.png'))
        if path.name in {f'flame-{kind}-t{tier}.png' for kind in RAMPS for tier in (1, 2, 3)}
    }
    for path in [ASSETS / 'score-yut.png', ASSETS / 'score-cell.png', REVIEW / 'flame-v2-sheet.png']:
        data['artifact_sha256'][str(path.relative_to(ROOT)).replace('\\', '/')] = hashlib.sha256(path.read_bytes()).hexdigest()
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    write_revision_notes(data)
    print(json.dumps({name: {k: v for k, v in item.items() if k != 'frames'}
                      for name, item in data['acceptance'].items()}, ensure_ascii=False, indent=2))


SCOREBOX_HEIGHTS = (0, 10, 18, 26)
SCOREBOX_BODY = {'yut': '#02464A', 'cell': '#E85C34'}
SCOREBOX_CROP = (72, 198, 1158, 670)
SCOREBOX_PROMPT = "Use case: precise-object-edit. Asset type: source sprite for a Korean yut-game combined scorebox plate-and-fire animation, later reduced to 56x50 native pixels. Reference images: docs/art-review/vfx-v2-sheet.png is the faulty old separated output; docs/art-review/flame-v2-sheet.png is shape inspiration only; run-test/assets/yut-card-back.png is palette/style only. Create ONE large isolated combined sprite, front view, actual transparent background, no sheet, no labels. A perfectly flat dark teal #02464A rounded rectangular plate width exactly twice height, completely empty broad front for digits. NO lip, ledge, raised rim, border, outline, perspective top, handles, pot. Broad mint flame grows DIRECTLY FROM THE PLATE'S TOP EDGE and fuses into its top 3 native pixels and rounded top corners; continuous silhouette, ZERO gap, NO separately drawn curled base strip, NO horizontal band between flame and plate. Three broad asymmetric soft flame tongues, tallest center rises about plate height, side tongues slightly lower. Blunt tips at least 3 native pixels wide and thick roots 10-16 native px; smooth flat blobs, strong simple broad curves and wide valleys, no tiny curls, needle tips, hairs, thin lines, holes, particles, sparks, glow, gradients, antialias texture, shadow. Flame main mint #82BB9D, small chunky pale-mint inner lobes #ABE2B9, base fades via a single flat teal #215950 mass into plate. 2-3 flat tones only. The source flame silhouette will be sampled and animated deterministically with 2-4 native px tip motions in 8 cyclic phases; no animation in this source. Flame stays within the plate side bounds; corners wrapped inside bounds, plate bottom perfectly level. Full object centered with generous transparent margins on every side, object aspect about 48:50. Keep all digits/text/decorations absent. Prioritize one uninterrupted object and an extremely clean flat broad flame shape."


def scorebox_seed(source, crop):
    """생성 원화의 불꽃만 축소한다. 작업 공간도 허용된 최종 경로만 쓴다."""
    width, height, pixels = read_png(source)
    x0, y0, x1, y1 = crop
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError('원화 안의 crop 좌표가 필요합니다.')
    scratch = ASSETS / 'scorebox-yut-t3.png'
    save(scratch, [row[x0:x1] for row in pixels[y0:y1]])
    pixelize.pixelize(scratch, scratch, 48, grid_h=26,
                      palette_file=ASSETS / 'palette.json')
    _, _, native = read_png(scratch)
    ramp = [rgba(c) for c in RAMPS['yut']]
    # 청록 뿌리 띠는 사용하지 않는다. 생성된 민트 윤곽과 심지만 보존한다.
    seed = [[nearest(p, ramp) if p[3] else -1 for p in row] for row in native]
    return seed, [width, height]


def scorebox_plate(kind):
    plate = blank(56, 24)
    for y in range(24):
        inset = (4, 2, 1, 0)[min(y, 23 - y, 3)]
        for x in range(4 + inset, 52 - inset):
            plate[y][x] = rgba(SCOREBOX_BODY[kind])
    return plate


def scorebox_frames(seed, kind, tier):
    height = SCOREBOX_HEIGHTS[tier]
    plate = scorebox_plate(kind)
    if tier == 0:
        return [plate]
    profiles = []
    for x0, x1 in LOBE_SLICES:
        profile = []
        for y, row in enumerate(seed):
            xs = [x for x in range(x0, x1) if row[x] >= 1]
            if xs:
                profile.append((y, min(xs), max(xs)))
        if not profile:
            raise ValueError('새 원화에 굵은 민트 혀 세 개가 필요합니다.')
        profiles.append(profile)
    animation = []
    windows = ((4, 21), (21, 36), (36, 52))
    for frame in range(8):
        image = blank(56, height + 24)
        for lobe, profile in enumerate(profiles):
            phase = (frame + TIP_PHASES[lobe]) % 8
            top = TIP_HEIGHT_OFFSETS[lobe] + TIP_DY[phase] + 2
            tip = (14, 28, 42)[lobe] + TIP_DX[phase]
            source_tip = sum(profile[0][1:]) / 2
            previous = None
            for y in range(top, height):
                depth = (y - top) / max(1, height - 1 - top)
                sy, left, right = profile[round(depth * (len(profile) - 1))]
                center = round(4 + (left + right) / 2
                               + (tip - 4 - source_tip) * (1 - depth))
                width = max(3, right - left + 1)
                if y == top:
                    center, width = tip, 3
                low, high = windows[lobe]
                center = max(low + 1, min(high - 2, center))
                start = max(low, center - width // 2)
                end = min(high - 1, center + (width - 1) // 2)
                if previous:
                    start = min(start, previous[1] - 2)
                    end = max(end, previous[0] + 2)
                previous = start, end
                core = []
                for x in range(start, end + 1):
                    sx = max(left, min(right, round((left + right) / 2 + x - center)))
                    tone = max(1, seed[sy][sx])
                    image[y][x] = rgba(RAMPS[kind][tone])
                    if tone == 2:
                        core.append(x)
                if 0 < len(core) < 3:
                    for x in core:
                        image[y][x] = rgba(RAMPS[kind][1])
        # 같은 불꽃 면을 판 윗변의 40px까지 잇는다. 별도 뿌리 색/띠는 없다.
        for x in range(8, 48):
            if not image[height - 1][x][3]:
                image[height - 1][x] = rgba(RAMPS[kind][1])
        # 판 폭 밖으로 돌출되는 턱 없이 둥근 윗모서리 안으로 밑동을 넣는다.
        for y in range(max(0, height - 2), height):
            for x in list(range(8)) + list(range(48, 56)):
                image[y][x] = CLEAR
        # 밑동의 아래 3px는 판과 색/형상을 공유한다. t0까지 판 24행 전체가 같다.
        paste(image, plate[:3], 0, height)
        paste(image, plate, 0, height)
        animation.append(image)
    return animation


def scorebox_audit():
    colors = json.loads((ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))['colors']
    palette = {rgba(c)[:3] for c in colors}
    result = {}
    for kind in RAMPS:
        _, _, reference = read_png(ASSETS / f'scorebox-{kind}-t0.png')
        for tier, flame_height in enumerate(SCOREBOX_HEIGHTS):
            name = f'scorebox-{kind}-t{tier}.png'
            width, height, sheet = read_png(ASSETS / name)
            count = 1 if tier == 0 else 8
            if (width, height) != (56 * count, 24 + flame_height):
                raise ValueError(f'{name}: 지정한 프레임 크기와 다릅니다.')
            animation = [[row[i * 56:(i + 1) * 56] for row in sheet] for i in range(count)]
            details = []
            for frame, image in enumerate(animation):
                plate = image[-24:]
                points = [(x, y) for y, row in enumerate(image) for x, p in enumerate(row) if p[3]]
                mismatch_rows = [sum(p != q for p, q in zip(row, ref))
                                 for row, ref in zip(plate, reference)]
                tips, caps, runs = [], [], []
                if tier:
                    for x0, x1 in ((4, 21), (21, 36), (36, 52)):
                        tip_y = min(y for y in range(flame_height - 2)
                                    for x in range(x0, x1) if image[y][x][3])
                        xs = [x for x in range(x0, x1) if image[tip_y][x][3]]
                        tips.append([(min(xs) + max(xs)) / 2, tip_y])
                        caps.append(len(xs))
                    for row in image[:flame_height - 2]:
                        run = 0
                        for p in row + [CLEAR]:
                            if p[3]:
                                run += 1
                            elif run:
                                runs.append(run)
                                run = 0
                plate_bytes = bytes(v for row in plate for p in row for v in p)
                details.append({
                    'frame': frame, 'plate_row_mismatches_px': mismatch_rows,
                    'plate_mismatches_px': sum(mismatch_rows),
                    'plate_rgba_sha256': hashlib.sha256(plate_bytes).hexdigest(),
                    'opaque_bottom_y': max(y for x, y in points),
                    'flame_height_px': flame_height - min(y for x, y in points) if tier else 0,
                    'combined_components': component_count(image),
                    'seam_gap_px': sum(not image[flame_height - 1][x][3] or not image[flame_height][x][3]
                                       for x in range(8, 48)) if tier else 0,
                    'side_edge_touch_count': sum(row[x][3] != 0 for row in image for x in (0, 55)),
                    'tip_centers_px': tips, 'tip_cap_widths_px': caps,
                    'min_upper_silhouette_run_px': min(runs) if runs else None,
                })
            deltas = [sum(p != q for a, b in zip(animation[i], animation[(i + 1) % count])
                          for p, q in zip(a, b)) for i in range(count)]
            result[name] = {
                **metrics(sheet, palette), 'frame_size': [56, height],
                'sheet_size': [width, height], 'frame_count': count, 'frames': details,
                'all_plate_rows_identical_to_t0': all(d['plate_mismatches_px'] == 0 for d in details),
                'unique_frames': len({bytes(v for row in f for p in row for v in p) for f in animation}),
                'adjacent_changed_pixels_including_7_to_0': deltas,
                'tip_displacements_px': [[round(math.dist(details[i]['tip_centers_px'][lobe],
                                              details[(i + 1) % count]['tip_centers_px'][lobe]), 4)
                                          for i in range(count)] for lobe in range(3)] if tier else [],
            }
    _, _, review = read_png(REVIEW / 'scorebox-v2-sheet.png')
    result['scorebox-v2-sheet.png'] = metrics(review, palette)
    return result


def scorebox_review(animations):
    # 정확히 8열: t0만 비교를 위해 같은 단일 프레임을 8번 배치한다.
    sheet = blank(8 * 60 + 4, sum(h + 24 + 8 for h in SCOREBOX_HEIGHTS) * 2 + 4, DARK)
    y0 = 4
    for kind, tier, frames_data in animations:
        for column in range(8):
            paste(sheet, frames_data[column % len(frames_data)], 4 + column * 60, y0)
        y0 += SCOREBOX_HEIGHTS[tier] + 24 + 8
    scaled = [[p for p in row for _ in range(3)] for row in sheet for _ in range(3)]
    save(REVIEW / 'scorebox-v2-sheet.png', scaled)


def scorebox_notes(block):
    text = '\n\n## v2.2 일체형\n\n'
    text += ('판과 불꽃을 함께 담은 scorebox-*.png 8종을 추가했다. 기존 분리형 파일은 보존한다. '
             '이 절은 새 일체형 자산에만 적용한다.\n\n'
             '- 원본 프레임 폭은 56px, 판은 x=4..51의 48×24px다. 판 아래 여백은 없다. '
             't0=56×24, t1=56×34, t2=56×42, t3=56×50. t0는 1프레임, 나머지는 가로 8프레임이다.\n'
             '- 윷 판 #02464A, 불꽃 #82BB9D·#ABE2B9. 칸 판 #E85C34(주황), 불꽃 #CFA24C·#FDC749. '
             '각 종류는 3색만 쓴다. 판은 돌출 턱·윗면·외곽선 없는 평평한 둥근 면이다.\n'
             '- 판의 상단 3px는 불꽃 밑동과 같은 면을 공유한다. 모서리 감싸기도 판의 둥근 윤곽 안에 둔다. '
             '판 위의 별도 청록/주황 받침 띠를 만들지 않는다. 판 전체 24행은 종류별 t0에서 고정한다. '
             '불꽃 색은 숫자 영역으로 내려오지 않는다. 판 로컬 (4,4)..(43,19)는 비어 있다.\n'
             '- 모든 프레임은 판 밑면 기준으로 정렬한다. 시트별 판 최하단 y는 23·33·41·49다. '
             '티어 전환 시 시트 중심 대신 아래쪽 중앙 피벗 (28,0)을 사용한다(Pico2D 아래쪽 기준).\n\n'
             '### 생성과 변환\n\n'
             '내장 imagegen으로 결합 원화를 생성했다. 참조는 vfx-v2-sheet.png·flame-v2-sheet.png와 '
             'yut-card-back.png다. 원문 프롬프트·생성 원화 경로/해시·crop은 manifest의 scorebox_v22에 있다. '
             '해당 crop을 pixelize.py의 최빈값 축소로 48×26 격자와 고정 16색에 맞추고, 생성된 민트 혀의 '
             '윤곽·심지를 표본화했다. 별도 sprite-gen·pixelfx 경로는 프로젝트에서 찾지 못해 지정한 '
             'flame_sheet_tools.py로 결정적 움직임을 만들었다. 외부 동작 생성 모델을 실행한 결과는 아니다.\n\n'
             '프레임 위상은 8단계 정수 타원이며 세 혀의 위상을 다르게 한다. 끝의 폭은 최소 3px다. '
             '7→0도 같은 타원의 한 단계다. 정적 수치와 실제 재생 평가는 구분한다.\n\n'
             '### PNG에서 계산한 수치\n\n'
             '| 종류/티어 | 프레임 | 시트 | 불꽃 높이 0..7 (px) | 판 불일치 px | 팔레트 밖 | 반투명 |\n'
             '|---|---|---|---|---:|---:|---:|\n')
    for name, item in block['acceptance'].items():
        if not name.startswith('scorebox-') or 'frames' not in item:
            continue
        heights = ','.join(str(f['flame_height_px']) for f in item['frames'])
        size = lambda values: '×'.join(str(v) for v in values)
        text += (f"| {name} | {size(item['frame_size'])} | {size(item['sheet_size'])} | {heights} | "
                 f"{sum(f['plate_mismatches_px'] for f in item['frames'])} | {item['off_palette_count']} | "
                 f"{item['semi_transparent_count']} |\n")
    text += ('\n판 24행 전체의 RGBA를 프레임별로 t0와 비교했다. 행별 불일치 수와 판 해시, 연결 성분, '
             '접합 틈, 좌우 셀 경계, 혀 끝 폭·이동, 모든 인접 전환량(7→0 포함)은 manifest에 기록한다. '
             '불꽃 최고점이 캔버스 맨 위 y=0에 닿는 프레임은 지정한 최대 높이를 채운 정상 결과다.\n\n'
             '검수 시트는 3배 nearest, 8열×8행이다. 위에서 윷 t0,t1,t2,t3 → 칸 t0,t1,t2,t3, '
             '열은 프레임 0..7이다. t0행만 단일 프레임을 반복 표시한다.\n\n'
             '### 사용자에게 맡기는 실행 확인\n\n'
             '빌드·게임·애니메이션 재생 테스트는 실행하지 않았다. 사용자는 한 프레임 전체를 '
             '`clip_draw(frame*56,0,56,H)`로 읽고, 아래쪽 중앙 피벗·nearest·3배·8fps로 재생한다. '
             '판/불꽃의 추가 합성은 필요 없다. t0→t3 전환에서 판과 숫자가 고정되는지, 7→0이 자연스러운지 '
             '확인한다. `python -B run-test/flame_sheet_tools.py --audit-only`는 새 PNG의 정적 수치만 다시 읽는다. '
             '기본 명령은 manifest의 축소 원화로 새 일체형 파일만 재생성한다. 이전 main은 제작 이력으로 보존하며 '
             '현재 진입점에서는 호출하지 않는다.\n\n'
             'Git 명령은 실행하지 않았다. 문서·스크립트·manifest는 UTF-8 BOM이다. '
             '추가한 임시 파일은 없다. imagegen 서비스의 생성 원본은 기본 저장 위치에 보존한다.\n')
    path = REVIEW / 'flame-v2.md'
    # 이전 문서 바이트를 그대로 유지하고 새 절만 덧붙인다.
    path.write_bytes(path.read_bytes() + text.encode('utf-8'))


def main_v22():
    parser = argparse.ArgumentParser(description='v2.2 일체형 점수 상자만 제작한다.')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--crop', type=int, nargs=4, default=SCOREBOX_CROP)
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args()
    if args.audit_only:
        print(json.dumps(scorebox_audit(), ensure_ascii=False, indent=2))
        return
    data = json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
    if args.source:
        seed, source_size = scorebox_seed(args.source, args.crop)
        block = {
            'revision': '2.2', 'source_path': str(args.source), 'source_size': source_size,
            'source_sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(),
            'source_crop_xyxy': list(args.crop), 'native_seed_size': [48, 26],
            'native_seed_indices': seed, 'generation_prompt': SCOREBOX_PROMPT,
            'generator': 'built-in image_gen; image-derived profiles; deterministic integer-phase motion',
            'reference_images': ['docs/art-review/vfx-v2-sheet.png', 'docs/art-review/flame-v2-sheet.png',
                                 'run-test/assets/yut-card-back.png'],
            'transparent_background': True, 'random_seed': None, 'postprocess_randomness': False,
        }
    else:
        block = data['scorebox_v22']
        seed = block['native_seed_indices']
    animations, entries = [], {}
    for kind in RAMPS:
        for tier, height in enumerate(SCOREBOX_HEIGHTS):
            animation = scorebox_frames(seed, kind, tier)
            name = f'scorebox-{kind}-t{tier}.png'
            save(ASSETS / name, [sum(rows, []) for rows in zip(*animation)])
            animations.append((kind, tier, animation))
            entries[name] = {
                'frame_size': [56, height + 24], 'frame_count': len(animation),
                'sheet_size': [56 * len(animation), height + 24], 'columns': len(animation), 'rows': 1,
                'plate_xywh_top_left': [4, height, 48, 24], 'flame_max_height_px': height,
                'root_overlap_plate_rows': [0, 1, 2] if tier else [],
                'plate_color': SCOREBOX_BODY[kind], 'flame_colors': list(RAMPS[kind][1:]),
                'pivot_bottom_left_px': [28, 0], 'fps': 8 if tier else 0,
                'loop': bool(tier), 'filter': 'nearest', 'display_scale': 3,
                'sha256': hashlib.sha256((ASSETS / name).read_bytes()).hexdigest(),
            }
    scorebox_review(animations)
    block.update({
        'entries': entries, 'acceptance': scorebox_audit(),
        'plate_identity_scope': 'all 24 rows, RGBA including transparent corners and 4px side margins; all frames and tiers within each kind versus t0',
        'pixelize_parameters': {'grid_w': 48, 'grid_h': 26, 'palette_file': 'palette.json'},
        'postprocess_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'pixelize_sha256': hashlib.sha256((ROOT / 'run-test/pixelize.py').read_bytes()).hexdigest(),
        'tip_dx': TIP_DX, 'tip_dy': TIP_DY, 'tip_phases': TIP_PHASES,
        'review': {'path': 'docs/art-review/scorebox-v2-sheet.png', 'scale': 3, 'filter': 'nearest',
                   'row_order': ['yut-t0', 'yut-t1', 'yut-t2', 'yut-t3', 'cell-t0', 'cell-t1', 'cell-t2', 'cell-t3'],
                   'columns': list(range(8)), 't0_repeated_for_comparison_only': True},
        'game_launched': False, 'build_run': False, 'playback_checked': False,
    })
    data['scorebox_v22'] = block
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    if '\n## v2.2 일체형' not in (REVIEW / 'flame-v2.md').read_text(encoding='utf-8-sig'):
        scorebox_notes(block)
    print(json.dumps({name: {k: v for k, v in item.items() if k != 'frames'}
                      for name, item in block['acceptance'].items()}, ensure_ascii=False, indent=2))


V23_SLICES = ((0, 18), (18, 36), (36, 52))
V23_WINDOWS = ((2, 20), (20, 36), (36, 54))
V23_CENTERS = (11, 28, 44)


def scorebox_frames_v23(seed, kind, tier, wrap_corners=True):
    """생성 원화의 넓은 윤곽을 재표본화하고 밑동은 한 덩어리로 유지한다."""
    height = SCOREBOX_HEIGHTS[tier]
    _, _, plate = read_png(ASSETS / f'scorebox-{kind}-t0.png')
    if not tier:
        return [plate]
    outer, inner = [rgba(c) for c in RAMPS[kind][1:]]
    profiles = []
    for lo, hi in V23_SLICES:
        rows = []
        for y, row in enumerate(seed):
            xs = [x for x in range(lo, hi) if row[x] >= 1]
            if xs:
                rows.append((min(xs), max(xs)))
        if not rows:
            raise ValueError('imagegen 원화에서 세 혀를 찾을 수 없습니다.')
        profiles.append(rows)
    core_rows = []
    for row in seed:
        xs = [x for x in range(12, 40) if row[x] == 2]
        if len(xs) >= 3:
            core_rows.append((min(xs), max(xs)))
    if not core_rows:
        raise ValueError('imagegen 원화에 밝은 안쪽 심지가 필요합니다.')
    animation = []
    for frame in range(8):
        image = blank(56, height + 24)
        base_top = height - max(2, round(height * .30))
        # 52px 밑동은 양쪽으로 판의 최대 폭보다 각각 2px 더 나간다.
        for y in range(base_top, height):
            for x in range(2, 54):
                image[y][x] = outer
        for lobe, profile in enumerate(profiles):
            phase = (frame + TIP_PHASES[lobe]) % 8
            top = (2, 0, 1)[lobe] + TIP_DY[phase] + 2
            tip = V23_CENTERS[lobe] + TIP_DX[phase]
            source_tip = sum(profile[0]) / 2
            previous = None
            for y in range(top, height):
                depth = (y - top) / max(1, height - 1 - top)
                left, right = profile[round(depth * (len(profile) - 1))]
                center = round(2 + (left + right) / 2
                               + (tip - 2 - source_tip) * (1 - depth))
                width = max(3, right - left + 1)
                # 끝 한 행만 1px다. 바로 아래는 최소 3px로 넓혀 잔선을 막는다.
                if y == top:
                    center, width = tip, 1
                elif y == top + 1:
                    center, width = tip, 3
                lo, hi = V23_WINDOWS[lobe]
                left = max(lo, center - width // 2)
                right = min(hi - 1, center + (width - 1) // 2)
                if previous:
                    left = min(left, previous[1])
                    right = max(right, previous[0])
                for x in range(left, right + 1):
                    image[y][x] = outer
                previous = left, right
        # 하나의 넓은 심지만 아래 중앙에 둔다. 생성 원화의 실제 심지 행을 사용한다.
        core_top = max(base_top - 2, height // 2)
        for y in range(core_top, height):
            depth = (y - core_top) / max(1, height - 1 - core_top)
            left, right = core_rows[round(depth * (len(core_rows) - 1))]
            for x in range(2 + left, 3 + right):
                if image[y][x][3]:
                    image[y][x] = inner
        paste(image, plate, 0, height)
        if wrap_corners:
            # 판의 불투명 픽셀은 보존하고 투명한 위쪽 모서리 포켓만 채운다.
            for x in range(4, 52):
                contour = next(y for y in range(24) if plate[y][x][3])
                for y in range(contour):
                    image[height + y][x] = outer
        animation.append(image)
    return animation


def scorebox_audit_v23():
    palette = {rgba(c)[:3] for c in json.loads(
        (ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))['colors']}
    result = {}
    for kind in RAMPS:
        _, _, reference = read_png(ASSETS / f'scorebox-{kind}-t0.png')
        for tier, flame_height in enumerate(SCOREBOX_HEIGHTS):
            name = f'scorebox-{kind}-t{tier}.png'
            width, height, sheet = read_png(ASSETS / name)
            count = 8 if tier else 1
            if (width, height) != (count * 56, flame_height + 24):
                raise ValueError(f'{name}: 프레임 규격 불일치')
            animation = [[row[i * 56:(i + 1) * 56] for row in sheet] for i in range(count)]
            details = []
            for i, image in enumerate(animation):
                plate = image[-24:]
                tips, caps, thin_rows = [], [], []
                flame = image[:flame_height]
                if tier:
                    for lo, hi in V23_WINDOWS:
                        top = min(y for y, row in enumerate(flame) if any(p[3] for p in row[lo:hi]))
                        xs = [x for x in range(lo, hi) if flame[top][x][3]]
                        tips.append([(min(xs) + max(xs)) / 2, top])
                        caps.append(len(xs))
                    for y, row in enumerate(flame):
                        run = []
                        for x, p in enumerate(row + [CLEAR]):
                            if p[3]:
                                run.append(x)
                            elif run:
                                if len(run) < 3 and not any(y == ty and tx in run for tx, ty in tips):
                                    thin_rows.append([y, run[0], len(run)])
                                run = []
                gap_pixels = 0
                if tier:
                    for x in range(4, 52):
                        contour = next(y for y in range(24) if reference[y][x][3])
                        gap_pixels += sum(not image[y][x][3]
                                          for y in range(flame_height - 1, flame_height + contour + 1))
                opaque_changes = sum(p != q for row, ref in zip(plate, reference)
                                     for p, q in zip(row, ref) if q[3])
                reference_changes = sum(p != q for row, ref in zip(plate, reference)
                                        for p, q in zip(row, ref))
                row_changes = [sum(p != q for p, q in zip(row, first))
                               for row, first in zip(plate, animation[0][-24:])]
                details.append({
                    'frame': i, 'plate_row_mismatches_px': row_changes,
                    'plate_mismatches_px': sum(row_changes),
                    'plate_opaque_mismatches_to_t0_px': opaque_changes,
                    'plate_rgba_mismatches_to_t0_px': reference_changes,
                    'corner_overlay_pixels': reference_changes - opaque_changes,
                    'opaque_bottom_y': height - 1,
                    'baseline_drift_px': max(y for y, row in enumerate(image) if any(p[3] for p in row)) - (height - 1),
                    'flame_height_px': flame_height - min(t[1] for t in tips) if tier else 0,
                    'flame_components': component_count(flame) if tier else 0,
                    'combined_components': component_count(image),
                    'seam_gap_px': sum(not image[flame_height - 1][x][3] for x in range(8, 48)) if tier else 0,
                    'base_continuity_gap_pixels': gap_pixels,
                    'base_continuity_full_plate_width': gap_pixels == 0,
                    'flame_base_full_width_gap_pixels': sum(not image[flame_height - 1][x][3] for x in range(4, 52)) if tier else 0,
                    'corner_wrap_outside_px': [2, 2] if tier and all(image[flame_height - 1][x][3] for x in (2, 3, 52, 53)) else [0, 0],
                    'side_edge_touch_count': sum(bool(row[x][3]) for row in image for x in (0, 55)),
                    'tip_centers_px': tips, 'tip_cap_widths_px': caps,
                    'tongue_count': len(tips), 'thin_non_tip_runs': thin_rows,
                })
            deltas = [sum(p != q for a, b in zip(animation[i], animation[(i + 1) % count])
                          for p, q in zip(a, b)) for i in range(count)]
            result[name] = {
                **metrics(sheet, palette), 'frame_size': [56, height], 'sheet_size': [width, height],
                'frame_count': count, 'frames': details,
                'all_plate_rows_identical_across_frames': all(d['plate_mismatches_px'] == 0 for d in details),
                'all_opaque_plate_pixels_identical_to_t0': all(d['plate_opaque_mismatches_to_t0_px'] == 0 for d in details),
                'all_plate_rgba_identical_to_t0': all(d['plate_rgba_mismatches_to_t0_px'] == 0 for d in details),
                'unique_frames': len({bytes(v for row in f for p in row for v in p) for f in animation}),
                'adjacent_changed_pixels_including_7_to_0': deltas,
                'tip_displacements_px': [[round(math.dist(details[i]['tip_centers_px'][lobe],
                    details[(i + 1) % count]['tip_centers_px'][lobe]), 4)
                    for i in range(count)] for lobe in range(3)] if tier else [],
            }
    _, _, review = read_png(REVIEW / 'scorebox-v2-sheet.png')
    result['scorebox-v2-sheet.png'] = metrics(review, palette)
    return result


def main_v23():
    parser = argparse.ArgumentParser(description='v2.3 연결된 불꽃: scorebox t1..t3만 제작')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--crop', type=int, nargs=4, default=(116, 168, 1212, 704))
    parser.add_argument('--preserve-corner-alpha', action='store_true')
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args()
    if args.audit_only:
        print(json.dumps(scorebox_audit_v23(), ensure_ascii=False, indent=2))
        return
    data = json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
    if args.source:
        width, height, source = read_png(args.source)
        x0, y0, x1, y1 = args.crop
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise ValueError('원화 범위 밖의 crop')
        scratch = ASSETS / 'scorebox-yut-t3.png'
        save(scratch, [row[x0:x1] for row in source[y0:y1]])
        pixelize.pixelize(scratch, scratch, 52, grid_h=26, palette_file=ASSETS / 'palette.json')
        _, _, native = read_png(scratch)
        ramp = [rgba(c) for c in RAMPS['yut']]
        seed = [[max(1, nearest(p, ramp)) if p[3] else -1 for p in row] for row in native]
        block = {'revision': '2.3', 'source_path': str(args.source), 'source_size': [width, height],
                 'source_sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(),
                 'source_crop_xyxy': list(args.crop), 'native_seed_indices': seed,
                 'native_seed_size': [52, 26], 'transparent_background': True,
                 'generator': 'built-in image_gen; sampled connected silhouette and single core; deterministic native phase motion',
                 'postprocess_randomness': False}
    else:
        block = data['scorebox_v23']
        seed = block['native_seed_indices']
    wrap = not args.preserve_corner_alpha
    animations, entries = [], {}
    for kind in RAMPS:
        for tier in range(4):
            animation = scorebox_frames_v23(seed, kind, tier, wrap)
            name = f'scorebox-{kind}-t{tier}.png'
            if tier:
                save(ASSETS / name, [sum(rows, []) for rows in zip(*animation)])
            animations.append((kind, tier, animation))
            entries[name] = {**data['scorebox_v22']['entries'][name],
                             'sha256': hashlib.sha256((ASSETS / name).read_bytes()).hexdigest()}
    scorebox_review(animations)
    block.update({'entries': entries, 'acceptance': scorebox_audit_v23(),
                  'corner_alpha_filled': wrap, 'tip_dx': TIP_DX, 'tip_dy': TIP_DY,
                  'tip_phases': TIP_PHASES, 'tip_measurement_x_windows': V23_WINDOWS,
                  'filter': 'nearest', 'fps': 8, 'loop': True, 'pivot_bottom_left_px': [28, 0],
                  'postprocess_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  'game_launched': False, 'build_run': False, 'playback_checked': False})
    data['scorebox_v23'] = block
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    print(json.dumps({name: {k: v for k, v in item.items() if k != 'frames'}
                      for name, item in block['acceptance'].items()}, ensure_ascii=False, indent=2))


V3_ABOVE = (3, 12, 20, 30)
V3_RAMPS = {'yut': ('#02464A', '#82BB9D', '#ABE2B9'),
            'cell': ('#E85C34', '#FDC749', '#F6EEDC')}
V3_WINDOWS = ((2, 20), (20, 36), (36, 54))
V3_CENTERS = (11, 28, 44)
V3_FONT = {'0': ('111', '101', '101', '101', '111'),
           '1': ('010', '110', '010', '010', '111'),
           '2': ('111', '001', '111', '100', '111'),
           '3': ('111', '001', '111', '001', '111'),
           '4': ('101', '101', '111', '001', '001'),
           '5': ('111', '100', '111', '001', '111'),
           '6': ('111', '100', '111', '101', '111'),
           '7': ('111', '001', '010', '010', '010'),
           '8': ('111', '101', '111', '101', '111'),
           'x': ('000', '101', '010', '101', '000'),
           'y': ('000', '101', '111', '001', '110'),
           'u': ('000', '101', '101', '101', '111'),
           't': ('010', '111', '010', '010', '011'),
           'c': ('000', '111', '100', '100', '111'),
           'e': ('000', '111', '110', '100', '111'),
           'l': ('100', '100', '100', '100', '111'),
           '>': ('100', '010', '001', '010', '100'),
           '-': ('000', '000', '111', '000', '000')}


def v3_seed(source):
    """원화의 불투명 실루엣을 48×46 격자로 표본화한다. 파일은 만들지 않는다."""
    width, height, pixels = read_png(source)
    ys = [y for y, row in enumerate(pixels) if sum(p[3] >= 224 for p in row) >= 20]
    xs = [x for x in range(width) if sum(pixels[y][x][3] >= 224 for y in ys) >= 20]
    crop = min(xs), min(ys), max(xs) + 1, max(ys) + 1
    x0, y0, x1, y1 = crop
    ramp = [rgba(c) for c in V3_RAMPS['yut']]
    seed = []
    for y in range(46):
        row = []
        for x in range(48):
            sx = min(x1 - 1, x0 + int((x + .5) * (x1 - x0) / 48))
            sy = min(y1 - 1, y0 + int((y + .5) * (y1 - y0) / 46))
            samples = [pixels[yy][xx] for yy in range(max(y0, sy - 2), min(y1, sy + 3))
                       for xx in range(max(x0, sx - 2), min(x1, sx + 3))]
            solid = [p for p in samples if p[3] >= 224]
            tones = [nearest(p, ramp) for p in solid]
            row.append(max(set(tones), key=tones.count) if len(solid) * 2 >= len(samples) else -1)
        seed.append(row)
    return seed, [width, height], list(crop)


def v3_zone(kind):
    zone = blank(56, 18)
    for y in range(18):
        inset = (3, 1, 0)[min(17 - y, 2)]
        for x in range(4 + inset, 52 - inset):
            zone[y][x] = rgba(V3_RAMPS[kind][0])
    return zone


def v3_frames(seed, kind, tier):
    above = V3_ABOVE[tier]
    ramp = [rgba(c) for c in V3_RAMPS[kind]]
    profiles = []
    for lo, hi in ((0, 16), (16, 32), (32, 48)):
        profile = []
        for row in seed[:29]:
            xs = [x for x in range(lo, hi) if row[x] >= 0]
            if len(xs) >= 2:
                profile.append((min(xs), max(xs)))
        if not profile:
            raise ValueError('생성 원화에서 세 개의 넓은 혀를 찾지 못했습니다.')
        profiles.append(profile)
    output = []
    for frame in range(8 if tier else 1):
        image = blank(56, above + 18)
        # 숫자 영역의 윗변에는 둥근 모서리를 만들지 않는다.
        paste(image, v3_zone(kind), 0, above)
        for x in range(4, 52):
            top = (1, 0, 1, 2, 1, 0)[min(5, (x - 4) // 8)] if not tier else above - 3 - ((x - 4) // 8 + frame // 2) % 3
            for y in range(max(0, top), above):
                image[y][x] = ramp[0]
        if tier:
            for lobe, profile in enumerate(profiles):
                phase = (frame + TIP_PHASES[lobe]) % 8
                top = (2, 0, 1)[lobe] + TIP_DY[phase] + 2
                tip = V3_CENTERS[lobe] + TIP_DX[phase]
                lo, hi = V3_WINDOWS[lobe]
                source_tip = sum(profile[0]) / 2 + 4
                previous = None
                for y in range(top, above):
                    depth = (y - top) / max(1, above - 1 - top)
                    left, right = profile[round(depth * (len(profile) - 1))]
                    center = round(4 + (left + right) / 2 + (tip - source_tip) * (1 - depth))
                    width = max(5, right - left + 1)
                    if y <= top + 1:
                        center, width = tip, 3
                    elif previous:
                        old_center = (previous[0] + previous[1]) // 2
                        center = min(old_center + 1, max(old_center - 1, center))
                        width = min(width, previous[1] - previous[0] + 3)
                    left, right = max(lo, center - width // 2), min(hi - 1, center + (width - 1) // 2)
                    if previous:
                        left, right = min(left, previous[1] - 1), max(right, previous[0] + 1)
                    left, right = max(lo, left), min(hi - 1, right)
                    if right - left < 2:
                        left = min(max(lo, center - 1), hi - 3)
                        right = left + 2
                    for x in range(left, right + 1):
                        # 각 혀의 위쪽만 밝힌다. 색 경계도 굽혀 가로 띠를 피한다.
                        bend = .055 * ((x - left) // 3 % 3 - 1)
                        tone = 2 if depth < .25 + bend else 1 if depth < .64 + bend else 0
                        if not image[y][x][3] or tone > nearest(image[y][x], ramp):
                            image[y][x] = ramp[tone]
                    previous = left, right
            # 몸체 옆에서도 같은 색 덩어리가 솟는다. 숫자 영역 아래로는 침범하지 않는다.
            for side, phase in ((0, frame), (1, (frame + 4) % 8)):
                reach = (2, 3, 4, 5, 5, 4, 3, 2)[phase]
                for y in range(above - reach, above):
                    inset = 0 if y < above - 2 else 2
                    x0, x1 = (2 + inset, 7) if side == 0 else (49, 54 - inset)
                    for x in range(x0, x1):
                        image[y][x] = ramp[0]
        # 실루엣을 보존하면서 색 경계의 고립된 한 픽셀만 이웃 면에 합친다.
        for _ in range(3):
            changes = []
            for y in range(above):
                for x, color in enumerate(image[y]):
                    neighbors = [image[yy][xx] for xx, yy in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                                 if 0 <= xx < 56 and 0 <= yy < len(image) and image[yy][xx][3]]
                    if color[3] and color not in neighbors and neighbors:
                        replacement = max(ramp, key=lambda p: (neighbors.count(p), -ramp.index(p)))
                        changes.append((x, y, replacement))
            for x, y, color in changes:
                image[y][x] = color
        output.append(image)
    return output


def v3_text(image, text, x0, y0, scale=1, color=None):
    color = rgba('#F6EEDC') if color is None else color
    for letter in text:
        for y, row in enumerate(V3_FONT[letter]):
            for x, value in enumerate(row):
                if value == '1':
                    for dy in range(scale):
                        for dx in range(scale):
                            image[y0 + y * scale + dy][x0 + x * scale + dx] = color
        x0 += 4 * scale


def v3_review(animations):
    sheet = blank(32 + 8 * 60 + 4, 8 * 61 + 14, DARK)
    for column in range(8):
        v3_text(sheet, str(column), 32 + column * 60 + 26, 3)
    for row, (kind, tier, animation) in enumerate(animations):
        y0 = 14 + row * 61
        v3_text(sheet, kind, 2, y0 + 28)
        v3_text(sheet, 't' + str(tier), 2, y0 + 36)
        for column in range(8):
            image = [line[:] for line in animation[column % len(animation)]]
            top = len(image) - 18
            ink = DARK if kind == 'cell' else rgba('#F6EEDC')
            v3_text(image, '128', 9, top + 4, 2, ink)
            v3_text(image, 'x3', 36, top + 7, color=ink)
            paste(sheet, image, 32 + column * 60, y0 + 48 - len(image))
    save(REVIEW / 'scorebox-v2-sheet.png',
         [[p for p in row for _ in range(3)] for row in sheet for _ in range(3)])


def v3_audit():
    palette = {rgba(c)[:3] for c in json.loads((ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))['colors']}
    result = {}
    for kind in V3_RAMPS:
        _, _, reference = read_png(ASSETS / f'scorebox-{kind}-t0.png')
        zone = reference[-18:]
        for tier, above in enumerate(V3_ABOVE):
            name = f'scorebox-{kind}-t{tier}.png'
            width, height, sheet = read_png(ASSETS / name)
            count = 8 if tier else 1
            if (width, height) != (56 * count, above + 18):
                raise ValueError(name + ': 프레임 크기 불일치')
            animation = [[line[i * 56:(i + 1) * 56] for line in sheet] for i in range(count)]
            details = []
            for index, image in enumerate(animation):
                tips, caps = [], []
                if tier:
                    for lo, hi in V3_WINDOWS:
                        y = next(y for y in range(above) if any(p[3] for p in image[y][lo:hi]))
                        xs = [x for x in range(lo, hi) if image[y][x][3]]
                        tips.append([(min(xs) + max(xs)) / 2, y])
                        caps.append(len(xs))
                mismatches = [sum(p != q for p, q in zip(line, ref)) for line, ref in zip(image[-18:], zone)]
                # 숫자 영역 바로 위 3행과 첫 숫자 행의 폭 48px 전체를 실제 PNG에서 확인한다.
                seam_gaps = sum(not image[y][x][3] or image[y][x][:3] == DARK[:3]
                                for y in range(above - min(3, above), above + 1) for x in range(4, 52)) if tier else 0
                thin = []
                for y, line in enumerate(image):
                    start = None
                    for x, p in enumerate(line + [CLEAR]):
                        if p[3] and start is None:
                            start = x
                        elif not p[3] and start is not None:
                            if x - start < 3:
                                thin.append([start, y, x - start])
                            start = None
                specks = sum(color[3] and not any(0 <= xx < 56 and 0 <= yy < height and image[yy][xx] == color
                             for xx, yy in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)))
                             for y, line in enumerate(image) for x, color in enumerate(line))
                details.append({'frame': index, 'number_zone_row_differing_pixels': mismatches,
                                'number_zone_differing_pixels': sum(mismatches),
                                'seam_transparent_or_background_pixels': seam_gaps,
                                'opaque_components': component_count(image), 'thin_runs_under_3px': thin,
                                'isolated_single_color_pixels': specks,
                                'side_cell_boundary_touch_pixels': sum(bool(line[x][3]) for line in image for x in (0, 55)),
                                'bottom_y': max(y for y, line in enumerate(image) if any(p[3] for p in line)),
                                'tip_centers_px': tips, 'tip_cap_widths_px': caps,
                                'fire_height_above_number_zone_px': above - min(t[1] for t in tips) if tier else 0})
            changed = [sum(p != q for a, b in zip(animation[i], animation[(i + 1) % count]) for p, q in zip(a, b))
                       for i in range(count)]
            result[name] = {**metrics(sheet, palette), 'frame_size': [56, height], 'sheet_size': [width, height],
                            'frame_count': count, 'frames': details,
                            'unique_frames': len({bytes(v for line in f for p in line for v in p) for f in animation}),
                            'adjacent_changed_pixels_including_7_to_0': changed,
                            'tip_motion_px_including_7_to_0': [[round(math.dist(details[i]['tip_centers_px'][lobe],
                                details[(i + 1) % count]['tip_centers_px'][lobe]), 4) for i in range(count)]
                                for lobe in range(3)] if tier else [],
                            'number_zone_sha256': hashlib.sha256(bytes(v for line in zone for p in line for v in p)).hexdigest()}
    _, _, review = read_png(REVIEW / 'scorebox-v2-sheet.png')
    result['scorebox-v2-sheet.png'] = metrics(review, palette)
    return result


def main_v3():
    parser = argparse.ArgumentParser(description='v3 불타는 상자: 지정한 8종과 검수 자료만 제작')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--prompt', type=str)
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args()
    if args.audit_only:
        print(json.dumps(v3_audit(), ensure_ascii=False, indent=2))
        return
    data = json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
    if args.source:
        seed, size, crop = v3_seed(args.source)
        block = {'revision': '3', 'source_path': str(args.source), 'source_size': size,
                 'source_sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(),
                 'source_crop_xyxy': crop, 'native_seed_indices': seed, 'native_seed_size': [48, 46],
                 'generation_prompt': args.prompt, 'reference_images': ['run-test/assets/yut-card-back.png'],
                 'reference_1_policy': 'concept only; never copied into repository or used as sprite source',
                 'generator': 'built-in image_gen; image-derived silhouette profiles; deterministic native animation and palette recolor',
                 'routing': {'sprite_gen': 'not configured in project', 'pixeloe': 'not installed',
                             'pixelfx': 'not installed', 'ffmpeg': 'not installed',
                             'selected': 'existing flame_sheet_tools.py; generated source profiles; no external motion model'},
                 'transparent_background': True, 'postprocess_randomness': False}
    else:
        block = data['scorebox_v3']
        seed = block['native_seed_indices']
    animations, entries = [], {}
    for kind in V3_RAMPS:
        for tier, above in enumerate(V3_ABOVE):
            animation = v3_frames(seed, kind, tier)
            name = f'scorebox-{kind}-t{tier}.png'
            save(ASSETS / name, [sum(lines, []) for lines in zip(*animation)])
            animations.append((kind, tier, animation))
            entries[name] = {'frame_size': [56, above + 18], 'frame_count': len(animation),
                             'columns': len(animation), 'rows': 1, 'sheet_size': [56 * len(animation), above + 18],
                             'number_zone_xywh_top_left': [4, above, 48, 18],
                             'pivot_bottom_left_px': [28, 0], 'fps': 8 if tier else 0, 'loop': bool(tier),
                             'filter': 'nearest', 'display_scale': 3, 'colors': list(V3_RAMPS[kind]),
                             'sha256': hashlib.sha256((ASSETS / name).read_bytes()).hexdigest()}
    v3_review(animations)
    acceptance = v3_audit()
    block.update({'entries': entries, 'acceptance': acceptance,
                  'number_zone_identity_scope': 'per kind; all bottom 18 RGBA rows including transparent side margins and bottom corners versus t0, all frames and tiers',
                  'tip_dx': TIP_DX, 'tip_dy': TIP_DY, 'tip_phases': TIP_PHASES,
                  'tip_measurement_windows_x': V3_WINDOWS,
                  'review': {'path': 'docs/art-review/scorebox-v2-sheet.png', 'scale': 3, 'filter': 'nearest',
                             'columns': list(range(8)), 'row_order': [f'{kind}-t{tier}' for kind in V3_RAMPS for tier in range(4)],
                             't0_repeated_for_review_only': True, 'sample_text': ['128', 'x3'],
                             'bitmap_font': 'inline original 3x5 bitmap; 128 at 2x, x3 at 1x native',
                             'sample_text_in_assets': False},
                  'postprocess_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  'game_launched': False, 'build_run': False, 'playback_checked': False})
    data['active_scorebox_revision'] = 'scorebox_v3'
    data['scorebox_v3'] = block
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    notes = '\n\n## v3 불타는 상자\n\n'
    notes += ('이 절과 manifest의 scorebox_v3가 현재 일체형 8종의 규격이다. 이전 절·manifest 블록은 제작 이력이다. '
              '상자를 먼저 닫고 불꽃을 얹는 방식 대신, 몸체의 같은 청록/주황 덩어리가 위로 갈라져 불꽃이 되게 했다. '
              '윗모서리·윗변·뚜껑·테두리는 없다. 각 혀의 아래는 몸체색, 중간은 민트/금색, 위 끝은 연민트/크림이며 색 경계도 굽는다. '
              '양옆 윤곽도 몸체에서 솟고 흔들린다.\n\n'
              '폭 56px, 숫자 영역은 맨 아래 18행의 x=4..51(48px)이다. 아래 모서리만 부드럽게 꺾인다. '
              '영역 RGBA 전체(투명 여백 포함)를 종류별 t0와 비교한다. 종류 간에는 의도한 색 차이가 있다. '
              't0는 몸체색의 완만한 물결 1프레임이다. t1~t3는 각 8프레임이다.\n\n'
              '내장 imagegen 원화의 실루엣을 48×46으로 표본화해 세 혀의 행별 폭과 굽은 중심을 추출했다. '
              '프로필 재표본화, 최소 3px 끝 폭 보강, 3색 정리, 고정 숫자 영역, 정수 위상 변형은 지정한 스크립트로 수행했다. '
              '원화·SHA256·crop·seed·최종 프롬프트는 manifest에 있다. 첨부 1은 개념만 참고했으며 저장소에 복사하지 않았다. '
              '스타일 입력은 yut-card-back.png다. PixelOE·pixelfx·ffmpeg는 없고 프로젝트에 sprite-gen 경로가 없어 기존 도구를 썼다. '
              '외부 동작 모델 출력이 아니다. 새 의존성은 없다.\n\n'
              '| 종류/티어 | 프레임 | 개수 | 실제 최고 높이 0..7 | 숫자 영역 차이 px | 접합 틈 px | 팔레트 밖 | 반투명 |\n'
              '|---|---|---:|---|---:|---:|---:|---:|\n')
    for name, item in acceptance.items():
        if 'frames' not in item:
            continue
        frames_data = item['frames']
        heights = ','.join(str(f['fire_height_above_number_zone_px']) for f in frames_data)
        notes += (f"| {name} | {item['frame_size'][0]}×{item['frame_size'][1]} | {item['frame_count']} | {heights} | "
                  f"{sum(f['number_zone_differing_pixels'] for f in frames_data)} | "
                  f"{sum(f['seam_transparent_or_background_pixels'] for f in frames_data)} | "
                  f"{item['off_palette_count']} | {item['semi_transparent_count']} |\n")
    notes += ('\n접합 검사는 t1~t3의 숫자 영역 직전 3행과 첫 숫자 행의 48px 폭에서 투명 또는 배경색 #0E101A 픽셀을 센다. t0는 접합 검사 대상이 아니다. '
              '전체 연결 성분·3px 미만 가는 가로 덩어리·셀 좌우 접촉·프레임별 끝 좌표와 끝 폭·모든 전환량은 manifest의 acceptance에 기록했다. '
              '색 경계의 고립된 단일 픽셀도 이웃 면에 합치고 개수를 기록한다. '
              'PNG에서 실제 끝 중심을 읽고 인접 프레임 유클리드 거리를 계산한다. 순서는 0→1,1→2,2→3,3→4,4→5,5→6,6→7,7→0이다.\n\n')
    for tier in (1, 2, 3):
        item = acceptance[f'scorebox-yut-t{tier}.png']
        notes += f"- t{tier} 왼쪽/중앙/오른쪽 끝 이동(px): " + ' / '.join(','.join(map(str, values)) for values in item['tip_motion_px_including_7_to_0']) + '\n'
    notes += ('\n검수 시트는 3배 nearest이며 위에서 윷 t0~t3, 칸 t0~t3, 열은 0~7이다. '
              '숫자 128(비트맵 2배, 높이 10px)과 x3(높이 5px)는 검수 시트에만 그렸다. '
              't0는 비교용으로만 8회 배치했다. 자산 PNG에는 문자·숫자가 없다. '
              '7과 0의 끝 좌표 및 전환량을 함께 비교했다. 정적 PNG 수치 확인은 실제 속도에서의 루프 판정과 구분한다.\n\n'
              'Pico2D 전달: 열 1(t0)/8(t1~t3), 행 1, 아래 중앙 피벗 (28,0), nearest, 표시 3배, 8fps 반복. '
              '프레임 크기는 위 표의 H를 써서 clip_draw(frame*56,0,56,H)로 읽는다. '
              '사용자 재생 확인: t1~t3를 8fps로 반복하고 마지막 7→0 전환, 양옆 흔들림, t0~t3 전환 시 숫자 고정을 확인한다. '
              '게임 실행·빌드·재생 테스트는 사용자에게 맡겼다. '
              '`python -B run-test/flame_sheet_tools.py --audit-only`는 PNG 수치 재확인용이다. '
              '기본 실행은 manifest의 seed에서 지정한 파일만 재생성한다.\n\n'
              'Git과 게임은 실행하지 않았다. 기존 분리형 자산과 다른 작업자 파일은 건드리지 않았다. '
              '새 임시 파일은 없다. 생성 원화는 imagegen 기본 경로에 보존한다. 텍스트·스크립트는 UTF-8 BOM이다.\n')
    path = REVIEW / 'flame-v2.md'
    marker = '\n\n## v3 불타는 상자\n'.encode('utf-8')
    previous_notes = path.read_bytes().partition(marker)[0]
    path.write_bytes(previous_notes + notes.encode('utf-8'))
    print(json.dumps({name: {key: value for key, value in item.items() if key != 'frames'}
                      for name, item in acceptance.items()}, ensure_ascii=False, indent=2))


V31_DX = (0, 2, 3, 2, 0, -2, -3, -2)
V31_DY = (0, 0, 2, 4, 4, 4, 2, 0)


def v31_crests(image, above):
    """Measure silhouette minima, including flat caps, from the final pixels."""
    tops = [next((y for y in range(above) if image[y][x][3]), above)
            for x in range(56)]
    peaks = []
    x = 1
    while x < 55:
        end = x
        while end + 1 < 56 and tops[end + 1] == tops[x]:
            end += 1
        if end < 55 and tops[x] < tops[x - 1] and tops[x] < tops[end + 1]:
            peaks.append([(x + end) / 2, tops[x], end - x + 1])
        x = end + 1
    return peaks


def v31_frames(seed, kind, tier):
    above = V3_ABOVE[tier]
    ramp = [rgba(c) for c in V3_RAMPS[kind]]
    _, _, reference = read_png(ASSETS / f'scorebox-{kind}-t0.png')
    if not tier:
        return [reference]
    # Fill under the sampled upper contour: remove undercut hooks and retain
    # the seven source crests. Compress valleys into the upper fire mass.
    source_top = [next(y for y in range(46) if seed[y][x] >= 0) for x in range(48)]
    source_image = blank(56, 46)
    for x, top in enumerate(source_top):
        for y in range(top, 46):
            source_image[y][x + 4] = ramp[0]
    peaks = v31_crests(source_image, 46)
    # Keep the generated leaning profiles, but raise the shorter tongues so
    # shallow valleys do not turn the whole fire into a low scalloped mound.
    centers = [round(p[0] - 4) for p in peaks]
    valleys = [0] + [max(range(a + 1, b), key=source_top.__getitem__)
                      for a, b in zip(centers, centers[1:])] + [47]
    anchors = [(0, above - 4)]
    for i, center in enumerate(centers):
        anchors.append((center, round(source_top[center] / 30 * (above - 4) * .22)))
        anchors.append((valleys[i + 1], round((above - 4) * .36)
                        if i < len(centers) - 1 else above - 4))
    crest = [0] * 48
    for (left, target_left), (right, target_right) in zip(anchors, anchors[1:]):
        for x in range(left, right + 1):
            span = source_top[right] - source_top[left]
            t = (source_top[x] - source_top[left]) / span if span else (x - left) / (right - left)
            crest[x] = round(target_left + (target_right - target_left) * max(0, min(1, t)))
    # A two-pixel soft cap replaces single-pixel needles after reduction.
    for center in centers:
        if crest[center - 1] > crest[center] and crest[center + 1] > crest[center]:
            crest[center + 1] = crest[center]
    output = []
    for frame, (dx, dy) in enumerate(zip(V31_DX, V31_DY)):
        image = blank(56, above + 18)
        for y in range(above):
            # One wind phase for the entire fire; only the fixed roots relax.
            shift = round(dx * min(1, (above - 1 - y) / 3))
            for sx, top in enumerate(crest):
                if y < top + dy:
                    continue
                x = min(53, max(2, sx + 4 + shift))
                depth = (y - top - dy) / max(1, above - top - dy - 1)
                # Three large upward bands, following each sampled crest.
                tone = 2 if depth < .24 else 1 if depth < .67 else 0
                image[y][x] = ramp[tone]
            if y >= above - 3:
                inset = y - (above - 3)
                for x in range(2 + inset, 54 - inset):
                    image[y][x] = ramp[0]
        paste(image, reference[-18:], 0, above)
        for _ in range(3):
            changes = []
            for y in range(above):
                for x, color in enumerate(image[y]):
                    neighbors = [image[yy][xx] for xx, yy in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                                 if 0 <= xx < 56 and 0 <= yy < above and image[yy][xx][3]]
                    if color[3] and color not in neighbors and neighbors:
                        changes.append((x, y, max(ramp, key=neighbors.count)))
            for x, y, color in changes:
                image[y][x] = color
        output.append(image)
    return output


def v31_audit():
    palette = {rgba(c)[:3] for c in json.loads(
        (ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))['colors']}
    result = {}
    for kind in V3_RAMPS:
        _, _, reference = read_png(ASSETS / f'scorebox-{kind}-t0.png')
        for tier, above in enumerate(V3_ABOVE):
            name = f'scorebox-{kind}-t{tier}.png'
            width, height, sheet = read_png(ASSETS / name)
            count = 8 if tier else 1
            if (width, height) != (56 * count, above + 18):
                raise ValueError(name + ': frame size mismatch')
            animation = [[row[i * 56:(i + 1) * 56] for row in sheet] for i in range(count)]
            details = []
            for index, image in enumerate(animation):
                tips = v31_crests(image, above) if tier else []
                top = min(t[1] for t in tips) if tips else above
                lower_start = above - math.ceil((above - top) * .60)
                gaps = []
                for y in range(lower_start, above):
                    solid = [x for x, p in enumerate(image[y]) if p[3] and p[:3] != DARK[:3]]
                    run = 0
                    for x in range(min(solid), max(solid) + 1) if solid else ():
                        if not image[y][x][3] or image[y][x][:3] == DARK[:3]:
                            run += 1
                        else:
                            if run:
                                gaps.append([y, x - run, run])
                            run = 0
                mismatch = [sum(p != q for p, q in zip(row, ref))
                            for row, ref in zip(image[-18:], reference[-18:])]
                thin, isolated = [], 0
                for y, row in enumerate(image):
                    start = None
                    for x, p in enumerate(row + [CLEAR]):
                        if p[3] and start is None:
                            start = x
                        elif not p[3] and start is not None:
                            if x - start < 3:
                                thin.append([start, y, x - start])
                            start = None
                    for x, color in enumerate(row):
                        if color[3] and not any(0 <= xx < 56 and 0 <= yy < height and image[yy][xx] == color
                            for xx, yy in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))):
                            isolated += 1
                details.append({
                    'frame': index, 'number_zone_row_differing_pixels': mismatch,
                    'number_zone_differing_pixels': sum(mismatch),
                    'seam_transparent_or_background_pixels': sum(not image[y][x][3] or image[y][x][:3] == DARK[:3]
                        for y in range(above - 3, above + 1) for x in range(4, 52)) if tier else 0,
                    'opaque_components': component_count(image),
                    'thin_runs_under_3px': thin, 'isolated_single_color_pixels': isolated,
                    'side_cell_boundary_touch_pixels': sum(bool(row[x][3]) for row in image for x in (0, 55)),
                    'bottom_y': max(y for y, row in enumerate(image) if any(p[3] for p in row)),
                    'baseline_drift_px': max(y for y, row in enumerate(image) if any(p[3] for p in row)) - (height - 1),
                    'tip_centers_px': [t[:2] for t in tips], 'tip_cap_widths_px': [t[2] for t in tips],
                    'tongue_count': len(tips), 'fire_height_above_number_zone_px': above - top if tier else 0,
                    'lower_60_percent_rows_y': [lower_start, above - 1] if tier else [],
                    'largest_dark_gap_between_tongues_px': max((g[2] for g in gaps), default=0),
                    'dark_gap_runs_y_x_length': gaps,
                    'opaque_tone_count': len({p for row in image for p in row if p[3]}),
                    'bbox_inclusive': [min(x for row in image for x, p in enumerate(row) if p[3]),
                        min(y for y, row in enumerate(image) if any(p[3] for p in row)),
                        max(x for row in image for x, p in enumerate(row) if p[3]), height - 1],
                })
            changed = [sum(p != q for a, b in zip(animation[i], animation[(i + 1) % count]) for p, q in zip(a, b))
                       for i in range(count)]
            tongue_counts = {f['tongue_count'] for f in details}
            motions = [[round(math.dist(details[i]['tip_centers_px'][lobe],
                details[(i + 1) % count]['tip_centers_px'][lobe]), 4) for i in range(count)]
                for lobe in range(details[0]['tongue_count'])] if tier and len(tongue_counts) == 1 else []
            result[name] = {**metrics(sheet, palette), 'frame_size': [56, height], 'sheet_size': [width, height],
                'frame_count': count, 'frames': details,
                'unique_frames': len({bytes(v for row in f for p in row for v in p) for f in animation}),
                'adjacent_changed_pixels_including_7_to_0': changed,
                'loop_delta_within_other_adjacent_max': changed[-1] <= max(changed[:-1]) if tier else True,
                'tip_motion_px_including_7_to_0': motions,
                'number_zone_sha256': hashlib.sha256(bytes(v for row in reference[-18:] for p in row for v in p)).hexdigest()}
    _, _, review = read_png(REVIEW / 'scorebox-v2-sheet.png')
    result['scorebox-v2-sheet.png'] = metrics(review, palette)
    return result


def main_v31():
    parser = argparse.ArgumentParser(description='v3.1: update only six burning scoreboxes and review files')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--prompt', type=str)
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args()
    if args.audit_only:
        print(json.dumps(v31_audit(), ensure_ascii=False, indent=2))
        return
    data = json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
    if args.source:
        seed, size, crop = v3_seed(args.source)
        block = {'revision': '3.1', 'source_path': str(args.source), 'source_size': size,
            'source_sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(), 'source_crop_xyxy': crop,
            'native_seed_indices': seed, 'native_seed_size': [48, 46], 'generation_prompt': args.prompt,
            'generator': 'built-in image_gen; sampled upper contour; filled undercuts; native banding and coherent wind warp',
            'reference_1_policy': 'concept only; never copied into repository',
            'transparent_background': True, 'postprocess_randomness': False}
    else:
        block = data['scorebox_v31']
        seed = block['native_seed_indices']
    animations, entries = [], {}
    for kind in V3_RAMPS:
        for tier, above in enumerate(V3_ABOVE):
            name = f'scorebox-{kind}-t{tier}.png'
            animation = v31_frames(seed, kind, tier)
            if tier:
                save(ASSETS / name, [sum(rows, []) for rows in zip(*animation)])
            animations.append((kind, tier, animation))
            entries[name] = {**data['scorebox_v3']['entries'][name],
                'sha256': hashlib.sha256((ASSETS / name).read_bytes()).hexdigest()}
    v3_review(animations)
    block.update({'entries': entries, 'acceptance': v31_audit(), 'tip_dx': V31_DX, 'tip_dy': V31_DY,
        'gap_measurement': 'native PNG rows: bottom ceil(0.60 * actual fire height), between first and last opaque non-background pixel; alpha=0 or #0E101A is dark; exterior margins excluded',
        'tongue_measurement': 'local minima of first opaque y per column; flat caps count once; final PNG, no assumed windows',
        'number_zone_identity_scope': data['scorebox_v3']['number_zone_identity_scope'],
        'review': data['scorebox_v3']['review'], 'fps': 8, 'loop': True,
        'filter': 'nearest', 'pivot_bottom_left_px': [28, 0],
        't0_written': False, 'game_launched': False, 'build_run': False, 'playback_checked': False,
        'postprocess_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    data['active_scorebox_revision'] = 'scorebox_v31'
    data['scorebox_v31'] = block
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    v31_notes(block)
    print(json.dumps({name: {k: v for k, v in item.items() if k != 'frames'}
        for name, item in block['acceptance'].items()}, ensure_ascii=False, indent=2))


def v31_notes(block):
    path = REVIEW / 'flame-v2.md'
    if '\n## v3.1 ' in path.read_text(encoding='utf-8-sig'):
        return
    notes = ('\n\n## v3.1 연결된 곡선 불꽃\n\n'
        '현재 자산은 manifest의 scorebox_v31을 따른다. 이전 절과 데이터는 제작 이력으로 보존한다. '
        '수정 대상은 scorebox-yut/cell의 t1~t3 여섯 PNG, manifest, 검수 시트, 이 문서, 제작 도구다. '
        't0 두 파일은 읽기만 했다. 첨부 1은 밀도와 연결 형태의 개념 참고이며 저장소에 저장하지 않았다.\n\n'
        '내장 imagegen으로 큰 투명 원화를 생성하고 기존 flame_sheet_tools.py의 표본화로 48×46 seed를 얻었다. '
        '원화의 실제 일곱 봉우리·골·기울어진 윤곽을 사용한다. 갈고리 아래 빈 공간은 채우고, '
        '짧은 혀는 올리며, 골은 상단 약 36%에서 이어지도록 재표본화했다. '
        '단일 픽셀 끝은 2px 이상으로 넓히고 색 경계의 고립 픽셀을 이웃 면에 합쳤다. '
        '밑동은 최대 52px로 48px 몸체를 감싸고 마지막 행으로 갈수록 안쪽으로 연결된다. '
        '별도 외곽선·뚜껑·윗테두리는 없다. 아래 18행 RGBA는 종류별 t0에서 그대로 복사한다.\n\n'
        '각 프레임은 몸체색→민트/금색→연민트/크림의 정확히 3색이다. '
        '3개의 큰 색 띠가 각 혀의 높이를 따라 굽으며 디더링·반투명·추가 색은 없다. '
        '윷 #02464A/#82BB9D/#ABE2B9, 칸 #E85C34/#FDC749/#F6EEDC를 유지한다. '
        '난수와 새 의존성은 없다. 생성 프롬프트 원문·원화 경로와 SHA256·crop·seed·후처리 해시는 manifest에 있다. '
        '원화는 imagegen 기본 저장 위치에 두었고 저장소에 복사하지 않았다. '
        '외부 동작 생성 모델은 사용하지 않았다.\n\n'
        '| 파일 | 프레임 / 시트 | 수 / 고유 | 높이 0..7(px) | 혀 수 | 하단60% 최대 검은 틈(px) | 숫자 차이 / 접합 틈 | 팔레트 밖 / 반투명 |\n'
        '|---|---|---|---|---:|---:|---|---|\n')
    for name, item in block['acceptance'].items():
        if 'frames' not in item or '-t0.' in name:
            continue
        frames_data = item['frames']
        heights = ','.join(str(f['fire_height_above_number_zone_px']) for f in frames_data)
        notes += (f"| {name} | 56×{item['frame_size'][1]} / 448×{item['frame_size'][1]} | 8 / {item['unique_frames']} | "
            f"{heights} | {frames_data[0]['tongue_count']} | {max(f['largest_dark_gap_between_tongues_px'] for f in frames_data)} | "
            f"{sum(f['number_zone_differing_pixels'] for f in frames_data)} / {sum(f['seam_transparent_or_background_pixels'] for f in frames_data)} | "
            f"{item['off_palette_count']} / {item['semi_transparent_count']} |\n")
    notes += ('\n수치는 최종 PNG를 다시 읽어 계산했다. 숫자 영역은 48×18 및 양옆 투명 여백까지 포함한 '
        '하단 전체 56×18 RGBA를 t0와 비교한다. 접합은 숫자 직전 3행과 첫 숫자 행의 x=4..51에서 '
        '투명 또는 배경색을 센다. 모든 프레임은 연결 성분 1개, 바닥 드리프트 0px, 좌우 셀 경계 접촉 0px다.\n\n'
        '혀 수는 최종 PNG의 열별 최상단 불투명 y에서 국소 최솟값을 찾고 평평한 끝을 한 개로 센다. '
        '하단 60%는 숫자 영역부터 실제 최고점까지 높이의 ceil(0.60×높이)행이다. '
        '각 행의 첫·마지막 불투명 픽셀 사이에서 alpha=0 또는 #0E101A인 연속 구간을 측정한다. '
        '외부 여백은 제외하며 어두운 몸체색 #02464A는 불꽃의 유효한 몸체색으로 센다. '
        '허용 최대 1px에 대해 측정 최대는 0px다. 행 범위와 모든 틈은 acceptance.frames에 기록한다.\n\n')
    for tier in (1, 2, 3):
        item = block['acceptance'][f'scorebox-yut-t{tier}.png']
        f = item['frames']
        motion = sorted({v for row in item['tip_motion_px_including_7_to_0'] for v in row})
        notes += (f"- t{tier}: 7개 혀 모두 프레임당 {motion}px 이동(7→0 포함). "
            f"끝 폭 {min(v for frame in f for v in frame['tip_cap_widths_px'])}~{max(v for frame in f for v in frame['tip_cap_widths_px'])}px. "
            f"3px 미만 가로 구간 총 {sum(len(frame['thin_runs_under_3px']) for frame in f)}개, "
            f"고립 색 픽셀 총 {sum(frame['isolated_single_color_pixels'] for frame in f)}개. "
            f"RGBA 변경량 0→1..7→0: {item['adjacent_changed_pixels_including_7_to_0']}.\n")
    notes += ('\n3px 미만 가로 구간은 끝과 윗부분의 2px 테이퍼도 포함한다. 단일 색 고립 픽셀과 구별한다. '
        '윷·칸은 같은 실루엣·위상이므로 위 값은 두 종류에 동일하다. '
        '전체 불꽃은 같은 정수 위상으로 흔들리고 뿌리만 고정된다. 7→0은 일반 인접 위상이며 '
        '그 변경량이 다른 인접 전환의 최대값을 넘지 않는다. 실제 재생의 자연스러움은 별도 확인 대상이다.\n\n'
        '검수 시트는 기존 배치와 같은 nearest 3배, 8열×8행이며 윷 t0~t3 다음 칸 t0~t3이다. '
        '128과 x3는 검수 시트에만 표시한다. 자산 PNG에는 숫자가 없다. '
        'Pico2D 전달은 1행 8열, 프레임 56×30/38/48, 아래 중앙 피벗 (28,0), nearest, 8fps 반복이다. '
        '정적 프레임·색·셀 경계·7→0 수치 확인을 수행했다. Git·게임·빌드·실제 재생 테스트는 실행하지 않았다. '
        '사용자가 8fps로 7→0과 티어 전환 시 숫자 고정을 확인한다.\n\n'
        '재생성: python -B run-test/flame_sheet_tools.py. '
        'PNG 수치 재확인: python -B run-test/flame_sheet_tools.py --audit-only. '
        '기본 진입점은 v3.1이며 t0는 쓰지 않는다. 이전 함수와 문서 내용은 보존했다. '
        '문서·스크립트·manifest 인코딩은 UTF-8 BOM이다. 저장소 안에 임시 파일은 만들지 않았다.\n')
    path.write_bytes(path.read_bytes() + notes.encode('utf-8'))


SCOREMORPH_RAMPS = {
    'yut': ('#02464A', '#82BB9D', '#ABE2B9'),
    'cell': ('#E85C34', '#FDC749', '#F6EEDC'),
}
SCOREMORPH_DX = (0, 2, 4, 2, 0, -2, -4, -2)
SCOREMORPH_DY = (0, -2, 0, 2, 0, -2, 0, 2)
SCOREMORPH_PROMPT = (
    'One isolated front-view teal score BOX transforming INTO a flame on actual transparent background. '
    'Use flame-v2-sheet only for fat rounded tongue shape language; do not copy the other game. '
    'Exactly three large broad soft asymmetric tongues, central tongue tallest and hooked right. '
    'One uninterrupted silhouette, sides continue upward, no shoulders, lip, ledge, outline or horizontal seam. '
    'Body #02464A, organic mint #82BB9D and pale mint #ABE2B9 inside tongues. '
    'Native target 56x56, box 48x24 at bottom, flame about 28px above box, '
    'locked empty flat lower 44x16 number area. No numbers, gradients, smoke, particles or grass-like spikes. '
    'Source contours are normalized and animated deterministically in the existing project tool.'
)
SCOREMORPH_GENERATION_PROMPT = "Use case: stylized-concept. Asset type: source silhouette for a pixel-game score BOX transforming INTO a flame. Create ONE isolated front-view teal object on actual transparent background, NO text, NO numbers. Image reference 2 in conversation (flame-v2-sheet) is shape language ONLY: fat rounded tongues, flat clean masses. Do not use or copy the other game's screenshot. One uninterrupted object, lower half calm broad rounded rectangular score number area, upper half transformed into exactly THREE large broad soft flame tongues, tallest central tongue gently hooks right, two lower asymmetric side tongues. Crucial: flame silhouette sides continue straight upwards from the vertical sides of the lower score area, absolutely NO shoulders, NO upper box edge, NO lip, NO ledge, NO seam across the object width. The lower body remains #02464A, but its upper boundary organically rises up inside the three tongues; broad mint #82BB9D and small pale mint #ABE2B9 masses live ONLY inside those tongues, not a separate flame sitting on a box. Bright colors end along organic curved staggered boundaries, never a straight horizontal band. Broad rounded hills, thick 10-16 pixel equivalent lobes at half-height, tips 3-5px wide, generous valleys, never spikes, grass, hairs or 7 thin tongues. Intended final native frame 56x56: object x4..51, calm body bottom 24 rows, flame rises 28px above calm box top. Lower 44x16 rectangle remains absolutely empty flat teal. THREE flat opaque colors only, no outlines, gradients, antialias texture, shine, decorations, sparks, smoke, shadows or glow. Flat 2D pixel-game source art at large resolution with clean generous curves and transparent margins, full object visible. This is a single source image, not a sheet; native grid normalization, locked number-area and cyclic animation are performed afterwards in existing project tool."


def scoremorph_seed(source):
    """생성 원화의 세 혀를 행별 폭·중심 표본으로 보존한다."""
    width, height, image = read_png(source)
    points = [(x, y) for y, row in enumerate(image) for x, p in enumerate(row) if p[3] >= 200]
    x0, x1 = min(x for x, _ in points), max(x for x, _ in points) + 1
    y0, y1 = min(y for _, y in points), max(y for _, y in points) + 1
    tops = [min(y for y in range(y0, y1)
                if image[y][min(x1 - 1, int(x0 + (i + .5) * (x1 - x0) / 48))][3] >= 200)
            for i in range(48)]
    lobes = []
    # 골 위치는 이번 원화의 세 봉우리를 분리하는 실제 x 표본이다.
    for left, right in ((0, 15), (15, 35), (35, 48)):
        profile = tops[left:right]
        low, high = min(profile), max(profile)
        normalized = [(high - y) / max(1, high - low) for y in profile]
        rows = []
        for index in range(33):
            fraction = index / 32
            xs = [i for i, value in enumerate(normalized) if value >= fraction]
            a, b = min(xs), max(xs) + 1
            center = ((a + b) / len(profile) - 1) * 5
            span = max(4, round((b - a) / len(profile) * 16))
            # 원화의 가파른 끝도 반높이에서는 8px 이상인 둥근 덩어리로 유지한다.
            if fraction <= .6:
                span = max(8, span)
            if fraction >= .94:
                span = 4
            rows.append([round(center, 3), span])
        tip_offset = rows[-1][0]
        for index, (center, span) in enumerate(rows):
            fraction = index / 32
            # 끝점은 이동 공간의 중앙에 두고 원화의 굽힘을 중간 높이에 보존한다.
            center = max(-2, min(2, center - tip_offset * fraction))
            rounded_span = max(4, round(16 * math.sqrt(1 - fraction ** 2)))
            span = max(10 if fraction <= .65 else 5, round(.4 * span + .6 * rounded_span))
            rows[index] = [round(center, 3), span]
        lobes.append(rows)
    return {'source_size': [width, height], 'source_crop_xyxy': [x0, y0, x1, y1],
            'source_top_profile_48': tops, 'lobe_rows_center_width': lobes}


def scoremorph_box(kind):
    image = blank(56, 56)
    color = rgba(SCOREMORPH_RAMPS[kind][0])
    for y in range(32, 56):
        inset = 2 if y in (32, 55) else 1 if y in (33, 54) else 0
        for x in range(4 + inset, 52 - inset):
            image[y][x] = color
    return image


def scoremorph_burn(seed, kind, tier):
    output = []
    ramp = [rgba(c) for c in SCOREMORPH_RAMPS[kind]]
    for frame in range(8):
        image = scoremorph_box(kind)
        # 전체 폭을 한 윤곽으로 채우고 기존 상자 윗변은 그리지 않는다.
        for x in range(4, 52):
            image[32][x] = image[33][x] = ramp[0]
        for lobe, center in enumerate((12, 28, 44)):
            phase = (frame + (2, 0, 5)[lobe]) % 8
            target = (10, 18, 28)[tier - 1]
            h = target - (2, 0, 3)[lobe] + SCOREMORPH_DY[phase]
            rows = seed['lobe_rows_center_width'][lobe]
            for rise in range(1, h + 1):
                fraction = rise / h
                offset, span = rows[round(fraction * 32)]
                cx = center + offset + SCOREMORPH_DX[phase] * fraction
                if rise == 1:
                    span, cx = 18, center
                left = round(cx - span / 2)
                for x in range(max(4, left), min(52, left + span)):
                    image[32 - rise][x] = ramp[0]
        # 하나의 실루엣을 열별로 채워 별도 불꽃 층이나 상자 접합선을 만들지 않는다.
        tops = [next((y for y in range(32) if image[y][x][3]), 32) for x in range(56)]
        for x in range(4, 52):
            top = tops[x]
            h = 32 - top
            boundary = 32 - max(1, round(h * (.32 + .15 * math.sin(x * .43 + frame * math.pi / 4))))
            for y in range(top, 34):
                image[y][x] = ramp[1] if y < boundary else ramp[0]
        # 작은 밝은 심지는 각 혀의 안쪽에만 둔다.
        for lobe, center in enumerate((12, 28, 44)):
            phase = (frame + (2, 0, 5)[lobe]) % 8
            h = (10, 18, 28)[tier - 1] - (2, 0, 3)[lobe] + SCOREMORPH_DY[phase]
            for rise in range(max(2, round(h * .42)), max(3, round(h * .80))):
                fraction = rise / h
                offset, span = seed['lobe_rows_center_width'][lobe][round(fraction * 32)]
                cx = center + offset + SCOREMORPH_DX[phase] * fraction - 1
                core_width = max(2, round(span * .40))
                left = round(cx - core_width / 2)
                for x in range(max(5, left), min(51, left + core_width)):
                    if image[32 - rise][x] == ramp[1]:
                        image[32 - rise][x] = ramp[2]
        output.append(image)
    return output


def scoremorph_between(box, flame, amount):
    if amount == 0:
        return [row[:] for row in box]
    if amount == 1:
        return [row[:] for row in flame]
    image = [row[:] for row in box]
    # y=38부터는 고정한다. 각 열의 위쪽만 보간해 같은 물체를 늘이고 줄인다.
    for x in range(4, 52):
        start = next(y for y in range(38) if box[y][x][3])
        end = next(y for y in range(38) if flame[y][x][3])
        top = round(start + (end - start) * amount)
        for y in range(38):
            image[y][x] = CLEAR
        for y in range(top, 38):
            sy = end + min(37 - end, int((y - top) * (38 - end) / (38 - top)))
            image[y][x] = box[38][x] if amount < .2 else flame[sy][x]
    return image


def scoremorph_measure(image, box, burning=False):
    seam = 0
    for y in range(55):
        run = 0
        for x in range(56):
            a, b = image[y][x], image[y + 1][x]
            run = run + 1 if a[3] and b[3] and a != b else 0
            seam = max(seam, run)
    result = {'number_area_differing_pixels': sum(image[y][x] != box[y][x]
              for y in range(38, 54) for x in range(6, 50)),
              'longest_horizontal_color_seam_px': seam,
              'components': component_count(image),
              'opaque_bottom_y': max(y for y, row in enumerate(image) if any(p[3] for p in row)),
              'cell_boundary_opaque_pixels': sum(image[y][x][3] > 0 for y in range(56) for x in (0, 55))
                  + sum(p[3] > 0 for p in image[0])}
    if burning:
        tongues = []
        profile = [next(y for y in range(38) if image[y][x][3]) for x in range(4, 52)]
        peaks, index = [], 0
        while index < 48:
            end = index + 1
            while end < 48 and profile[end] == profile[index]:
                end += 1
            if profile[index] < 32 and profile[index] < (profile[index - 1] if index else 38) and profile[index] < (profile[end] if end < 48 else 38):
                peaks.append((index + 4, end + 4, profile[index]))
            index = end
        cuts = [4]
        for a, b in zip(peaks, peaks[1:]):
            valley = max(profile[a[1] - 4:b[0] - 3])
            xs = [x for x in range(a[1], b[0] + 1) if profile[x - 4] == valley]
            cuts.append(round(sum(xs) / len(xs)))
        cuts.append(52)
        for lobe, (a0, b0, top) in enumerate(peaks):
            left, right = cuts[lobe:lobe + 2]
            tip_xs = list(range(a0, b0))
            cx = sum(tip_xs) / len(tip_xs)
            halfway = 32 - math.ceil((32 - top) / 2)
            x0 = min(range(left, right), key=lambda x: abs(x - cx))
            a = b = x0
            while a > left and image[halfway][a - 1][3]:
                a -= 1
            while b < right - 1 and image[halfway][b + 1][3]:
                b += 1
            tongues.append({'tip_xy': [cx, top], 'tip_cap_width_px': len(tip_xs),
                            'half_height_y': halfway, 'half_height_width_px': b - a + 1})
        result['tongues'] = tongues
        result['tongue_count'] = len(peaks)
        result['height_above_box_top_px'] = 32 - min(y for y, row in enumerate(image) if any(p[3] for p in row))
    return result


def scoremorph_audit(entries):
    palette = {rgba(c)[:3] for c in json.loads((ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))['colors']}
    result, decoded = {}, {}
    for name, entry in entries.items():
        width, height, strip = read_png(ASSETS / name)
        if (width, height) != (56 * entry['frames'], 56):
            raise ValueError(f'Unexpected sheet size: {name}')
        frames_data = [[row[i * 56:(i + 1) * 56] for row in strip] for i in range(entry['frames'])]
        decoded[name] = frames_data
        kind = entry['kind']
        result[name] = {**metrics(strip, palette), 'frames': [scoremorph_measure(f, scoremorph_box(kind), entry['phase'] != 'box') for f in frames_data],
                        'unique_frames': len({bytes(v for row in f for px in row for v in px) for f in frames_data})}
        if entry['phase'] == 'burn':
            measured = result[name]['frames']
            result[name]['loop_tip_motion_px_including_7_to_0'] = [[round(math.dist(measured[i]['tongues'][l]['tip_xy'], measured[(i + 1) % 8]['tongues'][l]['tip_xy']), 4) for i in range(8)] for l in range(3)]
            result[name]['loop_adjacent_changed_pixels_including_7_to_0'] = [sum(a != b for ra, rb in zip(frames_data[i], frames_data[(i + 1) % 8]) for a, b in zip(ra, rb)) for i in range(8)]
    continuity = {}
    for kind in SCOREMORPH_RAMPS:
        box = decoded[f'scoremorph-{kind}-box.png'][0]
        for tier in range(1, 4):
            ign, burn, settle = (decoded[f'scoremorph-{kind}-{p}-t{tier}.png'] for p in ('ignite', 'burn', 'settle'))
            difference = lambda a, b: sum(p != q for ra, rb in zip(a, b) for p, q in zip(ra, rb))
            continuity[f'{kind}-t{tier}'] = {'first_ignite_vs_box': difference(ign[0], box), 'last_ignite_vs_first_burn': difference(ign[-1], burn[0]),
                'first_settle_vs_last_burn': difference(settle[0], burn[-1]), 'last_settle_vs_box': difference(settle[-1], box)}
    all_frames = [f for item in result.values() for f in item['frames']]
    return {'files': result, 'continuity_differing_pixels': continuity,
        'total_frames': len(all_frames), 'number_area_differing_pixels': sum(f['number_area_differing_pixels'] for f in all_frames),
        'off_palette_count': sum(v['off_palette_count'] for v in result.values()),
        'semi_transparent_count': sum(v['semi_transparent_count'] for v in result.values()),
        'longest_horizontal_color_seam_px': max(f['longest_horizontal_color_seam_px'] for f in all_frames),
        'minimum_burn_tongue_width_at_half_height_px': min(t['half_height_width_px'] for n, v in result.items() if '-burn-' in n for f in v['frames'] for t in f['tongues']),
        'minimum_visible_morph_tongue_width_at_half_height_px': min(t['half_height_width_px'] for f in all_frames for t in f.get('tongues', [])),
        'all_frames_single_component': all(f['components'] == 1 for f in all_frames),
        'bottom_drift_px': max(f['opaque_bottom_y'] for f in all_frames) - min(f['opaque_bottom_y'] for f in all_frames),
        'cell_boundary_opaque_pixels': sum(f['cell_boundary_opaque_pixels'] for f in all_frames)}


def scoremorph_review(animations):
    """20행 검수 시트. 라벨과 128/x3는 이 시트에만 그린다."""
    labels = {**V3_FONT, 'i': ('010', '000', '010', '010', '010'),
              'r': ('000', '110', '101', '100', '100'),
              'b': ('100', '100', '110', '101', '110'),
              'o': ('000', '111', '101', '101', '111'),
              'g': ('111', '101', '111', '001', '111'),
              'n': ('000', '110', '101', '101', '101'),
              's': ('111', '100', '111', '001', '111'),
              '-': ('000', '000', '111', '000', '000')}
    def label(image, text, x0, y0):
        for letter in text:
            for y, row in enumerate(labels[letter]):
                for x, on in enumerate(row):
                    if on == '1':
                        image[y0 + y][x0 + x] = rgba('#ABE2B9')
            x0 += 4
    sheet = blank(88 + 8 * 60, 10 + len(animations) * 62, DARK)
    for row, (kind, phase, tier, frames_data) in enumerate(animations):
        y0 = 10 + row * 62
        label(sheet, kind, 3, y0 + 18)
        label(sheet, phase, 3, y0 + 26)
        if tier:
            label(sheet, 't' + str(tier), 3, y0 + 34)
        for i, frame in enumerate(frames_data):
            frame = [line[:] for line in frame]
            ink = DARK if kind == 'cell' else rgba('#F6EEDC')
            v3_text(frame, '128', 9, 41, 2, ink)
            v3_text(frame, 'x3', 36, 44, color=ink)
            paste(sheet, frame, 88 + i * 60, y0)
    save(REVIEW / 'scoremorph-sheet.png', [[p for p in row for _ in range(3)] for row in sheet for _ in range(3)])


def main_scoremorph():
    parser = argparse.ArgumentParser(description='v4 scoremorph assets; no game or git execution')
    parser.add_argument('--scoremorph', action='store_true')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args()
    data = json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
    if args.audit_only:
        print(json.dumps(scoremorph_audit(data['scoremorph_v4']['entries']), ensure_ascii=False, indent=2))
        return
    if args.source:
        seed = scoremorph_seed(args.source)
        source = {'path': str(args.source), 'sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(),
                  'generator': 'built-in imagegen', 'prompt_summary': SCOREMORPH_PROMPT}
    else:
        seed, source = data['scoremorph_v4']['seed'], data['scoremorph_v4']['source']
    source['generation_prompt'] = SCOREMORPH_GENERATION_PROMPT
    animations, entries = [], {}
    for kind in SCOREMORPH_RAMPS:
        box = scoremorph_box(kind)
        animations.append((kind, 'box', 0, [box]))
        for tier in range(1, 4):
            burn = scoremorph_burn(seed, kind, tier)
            ignite = [scoremorph_between(box, burn[0], p) for p in (0, .08, .25, .50, .76, 1)]
            settle = [scoremorph_between(box, burn[-1], p) for p in (1, .76, .50, .25, .08, 0)]
            animations.extend((kind, phase, tier, frames_data) for phase, frames_data in (('ignite', ignite), ('burn', burn), ('settle', settle)))
    for kind, phase, tier, frames_data in animations:
        name = f'scoremorph-{kind}-{phase}' + (f'-t{tier}' if tier else '') + '.png'
        save(ASSETS / name, [sum(rows, []) for rows in zip(*frames_data)])
        entries[name] = {'kind': kind, 'phase': phase, 'tier': tier, 'frames': len(frames_data),
                         'frame_size': [56, 56], 'sheet_size': [56 * len(frames_data), 56],
                         'columns': len(frames_data), 'rows': 1, 'fps': 10 if phase == 'burn' else 16 if tier else 0,
                         'loop': phase == 'burn', 'sha256': hashlib.sha256((ASSETS / name).read_bytes()).hexdigest()}
    scoremorph_review(animations)
    acceptance = scoremorph_audit(entries)
    data['scoremorph_v4'] = {'source': source, 'seed': seed, 'entries': entries,
        'palette': SCOREMORPH_RAMPS, 'frame_size': [56, 56], 'number_area_xywh_top_left': [6, 38, 44, 16],
        'box_xywh_top_left': [4, 32, 48, 24], 'pivot_bottom_left_px': [28, 0],
        'display_scale': 3, 'filter': 'nearest', 'native_seed_randomness': False,
        'tip_dx': SCOREMORPH_DX, 'tip_dy': SCOREMORPH_DY, 'tier_heights_above_box_top_px': [10, 18, 28],
        'sequence': 'box -> ignite 0..5 -> burn 0..7 repeated -> settle 0..5 -> box; exit burn after frame 7',
        'seam_measurement': 'Longest horizontal run of ANY different opaque colors across adjacent rows, including runs where the color pair changes; excludes exterior alpha edges; denominator is 48px opaque body width',
        'tongue_measurement': 'Final PNG of burn and non-flat morph frames: detect all local minima and flat tip plateaus of the actual top profile; basins split at actual valleys, own tip-to-box-top half-height, contiguous opaque run within basin; burn tip motion includes frame 7 -> 0',
        'review': {'path': 'docs/art-review/scoremorph-sheet.png', 'scale': 3, 'rows': 'per kind: box, ignite-t1, burn-t1, settle-t1, then t2, then t3', 'sample_text_only_on_review': ['128', 'x3']},
        'acceptance': acceptance, 'postprocess_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'game_run': False, 'build_run': False, 'playback_checked': False, 'git_run': False}
    MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    scoremorph_notes(data['scoremorph_v4'])
    summary = {k: v for k, v in acceptance.items() if k != 'files'}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def scoremorph_notes(block):
    path = REVIEW / 'flame-v2.md'
    if '\n## v4 상자↔불꽃 변형' in path.read_text(encoding='utf-8-sig'):
        return
    audit_data = block['acceptance']
    notes = '''

## v4 상자↔불꽃 변형

평상시에는 차분한 상자다. 점수 장면이 시작되면 상자의 윗부분 자체가 부풀고 세 개의 굵은 혀로 갈라져 올라간다. 장면이 끝나면 같은 윤곽이 가라앉아 원래 상자로 돌아온다. 옛 상자 윗변·뚜껑·단·외곽선은 따로 그리지 않는다. 첨부 1은 개념 참고이며 저장소에 복사하지 않았다. 첨부 2의 굵은 혀와 두 밝은 평면색을 사용한다.

내장 imagegen으로 투명 원화 한 장을 생성했다. 원화의 세 혀 윤곽을 48열로 표본화하고, 각 혀의 행별 중심·폭을 manifest에 보존했다. 원화의 기울기와 비대칭을 유지하면서 반높이 폭을 보강하고 끝을 둥글게 정리했다. 원화의 음영·반투명 가장자리는 최종 PNG에 옮기지 않았다. 프레임은 이 seed에서 난수 없이 생성한다. 생성 원화 경로·SHA256·실제 프롬프트 전문·seed·후처리 해시는 `manifest-flame.json`의 `scoremorph_v4`에 있다. 원화 자체는 imagegen 기본 폴더에 보존하며 저장소에 추가하지 않았다.

### 자산과 좌표

- `scoremorph-yut-*`, `scoremorph-cell-*`: 종류별 10개, 전체 20개 PNG, 총 122프레임.
- 모든 프레임: 56×56, 가로 스트립 1행. 아래 중앙 피벗 (28,0), nearest 3배, 화면 프레임 폭 168px.
- 상자: 원본 좌상단 (4,32), 48×24, 단색. 실제 바닥은 모든 프레임 y=55다.
- 숫자 영역: 원본 좌상단 (6,38), 44×16. 모든 프레임에서 위치·RGBA가 같다. 숫자는 게임이 별도로 그린다.
- 윷 색: #02464A / #82BB9D / #ABE2B9. 칸 색: #E85C34 / #FDC749 / #F6EEDC. 투명도는 0 또는 255다.

| 단계 | 파일 끝부분 | 프레임 | 의도 FPS | 동작 |
|---|---|---:|---:|---|
| 대기 | -box.png | 1 | 0 | 정지 |
| 점화 | -ignite-t1..3.png | 각 6 | 16 | 한 번 |
| 연소 | -burn-t1..3.png | 각 8 | 10 | 반복 |
| 진정 | -settle-t1..3.png | 각 6 | 16 | 한 번 |

재생 순서: box → ignite 0..5 → burn 0..7 반복 → settle 0..5 → box. burn 종료는 7번 프레임 뒤에 맞춘다. ignite 마지막은 burn 첫 프레임과 같고, settle 첫 프레임은 burn 마지막과 같으며, settle 마지막은 box와 같다. t1/t2/t3의 원래 상자 윗변 위 최대 높이는 위상에 따라 10~12 / 18~20 / 28~30px다.

### 최종 PNG 수치

'''
    notes += ('| 항목 | 결과 |\n|---|---|\n'
              f"| 전체 122프레임의 44×16 숫자 영역 차이 | {audit_data['number_area_differing_pixels']}px |\n"
              '| 첫 점화↔상자 / 마지막 점화↔첫 연소 | 두 종류·세 티어 모두 0px |\n'
              '| 첫 진정↔마지막 연소 / 마지막 진정↔상자 | 두 종류·세 티어 모두 0px |\n'
              f"| 팔레트 밖 / 반투명 | {audit_data['off_palette_count']} / {audit_data['semi_transparent_count']}px |\n"
              f"| 물체 내부 최장 수평 색 경계 | {audit_data['longest_horizontal_color_seam_px']}px / 몸체 48px = {audit_data['longest_horizontal_color_seam_px'] / 48 * 100:.2f}% (40% 이하) |\n"
              f"| 연소 혀의 반높이 최소 폭 | {audit_data['minimum_burn_tongue_width_at_half_height_px']}px (기준 5px 이상) |\n"
              f"| 점화·진정 포함 보이는 혀의 반높이 최소 폭 | {audit_data['minimum_visible_morph_tongue_width_at_half_height_px']}px |\n"
              '| 연소 혀 수 / 끝 너비 | 모든 프레임 3개 / 각 5px |\n'
              '| 연소 끝점 이동, 7→0 포함 | 세 혀 모두 약 2.8284px/프레임 |\n'
              '| 바닥 드리프트 / 셀 위·좌·우 경계 접촉 | 0 / 0px |\n'
              '| 연결 성분 | 모든 프레임 1개 |\n')
    notes += '''
수평 경계는 서로 다른 불투명 색이 상하로 맞닿는 연속 구간을 센다. 구간 도중 색 쌍이 바뀌어도 이어서 세며, 투명 배경과 닿는 외곽은 제외한다. 기준 폭은 프레임의 여백을 제외한 몸체 48px다. 혀는 최종 PNG의 열별 최상단에서 국소 봉우리와 평평한 끝을 찾는다. 실제 골에서 영역을 나누고 각 혀의 끝과 원래 상자 윗변 사이 반높이에서 연속 불투명 폭을 측정한다. 고정 검색 창으로 옆 혀를 잘못 세지 않는다. 프레임별 값·색·연결·전환·7→0 이동량은 manifest의 acceptance에 있다.

검수 시트: `docs/art-review/scoremorph-sheet.png`, nearest 3배. 윷 10행 다음 칸 10행이다. 종류별 box → ignite-t1 → burn-t1 → settle-t1 → t2 세 단계 → t3 세 단계 순서다. 열은 각 스트립의 실제 프레임 순서이며 빈 칸은 추가 프레임이 아니다. 128과 x3는 검수 시트의 숫자 영역에만 그렸다. 윷 글자는 크림, 칸 글자는 먹색이다.

재생성: `python -B run-test/flame_sheet_tools.py --scoremorph`. PNG 수치 재확인: 같은 명령에 `--audit-only`를 붙인다. 기존 v2~v3.1 자산·기록과 도구의 기존 진입 경로는 보존한다. v4 명령은 지정한 20개 PNG·manifest·검수 시트·이 절만 생성한다. 문서·스크립트·JSON은 UTF-8 BOM이다.

정적 PNG 프레임 검사를 수행했다. Git·게임·빌드·실제 속도의 재생 테스트는 실행하지 않았다. 사용자 테스트: 3배 nearest에서 점화·진정 16fps, 연소 10fps로 재생한다. 7→0 반복 연결과 숫자 고정, 마지막 진정의 상자 복귀를 확인한다. 화면에서는 두 168px 프레임을 나란히 배치해 t3가 점수 영역 높이 180px 안에 들어가는지 확인한다. 외부 애니메이션 모델·새 의존성·저장소 임시 파일은 없다.
'''
    path.write_bytes(path.read_bytes() + notes.encode('utf-8'))


if __name__ == '__main__':
    if '--scoremorph' in sys.argv:
        main_scoremorph()
    else:
        main_v31()
