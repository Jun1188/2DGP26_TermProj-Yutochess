"""Draw the Pico2D lacquer pixel assets at a 2 px display grid without runtime dependencies."""
from pathlib import Path
import json
import math
import struct
import zlib

DESIGN = Path(__file__).resolve().parents[1] / 'docs' / 'detailed-design'
ASSETS = DESIGN / 'assets' / 'lacquer'
INK = (18, 21, 33)
NIGHT = (25, 30, 43)
PANEL = (35, 43, 58)
RIM = (74, 89, 114)
DUSK = (53, 63, 84)
LIGHT = (245, 233, 206)
GOLD = ((104, 67, 53), (186, 115, 67), (247, 196, 109), (255, 231, 163))
MINT = ((34, 77, 79), (59, 134, 122), (135, 224, 179), (204, 244, 207))
SKY = ((42, 66, 109), (75, 124, 182), (142, 198, 245), (218, 235, 253))
RED = ((102, 51, 70), (177, 74, 91), (251, 154, 135), (255, 204, 160))
LILAC = ((72, 58, 96), (125, 91, 151), (197, 154, 213), (237, 205, 232))
STONE = ((46, 55, 72), (82, 98, 126), (170, 185, 202), (229, 228, 220))


class Pixels:
    def __init__(self, width, height):
        self.w, self.h = width, height
        self.data = bytearray(width * height * 4)

    def rect(self, x, y, w, h, color):
        rgba = bytes((*color, 255)) if len(color) == 3 else bytes(color)
        x0, x1 = max(0, x), min(self.w, x + w)
        if x0 >= x1:
            return
        row = rgba * (x1 - x0)
        for yy in range(max(0, y), min(self.h, y + h)):
            i = 4 * (yy * self.w + x0)
            self.data[i:i + len(row)] = row

    def line(self, a, b, color, size=1):
        x, y = a
        u, v = b
        steps = max(1, abs(u - x), abs(v - y))
        for i in range(steps + 1):
            self.rect(round(x + (u - x) * i / steps), round(y + (v - y) * i / steps), size, size, color)

    def poly(self, points, color):
        for y in range(max(0, min(y for _, y in points)), min(self.h, max(y for _, y in points) + 1)):
            intersections = []
            for (x, a), (u, b) in zip(points, points[1:] + points[:1]):
                if min(a, b) <= y < max(a, b):
                    intersections.append(x + (y - a) * (u - x) / (b - a))
            intersections.sort()
            for x, u in zip(intersections[::2], intersections[1::2]):
                self.rect(math.ceil(x), y, math.ceil(u) - math.ceil(x), 1, color)

    def paste(self, other, x0, y0, scale=1):
        for y in range(other.h):
            for x in range(other.w):
                i = (y * other.w + x) * 4
                if other.data[i + 3]:
                    self.rect(x0 + x * scale, y0 + y * scale, scale, scale, other.data[i:i+4])

    def save(self, name, scale=1):
        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        rows = b''.join(
            (b'\0' + b''.join(
                self.data[(y*self.w+x)*4:(y*self.w+x+1)*4] * scale for x in range(self.w)
            )) * scale for y in range(self.h)
        )
        path = ASSETS / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'\x89PNG\r\n\x1a\n'
                         + chunk(b'IHDR', struct.pack('>IIBBBBB', self.w*scale, self.h*scale, 8, 6, 0, 0, 0))
                         + chunk(b'IDAT', zlib.compress(rows, 9)) + chunk(b'IEND', b''))


def cartouche(out, x, y, w, h, fill, edge, cap=5, shadow=3):
    def cut(xx, yy, ww, hh, n):
        return [(xx+n, yy), (xx+ww-n, yy), (xx+ww, yy+n), (xx+ww, yy+hh-n),
                (xx+ww-n, yy+hh), (xx+n, yy+hh), (xx, yy+hh-n), (xx, yy+n)]
    if shadow:
        out.poly(cut(x, y+shadow, w, h, cap), INK)
    out.poly(cut(x, y, w, h, cap), edge)
    out.poly(cut(x+1, y+1, w-2, h-2, max(1, cap-1)), fill)


MARKS = {
    'diamond': ('..#..','.###.','#####','.###.','..#..'),
    'plus': ('..#..','..#..','#####','..#..','..#..'),
    'arrow': ('.#...','.###.','.####','.###.','.#...'),
    'x': ('#...#','.#.#.','..#..','.#.#.','#...#'),
    'wave': ('.##..','#..#.', '....#','.#...','..##.'),
    'gate': ('#####','#...#','#.#.#','#.#.#','##.##'),
    'flag': ('####.','#.###','#....','#....','#....'),
    'lock': ('.###.','.#.#.','#####','##.##','#####'),
    'moon': ('..##.','.##..','##...','##..#','.###.'),
    'sprout': ('#...#','##.##','.###.','..#..','.###.'),
    'jar': ('.###.','..#..','.###.','#####','.###.'),
    'speed': ('.##..','##...','####.','..##.','.##..'),
    'v': ('#...#','#...#','.#.#.','.#.#.','..#..'),
    'star': ('..#..','.###.','#####','.###.','.#.#.'),
    'minus': ('.....','.....','#####','.....','.....'),
    'eye': ('.###.','#####','##.##','#####','.###.'),
    'sword': ('....#','...#.','#.#..','.##..','##.#.'),
    'coin': ('.###.','#####','##.##','#####','.###.'),
    'deck': ('####.','#..##','#..##','#####','.####'),
    'dot': ('.....','.###.','.###.','.###.','.....'),
    'check': ('....#','...#.','#.#..','.##..','..#..'),
}


def stamp(out, mark, x, y, color, scale=1):
    for j, row in enumerate(MARKS[mark]):
        for i, ch in enumerate(row):
            if ch == '#':
                out.rect(x+i*scale, y+j*scale, scale, scale, color)


def tile(mark, colors, size=16):
    out = Pixels(size, size)
    c = size // 2
    dark, middle, top, high = colors
    cartouche(out, 1, 1, size-2, size-4, dark, middle, 4, 2)
    out.rect(5, 2, size-10, 1, top)
    stamp(out, mark, c-2, c-3, high)
    return out


CHARACTERS = {
    'pawn': (MINT, 'traveler'), 'scout': (SKY, 'traveler'), 'trailScout': (LILAC, 'traveler'),
    'goblin': (MINT, 'mask'), 'tiger': (GOLD, 'cat'), 'reaper': (LILAC, 'mask'),
    'shortcutKeeper': (GOLD, 'armor'), 'finishKeeper': (RED, 'armor'),
}
EVENTS = {
    'fortune': ('star', GOLD), 'well': ('jar', SKY), 'tax': ('coin', GOLD),
    'haste': ('speed', MINT), 'thorns': ('x', RED), 'node': ('dot', STONE),
    'deck': ('deck', LILAC), 'chip': ('coin', GOLD),
}
EFFECTS = {'impact': RED, 'score': GOLD, 'tile': LILAC, 'select': SKY, 'warning': RED}
YUTS = ['coin', 'joker', 'marked', 'gem', 'iron', 'gold', 'star', 'anvil', 'bamboo', 'feather',
        'coin1', 'coin2', 'coin3', 'coin4', 'coin5', 'coin6']
YUT_COLORS = [GOLD, LILAC, RED, SKY, STONE, GOLD, LILAC, STONE, MINT, SKY, GOLD, RED, MINT, LILAC, GOLD, SKY]


def character(key, clip, phase):
    colors, kind = CHARACTERS[key]
    dark, middle, light, glint = colors
    out = Pixels(24, 24)
    step = int(phase * 8)
    dx = round(3 * math.sin(phase * math.pi)) if clip == 'attack' else -1 if clip == 'hit' else 0
    height = 1 if clip in ('idle', 'move') and step in (1, 2, 5, 6) else 0
    if clip == 'defeat' and phase > .65:
        for i, x in enumerate((6, 11, 15, 19)):
            out.rect(x, 14 + i % 2 * 2, 2, 2, middle)
        return out
    y = 3 - height + (3 if clip == 'defeat' else 0)
    out.rect(4, 21, 17, 2, INK)
    cartouche(out, 4+dx, y+9, 16, 10, middle, INK, 3, 1)
    out.rect(8+dx, y+11, 8, 5, dark)
    out.rect(9+dx, y+13, 6, 1, light)
    cartouche(out, 6+dx, y+2, 12, 9, light, INK, 3, 2)
    if kind == 'traveler':
        out.poly([(3+dx,y+5),(9+dx,y),(15+dx,y),(21+dx,y+5),(18+dx,y+7),(6+dx,y+7)], middle)
        out.rect(9+dx, y+1, 6, 2, light)
        out.rect(7+dx, y+8, 10, 2, glint)
    elif kind == 'cat':
        out.rect(6+dx, y+1, 3, 5, middle)
        out.rect(15+dx, y+1, 3, 5, middle)
        out.rect(11+dx, y+3, 2, 3, dark)
        out.rect(7+dx, y+8, 10, 3, glint)
    elif kind == 'mask':
        out.poly([(4+dx,y+2),(7+dx,y+3),(8+dx,y+7),(16+dx,y+7),(17+dx,y+3),
                  (20+dx,y+2),(19+dx,y+9),(15+dx,y+11),(9+dx,y+11),(5+dx,y+9)], light)
        out.rect(10+dx, y+9, 4, 2, dark)
    else:
        out.poly([(4+dx,y+5),(7+dx,y+1),(10+dx,y+4),(12+dx,y),(14+dx,y+4),
                  (17+dx,y+1),(20+dx,y+5),(17+dx,y+8),(7+dx,y+8)], light)
        out.rect(10+dx, y+3, 4, 2, glint)
    for eye in (9, 14):
        out.rect(eye+dx, y+7 if kind in ('mask', 'cat') else y+8, 2, 1, INK)
    out.rect(6, 20, 3, 2, dark)
    out.rect(15, 20 if clip != 'move' or step % 2 else 19, 3, 2, dark)
    if key in ('shortcutKeeper', 'finishKeeper') or clip == 'attack':
        out.line((4+dx, y+18), (3+dx, y+7), GOLD[2], 2)
        out.rect(2+dx, y+6, 3, 2, glint)
    return out


def yut(key, clip, phase):
    index = YUTS.index(key)
    dark, mid, bright, tip = YUT_COLORS[index]
    brush = Pixels(24, 24)
    turn = clip == 'toss'
    width = (4, 3, 2, 1, 1, 2, 3, 4)[min(7, int(phase * 8))] if turn else 4
    face = clip != 'back' and (not turn or phase < .5)
    for i in range(17):
        x, y = 4 + i, 18 - i
        if turn:
            y += round(2 * math.sin(phase * math.pi))
        brush.rect(x, y, width, width, INK)
        brush.rect(x, y, max(1, width-1), max(1, width-1), bright if face else mid)
        if width > 2 and i % 4 == 2:
            brush.rect(x+1, y+1, 2, 2, dark)
        if i in (0, 1, 15, 16):
            brush.rect(x, y, max(1, width-1), 1, tip)
    if key in ('joker', 'marked') and width >= 3:
        stamp(brush, 'star' if key == 'joker' else 'x', 4, 4, tip)
    return brush


def spark(colors, phase, width=24, shape='burst'):
    out = Pixels(width, width)
    mid = width // 2
    spread = 5 + round(5 * phase) if width <= 24 else mid - 5
    for i in range(8):
        if shape == 'dest' and i % 2:
            continue
        dx, dy = math.cos(i*math.pi/4), math.sin(i*math.pi/4)
        x, y = round(mid + dx*spread), round(mid + dy*spread)
        u, v = round(mid + dx*(spread-3)), round(mid + dy*(spread-3))
        out.line((u,v), (x,y), colors[2], 2)
        out.rect(x, y, 1, 1, colors[3])
    if shape == 'burst' and phase < .55:
        stamp(out, 'plus', mid-2, mid-2, colors[3])
    return out


def sprite(key, clip, frame, frames):
    phase = frame / frames
    if key in CHARACTERS:
        return character(key, clip, phase)
    if key in YUTS:
        return yut(key, clip, phase)
    if key in EFFECTS:
        return spark(EFFECTS[key], phase)
    out = Pixels(24, 24)
    if key == 'felt':
        out.rect(0, 0, 24, 24, (25, 43, 48))
    else:
        mark, colors = EVENTS[key]
        y = 3 if clip == 'activate' and frame % 3 == 1 else 4
        out.paste(tile(mark, colors), 4, y)
    return out


def art_sheet(spec):
    for key, entry in spec['objects'].items():
        rows = entry['clips']
        out = Pixels(max(values['frames'] for values in rows.values()) * 24, len(rows) * 24)
        for clip, values in rows.items():
            for frame in range(values['frames']):
                out.paste(sprite(key, clip, frame, values['frames']), frame*24, values['row']*24)
        out.save('sprites/' + Path(entry['file']).name, scale=2)


def surface(name, w, h, fill, border, kind='card'):
    out = Pixels(w, h)
    if kind == 'scroll':
        out.poly([(0, 14),(13, 14),(13, 2),(w-13, 2),(w-13, 14),(w, 14),(w, h-2),(0,h-2)], INK)
        cartouche(out, 13, 0, w-26, h-6, fill, border, 9, 4)
        out.rect(18, 6, w-36, 1, border)
    elif kind == 'rail':
        out.poly([(0, 0),(w-14, 0),(w-2, 15),(w-2, h-13),(w-15, h),(0, h)], fill)
        out.line((w-2, 19), (w-2, h-19), border)
    else:
        inset = min(w, h, 12) // 2
        cartouche(out, 1, 1, w-2, h-5, fill, border, max(2, inset), 3)
        if h > 35:
            out.rect(9, 6, min(33, w-18), 1, border)
            out.rect(w-18, h-13, 9, 1, border)
    out.save(name)


def background(name, color, rail=False):
    w, h = 640, 450
    out = Pixels(w, h)
    out.rect(0, 0, w, h, color)
    for a in range(24):
        y = 13 + a*19
        for shift in (0, 525):
            x = shift + ((a * 29) % 71)
            tone = tuple(max(0, v-3) for v in color)
            out.line((x, y), (x+33, y), tone, 2)
            out.line((x+32, y), (x+44, y+4), tone, 2)
    if rail:
        out.rect(0, 0, 161, 450, NIGHT)
        out.rect(161, 0, 1, 450, DUSK)
    for x in (10, 623):
        for y in (9, 427):
            stamp(out, 'diamond', x, y, DUSK, 2)
    out.save(name)


def fire(color, tier, name):
    w, h = 72, 49
    out = Pixels(w*4, h)
    for f in range(4):
        frame = Pixels(w, h)
        for is_top, start in ((True, 9), (False, h-10)):
            for x in range(8, w-8):
                n = (x*5 + (x//4)*3 + f*7) % 11
                height = 1 + (tier*2*n)//10
                step = -1 if is_top else 1
                for depth in range(height):
                    frame.rect(x, start + depth*step, 1, 1, color[2 if depth < 2 else 1])
                if n >= 9:
                    frame.rect(x, start + (height+1)*step, 1, 1, color[3])
        for x, direction in ((8, -1), (w-9, 1)):
            for y in range(11, h-11):
                height = 1 + (tier*((y*3+f*7)%9))//5
                frame.rect(x+direction*(height-1), y, height, 1, color[2])
        out.paste(frame, f*w, 0)
    out.save(name)


def title_art():
    out = Pixels(333, 290)
    board_offset = (35, 32)
    x0, y0 = board_offset
    cartouche(out, x0, y0, 269, 218, (29, 54, 54), GOLD[1], 25, 10)
    cartouche(out, x0+8, y0+8, 253, 201, (35, 66, 63), MINT[0], 18, 0)
    x1, y1 = 76, 70
    x2, y2 = 260, 214
    segments = [((x1,y1),(x2,y1)), ((x2,y1),(x2,y2)), ((x2,y2),(x1,y2)), ((x1,y2),(x1,y1)),
                ((x1,y1),(x2,y2)), ((x2,y1),(x1,y2))]
    for i, (a, b) in enumerate(segments):
        out.line(a, b, MINT[1] if i < 4 else GOLD[1], 2)
        for j in range(6):
            x = round(a[0] + (b[0]-a[0])*j/5)
            y = round(a[1] + (b[1]-a[1])*j/5)
            out.paste(tile('diamond' if j in (0,5) else 'dot', MINT if i < 4 else GOLD), x-8, y-8)
    out.paste(tile('star', GOLD, 26), 155, 130)
    out.paste(character('pawn', 'idle', 0), 49, 151, 2)
    out.paste(character('finishKeeper', 'idle', 0), 237, 49, 2)
    out.paste(yut('coin2', 'front', 0), 266, 188, 2)
    out.paste(yut('coin3', 'back', 0), 252, 214, 2)
    out.save('title-board.png')


def main():
    data = json.loads((DESIGN / 'game-data.json').read_text(encoding='utf-8-sig'))
    art_sheet(data['presentation']['sprites'])
    for suffix, color in [('title', NIGHT), ('main', (26,38,49)), ('round', NIGHT), ('shop', (30,34,48))]:
        background(f'ui-bg-{suffix}.png', color, suffix == 'main')
    title_art()
    stamp_assets = {
        'title-crest.png': ('star', GOLD), 'lock-seal.png': ('lock', STONE),
        'slot-header.png': ('deck', MINT), 'tile-normal-v2.png': ('dot', STONE),
        'tile-corner-v2.png': ('diamond', SKY), 'tile-blocked-v2.png': ('x', RED),
        'tile-bridge-v2.png': ('wave', SKY), 'tile-shortcut-v2.png': ('arrow', RED),
        'tile-special-v2.png': ('arrow', MINT), 'tile-event-v2.png': ('star', GOLD),
        'tile-center-v2.png': ('diamond', LILAC), 'tile-gate-v2.png': ('gate', RED),
        'tile-finish-v2.png': ('flag', GOLD), 'tile-hazard-v2.png': ('minus', RED),
        'tile-favored-v2.png': ('v', MINT), 'icon-odds.png': ('eye', SKY),
        'icon-map.png': ('flag', MINT),
    }
    for name, (mark, color) in stamp_assets.items():
        tile(mark, color).save(name)
    surfaces = {
        'ui-panel-frame': (260,152,PANEL,RIM,'scroll'), 'ui-card-surface':(160,192,PANEL,RIM,'card'),
        'ui-round-ready':(184,204,(32,58,61),MINT[1],'scroll'), 'ui-round-quiet':(160,192,NIGHT,DUSK,'scroll'),
        'ui-risk-card':(160,205,(46,42,59),LILAC[1],'scroll'), 'ui-shelf-card':(158,155,(46,49,68),GOLD[0],'card'),
        'ui-yut-card':(64,68,(58,65,84),SKY[1],'card'), 'yut-card-back':(64,93,(47,53,78),LILAC[1],'scroll'),
        'ui-btn-primary':(130,24,MINT[2],MINT[1],'card'), 'ui-btn-primary-hot':(130,24,MINT[3],MINT[2],'card'),
        'ui-btn-secondary':(130,23,PANEL,DUSK,'card'), 'ui-btn-secondary-hot':(130,23,DUSK,SKY[1],'card'),
        'ui-btn-disabled':(130,23,NIGHT,DUSK,'card'),
        'ui-board-frame':(460,270,(29,50,56),MINT[0],'card'), 'ui-slot-cabinet':(146,270,NIGHT,DUSK,'rail'),
        'ui-hand-tray':(616,128,(39,46,61),DUSK,'rail'), 'ui-modal-battle':(232,160,PANEL,RED[0],'scroll'),
        'ui-score-blue':(52,33,INK,SKY[1],'card'), 'ui-score-red':(52,33,INK,RED[1],'card'),
        'ui-reel-slot':(29,21,INK,DUSK,'card'), 'ui-tab-hand':(43,21,NIGHT,DUSK,'card'),
        'ui-tab-hand-active':(43,21,SKY[0],SKY[1],'card'), 'ui-total-bar':(130,13,NIGHT,DUSK,'card'),
        'ui-banner-gain':(160,35,MINT[0],MINT[1],'rail'), 'ui-banner-risk':(160,35,RED[0],RED[1],'rail'),
        'ui-banner-goal':(160,18,SKY[0],SKY[1],'rail'), 'ui-chip-pill':(65,13,DUSK,SKY[0],'card'),
        'ui-hud-bar':(640,33,NIGHT,DUSK,'rail'), 'ui-hud-plaque':(120,28,NIGHT,DUSK,'rail'),
        'ui-hud-score-plaque':(120,28,NIGHT,DUSK,'rail'), 'ui-hud-goal-plaque':(160,28,NIGHT,DUSK,'rail'),
        'ui-ribbon-bar':(160,20,NIGHT,DUSK,'rail'),
    }
    for name, args in surfaces.items():
        surface(name + '.png', *args)
    for name, pal, shape in [
        ('aura-ally',MINT,'dest'),('aura-enemy',RED,'dest'),('aura-special',GOLD,'dest'),
        ('aura-stack',SKY,'dest'),('dest-ring',MINT,'dest'),('finish-settle',GOLD,'burst'),
        ('combat-clash',RED,'burst'),('card-glow',SKY,'burst'),
    ]:
        spark(pal, .25, 36, shape).save(f'fx-{name}.png')
    for name, pal in (('blue', SKY), ('red', RED)):
        for tier in (1, 2, 3):
            fire(pal, tier, f'flame-overlay-{name}-{tier}.png')
        fire(pal, 2, f'flame-box-{name}.png')


if __name__ == '__main__':
    main()

