"""Crop and normalize the imagegen atlases, then assemble a static map review."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from math import atan2, ceil, degrees, hypot
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont


REVIEW = Path(__file__).resolve().parent
ROOT = REVIEW.parents[1]
ASSETS = ROOT / 'docs/detailed-design/assets/pixel-v2'
SOURCES = {key: REVIEW / 'sources' / f'map-v5-generated-{key}.png'
           for key in ('cells', 'markers', 'paths')}
BOARD = ('map-v4-board.png', 'map-v4-border.png')
FRAME = (12, 12)
DARK = '#0E101A'
CELLS = ('normal', 'start', 'center', 'corner', 'gate-finish', 'wall')
OVERLAYS = ('trap', 'treasure', 'bonus')
ANGLES = ('e', 'ne', 'n', 'nw', 'w', 'sw', 's', 'se')
AXES = dict(h=0, v=2, ne=1, se=7)
ROUTES = {'a': ('#82BB9D', '#ABE2B9'), 'b': ('#E85C34', '#E85C34'),
          'c': ('#CFA24C', '#FDC749')}
PULSE = {'a': ('#82BB9D', '#ABE2B9'), 'b': ('#962828', '#E85C34'),
         'c': ('#CFA24C', '#FDC749')}
CARDINAL = ((0, -1), (-1, 0), (1, 0), (0, 1))
DIAGONAL = ((-1, -1), (1, -1), (-1, 1), (1, 1))
NEAREST = Image.Resampling.NEAREST
BOX = Image.Resampling.BOX
TRANSPOSE = Image.Transpose


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def png_bytes(image):
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8-sig')


def open_png(path):
    with Image.open(path) as image:
        return image.convert('RGBA')


def crops(image, columns, rows):
    w, h = image.size
    return [image.crop((x*w//columns, y*h//rows, (x+1)*w//columns, (y+1)*h//rows))
            for y in range(rows) for x in range(columns)]


def threshold(image, minimum=128):
    return image.point([0]*minimum + [255]*(256-minimum))


def rgb_mask(image, is_face):
    pixels = np.asarray(image)
    visible = (pixels[:, :, 3] >= 128) & is_face(pixels[:, :, :3])
    return Image.fromarray(visible.astype(np.uint8) * 255)


def face_mask(image):
    return rgb_mask(image, lambda pixels: pixels.max(axis=2) > 46)


def normalized(mask, size, minimum=128):
    bounds = mask.getbbox()
    if bounds is None:
        raise ValueError('Imagegen crop has no visible source pixels')
    return threshold(mask.crop(bounds).resize(size, BOX), minimum)


def centered(mask, size):
    canvas = Image.new('L', size)
    canvas.paste(mask, ((size[0]-mask.width)//2, (size[1]-mask.height)//2))
    return canvas


def symmetry(mask, *transforms):
    for transform in transforms:
        mask = ImageChops.darker(mask, mask.transpose(transform))
    return mask


def outlined(mask, fill, accent=None, accent_mask=None, extent=None):
    ink = extent if extent is not None else mask.filter(ImageFilter.MaxFilter(3))
    image = Image.new('RGBA', mask.size)
    image.paste(DARK, mask=ink)
    image.paste(fill, mask=mask)
    if accent_mask is not None:
        image.paste(accent, mask=ImageChops.darker(mask, accent_mask))
    return image


def direction_masks(source, size, balance_length=False):
    supersample = 16
    scale_size = tuple(n * supersample for n in size)
    canvas_size = (FRAME[0]*supersample, FRAME[1]*supersample)
    source = normalized(source, scale_size)
    source = symmetry(source, TRANSPOSE.FLIP_TOP_BOTTOM)
    if balance_length:
        source = symmetry(source, TRANSPOSE.FLIP_LEFT_RIGHT)
    source = centered(source, canvas_size)
    diagonal = source.rotate(45, NEAREST)
    diagonal = symmetry(diagonal, TRANSPOSE.TRANSVERSE)
    alternate_axes = [threshold(mask.resize(FRAME, BOX), 112) for mask in (source, diagonal)]
    for quarter in range(4):
        yield from alternate_axes
        alternate_axes = [mask.transpose(TRANSPOSE.ROTATE_90) for mask in alternate_axes]


def build_cells(atlas):
    images = {}
    slots = crops(atlas, 3, 3)
    symbols = (None, '#ABE2B9', '#FDC749', '#ABE2B9', '#FDC749', '#787F96')
    for kind, slot, color in zip(CELLS, slots, symbols):
        face = centered(normalized(face_mask(slot), (10, 10)), FRAME)
        if color is None:
            images[f'cell-{kind}'] = outlined(face, '#215950')
            continue
        light = rgb_mask(slot, lambda rgb: rgb.max(axis=2) > 108)
        size = (8, 6) if kind == 'wall' else (6, 6)
        minimum = {'wall': 225, 'start': 70}.get(kind, 128)
        emblem = centered(normalized(light, size, minimum), FRAME)
        fill = '#22304A' if kind == 'wall' else '#215950'
        images[f'cell-{kind}'] = outlined(face, fill, color, emblem)

    for kind, slot, color in zip(OVERLAYS, slots[6:], ('#E85C34', '#FDC749', '#F6EEDC')):
        if kind == 'treasure':
            bounds = threshold(slot.getchannel('A')).getbbox()
            piece = slot.crop(bounds)
            ink = centered(threshold(piece.getchannel('A').resize((8, 6), BOX)), FRAME)
            face = ink.filter(ImageFilter.MinFilter(3))
            lid = rgb_mask(piece, lambda rgb: (rgb[:, :, 0] > 115) & (rgb[:, :, 0] < 222))
            lid = centered(threshold(lid.resize((8, 6), BOX), 90), FRAME)
            images[f'overlay-{kind}'] = outlined(face, color, '#CFA24C', lid, extent=ink)
        else:
            mask = normalized(face_mask(slot), (6, 6), 76 if kind == 'bonus' else 106)
            mask = symmetry(mask, TRANSPOSE.FLIP_TOP_BOTTOM, TRANSPOSE.FLIP_LEFT_RIGHT,
                            TRANSPOSE.TRANSPOSE)
            images[f'overlay-{kind}'] = outlined(centered(mask, FRAME), color)
    return images


def destination_frame(corner, size, color):
    mask = Image.new('L', (size, size))
    mask.paste(corner, (1, 1))
    mask = ImageChops.lighter(mask, mask.transpose(TRANSPOSE.FLIP_LEFT_RIGHT))
    mask = ImageChops.lighter(mask, mask.transpose(TRANSPOSE.FLIP_TOP_BOTTOM))
    return outlined(centered(mask, FRAME), color)


def build_sprites(atlases):
    images = build_cells(atlases['cells'])
    arrow, target, ring = [face_mask(slot) for slot in crops(atlases['markers'], 3, 1)]
    arrows = list(direction_masks(arrow, (10, 8)))
    x0, y0, x1, y1 = target.getbbox()
    bracket = target.crop((x0, y0, (x0+x1)//2, (y0+y1)//2))
    bracket = symmetry(normalized(bracket, (2, 2), 108), TRANSPOSE.TRANSPOSE)
    ring = symmetry(normalized(ring, (10, 10), 104), TRANSPOSE.FLIP_TOP_BOTTOM,
                    TRANSPOSE.FLIP_LEFT_RIGHT, TRANSPOSE.TRANSPOSE)
    ring = centered(ring, FRAME)

    bar, dashed = [face_mask(slot) for slot in crops(atlases['paths'], 2, 1)]
    # The renderer repeats one equal dash at each sample along the projected path.
    dash = dashed.crop((0, 0, dashed.width//2, dashed.height))
    bars = list(direction_masks(bar, (6, 2), balance_length=True))
    dashes = list(direction_masks(dash, (4, 2), balance_length=True))
    for axis, index in AXES.items():
        images[f'path-{axis}'] = outlined(bars[index], '#447058')

    for route, (color, highlight) in ROUTES.items():
        for name, mask in zip(ANGLES, arrows):
            images[f'arrow-{route}-{name}'] = outlined(mask, color)
        for axis, index in AXES.items():
            images[f'preview-{route}-{axis}'] = outlined(dashes[index], color)
        images[f'route-{route}'] = outlined(ring, highlight)
        low, high = PULSE[route]
        images[f'destination-{route}'] = [destination_frame(bracket, size, tone)
                                          for size, tone in ((10, low), (12, low), (12, high), (10, high))]
    return {name: frames if isinstance(frames, list) else [frames] for name, frames in images.items()}


def matching_neighbors(image, x, y, offsets):
    return [image.getpixel((x+dx, y+dy)) for dx, dy in offsets
            if 0 <= x+dx < image.width and 0 <= y+dy < image.height]


def remove_singletons(image):
    removed = 0
    for y in range(image.height):
        for x in range(image.width):
            color = image.getpixel((x, y))
            neighbors = matching_neighbors(image, x, y, CARDINAL)
            if color[3] and color not in neighbors:
                counts = Counter(other for other in neighbors if other[3])
                replacement = counts.most_common(1)[0][0] if counts else (0, 0, 0, 0)
                image.putpixel((x, y), replacement)
                removed += 1
    return removed


def frame_metrics(frame, palette):
    pixels = frame.get_flattened_data()
    colors = {value for value in pixels if value[3] == 255}
    isolated = [0, 0]
    for y in range(frame.height):
        for x in range(frame.width):
            color = frame.getpixel((x, y))
            if color[3] == 0 or color in matching_neighbors(frame, x, y, CARDINAL):
                continue
            isolated[0] += 1
            if color not in matching_neighbors(frame, x, y, DIAGONAL):
                isolated[1] += 1
    return dict(opaque_colors=len(colors),
                colors=sorted('#' + bytes(value[:3]).hex().upper() for value in colors),
                isolated_pixels_4=isolated[0], isolated_pixels_8=isolated[1],
                semi_transparent_pixels=sum(0 < value[3] < 255 for value in pixels),
                outside_palette_pixels=sum(value[3] > 0 and value[:3] not in palette
                                           for value in pixels),
                opaque_bbox=frame.getchannel('A').getbbox())


def join_frames(frames, size):
    result = Image.new('RGBA', tuple(size))
    for index, frame in enumerate(frames):
        result.paste(frame, (index*frame.width, 0))
    return result


def direction_differences(sprites):
    differences = {}
    for key in ROUTES:
        arrows = [sprites[f'arrow-{key}-{axis}'][0] for axis in ANGLES]
        errors = sum(a.transpose(TRANSPOSE.ROTATE_90).tobytes() != arrows[(index+2) % 8].tobytes()
                     for index, a in enumerate(arrows))
        errors += arrows[0].transpose(TRANSPOSE.FLIP_TOP_BOTTOM).tobytes() != arrows[0].tobytes()
        errors += arrows[1].transpose(TRANSPOSE.TRANSVERSE).tobytes() != arrows[1].tobytes()
        differences[key] = errors
    return differences


def board_preview(frames, backdrop, border):
    # Read the pure layout and TOML loader without starting the game.
    sys.path.insert(0, str(ROOT / 'run-test'))
    from layout import PLAY, board_geometry
    from maps import load_map

    board = load_map('1-3')
    points, (ox, oy, _, _, step, _) = board_geometry(board)
    area = PLAY['board']
    result = backdrop.resize((area.w, area.h), NEAREST)
    obstacles = set(board['obstacles'])

    def place(name, point, frame=0):
        x, y = point
        result.alpha_composite(frames[name][frame].resize((36, 36), NEAREST),
                               (round(x-18)-area.x, area.y+area.h-round(y-18)-36))

    def segment(prefix, origin, dest):
        x, y = points[origin]
        dx, dy = points[dest][0]-x, points[dest][1]-y
        axis = 'h' if not dy else 'v' if not dx else 'ne' if dx*dy > 0 else 'se'
        count = max(1, ceil(hypot(dx, dy)/30))
        for index in range(1, count):
            place(f'{prefix}-{axis}', (x+dx*index/count, y+dy*index/count))

    edges = set()
    for path in board['drawPaths'].values():
        for origin, dest in zip(path, path[1:]):
            edge = frozenset((origin, dest))
            if edge not in edges and not edge & obstacles:
                segment('path', origin, dest)
                edges.add(edge)

    tile_kinds = {'0': 'start', 'C': 'center', 'G': 'gate-finish', 'END': 'gate-finish',
                  '5': 'corner', '10': 'corner', '15': 'corner'}
    for node in board['nodes']:
        if node.get('aliasOf'):
            continue
        name = node['id']
        place(f"cell-{'wall' if name in obstacles else tile_kinds.get(name, 'normal')}", points[name])
    for x, y in board['walls']:
        place('cell-wall', (ox+x*step, oy-y*step))

    result.alpha_composite(border.resize(result.size, NEAREST))
    for tile in board['specials']:
        kind = {'fortune': 'treasure', 'tax': 'trap', 'thorns': 'trap'}.get(tile['type'], 'bonus')
        place(f'overlay-{kind}', points[tile['pos']])

    paths = {'a': ('15', 'a4', 'a3', 'C'), 'b': ('15', '16', '17', '18'), 'c': ('15', '14', '13')}
    for origin, dest in zip(paths['a'], paths['a'][1:]):
        segment('preview-a', origin, dest)
    for key, path in paths.items():
        x, y = points[path[0]]
        fx, fy = points[path[1]]
        direction = ANGLES[int((degrees(atan2(fy-y, fx-x)) % 360 + 22.5)//45) % len(ANGLES)]
        place(f'arrow-{key}-{direction}', (fx, fy))
        place(f'destination-{key}', points[path[-1]], 2)
        if key == 'a':
            place(f'route-{key}', points[path[-1]])
    return result


def review_sheet(before, after, backdrop, border):
    paper = '#181E2E'
    ink = '#F6EEDC'
    muted = '#AAB2C4'
    surface = '#30415A'
    sheet = Image.new('RGBA', (1560, 1910), paper)
    draw = ImageDraw.Draw(sheet)
    font_dir = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    regular = font_dir / 'malgun.ttf'
    bold = font_dir / 'malgunbd.ttf'
    title = ImageFont.truetype(str(bold), 32)
    heading = ImageFont.truetype(str(bold), 21)
    body = ImageFont.truetype(str(regular), 16)
    small = ImageFont.truetype(str(regular), 13)

    def label(text, xy, font=body, color=ink):
        draw.text(xy, text, fill=color, font=font, anchor='lt')

    def sample(name, x, y, index=0, scale=4):
        size = 12*scale
        for offset, version in ((0, before), (size+8, after)):
            left = x+offset
            draw.rectangle((left, y, left+size-1, y+size-1), fill=surface)
            sheet.alpha_composite(version[name][index].resize((size, size), NEAREST), (left, y))

    def row(names, x, y, pitch=160, scale=4):
        for col, name in enumerate(names):
            left = x+col*pitch
            sample(name, left, y, scale=scale)
            label(name, (left, y+12*scale+8), small, muted)

    label('윷토체스 맵 부품 v5', (24, 22), title)
    label('1-3 성문 · 화면 3배 정적 배치 · 선택지 A 강조 · 도착 프레임 3', (24, 66), body, muted)
    for x, tag, sprites in ((24, 'v4 부품', before), (792, 'v5 부품', after)):
        label(tag, (x, 100), heading)
        sheet.alpha_composite(board_preview(sprites, backdrop, border), (x, 135))
    draw.line((24, 759, 1535, 759), fill=surface)
    label('부품 비교', (24, 779), heading)
    label('각 쌍의 왼쪽이 v4, 오른쪽이 v5 · 원본 프레임 12 × 12 · 4배 확대', (158, 783), body, muted)
    label('칸과 오버레이', (24, 824), heading)
    row([f'cell-{name}' for name in CELLS] + [f'overlay-{name}' for name in OVERLAYS], 24, 861, 167)
    label('기본 길', (24, 953), heading)
    row([f'path-{name}' for name in AXES], 24, 986)
    label('화살표 8방향', (24, 1078), heading)
    for index, key in enumerate(ROUTES):
        row([f'arrow-{key}-{name}' for name in ANGLES], 24, 1114+index*80)

    label('미리보기와 선택 고리', (24, 1370), heading)
    for index, key in enumerate(ROUTES):
        row([f'preview-{key}-{name}' for name in AXES] + [f'route-{key}'], 24, 1406+index*80)

    label('도착 표시 · 왼쪽에서 오른쪽으로 프레임 1–4', (24, 1662), heading)
    for index, key in enumerate(ROUTES):
        x = 24 + index*510
        label(f'선택지 {key.upper()}  /  v4 위 · v5 아래', (x, 1703), body)
        for frame in range(4):
            for version_index, version in enumerate((before, after)):
                left, y = x+frame*93, 1736+version_index*70
                draw.rectangle((left, y, left+47, y+47), fill=surface)
                sheet.alpha_composite(version[f'destination-{key}'][frame].resize((48, 48), NEAREST), (left, y))
            label(f'{frame+1}', (left+19, 1862), small, muted)
    return sheet


def main():
    original = read_json(ASSETS / 'manifest-v4-world.json')
    palette = {ImageColor.getrgb(color) for color in read_json(ASSETS / original['palette'])['colors']}
    references = [entry for entry in original['resources'] if entry['group'] == 'map']
    entries = {Path(entry['file']).stem.removeprefix('map-v4-'): entry
               for entry in references if Path(entry['file']).name not in BOARD}
    atlases = {key: open_png(path) for key, path in SOURCES.items()}
    after = build_sprites(atlases)
    if after.keys() != entries.keys():
        raise ValueError('Map v5 resource list differs from the v4 manifest')

    before = {}
    reused = [entry for entry in references if Path(entry['file']).name in BOARD]
    for entry in reused:
        if sha256((ROOT / entry['file']).read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError(f'v4 board or border differs from its recorded hash: {entry["file"]}')
    manifest = dict(schema=1, palette=original['palette'], alpha=[0, 255], display_scale=3,
                    filter='nearest', pivot_origin='top-left', reused=reused,
                    source_atlases=[dict(file=path.relative_to(ROOT).as_posix(),
                                         generator='built-in image_gen', size=atlases[key].size,
                                         sha256=sha256(path.read_bytes()).hexdigest())
                                    for key, path in SOURCES.items()], resources=[])
    metrics = dict(neighbor_definition='Same RGBA neighbor in the same frame; transparent pixels excluded.',
                   axis_order=list(ANGLES), files={})
    fields = ('source_frame_size', 'strip_size', 'frames', 'layout', 'display_scale', 'screen_frame_size')
    totals = ('isolated_pixels_4', 'isolated_pixels_8', 'semi_transparent_pixels', 'outside_palette_pixels')
    summary = {'v4': Counter(), 'v5': Counter()}
    max_colors = 0
    outputs = {}

    for name, entry in entries.items():
        frames = after[name]
        if len(frames) != entry['frames'] or any(list(frame.size) != entry['source_frame_size'] for frame in frames):
            raise ValueError(f'Frame layout changed: {name}')
        old = open_png(ROOT / entry['file'])
        if list(old.size) != entry['strip_size']:
            raise ValueError(f'Original strip size differs from its manifest: {name}')
        before[name] = crops(old, len(frames), 1)
        filename = f'map-v5-{name}.png'
        resource = {field: entry[field] for field in fields}
        manifest['resources'].append(dict(file=filename, pivot=[6, 6], **resource))
        adjustments = [remove_singletons(frame) for frame in frames]
        info = dict(v4=[frame_metrics(frame, palette) for frame in before[name]],
                    v5=[frame_metrics(frame, palette) for frame in frames],
                    normalized_singletons=adjustments)
        for version, count in summary.items():
            for key in totals:
                count[key] += sum(frame[key] for frame in info[version])
        info['v5_opaque_colors_in_file'] = len({color for frame in info['v5'] for color in frame['colors']})
        max_colors = max(max_colors, *(frame['opaque_colors'] for frame in info['v5']))
        metrics['files'][filename] = info
        outputs[ASSETS / filename] = png_bytes(join_frames(frames, entry['strip_size']))

    metrics['arrow_rotation_or_reflection_mismatches'] = direction_differences(after)
    if any(summary['v5'].values()) or max_colors > 3 or any(metrics['arrow_rotation_or_reflection_mismatches'].values()):
        raise ValueError(f'Unexpected map v5 pixel metrics: {summary["v5"]}, max colors {max_colors}')
    metrics['summary'] = dict(sprite_files=len(entries), frames=sum(len(frames) for frames in after.values()),
                              max_v5_opaque_colors_per_frame=max_colors, **summary)
    outputs[ASSETS / 'manifest-map-v5.json'] = json_bytes(manifest)
    outputs[REVIEW / 'map-v5-metrics.json'] = json_bytes(metrics)
    outputs[REVIEW / 'map-v5-sheet.png'] = png_bytes(review_sheet(before, after, *(open_png(ASSETS / name) for name in BOARD)))
    collisions = [path for path in outputs if path.exists()]
    if collisions:
        raise FileExistsError(f'Existing files are preserved: {collisions}')
    for path, content in outputs.items():
        with path.open('xb') as file:
            file.write(content)
    print(json.dumps(metrics['summary'], ensure_ascii=False))


if __name__ == '__main__':
    main()
