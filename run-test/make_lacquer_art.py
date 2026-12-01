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


# The original generator stays available above; v2 only writes the commissioned roles.
def disc(out, cx, cy, radius, color):
    for y in range(cy-radius, cy+radius+1):
        span = math.isqrt(max(0, radius*radius - (y-cy)*(y-cy)))
        out.rect(cx-span, y, span*2+1, 1, color)


HORSE = (
    '.....#.....', '.....##....', '...#####...', '..#######..',
    '.###.####..', '##########.', '###..#####.', '.##...####.',
    '......####.', '.....#####.', '....######.', '...#######.',
)


def horse(out, x, y, colors):
    for j, row in enumerate(HORSE):
        for i, ch in enumerate(row):
            if ch == '#':
                out.rect(x+i+1, y+j, 1, 1, colors[0])
    for j, row in enumerate(HORSE):
        for i, ch in enumerate(row):
            if ch == '#':
                out.rect(x+i, y+j, 1, 1, colors[2])
    out.rect(x+4, y+4, 1, 1, INK)
    out.rect(x+5, y+1, 1, 2, colors[3])
    out.rect(x+1, y+5, 2, 1, colors[3])
    out.line((x+8, y+3), (x+9, y+8), colors[1])


def piece_outline(kind, size=24):
    out = Pixels(size, size)
    color = SKY[2] if kind == 'hover' else GOLD[2]
    c, r = size//2, size//2-1
    disc(out, c, c, r, color)
    disc(out, c, c, r-1, (0, 0, 0, 0))
    if kind == 'selected':
        for x, y in ((c, 0), (0, c), (size-2, c), (c, size-2)):
            out.rect(x, y, 2, 2, GOLD[3])
    return out


def pawn_disc(colors, state='idle', count=1, phase=0):
    out = Pixels(24, 24)
    if state in ('hover', 'selected'):
        out.paste(piece_outline(state), 0, 0)
    count = min(4, max(1, count))
    top_y = 12-(count-1)
    if phase:
        top_y -= 1
    for layer in range(count-1, -1, -1):
        y = top_y+layer*2
        disc(out, 12, y+1, 9, INK)
        disc(out, 12, y, 9, colors[0])
        disc(out, 12, y-1, 8, colors[1])
        out.line((6, y+5), (18, y+5), colors[2])
    disc(out, 12, top_y-1, 8, colors[2])
    disc(out, 12, top_y-1, 7, INK)
    out.line((7, top_y-7), (16, top_y-7), colors[3])
    horse(out, 6, top_y-7, colors)
    if count > 1:
        out.rect(8, 20, 9, 3, INK)
        for i in range(count):
            out.rect(9+i*2, 21, 1, 1, colors[3])
    return out


def enemy_board(kind, phase=0):
    out = Pixels(24, 24)
    if kind == 'goblin':
        out.poly([(9,12),(17,12),(20,14),(20,17),(18,18),(10,18),(8,16)], MINT[0])
        out.rect(10, 13, 8, 5, PANEL)
        out.rect(10, 14, 8, 1, GOLD[1])
        out.rect(10, 17, 8, 1, GOLD[2])
        out.rect(10, 18, 3, 3, MINT[1])
        out.rect(16, 18, 3, 3, MINT[1])
        out.rect(10, 20, 4, 1, INK)
        out.rect(16, 20, 4, 1, INK)
        # Spikes and long handle keep the club visible beside the head.
        out.line((6, 18), (5, 7), GOLD[1], 2)
        out.poly([(4,5),(5,4),(7,5),(7,11),(4,11)], MINT[1])
        out.rect(4, 5, 1, 6, MINT[2])
        for yy in (6, 9):
            out.rect(3, yy, 1, 1, GOLD[2])
            out.rect(7, yy, 1, 1, GOLD[2])
        out.rect(6, 15, 3, 2, MINT[1])
        cartouche(out, 9, 6, 11, 7, MINT[1], MINT[0], 2, 0)
        out.poly([(10,8),(9,4),(12,6),(13,8)], GOLD[2])
        out.poly([(17,8),(20,4),(20,7),(19,9)], GOLD[2])
        out.rect(12, 6, 5, 1, GOLD[1])
        out.rect(11, 8, 3, 1, INK)
        out.rect(16, 8, 3, 1, INK)
        out.rect(11, 9, 2, 1, MINT[3])
        out.rect(17, 9, 2, 1, MINT[3])
        out.rect(12, 11, 5, 1, INK)
        out.rect(12, 11, 1, 2, GOLD[2])
        out.rect(16, 11, 1, 2, GOLD[2])
        out.rect(18, 14, 2, 3, MINT[1])
    elif kind == 'tiger':
        out.rect(8, 18, 3, 3, SKY[1])
        out.rect(15, 18, 3, 3, SKY[1])
        out.rect(7, 20, 4, 1, INK)
        out.rect(15, 20, 4, 1, INK)
        out.poly([(8,12),(17,12),(21,14),(20,18),(16,19),(9,19),(4,17),(4,14)], SKY[1])
        cartouche(out, 4, 13, 5, 4, SKY[1], GOLD[2], 1, 0)
        cartouche(out, 17, 13, 4, 4, SKY[1], GOLD[2], 1, 0)
        out.line((10, 14), (15, 14), SKY[2])
        out.poly([(10,15),(13,17),(16,15),(15,18),(11,18)], GOLD[2])
        out.rect(12, 17, 2, 2, INK)
        out.poly([(6,4),(9,5),(12,4),(16,5),(19,4),(19,9),(18,12),
                  (15,13),(10,13),(6,11),(5,8)], GOLD[1])
        out.poly([(8,6),(12,5),(17,6),(18,9),(16,12),(9,12),(6,9)], RED[2])
        out.rect(6, 4, 2, 2, GOLD[2])
        out.rect(17, 4, 2, 2, GOLD[2])
        out.rect(12, 5, 1, 4, INK)
        out.rect(10, 6, 5, 1, INK)
        out.line((6, 8), (9, 9), INK)
        out.line((18, 8), (16, 9), INK)
        out.rect(8, 9, 2, 1, MINT[2])
        out.rect(15, 9, 2, 1, MINT[2])
        out.rect(9, 10, 8, 2, GOLD[2])
        out.rect(12, 10, 2, 1, RED[1])
        out.rect(11, 12, 4, 1, INK)
        out.rect(6, 10, 2, 1, INK)
        out.rect(18, 10, 1, 1, INK)
    else:
        out.rect(9, 19, 3, 2, INK)
        out.rect(14, 19, 3, 2, INK)
        out.poly([(9,12),(16,12),(18,14),(20,18),(18,19),(16,18),
                  (16,20),(9,20),(9,18),(7,19),(5,18),(7,14)], PANEL)
        out.line((8, 14), (6, 17), DUSK)
        out.line((17, 14), (19, 17), DUSK)
        out.line((10, 14), (13, 18), GOLD[1])
        out.line((16, 14), (13, 18), GOLD[1])
        out.rect(12, 18, 2, 2, GOLD[2])
        out.poly([(9,9),(16,9),(16,13),(14,15),(11,15),(9,13)], SKY[3])
        out.rect(9, 11, 1, 2, SKY[2])
        out.rect(10, 11, 2, 1, INK)
        out.rect(14, 11, 2, 1, INK)
        out.rect(10, 11, 1, 1, MINT[2])
        out.rect(14, 11, 1, 1, MINT[2])
        out.rect(12, 13, 2, 1, DUSK)
        out.line((8, 10), (8, 15), GOLD[1])
        out.line((17, 10), (17, 15), GOLD[1])
        out.poly([(4,9),(8,7),(9,4),(16,4),(17,7),(21,9),(20,10),(5,10)], INK)
        out.rect(10, 5, 6, 2, NIGHT)
        out.rect(10, 4, 5, 1, DUSK)
        out.rect(5, 9, 15, 1, GOLD[1])

    # Finish at native resolution: a 1 px rim must not become 2 px on export.
    pose = Pixels(48, 48)
    pose.paste(out, 0, -2*(phase % 2), 2)
    mask = {(x, y) for y in range(48) for x in range(48) if pose.data[(y*48+x)*4+3]}
    outline = {(x+dx, y+dy) for x, y in mask for dx in range(-2, 3) for dy in range(-2, 3)}
    rim = {(x-1, y-1) for x, y in outline} - outline
    result = Pixels(48, 48)
    for y, width in ((44,18),(45,26),(46,18)):
        result.rect(24-width//2, y, width, 1, INK)
    for x, y in outline:
        result.rect(x, y, 1, 1, INK)
    light = {'goblin': MINT[2], 'tiger': GOLD[2], 'reaper': SKY[2]}[kind]
    for x, y in rim:
        result.rect(x, y, 1, 1, light)
    result.paste(pose, 0, 0)
    return result


def enemy_portrait(kind):
    out = Pixels(48, 48)
    if kind == 'goblin':
        out.poly([(2,46),(3,35),(11,29),(18,28),(34,27),(44,33),(47,46)], INK)
        out.poly([(6,43),(7,35),(17,31),(32,31),(43,36),(44,46),(6,46)], PANEL)
        for x in (11, 19, 27, 35):
            cartouche(out, x, 35, 6, 6, MINT[0], GOLD[1], 1, 0)
            out.rect(x+2, 37, 2, 1, GOLD[2])
        out.line((11, 33), (39, 33), GOLD[1], 2)
        out.poly([(11,17),(14,11),(13,7),(19,9),(23,3),(27,7),(33,4),(34,9),
                  (41,7),(40,13),(45,16),(42,21),(43,28),(38,34),(21,35),(14,30)], INK)
        out.poly([(17,15),(22,11),(33,11),(39,16),(40,26),(35,31),(23,32),(17,27)], MINT[0])
        out.poly([(17,15),(12,13),(11,6),(15,10),(19,11),(22,16)], GOLD[1])
        out.poly([(18,14),(14,12),(13,8),(17,12),(21,14)], GOLD[2])
        out.poly([(34,14),(38,10),(41,4),(42,13),(39,18)], GOLD[2])
        out.rect(23, 10, 10, 4, GOLD[1])
        out.rect(26, 10, 4, 3, GOLD[2])
        out.line((18, 18), (24, 20), INK, 2)
        out.line((38, 18), (32, 20), INK, 2)
        out.rect(19, 21, 6, 2, MINT[2])
        out.rect(32, 21, 6, 2, MINT[2])
        out.rect(20, 21, 3, 1, MINT[3])
        out.rect(33, 21, 3, 1, MINT[3])
        out.poly([(27,21),(25,26),(31,26),(30,23)], MINT[1])
        out.rect(23, 28, 12, 3, INK)
        out.poly([(24,30),(24,26),(26,29)], GOLD[2])
        out.poly([(32,30),(34,26),(34,30)], GOLD[2])
        out.line((7, 41), (5, 7), GOLD[1], 2)
        cartouche(out, 1, 4, 9, 22, MINT[1], INK, 2, 0)
        out.rect(3, 6, 2, 17, MINT[2])
        for y in (8, 14, 20):
            out.rect(7, y, 2, 2, GOLD[2])
            out.rect(0, y-1, 2, 2, GOLD[2])
        out.rect(4, 33, 5, 4, MINT[1])
    elif kind == 'tiger':
        out.poly([(1,46),(2,31),(10,27),(38,27),(46,32),(47,47)], INK)
        out.poly([(3,44),(4,33),(12,29),(36,29),(44,34),(45,46)], SKY[1])
        for x in (5, 34):
            cartouche(out, x, 33, 9, 10, SKY[1], GOLD[2], 3, 0)
            out.line((x+2, 35), (x+6, 35), SKY[2])
            out.line((x+6, 35), (x+6, 39), SKY[2])
            out.rect(x+3, 38, 2, 2, GOLD[2])
        out.poly([(6,13),(5,4),(13,6),(18,3),(24,1),(30,4),(34,6),(42,3),
                  (43,13),(46,20),(41,31),(33,35),(15,35),(7,30),(3,23)], INK)
        out.poly([(8,13),(7,6),(13,9),(19,6),(25,4),(31,7),(35,9),(41,6),
                  (40,14),(43,21),(39,29),(32,32),(16,32),(9,28),(6,22)], GOLD[1])
        out.poly([(10,15),(15,10),(24,7),(33,11),(38,15),(39,24),(34,29),(16,29),(9,23)], RED[2])
        out.rect(8, 7, 3, 5, GOLD[2])
        out.rect(37, 7, 3, 5, GOLD[2])
        for yy, span in ((9,5),(12,4),(15,2)):
            out.rect(24-span, yy, span*2+1, 1, INK)
        out.rect(23, 8, 2, 10, INK)
        for x, direction in ((9,1),(38,-1)):
            out.line((x, 15), (x+direction*5, 18), INK, 2)
            out.line((x-1, 21), (x+direction*4, 22), INK)
            out.line((x, 25), (x+direction*3, 25), INK)
        out.rect(13, 19, 7, 2, INK)
        out.rect(29, 19, 7, 2, INK)
        out.rect(15, 19, 4, 1, MINT[2])
        out.rect(30, 19, 4, 1, MINT[2])
        out.poly([(15,23),(21,22),(24,25),(27,22),(34,23),(34,27),(29,29),(19,29),(14,26)], GOLD[2])
        out.poly([(21,22),(27,22),(25,25),(23,25)], RED[1])
        out.rect(20, 27, 10, 4, INK)
        out.rect(20, 27, 2, 2, GOLD[2])
        out.rect(28, 27, 2, 2, GOLD[2])
        out.rect(23, 30, 4, 1, RED[1])
        out.poly([(16,33),(24,37),(33,33),(30,39),(24,41),(18,38)], GOLD[2])
        out.rect(22, 39, 4, 5, INK)
        out.rect(23, 40, 2, 3, GOLD[2])
    else:
        out.poly([(1,47),(4,34),(14,29),(34,29),(44,35),(47,47)], INK)
        out.poly([(4,46),(7,36),(15,32),(23,43),(33,32),(41,36),(44,46)], PANEL)
        out.poly([(15,30),(24,39),(33,30),(31,37),(24,45),(18,38)], GOLD[1])
        out.poly([(17,31),(24,38),(31,31),(29,37),(24,42),(20,37)], NIGHT)
        out.poly([(14,15),(34,15),(33,28),(28,34),(21,34),(15,29)], INK)
        out.poly([(17,16),(31,16),(31,26),(27,31),(22,31),(18,27)], MINT[1])
        out.poly([(19,17),(23,17),(22,25),(20,27),(18,24)], MINT[2])
        out.rect(18, 20, 5, 2, INK)
        out.rect(27, 20, 4, 2, INK)
        out.rect(19, 20, 3, 1, MINT[2])
        out.rect(28, 20, 2, 1, MINT[2])
        out.line((25, 21), (24, 26), MINT[0])
        out.rect(22, 28, 7, 1, MINT[0])
        out.rect(23, 30, 5, 1, MINT[0])
        out.line((14, 17), (15, 34), GOLD[1])
        out.line((35, 17), (34, 34), GOLD[1])
        out.poly([(1,14),(12,9),(14,3),(18,1),(31,1),(34,4),(35,9),(47,14),(45,18),(4,18)], INK)
        out.poly([(15,4),(18,2),(30,2),(33,5),(33,10),(15,10)], NIGHT)
        out.rect(17, 3, 13, 1, DUSK)
        out.line((4, 14), (44, 14), DUSK)
        out.line((5, 17), (43, 17), GOLD[1])
        for x, y in ((8,38),(34,38),(12,43),(36,44)):
            out.line((x,y), (x+5,y), DUSK)
            out.rect(x+2, y-1, 2, 1, RIM)
        out.rect(22, 42, 5, 5, GOLD[1])
        out.rect(23, 43, 3, 3, GOLD[2])
        out.rect(24, 44, 1, 1, INK)
    return out


NODE_ICONS = {
    'start': ('#.....#','#######','.#...#.','.#...#.','.#...#.','.#...#.','##...##'),
    'gate': ('..###..','.#####.','#######','.#...#.','.#.#.#.','.#.#.#.','##...##'),
    'finish': ('..#.#..','.#####.','..###..','...#...','...#...','..###..','.#####.'),
    'special': ('...#...','.#.#.#.','..###..','#######','..###..','.#.#.#.','...#...'),
    'normal': ('.......','.......','..###..','..###..','..###..','.......','.......'),
    'extra': ('.......','...#...','...#...','.#####.','...#...','...#...','.......'),
    'branch': ('#.....#','##...##','#.#.#.#','...#...','...#...','...#...','...#...'),
    'blocked': ('#.....#','.#...#.','..#.#..','...#...','..#.#..','.#...#.','#.....#'),
    'bridge': ('.......','..###..','.#...#.','#.....#','#.#.#.#','#.#.#.#','.......'),
    'shortcut': ('...#...','..###..','.#####.','...#...','..###..','...#...','.......'),
    'hazard': ('...#...','..###..','..#.#..','.#...#.','.#.#.#.','#######','.......'),
    'favored': ('#.....#','##...##','.##.##.','..###..','...#...','...#...','.......'),
}


def node_disc(kind, colors):
    out = Pixels(16, 16)
    disc(out, 8, 9, 7, INK)
    disc(out, 8, 8, 7, GOLD[1])
    disc(out, 8, 7, 7, GOLD[2])
    disc(out, 8, 7, 6, GOLD[0])
    disc(out, 8, 7, 5, colors[0])
    out.line((5, 2), (11, 2), colors[1])
    for j, row in enumerate(NODE_ICONS[kind]):
        for i, ch in enumerate(row):
            if ch == '#':
                out.rect(5+i, 4+j, 1, 1, colors[2])
    out.rect(5, 13, 7, 1, GOLD[1])
    return out


def candidate_ring(phase=0, size=24):
    out = Pixels(size, size)
    c, r = size//2, size//2-2
    disc(out, c, c, r, MINT[1])
    disc(out, c, c, r-1, MINT[2 if phase == 0 else 3])
    disc(out, c, c, r-2, (0, 0, 0, 0))
    for x, y in ((c,1),(1,c),(size-3,c),(c,size-3)):
        out.rect(x, y, 2, 2, MINT[3 if phase == 0 else 1])
    return out


def route_strip(kind):
    out = Pixels(96, 24)
    width, color = {'outer': (2, SKY[1]), 'fast': (3, MINT[2]), 'detour': (1, GOLD[1])}[kind]
    for frame, (a, b) in enumerate((((0,12),(23,12)),((12,0),(12,23)),((0,0),(23,23)),((0,23),(23,0)))):
        cell = Pixels(24, 24)
        # Center every stroke; dashed detours remain readable without a colour cue.
        for i in range(24):
            if kind == 'detour' and i % 7 >= 4:
                continue
            x = round(a[0]+(b[0]-a[0])*i/23)
            y = round(a[1]+(b[1]-a[1])*i/23)
            cell.rect(x-width//2, y-width//2, width, width, color)
        if kind == 'fast':
            cell.line(a, b, MINT[3])
        out.paste(cell, frame*24, 0)
    return out


def lacquer_card(w, h, slot=False):
    out = Pixels(w, h)
    cartouche(out, 1, 1, w-3, h-4, INK, INK, 5, 2)
    cartouche(out, 2, 2, w-5, h-7, NIGHT, RIM, 4, 0)
    cartouche(out, 4, 4, w-9, h-11, PANEL if slot else INK, DUSK, 3, 0)
    for x, y, dx, dy in ((4,4,1,1),(w-6,4,-1,1),(4,h-10,1,-1),(w-6,h-10,-1,-1)):
        out.poly([(x,y),(x+dx*10,y),(x+dx*10,y+dy*2),(x+dx*3,y+dy*2),
                  (x+dx*3,y+dy*8),(x,y+dy*8)], GOLD[1])
        out.line((x,y), (x+dx*8,y), GOLD[2])
        out.line((x,y), (x,y+dy*6), GOLD[2])
        out.rect(x+dx*3, y+dy*3, 2, 2, GOLD[2])
    for y in range(17, h-15, 12):
        out.rect(5, y, 1, 1, MINT[2])
        out.rect(w-7, y, 1, 1, SKY[2])
    return out


def shop_counter():
    out = Pixels(320, 100)
    # A cropped stall keeps the open counter useful as a UI background strip.
    out.rect(6, 7, 308, 70, INK)
    out.rect(12, 10, 296, 64, NIGHT)
    for x in (13, 302):
        out.rect(x, 3, 5, 84, GOLD[0])
        out.rect(x, 3, 1, 84, GOLD[1])
    out.rect(3, 3, 314, 6, GOLD[0])
    out.rect(3, 3, 314, 1, GOLD[1])
    for x in range(23, 300, 44):
        pal = (MINT, RED, SKY, GOLD)[(x//44) % 4]
        out.rect(x+3, 9, 1, 7, GOLD[1])
        cartouche(out, x-1, 17, 11, 14, pal[1], INK, 3, 0)
        out.rect(x+1, 19, 7, 10, pal[2])
        out.rect(x+2, 21, 5, 5, pal[3])
        out.rect(x+1, 32, 6, 1, GOLD[1])
        out.rect(x+3, 33, 1, 4, pal[1])
    out.rect(8, 50, 304, 7, PANEL)
    out.rect(9, 50, 302, 1, GOLD[1])
    out.rect(10, 57, 300, 32, INK)
    out.rect(13, 60, 294, 23, GOLD[1])
    out.rect(14, 61, 292, 21, NIGHT)
    for x in (31, 126, 221):
        cartouche(out, x, 44, 69, 12, INK, GOLD[1], 3, 0)
        out.rect(x+3, 46, 63, 7, NIGHT)
    for x in (15, 299):
        out.rect(x, 58, 5, 5, GOLD[2])
        out.rect(x, 81, 5, 7, GOLD[2])
    stamp(out, 'diamond', 155, 68, GOLD[1])
    out.rect(6, 90, 308, 6, GOLD[0])
    out.rect(6, 90, 308, 1, GOLD[1])
    return out


def score_base(colors):
    out = Pixels(52, 33)
    cartouche(out, 1, 1, 50, 30, INK, GOLD[1], 4, 1)
    cartouche(out, 3, 3, 46, 26, INK, colors[1], 3, 0)
    out.rect(8, 7, 36, 19, INK)
    for x, y in ((4,4),(46,4),(4,27),(46,27)):
        out.rect(x, y, 2, 2, GOLD[2])
    return out


def score_flames(colors, tier=2, overlay=False):
    out = Pixels(72*4, 49)
    for frame in range(4):
        cell = Pixels(72, 49)
        if not overlay:
            cell.paste(score_base(colors), 10, 8)
        for edge in range(4):
            length = 52 if edge < 2 else 29

            def flame_poly(points, color):
                transformed = []
                for u, depth in points:
                    transformed.append((10+u, 9-depth) if edge == 0 else
                                       (10+u, 38+depth) if edge == 1 else
                                       (11-depth, 10+u) if edge == 2 else (60+depth, 10+u))
                cell.poly(transformed, color)

            flame_poly([(0,0),(length,0),(length,2),(0,2)], colors[1])
            for i, u in enumerate(range(3, length-2, 7)):
                beat = (i*3+frame*2+edge) % 5
                height = min(7, 2+tier+(beat*(tier+1))//3)
                curl = (-2,-1,2,1)[(i+frame+edge) % 4]
                flame_poly([(u-3,0),(u+3,0),(u+2,height//2),
                            (u+curl+1,height-1),(u+curl,height),
                            (u+curl-1,height-2),(u-1,height//2)], colors[1])
                flame_poly([(u-2,0),(u+2,0),(u+1,height//2),
                            (u+curl,height-1),(u-1,2)], colors[2])
                flame_poly([(u-1,0),(u+1,0),(u,height//2+1)], colors[3])
                if beat == 4 and tier > 1:
                    flame_poly([(u+curl, height+1),(u+curl+1,height+1),
                                (u+curl+1,height+2),(u+curl,height+2)], colors[2])
        # The glyph rectangle is untouched in both base and overlay variants.
        out.paste(cell, frame*72, 0)
    return out


SHEET_FONT = {
    'A':'010/101/111/101/101','B':'110/101/110/101/110','C':'011/100/100/100/011',
    'D':'110/101/101/101/110','E':'111/100/110/100/111','F':'111/100/110/100/100',
    'G':'011/100/101/101/011','H':'101/101/111/101/101','I':'111/010/010/010/111',
    'J':'001/001/001/101/010','K':'101/101/110/101/101','L':'100/100/100/100/111',
    'M':'101/111/111/101/101','N':'101/111/111/111/101','O':'010/101/101/101/010',
    'P':'110/101/110/100/100','Q':'010/101/101/111/011','R':'110/101/110/101/101',
    'S':'011/100/010/001/110','T':'111/010/010/010/010','U':'101/101/101/101/111',
    'V':'101/101/101/101/010','W':'101/101/111/111/101','X':'101/101/010/101/101',
    'Y':'101/101/010/010/010','Z':'111/001/010/100/111','0':'111/101/101/101/111',
    '1':'010/110/010/010/111','2':'110/001/010/100/111','3':'110/001/010/001/110',
    '4':'101/101/111/001/001','5':'111/100/110/001/110','6':'011/100/111/101/111',
    '7':'111/001/010/010/010','8':'111/101/111/101/111','9':'111/101/111/001/110',
    '-':'000/000/111/000/000','.':'000/000/000/000/010','/':'001/001/010/100/100',
    '+':'000/010/111/010/000',':':'000/010/000/010/000',
}


def sheet_label(out, text, x, y, scale=1, color=SKY[2]):
    for ch in text.upper():
        for j, row in enumerate(SHEET_FONT.get(ch, '000/000/000/000/000').split('/')):
            for i, bit in enumerate(row):
                if bit == '1':
                    out.rect(x+i*scale, y+j*scale, scale, scale, color)
        x += 4*scale


def v2_main():
    review = DESIGN.parent / 'art-review'
    review.mkdir(parents=True, exist_ok=True)
    written, gallery = [], []

    def emit(name, image, role, old=None, show=True, scale=2):
        image.save(name, scale=scale)
        display = Pixels(image.w*scale, image.h*scale)
        display.paste(image, 0, 0, scale)
        colors = {tuple(image.data[i:i+3]) for i in range(0, len(image.data), 4) if image.data[i+3]}
        written.append((name, display.w, display.h, role, len(colors), old))
        if show:
            gallery.append((name, display))
        return display

    ramps = (('gold', GOLD), ('mint', MINT), ('sky', SKY), ('red', RED))
    pieces = Pixels(24*6, 24*4)
    for row, (name, pal) in enumerate(ramps):
        for col, (state, count) in enumerate((('idle',1),('hover',1),('selected',1),('idle',2),('idle',3),('idle',4))):
            pieces.paste(pawn_disc(pal, state, count), col*24, row*24)
    emit('pieces-disc-v2.png', pieces, '말 4색 / 열: 기본·호버·선택·2개·3개·4개 / 48×48 셀')
    emit('fx-piece-hover.png', piece_outline('hover'), '말 호버 외곽선 / 내부 투명')
    emit('fx-piece-selected.png', piece_outline('selected'), '말 선택 외곽선 / 내부 투명')

    for key in ('goblin', 'tiger', 'reaper'):
        idle = Pixels(96, 48)
        for frame in range(2):
            idle.paste(enemy_board(key, frame), frame*48, 0)
        emit(f'enemy-{key}-idle.png', idle, '적 보드 대기 2프레임 / 각 48×48', scale=1)
        emit(f'enemy-{key}-portrait.png', enemy_portrait(key), '적 흉상 초상화 / 96×96')

    data = json.loads((DESIGN / 'game-data.json').read_text(encoding='utf-8-sig'))
    # Keep the existing five rows and eight frames for current readers.
    for key, pal in (('pawn',MINT),('scout',SKY),('trailScout',GOLD),
                     ('goblin',None),('tiger',None),('reaper',None)):
        entry = data['presentation']['sprites']['objects'][key]
        rows = entry['clips']
        cell_size = 24 if pal else 48
        unit = cell_size//24
        image = Pixels(max(v['frames'] for v in rows.values())*cell_size, (max(v['row'] for v in rows.values())+1)*cell_size)
        for clip, values in rows.items():
            for frame in range(values['frames']):
                phase = (frame*2//values['frames']) % 2
                pose = pawn_disc(pal, phase=phase if clip == 'move' else 0) if pal else enemy_board(key, phase)
                cell = Pixels(cell_size, cell_size)
                dx = (0,1,2,1,0,-1,0,0)[frame % 8] if clip == 'attack' else -1 if clip == 'hit' and phase == 0 else 0
                dy = phase if clip == 'move' and pal else 0
                if clip == 'defeat':
                    # Fade in whole grid cells, without adding blended palette colours.
                    for yy in range(pose.h):
                        if (yy//unit) % 4 < min(4, frame//2):
                            pose.rect(0, yy, pose.w, 1, (0,0,0,0))
                cell.paste(pose, dx*unit, dy*unit)
                image.paste(cell, frame*cell_size, values['row']*cell_size)
        name = 'sprites/'+Path(entry['file']).name
        emit(name, image, f'기존 {key} 동작 시트 / 행·프레임 메타데이터 유지', name, scale=2 if pal else 1)

    node_files = {
        'tile-normal-v2.png': ('normal',STONE), 'tile-corner-v2.png': ('special',SKY),
        'tile-blocked-v2.png': ('blocked',RED), 'tile-bridge-v2.png': ('bridge',SKY),
        'tile-shortcut-v2.png': ('shortcut',MINT), 'tile-special-v2.png': ('special',MINT),
        'tile-event-v2.png': ('special',GOLD), 'tile-center-v2.png': ('special',SKY),
        'tile-gate-v2.png': ('gate',SKY), 'tile-finish-v2.png': ('finish',RED),
        'tile-hazard-v2.png': ('hazard',RED), 'tile-favored-v2.png': ('favored',MINT),
        'tile-start-v2.png': ('start',MINT), 'tile-extra-v2.png': ('extra',SKY),
        'tile-branch-v2.png': ('branch',MINT),
    }
    new_nodes = {'tile-start-v2.png','tile-extra-v2.png','tile-branch-v2.png'}
    for name, (kind, pal) in node_files.items():
        emit(name, node_disc(kind, pal), '보드 노드 픽토그램: '+kind, None if name in new_nodes else name)
    reach = Pixels(48, 24)
    for frame in range(2):
        reach.paste(candidate_ring(frame), frame*24, 0)
    emit('tile-candidate-ring-v2.png', reach, '도달 후보 투명 링 2프레임 / 각 48×48')
    emit('fx-dest-ring.png', candidate_ring(size=18), '기존 도착 후보 링 / 투명 중심', 'fx-dest-ring.png')
    for kind, role in (('outer','외곽길 / 4px 청색 실선'),('fast','빠른길 / 6px 민트 실선+밝은 중심'),('detour','우회길 / 2px 황동 점선')):
        emit(f'route-{kind}-segments.png', route_strip(kind), role+' / 열: 가로·세로·하향대각·상향대각')

    for name, pal in (('blue',SKY), ('red',RED)):
        base = f'ui-score-{name}.png'
        emit(base, score_base(pal), '점수판 정적 바탕 / 숫자 영역 INK 단색', base)
        full = f'flame-box-{name}.png'
        emit(full, score_flames(pal), '점수판+네 변 불꽃 / 4프레임 / 각 144×98', full)
        for tier in (1,2,3):
            emit(f'flame-box-{name}-{tier}.png', score_flames(pal, tier), f'점수판+네 변 불꽃 강도 {tier} / 4프레임')
            overlay = f'flame-overlay-{name}-{tier}.png'
            emit(overlay, score_flames(pal, tier, True), f'네 변 불꽃 투명 오버레이 강도 {tier} / 4프레임', overlay)

    emit('ui-shop-counter.png', shop_counter(), '등롱 상점 카운터 배경 스트립 / 3개 진열 구획')
    emit('ui-shop-slot.png', lacquer_card(64,48,True), '상점 아이템 슬롯 판 / 흑칠·황동')
    emit('ui-shelf-card.png', lacquer_card(79,78,True), '기존 상점 진열 카드 / 슬롯 판과 동일 재료', 'ui-shelf-card.png')
    emit('ui-card-surface.png', lacquer_card(80,96), '카드 프레임 / 흑칠·황동 모서리 / 중앙 INK 단색', 'ui-card-surface.png')

    # Shelf packing keeps every emitted PNG visible at exactly 2x native size.
    width, x, y, row_h = 1024, 24, 104, 0
    placements = []
    for name, image in gallery:
        block_w = max(image.w+20, len(name)*4+12)
        if x+block_w > width-24:
            x, y, row_h = 24, y+row_h+24, 0
        placements.append((name,image,x,y))
        row_h = max(row_h, image.h+20)
        x += block_w
    contact = Pixels(width, y+row_h+28)
    contact.rect(0,0,contact.w,contact.h,NIGHT)
    sheet_label(contact, 'YUTOCHESS / LACQUER V2.1', 24, 16, 3, GOLD[2])
    sheet_label(contact, 'NATIVE ASSETS X2 / NIGHT / ENEMIES: 2PX INK + 1PX NW RIM', 24, 42)
    for n, (name, pal) in enumerate(ramps):
        xx = 24+n*160
        sheet_label(contact, name, xx, 62)
        for i, color in enumerate(pal):
            contact.rect(xx+i*24, 73, 22, 10, color)
    for name, image, xx, yy in placements:
        sheet_label(contact, name, xx, yy)
        contact.paste(image, xx, yy+12)
    contact.save(review / 'lacquer-v2-sheet.png', scale=2)

    lines = [
        '# 윷토체스 흑칠 픽셀 아트 v2', '',
        '사용자 승인 범위의 코드 드로잉이다. 외부 이미지·폰트·라이브러리를 사용하지 않는다. 기존 Pixels 클래스와 팔레트 상수를 그대로 사용한다.', '',
        '재생성: `python run-test/make_lacquer_art.py`. 이번 실행은 PNG와 이 문서만 생성한다. 기존 main 함수는 보존하며 진입점은 v2_main이다.', '',
        '## 참조와 적용', '',
        '| Meshy 참조 | 적용한 형태·모티프 |', '|---|---|',
        '| pieces/image_0.png | 원형 말, 말머리 문장, 금·민트·청·적 4색 |',
        '| enemies/image_0.png | 방망이·뿔 도깨비, 줄무늬 호랑이 수호자, 검은 갓 저승사자 |',
        '| tiles/image_0.png | 황동 테두리 원반, 문·분기 등 픽토그램. 글자는 그리지 않음 |',
        '| shop/image_0.png | 등롱·흑칠 카운터·3개 진열 구획 |',
        '| cardframe/image_0.png | 어두운 칠 표면과 황동 모서리, 민트·청색 작은 상감 |',
        '| scorebox/image_0.png | 청·적 점수 상자와 가장자리 불꽃. 숫자 공간은 평면으로 재구성 |', '',
        '참조 이미지의 회색 배경·검은 결손·노이즈는 복사하지 않았다. 베이지·한지 배경은 사용하지 않는다. LIGHT 상수는 v2에서 사용하지 않는다. GOLD는 금속 장식과 금색 말·호랑이 강조에 사용한다.', '',
        '## 격자·시트 계약', '',
        '- 모든 v2 에셋은 논리 픽셀 1개를 2×2 불투명 픽셀로 저장한다. 안티앨리어싱·반투명·보간은 없다.',
        '- 말 시트: 288×192. 행은 GOLD, MINT, SKY, RED. 열은 기본, 호버, 선택, 2개 겹침, 3개 겹침, 4개 겹침. 각 셀 48×48. 겹침 개수는 아래쪽 점으로도 구분한다.',
        '- 적 대기 시트: 96×48, 왼쪽부터 대기 0·1. 초상화: 96×96. 기존 Play 시트는 384×240과 5행·8프레임을 유지한다. 행은 game-data.json의 clips.row를 따른다.',
        '- 기존 말 연결: pawn=MINT, scout=SKY, trailScout=GOLD. RED 말은 통합 시트에 제공하며 연결 코드는 수정하지 않는다.',
        '- 노드 32×32. 분기는 Y 모양, 추가 칸은 + 픽토그램, 완주는 트로피, 출발·관문은 서로 다른 문 형태다.',
        '- 경로 시트: 192×48, 각 셀 48×48. 가로·세로·하향대각·상향대각 순. 외곽길 4px 청색 실선, 빠른길 6px 민트 실선과 밝은 중심, 우회길 2px 황동 점선.',
        '- 점수 바탕 104×66, 불꽃 스트립 576×98 = 144×98 셀 4개. 기존 종횡비와 프레임 수를 유지하고 해상도만 2배로 맞췄다.',
        '- 불꽃 상·하·좌·우 모두 프레임마다 패턴이 바뀐다. 강도 1~3은 불꽃 길이만 바꾼다. 셀 내부 x=36..107, y=30..67은 INK 단색이며 오버레이에서는 투명하다.',
        '- 카드 중앙은 INK 단색 불투명 바탕이다. 투명 창이 필요한 렌더러는 별도 마스크가 필요하다.',
        f'- 종합 시트: {contact.w*2}×{contact.h*2}. 모든 생성 에셋을 원본 PNG의 정확히 2배로 NIGHT 위에 합성했다. 영문 파일 라벨은 검토 시트에만 표시한다.', '',
        '## 팔레트', '',
        '색 수는 투명색을 제외한 실제 RGB 수다. 적은 보드 2프레임·초상화 각각 10색 이하로 그린다. 위상 변화는 기존 색만 사용한다.', '',
        '| 상수 | RGB 또는 RGB 램프 |', '|---|---|',
    ]
    for name in ('INK','NIGHT','PANEL','RIM','DUSK','GOLD','MINT','SKY','RED','STONE'):
        lines.append(f'| {name} | `{globals()[name]}` |')
    lines += ['', '## 기록한 파일', '',
              '루트 경로는 `docs/detailed-design/assets/lacquer/`다. 아래 표는 이번 실행에서 기록한 전체 PNG 목록이다.', '',
              '| 파일 | 크기 px | 색 수 | 역할 |', '|---|---:|---:|---|']
    for name, w, h, role, count, old in written:
        lines.append(f'| `{name}` | {w}×{h} | {count} | {role} |')
    lines += ['', '추가 산출물: `run-test/make_lacquer_art.py`, `docs/art-review/lacquer-v2-sheet.png`, `docs/art-review/lacquer-v2.md`.', '',
              '## 기존 이름 → 새 결과', '', '| 기존 경로 | 기록 경로 |', '|---|---|']
    for name, w, h, role, count, old in written:
        if old:
            lines.append(f'| `{old}` | `{name}` (같은 이름으로 교체) |')
    lines += ['', '나머지 표 항목은 새 파일이다. 기존 파일을 삭제하지 않는다. 요청 밖의 배경·버튼·기타 효과·윷·수문장 시트는 다시 생성하지 않는다.', '',
              '## 수행 범위와 사용자 확인', '',
              '- 수행: 코드 드로잉, PNG 재생성, 픽셀 산출물의 종합 시트 작성.',
              '- 미수행: 게임 연결 코드·메타데이터 수정, 게임 실행, 빌드, 테스트, 커밋.',
              '- 보호 범위: app.py, boxing-game.js, engine.py, boxing-core.js, game-data.json은 수정하지 않았다. 다른 에이전트의 보드 작업은 보존한다.',
              '- 새 파일은 제공 상태다. 현재 코드에 이름이 없는 적 초상화·말 통합 시트·경로·상점 스트립은 보드 담당 에이전트가 연결해야 한다.',
              '- 현재 app.py에는 선택적 v2 파일 우선 탐색이 있다. 해당 선택 파일이 나중에 추가되면 같은 역할의 기존 이름 PNG보다 우선할 수 있다. 이 작업에서는 별칭이나 연결 코드를 만들지 않는다.',
              '- 사용자가 확인할 항목: 48px에서 말머리·방망이·줄무늬·갓 구분, 선택 외곽선과 후보 링 겹침, 4프레임 불꽃의 네 변 움직임, 숫자·카드 본문 가독성, 기존 시트 클립 방향.',
              '- 삭제 후보 임시 파일: 없음. 참조 이미지와 기존 리소스는 보존한다.', '']
    notes = review / 'lacquer-v2.md'
    previous = notes.read_text(encoding='utf-8-sig') if notes.exists() else '\n'.join(lines)
    heading = '\n## v2.1 수정\n'
    previous = previous.split(heading, 1)[0]
    revision = [
        heading,
        '- 대상: `enemy-goblin-idle.png`, `enemy-tiger-idle.png`, `enemy-reaper-idle.png`와 대응하는 `sprites/goblinPlay.png`, `sprites/tigerPlay.png`, `sprites/reaperPlay.png`.',
        '- 원형 플레이어 말과 구분되도록 어깨·몸통·다리 또는 도포를 갖춘 직립형 캐릭터로 수정했다. 발밑에는 26×3px의 작은 먹색 타원 그림자를 고정했다.',
        '- 캐릭터 외곽은 48×48px 셀의 폭·높이 약 80%를 사용한다. 전체 몸체가 두 대기 프레임 사이에서 2px 위아래로 이동하며 그림자는 움직이지 않는다.',
        '- 최종 PNG 해상도에서 2px INK 외곽선과 좌상단 방향의 1px 빛 테두리를 추가했다. 도깨비는 MINT[2], 호랑이는 GOLD[2], 저승사자는 SKY[2]를 사용한다.',
        '- 도깨비의 방망이·뿔, 호랑이의 이마·볼 줄무늬와 금테 청색 갑옷, 저승사자의 검은 갓·창백한 SKY[3] 얼굴·민트색 발광 눈을 유지·강조했다. 흉상 초상화는 변경하지 않았다.',
        '- v2 격자 계약의 예외: 적 보드 PNG는 몸체의 2×2px 격자를 유지하되 외곽선·빛 테두리는 최종 48px 해상도에서 그린다. 안티앨리어싱·반투명·새 색상은 사용하지 않는다.',
        '- 대기 시트 96×48px와 기존 Play 시트 384×240px의 셀 크기·행·프레임 수를 유지했다. 위 v2 표의 적 보드 색 수는 최초 기록이며, 수정본의 실제 RGB 수는 아래 표를 따른다.',
        '', '| 파일 | 크기 px | 색 수 (투명 제외) |', '|---|---:|---:|',
    ]
    for name, w, h, role, count, old in written:
        if (name.startswith('enemy-') and '-idle.' in name) or name in ('sprites/goblinPlay.png','sprites/tigerPlay.png','sprites/reaperPlay.png'):
            revision.append(f'| `{name}` | {w}×{h} | {count} |')
    revision += [
        '', '- 재생성: `python run-test/make_lacquer_art.py`. 종합 시트 제목은 v2.1로 갱신하고 NIGHT 배경 위에 수정된 적을 합성했다.',
        '- 코드 수정은 `run-test/make_lacquer_art.py` 한 파일에 한정했다. 문서는 UTF-8 BOM을 유지한다. 게임 실행·빌드·테스트·커밋은 수행하지 않았다.',
        '- 사용자 테스트: 게임에서 48px 적 3종을 야간 보드의 원형 말 옆에 놓고, 갓·방망이·줄무늬와 좌상단 빛 테두리의 구분 및 2px 대기 이동을 확인한다.',
        '- 삭제 후보 임시 파일: 없음.',
    ]
    notes.write_text(previous + '\n'.join(revision) + '\n', encoding='utf-8-sig')
    print(f'Wrote {len(written)} asset PNGs; contact sheet {contact.w*2}x{contact.h*2}; Korean notes.')
    for name, w, h, role, count, old in written:
        if name.startswith('enemy-') or name in ('sprites/goblinPlay.png','sprites/tigerPlay.png','sprites/reaperPlay.png'):
            print(f'{name}: {w}x{h}, {count} colours')


if __name__ == '__main__':
    v2_main()

