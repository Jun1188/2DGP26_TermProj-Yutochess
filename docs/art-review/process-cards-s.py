"""생성 원화의 축소·팔레트 양자화와 정적 검수 시트만 처리한다. 게임은 불러오지 않는다."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'run-test'))
from pixelize import pixelize, nearest
from process_flame_sheet import read_png, write_png

ASSETS = ROOT / 'docs/detailed-design/assets/pixel-v2'
REVIEW = ROOT / 'docs/art-review'
PALETTE = json.loads((ASSETS / 'palette.json').read_text(encoding='utf-8-sig'))
COLORS = [tuple(bytes.fromhex(c[1:])) for c in PALETTE['colors']]
BG = (24, 30, 46, 255)
SAFE = {'name_line_1': [2, 3, 24, 7], 'name_line_2': [2, 12, 24, 7],
        'icon': [10, 20, 8, 10], 'trait': [2, 31, 24, 7]}


def luminance(c):
    values = [v / 255 for v in c]
    values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
    return sum(v * k for v, k in zip(values, (.2126, .7152, .0722)))


def contrast(c, text=(246, 238, 220)):
    a, b = sorted((luminance(c), luminance(text)))
    return (b + .05) / (a + .05)


def inspect(path, expected):
    w, h, rows = read_png(path)
    pixels = [p for row in rows for p in row]
    opaque = [p for p in pixels if p[3]]
    report = {
        'size': [w, h], 'expected_size': expected, 'size_ok': [w, h] == expected,
        'alpha_values': sorted({p[3] for p in pixels}),
        'semi_transparent_pixels': sum(p[3] not in (0, 255) for p in pixels),
        'transparent_pixels': sum(p[3] == 0 for p in pixels),
        'off_palette_pixels': sum(p[:3] not in COLORS for p in pixels),
        'opaque_color_count': len({p[:3] for p in opaque}),
        'bytes': path.stat().st_size,
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    if path.name.startswith('card-face'):
        regions = {}
        for name, (x, y, rw, rh) in SAFE.items():
            area = [rows[py][px] for py in range(y, y + rh) for px in range(x, x + rw)]
            regions[name] = {
                'rect_native_top_left': [x, y, rw, rh],
                'background_colors': ['#' + bytes(c).hex().upper() for c in sorted({p[:3] for p in area})],
                'transparent_pixels': sum(p[3] == 0 for p in area),
                'min_cream_text_contrast': round(min(contrast(p[:3]) for p in area), 2),
            }
        report['safe_areas'] = regions
    return report


def compose_sheet(names, out, rows=1, columns=6):
    # This only composites finished images; it does not draw asset artwork.
    width, height = 744, 168 * rows
    canvas = [[BG] * width for _ in range(height)]
    for i, name in enumerate(names):
        w, h, pixels = read_png(ASSETS / name)
        ox, oy = 24 + (i % columns) * 120 + (96 - w * 3) // 2, 21 + (i // columns) * 168
        for y in range(h * 3):
            for x in range(w * 3):
                pixel = pixels[y // 3][x // 3]
                if pixel[3]:
                    canvas[oy + y][ox + x] = pixel
    write_png(out, width, height, canvas)


def main():
    config = json.loads((REVIEW / 'card-s-generation.json').read_text(encoding='utf-8-sig'))
    reports, manifest = {}, {
        'version': 1, 'tool': 'image_gen.imagegen (built-in)',
        'style_reference': 'run-test/assets/yut-card-back.png',
        'palette': 'palette.json', 'alpha': [0, 255], 'display_scale': 3,
        'filter': 'nearest', 'text_in_assets': False,
        'hand_background': '#181E2E', 'safe_areas_native_top_left': SAFE,
        'text_colors': {'normal': '#F6EEDC', 'joker_all_text': '#F6EEDC',
                        'mint_optional_on_navy_only': '#ABE2B9'},
        'glow_placement': {'draw_order': 'behind card', 'native_offset_from_glow_top_left': [2, 2],
                           'display_offset': [6, 6], 'display_size': [96, 138]},
        'sheet_order': ['base', 'selected', 't2', 't3', 't4', 'joker'],
        'processing': 'Faces: endpoint-aligned nearest shrink. Back/glow: existing pixelize.py area-mode shrink. Fixed-palette quantization and binary alpha only. No procedural artwork.',
        'renderer_modified': False, 'game_executed': False, 'assets': {},
    }
    for item in config['assets']:
        name, source, size = item['file'], Path(item['source']), item['size']
        dest = ASSETS / name
        if not dest.exists() or '--reprocess' in sys.argv:
            if name.startswith('card-face'):
                sw, sh, source_pixels = read_png(source)
                w, h = size
                # Align both image endpoints to preserve model-made thin perimeter lines.
                pixels = [[source_pixels[round(y * (sh - 1) / (h - 1))]
                                        [round(x * (sw - 1) / (w - 1))]
                           for x in range(w)] for y in range(h)]
                pixels = [[(*p[:3], 255 if p[3] >= 128 else 0) for p in row] for row in pixels]
            else:
                pixelize(source, dest, size[0], grid_h=size[1], palette_file=ASSETS / 'palette.json')
                w, h, pixels = read_png(dest)
        else:
            w, h, pixels = read_png(dest)
        allowed = [(33, 89, 80), (68, 112, 88)] if name == 'card-glow-s.png' else COLORS
        if name == 'card-face-s-t2.png':
            allowed = [(24, 30, 46), (207, 162, 76)]
        normalized = [[(*nearest(p[:3], allowed), p[3]) if p[3] else (*COLORS[0], 0)
                       for p in row] for row in pixels]
        write_png(dest, w, h, normalized)
        reports[name] = inspect(dest, size)
        manifest['assets'][name] = {
            'purpose_ko': item['purpose_ko'], 'native_size': size,
            'display_size': [v * 3 for v in size],
            'generation': {k: v for k, v in item.items() if k not in ('file', 'purpose_ko', 'size')},
            'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'validation': reports[name],
        }
    for target, data in [('card-s-checks.json', reports)]:
        (REVIEW / target).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    (ASSETS / 'manifest-cards-s.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8-sig')
    first = ['card-face-s.png', 'card-face-s-selected.png', 'card-face-s-t2.png',
             'card-face-s-t3.png', 'card-face-s-t4.png', 'card-face-s-joker.png']
    compose_sheet(first, REVIEW / 'card-s-sheet.png')
    compose_sheet(first + ['card-face-s-marked.png', 'card-back-s.png', 'card-glow-s.png'],
                  REVIEW / 'card-s-all-sheet.png', rows=2)
    print(json.dumps({name: {k: report[k] for k in ('size', 'alpha_values', 'off_palette_pixels',
                     'semi_transparent_pixels', 'opaque_color_count')} for name, report in reports.items()}, indent=2))


if __name__ == '__main__':
    main()
