"""Meshy 픽셀풍 그림을 실제 픽셀 격자와 공통 팔레트로 정리한다(잔선·중간색 제거).

사용: python run-test/pixelize.py <원본 PNG> <결과 PNG> <격자 가로 칸 수> [--keep-alpha]
- 덱 뒷면(run-test/assets/yut-card-back.png)에서 대표색 팔레트를 뽑는다.
- 원본을 격자 칸으로 나눠 칸마다 가장 많은 팔레트 색 하나만 남긴다(최빈값).
- 결과는 작은 실제 픽셀 이미지다. 게임은 이를 보간 없이(nearest) 확대해 그린다.
- 고정 명세: --palette-file palette.json --size 16 16 (가로 격자 인수 생략 가능).
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_flame_sheet import read_png, write_png  # noqa: E402

REF = Path(__file__).resolve().parent / 'assets' / 'yut-card-back.png'
EXTRA = [(14, 16, 26), (24, 30, 46), (246, 238, 220), (255, 255, 255), (150, 40, 40), (232, 92, 52), (120, 128, 150)]
_PALETTE = None


def palette(k=12):
    global _PALETTE
    if _PALETTE is not None:
        return _PALETTE
    w, h, px = read_png(REF)
    pts = [p[:3] for row in px for p in row if p[3] > 200]
    # 간단한 k-평균: 밝기 순으로 초기값을 고르게 잡는다.
    pts_sorted = sorted(set(pts), key=lambda c: sum(c))
    centers = [pts_sorted[i * (len(pts_sorted) - 1) // (k - 1)] for i in range(k)]
    counts = Counter(pts)
    for _ in range(12):
        groups = [[0, 0, 0, 0] for _ in centers]
        for c, n in counts.items():
            i = min(range(len(centers)), key=lambda j: sum((c[t] - centers[j][t]) ** 2 for t in range(3)))
            g = groups[i]
            g[0] += c[0] * n; g[1] += c[1] * n; g[2] += c[2] * n; g[3] += n
        centers = [tuple(round(g[t] / g[3]) for t in range(3)) if g[3] else centers[i] for i, g in enumerate(groups)]
    _PALETTE = sorted(set(centers + EXTRA))
    return _PALETTE


def nearest(c, pal):
    return min(pal, key=lambda p: (p[0] - c[0]) ** 2 * 3 + (p[1] - c[1]) ** 2 * 4 + (p[2] - c[2]) ** 2 * 2)


def pixelize(src, dest, grid_w, *, grid_h=None, palette_file=None):
    if palette_file is None:
        pal = palette()
    else:
        data = json.loads(Path(palette_file).read_text(encoding='utf-8-sig'))
        colors = data['colors'] if isinstance(data, dict) else data
        if not colors or any(not isinstance(c, str) or len(c) != 7 or c[0] != '#' for c in colors):
            raise ValueError('팔레트는 #RRGGBB 문자열 목록이어야 합니다.')
        pal = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in colors]
    if grid_w < 1 or (grid_h is not None and grid_h < 1):
        raise ValueError('결과 크기는 1 이상이어야 합니다.')
    w, h, px = read_png(src)
    cell = w / grid_w
    cell_h = cell if grid_h is None else h / grid_h
    grid_h = max(1, round(h / cell)) if grid_h is None else grid_h
    cache = {}
    out = []
    for gy in range(grid_h):
        row = []
        y0, y1 = int(gy * cell_h), max(int(gy * cell_h) + 1, int((gy + 1) * cell_h))
        for gx in range(grid_w):
            x0, x1 = int(gx * cell), max(int(gx * cell) + 1, int((gx + 1) * cell))
            votes = Counter()
            alpha = 0
            step = max(1, int(min(cell, cell_h) // 4))
            n = 0
            for y in range(y0, min(y1, h), step):
                for x in range(x0, min(x1, w), step):
                    p = px[y][x]
                    n += 1
                    if p[3] < 128:
                        continue
                    alpha += 1
                    key = p[:3]
                    if key not in cache:
                        cache[key] = nearest(key, pal)
                    votes[cache[key]] += 1
            if not votes or alpha < n / 2:
                row.append((0, 0, 0, 0))
            else:
                row.append((*votes.most_common(1)[0][0], 255))
        out.append(row)
    write_png(dest, grid_w, grid_h, out)
    return grid_w, grid_h


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src')
    parser.add_argument('dest')
    parser.add_argument('grid_w', type=int, nargs='?')
    parser.add_argument('--palette-file', type=Path)
    parser.add_argument('--size', type=int, nargs=2, metavar=('WIDTH', 'HEIGHT'))
    parser.add_argument('--keep-alpha', action='store_true', help='기존 호환 옵션: 항상 이진 알파를 보존합니다.')
    args = parser.parse_args()
    if args.size is None and args.grid_w is None:
        parser.error('가로 격자 또는 --size WIDTH HEIGHT가 필요합니다.')
    width, height = args.size if args.size else (args.grid_w, None)
    print(pixelize(args.src, args.dest, width, grid_h=height, palette_file=args.palette_file))
