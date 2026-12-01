"""점수 상자(상자 자체가 불) 시트가 분리감 없이 만들어졌는지 수치로 검사한다.

사용: python run-test/check_scorebox.py
- 숫자 영역(아래 48x18) 프레임·단계 간 차이
- 불길 안에서 인접한 두 행 사이 색이 바뀌는 폭의 최대 비율(수평 색 경계, 0.4 이하)
- 불길 높이 40% 아래에서 숫자 영역 좌우 열 밖으로 튀어나온 픽셀(어깨·립, 0이어야 함)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_flame_sheet import read_png  # noqa: E402

D = Path(__file__).resolve().parents[1] / 'docs' / 'detailed-design' / 'assets' / 'pixel-v2'
ZONE_W, ZONE_H, FRAME_W = 48, 18, 56


def frames(path):
    w, h, px = read_png(path)
    n = max(1, w // FRAME_W)
    return [[row[k * FRAME_W:(k + 1) * FRAME_W] for row in px] for k in range(n)], h


def main():
    for kind in ('yut', 'cell'):
        zone_ref = None
        for tier in range(4):
            fs, h = frames(D / f'scorebox-{kind}-t{tier}.png')
            x0 = (FRAME_W - ZONE_W) // 2
            worst_band, overhang, zone_diff = 0.0, 0, 0
            for f in fs:
                zone = [r[x0:x0 + ZONE_W] for r in f[h - ZONE_H:]]
                if zone_ref is None:
                    zone_ref = zone
                zone_diff += sum(a != b for ra, rb in zip(zone, zone_ref) for a, b in zip(ra, rb))
                top = next((y for y in range(h) if any(p[3] for p in f[y])), h - ZONE_H)
                flame_h = max(1, (h - ZONE_H) - top)
                for y in range(top, h - ZONE_H):
                    rel = ((h - ZONE_H) - y) / flame_h
                    if rel < .4:
                        overhang += sum(1 for x, p in enumerate(f[y]) if p[3] and not (x0 <= x < x0 + ZONE_W))
                for y in range(top, h - ZONE_H + 1):
                    a, b = f[y - 1], f[y]
                    changed = sum(1 for x in range(FRAME_W) if a[x][3] and b[x][3] and a[x][:3] != b[x][:3])
                    worst_band = max(worst_band, changed / ZONE_W)
            ok = worst_band <= .4 and overhang == 0 and zone_diff == 0
            print(f'{kind} t{tier}: 수평경계 최대 {worst_band:.2f}, 어깨 돌출 {overhang}, 숫자영역 차이 {zone_diff} -> {"통과" if ok else "실패"}')


if __name__ == '__main__':
    main()
