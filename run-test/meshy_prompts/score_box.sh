#!/usr/bin/env bash
# 점수 상자·불꽃 리소스 생성 지시(Meshy). 아트는 Meshy 상위 모델이 만들고, 이 스크립트는 지시만 한다.
# 사용: bash run-test/meshy_prompts/score_box.sh [출력 폴더]
set -u
OUT="${1:-meshy_output/scorebox-$(date +%Y%m%d)}"
REF="run-test/assets/yut-card-back.png"   # 전체 아트 스타일 기준(덱 뒷면)
MODEL="gpt-image-2-5-sunburst"
mkdir -p "$OUT"
STYLE="Match the color palette of the reference image (deep teal, mint, gold, warm orange, dark navy). Clean flat 2D game UI art like a polished mobile card game: smooth vector-like shapes, absolutely no outlines, no stray lines, no noise, no texture, no gradients except one soft inner tone, crisp edges. No text, no numbers."
gen() {
  meshy image-to-image create --ai-model "$MODEL" --reference-image-urls "$REF" \
    --aspect-ratio "$2" --remove-background "$3" --prompt "$4 $STYLE" \
    -o "$OUT/$1" --format json --no-update-check > "$OUT/$1.json" 2>&1 &
}
gen flame-mint 16:9 true "A single wide stylized fire made of a few large smooth rounded flame tongues of different heights, taller in the middle, soft rounded tips, perfectly flat straight bottom edge spanning the whole width so it can sit on top of a box. Exactly two flat tones: saturated mint green outer flame and a pale mint inner core. Isolated on a pure solid white background, no shadow, no smoke."
gen flame-gold 16:9 true "A single wide stylized fire made of a few large smooth rounded flame tongues of different heights, taller in the middle, soft rounded tips, perfectly flat straight bottom edge spanning the whole width so it can sit on top of a box. Exactly two flat tones: warm golden orange outer flame and a pale yellow inner core. Isolated on a pure solid white background, no shadow, no smoke."
[ "${ONLY_FLAMES:-0}" = 1 ] || gen box-teal 3:2 true "A single rounded-rectangle score plate seen straight from the front, solid flat deep teal body, the top quarter is a lighter mint band that blends upward, softly rounded corners, slight darker bottom edge for depth, empty face."
[ "${ONLY_FLAMES:-0}" = 1 ] || gen box-orange 3:2 true "A single rounded-rectangle score plate seen straight from the front, solid flat warm orange body, the top quarter is a lighter golden band that blends upward, softly rounded corners, slight darker bottom edge for depth, empty face."
wait
for f in "$OUT"/*.json; do echo "$f $(grep -o '"ok": *[a-z]*' "$f" | head -1)"; done
