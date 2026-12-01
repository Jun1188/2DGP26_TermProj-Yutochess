"""Meshy 불꽃 시트(세로 4프레임)를 잘라 바닥선을 맞춘 가로 4프레임 시트로 만든다.

사용: python run-test/process_flame_sheet.py <meshy 원본 PNG>
결과: docs/detailed-design/assets/lacquer/flame-strip-red.png, flame-strip-blue.png
- 배경 제거 잔여물(검은 얼룩)과 반투명 잡티를 지운다.
- 밝기에 따라 4단 색으로 정리해 튀는 색을 없앤다. 파랑은 같은 프레임의 색만 바꾼다.
외부 라이브러리 없이 표준 라이브러리로 PNG를 읽고 쓴다.
"""
import struct
import sys
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'docs' / 'detailed-design' / 'assets' / 'lacquer'
RAMPS = {
    'red': ((92, 18, 34), (214, 64, 56), (246, 150, 70), (255, 228, 170)),
    'blue': ((16, 30, 86), (46, 104, 214), (110, 186, 255), (214, 242, 255)),
}


def read_png(path):
    data = Path(path).read_bytes()
    pos, idat = 8, b''
    while pos < len(data):
        length = struct.unpack('>I', data[pos:pos + 4])[0]
        tag, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]
        if tag == b'IHDR':
            width, height, depth, ctype = struct.unpack('>IIBB', body[:10])
        elif tag == b'IDAT':
            idat += body
        pos += 12 + length
    if depth != 8 or ctype not in (2, 6):
        raise ValueError('8비트 RGB/RGBA PNG만 지원합니다.')
    bpp = 4 if ctype == 6 else 3
    raw = zlib.decompress(idat)
    stride = width * bpp
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(height):
        ftype = raw[i]; line = bytearray(raw[i + 1:i + 1 + stride]); i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if ftype == 1:
                line[x] = (line[x] + a) & 255
            elif ftype == 2:
                line[x] = (line[x] + b) & 255
            elif ftype == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif ftype == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line); prev = line
    pixels = []
    for line in rows:
        row = []
        for x in range(width):
            px = line[x * bpp:(x + 1) * bpp]
            row.append((px[0], px[1], px[2], px[3] if bpp == 4 else 255))
        pixels.append(row)
    return width, height, pixels


def write_png(path, width, height, pixels):
    raw = b''.join(b'\x00' + bytes(v for px in row for v in px) for row in pixels)
    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body) & 0xffffffff)
    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def solid(px):
    r, g, b, a = px
    return a >= 160 and max(r, g, b) >= 70  # 반투명 잡티와 검은 얼룩 제외


def bands(pixels):
    """불꽃이 있는 행 묶음 4개를 찾는다."""
    filled = [sum(1 for px in row if solid(px)) > 6 for row in pixels]
    groups, start = [], None
    for y, on in enumerate(filled + [False]):
        if on and start is None:
            start = y
        elif not on and start is not None:
            if y - start > 20:
                groups.append((start, y))
            start = None
    return groups


def tone(px):
    r, g, b, _ = px
    lum = .3 * r + .59 * g + .11 * b
    return 0 if lum < 95 else 1 if lum < 150 else 2 if lum < 205 else 3


def main(src):
    width, height, pixels = read_png(src)
    groups = bands(pixels)
    if len(groups) < 4:
        raise SystemExit(f'프레임 띠를 4개 찾지 못했습니다: {groups}')
    groups = sorted(groups, key=lambda g: g[1] - g[0], reverse=True)[:4]
    groups.sort()
    frames = []
    for y0, y1 in groups:
        xs = [x for y in range(y0, y1) for x in range(width) if solid(pixels[y][x])]
        frames.append((min(xs), max(xs) + 1, y0, y1))
    cell_w = max(x1 - x0 for x0, x1, _, _ in frames)
    cell_h = max(y1 - y0 for _, _, y0, y1 in frames)
    for name, ramp in RAMPS.items():
        out = [[(0, 0, 0, 0)] * (cell_w * 4) for _ in range(cell_h)]
        for k, (x0, x1, y0, y1) in enumerate(frames):
            ox = k * cell_w + (cell_w - (x1 - x0)) // 2
            oy = cell_h - (y1 - y0)  # 바닥선 맞춤
            for y in range(y0, y1):
                for x in range(x0, x1):
                    px = pixels[y][x]
                    if solid(px):
                        out[oy + y - y0][ox + x - x0] = (*ramp[tone(px)], 255)
        dest = OUT / f'flame-strip-{name}.png'
        write_png(dest, cell_w * 4, cell_h, out)
        print('saved', dest.name, cell_w * 4, cell_h)


if __name__ == '__main__':
    main(sys.argv[1])
