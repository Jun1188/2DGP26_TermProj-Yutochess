# 윷토체스 게임마스터 v7 시안

[비교 시트](gm-v7-sheet.png)의 왼쪽은 v6, 오른쪽은 v7이다. 프레임은 F0부터 왼쪽에서 오른쪽으로 읽는다. 아바타는 3배, 알림 얼굴과 탈 배지는 4배 nearest로 확대했다.

v7은 v6의 하회 양반탈과 짧은 머리, 초승달 눈, 비대칭 미소, 분리된 나무 턱을 바탕으로 한다. 남성 한복의 교차 깃과 넓은 어깨를 아이보리와 회색 음영으로 표현했다. 기존 허리 위 구도에서 흰 저고리와 두루마기 느낌을 볼 수 있다. 페어 봉인 F0·F1의 손에 든 카드에는 붉은 마름모가 있고, F2부터 붉은 봉인 띠가 나타난다.

## 파일과 규격

| 파일 | 크기 | 재생 |
| --- | --- | --- |
| [gm-v7-idle.png](../detailed-design/assets/pixel-v2/gm-v7-idle.png) | 192×48 | 4프레임 루프 |
| [gm-v7-talk.png](../detailed-design/assets/pixel-v2/gm-v7-talk.png) | 192×48 | 4프레임 루프 |
| [gm-v7-laugh.png](../detailed-design/assets/pixel-v2/gm-v7-laugh.png) | 192×48 | 4프레임 루프 |
| [gm-v7-warning.png](../detailed-design/assets/pixel-v2/gm-v7-warning.png) | 192×48 | 4프레임 루프 |
| [gm-v7-tile-adjust.png](../detailed-design/assets/pixel-v2/gm-v7-tile-adjust.png) | 288×48 | 6프레임 1회 |
| [gm-v7-piece-control.png](../detailed-design/assets/pixel-v2/gm-v7-piece-control.png) | 288×48 | 6프레임 1회 |
| [gm-v7-pair-seal.png](../detailed-design/assets/pixel-v2/gm-v7-pair-seal.png) | 288×48 | 6프레임 1회 |
| [gm-v7-icon.png](../detailed-design/assets/pixel-v2/gm-v7-icon.png) | 16×16 | 정지 |
| [gm-v7-mask-badge.png](../detailed-design/assets/pixel-v2/gm-v7-mask-badge.png) | 24×24 | 정지 |

아바타는 48×48 프레임을 가로로 배열한다. 6fps, 바닥선 y=47, 화면 3~4배 nearest 규격을 쓴다. 모든 v7 PNG의 색은 [프로젝트 팔레트](../detailed-design/assets/pixel-v2/palette.json)에 속하고 알파는 0 또는 255다. 말풍선·패널·이벤트 아이콘은 v4 리소스를 사용한다. [매니페스트](../detailed-design/assets/pixel-v2/manifest-gm-v7.json)

## 고립 픽셀 측정

불투명 픽셀 가운데 상하좌우에 같은 색 이웃이 없는 픽셀을 셌다. 가로 스트립은 48×48 프레임마다 셈한 뒤 합산했다. [프레임별 수치](gm-v7-metrics.json)

| 파일 | v5 | v6 | v7 |
| --- | ---: | ---: | ---: |
| 대기 | 253 | 461 | 161 |
| 말하기 | 237 | 443 | 156 |
| 웃음 | 198 | 392 | 158 |
| 경고 | 221 | 412 | 138 |
| 칸 특성 조정 | 453 | 710 | 188 |
| 말 조종 | 303 | 566 | 174 |
| 페어 봉인 | 431 | 604 | 167 |
| 알림 얼굴 | 17 | 18 | 9 |
| 탈 배지 | 32 | 53 | 30 |

말하기는 F0 닫힘 → F1 작은 벌림 → F2 최대 벌림 → F3 닫힘 순서다. 각 프레임에서 x=19~32, y=22~27에 있는 어두운 입 픽셀은 v6과 위치가 일치한다.

## 검토 선택지

1. v7 시안 채택
2. 한복의 회색 음영 면적 조정
3. 손에 든 카드의 마름모 크기 조정

게임에서의 재생 확인은 사용자가 진행한다.

## 제작 원본과 후처리

내장 ImageGen에서 v6 원본으로 아틀라스·알림 얼굴·탈 배지를 편집했다. 페어 봉인 F0·F1의 카드 문양은 두 프레임을 잘라 별도로 편집했다. [윷 카드 뒷면](../../run-test/assets/yut-card-back.png)은 옻칠 소품의 색과 재질 기준으로 사용했다.

[후처리 스크립트](process-gm-v7.py)는 v6의 실루엣에 맞춰 프레임을 정렬하고, 눈과 입 주변을 v6 프레임에서 가져온다. 갈색·금갈색으로 나무 면을 정리한 뒤 고정 팔레트로 축소·양자화하고 고립색을 인접 면에 합친다. 깃과 카드 장식의 대각선 연결은 유지한다.

원본 네 장은 이 PC의 `%USERPROFILE%/.codex/generated_images/01a2452f-9c4b-71f0-ac97-7db762f378e0/`에 있다. Python과 Pillow로 재생성할 때 다음 순서로 경로를 전달하고 `--output-root`에 새 폴더를 지정한다.

1. 아틀라스 `exec-842f04e3-7118-48aa-aff9-1bfd7cc8f1e4.png`
2. 알림 얼굴 `exec-c62c1297-e06b-4bf6-8c82-19a98a5c1940.png`
3. 탈 배지 `exec-a022869c-96f7-4705-aa6d-e95c2e651131.png`
4. 페어 봉인 카드 `exec-956ff419-3d62-4172-aa91-a356bf2f72aa.png`
5. v6 정렬 기준 `%USERPROFILE%/.codex/generated_images/01a24522-7759-7230-a732-2106b7858a6b/exec-9ef36b61-46b2-4830-b082-46e5301ff2d2.png`

<details>
<summary>ImageGen 프롬프트</summary>

**아바타 아틀라스**

```text
Use case: precise-object-edit. Output the complete original Korean Yutochess game-master game sprite atlas. Edit image 1, the v6 6-column by 7-row transparent atlas. Image 2 is only a lacquer card prop reference. The highest priority is EXACT EDIT IN PLACE: preserve the framing of the whole sheet, 42 individual tiles, locations and size of each head, posture and model sheet consistency, shoulder/waist line in each frame, props, hands, cropping at waist, and the order and changes of each pose. The face is the very same Korean Hahoe Yangban wooden mask, same crescent laughing eyes, same asymmetric carved grin, same distinct separate WOODEN hinged lower jaw and same mouth opening frame by frame including row 2 columns 1/2/3/5. The head and dark swept-back close hair have the same shape. Keep the clothing change below the face, except for simplifying mottled shading everywhere to clean near-solid shapes. Keep each character within its cell with a transparent gutter. Lay out all 7 rows, exactly 6 columns, no text, no borders or grid. Use real transparency, not a colored backdrop. Do not add space around the whole sheet or crop any edge sprites. 
Change the teal robe on ALL 42 poses to one men's ivory-white Korean hanbok jeogori with plain crossed white collar and simple white outer durumagi over the body, boxy straight broad masculine shoulders, strong visible neck under the jaw, broad menswear sleeves with no ornamental trim. This is a waist-up sprite, so no visible trousers. White cloth looks mostly warm ivory #F6EEDC with only one grouped light cool grey shadow and small deep navy contour. Use big flat sculpted pixel clusters and clean 2–3 tones per material, hard stair step edges, flat wood ochre and dark brown mask, no woodgrain texture, antialiasing, surface noise, dithering, glints, or extra outlines. Remove every little red diamond from the chest or anywhere on the clothing; the cloth is plain. No hat, no bells. Restrained card-trickster motif: only on the pair-seal row, show a small brick-red diamond printed on the face of the handheld playing cards wherever their faces are visible; the ribbon around sealed cards remains red. Other props keep their original teal/gold lacquer tile and gold pawn. Match the original animation where row 1 breathes with folded hands, row 2 speaks with closed, a bit open, wide open, wide open, closed, rest; row 3 laughs; row 4 warns with index finger; row 5 rotates the square lacquer tile; row 6 lifts the golden pawn; row 7 brings two cards together and seals them with a band and golden lock. Use the visual economy of tightly clustered original handheld pixel art at 48x48 per avatar. Relevant colors #0E101A #181E2E #22304A #014346 #215950 #82BB9D #F6EEDC #7A5A2A #CFA24C #FDC749 #962828 #787F96.
```

**알림 얼굴**

```text
Use case: identity-preserve. Edit the supplied v6 pixel-art game notification icon into a high legibility 16x16 logical-pixel version for the same original Yutochess game master. Use the supplied head as the shape reference: same compact swept-back black hair, Hahoe Yangban brown wooden half crescent eyes, distinctive hooked nose and same smile with separate wood jaw. Precisely retain the tilted dark smile seam. Use a visibly connected warm gold-brown wood field, two cohesive large flat colors of wood (#7A5A2A and #CFA24C) and near-black (#0E101A) eye holes, smile and silhouette, optional #181E2E connected hair highlight. Enlarge a 16x16 logical canvas with crisp nearest pixel edges and use large connected pixel clusters, clean transparent background, no clothing, border, noise, fine highlights, isolated pixels, dithering, AA or letters. Single centered face with one logical pixel margin, no hat or bells.
```

**탈 배지**

```text
Use case: identity-preserve. Edit the supplied v6 game badge for a 24x24 logical pixel sprite. The design is a warm Korean Hahoe Yangban wooden mask with a hooked nose, crescent smiling eyes, and crooked smile above a separate wooden jaw. Preserve the exact emblem identity, with a gold diamond border enclosing a solid deep teal lacquer fill. Simplify the existing mask to larger contiguous dark warm brown and warm gold-brown wood clusters, undercut smile line and slits near black, 2–3 tones per material, and a clearly dark teal empty field. Keep the diamond frame gold only, no red decoration, no hair, no clothing and no headwear. Very crisp flat stair-step pixels, nearest-neighbor enlarged, on a truly transparent background. No checkerboard baked in, anti-aliasing, noise, grain, dither, disconnected flecks, text, shadow, or small ornamental accents. Palette #0E101A #014346 #7A5A2A #CFA24C #FDC749.
```

**페어 봉인 카드의 붉은 마름모**

```text
Use case: precise-object-edit. Edit this existing transparent two-pose pixel art strip IN PLACE, preserving exact canvas pixel dimensions, placements, framing, transparency and both figures. Change ONLY the large gold playing-card pip at the center of each foreground teal card (four symbols total including the partly hidden ones): each pip becomes a simple solid brick-red #962828 playing-card DIAMOND, a compact filled rhombus of roughly the same size as the gold pip it replaces. Erase the former gold emblem beneath the red pip using the surrounding flat deep-teal lacquer shade. Keep the cards' gold corner detail and matte cream borders, exact existing tilt and occlusion. Leave the masks, white Korean men's hanbok, poses, hand positions, outlines and all gutters untouched. This will be sampled down to 48x48 per sprite so use a clean chunky high-visibility filled brick-red shape with no text or details. Red exists only on the painted pips of the held cards.
```

</details>
