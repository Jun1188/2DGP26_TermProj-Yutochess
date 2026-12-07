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
    # 손패는 예전 화면처럼 하단 전체 폭 트레이를 쓴다. 행동 버튼도 그 안 아래 줄에 둔다.
    'board': Rect(16, 284, 744, 600), 'hand': Rect(24, 16, 1232, 256),
    'head': Rect(776, 812, 488, 72), 'score': Rect(776, 740, 488, 60),
    'boxes': Rect(776, 548, 488, 180),
    # 전용 조작 패널: 위 상태 띠, 릴 4칸, 아래 [선택][리롤][확정], 오른쪽 레버. 자원은 머리 줄로 옮겼다.
    'tray': Rect(776, 284, 488, 256), 'controls': Rect(792, 300, 368, 51),
    'action': Rect(168, 20, 1064, 40),
}
BATTLE = {
    'stage': Rect(208, 644, 360, 168),
    'player_hp': Rect(64, 568, 240, 18), 'enemy_hp': Rect(520, 568, 192, 18),
    'preview': Rect(40, 420, 696, 52),
    'attack': Rect(40, 354, 336, 56), 'defend': Rect(400, 354, 336, 56),
}
SIDEBAR = Rect(16, 16, 272, 868)
CARDS = tuple(Rect(304 + i * 332, 96, 296, 620) for i in range(3))
CARD_AREA = Rect(304, 96, 960, 740)
MENU_ACTION = Rect(304, 16, 960, 64)
RESULT = Rect(304, 160, 672, 600)
RESULT_ACTION = Rect(304, 80, 672, 64)
# 알림은 손패 트레이 윗줄에 띄운다. 선택 카드의 아래 꼬리표(최대 y 229)와 겹치지 않는다.
NOTICE = Rect(168, 232, 1064, 38)
# 집은 패(들어 올린 패)의 높이. 추천 명패(22px)가 알림 띠(y 232)에 닿지 않는 최대치.
PICK_LIFT = 14


# 하단 트레이 복원으로 보드 높이가 600이 되어 칸 간격을 112에서 100으로 줄였다.
# 2026-12-07: 테두리 모서리 매듭(약 39px)이 위쪽 줄 칸을 가려 92로 줄였다. 위아래 여백 32 → 52px.
# 2026-12-07(2): 실제 테두리는 사방 24px × 3 = 72px 두께라 92에서도 위·아래 줄이 20px 가렸다.
# 80으로 줄여 6×6 칸이 테두리 안쪽(600×456)에 10px 여유를 두고 들어가게 한다.
BOARD_STEP = 80


def board_geometry(board):
    """보드 영역 가운데에 놓는 6×6 격자. 관문 꼬리도 오른쪽 아래 안에 둔다."""
    area = PLAY['board']
    step = BOARD_STEP
    ox = round(area.cx - 2.5 * step)
    oy = round(area.cy + 2.5 * step)
    points = {n['id']: (round(ox + n['x'] * step), round(oy - n['y'] * step))
              for n in board['nodes']}
    # 출발과 별개인 관문·완주는 이동 판정은 유지하고 표시 위치만 분리한다.
    points.update(G=(round(ox + 4.5 * step), round(oy - 4.5 * step)),
                  END=(round(ox + 4 * step), round(oy - 4.5 * step)))
    return points, (ox, oy, 0, 0, step, step)


def hand_page(count, requested):
    pages = max(1, (count + 6) // 7)
    page = requested % pages
    return min(page * 7, max(0, count - 7)), page, pages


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


def morph_frame(elapsed, duration, tier, reduced=False, frames=(6, 8, 6), fps=(16, 10, 16)):
    """점화·연소·잦아듦 프레임. 기본값은 v5(6·8·6프레임), v5x는 8·12·8프레임 12fps."""
    if reduced or elapsed < 0 or elapsed >= duration:
        return 'box', 0
    ignite, burn, settle = frames[0] / fps[0], frames[1] / fps[1], frames[2] / fps[2]
    # burn은 한 바퀴를 마친 경계에서만 settle로 넘어간다.
    loops = max(1, round(max(0, duration - ignite - settle) / burn))
    burn_end = ignite + loops * burn
    if elapsed < ignite:
        return f'ignite-t{tier}', min(frames[0] - 1, int(elapsed * fps[0]))
    if elapsed < burn_end:
        return f'burn-t{tier}', int((elapsed - ignite) * fps[1]) % frames[1]
    return f'settle-t{tier}', min(frames[2] - 1, int((elapsed - burn_end) * fps[2]))
