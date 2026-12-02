"""화면 틀 v2. 좌표는 1280×900 화면의 왼쪽 아래 기준이다."""
from dataclasses import dataclass

WIDTH, HEIGHT, SCALE = 1280, 900, 3


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    def contains(self, other):
        return (self.x <= other.x and self.y <= other.y and
                other.x + other.w <= self.x + self.w and
                other.y + other.h <= self.y + self.h)

    def overlaps(self, other):
        return (max(self.x, other.x) < min(self.x + self.w, other.x + other.w) and
                max(self.y, other.y) < min(self.y + self.h, other.y + other.h))


SCREEN = Rect(0, 0, WIDTH, HEIGHT)
PLAY = {
    'board': Rect(16, 196, 744, 688), 'hand': Rect(16, 16, 744, 168),
    'head': Rect(776, 812, 488, 72), 'score': Rect(776, 740, 488, 60),
    'boxes': Rect(776, 548, 488, 180), 'chips': Rect(776, 508, 488, 32),
    'tray': Rect(776, 340, 488, 156), 'resources': Rect(776, 260, 488, 68),
    'action': Rect(776, 16, 488, 232),
}
SIDEBAR = Rect(16, 16, 272, 868)
CARDS = tuple(Rect(304 + i * 332, 96, 296, 620) for i in range(3))
CARD_AREA = Rect(304, 96, 960, 740)
MENU_ACTION = Rect(304, 16, 960, 64)
RESULT = Rect(304, 160, 672, 600)
RESULT_ACTION = Rect(304, 80, 672, 64)
NOTICE = Rect(16, 196, 744, 48)


def board_geometry(board):
    """112px 간격의 6×6 격자. 관문 꼬리도 오른쪽 아래 안에 둔다."""
    ox, oy, step = 108, 840, 112
    points = {n['id']: (round(ox + n['x'] * step), round(oy - n['y'] * step))
              for n in board['nodes']}
    # 출발과 별개인 관문·완주는 이동 판정은 유지하고 표시 위치만 분리한다.
    points.update(G=(612, 336), END=(556, 336))
    return points, (ox, oy, 0, 0, step, step)


def score_text(value, multiplier=False):
    """44px 숫자 자리에서 3배 글리프를 줄이지 않고 축약한다."""
    sign = '×' if multiplier else ''
    value = float(value)
    text = f'{value:g}' if multiplier else f'{round(value):,}'
    width = lambda s: sum(12 if c == '만' else 8 for c in s)
    if len(sign + text) <= 5 and width(sign + text) <= 44:
        return sign + text
    # 쉼표를 빼면 들어가는 수를 먼저 보존한다.
    plain = text.replace(',', '')
    if len(sign + plain) <= 5 and width(sign + plain) <= 44:
        return sign + plain
    if multiplier:
        for precision in (2, 1, 0):
            short = f'{value:.{precision}f}'.rstrip('0').rstrip('.') if precision else f'{value:.0f}'
            if len(sign + short) <= 5 and width(sign + short) <= 44:
                return sign + short
    unit = value / 10000
    for precision in (1, 0):
        short = f'{unit:.{precision}f}'.rstrip('0').rstrip('.') if precision else f'{unit:.0f}'
        result = sign + short + '만'
        if len(result) <= 5 and width(result) <= 44:
            return result
    # shortcut: 9999만을 넘는 표시는 포화한다. 더 큰 런을 지원하면 억 글리프를 추가한다.
    return '-999만' if value < 0 else sign + ('999만' if multiplier else '9999만')


def morph_frame(elapsed, duration, tier, reduced=False):
    if reduced or elapsed < 0 or elapsed >= duration:
        return 'box', 0
    ignite, settle = 6 / 16, 6 / 16
    # burn은 7번까지 재생한 경계에서만 settle로 넘어간다.
    loops = max(1, round(max(0, duration - ignite - settle) / .8))
    burn_end = ignite + loops * .8
    if elapsed < ignite:
        return f'ignite-t{tier}', min(5, int(elapsed * 16))
    if elapsed < burn_end:
        return f'burn-t{tier}', int((elapsed - ignite) * 10) % 8
    return f'settle-t{tier}', min(5, int((elapsed - burn_end) * 16))
