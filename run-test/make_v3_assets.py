"""규칙 v3 원화 변환·PNG 수치 검사·정적 검수 시트 제작. 게임은 실행하지 않는다."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
from process_flame_sheet import read_png, write_png
from pixelize import pixelize, nearest

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'docs/detailed-design/assets/pixel-v2'
REVIEW = ROOT / 'docs/art-review'
SOURCES = REVIEW / 'v3-source'
MANIFEST = ASSETS / 'manifest-v3.json'
CLEAR = (0, 0, 0, 0)


def color(value):
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


PAL = [color(c) for c in json.loads((ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))['colors']]
DARK = PAL[0]


def blank(w, h, fill=CLEAR):
    return [[fill] * w for _ in range(h)]


def save(path, pixels):
    write_png(path, len(pixels[0]), len(pixels), pixels)


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resize(image, w, h):
    sw, sh = len(image[0]), len(image)
    return [[image[min(sh - 1, y * sh // h)][min(sw - 1, x * sw // w)]
             for x in range(w)] for y in range(h)]


def paste(target, image, x0, y0):
    for y, row in enumerate(image):
        for x, p in enumerate(row):
            if p[3] and 0 <= y + y0 < len(target) and 0 <= x + x0 < len(target[0]):
                target[y + y0][x + x0] = p


def bbox(image):
    # Alpha fringe noise is excluded before deriving crop and baseline.
    h, w = len(image), len(image[0])
    rows = [y for y, row in enumerate(image) if sum(p[3] >= 224 for p in row) >= max(2, w // 120)]
    if not rows:
        return None
    cols = [x for x in range(w) if sum(image[y][x][3] >= 224 for y in rows) >= max(2, h // 160)]
    if not cols:
        return None
    return min(cols), min(rows), max(cols) + 1, max(rows) + 1


def crop(image, bounds):
    x0, y0, x1, y1 = bounds
    return [row[x0:x1] for row in image[y0:y1]]


def source_mask(name, frames):
    result = []
    for image in frames:
        h, w = len(image), len(image[0])
        cleaned = []
        for y, row in enumerate(image):
            output = []
            for x, p in enumerate(row):
                keep = p[3] >= 224
                r, g, b = p[:3]
                if name in ('fx-heal', 'fx-mult-up'):
                    # Generated decorative cards are not part of these effect sprites.
                    keep &= (.13 * w < x < .87 * w and .29 * h < y < .70 * h)
                    keep &= ((g > 110 and g > r * 1.12 and r > 65) or
                             (r > 220 and g > 210 and b > 180))
                elif name == 'fx-jackpot':
                    # Remove generated white contact-sheet cells and gray divider rules.
                    keep &= .35 * h < y < .67 * h
                    keep &= (g > r * 1.15 or (r > g * 1.1 and r - b > 40 and g > 60))
                output.append((*p[:3], 255) if keep else CLEAR)
            cleaned.append(output)
        result.append(cleaned)
    return result


def outline(image):
    h, w = len(image), len(image[0])
    mask = {(x, y) for y, row in enumerate(image) for x, p in enumerate(row) if p[3]}
    boundary = {(x, y) for x, y in mask if any((x + dx, y + dy) not in mask
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)))}
    result = [row[:] for row in image]
    for x, y in boundary:
        result[y][x] = DARK
    # Avoid a second black band left by a thick generated outline.
    for x, y in mask - boundary:
        if result[y][x] == DARK and any((x + dx, y + dy) in boundary
                                     for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))):
            candidates = [(abs(dx) + abs(dy), image[y + dy][x + dx])
                          for dy in range(-2, 3) for dx in range(-2, 3)
                          if 0 <= x + dx < w and 0 <= y + dy < h
                          and image[y + dy][x + dx][3] and image[y + dy][x + dx] != DARK]
            if candidates:
                result[y][x] = min(candidates, key=lambda item: item[0])[1]
    return result


def prepare(job, image):
    name, w, h, n = job['name'], job['w'], job['h'], job['n']
    sw = len(image[0])
    cells = [[row[i * sw // n:(i + 1) * sw // n] for row in image] for i in range(n)]
    cells = source_mask(name, cells)
    boxes = [bbox(cell) for cell in cells]
    if name.startswith('fx-'):
        boxes[-1] = None
    valid = [b for b in boxes if b]
    if not valid:
        raise ValueError('원화 실루엣 없음: ' + name)
    opaque_ui = name == 'battle-panel' or name.startswith('bar-')
    padding = 0 if opaque_ui or name.startswith('btn-') else (3 if n > 1 else 1)
    maxw = max(b[2] - b[0] for b in valid)
    maxh = max(b[3] - b[1] for b in valid)
    scale = min((w - padding * 2) / maxw, (h - padding * 2) / maxh)
    output = blank(w * n * 4, h * 4)
    native_boxes = []
    for i, (cell, box) in enumerate(zip(cells, boxes)):
        if box is None:
            native_boxes.append(None)
            continue
        bw, bh = box[2] - box[0], box[3] - box[1]
        if opaque_ui or name.startswith('btn-'):
            dw, dh = w * 4, h * 4
        else:
            dw, dh = max(4, round(bw * scale * 4)), max(4, round(bh * scale * 4))
        x0 = (w * 4 - dw) // 2
        y0 = h * 4 - padding * 4 - dh if n > 1 else (h * 4 - dh) // 2
        if name.startswith('piece-'):
            # Tokens share one silhouette box; only their generated bevels animate.
            dw, dh = 28 * 4, 20 * 4
            x0, y0 = 2 * 4, 9 * 4
        paste(output, resize(crop(cell, box), dw, dh), i * w * 4 + x0, y0)
        native_boxes.append([x0 / 4, y0 / 4, dw / 4, dh / 4])
    return output, boxes, native_boxes


def normalize_ui(name, image):
    h, w = len(image), len(image[0])
    if name == 'battle-panel':
        # Retain the generated knot detail only in the 8px corner zones.
        result = blank(w, h, PAL[3])
        for y in range(h):
            for x in range(w):
                if (x < 8 or x >= w - 8) and (y < 8 or y >= h - 8):
                    result[y][x] = min((PAL[3], PAL[6]), key=lambda c: sum((c[k] - image[y][x][k]) ** 2 for k in range(3)))
                elif x < 2 or y < 2 or x >= w - 2 or y >= h - 2:
                    result[y][x] = PAL[6]
        return result
    if name.startswith('btn-'):
        ramp = (PAL[2], PAL[15]) if name.endswith('disabled') else (
            ((PAL[13], PAL[12]) if name.endswith('hot') else (PAL[14], PAL[13]))
            if 'attack' in name else ((PAL[5], PAL[8]) if name.endswith('hot') else (PAL[2], PAL[6])))
        result = blank(w, h)
        for y in range(h):
            inset = (3, 1, 0)[min(y, h - 1 - y, 2)]
            for x in range(inset, w - inset):
                result[y][x] = min(ramp, key=lambda c: sum((c[k] - image[y][x][k]) ** 2 for k in range(3)))
                if 4 <= x < w - 4 and 4 <= y < h - 4:
                    result[y][x] = ramp[1] if not name.endswith('disabled') else ramp[0]
        return result
    if name.startswith('bar-'):
        result = blank(w, h, CLEAR if name.endswith('fill') else PAL[5])
        for y in range(2, h - 2):
            for x in range(2, w - 2):
                result[y][x] = (PAL[7] if y == 2 else PAL[6]) if name.endswith('fill') else PAL[1]
        return result
    if name == 'battle-stage':
        mapped = [[min((PAL[3], PAL[4], PAL[5]), key=lambda c: sum((c[k] - p[k]) ** 2 for k in range(3)))
                   if p[3] else CLEAR for p in row] for row in image]
        # Fill enclosed transparent holes and keep the inner floor visibly distinct from #014346 panel.
        outside = set()
        stack = [(x, y) for x in range(w) for y in (0, h - 1) if mapped[y][x][3] == 0]
        stack += [(x, y) for y in range(h) for x in (0, w - 1) if mapped[y][x][3] == 0]
        while stack:
            cx, cy = stack.pop()
            if (cx, cy) in outside:
                continue
            outside.add((cx, cy))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in outside and mapped[ny][nx][3] == 0:
                    stack.append((nx, ny))
        for y in range(h):
            for x in range(w):
                if mapped[y][x][3] == 0 and (x, y) not in outside:
                    mapped[y][x] = PAL[4]
                elif mapped[y][x] == PAL[3] and 0 < y < h - 1 and 0 < x < w - 1 and all(
                        mapped[y + dy][x + dx][3] for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                    mapped[y][x] = PAL[4]
        return mapped
    return image


def keep_largest_component(image):
    h, w = len(image), len(image[0])
    seen, best = set(), set()
    for y in range(h):
        for x in range(w):
            if image[y][x][3] == 0 or (x, y) in seen:
                continue
            comp, stack = set(), [(x, y)]
            while stack:
                cx, cy = stack.pop()
                if (cx, cy) in comp:
                    continue
                comp.add((cx, cy))
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nx, ny = cx + dx, cy + dy
                        if 0 <= nx < w and 0 <= ny < h and image[ny][nx][3] and (nx, ny) not in comp:
                            stack.append((nx, ny))
            seen |= comp
            if len(comp) > len(best):
                best = comp
    return [[image[y][x] if (x, y) in best else CLEAR for x in range(w)] for y in range(h)]


def tidy_frames(job, image):
    name, w, h, n = job['name'], job['w'], job['h'], job['n']
    frames = [[row[i * w:(i + 1) * w] for row in image] for i in range(n)]
    for i, frame in enumerate(frames):
        if name == 'intent-attack':
            frame = keep_largest_component(frame)
        if name == 'icon-buff':
            remap = {PAL[3]: PAL[6], PAL[4]: PAL[7], PAL[5]: PAL[7]}
            frame = [[remap.get(p, p) for p in row] for row in frame]
        if name == 'icon-shield':
            remap = {PAL[3]: PAL[5], PAL[4]: PAL[6], PAL[5]: PAL[7]}
            frame = [[remap.get(p, p) for p in row] for row in frame]
        if name.startswith(('enemy-', 'piece-', 'intent-', 'icon-', 'shop-')):
            frame = outline(frame)
        if name.startswith('fx-'):
            # A single flat ramp per material; no fine gold fringe or neon remnants.
            remap = {PAL[12]: PAL[13], PAL[11]: PAL[10]} if name in ('fx-slash', 'fx-jackpot') else {}
            frame = [[remap.get(p, p) for p in row] for row in frame]
            if i == n - 1:
                frame = blank(w, h)
        frames[i] = frame
    order = list(range(n))
    if name.startswith(('enemy-', 'piece-')):
        differences = [sum(a != b for ra, rb in zip(frames[i], frames[(i + 1) % n]) for a, b in zip(ra, rb)) for i in range(n)]
        start = (min(range(n), key=lambda i: differences[i]) + 1) % n
        order = [(start + i) % n for i in range(n)]
        frames = [frames[i] for i in order]
    return frames, order


def frame_metrics(frame):
    h, w = len(frame), len(frame[0])
    occupied = [(x, y) for y, row in enumerate(frame) for x, p in enumerate(row) if p[3]]
    return {
        'bbox': [min(x for x, y in occupied), min(y for x, y in occupied), max(x for x, y in occupied) + 1, max(y for x, y in occupied) + 1] if occupied else None,
        'bottom_y': max((y for x, y in occupied), default=None),
        'edge_opaque_pixels': sum(p[3] != 0 for p in frame[0] + frame[-1]) + sum(row[0][3] != 0 or row[-1][3] != 0 for row in frame[1:-1]),
        'opaque_pixels': len(occupied),
        'off_palette_count': sum(p[3] != 0 and p not in PAL for row in frame for p in row),
        'semi_transparent_count': sum(p[3] not in (0, 255) for row in frame for p in row),
        'outline_boundary_errors': sum(p != DARK for x, y in occupied for p in [frame[y][x]] if any(
            not (0 <= x + dx < w and 0 <= y + dy < h) or frame[y + dy][x + dx][3] == 0
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))))}


# Fixed tiny bitmap font is for review labels only, never resource PNGs.
FONT = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-./:+ ', [
    '010101111101101','110101110101110','011100100100011','110101101101110','111100110100111','111100110100100',
    '011100101101011','101101111101101','111010010010111','001001001101010','101101110101101','100100100100111',
    '101111111101101','101111111111101','010101101101010','110101110100100','010101101111011','110101110101101',
    '011100010001110','111010010010010','101101101101111','101101101101010','101101111111101','101101010101101',
    '101101010010010','111001010100111','111101101101111','010110010010111','111001111100111','111001111001111',
    '101101111001001','111100111001111','111100111101111','111001001001001','111101111101111','111101111001111',
    '000000111000000','000000000000010','001001010100100','000010000010000','000010111010000','000000000000000']))


def label(image, text, x0, y0, scale=2, ink=PAL[8]):
    for i, ch in enumerate(text.upper()):
        glyph = FONT.get(ch, FONT[' '])
        for y in range(5):
            for x in range(3):
                if glyph[y * 3 + x] == '1':
                    for yy in range(scale):
                        for xx in range(scale):
                            image[y0 + y * scale + yy][x0 + i * 4 * scale + x * scale + xx] = ink


def nine(image, width, height, corner):
    image = resize(image, len(image[0]) * 3, len(image) * 3)
    c, sw, sh = corner * 3, len(image[0]), len(image)
    def index(p, length, source):
        if p < c:
            return p
        if p >= length - c:
            return source - (length - p)
        return c + (p - c) * (source - 2 * c) // (length - 2 * c)
    return [[image[index(y, height, sh)][index(x, width, sw)] for x in range(width)] for y in range(height)]


def make_review(entries):
    images = {name: read_png(ASSETS / name)[2] for name in entries}
    scene = nine(images['battle-panel.png'], 744, 688, 8)
    label(scene, 'BATTLE / HAND COMBAT', 30, 30, 3)
    paste(scene, resize(images['battle-stage.png'], 360, 168), 192, 168)
    paste(scene, resize([row[:32] for row in images['piece-a-big.png']], 96, 96), 210, 231)
    paste(scene, resize([row[:48] for row in images['enemy-scout-big.png']], 144, 144), 402, 189)
    paste(scene, resize(images['intent-attack.png'], 48, 48), 450, 111)
    label(scene, 'ATTACK 8', 510, 129, 2, PAL[9])
    for x, name, hp, amount in ((171, 'PLAYER', '18/24', 100), (414, 'SCOUT', '12/20', 86)):
        label(scene, name, x, 351, 2)
        paste(scene, resize(images['bar-hp.png'], 144, 18), x, 375)
        fill = resize(images['bar-hp-fill.png'], 144, 18)
        paste(scene, [row[:amount] for row in fill], x, 375)
        label(scene, hp, x, 405, 2, PAL[9])
    for x, icon, title in ((171, 'icon-sword.png', 'ATK 6'), (414, 'icon-buff.png', 'BUFF 2')):
        paste(scene, resize(images[icon], 36, 36), x, 447)
        label(scene, title, x + 45, 459, 2)
    label(scene, 'CHOOSE 1-4 HAND CARDS BELOW', 81, 519, 2)
    for x, kind in ((156, 'attack'), (396, 'defend')):
        paste(scene, nine(images['btn-' + kind + '.png'], 192, 48, 4), x, 558)
        label(scene, kind, x + 42, 576, 2, PAL[9])
    label(scene, 'STATIC ART ASSEMBLY / 744X688', 90, 639, 2)
    save(REVIEW / 'v3-battle-example.png', scene)
    sheet = blank(1728, 2750, PAL[0])
    label(sheet, 'YUTOCHESS V3 / NATIVE PIXELS X3 NEAREST', 24, 21, 3)
    label(sheet, '32 ASSETS / NO GAME EXECUTION / LABELS REVIEW ONLY', 24, 48, 2)
    paste(sheet, scene, 24, 99)
    label(sheet, '744X688 STATIC BATTLE COMPOSITION', 24, 81, 2)
    label(sheet, 'PANEL / STAGE / ALL BUTTON STATES', 816, 81, 2)
    for j, name in enumerate(('battle-panel.png', 'battle-stage.png')):
        label(sheet, name, 816, 108 + j * 228, 2)
        im = images[name]
        paste(sheet, resize(im, len(im[0]) * 3, len(im) * 3), 816, 129 + j * 228)
    for i, kind in enumerate(('attack', 'defend')):
        for j, suffix in enumerate(('', '-hot', '-disabled')):
            name = 'btn-' + kind + suffix + '.png'
            label(sheet, name, 816 + j * 288, 564 + i * 102, 2)
            paste(sheet, resize(images[name], 144, 48), 816 + j * 288, 588 + i * 102)
    y = 831
    for row_index, pair in enumerate((('enemy-scout-big', 'enemy-elite-big'), ('enemy-boss-big', 'enemy-gatekeeper-big'), ('piece-a-big', 'piece-b-big'), ('piece-c-big', 'piece-d-big'))):
        for col, name in enumerate(pair):
            entry = entries[name + '.png']
            label(sheet, name + '.png', 24 + col * 840, y, 2)
            label(sheet, f"{entry['frame_size'][0]}X{entry['frame_size'][1]} X4 IDLE / LAST-FIRST", 24 + col * 840, y + 18, 2)
            im = images[name + '.png']
            paste(sheet, resize(im, len(im[0]) * 3, len(im) * 3), 24 + col * 840, y + 42)
            w, h = entry['frame_size']
            seam = [[*r[-w:], *r[:w]] for r in im]
            paste(sheet, resize(seam, w * 6, h * 3), 24 + col * 840 + w * 12 + 18, y + 42)
        y += 210 if row_index < 2 else 156
    label(sheet, 'INTENTS / STATUS / HP / RECRUIT', 24, y, 2)
    y += 30
    tiny = [n for n, e in entries.items() if n.startswith(('intent-', 'icon-', 'bar-', 'shop-'))]
    for i, name in enumerate(tiny):
        x0, y0 = 24 + (i % 5) * 336, y + (i // 5) * 96
        label(sheet, name, x0, y0, 2)
        im = images[name]
        paste(sheet, resize(im, len(im[0]) * 3, len(im) * 3), x0, y0 + 24)
    y += 240
    for pair in (('fx-slash', 'fx-guard'), ('fx-heal', 'fx-buff'), ('fx-mult-up',)):
        for col, name in enumerate(pair):
            label(sheet, name + '.png / 32X32 X6 / ONE SHOT', 24 + col * 840, y, 2)
            paste(sheet, resize(images[name + '.png'], 576, 96), 24 + col * 840, y + 24)
        y += 150
    label(sheet, 'FX-JACKPOT.PNG / 64X32 X8 / ONE SHOT / FINAL CELL EMPTY', 24, y, 2)
    paste(sheet, resize(images['fx-jackpot.png'], 1536, 96), 24, y + 24)
    save(REVIEW / 'v3-battle-sheet.png', sheet[:y + 144])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review-only', action='store_true')
    parser.add_argument('--reprocess', nargs='+', help='저장된 v3-source 원화에서 지정한 리소스만 다시 변환하고 manifest·시트를 갱신한다.')
    args = parser.parse_args()
    if args.review_only:
        make_review(json.loads(MANIFEST.read_text(encoding='utf-8-sig'))['assets'])
        return
    if args.reprocess:
        jobs = {job['name']: job for job in json.loads((SOURCES / 'generation.json').read_text(encoding='utf-8-sig'))}
        manifest = json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
        for name in args.reprocess:
            job = jobs[name]
            w, h, n = job['w'], job['h'], job['n']
            target = ASSETS / (name + '.png')
            source = SOURCES / (name + '.png')
            sw, sh, original = read_png(source)
            prepared, boxes, native_boxes = prepare(job, original)
            save(target, prepared)
            pixelize(target, target, w * n, grid_h=h, palette_file=ASSETS / 'palette.json')
            image = normalize_ui(name, read_png(target)[2])
            frames, order = tidy_frames(job, image)
            image = [sum((frame[y] for frame in frames), []) for y in range(h)]
            save(target, image)
            measures = [frame_metrics(f) for f in frames]
            changes = [sum(a != b for ra, rb in zip(frames[i], frames[(i + 1) % n]) for a, b in zip(ra, rb)) for i in range(n)] if n > 1 else []
            entry = manifest['assets'][target.name]
            entry['conversion'].update(source_crop_boxes=boxes, placed_boxes_native=native_boxes, frame_source_order=order)
            entry['inspection'].update(frame_metrics=measures,
                off_palette_count=sum(m['off_palette_count'] for m in measures),
                semi_transparent_count=sum(m['semi_transparent_count'] for m in measures),
                adjacent_pixel_changes_including_wrap=changes,
                loop_seam_pixel_changes=changes[-1] if changes and name.startswith(('enemy-', 'piece-')) else None,
                final_frame_empty=measures[-1]['opaque_pixels'] == 0 if name.startswith('fx-') else None,
                unique_frames=len({bytes(v for row in f for p in row for v in p) for f in frames}))
            entry['sha256'] = digest(target)
            if entry['inspection']['off_palette_count'] or entry['inspection']['semi_transparent_count']:
                raise ValueError('팔레트/알파 오류: ' + name)
            print('REPROCESSED', name, w * n, h, 'palette=0 alpha=0', flush=True)
        dump(MANIFEST, manifest)
        make_review(manifest['assets'])
        print('UPDATED manifest-v3.json and review sheets', flush=True)
        return
    jobs = json.loads((SOURCES / 'generation.json').read_text(encoding='utf-8-sig'))
    if len(jobs) != 32:
        raise ValueError('6절 리소스는 32개입니다.')
    outputs = [ASSETS / (job['name'] + '.png') for job in jobs] + [MANIFEST, REVIEW / 'v3-battle-sheet.png', REVIEW / 'v3-battle-example.png']
    if any(path.exists() for path in outputs):
        raise FileExistsError('기존 결과는 덮어쓰지 않습니다. 재검수 시트만 필요하면 --review-only를 사용하십시오.')
    existing = {path.name: digest(path) for path in ASSETS.iterdir() if path.is_file()}
    dump(SOURCES / 'existing-assets.json', existing)
    manifest = {'version': 3, 'section': 6, 'style_reference': 'run-test/assets/yut-card-back.png',
                'palette': 'palette.json', 'native_pixel_display_scale': 3, 'filter': 'nearest',
                'text_in_assets': False, 'alpha': [0, 255],
                'animation_routing': {'requested_skill': 'sprite-animation-routing', 'available': False,
                    'fallback': 'imagegen horizontal sheets; native-grid cell, baseline, alpha, wrap-frame inspection',
                    'runtime_playback_performed': False}, 'assets': {}}
    for job in jobs:
        name, w, h, n = job['name'], job['w'], job['h'], job['n']
        target = ASSETS / (name + '.png')
        source = SOURCES / (name + '.png')
        if source.exists():
            raise FileExistsError(source)
        shutil.copyfile(job['source_file'], source)
        sw, sh, original = read_png(source)
        prepared, boxes, native_boxes = prepare(job, original)
        save(target, prepared)
        pixelize(target, target, w * n, grid_h=h, palette_file=ASSETS / 'palette.json')
        image = normalize_ui(name, read_png(target)[2])
        frames, order = tidy_frames(job, image)
        image = [sum((frame[y] for frame in frames), []) for y in range(h)]
        save(target, image)
        measures = [frame_metrics(f) for f in frames]
        changes = [sum(a != b for ra, rb in zip(frames[i], frames[(i + 1) % n]) for a, b in zip(ra, rb)) for i in range(n)] if n > 1 else []
        sliced = 8 if name == 'battle-panel' else 4 if name.startswith('btn-') else 2 if name.startswith('bar-') else None
        entry = {'native_size': [w * n, h], 'frame_size': [w, h], 'frames': n, 'columns': n, 'rows': 1,
                 'fps': 6 if name.startswith(('enemy-', 'piece-')) else 12 if name.startswith('fx-') else 0,
                 'loop': name.startswith(('enemy-', 'piece-')), 'pivot': [w // 2, h - 3] if n > 1 else [w // 2, h // 2],
                 'nine_slice': sliced, 'generation': {'tool': 'image_gen.imagegen', 'prompt': job['prompt'],
                    'source_file': job['source_file'], 'workspace_source': source.relative_to(ROOT).as_posix(),
                    'source_size': [sw, sh], 'source_sha256': digest(source), 'references': job['refs'],
                    'transparent_background': job.get('transparent', False)},
                 'conversion': {'tool': 'run-test/make_v3_assets.py + run-test/pixelize.py', 'source_cells': n,
                    'source_crop_boxes': boxes, 'placed_boxes_native': native_boxes, 'prequantization_scale': 4,
                    'alpha_threshold': 224, 'pixelize_alpha_threshold': 128, 'grid': [w * n, h],
                    'palette_distance_weights': [3, 4, 2], 'quantization': 'palette nearest + per-cell majority vote',
                    'dither': False, 'frame_source_order': order,
                    'cleanup': 'one-pixel silhouette outline; two-tone UI flat interiors; effects discard generated frames/background; final FX cell clear'},
                 'inspection': {'frame_metrics': measures, 'off_palette_count': sum(m['off_palette_count'] for m in measures),
                    'semi_transparent_count': sum(m['semi_transparent_count'] for m in measures),
                    'adjacent_pixel_changes_including_wrap': changes,
                    'loop_seam_pixel_changes': changes[-1] if changes and name.startswith(('enemy-', 'piece-')) else None,
                    'final_frame_empty': measures[-1]['opaque_pixels'] == 0 if name.startswith('fx-') else None,
                    'unique_frames': len({bytes(v for row in f for p in row for v in p) for f in frames})},
                 'sha256': digest(target)}
        if entry['inspection']['off_palette_count'] or entry['inspection']['semi_transparent_count']:
            raise ValueError('팔레트/알파 오류: ' + name)
        manifest['assets'][target.name] = entry
        print(name, w * n, h, 'palette=0 alpha=0', flush=True)
    manifest['existing_resource_changes'] = [name for name, before in existing.items() if digest(ASSETS / name) != before]
    if manifest['existing_resource_changes']:
        raise ValueError('기존 리소스 변경 발견')
    manifest['summary'] = {'asset_count': len(jobs), 'off_palette_count': 0, 'semi_transparent_count': 0,
                           'existing_resource_changes': 0, 'build_tests_game_git_executed': False}
    dump(MANIFEST, manifest)
    make_review(manifest['assets'])
    print('SAVED manifest-v3.json and review sheets', flush=True)


if __name__ == '__main__':
    main()
