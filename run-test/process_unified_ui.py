"""덱 뒷면을 기준으로 Meshy가 만든 통일 스타일 리소스를 게임용 PNG로 정리한다.

사용: python run-test/process_unified_ui.py <meshy_output/unified-폴더>
- 틀(카드·윷판): 가장자리 단색 배경을 바깥에서부터 투명하게 지우고 틀 범위로 잘라낸다.
- 배경: 불투명 그대로 저장한다.
"""
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_flame_sheet import read_png, write_png  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / 'docs' / 'detailed-design' / 'assets' / 'lacquer'
FRAMES = {'frame-round': ('ui-round-ready.png', 'ui-round-quiet.png'), 'frame-risk': ('ui-risk-card.png',),
          'frame-shop': ('ui-shelf-card.png',), 'board-frame': ('ui-board-frame.png',),
          'card-face': ('ui-yut-card.png',)}
BACKGROUNDS = {'bg-menu': ('ui-bg-title.png', 'ui-bg-round.png', 'ui-bg-shop.png'), 'bg-main': ('ui-bg-main.png',)}


def clear_outside(width, height, px):
    """네 변에서 이어진, 모서리 배경색과 비슷한 픽셀을 투명하게 만든다."""
    corners = [px[2][2], px[2][width - 3], px[height - 3][2], px[height - 3][width - 3]]
    def near_bg(p):
        return any(sum(abs(p[i] - c[i]) for i in range(3)) < 60 for c in corners) or p[3] < 40
    seen = set(); queue = deque()
    for x in range(width):
        queue.extend([(x, 0), (x, height - 1)])
    for y in range(height):
        queue.extend([(0, y), (width - 1, y)])
    while queue:
        x, y = queue.popleft()
        if (x, y) in seen or not (0 <= x < width and 0 <= y < height) or not near_bg(px[y][x]):
            continue
        seen.add((x, y))
        px[y][x] = (0, 0, 0, 0)
        queue.extend([(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)])
    solid = [(x, y) for y in range(0, height, 2) for x in range(0, width, 2) if px[y][x][3] > 0]
    x0 = min(x for x, _ in solid); x1 = max(x for x, _ in solid) + 2
    y0 = min(y for _, y in solid); y1 = max(y for _, y in solid) + 2
    return x1 - x0, y1 - y0, [row[x0:x1] for row in px[y0:y1]]


def main(folder):
    folder = Path(folder)
    for name, targets in FRAMES.items():
        src = folder / name / 'image_0.png'
        if not src.is_file():
            print('skip', name)
            continue
        w, h, px = read_png(src)
        w, h, px = clear_outside(w, h, px)
        for target in targets:
            write_png(OUT / target, w, h, px)
            print('frame', target, w, h)
    for name, targets in BACKGROUNDS.items():
        w, h, px = read_png(folder / name / 'image_0.png')
        opaque = [[(r, g, b, 255) for r, g, b, _ in row] for row in px]
        for target in targets:
            write_png(OUT / target, w, h, opaque)
            print('bg', target, w, h)


if __name__ == '__main__':
    main(sys.argv[1])
