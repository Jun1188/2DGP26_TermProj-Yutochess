"""Prepare the ImageGen v6 atlas and icons using the v5 sprite layout."""

import argparse
import json
import os
from pathlib import Path
from runpy import run_path

from PIL import Image, ImageDraw, ImageFont


HERE = Path(__file__).resolve().parent
V5 = run_path(str(HERE / "process-gm-v5.py"))
ROOT = V5["ROOT"]
ASSETS = V5["ASSETS"]
REVIEW = V5["REVIEW"]


def make_review(strips, icons):
    sheet = V5["make_review"](strips, icons)
    # Reuse the v5 sprite and icon panels at their original nearest scale.
    with Image.open(HERE / "gm-v5-sheet.png") as previous:
        sheet.paste(previous.crop((970, 124, 1868, 1645)), (24, 124))

    draw = ImageDraw.Draw(sheet)
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    font = ImageFont.truetype(str(fonts / "malgunbd.ttf"), 17)
    draw.rectangle((24, 88, 1867, 123), fill="#0E101A")
    draw.text((32, 91), "v5 · 각시탈 카드 조커", fill="#F6EEDC", font=font)
    draw.text((978, 91), "v6 · 하회탈 카드 게임마스터", fill="#F6EEDC", font=font)
    return sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("atlas", "icon", "badge"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    args = parser.parse_args()

    palette_spec = json.loads((ROOT / ASSETS / "palette.json").read_text(encoding="utf-8-sig"))
    palette = Image.new("P", (1, 1))
    palette.putpalette(b"".join(bytes.fromhex(color[1:]) for color in palette_spec["colors"]))
    strips = V5["make_animations"](V5["read_rgba"](args.atlas), palette)
    icons = (V5["make_icon"](args.icon, 16, palette), V5["make_icon"](args.badge, 24, palette))

    # The v6 sprites keep the same frame selection, size, playback and baseline as v5.
    manifest = json.loads((ROOT / ASSETS / "manifest-gm-v5.json").read_text(encoding="utf-8-sig"))
    manifest["version"] = "gm-v6"
    manifest["palette_name"] = palette_spec["name"]
    for resource in manifest["resources"]:
        resource["file"] = resource["file"].replace("gm-v5-", "gm-v6-")

    sprites = {**strips, "icon": icons[0], "mask-badge": icons[1]}
    pngs = {args.output_root / ASSETS / f"gm-v6-{name}.png": sprite for name, sprite in sprites.items()}
    pngs[args.output_root / REVIEW / "gm-v6-sheet.png"] = make_review(strips, icons)
    manifest_path = args.output_root / ASSETS / "manifest-gm-v6.json"

    for path in [*pngs, manifest_path]:
        if path.exists():
            raise FileExistsError(path)
        path.parent.mkdir(parents=True, exist_ok=True)

    for path, image in pngs.items():
        with path.open("xb") as output:
            image.save(output, format="PNG")
    with manifest_path.open("x", encoding="utf-8-sig") as output:
        json.dump(manifest, output, ensure_ascii=False, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
