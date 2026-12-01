#!/usr/bin/env bash
# 야추식 플레이 HUD 리소스 생성 지시(Meshy): 멍석 트레이, 둥근 던지기 버튼, 오른쪽 HUD 판.
# 사용: bash run-test/meshy_prompts/play_hud.sh [출력 폴더]
set -u
OUT="${1:-meshy_output/playhud-$(date +%Y%m%d)}"
REF="run-test/assets/yut-card-back.png"   # 전체 아트 스타일 기준(덱 뒷면)
MODEL="gpt-image-2-5-sunburst"
mkdir -p "$OUT"
STYLE="Match the color palette and Korean knot motifs of the reference image (deep teal, mint, gold, warm orange, dark navy). Clean polished 2D game UI art: smooth shapes, no stray lines, no noise, no grain, no text, no numbers, seen straight from the front."
gen() {
  meshy image-to-image create --ai-model "$MODEL" --reference-image-urls "$REF" \
    --aspect-ratio "$2" --remove-background "$3" --prompt "$4 $STYLE" \
    -o "$OUT/$1" --format json --no-update-check > "$OUT/$1.json" 2>&1 &
}
gen tray-mat 3:2 true "A wide shallow tray where four yut sticks are placed: a woven straw mat (Korean meongseok) surface with a clean simple weave in muted warm tan and teal, framed by a thin dark teal rim with small gold knot ornaments at the four corners, empty surface."
gen btn-throw 1:1 true "A big round arcade push button for throwing: glossy warm orange dome with a soft gold ring and a dark teal base ring, empty face, single object."
gen btn-throw-off 1:1 true "The same big round arcade push button but disabled: muted dark slate dome with a dim teal ring, empty face, single object."
gen hud-plate 9:16 true "A tall vertical HUD side panel: flat dark navy body with a thin gold border and small knot ornaments only at the four corners, inner area completely plain and empty, softly rounded corners."
wait
for f in "$OUT"/*.json; do echo "$f $(grep -o '"ok": *[a-z]*' "$f" | head -1)"; done
