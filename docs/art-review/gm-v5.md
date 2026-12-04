# 윷토체스 게임마스터 v5 시안

[비교 리뷰 시트](gm-v5-sheet.png)에서 v4는 왼쪽, v5는 오른쪽에 있습니다. 각 동작은 F0부터 왼쪽에서 오른쪽으로 읽습니다.

크림색 각시탈의 눈매와 붉은 볼점을 남기고 비대칭 미소를 넣었습니다. 청록·적색 광대 모자, 금색 방울, 가슴의 붉은 다이아몬드로 카드 조커 모티프를 표현했습니다. 넓은 어깨와 손, 목이 보이는 한복 옷깃으로 남성 게임마스터를 구성했습니다.

## 납품 파일

| 파일 | 규격 | 프레임에서 볼 동작 |
| --- | --- | --- |
| [gm-v5-idle.png](../detailed-design/assets/pixel-v2/gm-v5-idle.png) | 192×48 · 4프레임 루프 | 손을 모은 채 호흡 |
| [gm-v5-talk.png](../detailed-design/assets/pixel-v2/gm-v5-talk.png) | 192×48 · 4프레임 루프 | 닫힌 입 → 작은 벌림 → 큰 벌림 → 닫힌 입 |
| [gm-v5-laugh.png](../detailed-design/assets/pixel-v2/gm-v5-laugh.png) | 192×48 · 4프레임 루프 | 턱에 손을 대고 고개를 들어 웃음 |
| [gm-v5-warning.png](../detailed-design/assets/pixel-v2/gm-v5-warning.png) | 192×48 · 4프레임 루프 | 검지를 들어 경고 |
| [gm-v5-tile-adjust.png](../detailed-design/assets/pixel-v2/gm-v5-tile-adjust.png) | 288×48 · 6프레임 1회 | 사각 타일을 돌린 뒤 바뀐 문양 제시 |
| [gm-v5-piece-control.png](../detailed-design/assets/pixel-v2/gm-v5-piece-control.png) | 288×48 · 6프레임 1회 | 금색 말을 들어 옮겨 제시 |
| [gm-v5-pair-seal.png](../detailed-design/assets/pixel-v2/gm-v5-pair-seal.png) | 288×48 · 6프레임 1회 | 카드 두 장을 붉은 띠와 자물쇠로 봉인 |
| [gm-v5-icon.png](../detailed-design/assets/pixel-v2/gm-v5-icon.png) | 16×16 · 정지 | 알림 띠 얼굴 |
| [gm-v5-mask-badge.png](../detailed-design/assets/pixel-v2/gm-v5-mask-badge.png) | 24×24 · 정지 | 금색 마름모 테두리의 탈 배지 |

아바타는 48×48 가로 스트립입니다. 첫 행을 y=0으로 세며 각 프레임의 마지막 불투명 행을 y=47에 맞췄습니다. v4 속도인 6fps를 사용합니다. 아바타 비교는 3배 nearest로, 하단 아이콘과 배지는 4배 nearest로 확대했습니다. 게임 화면 표시 배율은 3~4배입니다.

PNG는 [프로젝트 팔레트](../detailed-design/assets/pixel-v2/palette.json)의 색과 이진 알파(0/255)를 사용합니다. 파일별 프레임, 재생 속도, 바닥선은 [매니페스트](../detailed-design/assets/pixel-v2/manifest-gm-v5.json)에 있습니다. 게임 연동 시 말풍선, 패널, 이벤트 아이콘은 기존 v4 리소스를 사용합니다. 리뷰의 v4 알림 얼굴에는 기존 16×16 `gm-icon.png`를 배치했습니다.

## 사용자 검토

- 캐릭터 인상은 현재 균형 유지, 각시탈 강조, 카드 조커 강조 중에서 고를 수 있습니다.
- 말하기·웃음·경고는 현재 동작 폭 유지 또는 원하는 동작만 더 크게 수정하는 방향을 고를 수 있습니다.
- 게임 실행과 실제 재생 확인은 사용자 검토 범위입니다.

## 제작 정보

내장 ImageGen으로 아바타 아틀라스와 아이콘 원본 두 장을 생성했습니다. 아틀라스 참조는 v4 원본과 [윷 카드 뒷면](../../run-test/assets/yut-card-back.png)이며, 아이콘은 v5 아틀라스의 얼굴을 참조했습니다. [후처리 스크립트](process-gm-v5.py)는 원본을 자르고, 팔레트 양자화와 알파 정리를 적용한 뒤 프레임을 정렬합니다. Python과 Pillow가 필요하며 리뷰 시트 글꼴은 Windows의 맑은 고딕을 사용합니다.

이 PC의 ImageGen 원본은 `.codex/generated_images/01a241a7-791e-74b0-a88d-3d64ef8d0e4f/`에 있습니다. 후처리 스크립트에는 아래 순서로 원본 경로를 전달합니다. 별도 출력 폴더에는 `--output-root`를 사용합니다.

1. 아바타 아틀라스 `exec-a7d2d535-b1c3-48de-959b-390c89b96a2e.png`
2. 알림 아이콘 `exec-3d3a0f86-a4dd-402d-9731-3fe34fd01ca7.png`
3. 탈 배지 `exec-f9cb788f-486d-4a13-a76c-4dde9b226bf0.png`

<details>
<summary>ImageGen 프롬프트</summary>

**아바타 아틀라스**

```text
Use case: stylized-concept. Create ONE production pixel-art source atlas for an original Korean Yutochess game master. Reference 1 is the actual prior atlas: copy its flat waist-up framing, bold pixel shapes and grid structure, redesign the identity. Reference 2 is the game's teal and gold lacquer card back, for color and prop style.

Portrait canvas with true transparency. EXACTLY 6 equally spaced columns by 7 equally spaced rows, 42 contained waist-up sprites. Center EVERY character within its cell, maintain a consistent scale and align all torso bottoms near the same baseline of each row. Each sprite isolated from every neighbor by transparent gutters (roughly 12% cell width and 8% cell height). Use canvas edges as the regular grid extents. Draw only the sprites. No guides, text, numbers, boxes, scenery, gradients, glow, noise, dithering or soft edges. Broad readable pixel clusters, chunky stepped contours, as though painted at 48x48 pixels then upscaled nearest-neighbor.

Same adult male Korean masked dealer in every cell. Wide squared shoulders, thick visible neck, broad hands, waist-up male silhouette. His removable cream-painted traditional Gaksital wooden face mask has clean narrow almond eye slits, vermilion round cheek dots, a small tapered chin, and a deliberately carved, off-center mischievous grin. For animation his lower mask jaw is subtly articulated. Keep the distinctive Gaksital forehead and cheeks visible. Use a compact asymmetric two-prong card jester cap with two little gold bells, one lacquer teal prong and one rust-red prong, over the mask. Small red diamond on his dark teal jeogori chest. Jeogori has ivory crossed lapel and jade cuffs, with a short two-point jester collar over the shoulders. Vibe: a sly theatrical card dealer. Original design. The cap, face, clothing and chest diamond are recognizable and consistent in all images. Palette only: #0E101A #181E2E #22304A #014346 #02464A #215950 #447058 #82BB9D #ABE2B9 #F6EEDC #7A5A2A #CFA24C #FDC749 #E85C34 #962828 #787F96.

Row 1 idle: six subtle breathing poses, hands folded and resting, mostly steady face and shape.
Row 2 talk: visible jaw articulation. Columns 1–4 closed grin, small dark opening, wide dark opening, half closed respectively. Low hand gestures, don't obscure the mouth. Columns 5–6 settle.
Row 3 laugh: columns 1–4 sly grin, raised shoulders and widening grin, head tipped back with wide open laugh, return toward grin. Columns 5–6 settle.
Row 4 warning: columns 1–4 firm head and stern mask eyes with a lifted index finger, small anticipation, assertive pulse, settle. Columns 5–6 hold.
Row 5 tile adjust, six steps: reach, show a square lacquer board tile, rotate it, show it diamond orientation, show changed gold diamond symbol on the flat tile, hold it. Tile is distinct from cards.
Row 6 piece control, six steps: reach, reveal a gold game pawn on palm, pinch the pawn, raise the pawn, place it lower onto palm, present it.
Row 7 pair seal, six steps: show two separate emerald playing cards, bring cards together, slide a red band around both cards, introduce a gold padlock, snap padlock shut across both, hold sealed pair.
Check regular cell spacing and large transparent gaps. Retain all silhouettes, caps, and hands inside their cells.
```

**알림 아이콘**

```text
One small transparent pixel-art notification head icon, built for a logical 16x16 pixel grid, enlarged with clean nearest-neighbor squares. Base the design on the first game-master head in the supplied atlas. One head only, centered and cut at the jaw, no neck or torso, no badge frame. A Korean Gaksital mask, flat ivory with angular dark eye slits, vermilion cheek dot, small crooked grin, two compact jester cap points, teal on the left and rust red on the right, with two single gold pixels for bells. Use broad, distinct clusters and an uninterrupted dark navy silhouette outline. No glints, type, texture, shadow, gradient, anti-aliasing, object border, or extra ornaments. True transparent background. Fill about 80% of the square. Use only the original atlas colors.
```

**탈 배지**

```text
One square transparent pixel-art mask badge for the same adult male Korean Gaksital card jester in the supplied sprite atlas. Logical 24x24 pixel grid, enlarged nearest-neighbor. One ivory wooden mask with the first head's narrowed dark eyes, cheek paint and crooked carved grin, compact teal and rust split cap and gold bells. Put the head in a simple dark teal lacquer diamond edged in gold like a traditional playing card suit. The background outside the diamond is completely transparent. Keep the front readable in 24x24 pixels by using large flat clusters, single dark outlines and bold contrasting color. Fill about 85% of the square. No type, portrait bust, full body, texture, soft shade, glow, dithering or fancy border work. Use only the original atlas colors.
```

</details>
