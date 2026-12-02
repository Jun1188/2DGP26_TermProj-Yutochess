"""생성된 4×2 원화를 게임용 불꽃 시트로 변환한다. 테스트·검증기는 실행하지 않는다."""
import argparse
from collections import Counter, deque
import hashlib
import json
from pathlib import Path

from process_flame_sheet import read_png, write_png
from flame_sheet_tools import scoremorph_box, scoremorph_between

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / 'docs' / 'detailed-design' / 'assets' / 'pixel-v2'
REVIEW = HERE.parent / 'docs' / 'art-review'
CLEAR = (0, 0, 0, 0)
RAMPS = {'yut': ((2, 70, 74, 255), (130, 187, 157, 255), (171, 226, 185, 255)),
         'cell': ((232, 92, 52, 255), (253, 199, 73, 255), (246, 238, 220, 255))}
PROMPT = ('사용자 재첨부 레퍼런스: 상자 몸체에서 이어지는 굵고 불규칙하게 말리는 불꽃. '
          '서로 다른 높이의 5~7개 혀와 갈라짐, 정규 삼각 봉우리 반복 금지. '
          '4열 2행 8프레임, 투명 배경, 청록·민트·연민트 3색, 글자 없음.')


def save(path, pixels):
    write_png(path, len(pixels[0]), len(pixels), pixels)


def nearest(pixel):
    return min(range(3), key=lambda i: sum((pixel[c] - RAMPS['yut'][i][c]) ** 2 * (3, 4, 2)[c] for c in range(3)))


def source_frames(source):
    width, height, pixels = read_png(source)
    frames = []
    for index in range(8):
        x0, x1 = index % 4 * width // 4, (index % 4 + 1) * width // 4
        y0, y1 = index // 4 * height // 2, (index // 4 + 1) * height // 2
        cell = [row[x0:x1] for row in pixels[y0:y1]]
        h, w = len(cell), len(cell[0])
        opaque = {(x, y) for y, row in enumerate(cell) for x, p in enumerate(row) if p[3] >= 192}
        groups = []
        while opaque:
            start = opaque.pop()
            group, todo = {start}, deque([start])
            while todo:
                x, y = todo.popleft()
                for point in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if point in opaque:
                        opaque.remove(point)
                        group.add(point)
                        todo.append(point)
            groups.append(group)
        body = max(groups, key=len)
        bottom = max(y for x, y in body)
        mid_y = max(0, bottom - round(h * .15))
        row = [x for x, y in body if y == mid_y]
        left, right = min(row), max(row) + 1
        bright_rows = [y for y in range(bottom) if sum((x, y) in body and nearest(cell[y][x]) > 0
                       for x in range(left, right)) >= (right - left) * .12]
        seam = max(bright_rows) + 1
        top = min(y for x, y in body)
        frames.append(dict(pixels=cell, body=body, left=left, right=right, seam=seam, top=top))
    return frames


def native_frames(source):
    frames = source_frames(source)
    fire_height = max(f['seam'] - f['top'] for f in frames)
    output = []
    for f in frames:
        image = [[-1] * 56 for _ in range(56)]
        for y in range(38):
            sy = f['seam'] + (y - 32) * fire_height / 28
            for x in range(2, 54):
                sx = f['left'] + (x - 4 + .5) * (f['right'] - f['left']) / 48
                samples = []
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        px, py = round(sx + dx), round(sy + dy)
                        samples.append(nearest(f['pixels'][py][px]) if (px, py) in f['body'] else -1)
                image[y][x] = Counter(samples).most_common(1)[0][0]
        # 윗부분의 말림·틈은 원화 그대로 두고 숫자 위쪽 밑몸통만 조밀하게 잇는다.
        tops = [next((y for y in range(38) if image[y][x] >= 0), 32) for x in range(56)]
        for x in range(4, 52):
            top, flame_h = tops[x], max(1, 32 - tops[x])
            for y in range(top, 38):
                if y >= 32 - flame_h * .48:
                    image[y][x] = max(0, image[y][x])
                if image[y][x] >= 0:
                    rise = (32 - y) / flame_h
                    image[y][x] = 2 if rise >= .70 else 1 if rise >= .26 else 0
        output.append(image)
    return output


def burn_frames(native, kind, tier):
    result = []
    height = (10, 18, 28)[tier - 1]
    for frame in native:
        image = scoremorph_box(kind)
        for y in range(32 - height, 38):
            sy = min(37, round(32 + (y - 32) * 28 / height))
            for x in range(2, 54):
                value = frame[sy][x]
                if value >= 0:
                    image[y][x] = RAMPS[kind][value]
        # 44×16 숫자 자리와 하단은 기존 상자에서 정확히 복사한다.
        box = scoremorph_box(kind)
        image[38:] = [row[:] for row in box[38:]]
        result.append(image)
    return result


def review(animations):
    rows = []
    for kind in RAMPS:
        for tier in (1, 2, 3):
            rows.append(animations[(kind, 'burn', tier)])
    sheet = [[CLEAR] * (56 * 8) for _ in range(56 * len(rows))]
    for r, frames in enumerate(rows):
        for c, frame in enumerate(frames):
            for y in range(56):
                sheet[r * 56 + y][c * 56:c * 56 + 56] = frame[y]
    save(REVIEW / 'flame-v5-sheet.png', [[p for p in row for _ in range(3)] for row in sheet for _ in range(3)])
    preview = [[(14, 16, 26, 255)] * 128 for _ in range(64)]
    glyph_w, glyph_h, glyphs = read_png(ASSETS / 'digits-cream.png')
    _, _, dark_glyphs = read_png(ASSETS / 'digits-ink.png')
    gif_frames = []
    for index in range(8):
        frame = [row[:] for row in preview]
        for kind, left, text, atlas in (('yut', 4, '×3', glyphs), ('cell', 68, '21600', dark_glyphs)):
            art = animations[(kind, 'burn', 3)][index]
            for y, row in enumerate(art):
                for x, p in enumerate(row):
                    if p[3]:
                        frame[y + 4][left + x] = p
            tx, ty = left + 28 - len(text) * 4, 44
            for char in text:
                source_x = '0123456789×+-,.'.index(char) * 8
                for y in range(glyph_h):
                    for x in range(8):
                        p = atlas[y][source_x + x]
                        if p[3]:
                            frame[ty + y][tx + x] = p
                tx += 8
        gif_frames.append(frame)
    save(REVIEW / 'flame-v5-preview.png', [[p for p in row for _ in range(3)] for row in gif_frames[2] for _ in range(3)])
    # Pillow가 이미 있을 때만 저비용 미리보기 GIF를 만든다. 새 의존성은 설치하지 않는다.
    try:
        from PIL import Image
    except ImportError:
        return
    images = []
    for pixels in gif_frames:
        img = Image.new('RGBA', (128, 64))
        img.putdata([p for row in pixels for p in row])
        images.append(img.resize((384, 192), Image.Resampling.NEAREST))
    images[0].save(REVIEW / 'flame-v5-preview.gif', save_all=True, append_images=images[1:], duration=100, loop=0, disposal=2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    args.source = args.source.resolve()
    native = native_frames(args.source)
    animations, entries = {}, {}
    for kind in RAMPS:
        box = scoremorph_box(kind)
        animations[(kind, 'box', 0)] = [box]
        for tier in (1, 2, 3):
            burn = burn_frames(native, kind, tier)
            animations[(kind, 'burn', tier)] = burn
            animations[(kind, 'ignite', tier)] = [scoremorph_between(box, burn[0], p) for p in (0, .08, .25, .5, .76, 1)]
            animations[(kind, 'settle', tier)] = [scoremorph_between(box, burn[-1], p) for p in (1, .76, .5, .25, .08, 0)]
    for (kind, phase, tier), frames in animations.items():
        name = f'scoremorph-v5-{kind}-{phase}' + (f'-t{tier}' if tier else '') + '.png'
        path = ASSETS / name
        save(path, [sum(rows, []) for rows in zip(*frames)])
        entries[name] = dict(frame_size=[56, 56], frames=len(frames), fps=10 if phase == 'burn' else 16 if tier else 0,
                             loop=phase == 'burn', pivot=[28, 0], number_area=[6, 38, 44, 16])
    review(animations)
    path = ASSETS / 'manifest-flame.json'
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    data['scoremorph_v5'] = dict(source=str(args.source.relative_to(HERE.parent)),
        source_sha256=hashlib.sha256(args.source.read_bytes()).hexdigest(), generator='built-in imagegen',
        prompt_summary=PROMPT, entries=entries, display_scale=3, filter='nearest', reference_policy='concept only; reference is not copied',
        number_area_identity='rows 38..55 copied from unchanged calm box; not audited',
        continuity='ignite[-1] is burn[0]; settle[0] is burn[-1]; settle[-1] is box',
        game_run=False, tests_run=False, playback_verified=False)
    data['active_scoremorph_revision'] = 'scoremorph_v5'
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')


if __name__ == '__main__':
    main()
