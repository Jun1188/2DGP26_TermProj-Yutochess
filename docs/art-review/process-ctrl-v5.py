"""Extract the imagegen masters and assemble the static control-panel review."""

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont


REVIEW = Path(__file__).resolve().parent
ASSETS = REVIEW.parent / 'detailed-design/assets/pixel-v2'
GENERATION = '01a24555-6477-7b32-aa9b-e4cccc28ed8d'
MASTERS = {
    'panel': 'exec-0ea2aab3-d804-4a15-a50f-96873e4362cb.png',
    'reel': 'exec-505939f5-67ca-4c16-ba6e-11bab57524f2.png',
    'lever': 'exec-46a19f32-cc50-4adf-b7ab-02f55c1fe6de.png',
    'button': 'exec-44775874-8caf-419d-888a-e8e3ceb4af35.png',
    'glow': 'exec-5aefd86b-3d3f-4b57-a9ee-27f3ec57f514.png',
}
NEAREST = Image.Resampling.NEAREST
BOX = Image.Resampling.BOX
INK, NAVY, SLATE = '#0E101A', '#181E2E', '#22304A'
TEAL, JADE, MOSS, MINT = '#014346', '#215950', '#447058', '#82BB9D'
CREAM, BRONZE, BRASS, GOLD = '#F6EEDC', '#7A5A2A', '#CFA24C', '#FDC749'
RED, VERMILION, GREY = '#962828', '#E85C34', '#787F96'
SCREEN = (1280, 900)
PANEL = (776, 284, 488, 256)
STATUS = (792, 506, 368, 22)
REELS = [(792 + index * 94, 380, 84, 120) for index in range(4)]
BUTTONS = [(792 + index * 127, 300, 114, 51) for index in range(3)]
LEVER = (1172, 296, 72, 228)
CORNER = 12
SCALE = 3
BUTTON_KINDS = ('select', 'reroll', 'confirm')
BUTTON_STATES = ('normal', 'hot', 'pressed', 'disabled')


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8-sig')


def png_bytes(image):
    stream = BytesIO()
    image.save(stream, format='PNG')
    return stream.getvalue()


def load_png(path):
    with Image.open(path) as image:
        return image.convert('RGBA')


def tiles(image, columns, rows):
    w, h = image.size
    return [image.crop((x*w//columns, y*h//rows, (x+1)*w//columns, (y+1)*h//rows))
            for y in range(rows) for x in range(columns)]


def extract(image, size, swatches, coverage=112):
    """Key magenta before box sampling so it cannot contaminate the palette."""
    pixels = np.array(image)
    r, g, b = pixels[:, :, :3].astype(np.int16).transpose(2, 0, 1)
    key = (r > 142) & (b > 115) & (np.minimum(r, b) - g > 46)
    pixels[key] = 0
    keyed = Image.fromarray(pixels)
    crop = keyed.crop(keyed.getbbox(alpha_only=True)).resize(size, BOX)
    sampled = np.asarray(crop)
    colors = np.array([ImageColor.getrgb(color) for color in swatches], dtype=np.int32)
    difference = sampled[:, :, None, :3].astype(np.int32) - colors[None, None, :, :]
    nearest = (difference ** 2).sum(axis=3).argmin(axis=2)
    result = np.zeros_like(sampled)
    opaque = sampled[:, :, 3] >= coverage
    result[opaque, :3] = colors[nearest[opaque]]
    result[opaque, 3] = 255
    return Image.fromarray(result)


def recolor(image, mapping):
    pixels = np.asarray(image)
    result = pixels.copy()
    for old, new in mapping.items():
        mask = (pixels == (*ImageColor.getrgb(old), 255)).all(axis=-1)
        result[mask, :3] = ImageColor.getrgb(new)
    return Image.fromarray(result)


def neighbors(pixels, x, y):
    height, width = pixels.shape[:2]
    return [tuple(pixels[ny, nx]) for nx, ny in ((x-1, y), (x+1, y), (x, y-1), (x, y+1))
            if 0 <= nx < width and 0 <= ny < height]


def clean(image):
    """Merge isolated shades into adjacent clusters, retaining connected silhouettes."""
    pixels = np.array(image)
    for _ in range(3):
        snapshot = pixels.copy()
        for y, x in zip(*np.nonzero(snapshot[:, :, 3])):
            color = tuple(snapshot[y, x])
            nearby = neighbors(snapshot, x, y)
            if color in nearby:
                continue
            solid = [neighbor for neighbor in nearby if neighbor[3]]
            if solid:
                pixels[y, x] = Counter(solid).most_common(1)[0][0]
            else:
                pixels[y, x] = 0
        if np.array_equal(snapshot, pixels):
            break
    return Image.fromarray(pixels)


def place(base, part, x, y):
    base.alpha_composite(part, (x, y))


def make_reels(master, add):
    well_source, yut_source, o_source, x_source, lock_source, streak_source = tiles(master, 3, 2)
    well = extract(well_source, (28, 40), (INK, NAVY, TEAL, MOSS, BRONZE, BRASS))
    yut = extract(yut_source, (8, 21), (INK, BRONZE, BRASS, GOLD))
    symbol_size = (12, 11)
    front = extract(o_source, symbol_size, (CREAM,), 92)
    back = extract(x_source, symbol_size, (CREAM,), 92)
    lock = extract(lock_source, (11, 13), (INK, BRONZE, BRASS, GOLD))
    streaks = extract(streak_source, (21, 17), (BRASS,), 106)

    add('reel-empty', [well])
    filled = well.copy()
    place(filled, yut, 10, 6)
    add('reel-filled', [filled])
    short_yut = yut.resize((8, 15), NEAREST)
    for name, symbol in (('front-o', front), ('back-x', back)):
        face = well.copy()
        place(face, symbol, 8, 5)
        place(face, short_yut, 10, 18)
        add(f'reel-{name}', [face])

    overlay = Image.new('RGBA', well.size)
    place(overlay, lock, 15, 23)
    add('reel-locked', [overlay])
    spinning = []
    for rise in (0, 8, 16, 24):
        moving = Image.new('RGBA', (22, 32))
        for offset in (-32, 0, 32):
            place(moving, recolor(streaks, {BRASS: BRONZE}), 0, rise + offset + 4)
            place(moving, short_yut, 7, rise + offset)
        frame = well.copy()
        place(frame, moving, 3, 4)
        spinning.append(frame)
    add('reel-spin', spinning, fps=20, loop=True)


def make_lever(master, add):
    knob_source, shaft_source, base_source, halo_source = tiles(master, 2, 2)
    knob = extract(knob_source, (12, 14), (INK, RED, VERMILION, BRONZE, BRASS, GOLD))
    shaft = extract(shaft_source, (3, 49), (BRONZE, BRASS, GOLD))
    base = extract(base_source, (22, 18), (INK, TEAL, JADE, MOSS, MINT, BRONZE, BRASS, GOLD))
    halo = extract(halo_source, (20, 19), (BRASS,), 90)

    def pose(top, grip, light=None):
        frame = Image.new('RGBA', (24, 76))
        if light:
            place(frame, recolor(halo, {BRASS: light}), 2, top - 3)
        height = 61 - (top + grip.height - 2)
        place(frame, base, 1, 57)
        if height > 0:
            place(frame, shaft.resize((3, height), NEAREST), 10, top + grip.height - 2)
        place(frame, grip, (24 - grip.width) // 2, top)
        return frame

    add('lever-idle', [pose(5, knob)])
    add('lever-ready', [pose(5, knob, color) for color in (BRONZE, BRASS, GOLD, BRASS)],
        fps=6, loop=True)
    held = recolor(knob, {RED: VERMILION, BRASS: GOLD, GOLD: CREAM})
    add('lever-grab', [pose(5, held)])
    drop = (5, 8, 13, 19, 27, 36, 45, 50)
    pulling = [pose(top, held.resize((12, 14 if top < 45 else 12), NEAREST)) for top in drop]
    add('lever-pull', pulling, fps=16)
    add('lever-return', [pose(28, knob), pose(5, knob)], fps=12)


def make_buttons(master, glow_master, add):
    plate_source, *icon_sources = tiles(master, 2, 2)
    plate = extract(plate_source, (38, 17), (INK, TEAL, BRONZE, BRASS), 104)
    accent = (CREAM, BRASS, GOLD)
    body_colors = {
        'normal': {},
        'hot': {TEAL: JADE, BRONZE: BRASS, BRASS: GOLD},
        'pressed': {TEAL: NAVY, BRONZE: BRASS},
        'disabled': {TEAL: SLATE, BRONZE: NAVY, BRASS: NAVY},
    }
    for name, source, color in zip(BUTTON_KINDS, icon_sources, accent):
        icon = extract(source, (5, 6), (color,), 92)
        for state in BUTTON_STATES:
            body = recolor(plate, body_colors[state])
            icon_at = 5
            if state == 'pressed':
                raised = body
                body = Image.new('RGBA', (38, 17))
                place(body, raised.resize((38, 16), NEAREST), 0, 1)
                icon_at += 1
            tint = {'hot': GOLD if name != 'select' else CREAM, 'disabled': GREY}.get(state, color)
            place(body, recolor(icon, {color: tint}), 1, icon_at)
            add(f'btn-{name}-{state}', [body])

    edge = extract(glow_master, (40, 19), (BRASS,), 58)
    add('btn-glow', [recolor(edge, {BRASS: shade}) for shade in (BRONZE, BRASS, GOLD, BRASS)],
        fps=6, loop=True)


def strip(frames):
    w, h = frames[0].size
    image = Image.new('RGBA', (w * len(frames), h))
    for index, frame in enumerate(frames):
        place(image, frame, index * w, 0)
    return image


def measure(frame, palette):
    pixels = np.asarray(frame)
    count = Counter(tuple(pixel) for pixel in pixels.reshape((-1, 4)))
    isolated = 0
    for y, x in zip(*np.nonzero(pixels[:, :, 3])):
        isolated += tuple(pixels[y, x]) not in neighbors(pixels, x, y)
    return {
        'visible_pixels': int(np.count_nonzero(pixels[:, :, 3])),
        'isolated_pixels': int(isolated),
        'partial_alpha_pixels': sum(n for rgba, n in count.items() if 0 < rgba[3] < 255),
        'outside_palette_pixels': sum(n for rgba, n in count.items() if rgba[3] and rgba[:3] not in palette),
    }


def nine_slice(image, width, height):
    source = (0, CORNER, 48 - CORNER, 48)
    cap = CORNER * SCALE
    xs, ys = (0, cap, width - cap, width), (0, cap, height - cap, height)
    result = Image.new('RGBA', (width, height))
    for y in range(3):
        for x in range(3):
            crop = image.crop((source[x], source[y], source[x+1], source[y+1]))
            part = crop.resize((xs[x+1] - xs[x], ys[y+1] - ys[y]), NEAREST)
            place(result, part, xs[x], ys[y])
    return result


def make_sheet(frames):
    sheet = Image.new('RGBA', (1360, 2220), NAVY)
    draw = ImageDraw.Draw(sheet)
    fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    regular = fonts / 'malgun.ttf'
    bold = fonts / 'malgunbd.ttf'
    font_cache = {size: ImageFont.truetype(str(regular), size) for size in (14, 16, 18, 20, 22)}
    title_font = ImageFont.truetype(str(bold), 37)

    def label(x, y, value, size=16, color=CREAM, anchor='la'):
        draw.text((x, y), value, font=font_cache[size], fill=color, anchor=anchor)

    def sprite(name, dx, dy, scale=3, index=0, target=sheet):
        art = frames[name][index]
        place(target, art.resize((art.width * scale, art.height * scale), NEAREST), dx, dy)

    def sequence(name, x, y, scale=3, gap=15, labels=True):
        width = frames[name][0].width * scale
        height = frames[name][0].height * scale
        for index in range(len(frames[name])):
            dx = x + index * (width + gap)
            sprite(name, dx, y, scale, index)
            if labels:
                label(dx + width // 2, y + height + 7, str(index + 1), 14, GREY, 'ma')

    draw.text((40, 30), '윷토체스 조작 패널', font=title_font, fill=CREAM)
    label(40, 88, '1280×900 배치 예시  ·  정적 조립  ·  스프라이트 최근접 3배', 20, MINT)
    label(1320, 54, 'CTRL V5', 18, BRASS, 'ra')

    sx, sy = 40, 132
    screen = Image.new('RGBA', SCREEN, INK)
    scene = ImageDraw.Draw(screen)

    def rect(box):
        x, y, w, h = box
        return x, SCREEN[1] - y - h, w, h

    def put(name, box, index=0):
        x, y, _, _ = rect(box)
        sprite(name, x, y, index=index, target=screen)

    def scene_text(x, y, value, size=18, color=CREAM, anchor='mm'):
        scene.text((x, SCREEN[1] - y), value, font=font_cache[size], fill=color, anchor=anchor)

    x, y, w, h = rect(PANEL)
    place(screen, nine_slice(frames['panel'][0], w, h), x, y)
    for index, (name, box) in enumerate(zip(('reel-empty', 'reel-filled', 'reel-front-o', 'reel-back-x'), REELS)):
        put(name, box)
        if index == 1:
            scene_text(box[0] + box[2] // 2, box[1] + 15, '2', 16)
        elif index == 3:
            put('reel-locked', box)
    for index, (kind, state, name, box) in enumerate(zip(
            BUTTON_KINDS, ('hot', 'normal', 'disabled'), ('선택', '리롤', '확정'), BUTTONS)):
        put(f'btn-{kind}-{state}', box)
        if index == 0:
            put('btn-glow', (box[0] - SCALE, box[1] - SCALE, box[2] + 2 * SCALE, box[3] + 2 * SCALE), 1)
        scene_text(box[0] + box[2] // 2, box[1] + box[3] // 2, name, 18, GREY if index == 2 else CREAM)
    put('lever-ready', LEVER, 1)
    scene_text(STATUS[0] + STATUS[2] // 2, STATUS[1] + STATUS[3] // 2, '조작 대기', 18)
    draw.rectangle((sx-1, sy-1, sx + SCREEN[0], sy + SCREEN[1]), outline=SLATE)
    place(sheet, screen, sx, sy)
    label(sx + 36, sy + 60, 'Pico2D 배치 좌표', 22, MINT)
    label(sx + 36, sy + 112, '패널 (776, 284)  ·  488×256', 18)
    label(sx + 36, sy + 145, '릴 (792 + i×94, 380)  ·  84×120', 18)
    label(sx + 36, sy + 178, '버튼 (792 + i×127, 300)  ·  114×51', 18)
    label(sx + 36, sy + 211, '레버 (1172, 296)  ·  72×228', 18)
    label(sx + 36, sy + 259, '왼쪽 아래 원점  ·  부품 상태를 섞어서 표시', 16, GREY)

    label(40, 1064, '몸체와 릴', 22, MINT)
    for index, (name, caption) in enumerate((('panel', '몸체 원본 4배'), ('reel-empty', '빈 릴'),
            ('reel-filled', '윷 채움'), ('reel-front-o', '앞면 O'), ('reel-back-x', '뒷면 X'), ('reel-locked', '잠금 합성'))):
        x = 40 + index * 212
        label(x, 1104, caption)
        if name == 'reel-locked':
            sprite('reel-front-o', x, 1136, 4)
        sprite(name, x, 1136, 4)
    label(1224, 1104, '덮개 원본')
    sprite('reel-locked', 1224, 1136, 4)

    label(280, 1344, '릴 회전   20 fps', 18, MINT)
    sequence('reel-spin', 280, 1376, 3)
    label(40, 1344, '버튼 빛 테두리   6 fps', 18, MINT)
    for index in range(4):
        x, y = 40 + index % 2 * 110, 1384 + index // 2 * 53
        sprite('btn-select-normal', x + 2, y + 2, 2)
        sprite('btn-glow', x, y, 2, index)

    label(720, 1344, '버튼 4개 상태   3배', 18, MINT)
    for index, name in enumerate(('기본', '호버', '누름', '비활성')):
        label(800 + index * 128, 1374, name, 14, GREY)
    for row, (kind, caption) in enumerate(zip(BUTTON_KINDS, ('선택', '리롤', '확정'))):
        y = 1404 + row * 59
        label(720, y + 12, caption)
        for col, state in enumerate(BUTTON_STATES):
            sprite(f'btn-{kind}-{state}', 800 + col * 128, y)

    label(40, 1608, '레버 상태와 동작 프레임   3배', 22, MINT)
    lever_groups = (('lever-idle', 40, '대기'), ('lever-grab', 141, '호버'),
                    ('lever-ready', 262, '당길 차례   6 fps'), ('lever-return', 686, '복귀   12 fps'))
    for name, x, caption in lever_groups:
        label(x, 1648, caption)
        sequence(name, x, 1677, labels=len(frames[name]) > 1)
    label(40, 1942, '당김   16 fps', 18)
    sequence('lever-pull', 166, 1942)
    return sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path.home() / '.codex/generated_images' / GENERATION)
    parser.add_argument('--out', type=Path, help='Use a separate directory with assets/ and review/ subdirectories.')
    args = parser.parse_args()
    assets = args.out / 'assets' if args.out else ASSETS
    review = args.out / 'review' if args.out else REVIEW
    palette = {ImageColor.getrgb(color) for color in json.loads(
        (ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))['colors']}
    raw_paths = {name: args.source / file for name, file in MASTERS.items()}
    raw = {name: load_png(path) for name, path in raw_paths.items()}
    frames = {}
    manifest_assets = []

    def add(name, sprites, fps=0, loop=False):
        frames[name] = [clean(sprite) for sprite in sprites]
        w, h = sprites[0].size
        manifest_assets.append({
            'file': f'v5-ctrl-{name}.png', 'source_frame_size': [w, h],
            'strip_size': [w * len(sprites), h], 'frames': len(sprites),
            'layout': 'horizontal', 'fps': fps, 'loop': loop,
        })

    panel = extract(raw['panel'], (48, 48), (INK, NAVY, TEAL, BRONZE, BRASS), 106)
    add('panel', [panel])
    manifest_assets[0]['nine_slice'] = {'left': CORNER, 'top': CORNER, 'right': CORNER, 'bottom': CORNER}
    make_reels(raw['reel'], add)
    make_lever(raw['lever'], add)
    make_buttons(raw['button'], raw['glow'], add)

    payloads = {}
    totals = Counter()
    audits = []
    for item, (name, sprites) in zip(manifest_assets, frames.items()):
        data = png_bytes(strip(sprites))
        payloads[assets / item['file']] = data
        per_frame = [measure(frame, palette) for frame in sprites]
        total = Counter()
        for measurement in per_frame:
            total.update(measurement)
        totals.update(total)
        audits.append({'file': item['file'], 'size': item['strip_size'], 'totals': dict(total),
                       'frames': per_frame, 'distinct_frames': len({frame.tobytes() for frame in sprites}),
                       'sha256': sha256(data).hexdigest()})
    manifest = {
        'schema': 1, 'palette': 'palette.json', 'alpha': [0, 255], 'display_scale': SCALE,
        'filter': 'nearest', 'frame_origin': 'top-left', 'screen_origin': 'bottom-left',
        'screen_size': SCREEN,
        'screen_rects': {'panel': PANEL, 'status_text': STATUS, 'reels': REELS, 'buttons': BUTTONS, 'lever': LEVER},
        'text_reservations': {'origin': 'top-left', 'reel_filled': [0, 30, 28, 10], 'buttons': [6, 4, 26, 9]},
        'button_glow_screen_offset': [-SCALE, -SCALE], 'assets': manifest_assets,
    }
    metrics = {
        'asset_count': len(audits), 'frame_count': sum(item['frames'] for item in manifest_assets),
        'method': 'Count visible pixels per native frame. An isolated pixel has no identically colored '
                  'orthogonal neighbor in the same frame. Palette membership counts visible RGB only.',
        'totals': dict(totals), 'assets': audits,
        'sources': {name: {'file': path.name, 'sha256': sha256(path.read_bytes()).hexdigest()}
                    for name, path in raw_paths.items()},
    }
    payloads[assets / 'manifest-ctrl-v5.json'] = json_bytes(manifest)
    payloads[review / 'ctrl-v5-metrics.json'] = json_bytes(metrics)
    payloads[review / 'ctrl-v5-sheet.png'] = png_bytes(make_sheet(frames))
    existing = [str(path) for path in payloads if path.exists()]
    if existing:
        raise FileExistsError('\n'.join(existing))
    for path, data in payloads.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as handle:
            handle.write(data)
    print(json.dumps({'files': len(payloads), **totals}))


if __name__ == '__main__':
    main()
