"""Prepare the coin-v6 PNGs from the ImageGen originals listed in the manifest."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path


ASSET_DIR = Path("docs/detailed-design/assets/pixel-v2")
CLEAR = (0, 0, 0, 0)
NEIGHBORS = tuple(
    (dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy
)
COIN = "#014346 #215950 #7A5A2A #B56B2B #CFA24C #FDC749 #F8DE8B"
GOLD_FRAME = "#0E101A #014346 #432C24 #694121 #7A5A2A #B56B2B #CFA24C #FDC749 #F8DE8B"
TEAL_FRAME = "#0E101A #014346 #02464A #215950 #447058 #82BB9D #ABE2B9"
MINT = "#215950 #447058 #82BB9D #ABE2B9"
RED = "#0E101A #59252B #962828 #E85C34 #F09165 #F6EEDC"
BANNER = GOLD_FRAME + " #02464A " + MINT
UI = {
    "bonus-v6-box.png": ((48, 24), 6, GOLD_FRAME.rsplit(" ", 2)[0], "#432C24", None),
    "bonus-v6-box-hot.png": ((48, 24), 6, GOLD_FRAME, "#432C24", "bonus-v6-box.png"),
    "bonus-v6-box-jackpot.png": (
        (48, 24), 6, GOLD_FRAME + " #82BB9D #ABE2B9", "#432C24", "bonus-v6-box.png"
    ),
    "btn-v6-throw-all.png": ((52, 26), 7, TEAL_FRAME, "#014346", None),
    "btn-v6-throw-all-hover.png": (
        (52, 26), 7, TEAL_FRAME, "#014346", "btn-v6-throw-all.png"
    ),
    "btn-v6-throw-one.png": (
        (52, 26), 7, GOLD_FRAME, "#432C24", "btn-v6-throw-all.png"
    ),
    "btn-v6-throw-one-hover.png": (
        (52, 26), 7, GOLD_FRAME, "#432C24", "btn-v6-throw-all.png"
    ),
}
ICONS = {
    "coin-v6-face.png": ((14, 14), (12, 12), COIN),
    "coin-v6-reel.png": ((32, 32), (28, 28), COIN),
    "item-v6-clover.png": ((24, 24), (22, 22), "#014346 " + MINT + " #CFA24C #FDC749"),
    "item-v6-gold-coin.png": ((24, 24), (22, 22), COIN),
    "item-v6-pouch.png": ((24, 24), (22, 22), RED + " #014346 #82BB9D #CFA24C #FDC749"),
    "item-v6-twin-coin.png": ((24, 24), (22, 22), COIN + " #82BB9D #ABE2B9"),
    "coin-v6-danger.png": ((20, 16), (18, 14), RED),
    "coin-v6-jackpot-banner.png": ((128, 34), (126, 32), BANNER),
}


def rgba(hex_color):
    return (*bytes.fromhex(hex_color[1:]), 255)


def ramp(colors):
    return tuple(map(rgba, colors.split()))


def trim(pixels):
    width, height = len(pixels[0]), len(pixels)
    step = max(1, min(width, height) // 250)
    x_count, y_count = Counter(), Counter()
    for y in range(0, height, step):
        row = pixels[y]
        for x in range(0, width, step):
            if row[x][3] >= 224:
                x_count[x] += 1
                y_count[y] += 1
    if not x_count:
        raise ValueError("The ImageGen original has no opaque foreground.")

    def extent(count, limit):
        threshold = max(1, max(count.values()) * 0.04)
        points = [x for x, population in count.items() if population >= threshold]
        return max(0, min(points) - step // 2), min(limit, max(points) + step)

    left, right = extent(x_count, width)
    top, bottom = extent(y_count, height)
    return [row[left:right] for row in pixels[top:bottom]]


def neighbor_colors(pixels, x, y):
    for dx, dy in NEIGHBORS:
        nx, ny = x + dx, y + dy
        if 0 <= ny < len(pixels) and 0 <= nx < len(pixels[0]):
            yield pixels[ny][nx]


def clean(pixels):
    # Merge isolated color pixels into the nearest neighboring cluster.
    for y, row in enumerate(pixels):
        for x, px in enumerate(row):
            if not px[3]:
                continue
            adjacent = Counter(p for p in neighbor_colors(pixels, x, y) if p[3])
            if px not in adjacent:
                row[x] = min(adjacent, default=CLEAR, key=lambda p: (
                    -adjacent[p], sum((a - b) ** 2 for a, b in zip(px, p))
                ))
    return pixels


def center(art, size, helpers):
    width, height = size
    result = helpers["blank"](width, height)
    helpers["paste"](
        result, art, (width - len(art[0])) // 2, (height - len(art)) // 2
    )
    return result


def icon(pixels, cell, target, colors, helpers):
    width, height = len(pixels[0]), len(pixels)
    scale = min(target[0] / width, target[1] / height)
    art = helpers["sample"](
        pixels, max(1, round(width * scale)), max(1, round(height * scale)), ramp(colors)
    )
    art = helpers["components"](art, largest=True)
    return center(clean(art), cell, helpers)


def repeat_strip(pixels, positions):
    value = Counter(pixels[y][x] for x, y in positions).most_common(1)[0][0]
    for x, y in positions:
        pixels[y][x] = value


def frame(pixels, spec, mask, helpers):
    (width, height), corner, colors, matte, _ = spec
    matte = rgba(matte)
    out = helpers["sample"](pixels, width, height, ramp(colors))
    for y in range(height):
        for x in range(width):
            inside = corner <= x < width - corner and corner <= y < height - corner
            if inside:
                out[y][x] = matte
            elif mask and not mask[y][x][3]:
                out[y][x] = CLEAR
            elif mask and not out[y][x][3]:
                out[y][x] = rgba(colors.split()[0])
    for y in (*range(corner), *range(height - corner, height)):
        repeat_strip(out, [(x, y) for x in range(corner, width - corner)])
    for x in (*range(corner), *range(width - corner, width)):
        repeat_strip(out, [(x, y) for y in range(corner, height - corner)])
    return clean(out)


def preserve_jackpot_fittings(source, frame_pixels):
    # The generated mint inlays average to one pixel each during minification.
    # Register each source cluster as a 2×2 group so it survives palette cleanup.
    height, width = len(source), len(source[0])
    out_h, out_w = len(frame_pixels), len(frame_pixels[0])
    for right in (False, True):
        for bottom in (False, True):
            x_start, x_end = (width * 7 // 8, width) if right else (0, width // 8)
            y_start, y_end = (height * 2 // 3, height) if bottom else (0, height // 3)
            mint = [
                (x, y)
                for y in range(y_start, y_end, 3)
                for x in range(x_start, x_end, 3)
                if (p := source[y][x])[3] >= 224 and 45 < p[0] < p[1] * 0.83 and p[1] > 110
            ]
            if mint:
                x0 = round(sum(x for x, _ in mint) * out_w / (len(mint) * width)) - 1
                y0 = round(sum(y for _, y in mint) * out_h / (len(mint) * height)) - 1
                for row in frame_pixels[y0:y0 + 2]:
                    row[x0:x0 + 2] = [rgba("#82BB9D")] * 2
    bright, gold = rgba("#F8DE8B"), rgba("#FDC749")
    for y in range(3):
        frame_pixels[y] = [bright if px == gold else px for px in frame_pixels[y]]
    return clean(frame_pixels)


def compose_frames(frames, helpers):
    width, height = len(frames[0][0]), len(frames[0])
    strip = helpers["blank"](width * len(frames), height)
    for i, pose in enumerate(frames):
        helpers["paste"](strip, pose, width * i, 0)
    return strip


def spin(pixels, size, helpers):
    art = icon(pixels, (size - 2, size - 2), (size - 2, size - 2), COIN, helpers)
    full = size - 2
    oblique = round(full * 0.72)
    edge = max(2, round(full * 0.18))
    widths = (full, oblique, edge, oblique, full, oblique, edge, oblique)
    frames = []
    for i, width in enumerate(widths):
        reverse = 3 <= i <= 6
        face = [list(reversed(row)) for row in art] if reverse else art
        pose = [[row[(2 * x + 1) * full // (2 * width)] for x in range(width)] for row in face]
        frames.append(center(clean(pose), (size, size), helpers))
    return compose_frames(frames, helpers)


def stop(pixels, reel, helpers):
    frames = []
    for size in (0, 4, 7, 9, 5, 0):
        pose = center(reel, (44, 40), helpers)
        if size:
            glint = icon(pixels, (size, size), (size, size), "#CFA24C #FDC749 #F8DE8B #F6EEDC", helpers)
            helpers["paste"](pose, glint, 32 - size // 2, 11 - size // 2)
        frames.append(clean(pose))
    return compose_frames(frames, helpers)


def describe(name, pixels, frame_size=None, fps=0, loop=False, corner=None, text_area=None):
    size = [len(pixels[0]), len(pixels)]
    frame_size = frame_size or size
    return {
        "file": name, "size": size, "slice_corner": corner,
        "frames": size[0] // frame_size[0], "frame_size": list(frame_size),
        "fps": fps, "loop": loop, "text_area": text_area,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="Generation index or delivered manifest")
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--out-root", required=True, type=Path)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()

    import sys
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(args.repo / "run-test"))
    helpers = run_path(str(args.repo / "docs/art-review/process-world-v4.py"))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    generation = manifest["generation"]
    output = args.out_root / ASSET_DIR
    out_manifest = output / "manifest-coin-v6.json"
    for name in (*generation, out_manifest.name):
        if (output / name).exists():
            raise FileExistsError(output / name)
    output.mkdir(parents=True, exist_ok=True)

    def load(name):
        source_info = generation[name]
        source = args.source_dir / source_info["original_file"]
        digest = sha256(source.read_bytes()).hexdigest()
        if source_info.get("sha256", digest) != digest:
            raise ValueError(f"Original SHA-256 changed: {source}")
        source_info["sha256"] = digest
        return trim(helpers["read_png"](source)[2])

    assets = {}
    images = {}

    def add(name, pixels, **kwargs):
        images[name] = pixels
        assets[name] = describe(name, pixels, **kwargs)

    for name, (size, target, colors) in ICONS.items():
        pixels = icon(load(name), size, target, colors, helpers)
        text_area = [31, 11, 66, 11] if name == "coin-v6-jackpot-banner.png" else None
        if text_area:
            x0, y0, w, h = text_area
            for row in pixels[y0:y0 + h]:
                row[x0:x0 + w] = [rgba("#014346")] * w
        add(name, pixels, text_area=text_area)

    for name, spec in UI.items():
        (w, h), corner, _, _, mask_name = spec
        original = load(name)
        pixels = frame(original, spec, images.get(mask_name), helpers)
        if name == "bonus-v6-box-jackpot.png":
            pixels = preserve_jackpot_fittings(original, pixels)
        add(name, pixels, corner=corner, text_area=[corner + 1, corner, w - 2 * corner - 2, h - 2 * corner])

    for name, size in (("coin-v6-spin.png", 12), ("coin-v6-spin-big.png", 24)):
        add(name, spin(load(name), size, helpers), frame_size=(size, size), fps=16, loop=True)
    name = "coin-v6-reel-stop.png"
    add(name, stop(load(name), images["coin-v6-reel.png"], helpers), frame_size=(44, 40), fps=16)

    manifest["assets"] = [assets[name] for name in generation]
    for name, pixels in images.items():
        meta = assets[name]
        helpers["write_png"](output / name, *meta["size"], pixels)
        print(f"{name} {meta['size'][0]}x{meta['size'][1]}")
    with out_manifest.open("x", encoding="utf-8-sig") as stream:
        json.dump(manifest, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
