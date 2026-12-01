#!/usr/bin/env bash
# 적·말 아이콘 생성 지시(Meshy). 덱 뒷면 픽셀 스타일을 따른다. 결과는 pixelize 후처리로 격자를 정리한다.
# 사용: bash run-test/meshy_prompts/icons.sh [출력 폴더]
set -u
OUT="${1:-meshy_output/icons-$(date +%Y%m%d)}"
REF="run-test/assets/yut-card-back.png"
MODEL="nano-banana-pro"
mkdir -p "$OUT"
STYLE="Use the reference image as the strict style guide: same chunky crisp pixel art with large clear pixels, same limited palette (deep teal, mint, gold, warm orange, cream, dark navy), bold readable silhouette with a dark outline, centered single character, plain flat background, no text, no letters, no numbers, no extra objects."
gen() {
  meshy image-to-image create --ai-model "$MODEL" --reference-image-urls "$REF" \
    --aspect-ratio 1:1 --remove-background true --prompt "$2 $STYLE" \
    -o "$OUT/$1" --format json --no-update-check > "$OUT/$1.json" 2>&1 &
}
gen enemy-goblin "Front-facing bust portrait of a Korean dokkaebi goblin: one short horn, wide grin, holding a spiked wooden club over its shoulder, mint-green skin."
gen enemy-tiger "Front-facing bust portrait of a fierce Korean folk-painting tiger guardian: orange fur with dark stripes, wide eyes, small gold collar."
gen enemy-reaper "Front-facing bust portrait of a Korean jeoseung-saja grim reaper: pale face, tall black gat hat, dark navy robe, faint glowing mint eyes."
gen enemy-scout "Front-facing bust portrait of a small Korean mountain bandit scout: teal headband, cream cloth mask, short spear."
gen piece-pawn "A single round yut board game token seen from the front: gold rim, teal center with a simple horse head emblem in cream."
gen icon-lock "A small closed brass padlock with a teal tassel knot, centered."
wait
for f in "$OUT"/*.json; do echo "$f $(grep -o '"ok": *[a-z]*' "$f" | head -1)"; done
