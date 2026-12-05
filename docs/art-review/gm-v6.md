# 윷토체스 게임마스터 v6 시안

[비교 리뷰 시트](gm-v6-sheet.png)의 왼쪽은 v5 각시탈, 오른쪽은 v6 하회탈입니다. 각 행은 F0부터 왼쪽에서 오른쪽으로 읽습니다.

v6은 초승달 눈과 분리된 나무 턱을 가진 하회 양반탈을 씁니다. 짧게 넘긴 머리, 넓은 어깨, 드러난 목과 손으로 남성 게임마스터를 표현했습니다. 비대칭 미소와 저고리의 작은 붉은 카드 문양으로 조커 모티프를 남겼습니다. 말하기에서는 턱이 내려가 입이 벌어졌다 다시 닫힙니다.

## 파일

| 파일 | 규격 | 동작 |
| --- | --- | --- |
| [gm-v6-idle.png](../detailed-design/assets/pixel-v2/gm-v6-idle.png) | 192×48 · 4프레임 루프 | 손을 모은 대기 |
| [gm-v6-talk.png](../detailed-design/assets/pixel-v2/gm-v6-talk.png) | 192×48 · 4프레임 루프 | 닫힌 입 → 작은 벌림 → 큰 벌림 → 닫힌 입 |
| [gm-v6-laugh.png](../detailed-design/assets/pixel-v2/gm-v6-laugh.png) | 192×48 · 4프레임 루프 | 턱에 손을 대고 고개를 들어 웃음 |
| [gm-v6-warning.png](../detailed-design/assets/pixel-v2/gm-v6-warning.png) | 192×48 · 4프레임 루프 | 검지를 들어 경고 |
| [gm-v6-tile-adjust.png](../detailed-design/assets/pixel-v2/gm-v6-tile-adjust.png) | 288×48 · 6프레임 1회 | 타일을 돌려 바뀐 문양을 보여 줌 |
| [gm-v6-piece-control.png](../detailed-design/assets/pixel-v2/gm-v6-piece-control.png) | 288×48 · 6프레임 1회 | 금색 말을 들어 옮김 |
| [gm-v6-pair-seal.png](../detailed-design/assets/pixel-v2/gm-v6-pair-seal.png) | 288×48 · 6프레임 1회 | 카드 두 장을 붉은 띠와 자물쇠로 봉인 |
| [gm-v6-icon.png](../detailed-design/assets/pixel-v2/gm-v6-icon.png) | 16×16 · 정지 | 알림 띠 얼굴 |
| [gm-v6-mask-badge.png](../detailed-design/assets/pixel-v2/gm-v6-mask-badge.png) | 24×24 · 정지 | 금색 마름모에 담은 하회탈 |

아바타는 48×48 프레임을 가로로 배열합니다. 6fps로 재생하며 각 프레임의 마지막 불투명 행은 y=47입니다. 화면 권장 배율은 nearest 3~4배입니다. 리뷰 시트는 아바타를 3배, 아이콘과 배지를 4배 확대합니다.

아바타와 아이콘 PNG는 [프로젝트 팔레트](../detailed-design/assets/pixel-v2/palette.json)와 이진 알파(0/255)를 사용합니다. [매니페스트](../detailed-design/assets/pixel-v2/manifest-gm-v6.json)는 UTF-8 BOM으로 저장했습니다. 게임에서 사용하는 말풍선·패널·이벤트 아이콘은 v4 리소스를 참조합니다.

## 사용자 검토

- 하회탈 인상은 현재 표정 유지와 초승달 눈·나무턱 강조 중 어느 쪽이 좋은가요?
- 말하기의 턱은 현재 열림 폭을 유지할까요, 가장 크게 열리는 F2를 더 벌릴까요?
- 카드 모티프는 가슴의 작은 마름모를 유지할까요, 의상에서 빼고 카드 소품에만 남길까요?

게임에서의 재생 확인은 사용자가 진행합니다. 비교 시트에서 F0~F3의 턱 움직임과 16×16 알림 얼굴을 먼저 볼 수 있습니다.

## 제작

내장 ImageGen으로 아바타 아틀라스, 알림 아이콘, 탈 배지 원본을 생성했습니다. 아틀라스는 v5 원본의 자세와 소품 흐름, v4 시트의 구성, [윷 카드 뒷면](../../run-test/assets/yut-card-back.png)의 청록·금색 스타일을 참조했습니다. [후처리 스크립트](process-gm-v6.py)는 v5의 자르기·축소·양자화·알파 정리와 프레임 정렬을 재사용합니다. 기존 파일과 같은 경로에 저장하려 하면 중단합니다.

이 PC의 ImageGen 원본은 `.codex/generated_images/01a24522-7759-7230-a732-2106b7858a6b/`에 있습니다. 후처리에는 Python과 Pillow가 필요합니다. 스크립트에 아틀라스, 아이콘, 배지 순으로 원본 경로를 전달합니다. 다시 생성할 때는 `--output-root`에 별도 폴더를 지정합니다.

1. 아바타 아틀라스 `exec-9ef36b61-46b2-4830-b082-46e5301ff2d2.png`
2. 알림 아이콘 `exec-2f0d9b4a-2660-46eb-9fca-e5e02fa721d5.png`
3. 탈 배지 `exec-63b02700-43db-4dff-bb81-fd34a39ac5e4.png`

<details>
<summary>ImageGen 프롬프트</summary>

**아바타 아틀라스**

```text
Edit reference 1, the v5 original 2D sprite atlas, into the next v6 sprite atlas for the same original Korean Yutochess game master. Reference 2 (card back) is palette and prop material reference only. Keep the exact 6 columns by 7 rows and original order, positions, body scale, hand poses, crop at waist, and teal/gold prop choreography. Give each pose clear transparent gutters and fully contained hands. Use true transparent background across the whole canvas, no background plate, yet all material inside the sprite opaque.

Replace the mask and all headwear in EVERY cell. An adult Korean man with broad squared shoulders, visible strong neck and hands. Bare dark swept-back hair, held close to the head, low unobtrusive knot if seen, no hat at all, no prongs, no bells, no cheek paint. The new mask is a recognizable Korean Hahoe Yangban-style carved wooden mask: weathered warm brown lacquer, generous cheekbones tapering toward a prominent hooked nose, arched eyebrows, two thick, symmetrical, upward-arched crescent cutout eyes in a smiling squint and an asymmetrically curled carved smile. Lower jaw is a separate hinged WOODEN plate, with a clear black seam from cheek to cheek under the upper mask and visible wood below. Keep the warm brown wood and deep red-brown shadows; use gold-brown highlights only on the nose and cheek ridges. The mouth is dark wood separation, no white human teeth and no lip paint. Don’t keep the v5 pale porcelain face shape. The nose and cheeks of the upper mask stay fixed during speech while the separate wooden jaw drops and rises. Keep face large enough for the eyebrows, eyes and jaw to read at 48 pixels. Design him as an original theatrical card trickster. Playful and eerie carved smile, only one restrained brick-red playing-card diamond stitched on chest. Replace ornate shoulder trim and jester collar with simple solid deep teal jeogori, ivory crossed lapel, jade cuffs. No visual resemblance to any existing film, comics or game character.

Row 1: folded hands and restrained breathing across the first four columns. Row 2: use jaw motion, columns 1 through 4 closed crooked grin, small opening, wide opening with a lowered wooden jaw, half closed. Hands below mask. Keep upper mask and head scale steady. Row 3: first four poses build from grin to tipped head and clearly open wooden jaw then return. Row 4: first four poses raise and hold a finger for warning. Rows 5–7 all six poses, follow reference action order: rotate a square lacquer board tile, lift a gold pawn, bring two emerald cards together and seal them with red band and gold lock. Spare columns 5–6 of first four rows may hold the last pose. Frames must remain isolated. Maintain clear prop shapes and readable poses; use broad stair-stepped pixel clusters as from smooth nearest-neighbor enlargement of a 48x48 atlas, avoid fine lines, texture, blur, dithering, glow, or labels. Palette: #0E101A #181E2E #22304A #014346 #02464A #215950 #447058 #82BB9D #ABE2B9 #F6EEDC #7A5A2A #CFA24C #FDC749 #E85C34 #962828 #787F96.
```

**알림 아이콘**

```text
Use case: stylized-concept. Generate one transparent pixel-art notification icon of the top-left game master's head in the supplied v6 Yutochess sprite atlas. Match this v6 original adult male Korean Hahoe Yangban design and warm wood palette. Isolate only the head from the top of the dark swept-back black hair to the bottom of the separate wooden jaw. Broad readable crescent-shaped closed smiling eyes, a carved protruding nose, a mischievous slightly crooked dark smile line and separate wooden jaw. Ear/head silhouette compact. Flat warm brown wood and just one ocher tone for the highlights; near-black thick eye slits and outer pixels. No neck, clothing, accessories, hat, bells, makeup, teeth or border. Genuine transparent backdrop outside the head. Logical 16 by 16 pixel canvas enlarged with hard-edged nearest-neighbor grid; head is centered with one logical pixel margin all round. Use exceptionally large flat color clusters, no texture, AA, glow, gradients, letters, thin lines, noise or dither. Relevant palette #0E101A #181E2E #7A5A2A #CFA24C #FDC749 #962828, match atlas.
```

**탈 배지**

```text
Use case: stylized-concept. Generate one transparent pixel-art mask badge representing the original adult male Korean Hahoe Yangban card dealer game master in the reference atlas. Draw the separate mask itself centered frontally, warm wood top mask with a protruding carved nose and broad, upward arch crescent eye cutouts and a subtly crooked playful smile with a second carved jaw plate divided by a clearly visible dark seam. Warm golden-brown wood highlights over brown, no makeup and no headwear. Place the mask inside a simple single large gold diamond outline enclosing a thoroughly dark teal flat lacquer field, suggest a playing card diamond. Leave clean transparent area outside the diamond and make the complete diamond centered, fills about 90% of frame without cropping. No shoulders/torso, no ribbons, no bells, no text and no pixel noise. Logical 24x24 pixel canvas, enlarged as crisp nearest-neighbor pixel art with big flat color clusters and chunky stepped edges. Match source project colors #0E101A #181E2E #014346 #215950 #7A5A2A #CFA24C #FDC749 #962828.
```

</details>
