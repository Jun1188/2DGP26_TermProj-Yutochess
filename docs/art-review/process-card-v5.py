"""Post-process ImageGen originals and compose the static card review sheet."""

import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ASSET_DIR = Path("docs/detailed-design/assets/pixel-v2")
REVIEW_DIR = Path("docs/art-review")
CARD_BACK = Path("run-test/assets/yut-card-back.png")
CARD_V4_DIR = Path("docs/detailed-design/assets/lacquer")
FACES = ("base", "picked", "selected", "sealed", "joker", "marked", "t2", "t3", "t4")
ICONS = {
    "badge-recommend": 16,
    "badge-pair": 16,
    "badge-star": 10,
    "face-o": 14,
    "face-x": 14,
}
GLOW = "glow-recommend"
STEMS = (*FACES, *ICONS, GLOW)
FACE_REGION = (8, 8, 24, 24)
FACE_MATTE = {
    "base": "#014346", "picked": "#014346", "selected": "#02464A",
    "sealed": "#0E101A", "joker": "#22304A", "marked": "#014346",
    "t2": "#014346", "t3": "#014346", "t4": "#014346",
}
TRIM_TONES = {"#447058", "#82BB9D", "#ABE2B9", "#F6EEDC", "#CFA24C", "#FDC749", "#E85C34", "#962828"}
MATTE_TONES = {"#0E101A", "#181E2E", "#22304A", "#014346", "#02464A"}
OUTSET = 4
STEPS = tuple((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy)
NEAREST = Image.Resampling.NEAREST
INK = "#F6EEDC"
SECONDARY = "#ABE2B9"
BG = "#181E2E"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def open_rgba(path):
    with Image.open(path) as image:
        return image.convert("RGBA")


def hex_rgb(rgb):
    return "#" + bytes(rgb[:3]).hex().upper()


def png_bytes(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def payload(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8-sig")


def nearest_color(rgb, colors):
    return min(colors, key=lambda color: sum((a - b) ** 2 for a, b in zip(color, rgb)))


def crop_foreground(image, threshold):
    alpha = image.getchannel("A").point(lambda a: 255 if a >= threshold else 0)
    low_res = alpha.resize((160, 160), Image.Resampling.BOX)
    # Ignore dim fringes and disconnected specks when registering the source canvas.
    solid = low_res.point(lambda a: 255 if a >= 200 else 0)
    bounds = solid.getbbox()
    if not bounds:
        raise ValueError("The generated sprite has no solid foreground.")
    left, top, right, bottom = bounds
    width, height = image.size
    return image.crop((
        round(left * width / 160), round(top * height / 160),
        round(right * width / 160), round(bottom * height / 160),
    ))


def around(image, x, y):
    width, height = image.size
    return [
        image.getpixel((x + dx, y + dy)) for dx, dy in STEPS
        if 0 <= x + dx < width and 0 <= y + dy < height
    ]


def remove_isolates(image, clear):
    """Merge singleton colors into an adjacent cluster, keeping diagonal strokes."""
    changes = 0
    for _ in range(6):
        updates = {}
        for y in range(image.height):
            for x in range(image.width):
                pixel = image.getpixel((x, y))
                if pixel[3] == 0:
                    continue
                adjacent = around(image, x, y)
                if pixel in adjacent:
                    continue
                others = Counter(p for p in adjacent if p[3])
                if not others:
                    updates[x, y] = clear
                elif max(others.values()) >= 2:
                    updates[x, y] = min(others, key=lambda p: (
                        -others[p], sum((a - b) ** 2 for a, b in zip(p[:3], pixel[:3])),
                    ))
        if not updates:
            break
        for xy, value in updates.items():
            image.putpixel(xy, value)
        changes += len(updates)
    return changes


def register_edge_strips(tile, corner):
    # A 9-slice stretch strip represents the repeated cross-section of its generated rim.
    size = tile.width
    middle = range(corner, size - corner)
    for outer in (*range(corner), *range(size - corner, size)):
        horizontal = [(position, outer) for position in middle]
        vertical = [(outer, position) for position in middle]
        for line in (horizontal, vertical):
            mode = Counter(tile.getpixel(xy) for xy in line).most_common(1)[0][0]
            for xy in line:
                tile.putpixel(xy, mode)


def shrink_face(cropped, size, palette):
    sampling = 4
    sampled = cropped.resize((size * sampling, size * sampling), NEAREST)
    trim = {rgb for rgb in palette if hex_rgb(rgb) in TRIM_TONES}
    clear = (*palette[0], 0)

    @lru_cache(maxsize=None)
    def quantized(rgb):
        return nearest_color(rgb, palette)

    pixels = []
    for y in range(0, sampled.height, sampling):
        for x in range(0, sampled.width, sampling):
            samples = sampled.crop((x, y, x + sampling, y + sampling)).get_flattened_data()
            opaque = Counter(quantized(p[:3]) for p in samples if p[3])
            accents = Counter({rgb: amount for rgb, amount in opaque.items() if rgb in trim})
            if opaque.total() < 8:
                pixels.append(clear)
            else:
                # Retain a generated trim line that covers at least one quarter of the texel.
                dominant = accents if accents.total() >= 4 else opaque
                pixels.append((*dominant.most_common(1)[0][0], 255))
    tile = Image.new("RGBA", (size, size))
    tile.putdata(pixels)
    return tile


def repair_card_face(tile, stem):
    # Flood from the exterior to recover generated lacquer holes without touching cut corners.
    matte = (*bytes.fromhex(FACE_MATTE[stem][1:]), 255)
    mask = ImageOps.expand(tile.getchannel("A"), border=1)
    ImageDraw.floodfill(mask, (0, 0), 128)
    repaired = 0
    for y in range(tile.height):
        for x in range(tile.width):
            p = tile.getpixel((x, y))
            if p[3] == 0 and mask.getpixel((x + 1, y + 1)) == 0:
                tile.putpixel((x, y), matte)
                repaired += 1
            elif p[3] and 4 <= x < 28 and 4 <= y < 28 and hex_rgb(p) in MATTE_TONES:
                tile.putpixel((x, y), matte)
    tile.paste(matte, FACE_REGION)
    if stem in ("base", "picked", "selected"):
        brass = (207, 162, 76, 255)
        gold = (253, 199, 73, 255)
        source, target = (brass, gold) if stem == "picked" else (gold, brass)
        tile.putdata([target if pixel == source else pixel for pixel in tile.get_flattened_data()])
    return repaired


def process_sprite(original, size, palette, threshold, *, card=None, icon=None):
    cropped = crop_foreground(original, threshold)
    sample = cropped.getchannel("A").point(lambda a: 255 if a >= threshold else 0)
    cropped.putalpha(sample)
    if card:
        tile = shrink_face(cropped, size, palette)
        repaired = repair_card_face(tile, card)
        register_edge_strips(tile, corner=8)
        return tile, remove_isolates(tile, (*palette[0], 0)), repaired
    if icon:
        width, height = cropped.size
        scale = size / max(width, height)
        reduced = cropped.resize((max(1, round(width * scale)), max(1, round(height * scale))),
                                 Image.Resampling.BOX)
        tile = Image.new("RGBA", (size, size))
        tile.paste(reduced, ((size - reduced.width) // 2, (size - reduced.height) // 2))
    else:
        tile = cropped.resize((size, size), Image.Resampling.BOX)

    clear = (*palette[0], 0)
    def quantize(pixel):
        red, green, blue, alpha = pixel
        if alpha < 130:
            return clear
        if icon == "face-x" and red >= 150 and red >= 2 * max(green, blue):
            return (232, 92, 52, 255)
        return (*nearest_color(pixel[:3], palette), 255)

    pixels = [quantize(pixel) for pixel in tile.get_flattened_data()]
    tile.putdata(pixels)
    return tile, remove_isolates(tile, clear), 0


def process_glow(atlas, palette):
    """Register all four generated halos to a common mask before palette quantization."""
    width, height = atlas.size
    sampling = []
    for row in range(2):
        for column in range(2):
            box = (column * width // 2, row * height // 2,
                   (column + 1) * width // 2, (row + 1) * height // 2)
            cropped = crop_foreground(atlas.crop(box), threshold=165)
            sampling.append(cropped.resize((40, 40), Image.Resampling.BOX))

    # Keep one registered silhouette and quantize the pulse only near generated corner accents.
    masks = [frame.getchannel("A") for frame in sampling]
    clear = (*palette[0], 0)
    shadow = (2, 70, 74, 255)
    jade = (33, 89, 80, 255)
    base = Image.new("RGBA", (40, 40))
    raster = []
    for y in range(40):
        for x in range(40):
            coverage = [mask.getpixel((x, y)) for mask in masks]
            if sum(alpha >= 90 for alpha in coverage) < 2:
                raster.append(clear)
            else:
                raster.append(jade if sum(coverage) >= 4 * 224 else shadow)
    base.putdata(raster)
    register_edge_strips(base, corner=12)
    cleaned = remove_isolates(base, clear)

    accents = [
        (x, y) for y in range(40) for x in range(40)
        if (x < 12 or x >= 28) and (y < 12 or y >= 28)
        and base.getpixel((x, y)) == shadow and jade in around(base, x, y)
    ]
    frames = []
    for budget, sample in zip((0, 8, 12, 5), sampling):
        def strength(point):
            r, g, b, alpha = sample.getpixel(point)
            return alpha * (.2126 * r + .7152 * g + .0722 * b)

        frame = base.copy()
        for point in sorted(accents, key=strength, reverse=True)[:budget]:
            frame.putpixel(point, jade)
        frames.append(frame)
    return frames, cleaned

def nine_slice(image, size, corner, display_corner):
    width, height = size
    source_x = (0, corner, image.width - corner, image.width)
    source_y = (0, corner, image.height - corner, image.height)
    target_x = (0, display_corner, width - display_corner, width)
    target_y = (0, display_corner, height - display_corner, height)
    result = Image.new("RGBA", size)
    for j in range(3):
        for i in range(3):
            rect = (source_x[i], source_y[j], source_x[i + 1], source_y[j + 1])
            target_size = (target_x[i + 1] - target_x[i], target_y[j + 1] - target_y[j])
            result.paste(image.crop(rect).resize(target_size, NEAREST), (target_x[i], target_y[j]))
    return result


def metrics(image, palette):
    pixels = image.get_flattened_data()
    return {
        "size": list(image.size),
        "rgb_outside_palette": sum(pixel[:3] not in palette for pixel in pixels),
        "alpha_values": sorted({pixel[3] for pixel in pixels}),
        "partial_alpha": sum(pixel[3] not in (0, 255) for pixel in pixels),
        "transparent_pixels": sum(pixel[3] == 0 for pixel in pixels),
        "opaque_rgb": sorted({hex_rgb(pixel) for pixel in pixels if pixel[3]}),
        "isolated_opaque_pixels_8_connected": sum(
            image.getpixel((x, y))[3] == 255 and
            all(pixel[3] == 0 for pixel in around(image, x, y))
            for y in range(image.height) for x in range(image.width)
        ),
        "isolated_color_pixels_8_connected": sum(
            image.getpixel((x, y))[3] == 255 and
            image.getpixel((x, y)) not in around(image, x, y)
            for y in range(image.height) for x in range(image.width)
        ),
    }


def frame_info(stem, sprite):
    info = {"file": f"card-v5-{stem}.png", "size": list(sprite.size),
            "frame_size": list(sprite.size), "frames": 1,
            "nine_slice_corner": None, "text_clear_xywh": None}
    if stem in FACES:
        info.update(nine_slice_corner=8, display_corner=24, text_clear_xywh=[8, 8, 16, 16])
    if stem == GLOW:
        info.update(frame_size=[40, 40], frames=4, fps=6, orientation="horizontal",
                    nine_slice_corner=12, display_corner=28, display_outset=OUTSET,
                    draw_order="behind card", transparent_center_xywh=[12, 12, 16, 16])
    if stem.startswith("badge-"):
        info.update(anchor="card top right", sheet_inset_px=[12, 9])
    return info


def build_sheet(root, font_dir, sprites, frames):
    """Only the review sheet composites text over the existing sprite artwork."""
    sheet = Image.new("RGBA", (1144, 1088), BG)
    draw = ImageDraw.Draw(sheet)
    fonts = {}

    def text(pos, label, size, fill=INK, anchor="lt", bold=False):
        key = (size, bold)
        if key not in fonts:
            fonts[key] = ImageFont.truetype(font_dir / ("malgunbd.ttf" if bold else "malgun.ttf"), size)
        draw.text(pos, label, font=fonts[key], fill=fill, anchor=anchor)

    def asset(image, x, y, size=None):
        sheet.alpha_composite(image if size is None else image.resize(size, NEAREST), (x, y))

    def card(x, y, size, example):
        state, rank, name, badge, face, glow, lift = example
        width, height = size
        y -= lift
        if glow:
            halo_size = (width + 2 * OUTSET, height + 2 * OUTSET)
            asset(nine_slice(frames[1], halo_size, 12, 28), x - OUTSET, y - OUTSET)
        asset(nine_slice(sprites[state], size, 8, 24), x, y)
        if badge:
            asset(sprites[badge], x + width - sprites[badge].width - 12, y + 9)
        if face:
            asset(sprites[face], x + width - sprites[face].width - 13, y + height - sprites[face].height - 8)
        compact = height < 96
        text((x + width // 2, y + (21 if compact else 45)), rank,
             16 if compact else 32, anchor="mm", bold=True)
        text((x + width // 2, y + (38 if compact else 80)), name,
             11 if compact else 15, anchor="mm")

    text((32, 30), "윷토체스 손패  /  카드 v5", 27, bold=True)
    text((32, 66), "정적 합성 · 글자와 상태 배치는 검토 예시", 14, SECONDARY)

    text((32, 112), "한 줄  /  128 × 122  /  8장", 17, SECONDARY, bold=True)
    normal = (
        ("base", "1", "나무 코인", "badge-recommend", None, True, 0),
        ("picked", "2", "대나무 코인", None, None, False, 0),
        ("selected", "3", "쌍둥이 코인", None, None, False, 12),
        ("sealed", "4", "4 코인", None, None, False, 0),
        ("t2", "5", "황룡 코인", None, None, False, 0),
        ("base", "6", "6 코인", "badge-pair", None, False, 0),
        ("joker", "J", "조커 코인", None, None, False, 0),
        ("marked", "1", "빽도", "badge-star", None, False, 0),
    )
    for index, example in enumerate(normal):
        card(32 + index * 136, 156, (128, 122), example)

    text((32, 315), "두 줄  /  126 × 55  /  열 간격 8px · 줄 간격 10px", 17, SECONDARY, bold=True)
    compact = (
        *normal[:2], (*normal[2][:-1], 6), *normal[3:],
        ("t2", "2", "대나무 코인", None, "face-o", False, 0),
        ("t3", "3", "쌍둥이 코인", None, "face-x", False, 0),
        ("t4", "4", "4 코인", None, None, False, 0),
        ("base", "5", "황룡 코인", "badge-recommend", None, True, 0),
    )
    for index, example in enumerate(compact):
        card(36 + index % 8 * 134, 354 + index // 8 * 65, (126, 55), example)

    text((32, 509), "카드 틀  /  32 × 32 원본을 3배 확대", 17, SECONDARY, bold=True)
    labels = ("기본", "눌러 둠", "슬롯 선택", "봉인", "조커", "표시 윷", "등급 2", "등급 3", "등급 4")
    for index, (stem, label) in enumerate(zip(FACES, labels)):
        x = 32 + index * 120
        asset(sprites[stem], x, 544, (96, 96))
        text((x + 48, 650), label, 13, anchor="mt")

    text((32, 710), "배지·던진 면  /  3배", 17, SECONDARY, bold=True)
    for index, (stem, label) in enumerate(zip(ICONS, ("추천", "페어", "표시 윷", "O면", "X면"))):
        width = ICONS[stem] * 3
        x = 61 + index * 78
        asset(sprites[stem], x - width // 2, 766 - width // 2, (width, width))
        text((x, 807), label, 13, anchor="mt")

    text((464, 710), "추천 빛  /  4프레임 · 6fps  /  2배", 17, SECONDARY, bold=True)
    for index, frame in enumerate(frames):
        x = 464 + index * 92
        asset(frame, x, 743, (80, 80))
        text((x + 40, 833), str(index + 1), 13, anchor="mt")

    text((32, 885), "v4 카드 틀 8종 · 기준 덱 뒷면", 17, SECONDARY, bold=True)
    old_stems = ("base", "selected", "joker", "marked", "t2", "t3", "t4", "recommended")
    for index, (stem, label) in enumerate(zip(old_stems, ("기본", "선택", "조커", "표시 윷", "등급 2", "등급 3", "등급 4", "추천"))):
        x = 32 + index * 120
        ref = open_rgba(root / CARD_V4_DIR / f"card-v4-{stem}.png")
        asset(ref, x, 923, (104, round(104 * ref.height / ref.width)))
        text((x + 52, 1035), label, 13, anchor="mt")
    deck = open_rgba(root / CARD_BACK)
    asset(deck, 1003, 916, (76, round(76 * deck.height / deck.width)))
    text((1041, 1035), "기준 뒷면", 13, anchor="mt")
    return sheet.convert("RGB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path, help="JSON containing the generation mapping (the manifest also works)")
    parser.add_argument("--out-root", type=Path, required=True, help="Output root. Existing outputs are preserved.")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--source-dir", type=Path, help="Local directory containing the original ImageGen PNGs")
    parser.add_argument("--font-dir", type=Path, default=Path("C:/Windows/Fonts"))
    args = parser.parse_args()

    root = args.project_root
    palette_json = read_json(root / ASSET_DIR / "palette.json")
    palette = [tuple(bytes.fromhex(value[1:])) for value in palette_json["colors"]]
    generation = read_json(args.index)["generation"]
    source_dir = args.source_dir or (
        Path.home() / ".codex/generated_images" / generation["folder"]
    )

    sprites, output, rows, entries = {}, {}, {}, {}
    for stem in STEMS:
        entry = generation["sources"][stem]
        source_path = source_dir / entry["file"]
        entry["sha256"] = sha256(source_path.read_bytes()).hexdigest()
        source = open_rgba(source_path)
        if stem in FACES:
            sprite, cleaned, repaired = process_sprite(source, 32, palette, 220, card=stem)
        elif stem in ICONS:
            sprite, cleaned, repaired = process_sprite(source, ICONS[stem], palette, 195, icon=stem)
        else:
            frames, cleaned = process_glow(source, palette)
            repaired = 0
            sprite = Image.new("RGBA", (160, 40))
            for index, frame in enumerate(frames):
                sprite.paste(frame, (index * 40, 0))
        sprites[stem] = sprite
        info = frame_info(stem, sprite)
        binary = png_bytes(sprite)
        output[ASSET_DIR / info["file"]] = binary
        report = metrics(sprite, palette)
        report.update(cleanup_pixel_replacements=cleaned, enclosed_face_alpha_pixels_restored=repaired,
                      sha256=sha256(binary).hexdigest())
        if stem in FACES:
            report["text_clear_rgb"] = sorted({hex_rgb(p) for p in sprite.crop(FACE_REGION).get_flattened_data()})
            report["text_clear_transparent_pixels"] = sum(p[3] == 0 for p in sprite.crop(FACE_REGION).get_flattened_data())
        rows[info["file"]] = report
        entries[stem] = info

    manifest = {
        "version": 5, "coordinate_origin": "top-left", "palette": "palette.json",
        "filter": "nearest", "alpha": [0, 255], "corner_display_scale": 3,
        "style_reference": CARD_BACK.as_posix(), "generation": generation, "assets": entries,
    }
    glow_frames = [metrics(frame, palette) for frame in frames]
    for frame, info in zip(frames, glow_frames):
        info["alpha_bbox_xyxy"] = list(frame.getchannel("A").getbbox())
        center = frame.crop((12, 12, 28, 28))
        info["center_opaque_pixels"] = sum(pixel[3] != 0 for pixel in center.get_flattened_data())
    glow_changes = [
        sum(a != b for a, b in zip(previous.get_flattened_data(), frame.get_flattened_data()))
        for previous, frame in zip(frames, (*frames[1:], frames[0]))
    ]
    glow_alpha_changes = [
        sum(a != b for a, b in zip(previous.getchannel("A").get_flattened_data(),
                                   frame.getchannel("A").get_flattened_data()))
        for previous, frame in zip(frames, (*frames[1:], frames[0]))
    ]
    summary_keys = ("rgb_outside_palette", "partial_alpha", "isolated_opaque_pixels_8_connected",
                    "isolated_color_pixels_8_connected")
    summary = {key: sum(row[key] for row in rows.values()) for key in summary_keys}
    summary.update(files=len(rows), source_pixels=sum(image.width * image.height for image in sprites.values()))
    audit = {"scope": "exported card-v5 PNGs only", "summary": summary, "files": rows,
             "glow_frames": glow_frames, "glow_changed_pixels_including_loop": glow_changes,
             "glow_changed_alpha_pixels_including_loop": glow_alpha_changes,
             "glow_unique_frames": len({frame.tobytes() for frame in frames})}
    output[ASSET_DIR / "manifest-card-v5.json"] = payload(manifest)
    sheet = build_sheet(root, args.font_dir, sprites, frames)
    audit["sheet_size"] = list(sheet.size)
    output[REVIEW_DIR / "card-v5-metrics.json"] = payload(audit)
    output[REVIEW_DIR / "card-v5-sheet.png"] = png_bytes(sheet)

    existing = [path for path in output if (args.out_root / path).exists()]
    if existing:
        raise FileExistsError(f"Existing files were preserved: {existing}")
    for path, binary in output.items():
        destination = args.out_root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as file:
            file.write(binary)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
