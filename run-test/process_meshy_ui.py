"""Meshy로 만든 배경·카드 틀을 게임용 PNG로 정리한다.

사용: python run-test/process_meshy_ui.py <meshy_output/ui-폴더>
- 카드 틀: 반투명 그림자 여백을 잘라내고, 가운데의 구멍·어두운 안쪽을 단색으로 채워 글자가 올라갈 면을 만든다.
- 배경: 그대로 복사한다(크기 조정은 게임이 그릴 때 처리).
결과는 docs/detailed-design/assets/lacquer/ 의 기존 파일 이름으로 저장한다.
"""
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_flame_sheet import read_png, write_png  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / 'docs' / 'detailed-design' / 'assets' / 'lacquer'
CARDS = {'card-round': ('ui-round-ready.png', 'ui-round-quiet.png'), 'card-risk': ('ui-risk-card.png',),
         'card-shop': ('ui-shelf-card.png',)}
BACKGROUNDS = {'bg-title': 'ui-bg-title.png', 'bg-round': 'ui-bg-round.png',
               'bg-shop': 'ui-bg-shop.png', 'bg-main': 'ui-bg-main.png'}
FILL = (22, 25, 36, 255)


def crop_card(width, height, px):
    solid = [(x, y) for y in range(0, height, 2) for x in range(0, width, 2) if px[y][x][3] >= 230]
    x0 = min(x for x, _ in solid); x1 = max(x for x, _ in solid) + 2
    y0 = min(y for _, y in solid); y1 = max(y for _, y in solid) + 2
    rows = [row[x0:x1] for row in px[y0:y1]]
    return x1 - x0, y1 - y0, rows


def fill_interior(width, height, px):
    """가운데에서 이어진 투명·아주 어두운 픽셀을 단색 안쪽 면으로 바꾼다."""
    def inside(p):
        r, g, b, a = p
        return a < 240 or max(r, g, b) < 46
    start = (width // 2, height // 2)
    seen = {start}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        px[y][x] = FILL
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in seen and inside(px[ny][nx]):
                # 바깥 테두리까지 새지 않도록 가장자리 12%는 막는다.
                if width * .12 < nx < width * .88 and height * .1 < ny < height * .9:
                    seen.add((nx, ny))
                    queue.append((nx, ny))


def main(folder):
    folder = Path(folder)
    for name, targets in CARDS.items():
        w, h, px = read_png(folder / name / 'image_0.png')
        w, h, px = crop_card(w, h, px)
        fill_interior(w, h, px)
        for target in targets:
            write_png(OUT / target, w, h, px)
            print('card', target, w, h)
    for name, target in BACKGROUNDS.items():
        w, h, px = read_png(folder / name / 'image_0.png')
        write_png(OUT / target, w, h, [[(r, g, b, 255) for r, g, b, _ in row] for row in px])
        print('bg', target, w, h)


if __name__ == '__main__':
    main(sys.argv[1])
