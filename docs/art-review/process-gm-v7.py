"""Prepare the generated v7 PNGs and compare their pixels with v5 and v6."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
from runpy import run_path

from PIL import Image, ImageChops, ImageDraw, ImageFont


HERE = Path(__file__).resolve().parent
V6 = run_path(str(HERE / "process-gm-v6.py"))
V5 = V6["V5"]
ROOT, ASSETS, REVIEW = (V6[name] for name in ("ROOT", "ASSETS", "REVIEW"))
CARDINAL = ((-1, 0), (1, 0), (0, -1), (0, 1))
DIAGONAL = ((-1, -1), (1, -1), (-1, 1), (1, 1))
TRANSPARENT = (0, 0, 0, 0)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def color(code):
    return (*bytes.fromhex(code), 255)


INK = color("0E101A")
FACE_INKS = {INK, color("181E2E")}
FACE_EXCLUDED = {color("82BB9D"), color("ABE2B9"), color("F6EEDC")}
FACE_COLORS = {
    color("22304A"): color("181E2E"),
    color("014346"): color("181E2E"),
    color("02464A"): color("181E2E"),
    color("215950"): color("181E2E"),
    color("447058"): color("181E2E"),
    color("FDC749"): color("CFA24C"),
    color("E85C34"): color("CFA24C"),
    color("962828"): color("7A5A2A"),
}
RED = {color("E85C34"), color("962828")}
GOLD_DETAILS = {color("CFA24C"), color("FDC749")}


def neighbors(pixels, x, y, width, height, offsets=CARDINAL):
    return [pixels[x + dx, y + dy] for dx, dy in offsets
            if 0 <= x + dx < width and 0 <= y + dy < height]


def clean_isolates(frame, protected, passes, diagonal_colors):
    """Merge isolated colors into nearby opaque clusters without moving dark face features."""
    width, height = frame.size
    result = frame.copy()
    for _ in range(passes):
        changes = 0
        target = result.load()
        for y in range(height):
            for x in range(width):
                value = target[x, y]
                if value[3] == 0 or ((x, y) in protected and value in FACE_INKS):
                    continue
                around = neighbors(target, x, y, width, height)
                if value in around:
                    continue
                if value in diagonal_colors and value in neighbors(target, x, y, width, height, DIAGONAL):
                    continue
                candidates = [other for other in around if other[3] and
                              ((x, y) not in protected or other not in FACE_INKS)]
                if candidates:
                    matches = Counter(candidates)
                    target[x, y] = min(matches, key=lambda other: (
                        -matches[other], sum((a - b) ** 2 for a, b in zip(other, value))))
                    changes += 1
                elif (x, y) not in protected and not any(other[3] for other in around):
                    target[x, y] = TRANSPARENT
                    changes += 1
        if changes == 0:
            break
    return result


def preserve_head(frame, prior, name):
    # Retain v6's registered dark eyes and mouth, including the low jaw in talk.
    head = prior.crop((0, 0, 48, 19)).getbbox()
    left, _, right, _ = head
    protected = set()
    old_pixels = prior.load()
    pixels = frame.load()
    for y in range(30 if name != "talk" else 32):
        for x in range(left, right):
            if y >= 29 and not (left + 4 <= x < right - 3):
                continue
            old = old_pixels[x, y]
            if old[3] == 0 or old in FACE_EXCLUDED:
                continue
            pixels[x, y] = FACE_COLORS.get(old, old)
            protected.add((x, y))
    return protected


def frames_in(strip, frames, frame_size):
    width, height = frame_size
    return [strip.crop((i * width, 0, (i + 1) * width, height)) for i in range(frames)]


def animation_source(atlas_path, pair_path, prior_path):
    atlas = V5["read_rgba"](atlas_path)
    prior = V5["read_rgba"](prior_path)
    # Only the first two poses of the last row use the generated red-diamond edit.
    left, top, right, bottom = 0, V5["ROW_EDGES"][-2], V5["COL_EDGES"][2], atlas.height
    pair = V5["read_rgba"](pair_path)
    pair = pair.resize((right - left, bottom - top), Image.Resampling.LANCZOS)
    atlas.paste(pair, (left, top))
    # Keep neutral fabric shadows slate gray within the fixed project palette.
    rgb = atlas.convert("RGB")
    red, green, blue = rgb.split()
    neutral = ImageChops.multiply(
        ImageChops.difference(red, green).point(lambda value: 255 if value <= 18 else 0),
        ImageChops.difference(green, blue).point(lambda value: 255 if value <= 29 else 0))
    brightness = rgb.convert("L")
    for low, high, shade in ((105, 184, "787F96"), (184, 256, "F6EEDC")):
        value_mask = brightness.point(lambda value: 255 if low <= value < high else 0)
        atlas.paste(color(shade), mask=ImageChops.multiply(neutral, value_mask))
    # Keep v6 registration and strip away the halo from the generated edit.
    atlas.putalpha(prior.getchannel("A"))
    return atlas


def clean_strip(strip, prior, name):
    cleaned = Image.new("RGBA", strip.size)
    size = (48, 48)
    count = strip.width // size[0]
    diagonal_colors = FACE_INKS | RED | GOLD_DETAILS
    for i, (frame, old) in enumerate(zip(frames_in(strip, count, size),
                                         frames_in(prior, count, size))):
        protected = preserve_head(frame, old, name)
        # On the generated art, warm orange shade in skin is not a red card detail.
        # Only the seal animation contains card red, below the head region.
        for y in range(frame.height):
            for x in range(frame.width):
                value = frame.getpixel((x, y))
                if value in RED:
                    replacement = "962828" if name == "pair-seal" and y >= 31 else "CFA24C"
                    frame.putpixel((x, y), color(replacement))
        frame = clean_isolates(frame, protected, 2, diagonal_colors)
        cleaned.paste(frame, (i * size[0], 0))
    return cleaned


def measure(strip, entry, palette):
    results = []
    for frame in frames_in(strip, entry["frames"], entry["source_frame_size"]):
        pixels = frame.load()
        opaque = [(x, y, pixels[x, y]) for y in range(frame.height)
                  for x in range(frame.width) if pixels[x, y][3]]
        box = frame.getchannel("A").getbbox()
        results.append({
            "isolated_pixels_4": sum(value not in neighbors(pixels, x, y, *frame.size)
                                     for x, y, value in opaque),
            "semi_transparent_pixels": sum(value[3] < 255 for _, _, value in opaque),
            "outside_palette_pixels": sum(value[:3] not in palette for _, _, value in opaque),
            "bottom_y": box[3] - 1 if box else None,
        })
    return {"isolated_pixels_4": sum(frame["isolated_pixels_4"] for frame in results),
            "frames": results}


def review_sheet(strips, icons):
    sheet = V6["make_review"](strips, icons)
    with Image.open(HERE / "gm-v6-sheet.png") as previous:
        sheet.paste(previous.crop((970, 124, 1868, 1645)), (24, 124))
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    font = ImageFont.truetype(str(fonts / "malgunbd.ttf"), 17)
    draw = ImageDraw.Draw(sheet)
    draw.rectangle((24, 88, 1867, 123), fill="#0E101A")
    draw.text((32, 91), "v6 · 하회탈과 청록 저고리", fill="#F6EEDC", font=font)
    draw.text((978, 91), "v7 · 하회탈과 남성 흰 한복", fill="#F6EEDC", font=font)
    return sheet


def write_json(path, data):
    with path.open("x", encoding="utf-8-sig") as output:
        json.dump(data, output, ensure_ascii=False, indent=2)
        output.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("atlas", "icon", "badge", "pair", "reference"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    args = parser.parse_args()

    spec = read_json(ROOT / ASSETS / "palette.json")
    palette_values = [bytes.fromhex(code[1:]) for code in spec["colors"]]
    colors = {tuple(rgb) for rgb in palette_values}
    palette = Image.new("P", (1, 1))
    palette.putpalette(b"".join(palette_values))
    manifest = read_json(ROOT / ASSETS / "manifest-gm-v6.json")
    manifest["version"] = "gm-v7"
    read = V5["read_rgba"]
    prior = {version: {Path(row["file"]).stem.removeprefix("gm-v6-"):
                       read(ROOT / row["file"].replace("gm-v6-", f"gm-{version}-"))
                       for row in manifest["resources"]} for version in ("v5", "v6")}
    atlas = animation_source(args.atlas, args.pair, args.reference)
    strips = {name: clean_strip(strip, prior["v6"][name], name)
              for name, strip in V5["make_animations"](atlas, palette).items()}
    icon = V5["make_icon"](args.icon, 16, palette)
    badge = V5["make_icon"](args.badge, 24, palette)
    icons = (clean_isolates(icon, set(), 1, FACE_INKS | GOLD_DETAILS),
             clean_isolates(badge, set(), 1, FACE_INKS | GOLD_DETAILS))
    sprites = {**strips, **dict(zip(("icon", "mask-badge"), icons))}
    metrics = {
        "criterion": "An alpha > 0 pixel with no identical RGBA neighbor above, below, left or right. Frame edges are independent.",
        "files": {},
    }
    for entry in manifest["resources"]:
        entry["file"] = entry["file"].replace("gm-v6-", "gm-v7-")
        filename = Path(entry["file"]).name
        name = Path(filename).stem.removeprefix("gm-v7-")
        result = {version: measure(assets[name], entry, colors)
                  for version, assets in (("v5", prior["v5"]), ("v6", prior["v6"]), ("v7", sprites))}
        result["v7_at_or_below_v5"] = result["v7"]["isolated_pixels_4"] <= result["v5"]["isolated_pixels_4"]
        metrics["files"][filename] = result

    pngs = {args.output_root / ASSETS / f"gm-v7-{name}.png": image
            for name, image in sprites.items()}
    pngs[args.output_root / REVIEW / "gm-v7-sheet.png"] = review_sheet(strips, icons)
    jsons = {args.output_root / ASSETS / "manifest-gm-v7.json": manifest,
             args.output_root / REVIEW / "gm-v7-metrics.json": metrics}
    for path in (*pngs, *jsons):
        if path.exists():
            raise FileExistsError(path)
        path.parent.mkdir(parents=True, exist_ok=True)
    for path, image in pngs.items():
        with path.open("xb") as output:
            image.save(output, format="PNG")
    for path, data in jsons.items():
        write_json(path, data)


if __name__ == "__main__":
    main()
