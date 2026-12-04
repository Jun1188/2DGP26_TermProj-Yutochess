"""Crop and normalize the three imagegen originals, then compose the v4/v5 review."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
ASSETS = Path("docs/detailed-design/assets/pixel-v2")
REVIEW = Path("docs/art-review")
CELL = 48
BASELINE = CELL - 1
FPS = 6
SCALE = 3
SOURCE_ALPHA = 224

# The separators fall in the transparent gutters of this 1161×1354 source atlas.
COL_EDGES = (0, 199, 393, 585, 778, 974, 1161)
ROW_EDGES = (0, 200, 399, 594, 788, 979, 1167, 1354)
ANIMATIONS = (
    ("idle", "대기", (0, 1, 2, 3)),
    ("talk", "말하기", (0, 1, 2, 4)),
    ("laugh", "웃음", (0, 1, 3, 4)),
    ("warning", "경고", (0, 1, 2, 3)),
    ("tile-adjust", "칸 특성 조정", (0, 1, 2, 3, 4, 5)),
    ("piece-control", "말 조종", (0, 1, 2, 3, 4, 5)),
    ("pair-seal", "페어 봉인", (0, 1, 2, 3, 4, 5)),
)


def read_rgba(path):
    with Image.open(path) as image:
        return image.convert("RGBA")


def source_mask(image):
    return image.getchannel("A").point(lambda value: 255 if value >= SOURCE_ALPHA else 0)


def quantized_crop(image, scale, palette):
    alpha = source_mask(image)
    box = alpha.getbbox()
    if box is None:
        raise ValueError("원본에서 불투명 영역을 찾을 수 없습니다.")
    clipped = image.crop(box)
    width, height = (max(1, round(length * scale)) for length in clipped.size)
    sampling_size = (width * 3, height * 3)
    palette_indices = clipped.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE)
    sampled = palette_indices.resize(sampling_size, Image.Resampling.NEAREST)
    mask = alpha.crop(box).resize(sampling_size, Image.Resampling.NEAREST)
    transparent = 255
    sampled.paste(transparent, mask=ImageChops.invert(mask))
    pixels = sampled.load()
    offsets = ((1, 1), (0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (0, 2), (1, 2), (2, 2))
    # Vote on palette indices so shrinking cannot create blended edge colors.
    values = [
        Counter(pixels[x * 3 + dx, y * 3 + dy] for dx, dy in offsets).most_common(1)[0][0]
        for y in range(height) for x in range(width)
    ]
    reduced = Image.new("P", (width, height))
    reduced.putpalette(palette.getpalette())
    reduced.putdata(values)
    reduced.info["transparency"] = transparent
    result = reduced.convert("RGBA")
    visible = result.getbbox()
    return result.crop(visible), round(box[0] * scale) + visible[0]


def make_animations(atlas, palette):
    if atlas.size != (COL_EDGES[-1], ROW_EDGES[-1]):
        raise ValueError(f"원본 아틀라스 크기가 다릅니다. {atlas.size}")
    cells = [
        [atlas.crop((left, top, right, bottom))
         for left, right in zip(COL_EDGES, COL_EDGES[1:])]
        for top, bottom in zip(ROW_EDGES, ROW_EDGES[1:])
    ]
    idle = cells[0]
    idle_centers = []
    for image in idle:
        left, _, right, _ = source_mask(image).getbbox()
        idle_centers.append((left + right) / 2)

    # Keep one scale and one horizontal reference per source column across all poses.
    scale = 0.235
    strips = {}
    for row, (name, _, columns) in enumerate(ANIMATIONS):
        strip = Image.new("RGBA", (CELL * len(columns), CELL))
        for frame_index, column in enumerate(columns):
            sprite, left = quantized_crop(cells[row][column], scale, palette)
            x = CELL // 2 + left - round(idle_centers[column] * scale)
            if x < 0 or x + sprite.width > CELL or sprite.height > CELL:
                raise ValueError(f"{name} F{frame_index} 프레임이 셀을 벗어납니다.")
            strip.paste(sprite, (frame_index * CELL + x, BASELINE + 1 - sprite.height))
        strips[name] = strip
    return strips


def make_icon(path, size, palette):
    image = read_rgba(path)
    left, top, right, bottom = source_mask(image).getbbox()
    scale = (size - 2) / max(right - left, bottom - top)
    icon, _ = quantized_crop(image, scale, palette)
    canvas = Image.new("RGBA", (size, size))
    canvas.paste(icon, ((size - icon.width) // 2, (size - icon.height) // 2))
    return canvas


def make_review(strips, icons):
    panel_x = (24, 970)
    sheet = Image.new("RGB", (1892, 1674), "#0E101A")
    draw = ImageDraw.Draw(sheet)
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    title = ImageFont.truetype(str(fonts / "malgunbd.ttf"), 31)
    label = ImageFont.truetype(str(fonts / "malgunbd.ttf"), 17)
    small = ImageFont.truetype(str(fonts / "malgun.ttf"), 14)
    ink, muted = "#F6EEDC", "#ABE2B9"
    draw.text((24, 18), "윷토체스 게임마스터 시안", ink, font=title)
    draw.text((24, 63), "프레임 48×48   /   3배 nearest   /   6fps   /   바닥선 y=47", muted, font=small)
    draw.text((panel_x[0] + 8, 91), "v4 · 각시탈", ink, font=label)
    draw.text((panel_x[1] + 8, 91), "v5 · 각시탈 카드 조커", ink, font=label)

    for row, (name, korean, cols) in enumerate(ANIMATIONS):
        top = 124 + row * 194
        count = len(cols)
        playback = "루프" if count == 4 else "1회"
        v4 = read_rgba(ROOT / ASSETS / f"gm-v4-{name}.png")
        for x, strip in zip(panel_x, (v4, strips[name])):
            draw.rectangle((x, top, x + 897, top + 185), fill="#181E2E")
            draw.text((x + 12, top + 5), f"{korean}   ·   {count}프레임 {playback}", ink, font=small)
            for index in range(count):
                frame_left = index * CELL
                frame = strip.crop((frame_left, 0, frame_left + CELL, CELL))
                frame = frame.resize((CELL * SCALE, CELL * SCALE), Image.Resampling.NEAREST)
                cell_x = x + 7 + index * 148
                sheet.paste(frame, (cell_x, top + 22), frame)
                draw.line((cell_x, top + 166, cell_x + 143, top + 166), fill="#22304A")
                draw.text((cell_x + 7, top + 166), f"F{index}", muted, font=small)

    prior = ("gm-icon.png", "gm-v4-mask-badge.png")
    for x, icons_for_version in zip(panel_x, (tuple(read_rgba(ROOT / ASSETS / p) for p in prior), icons)):
        draw.rectangle((x, 1482, x + 897, 1644), fill="#181E2E")
        draw.text((x + 12, 1491), "알림 얼굴 · 16×16", ink, font=small)
        draw.text((x + 205, 1491), "탈 배지 · 24×24", ink, font=small)
        for left, icon in zip((x + 28, x + 223), icons_for_version):
            enlarged = icon.resize((icon.width * 4, icon.height * 4), Image.Resampling.NEAREST)
            sheet.paste(enlarged, (left, 1521), enlarged)
    return sheet


def write_outputs(output_root, strips, icons, palette_name):
    pngs = {}
    entries = []
    for name, image in [*strips.items(), *zip(("icon", "mask-badge"), icons)]:
        filename = f"gm-v5-{name}.png"
        animated = name in strips
        count = image.width // CELL if animated else 1
        entries.append({
            "file": (ASSETS / filename).as_posix(),
            "source_frame_size": [CELL, CELL] if animated else list(image.size),
            "strip_size": list(image.size),
            "frames": count,
            "fps": FPS if animated else None,
            "baseline_y": BASELINE if animated else None,
            "loop": animated and count == 4,
        })
        pngs[output_root / ASSETS / filename] = image
    pngs[output_root / REVIEW / "gm-v5-sheet.png"] = make_review(strips, icons)
    manifest = output_root / ASSETS / "manifest-gm-v5.json"
    for path in [*pngs, manifest]:
        if path.exists():
            raise FileExistsError(path)
    for path, image in pngs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            image.save(output, format="PNG")
    data = {
        "schema": 1,
        "version": "gm-v5",
        "palette": "palette.json",
        "palette_name": palette_name,
        "alpha": [0, 255],
        "layout": "horizontal",
        "display_scale": SCALE,
        "supported_display_scales": [3, 4],
        "filter": "nearest",
        "resources": entries,
    }
    with manifest.open("x", encoding="utf-8-sig") as output:
        json.dump(data, output, ensure_ascii=False, indent=2)
        output.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("atlas", "icon", "badge"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    args = parser.parse_args()

    spec = json.loads((ROOT / ASSETS / "palette.json").read_text(encoding="utf-8-sig"))
    colors = b"".join(bytes.fromhex(color[1:]) for color in spec["colors"])
    palette = Image.new("P", (1, 1))
    palette.putpalette(colors)

    strips = make_animations(read_rgba(args.atlas), palette)
    icons = (make_icon(args.icon, 16, palette), make_icon(args.badge, 24, palette))
    write_outputs(args.output_root, strips, icons, spec["name"])


if __name__ == "__main__":
    main()
