"""Author score glyphs as exact 2 px blocks; write only the four requested assets."""
from collections import Counter
import json
from pathlib import Path
import struct
import zlib


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs/detailed-design/assets/pixel-v2"
REVIEW = ROOT / "docs/art-review/digits-sheet.png"
ORDER = "0123456789×+-,.만"
HEIGHT = 12
SCALE = 3
COLORS = {"cream": "#F6EEDC", "ink": "#0E101A"}
BACKGROUNDS = {"cream": "#02464A", "ink": "#E85C34"}
SAMPLES = ("128", "×12.5", "12,345", "1.2만")

# Each 1 is a 2 by 2 native-pixel block. Digits occupy the bottom ten rows.
BLOCKS = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "×": ("101", "010", "101"),
    "+": ("010", "111", "010"),
    "-": ("111",),
    ",": ("001", "010"),
    ".": ("010",),
    "만": ("111010", "101011", "111010", "000010", "010000", "011110"),
}
TOP = {**dict.fromkeys("0123456789", 2), "×": 4, "+": 4,
       "-": 6, ",": 8, ".": 10, "만": 0}


def rgba(hex_color, alpha=255):
    return tuple(bytes.fromhex(hex_color[1:])) + (alpha,)


def glyph_pixels(char):
    left = 0 if char == "만" else 1
    return [(left + bx * 2 + dx, TOP[char] + by * 2 + dy)
            for by, row in enumerate(BLOCKS[char])
            for bx, bit in enumerate(row) if bit == "1"
            for dy in range(2) for dx in range(2)]


def paint(pixels, width, x, y, color, scale=1):
    for dy in range(scale):
        start = (y * scale + dy) * width + x * scale
        pixels[start:start + scale] = [color] * scale


def text(pixels, width, value, x, y, color, scale=1):
    for char in value:
        for gx, gy in glyph_pixels(char):
            paint(pixels, width, x + gx, y + gy, color, scale)
        x += 12 if char == "만" else 8


def write_png(path, width, height, pixels):
    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload)))

    rows = b"".join(b"\x00" + bytes(channel
                    for pixel in pixels[y * width:(y + 1) * width]
                    for channel in pixel) for y in range(height))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows, 9))
                     + chunk(b"IEND", b""))
    # Pixel accounting is emitted during authoring; no game or test runner is used.
    counts = Counter(pixels)
    palette = {rgba(color)[:3] for color in (*COLORS.values(), *BACKGROUNDS.values())}
    print(json.dumps({"file": str(path.relative_to(ROOT)), "size": [width, height],
                      "off_palette_pixels": sum(n for p, n in counts.items() if p[:3] not in palette),
                      "semi_transparent_pixels": sum(n for p, n in counts.items() if p[3] not in (0, 255))},
                     ensure_ascii=False))


def main():
    glyphs = {}
    cursor = 0
    for char in ORDER:
        cell_width = 12 if char == "만" else 8
        points = glyph_pixels(char)
        xs, ys = zip(*points)
        glyphs[char] = {"x": cursor, "y": 0, "width": cell_width, "height": HEIGHT,
                        "advance": cell_width,
                        "ink_bounds": [min(xs), min(ys), max(xs) - min(xs) + 1,
                                       max(ys) - min(ys) + 1]}
        cursor += cell_width

    for name, color in COLORS.items():
        pixels = [rgba(color, 0)] * (cursor * HEIGHT)
        text(pixels, cursor, ORDER, 0, 0, rgba(color))
        write_png(ASSETS / f"digits-{name}.png", cursor, HEIGHT, pixels)

    mapping = {
        "glyph_order": list(ORDER), "strip_size": [cursor, HEIGHT],
        "coordinate_origin": "top-left", "cell_width": 8, "unit_cell_width": 12,
        "cell_height": HEIGHT, "digit_advance": 8, "unit_advance": 12,
        "baseline_row": 11, "line_height": HEIGHT, "stroke_width": 2,
        "display_scale": SCALE, "filter": "nearest", "letter_spacing": 0,
        "sets": {name: {"file": f"digits-{name}.png", "color": color,
                        "background": BACKGROUNDS[name]} for name, color in COLORS.items()},
        "glyphs": glyphs,
        "score_area_native": [44, 16],
        "overflow_rule": "Abbreviate values exceeding five cells or 44 native pixels; never shrink.",
        "review": {"file": "../../../art-review/digits-sheet.png", "scale": SCALE,
                   "columns": ["cream on teal", "ink on orange"],
                   "rows": [ORDER, *SAMPLES],
                   "sample_widths_native": {s: sum(glyphs[c]["advance"] for c in s) for s in SAMPLES},
                   "note": "12,345 is six cells / 48 native pixels: shown unabridged for review only."},
    }
    (ASSETS / "digits.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8-sig")

    width, height = 320 * SCALE, 160 * SCALE
    pixels = [rgba(BACKGROUNDS["cream"])] * (width * height)
    for y in range(height):
        start = y * width + width // 2
        pixels[start:(y + 1) * width] = [rgba(BACKGROUNDS["ink"])] * (width // 2)
    for column, name in enumerate(COLORS):
        color = rgba(COLORS[name])
        text(pixels, width, ORDER, column * 160 + 12, 10, color, SCALE)
        for row, sample in enumerate(SAMPLES):
            advance = sum(glyphs[c]["advance"] for c in sample)
            x = column * 160 + (160 - advance) // 2
            text(pixels, width, sample, x, 42 + row * 26, color, SCALE)
    write_png(REVIEW, width, height, pixels)


if __name__ == "__main__":
    main()
