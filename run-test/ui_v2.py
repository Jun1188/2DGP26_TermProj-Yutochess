"""기존 Game·입력 처리를 사용하는 v2 화면. 개발자·상세 패널은 App에 남긴다."""
import math

from engine import SHARED
from layout import (Rect, SCREEN, PLAY, BATTLE, SIDEBAR, CARDS, CARD_AREA, MENU_ACTION,
                    RESULT, RESULT_ACTION, NOTICE, PICK_LIFT, board_geometry, score_text, morph_frame)
from view_model import snapshot_layers, visible_layers
from combat_juice import (TRAIL_HOLD_COLOR, TRAIL_DECAY_COLOR, LOOT_BEAM, SUMMON_SLOT_FRAME, drop_asset,
                          hero_asset, intent_asset, intent_label)
import units_v6
import loot_skills
import waves_v6
import procgen_v6
import flow_bt
import skill_deck_v6

INK, MUTED, GOLD = (246, 238, 220), (120, 127, 150), (253, 199, 73)
MINT, TEAL, ORANGE, DARK = (171, 226, 185), (2, 70, 74), (232, 92, 52), (14, 16, 26)
ASSETS = SHARED / 'assets' / 'pixel-v2'
PLAY_PHASES = ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE', 'RESOLVE', 'COMBAT')
# v3의 더하기와 곱은 단위가 다르므로 단계도 따로 정한다.
ADD_FLAME_THRESHOLDS = (100, 300)
MULT_FLAME_THRESHOLDS = (2.0, 4.0)
HUD_COLUMN = Rect(776, 284, 488, 600)
# 점수 세 상자(규칙 v5): 빨강 A, 파랑 B, 금색 보너스. 원래 두 상자(824·1048)를 왼쪽으로 당겨 금색 칸을 만든다.
BOX_X = dict(cell=780, yut=972, bonus=1164)
# 점수 상자 불꽃 세트. v5x(상자 전체를 감싸는 확장판)가 있으면 쓰고, 없으면 v5를 쓴다.
FLAME_V5 = dict(prefix='scoremorph-v5', frames=(6, 8, 6), fps=(16, 10, 16), digits_y=554)
FLAME_V5X = dict(prefix='scoremorph-v5x', frames=(8, 12, 8), fps=(12, 12, 12), digits_y=548)
ROUTE_KEYS = 'abc'
DIRECTIONS = ('e', 'ne', 'n', 'nw', 'w', 'sw', 's', 'se')


def heading(ax, ay, bx, by):
    """화면 좌표(y 위쪽)의 진행 방향을 8방위 이름으로 바꾼다."""
    angle = math.degrees(math.atan2(by - ay, bx - ax)) % 360
    return DIRECTIONS[int((angle + 22.5) // 45) % 8]


def bar_kind(ax, ay, bx, by):
    if abs(by - ay) < 1:
        return 'h'
    if abs(bx - ax) < 1:
        return 'v'
    return 'ne' if (bx - ax) * (by - ay) > 0 else 'se'


# ── v6 화면 도우미(2026-12-12, docs/architecture/v6-contract.md) ──────────────
V6_RARITY = {'common': '일반', 'rare': '희귀', 'epic': '영웅', 'legendary': '전설'}
V6_RARITY_BAND = {'common': 'normal', 'rare': 'elite', 'epic': 'boss'}
V6_COMBO = {'royal': '로얄', 'square': '사방', 'triad': '삼연', 'twinUpper': '쌍상'}
V6_ACTION = {'attack': '공격', 'defend': '방어'}
# 기술 이펙트 이름 → 24px 기술 아이콘(v6/skill-*.png). 방어 기술은 방패 아이콘.
V6_SKILL_ICON = {'vfx-flame-burst': 'skill-flame', 'vfx-jade-pierce': 'skill-pierce',
                 'vfx-gold-chain': 'skill-chain', 'vfx-crimson-cleave': 'skill-strike'}
# 그림이 없는 원형(해태 수문·전직 원형 등)은 기존 말 그림으로 대신한다. 수호 계열은 b, 영웅 수호는 d.
V6_FALLBACK_PIECE = {'haetae_guard': 'd'}


def josa(word, pair='이가'):
    """받침에 맞는 조사(이/가, 을/를, 은/는, 과/와). 한글이 아니면 받침 없음으로 본다."""
    last = word[-1] if word else ''
    batchim = '가' <= last <= '힣' and (ord(last) - 0xAC00) % 28 != 0
    return word + (pair[0] if batchim else pair[1])


def v6_rarity_color(rarity):
    return {'rare': MINT, 'epic': GOLD, 'legendary': ORANGE}.get(rarity, INK)


def v6_skill(game, skill_id):
    return loot_skills.skill_defs(game).get(skill_id) if skill_id else None


def v6_trigger_text(game, skill):
    """발동 족보 요약: 같은 행동끼리 윷 결과를 묶는다. 예) '도·개 공격', '빽도 방어 · 모 공격 · 삼연'."""
    if not skill:
        return ''
    groups = []
    for trig in skill.get('triggers', ()):
        hand = '모든' if trig['hand'] == 'any' else game.hands.get(trig['hand'], {}).get('name', trig['hand'])
        action = V6_ACTION.get(trig['action'], trig['action'])
        if groups and groups[-1][1] == action:
            groups[-1][0].append(hand)
        else:
            groups.append(([hand], action))
    text = ' · '.join('·'.join(hands) + ' ' + action for hands, action in groups)
    if skill.get('combo'):
        text += ' · ' + V6_COMBO.get(skill['combo'], skill['combo'])
    return text


def v6_skill_icon(skill):
    if not skill:
        return None
    guard = all(t['action'] == 'defend' for t in skill.get('triggers', ()))
    return 'v6/' + ('skill-guard' if guard else V6_SKILL_ICON.get(skill.get('vfx'), 'skill-strike')) + '.png'


GM_SHEETS = {'tile':('gm-v4-tile-adjust.png', 6), 'place': ('gm-v4-piece-control.png', 6),
             'push': ('gm-v4-piece-control.png', 6), 'ban': ('gm-v4-pair-seal.png', 6),
             'seal': ('gm-v4-pair-seal.png', 6), 'luck': ('gm-v4-warning.png', 4)}
GM_ICONS = {'tile': 'gm-v4-icon-tile-adjust.png', 'place': 'gm-v4-icon-piece-move.png',
            'push': 'gm-v4-icon-piece-move.png', 'ban': 'gm-v4-icon-pair-seal.png',
            'seal': 'gm-v4-icon-pair-seal.png', 'luck': 'gm-v4-icon-probability.png'}
# 예전 화면의 덱 커버 자리(x, y, w, h). 드로우 비행은 이 중심에서 출발한다.
DECK_COVER = (46, 90, 94, 130)
# 1라운드 게임마스터 튜토리얼(2026-12-07). 단계마다 밝힐 곳(구멍)과 대사 상자 자리를 정한다.
# 대사 상자는 구멍과 겹치지 않고, 가능한 한 구멍 가까이 둔다(Mayer 공간 근접·신호 원리).
# 진행은 실제 조작이 끝나 단계가 바뀌면 넘어간다. 마지막 점수 안내만 [알겠소]로 닫는다.
# [건너뛰기]는 지금 대사만 넘기고, [안내 끄기]는 튜토리얼 전체를 끈다.
# holes: 'deck', 'cards'(지금 손패 카드 묶음), 'select'([선택]), 'right'([하나씩]·[확정]·레버), 'board', 'score'
TUTORIAL = {
    'draw': (('deck',), Rect(176, 92, 560, 128),
             ('나는 이 판의 게임마스터요. 빛나는 덱을 눌러', '윷패를 뽑으시오. 목표 점수를 넘기면 승리요.')),
    'pick': (('cards',), Rect(176, 300, 560, 128),
             ('손패에서 쓸 윷패를 눌러 들어 올리시오.', '여러 장을 한꺼번에 집어도 되오.')),
    'select': (('cards', 'select'), Rect(176, 300, 560, 128),
               ('[선택]을 누르면 집은 패가 슬롯에 들어가오.', '[리롤]은 집은 패를 새 패로 바꾸오.')),
    'throw': (('right',), Rect(176, 300, 560, 128),
              ('1~3칸만 채워 레버를 당기면 먼저 던지오.', '4칸이면 레버는 안전, [하나씩]은 코인 도박이오.')),
    'rethrow': (('cards', 'right'), Rect(176, 300, 560, 128),
                ('이대로 좋으면 [확정]을 누르시오.', '패 잠금을 풀고 다시 던지면 5점이 드오.')),
    'move': (('board',), Rect(784, 420, 472, 128),
             ('도착 칸을 누르면 길이 보이오.', '같은 칸을 한 번 더 누르면 이동하오.')),
    # 전투도 평소처럼 패 집기 → [선택] → 레버 순서로 한 곳씩 밝힌다(2026-12-07).
    'combat-draw': (('deck',), Rect(176, 480, 560, 128),
                    ('적과 맞붙었소. 빛나는 덱을 눌러 패를 채우시오.', '내 차례엔 공격이나 방어를 고르오.')),
    'combat-pick': (('cards',), Rect(176, 480, 560, 128),
                    ('손패에서 윷패를 집으시오.', '윷·모가 나오면 피해 ×2에 한 번 더요.')),
    'combat-select': (('cards', 'select'), Rect(176, 480, 560, 128),
                      ('[선택]으로 집은 패를 슬롯에 넣으시오.', '1칸 이상 넣으면 레버로 바로 던질 수 있소.')),
    # 전투에서도 [하나씩]을 고를 수 있게 레버와 함께 밝힌다(2026-12-07).
    'combat-throw': (('right',), Rect(176, 480, 560, 128),
                     ('레버는 넣은 윷만, 4칸이면 한꺼번에 던지오.', '[하나씩]은 코인 도박, 꽝이면 차례가 날아가오.')),
    'combat-choose': (('battle',), Rect(784, 400, 472, 128),
                      ('내 차례요. [공격]은 적에게 피해를 주고,', '[방어]는 다음 적 공격을 그만큼 줄이오.')),
    'score': (('score',), Rect(176, 300, 560, 128),
              ('점수 = A(빨강) × B(파랑) × 보너스요.', '목표를 넘길 때까지 던지고 옮기시오.')),
}

class View:
    def __init__(self, app, now):
        self.a, self.g, self.s, self.now = app, app.game, app.game.state, now
        self.flow = flow_bt.evaluate(app)
        self.phase = 'RESOLVE' if (app.action_fx or {}).get('combat_result') else self.s['phase']
        self.trace = dict(screen=app.splash or self.phase, regions={}, texts=[], elements=[], buttons=[])
        app.ui_v2_trace = self.trace
        self.region = 'screen'
        self.trace['regions']['screen'] = SCREEN

    def use(self, name, rect):
        self.region = name
        self.trace['regions'][name] = rect

    def record(self, kind, rect, **fields):
        self.trace['elements'].append(dict(kind=kind, rect=rect, region=fields.pop('region', self.region), **fields))

    def fill(self, rect, color=TEAL):
        self.a.box(rect.x, rect.y, rect.w, rect.h, color)
        self.record('shape', rect)

    def asset(self, name):
        return self.a.load_ui_asset('pixel-v2/' + name)

    def image(self, name, x, y, frames=1, frame=0, scale=3):
        # 맵 부품은 경계를 정리한 map-v5 시안이 있으면 그것을 쓴다(판·테두리는 v4 유지).
        if name.startswith('map-v4-') and name not in ('map-v4-board.png', 'map-v4-border.png'):
            v5 = 'map-v5-' + name[len('map-v4-'):]
            if self.asset(v5) is not None:
                name = v5
        img = self.asset(name)
        if img is None:
            return False
        w, h = img.w // frames, img.h
        x, y = round(x), round(y)
        img.clip_draw((frame % frames) * w, 0, w, h,
                      x + w * scale / 2, y + h * scale / 2, w * scale, h * scale)
        self.record('asset', Rect(x, y, round(w * scale), round(h * scale)), name=name)
        return True

    def stretch(self, name, rect):
        """작은 원본을 정해진 칸 크기로 늘려 그린다."""
        img = self.asset(name)
        if img is None:
            return False
        img.draw(round(rect.cx), round(rect.cy), rect.w, rect.h)
        self.record('asset', rect, name=name)
        return True

    def frame(self, name, rect, corner=8):
        img = self.asset(name)
        if img is None:
            self.fill(rect, (24, 30, 46))
            return
        # 모서리는 정확히 3배, 가운데와 변만 늘린다.
        edge = corner * 3
        xs = ((0, corner, rect.x, edge),
              (corner, img.w - 2 * corner, rect.x + edge, rect.w - 2 * edge),
              (img.w - corner, corner, rect.x + rect.w - edge, edge))
        ys = ((0, corner, rect.y, edge),
              (corner, img.h - 2 * corner, rect.y + edge, rect.h - 2 * edge),
              (img.h - corner, corner, rect.y + rect.h - edge, edge))
        for sx, sw, dx, dw in xs:
            for sy, sh, dy, dh in ys:
                if sw > 0 and sh > 0 and dw > 0 and dh > 0:
                    img.clip_draw(sx, sy, sw, sh, round(dx + dw / 2), round(dy + dh / 2), round(dw), round(dh))
        self.record('asset', rect, name=name)

    def text(self, x, y, value, width, size=20, color=INK, align='left', role=None, bold=False):
        a = self.a
        flags = dict(big=size == 32, hero=size == 40, small=size == 18, bold=bold)
        text = a._fit_text(value, width, **flags)
        # 줄임표로 잘렸는지 기록한다. test_ux_heuristics가 모든 검토 장면에서 일괄 검사한다(2026-12-07).
        clipped = text != a._sanitize_text(value)
        tw, th = a._text_size(text, **flags)
        left = round(x - tw / 2 if align == 'center' else x - tw if align == 'right' else x)
        a._draw_text_raw(a._get_font(**flags), left, round(y), text, color)
        entry = dict(rect=Rect(left, round(y - th / 2), tw, th), text=text,
                     size=size, region=self.region, role=role, max_w=width, bold=bold,
                     full=a._sanitize_text(value), clipped=clipped)
        self.trace['texts'].append(entry)
        self.record('text', entry['rect'])

    def text_block(self, cx, cy, value, width, size=18, color=INK, max_lines=3, role=None):
        """카드 설명처럼 긴 문구를 줄바꿈해 cy를 가운데로 최대 max_lines줄 그린다(넘치면 마지막 줄만 줄임표)."""
        lines = self.a._wrap_lines(value or '', width, small=size == 18) or ['']
        if len(lines) > max_lines:
            lines = lines[:max_lines - 1] + [' '.join(lines[max_lines - 1:])]
        # 갈무리 픽셀 글꼴은 줄 높이가 설계 크기보다 커서, 실제 줄 높이만큼 띄워 줄끼리 겹치지 않게 한다.
        flags = dict(big=size == 32, hero=size == 40, small=size == 18)
        step = max(size + 4, self.a._text_size(lines[0] or '가', **flags)[1])
        top = cy + (len(lines) - 1) * step / 2
        for k, line in enumerate(lines):
            self.text(cx, top - k * step, line, width, size, color, 'center', role=role)

    def control(self, rect, title, callback, enabled=True, primary=False, round_button=False,
                skin=None, icon=None, overlay=False, pulse=True):
        a = self.a
        hot = enabled and rect.x <= a.mouse[0] <= rect.x + rect.w and rect.y <= a.mouse[1] <= rect.y + rect.h
        hit = rect
        if not round_button:
            # 커서 반응(사용자 요청 2026-12-06): 올리면 3px 떠오르고 금테가 숨 쉬며, 들어올 때 한 번 소리가 난다.
            # 누르는 영역(hit)은 그대로 두고 그림만 움직인다.
            key = (title, rect.x, rect.y)
            if hot and getattr(a, '_hover_control', None) != key:
                a._hover_control = key
                a.sfx('button-hover')
            elif not hot and getattr(a, '_hover_control', None) == key:
                a._hover_control = None
            if hot and not a.reduced:
                rect = Rect(rect.x, rect.y + 3, rect.w, rect.h)
        if round_button:
            state = 'disabled' if not enabled else 'hot' if hot else ''
            if not self.image('btn-throw' + ('-' + state if state else '') + '.png', rect.x, rect.y):
                self.frame('btn-primary.png' if primary else 'btn.png', rect, 4)
        elif skin:
            state = '-disabled' if not enabled else '-hot' if hot else ''
            self.frame(f'{skin}{state}.png', rect, 4)
        else:
            name = 'btn-disabled.png' if not enabled else 'btn-primary.png' if primary else 'btn-hot.png' if hot else 'btn.png'
            self.frame(name, rect, 4)
        if primary and enabled and not hot and not round_button and pulse:
            # 주 버튼(지금 단계의 선택지)은 가만히 있어도 금테가 천천히 숨 쉰다(2026-12-07).
            self.pulse_outline(rect, 2.0)
        if hot and not round_button:
            pulse = 0 if a.reduced else round(1 + math.sin(self.now * 8))
            for k in range(2):
                a.box(rect.x - 2 - pulse - k, rect.y - 2 - pulse - k, rect.w + 4 + 2 * (pulse + k),
                      rect.h + 4 + 2 * (pulse + k), (255, 236, 170) if k == 0 else GOLD, False)
        if icon:
            self.image(icon, rect.x + 12, rect.y + (rect.h - 48) // 2)
        inset = 60 if icon else 0
        color = DARK if enabled and primary and not skin else (255, 244, 214) if hot else INK
        self.text(rect.cx + inset / 2, rect.cy, title, rect.w - 24 - inset, 20, color, 'center', bold=True)
        self.trace['buttons'].append(dict(rect=hit, text=title, enabled=enabled, primary=primary, region=self.region))
        if enabled:
            (a.overlay_buttons if overlay else a.buttons).append((hit.x, hit.y, hit.w, hit.h, callback))

    def pulse_outline(self, rect, speed=3.0, color=GOLD, gap=3):
        """선택지 강조용 금테. 움직임 줄이기에서는 고정 테두리만 그린다."""
        pulse = 0 if self.a.reduced else round(1.5 + 1.5 * math.sin(self.now * speed))
        d = gap + pulse
        self.a.box(rect.x - d, rect.y - d, rect.w + 2 * d, rect.h + 2 * d, color, False)

    def shade(self, rect):
        self.a.shade(rect.x, rect.y, rect.w, rect.h)
        self.record('shade', rect, region='shade')

    def focus_dim(self):
        """단계마다 누를 곳이 있는 영역만 밝게 두고 나머지를 살짝 어둡게 한다(2026-12-07).
        알림 띠(손패 트레이 윗줄)는 늘 밝게 둔다."""
        a, g, s = self.a, self.g, self.s
        if a.action or a.throw_until or a.play_pane or getattr(a, 'inventory_open', False):
            return
        if self.tutorial_step():
            return  # 튜토리얼 중에는 튜토리얼 스포트라이트가 시선을 맡는다.
        hand = Rect(PLAY['hand'].x, PLAY['hand'].y, PLAY['hand'].w, NOTICE.y - PLAY['hand'].y)
        phase = s['phase']
        stage = s['combat'].get('stage') if phase == 'COMBAT' and s.get('combat') else None
        if phase == 'DRAW':
            dim = [PLAY['tray']]
        elif phase in ('SELECT', 'RETHROW') or stage in ('select', 'rethrow'):
            dim = [PLAY['board']]
        elif phase == 'MOVE' or stage == 'choose':
            dim = [hand, PLAY['tray']]
        else:
            dim = []
        for rect in dim:
            self.shade(rect)

    def background(self, play=False):
        self.region = 'screen'
        img = self.asset('bg-play.png' if play else 'bg-menu.png')
        if img:
            # 427×300의 3배 원본에서 오른쪽 1px만 화면 밖으로 잘린다.
            img.draw_to_origin(0, 0, img.w * 3, img.h * 3)
        else:
            self.a.box(0, 0, 1280, 900, DARK)

    def sidebar(self, heading):
        s, g = self.s, self.g
        self.use('sidebar', SIDEBAR)
        self.frame('sidebar.png', SIDEBAR)
        self.image('emblem-' + g.row.get('type', 'normal') + '.png', 80, 632)
        shop = s['phase'] == 'SHOP'
        self.text(40, 828 if shop else 832, heading, 224, 32)
        self.text(40, 584, f"{g.row['act']}막 · {g.row['id']}", 224, 32)
        self.text(40, 436 if shop else 516, f"잔액 {s['coins']}냥", 224, 32, GOLD, role='balance', bold=True)
        self.text(40, 376 if shop else 448, f"출전 {len(s['deck'])}/{s.get('capacity', g.rules['startingDeckMax'])}장", 224)
        self.text(40, 320 if shop else 380, f"보유 {len(s['collection'])}장", 224)
        if s.get('demo_cycle'):
            cy = 264 if shop else 312
            self.image('icon-infinite.png', 40, cy - 18)
            self.text(84, cy, f"무한 {s['demo_cycle']}회차", 180, color=MINT)
        self.text(40, 208 if shop else 226, '점수 = A × B × 보너스', 224, 18)
        self.text(40, 148 if shop else 174, '숫자 족보 → B', 224, 18, MUTED)

    def menu_head(self, text, width=912):
        self.use('menu-head', Rect(304, 740, 960, 144))
        self.text(328, 828, text, width, 32)

    def card(self, index, frame='frame-round.png', kind='normal', rect=None):
        rect = rect or CARDS[index]
        self.use('card-' + str(index), rect)
        self.frame(frame, rect)
        self.frame('card-band-' + kind + '.png', Rect(rect.x + 24, 636, rect.w - 48, 48), 4)
        return rect

    def title(self):
        self.use('title', Rect(80, 160, 1120, 620))
        self.image('logo.png', 680, 448)
        self.image('emblem-boss.png', 848, 228)
        self.text(104, 660, '윷토체스', 510, 40)
        self.text(104, 580, '윷을 고르고, 길을 고르고,', 510, 32)
        self.text(104, 532, '완주 점수를 쌓으세요.', 510, 32)
        self.text(104, 452, '1막 세 라운드 · 이후 무한 모드', 510)
        # 타이틀 시작 버튼은 버튼 그림만 둔다(바깥 금테 박스 없음, 2026-12-07).
        self.control(Rect(104, 304, 440, 64), '게임 시작', lambda: setattr(self.a, 'splash', 'deck'), primary=True,
                     pulse=False)
        self.control(Rect(104, 212, 440, 56), '동작 줄이기 · ' + ('켜짐' if self.a.reduced else '꺼짐'), self.a.toggle_motion)

    def decks(self):
        a, g = self.a, self.g
        self.sidebar('출전 준비')
        self.menu_head('시작 덱을 고르세요')
        decks = g.data['starterDecks']
        pages = max(1, (len(decks) + 2) // 3)
        page = a.play_index % pages
        for i, deck in enumerate(decks[page * 3:page * 3 + 3]):
            r = self.card(i)
            self.text(r.cx, 660, deck['name'], 240, 32, align='center')
            self.image(('emblem-normal.png', 'emblem-elite.png', 'emblem-boss.png')[i], r.x + 76, 440)
            self.text(r.cx, 384, deck.get('theme', ''), 248, 20, MINT, 'center')
            self.text_block(r.cx, 330, deck.get('summary', deck.get('modifier', '')), 248, 18, INK, 3)
            self.text(r.cx, 272, f"시작 {deck['coins']}냥", 248, 32, GOLD, 'center')
            self.control(Rect(r.x + 24, 120, 248, 56), '출발', lambda key=deck['id']: a.pick_starter(key))
        self.use('menu-action', MENU_ACTION)
        self.control(Rect(304, 24, 300, 48), '타이틀로', a.back_to_title)
        self.control(Rect(616, 24, 300, 48), '덱 구성 보기', lambda: a.toggle_pane('deck-detail'))
        if pages > 1:
            self.control(Rect(928, 24, 336, 48), '다음 덱 목록', lambda: a.cycle_index(pages))

    def rounds(self):
        a, g, s = self.a, self.g, self.s
        cards = g.round_cards()
        ready = [c for c in cards if c['available']]
        mv = procgen_v6.match_view(g) if s.get('v6') else None
        mv_by_rid = {r['rid']: r for r in (mv or {}).get('rounds', ())}
        self.sidebar('라운드')
        self.menu_head('다음 전장')
        if mv:
            adm = mv.get('adaptive_label', '')
            base_seed = (f"무한 {mv['act_index']}회차 · 시드 {mv['seed_hex']}"
                         if mv['act_index'] else f"시드 {mv['seed_hex']}")
            seed_label = self.fit_label([f"{base_seed} · {adm}" if adm else base_seed, base_seed], 480, 18)
            self.text(1240, 828, seed_label, 480, 18, GOLD, 'right', bold=True)
        for i, card in enumerate(cards[:3]):
            r = self.card(i, kind=card['type'])
            self.text(r.cx, 660, card['id'] + ' ' + {'normal': '일반', 'elite': '정예', 'boss': '보스'}[card['type']], 248, 32, align='center')
            self.image('emblem-' + card['type'] + '.png', r.x + 76, 452)
            self.text(r.cx, 416, card['map_name'], 248, 20, INK, 'center')
            mrow = mv_by_rid.get(card['id'])
            if mrow:
                self.text(r.cx, 390, self.fit_label([mrow['badge'], mrow['name']], 248, 18), 248, 18, MINT, 'center', bold=True)
            else:
                self.text(r.cx, 390, '넘어야 할 목표', 248, 18, MUTED, 'center')
            self.text(r.cx, 352, f"{card['target']:,}점 이상", 248, 32, INK, 'center', role='target')
            self.text(r.cx, 300, f"보상 +{card['reward']}냥", 248, 20, GOLD, 'center', role='reward')
            if mrow:
                drops = mrow.get('drops') or ()
                drop_name = drops[0].get('name', '') if drops else ''
                sub = (f"드롭 {drop_name}" if drop_name else mrow['name']) if not card['done'] else '완료'
                if not card['available'] and not card['done']:
                    sub = f"{card['unlock']} · {mrow['badge']}"
                self.text_block(r.cx, 259, self.fit_label([sub, mrow['badge']], 248, 18, False), 248, 18, MUTED, 2)
            else:
                self.text_block(r.cx, 259, card['condition'] if card['available'] else '완료' if card['done'] else card['unlock'], 248, 18, MUTED, 2)
            number = ready.index(card) + 1 if card['available'] else i + 1
            self.control(Rect(r.x + 24, 180, 248, 48), '출전' if card['available'] else '완료' if card['done'] else '잠김',
                         lambda ix=card['index']: a.choose_round(ix), card['available'], primary=bool(ready and card == ready[0]))
            self.control(Rect(r.x + 24, 120, 248, 48), '조건 변경', lambda ix=card['index']: a.reroll_round_card(ix), card['available'] and s['round_rerolls'] > 0)
        self.use('menu-action', MENU_ACTION)
        starter_pick = bool(s.get('v6') and not s.get('completed_rounds') and not s.get('demo_cycle'))
        if starter_pick:
            cur_uid = (s['v6'].get('field') or [None])[0]
            cur_unit = units_v6.unit(g, cur_uid) if cur_uid is not None else None
            cur_arch = cur_unit.get('archetype_id') if cur_unit else None
            starters = units_v6.config(g).get('starters') or ('jangdan_kkun', 'jangseung_jigi')
            self.text(320, 48, f"변경권 {s['round_rerolls']}", 160, 18)
            for k, aid in enumerate(starters[:2]):
                arch = units_v6.archetype(g, aid) or {}
                sig = v6_skill(g, arch.get('signature'))
                short = f"{arch.get('name', aid)}"
                full = f"{short} · {sig['name']}" if sig else short
                label = self.fit_label([full, short], 232, 18)
                self.control(Rect(488 + k * 256, 24, 244, 48), label,
                             lambda x=aid: a.v6_choose_starter(x), primary=(cur_arch == aid))
            self.control(Rect(1012, 24, 252, 48), '타이틀로', a.back_to_title)
        else:
            self.text(320, 48, f"조건 변경권 {s['round_rerolls']}개", 400)
            if not ready:
                self.control(Rect(760, 24, 480, 48), '라운드 선택 복구', a.reset_round_picker, primary=True)
            else:
                self.control(Rect(736, 24, 528, 48), '타이틀로', a.back_to_title)

    def risks(self):
        a, g, s = self.a, self.g, self.s
        self.sidebar('리스크')
        self.menu_head('이번 라운드의 목표와 보상')
        for i, key in enumerate(s['risk_offers'][:3]):
            risk = next(r for r in g.data['riskChoices'] if r['id'] == key)
            tier = min(2, risk['risk'])
            r = self.card(i, 'frame-risk.png', ('normal', 'elite', 'boss')[tier])
            self.text(r.cx, 660, risk['name'], 248, 32, align='center')
            self.image('emblem-' + ('normal', 'elite', 'boss')[tier] + '.png', r.x + 76, 452)
            self.text(r.cx, 418, '넘어야 할 목표', 248, 18, MUTED, 'center')
            self.text(r.cx, 380, f"{math.floor(g.row['target'] * risk['targetX'] + .5):,}점 이상", 248, 32, INK, 'center', role='target')
            reward = max(1, math.floor(g.row['baseReward'] * risk['rewardX'] + .5))
            self.text(r.cx, 320, f'보상 +{reward}냥', 248, 20, GOLD, 'center', role='reward')
            self.text(r.cx, 252, f"목표 ×{risk['targetX']:g} · 보상 ×{risk['rewardX']:g}", 248, 18, MUTED, 'center')
            self.control(Rect(r.x + 24, 120, 248, 56), '선택', lambda k=key: a.choose_risk(k))

    def shop(self):
        a, g, s = self.a, self.g, self.s
        if s.get('v6') and a.v6_ui['tab'] == 'units':
            self.workshop()
            self.v6_loot_popup(Rect(404, 236, 472, 392))
            return
        if s.get('v6') and a.v6_ui['tab'] == 'skills':
            self.skill_deck_shop()
            self.v6_loot_popup(Rect(404, 236, 472, 392))
            return
        self.sidebar('상점')
        self.menu_head('다음 라운드 준비', 320)
        if a.notice_until > self.now:
            self.text(1240, 828, a.notice_text, 590, 18, GOLD, 'right')
        elif s.get('v6'):
            mv = procgen_v6.match_view(g)
            crid = mv.get('current_rid') if mv else None
            mrow = next((r for r in mv['rounds'] if r['rid'] == crid), None) if crid else None
            if mrow:
                preview = self.fit_label([f"다음 {mrow['rid']} · {mrow['badge']}", mrow['badge']], 590, 18, False)
                self.text(1240, 828, preview, 590, 18, MINT, 'right', bold=True)
        cost = g.next_piece_cost()
        max_p = g.rules.get('maxPieces', g.rules.get('piecesPerPlayer', 4))
        owned = f"말 {len(s['templates'])}/{max_p}"
        recruit = cost is not None and s['coins'] >= cost
        if s.get('v6'):
            # v6 영입은 유닛 공방 소환으로 연결한다(buy_piece는 템플릿만 늘려 동기화 때 사라진다).
            self.control(Rect(324, 744, 264, 48), '유닛 영입', lambda: a.v6_tab('units'), icon='shop-recruit.png')
            self.control(Rect(608, 744, 248, 48), '스킬 덱 편집', lambda: a.v6_tab('skills'))
        else:
            self.control(Rect(324, 744, 264, 48), owned if cost is None else f'말 영입 {cost}냥',
                         a.buy_piece, recruit, icon='shop-recruit.png')
        if cost is not None and not s.get('v6'):
            balance = f"구매 후 {s['coins'] - cost}냥" if recruit else '잔액 부족'
            self.text(608, 768, f'{owned} · {balance}', 308, 18, GOLD if recruit else MUTED)
        self.control(Rect(940, 744, 300, 48), '초기화권 구매', a.round_refill,
                     not s.get('round_refill_bought', False) and s['coins'] >= g.round_refill_cost())
        icons = {'stick': 'shop-stick.png', 'deckTrait': 'shop-trait.png', 'pieceTrait': 'shop-piece.png', 'charm': 'shop-charm.png'}
        item_art = {'potion': 'v4-item-potion', 'bigPotion': 'v4-item-potion-large', 'luck': 'v4-item-luck',
                    'power': 'v4-item-attack-charm', 'guard': 'v4-item-defense-charm'}
        offers = s['shop'][:4]
        # 규칙 v4: 소지품 상품이 4번째로 붙으면 같은 폭(960)을 4칸으로 나눈다.
        gap = 332 if len(offers) <= 3 else 244
        for i, offer in enumerate(offers):
            product = g.product(offer)
            enabled, reason, where, after, cost = a._shop_offer_status(offer)
            r = self.card(i, 'frame-shop.png', rect=Rect(304 + i * gap, 96, gap - 36, 620))
            tw = r.w - 48
            if enabled:
                # 살 수 있는 상품은 금테로 강조한다(2026-12-07). 못 사는 상품은 아래에서 어둡게 덮는다.
                self.pulse_outline(r, 1.5, GOLD, 2)
            self.text(r.cx, 660, product['name'], tw, self.fit_size(product['name'], tw), align='center')
            open_ = getattr(a, 'shop_detail', None) == i
            effect = product.get('effect', '')
            if not open_:  # 펼친 자세히 창이 덮는 그림·가격·소개는 그리지 않는다.
                if offer['kind'] in ('item', 'relic') and product.get('sprite') and self.asset(product['sprite']):
                    # 코인 물건(coin-v6 아이콘 24×24 계열)
                    self.image(product['sprite'], r.cx - 36, 488)
                elif offer['kind'] == 'item':
                    if not self.image(item_art.get(offer['ref'], 'v4-item-potion') + '-shop.png', r.cx - 48, 476):
                        self.image('shop-charm.png', r.cx - 24, 500)
                else:
                    self.image(icons.get(offer['kind'], 'shop-charm.png'), r.cx - 24, 500)
                self.text(r.cx, 436, f'{cost}냥', tw, 40, GOLD, 'center', role='price')
                # 카드에는 줄임표 없는 짧은 소개(데이터의 brief)만 두고, 효과 전문·적용 위치·구매 후 안내는
                # [자세히]로 펼친다(점진적 공개, 2026-12-07).
                self.text_block(r.cx, 372, self.shop_intro(product, tw), tw, 18, INK, 2, role='shop-intro')
                self.text_block(r.cx, 300, reason if not enabled else f"구매 후 {s['coins'] - cost}냥", tw, 18,
                                GOLD if enabled else MUTED, 3)
            self.control(Rect(r.x + 24, 190, r.w - 48, 44), '닫기' if open_ else '자세히',
                         lambda ix=i: setattr(a, 'shop_detail', None if getattr(a, 'shop_detail', None) == ix else ix))
            if open_:
                panel = Rect(r.x + 8, 244, r.w - 16, 392)
                card_region = self.region
                # 자세히 창은 카드 위를 덮는 층이다(소지품·게임마스터 창처럼 따로 센다).
                self.use('shop-detail', panel)
                self.frame('panel.png', panel)
                top = panel.y + panel.h - 28
                for heading, body, color, lines, role in (('효과', effect, INK, 6, 'shop-detail'),
                                                           ('적용', where, MUTED, 2, 'shop-detail'),
                                                           ('구매 후', after, MINT, 2, 'application')):
                    self.text(r.cx, top, heading, tw, 18, GOLD, 'center', bold=True)
                    wrapped = a._wrap_lines(body or '', tw, small=True) or ['']
                    count = min(lines, len(wrapped))
                    step = max(22, a._text_size('가', small=True)[1])
                    self.text_block(r.cx, top - 28 - (count - 1) * step / 2, body, tw, 18, color, lines,
                                    role=role)
                    top -= 28 + count * step + 16
                self.region = card_region
            def buy(ix=i, kind=offer['kind']):
                if kind == 'pieceTrait':
                    a.shop_target = ix
                    a.pane('shop-target')
                else:
                    a.compact_buy(ix)
            if not enabled and getattr(a, 'shop_detail', None) != i:
                self.shade(Rect(r.x, 240, r.w, r.h - 144))
            # 못 사는 이유는 위 글줄이 다 보여 주므로, 좁은 버튼에는 짧은 상태만 쓴다(잘림 방지).
            self.control(Rect(r.x + 24, 120, r.w - 48, 56),
                         '구매' if enabled else '판매 완료' if offer['sold'] else '구매 불가', buy, enabled)
        self.use('menu-action', MENU_ACTION)
        self.control(Rect(304, 24, 248, 48), '덱 편집', lambda: a.pane('shop-tree'))
        reroll_cost = g.data['economy']['rerollBase'] + s.get('rerolls', 0) * g.data['economy']['rerollStep']
        self.control(Rect(564, 24, 248, 48), f'재진열 {reroll_cost}냥', a.reroll, s['coins'] >= reroll_cost)
        next_index = g.next_round_index()
        label = '다음 ' + (g.rounds[next_index]['id'] if next_index is not None and next_index < len(g.rounds) else '라운드')
        title, callback, enabled = a.shop_exit_action(label)
        if s.get('v6'):
            # v6: 유닛 소환·공방은 별도 탭이다. 할 일(무료·예산 안 소환, 증강 선택지)이 있으면 금테가 숨 쉰다.
            tab = Rect(824, 24, 200, 48)
            self.control(tab, '유닛 공방', lambda: a.v6_tab('units'))
            if self.v6_workshop_waiting():
                self.pulse_outline(tab, 2.5, GOLD, 2)
            self.control(Rect(1036, 24, 228, 48), title, callback, enabled, primary=enabled)
            self.v6_loot_popup(Rect(404, 236, 472, 392))
        else:
            self.control(Rect(824, 24, 440, 48), title, callback, enabled, primary=enabled)

    # ── v6 상점 유닛 공방(2026-12-12) ─────────────────────────────
    # 줄 예산(상점 12줄)을 지키려고 글줄 높이를 상점 사이드바 줄(828·584·436·376·320·208·148)에 맞춘다.
    def v6_workshop_waiting(self):
        v6 = self.s['v6']
        cost = units_v6.summon_cost(self.g)
        return bool(v6['augment_offer'] or v6.get('pending_loot')
                    or (not cost['closed'] and (cost['free'] or cost['cost'] <= cost['budget'])))

    def fit_label(self, options, width, size=20, bold=True):
        """잘리지 않는 첫 문구(긴 것부터). 모두 넘치면 마지막(가장 짧은) 문구."""
        flags = dict(big=size == 32, hero=size == 40, small=size == 18, bold=bold)
        for option in options:
            if self.a._text_size(option, **flags)[0] <= width:
                return option
        return options[-1]

    def v6_sidebar(self):
        """공방 탭 사이드바: 소환 예산·비용·확률·도감 목표·천장. 잔액(balance)과 비용(price)을 함께 둔다."""
        a, g, s = self.a, self.g, self.s
        v6, ui = s['v6'], a.v6_ui
        self.use('sidebar', SIDEBAR)
        self.frame('sidebar.png', SIDEBAR)
        self.image('emblem-' + g.row.get('type', 'normal') + '.png', 80, 632)
        self.text(40, 828, '상점', 224, 32)
        cost = units_v6.summon_cost(g)
        self.text(40, 584, f"소환 예산 {cost['budget']}점", 224, 20, GOLD, bold=True)
        self.text(40, 436, f"잔액 {s['coins']}냥", 224, 32, GOLD, role='balance', bold=True)
        price = '소환 마감' if cost['closed'] else '소환 무료' if cost['free'] else f"소환 {cost['cost']}점"
        self.text(40, 376, price, 224, 20, INK, role='price')
        odds = units_v6.summon_odds(g, None, ui['jangdanpae'], ui['ring'])
        rarity = odds['rarity']
        self.text(40, 320, f"희귀 {round(rarity.get('rare', 0) * 100)}% · 영웅 {round(rarity.get('epic', 0) * 100)}%",
                  224, 18, MINT)
        if odds['target']:
            name = units_v6.archetype(g, odds['target'])['name']
            chance = f"{odds['target_chance'] * 100:.1f}%"
            line = self.fit_label([f'목표 {name} {chance}', f'{name} {chance}'], 224, 18, False)
        else:
            line = '도감 목표 없음'
        self.text(40, 208, line, 224, 18)
        family = {'jangdan': '장단', 'suho': '수호'}
        if odds['fixed_family']:
            line = f"계열 {family.get(odds['fixed_family'], odds['fixed_family'])} 고정"
        else:
            line = f"천장 {v6['summon']['misses']}/{units_v6.config(g)['summon']['pityMisses']}"
        self.text(40, 148, line, 224, 18, MUTED)

    def workshop(self):
        """유닛 카드 4칸(출전 2·대기 2) + 소환 줄 + 공방 줄 + 가방·증강 줄. 모두 클릭으로 조작한다."""
        a, g, s = self.a, self.g, self.s
        v6, ui = s['v6'], a.v6_ui
        if a.v6_unit(ui['unit']) is None:
            ui['unit'] = (v6['field'] or v6['bench'] or [None])[0]
        self.v6_sidebar()
        self.menu_head('유닛 공방', 320)
        prompt = a.notice_text if a.notice_until > self.now else self.v6_prompt()
        self.text(1240, 828, prompt, 560, 18, GOLD if a.notice_until > self.now else INK, 'right')
        self.v6_bag_row()
        slots = [(uid, '출전') for uid in v6['field']] + [(uid, '대기') for uid in v6['bench']]
        cfg = units_v6.config(g)
        slots += [(None, '출전')] * (cfg['fieldSlots'] - len(v6['field']))
        slots += [(None, '대기')] * (cfg['benchSlots'] - len(v6['bench']))
        order = sorted(range(len(slots)), key=lambda k: slots[k][1] != '출전')
        for i, k in enumerate(order[:4]):
            self.v6_unit_card(i, *slots[k])
        self.use('workshop', Rect(304, 96, 960, 140))
        self.v6_context_row()
        self.v6_operation_row()
        self.use('menu-action', MENU_ACTION)
        self.control(Rect(304, 24, 248, 48), '상점 물건', lambda: a.v6_tab('goods'))
        self.control(Rect(564, 24, 248, 48), '스킬 덱' if not ui['mode'] else '선택 취소',
                     (lambda: a.v6_tab('skills')) if not ui['mode'] else a.v6_cancel, True)
        next_index = g.next_round_index()
        label = '다음 ' + (g.rounds[next_index]['id'] if next_index is not None and next_index < len(g.rounds) else '라운드')
        title, callback, enabled = a.shop_exit_action(label)
        self.control(Rect(824, 24, 440, 48), title, callback, enabled, primary=enabled)

    def skill_deck_shop(self):
        """v6 상점 [스킬 덱] 탭: 스킬 카드 구매(3종) + 보유 스킬 덱 편집/강화/삭제 + 가방 기술 편입."""
        a, g, s = self.a, self.g, self.s
        v6 = s['v6']
        deck = skill_deck_v6.ensure_deck(g)
        offers = v6.get('skill_shop') or skill_deck_v6.refresh_shop(g)
        ui = a.v6_ui
        picked_cid = ui.get('skill_cid')
        if picked_cid and not any(c['cid'] == picked_cid for c in deck):
            picked_cid = ui['skill_cid'] = None
        self.sidebar('상점')
        self.menu_head('전투 스킬 덱', 320)
        head_info = a.notice_text if a.notice_until > self.now else f"보유 {len(deck)}/{skill_deck_v6.MAX_DECK}장 · 최소 {skill_deck_v6.MIN_DECK}장"
        self.text(1240, 828, self.fit_label([head_info, f"보유 {len(deck)}장"], 590, 18, False), 590, 18, GOLD, 'right')
        self.use('skill-offers', Rect(304, 520, 960, 212))
        for i, off in enumerate(offers[:3]):
            r = Rect(312 + i * 316, 528, 300, 196)
            self.frame('card-slot.png', r, 8)
            sp = skill_deck_v6.card_spec(g, off['card_id']) or {}
            role = '공격' if off['action'] == 'attack' else '방어'
            self.text(r.cx, r.y + r.h - 32, self.fit_label([f"[{role}] {off['name']}", off['name']], r.w - 24, 20),
                      r.w - 24, 20, GOLD if off['rarity'] != 'common' else INK, 'center', bold=True)
            brief = off.get('brief') or skill_deck_v6.trigger_label(sp)
            self.text(r.cx, r.y + r.h - 76, self.fit_label([brief, skill_deck_v6.trigger_label(sp)], r.w - 28, 18),
                      r.w - 28, 18, MINT, 'center')
            can_buy = not off.get('sold') and s['coins'] >= off['price'] and len(deck) < skill_deck_v6.MAX_DECK
            lbl = '판매 완료' if off.get('sold') else f"구매 {off['price']}냥"
            self.control(Rect(r.x + 24, r.y + 18, r.w - 48, 48), lbl,
                         lambda ix=i: a.v6_buy_skill_card(ix), can_buy, primary=can_buy)
        self.use('skill-deck-list', Rect(304, 232, 960, 272))
        pages = max(1, (len(deck) + 5) // 6)
        page = ui.get('skill_page', 0) % pages
        ui['skill_page'] = page
        shown = deck[page * 6:page * 6 + 6]
        for idx, card in enumerate(shown):
            col, row_i = idx % 3, idx // 3
            cr = Rect(312 + col * 316, 372 - row_i * 124, 300, 112)
            self.frame('panel.png', cr)
            is_pick = card['cid'] == picked_cid
            if is_pick:
                self.pulse_outline(cr, 2.5, GOLD, 2)
            sp = skill_deck_v6.card_spec(g, card['card_id']) or {}
            lv = card.get('level', 0)
            tag = '공격' if card['action'] == 'attack' else '방어'
            title = f"[{tag}] {card['name']}" + (f'+{lv}' if lv else '')
            self.text(cr.cx, cr.y + cr.h - 30, self.fit_label([title, card['name']], cr.w - 20, 18),
                      cr.w - 20, 18, GOLD if is_pick else INK, 'center', bold=True)
            self.text(cr.cx, cr.y + 34, self.fit_label([skill_deck_v6.trigger_label(sp), sp.get('brief', '')], cr.w - 20, 18),
                      cr.w - 20, 18, MINT if sp.get('triggers') else MUTED, 'center')
            a.buttons.append((cr.x, cr.y, cr.w, cr.h, lambda c=card['cid']: a.v6_pick_skill_card(c)))
            self.trace['buttons'].append(dict(rect=cr, text=title, enabled=True, primary=is_pick, region=self.region))
        self.use('skill-ops', Rect(304, 156, 960, 56))
        picked_card = next((c for c in deck if c['cid'] == picked_cid), None)
        can_upg = bool(picked_card and picked_card.get('level', 0) < 3 and s['coins'] >= skill_deck_v6.UPGRADE_COST)
        can_rem = bool(picked_card and len(deck) > skill_deck_v6.MIN_DECK and s['coins'] >= skill_deck_v6.REMOVE_COST)
        self.control(Rect(312, 160, 210, 48), f'강화 {skill_deck_v6.UPGRADE_COST}냥', a.v6_upgrade_skill_card, can_upg)
        self.control(Rect(534, 160, 210, 48), f'삭제 {skill_deck_v6.REMOVE_COST}냥', a.v6_remove_skill_card, can_rem)
        bag = v6.get('bag') or []
        can_bag = bool(bag and len(deck) < skill_deck_v6.MAX_DECK)
        bag_lbl = self.fit_label([f"가방→덱({bag[0]['name']})", '가방→덱 편입'], 236, 18) if bag else '가방 비어 있음'
        self.control(Rect(756, 160, 252, 48), bag_lbl, lambda: a.v6_bag_to_skill_deck(0), can_bag)
        if pages > 1:
            self.control(Rect(1020, 160, 112, 48), '이전', lambda: a.v6_skill_page(-1), True)
            self.control(Rect(1140, 160, 112, 48), '다음', lambda: a.v6_skill_page(1), True)
        self.use('menu-action', MENU_ACTION)
        self.control(Rect(304, 24, 248, 48), '상점 물건', lambda: a.v6_tab('goods'))
        self.control(Rect(564, 24, 248, 48), '유닛 공방', lambda: a.v6_tab('units'))
        next_index = g.next_round_index()
        label = '다음 ' + (g.rounds[next_index]['id'] if next_index is not None and next_index < len(g.rounds) else '라운드')
        title, callback, enabled = a.shop_exit_action(label)
        self.control(Rect(824, 24, 440, 48), title, callback, enabled, primary=enabled)

    def v6_prompt(self):
        """지금 단계에서 무엇을 누를지 한 줄로 알린다. 단계가 없으면 고른 유닛의 기술 설명."""
        a, g = self.a, self.g
        ui = a.v6_ui
        row = a.v6_unit(ui['unit'])
        mode = ui['mode']
        if mode == 'replace':
            return '바꿀 유닛 카드의 [교체하기]를 누르시오 · 고른 유닛은 떠나오'
        if mode in ('sacrifice', 'merge') and ui['material'] is None:
            return '재료 카드의 [재료로]를 누르시오 · 재료는 사라지오'
        if mode == 'sacrifice':
            return '재료는 사라지고 숙련이 1 오르오 · 장비는 가방으로'
        if mode == 'merge':
            return '같은 원형·성급 두 유닛을 합쳐 한 단계 올리오'
        if mode == 'promote':
            return '두 갈래 중 하나를 고르시오 · 무료 · 대표 기술이 바뀌오'
        if mode == 'imprint':
            return '새길 증강권을 고르시오 · 유닛당 1칸'
        if row is None:
            return '유닛 카드를 고르시오'
        arch = units_v6.archetype(g, row['archetype_id'])
        return self.fit_label([f"{row['name']}: {arch.get('brief', '')}", arch.get('brief', row['name'])], 560, 18, False)

    def v6_unit_art(self, row, x, y):
        """유닛 그림 48px. 원형 sprite(v6 히어로) → 기존 말 그림(해태 수문 등 그림 없는 원형) 순으로 대신한다."""
        g = self.g
        arch = units_v6.archetypes(g).get(row['archetype_id'], {})
        sprite = arch.get('sprite') or hero_asset(row)
        if sprite and self.image(sprite, x, y, scale=1):
            return
        letter = V6_FALLBACK_PIECE.get(row['archetype_id'], 'b' if row.get('family') == 'suho' else 'a')
        self.image(f'piece-{letter}.png', x, y, 4, 0 if self.a.reduced else int(self.now * 4) % 4)

    def v6_unit_card(self, index, uid, slot):
        a, g = self.a, self.g
        v6, ui = self.s['v6'], a.v6_ui
        row = a.v6_unit(uid)
        rect = Rect(304 + index * 244, 244, 228, 472)
        kind = V6_RARITY_BAND.get(row['rarity'], 'normal') if row else 'normal'
        self.use('unit-' + str(index), rect)
        self.frame('frame-shop.png', rect)
        self.frame('card-band-' + kind + '.png', Rect(rect.x + 24, 636, rect.w - 48, 48), 4)
        tw = rect.w - 24
        if row is None:
            self.text(rect.cx, 660, f'{slot} 빈 자리', tw, 20, MUTED, 'center')
            self.text(rect.cx, 436, '소환하면 여기에 서오', tw, 18, MUTED, 'center', role='shop-intro')
            self.control(Rect(rect.x + 12, 248, tw, 44), '빈 자리', lambda: None, False)
            return
        name = row['name'] + (' ★' + str(row['star']) if row['star'] > 1 else '')
        self.text(rect.cx, 660, name, tw, self.fit_size(name, tw), v6_rarity_color(row['rarity']), 'center', bold=True)
        self.v6_unit_art(row, rect.cx - 24, 572)
        place = slot + (f" {(v6['field'] if slot == '출전' else v6['bench']).index(uid) + 1}")
        info = f"{place} · {V6_RARITY.get(row['rarity'], '')}"
        if row.get('augment'):
            info += ' · ' + units_v6.augment_defs(g)[row['augment']]['name']
        self.text(rect.cx, 536, self.fit_label([info, f"{place} · {V6_RARITY.get(row['rarity'], '')}"], tw, 18, False),
                  tw, 18, INK, 'center')
        sig = v6_skill(g, row['signature'])
        icon = v6_skill_icon(sig)
        if icon:
            self.image(icon, rect.x + 12, 424, scale=1)
        level = units_v6.mastery_of(row)
        sig_name = sig['name'] if sig else row['signature']
        self.text(rect.x + 44, 436, self.fit_label([f'{sig_name} · 숙련 {level}', sig_name], tw - 32, 18),
                  tw - 32, 18, GOLD, bold=True)
        self.text(rect.cx, 376, self.fit_label([v6_trigger_text(g, sig), sig_name], tw, 18, False), tw, 18, INK,
                  'center', role='shop-intro')
        learned = row.get('learned')
        if learned:
            skill = v6_skill(g, learned.get('skill'))
            line = self.fit_label([f"{learned['name']} · {v6_trigger_text(g, skill)}", f"습득 {learned['name']}",
                                   learned['name']], tw, 18, False)
            self.text(rect.cx, 320, line, tw, 18, MINT, 'center')
        else:
            self.text(rect.cx, 320, '습득 칸 비어 있음', tw, 18, MUTED, 'center')
        mode, chosen = ui['mode'], uid == ui['unit']
        if mode == 'replace':
            ok = uid in a.v6_summon_targets()
            label, enabled = ('교체하기' if ok else '교체 불가'), ok
        elif mode in ('sacrifice', 'merge'):
            ok = a.v6_material_ok(uid)
            label = '주인' if chosen else '재료 고름' if uid == ui['material'] else '재료로' if ok else '재료 불가'
            enabled = ok and not chosen
        elif mode in ('promote', 'imprint'):
            label, enabled = ('대상' if chosen else '대상 아님'), False
        else:
            label, enabled = ('고른 유닛' if chosen else '고르기'), not chosen
        self.control(Rect(rect.x + 12, 248, tw, 44), label, lambda u=uid: a.v6_pick_unit(u), enabled)
        if chosen:
            self.pulse_outline(rect, 2.0, GOLD, 2)
        elif uid == ui['material']:
            self.pulse_outline(rect, 3.0, ORANGE, 2)

    def v6_bag_row(self):
        """가방 2칸(누르면 고른 유닛에 장착) + 증강 선택지 2개 또는 소지품 요약. 메뉴 머리 줄(y 768)."""
        a, g = self.a, self.g
        v6 = self.s['v6']
        slots = loot_skills.config(g)['bagSlots']
        target = a.v6_unit(a.v6_ui['unit'])
        busy = bool(a.v6_ui['mode'])
        for i in range(slots):
            r = Rect(304 + i * 244, 744, 228, 48)
            if i < len(v6['bag']):
                gear = v6['bag'][i]
                label = self.fit_label([f"가방{i + 1} · {gear['name']}", gear['name']], r.w - 24)
                self.control(r, label, lambda k=i: a.v6_equip_bag(k), target is not None and not busy)
            else:
                self.control(r, f'가방{i + 1} · 빈칸', lambda: None, False)
        left = 304 + slots * 244
        defs = units_v6.augment_defs(g)
        if v6['augment_offer']:
            for k, augment in enumerate(v6['augment_offer'][:2]):
                label = self.fit_label([f"증강 받기 · {defs[augment]['name']}", defs[augment]['name']], 204)
                self.control(Rect(left + k * 244, 744, 228, 48), label, lambda x=augment: a.v6_pick_augment(x))
        else:
            r = Rect(left, 744, 1264 - left, 48)
            self.frame('chip.png', r, 3)
            items = v6['items']
            summary = (f"증강권 {len(v6['augment_tokens'])} · 장단패 {items.count('jangdanpae')}"
                       f" · 은가락지 {items.count('silver_ring')}")
            self.text(r.cx, r.cy, summary, r.w - 24, 18, INK, 'center')

    def v6_context_row(self):
        """y 208 줄: 평소엔 소환 레버·도감·장단패·은가락지, 공방 단계 중엔 그 단계의 결과 안내."""
        a, g = self.a, self.g
        v6, ui = self.s['v6'], a.v6_ui
        mode = ui['mode']
        row = a.v6_unit(ui['unit'])
        y = 184
        if mode is None or mode == 'replace':
            cost = units_v6.summon_cost(g)
            if cost['closed']:
                label, ok = '소환 마감', False
            else:
                label = '유닛 소환 · 무료' if cost['free'] else f"유닛 소환 · {cost['cost']}점"
                ok = (cost['free'] or cost['cost'] <= cost['budget']) and mode is None
            self.control(Rect(304, y, 228, 48), label, a.v6_summon, ok)
            target = v6['summon']['codex']
            name = units_v6.archetype(g, target)['name'] if target else '없음'
            self.control(Rect(548, y, 228, 48), self.fit_label([f'도감 · {name}', name], 204), a.v6_cycle_codex,
                         mode is None)
            price = g.price(units_v6.item_defs(g)['jangdanpae']['price'])
            if units_v6.has_item(g, 'jangdanpae'):
                jang = '장단패 켬' if ui['jangdanpae'] else '장단패 끔'
                jang_ok = True
            else:
                jang, jang_ok = f'장단패 구매 {price}냥', self.s['coins'] >= price
            self.control(Rect(792, y, 228, 48), jang, lambda: a.v6_toggle_item('jangdanpae'), jang_ok and mode is None)
            if ui['jangdanpae']:
                self.pulse_outline(Rect(792, y, 228, 48), 2.0, MINT, 2)
            if units_v6.has_item(g, 'silver_ring'):
                ring, ring_ok = ('은가락지 켬' if ui['ring'] else '은가락지 끔'), True
            else:
                ring, ring_ok = '은가락지 없음', False
            self.control(Rect(1036, y, 228, 48), ring, lambda: a.v6_toggle_item('silver_ring'), ring_ok and mode is None)
            if ui['ring']:
                self.pulse_outline(Rect(1036, y, 228, 48), 2.0, MINT, 2)
            return
        chips = []
        if mode == 'sacrifice':
            material = a.v6_unit(ui['material'])
            skill = v6_skill(g, a.v6_sacrifice_skill())
            level = units_v6.mastery_of(row, a.v6_sacrifice_skill())
            chips.append(f"{skill['name'] if skill else '기술'} 숙련 {level} → {level + 1}"
                         + (f" · {material['name']} 소멸" if material else ''))
        elif mode == 'merge':
            preview = units_v6.merge_preview(g, ui['unit'], ui['material'], a.v6_merge_keep()) if ui['material'] else None
            if preview:
                defs = units_v6.augment_defs(g)
                lost = ', '.join(defs[x]['name'] for x in preview['lost_augments']) or '없음'
                keep = defs[preview['augment']]['name'] if preview['augment'] else '없음'
                chips.append(f"★{preview['star_after']} 승급 · 남길 증강 {keep} · 소멸 {lost}")
            else:
                chips.append('같은 원형·같은 성급 유닛만 재료가 되오')
        elif mode == 'promote':
            for branch in units_v6.promote_options(g, ui['unit']):
                arch = units_v6.archetype(g, branch)
                chips.append(f"{arch['name']}: {arch.get('brief', '')}")
        elif mode == 'imprint':
            defs = units_v6.augment_defs(g)
            if ui['confirm']:
                chips.append(f"기존 증강 {josa(ui['confirm']['lost_name'])} 사라지고 "
                             f"{josa(defs[ui['confirm']['augment']]['name'])} 새겨지오")
            else:
                for token in dict.fromkeys(v6['augment_tokens']):
                    chips.append(f"{defs[token]['name']}: {defs[token].get('brief', '')}")
        chips = chips[:2] or ['']
        width = (960 - 16 * (len(chips) - 1)) // len(chips)
        for k, chip in enumerate(chips):
            r = Rect(304 + k * (width + 16), y, width, 48)
            self.frame('chip.png', r, 3)
            fallback = chip.split(':')[0] if ':' in chip else chip
            self.text(r.cx, r.cy, self.fit_label([chip, fallback], r.w - 24, 18, False), r.w - 24, 18, INK, 'center')

    def v6_operation_row(self):
        """y 148 줄: 공방 4종과 자리 교체. 단계 중에는 그 단계의 확정 버튼으로 바뀐다."""
        a, g, s = self.a, self.g, self.s
        v6, ui = s['v6'], a.v6_ui
        mode = ui['mode']
        uid = ui['unit']
        row = a.v6_unit(uid)
        ws = units_v6.config(g)['workshop']
        y = 124
        if mode in (None, 'replace'):
            sac_cost, merge_cost = g.price(ws['sacrificeCost']), g.price(ws['mergeCost'])
            others = [u['uid'] for u in v6['units'] if u['uid'] != uid]
            can_sac = bool(row) and s['coins'] >= sac_cost and bool(units_v6.sacrifice_targets(g, uid)) and any(
                level < ws['maxMastery'] for level in (row['mastery'] if row else {}).values())
            can_merge = bool(row) and s['coins'] >= merge_cost and any(
                (units_v6.merge_preview(g, uid, o) or {}).get('valid') for o in others)
            can_promote = bool(row) and bool(units_v6.promote_options(g, uid))
            tokens = len(v6['augment_tokens'])
            in_field = uid in v6['field']
            can_swap = bool(row) and (len(v6['field']) > 1 and len(v6['bench']) < units_v6.config(g)['benchSlots']
                                      if in_field else len(v6['field']) < units_v6.config(g)['fieldSlots'])
            ops = [(f'제물 강화 {sac_cost}냥', 'sacrifice', can_sac), (f'합성 {merge_cost}냥', 'merge', can_merge),
                   ('분기 전직', 'promote', can_promote), (f'증강 각인 {tokens}', 'imprint', bool(row) and tokens > 0),
                   ('대기로 보내기' if in_field else '출전시키기', 'swap', can_swap)]
            for i, (label, op, ok) in enumerate(ops):
                self.control(Rect(304 + i * 195, y, 180, 48), label, lambda o=op: a.v6_workshop(o),
                             ok and mode is None)
            return
        buttons = []
        if mode == 'sacrifice':
            buttons.append((f"제물 확정 · {g.price(ws['sacrificeCost'])}냥", a.v6_confirm, ui['material'] is not None))
            if row and row.get('learned'):
                skill = v6_skill(g, a.v6_sacrifice_skill())
                buttons.append((f"숙련 대상 · {skill['name'] if skill else ''}", a.v6_cycle_sacrifice_skill, True))
        elif mode == 'merge':
            buttons.append((f"합성 확정 · {g.price(ws['mergeCost'])}냥", a.v6_confirm, ui['material'] is not None))
            other = a.v6_unit(ui['material'])
            if row and other and row.get('augment') and other.get('augment'):
                keep = a.v6_unit(a.v6_merge_keep())
                buttons.append((f"남길 증강 · {units_v6.augment_defs(g)[keep['augment']]['name']}",
                                a.v6_toggle_merge_keep, True))
        elif mode == 'promote':
            for branch in units_v6.promote_options(g, uid):
                buttons.append((f"전직 · {units_v6.archetype(g, branch)['name']}", lambda b=branch: a.v6_promote(b), True))
        elif mode == 'imprint':
            defs = units_v6.augment_defs(g)
            if ui['confirm']:
                buttons.append((f"바꾸기 확정 · {defs[ui['confirm']['augment']]['name']}",
                                lambda x=ui['confirm']['augment']: a.v6_imprint(x, True), True))
            else:
                for token in dict.fromkeys(v6['augment_tokens']):
                    buttons.append((f"각인 · {defs[token]['name']}", lambda x=token: a.v6_imprint(x), True))
        buttons = buttons[:3]
        for i, (label, callback, ok) in enumerate(buttons):
            r = Rect(304 + i * 324, y, 312, 48)
            self.control(r, self.fit_label([label, label.split(' · ')[0]], r.w - 24), callback, ok)
        if len(buttons) < 3:
            # 남는 칸에는 지금 단계에서 할 일을 적어 빈 줄을 만들지 않는다.
            picked = ui['material'] is not None
            hint = {'sacrifice': '재료 고름 · 확정하면 재료는 사라지오' if picked else '재료로 쓸 유닛 카드를 누르시오',
                    'merge': '재료 고름 · 확정하면 한 몸이 되오' if picked else '같은 원형 유닛 카드를 누르시오',
                    'promote': '갈래를 누르면 바로 전직하오',
                    'imprint': '바꾸면 되돌릴 수 없소' if ui['confirm'] else '새길 증강을 누르시오'}.get(mode, '')
            x = 304 + len(buttons) * 324
            r = Rect(x, y, 1264 - x, 48)
            self.frame('chip.png', r, 3)
            self.text(r.cx, r.cy, self.fit_label([hint, hint.split(' · ')[0]], r.w - 24, 18, False), r.w - 24, 18,
                      MUTED, 'center')

    def shop_intro(self, product, width):
        """상점 카드 소개: 데이터의 brief(핵심 한 줄)를 쓴다. 없으면 효과의 첫 구절 중 2줄에 드는 것까지만.
        줄임표는 붙이지 않는다. 전문은 [자세히]에 있다."""
        wrap = lambda t: self.a._wrap_lines(t, width, small=True) or ['']
        brief = product.get('brief')
        if brief and len(wrap(brief)) <= 2:
            return brief
        text = product.get('effect', '')
        if len(wrap(text)) <= 2:
            return text
        parts = [p.strip(' .') for p in text.replace('. ', '.|').replace(' · ', '|').replace(', ', '|').split('|')]
        intro = ''
        for part in (p for p in parts if p):
            trial = (intro + ' · ' + part) if intro else part
            if len(wrap(trial)) > 2:
                break
            intro = trial
        return intro or brief or text

    def fit_size(self, value, width, sizes=(32, 20, 18)):
        """잘리지 않는 가장 큰 글자 크기. 이름처럼 한 줄이어야 하는 글에 쓴다."""
        for size in sizes:
            flags = dict(big=size == 32, hero=size == 40, small=size == 18)
            if self.a._text_size(value, **flags)[0] <= width:
                return size
        return sizes[-1]

    def results(self):
        a, g, s = self.a, self.g, self.s
        phase = s['phase']
        if phase == 'REWARD':
            title = g.row['id'] + ' 라운드 완료'
            reward = s['reward']
            # 총액과 잔액을 먼저, 산출 내역은 한 줄로 묶는다(2026-12-07 문구 압축).
            rows = [('완주 점수', f"{s['score']:,} / {s['target']:,}점"),
                    ('받을 금액', f"+{reward['total']}냥"),
                    ('내역', f"기본 {reward['base']} · 투척 {reward['remaining']} · 보너스 {reward['interest'] + reward['bonus']}"),
                    ('잔액', f"{s['coins']} → {s['coins'] + reward['total']}냥")]
            actions = a.reward_actions()
            if g.is_demo_last_round() and not s.get('demo_cycle'):
                actions = [('보상 받고 데모 결과', a.primary, True)]
        elif phase == 'DEMO_END':
            title = '데모 종료'
            rows = [('완주한 라운드', '1막 3라운드'), ('누적 점수', f"{s['total']:,}점"), ('잔액', f"{s['coins']}냥")]
            actions = [('계속하기 · 무한 모드', a.continue_infinite, True), ('타이틀로', a.back_to_title, True)] if a.show_infinite_option else [('타이틀로', a.back_to_title, True)]
        elif phase in ('LOSE', 'WIN'):
            title = f"무한 모드 {s['demo_cycle']}회차 종료" if s.get('demo_cycle') else '라운드 종료' if phase == 'LOSE' else '완주!'
            rows = [('도달 라운드', g.row['id']), ('이번 점수', f"{s['score']:,} / {s['target']:,}점"),
                    ('누적 점수', f"{s['total']:,}점"), ('남은 투척', str(s.get('tosses', 0))), ('잔액', f"{s['coins']}냥")]
            actions = [('타이틀로', a.back_to_title, True)]
        elif phase == 'CHOICE':
            title = '다음 라운드 준비'
            rows = [('수령 보상', f"+{s['reward']['total']}냥"), ('잔액', f"{s['coins']}냥")]
            actions = [('상점으로', g.enter_shop, True), ('상점 건너뛰기', lambda: g.advance_round(True), g.ready_for_next_round())]
        else:
            title = '출전 준비'
            rows = [('출전 덱', f"{len(s['deck'])}/{s['capacity']}장"), ('목표', f"{s['target']:,}점")]
            actions = [('출전', a.primary, g.ready_for_next_round())]
        # 패널 높이를 줄 수에 맞추고 RESULT 영역 안에서 세로 가운데에 둔다.
        height = min(RESULT.h, 96 + len(rows) * 64)
        panel = Rect(RESULT.x, RESULT.y + (RESULT.h - height) // 2, RESULT.w, height)
        top = panel.y + panel.h
        self.use('result', panel)
        self.frame('demo-end-panel.png' if phase == 'DEMO_END' else 'panel.png', panel)
        self.text(640, top - 48, title, 600, 32, INK, 'center')
        if phase == 'REWARD':
            self.image('fx-coin.png', panel.x + 24, top - 72, 6, 0 if a.reduced else int(self.now * 10) % 6)
        for i, (label, value) in enumerate(rows):
            y = top - 112 - i * 64
            # 줄 받침판으로 항목과 값을 잇는다.
            self.frame('chip.png', Rect(panel.x + 24, y - 24, panel.w - 48, 48), 3)
            self.text(panel.x + 48, y, label, 200)
            self.text(panel.x + panel.w - 48, y, value, 360, 20, GOLD, 'right', role='balance' if label == '잔액' else 'reward' if label == '받을 금액' else None)
        self.use('result-action', RESULT_ACTION)
        for i, (label, callback, enabled) in enumerate(actions[:2]):
            self.control(Rect(304 + i * 352, 84, 320 if len(actions) > 1 else 672, 56), label, callback, enabled, primary=i == 0 and enabled)

    def xy(self, node):
        return self.a.xy(node)

    def board(self):
        a, g, s = self.a, self.g, self.s
        area = PLAY['board']
        self.use('board', area)
        board = g.board
        nodes = [n for n in board['nodes'] if not n.get('aliasOf')]
        layers = visible_layers(snapshot_layers(g, fast=True), a.layers)
        obstacles = set(g.obstacles)
        # 규칙 v4 맵: 장식 판 위에 작은 사각 칸(12px 원본 × 3)을 둔다.
        v4 = self.image('map-v4-board.png', area.x, area.y)
        cell = 18 if v4 else 24
        if 'board' in layers:
            pairs = set()
            for path in board.get('drawPaths', {}).values():
                for origin, dest in zip(path, path[1:]):
                    key = tuple(sorted((origin, dest)))
                    if key in pairs or origin in obstacles or dest in obstacles:
                        continue
                    pairs.add(key)
                    ax, ay = self.xy(origin)
                    bx, by = self.xy(dest)
                    length = math.hypot(bx - ax, by - ay)
                    if v4:
                        count = max(1, math.ceil(length / 30))
                        asset = 'map-v4-path-' + bar_kind(ax, ay, bx, by) + '.png'
                    else:
                        count = max(1, math.ceil(length / 42))
                        asset = 'path-h.png' if abs(by - ay) < 1 else 'path-v.png' if abs(bx - ax) < 1 else 'path-diag.png'
                    for index in range(1, count):
                        x, y = ax + (bx - ax) * index / count, ay + (by - ay) * index / count
                        self.image(asset, x - cell, y - cell)
            for node in nodes:
                x, y = self.xy(node['id'])
                if not area.contains(Rect(x - cell, y - cell, cell * 2, cell * 2)):
                    continue
                kind = ('wall' if node['id'] in obstacles else 'start' if node['id'] == '0' else 'center' if node['id'] == 'C'
                        else 'gate-finish' if node['id'] in ('G', 'END') else 'corner' if node['id'] in ('5', '10', '15') else 'normal')
                if v4 and self.image(f'map-v4-cell-{kind}.png', x - cell, y - cell):
                    continue
                old = {'wall': 'board-cell-wall.png', 'start': 'board-cell-start.png', 'center': 'board-cell-center.png',
                       'gate-finish': 'board-cell-corner.png', 'corner': 'board-cell-corner.png'}.get(kind, 'board-cell.png')
                if not self.image(old, x - 24, y - 24):
                    self.fill(Rect(x - cell, y - cell, cell * 2, cell * 2), TEAL)
                if node['id'] in ('0', 'G', 'END'):
                    self.image('special-gate.png', x - 24, y - 24)
            for wall in board.get('walls', []):
                ox, oy, _, _, step, _ = board_geometry(board)[1]
                x, y = ox + wall[0] * step, oy - wall[1] * step
                if not (v4 and self.image('map-v4-cell-wall.png', x - cell, y - cell)):
                    self.image('board-cell-wall.png', x - 24, y - 24)
            if v4:
                self.image('map-v4-border.png', area.x, area.y)
        if 'specials' in layers:
            for tile in layers['specials']:
                x, y = self.xy(tile['pos'])
                tt = tile['type']
                is_demerit = tt in ('tax', 'thorns', 'trap')
                kind = 'trap' if is_demerit else 'treasure' if tt in ('treasure', 'fortune') else 'bonus'
                if not (v4 and self.image(f'map-v4-overlay-{kind}.png', x - cell, y - cell)):
                    self.image(f'special-{kind}.png', x - 24, y - 24)
                # 메리트(민트/금색)와 디메리트(주홍) 색 테두리 구분 (글자 설명은 칸 클릭 인스펙터·GM 주목에서 표시)
                self.a.box(round(x - cell + 2), round(y - cell + 2), cell * 2 - 4, cell * 2 - 4,
                           ORANGE if is_demerit else MINT, False)
        focus = getattr(a, 'gm_focus', None)
        if focus and focus.get('until', 0) > self.now and focus.get('pos'):
            fx_x, fx_y = self.xy(focus['pos'])
            fcolor = ORANGE if focus.get('polarity') == 'demerit' else MINT
            self.pulse_outline(Rect(round(fx_x - cell - 2), round(fx_y - cell - 2), cell * 2 + 4, cell * 2 + 4),
                               5.0, fcolor, 3)
            ftag = self.fit_label([f"변화:{focus.get('title', '')}", '변화'], 116, 18)
            self.text(fx_x, fx_y + cell + 12, ftag, 116, 18, fcolor, 'center', bold=True)
        self.tile_drops(cell)
        self.goal_guide(cell)
        if 'bosses' in layers:
            for guard in layers['bosses']:
                x, y = self.motion_xy(guard['id'], True, guard['pos'])
                name = 'boss' if guard['role'] == 'extra' else 'gatekeeper' if guard['role'] in ('gate', 'shortcut', 'gatekeeper') else 'scout' if guard['kind'] == 'scout' else 'elite'
                if not self.image('enemy-' + name + '.png', x - 36, y - 36, 4, 0 if a.reduced else int(self.now * 4) % 4):
                    a.sprite_frame(guard['kind'], 'idle', x, y, 72)
                full = max(1, g.stats(guard)['maxHp'])
                self.fill(Rect(round(x - 30), round(y + 38), 60, 6), DARK)
                self.fill(Rect(round(x - 30), round(y + 38), max(0, round(60 * guard['hp'] / full)), 6), ORANGE)
                if guard.get('next'):
                    nx, ny = self.xy(guard['next'])
                    self.image('fx-next-step.png', nx - 24, ny - 24, 4, int(self.now * 6) % 4)
        active = g.active()
        if 'pieces' in layers:
            waiting = [gr for gr in g.living() if gr['pos'] is None]
            for group in g.living():
                if group['pos'] is None:
                    # 대기 말은 판 왼쪽 여백에 세로로 둔다(보드 밖으로 나가 안 보이던 문제).
                    slot = waiting.index(group)
                    x, y = PLAY['board'].x + 56, PLAY['board'].y + 64 + slot * 64
                else:
                    x, y = self.motion_xy(group['id'], False, group['pos'])
                if not PLAY['board'].contains(Rect(round(x - 24), round(y - 24), 48, 48)):
                    continue
                self.image('piece-' + 'abcd'[group['ids'][0] % 4] + '.png', x - 24, y - 24, 4, 0 if a.reduced else int(self.now * 4) % 4)
                health = sum(s['pieces'][i]['hp'] for i in group['ids'])
                full = max(1, sum(g.stats(s['pieces'][i])['maxHp'] for i in group['ids']))
                self.fill(Rect(round(x - 24), round(y - 30), 48, 6), DARK)
                self.fill(Rect(round(x - 24), round(y - 30), max(0, round(48 * health / full)), 6), MINT)
                if active and group['id'] == active['id']:
                    self.image('cursor-select.png', x - 24, y - 24, 2, int(self.now * 3) % 2)
                if not a.action and s['phase'] in ('DRAW', 'SELECT'):
                    a.buttons.append((x - 24, y - 24, 48, 48, lambda ix=group['id']: a.choose_piece(ix)))
        self.v6_board_marks(cell)
        if self.flow['board_mode'] == 'move_routes':
            # 도착 후보는 적·말 그림 위에 그린다. 적이 선 칸(전투)도 어디를 누를지 보이게 한다(2026-12-07).
            self.routes(cell)
        self.v6_bet_targets()
        fx = a.action_fx or {}
        if fx.get('type') in ('strike', 'battleEnd'):
            x, y = self.xy(fx.get('pos') or '0')
            name = 'fx-caught.png' if fx['type'] == 'battleEnd' and not fx.get('win') else 'fx-hit.png'
            self.image(name, x - 48, y - 48, 6, min(5, int(a.effect_progress() * 6)))
        elif fx.get('type') in ('step', 'score', 'tile', 'loot', 'wave_warning', 'wave_spawn'):
            x, y = self.xy(fx.get('pos') or '0')
            name = ('fx-dust.png' if fx['type'] == 'step' else 'fx-score-pop.png' if fx['type'] == 'score'
                    else 'fx-hit.png' if fx['type'] == 'wave_spawn' else 'fx-sparkle.png')
            rect = PLAY['board']
            self.image(name, max(rect.x, min(x - 48, rect.x + rect.w - 96)),
                       max(rect.y, min(y - 48, rect.y + rect.h - 96)), 6, min(5, int(a.effect_progress() * 6)))
        self.v6_wave_plaque()

    def tile_drops(self, cell):
        """v6 보드 칸 드롭템(loot_skills.drops_view). 소비된 칸은 그리지 않고, 전설은 빛기둥을 뒤에 세운다.
        착지 전에는 추가 속성이 숨겨져 있어(attr_hidden) 아이콘 위에 작은 반짝임만 둔다."""
        drops = loot_skills.drops_view(self.g) if self.s.get('v6') else []
        area = PLAY['board']
        for drop in drops:
            if drop.get('consumed'):
                continue
            try:
                x, y = self.xy(str(drop['pos']))
            except (KeyError, TypeError, ValueError):
                continue
            rarity = drop.get('rarity', 'common')
            if drop.get('beam') and area.contains(Rect(round(x - 24), round(y - 12), 48, 72)):
                self.image(drop['beam'], x - 24, y - 12, scale=1)
            if area.contains(Rect(round(x - cell), round(y - cell), cell * 2, cell * 2)):
                if not self.image(drop.get('icon') or drop_asset(rarity), x - cell, y - cell, scale=cell * 2 / 24):
                    self.image('special-treasure.png', x - 24, y - 24)
                if drop.get('attr_hidden') and not self.a.reduced:
                    self.image('fx-sparkle.png', x - 12, y, 6, int(self.now * 8) % 6, scale=1)

    def v6_board_marks(self, cell):
        """v6 보드 표시: 길목 도깨비 발자국, 다음 증원 칸, 길잡이 목표 칸."""
        a, g, s = self.a, self.g, self.s
        v6 = s.get('v6')
        if not v6:
            return
        frame = 0 if a.reduced else int(self.now * 6) % 4
        for guard in s['guards']:
            info = guard.get('v6') or {}
            if guard['hp'] <= 0:
                continue
            for pos in info.get('footprints') or ():
                x, y = self.xy(pos)
                self.image('fx-next-step.png', x - 24, y - 24, 4, frame)
        view = waves_v6.wave_view(g)
        for upcoming in ((view or {}).get('upcoming') or ()):
            if upcoming.get('node') and (upcoming['warned'] if 'warned' in upcoming else upcoming.get('remaining', 99) <= 1):
                x, y = self.xy(upcoming['node'])
                self.pulse_outline(Rect(round(x - cell), round(y - cell), cell * 2, cell * 2), 4.0, ORANGE, 2)
                self.image('v6/intent-summon.png', x - 12, y - 12, scale=1)
        bet = v6.get('bet')
        target = bet['target'] if bet else a.v6_ui.get('bet_target')
        if target is not None and s['phase'] in ('SELECT', 'RETHROW'):
            x, y = self.xy(target)
            self.pulse_outline(Rect(round(x - cell), round(y - cell), cell * 2, cell * 2), 5.0, MINT, 3)
            self.image('icon-target.png', x - 12, y - 12, scale=2)

    def v6_bet_targets(self):
        """flow_bt.BOARD_INPUT_TREE 결과에 따라 보드 칸 클릭 대상을 단일 분기로 등록한다."""
        a, g = self.a, self.g
        mode = self.flow['board_mode']
        if mode == 'bet_pick':
            handler = a.v6_bet_pick
        elif mode == 'inspect':
            handler = a.v6_inspect_tile
        else:
            return
        walls = set(g.obstacles)
        for node in g.board['nodes']:
            if node.get('aliasOf') or node['id'] in walls or node['id'] in ('END',):
                continue
            x, y = self.xy(node['id'])
            a.buttons.append((round(x - 22), round(y - 22), 44, 44, lambda pos=node['id'], fn=handler: fn(pos)))

    def v6_tile_inspector(self):
        """flow_bt.MODAL_TREE가 tile_inspector를 최상단으로 선택했을 때만 칸 효과를 한 줄로 설명한다."""
        a, g, s = self.a, self.g, self.s
        if self.flow['modal'] != 'tile_inspector':
            return
        pos = getattr(a, 'inspected_tile', None)
        parts, short_parts = [], []
        pol = None
        tile = next((t for t in g.plan_now()['tiles'] if t['pos'] == pos), None)
        if tile:
            meta = next((x for x in g.data['specialTiles'] if x['id'] == tile['type']), None)
            if meta:
                pol = 'demerit' if tile['type'] in ('tax', 'thorns') else 'merit'
                parts.append(f"{meta['name']}({meta.get('effect', '')})")
                short_parts.append(meta['name'])
        if s.get('v6'):
            drop = next((d for d in (loot_skills.drops_view(g) or ()) if d['pos'] == pos and not d['consumed']), None)
            if drop:
                pol = pol or 'merit'
                parts.append(f"드롭 {drop['name']}")
                short_parts.append(f"드롭 {drop['name']}")
        guard = next((b for b in s.get('guards', ()) if b['hp'] > 0 and b['pos'] == pos), None)
        if guard:
            pol = 'demerit'
            arm = (guard.get('v6') or {}).get('armor', 0)
            atk = g.stats(guard)['attack']
            g_full = f"{guard['name']} HP{guard['hp']}/공{atk}" + (f"/갑{arm}" if arm else '')
            parts.append(g_full)
            short_parts.append(f"{guard['name']} HP{guard['hp']}")
        focus = getattr(a, 'gm_focus', None)
        if focus and focus.get('pos') == pos and focus.get('until', 0) > self.now:
            parts.append(f"GM:{focus.get('detail', focus.get('title', ''))}")
            short_parts.append('GM 변화')
        tag = '[디메리트]' if pol == 'demerit' else '[메리트]' if pol == 'merit' else '[칸]'
        tcol = ORANGE if pol == 'demerit' else MINT if pol == 'merit' else GOLD
        pos_lbl = a.label_pos(pos)
        full = f"{tag} {pos_lbl} · " + (' · '.join(parts) if parts else '일반 칸')
        mid = f"{tag} {pos_lbl} · " + (' · '.join(short_parts) if short_parts else '일반 칸')
        brief = f"{tag} {pos_lbl}"
        max_text_w = 408
        line = self.fit_label([full, mid, brief], max_text_w, 18)
        text_px = a._text_size(line, small=True, bold=True)[0]
        box_w = min(504, max(220, text_px + 96))
        box = Rect(20, 774, box_w, 46)
        region = self.region
        self.use('tile-inspector', box)
        self.frame('panel.png', box)
        self.text(box.x + 14, box.cy, line, box.w - 88, 18, tcol, bold=True)
        self.control(Rect(box.x + box.w - 70, box.y + 1, 64, 44), '닫기',
                     lambda: setattr(a, 'inspected_tile', None), overlay=False)
        self.region = region

    def v6_wave_plaque(self):
        """보드 윗테두리의 증원 예고판(waves_v6.wave_view): 다음 적 이름과 남은 이동 수. 머리 줄(y 848)에 맞춘다."""
        a, g = self.a, self.g
        if not self.s.get('v6'):
            return
        view = waves_v6.wave_view(g)
        upcoming = (view or {}).get('next')
        if not upcoming:
            return
        remaining = upcoming['remaining']
        when = '다음 이동 뒤' if remaining <= 1 else f'{remaining}번 이동 뒤'
        rect = Rect(220, 828, 384, 40)
        region = self.region
        self.use('wave', rect)
        self.frame('chip.png', rect, 3)
        self.image('v6/intent-summon.png', rect.x + 8, rect.y + 8, scale=1)
        line = self.fit_label([f"증원 {upcoming['name']} · {when}", f"증원 · {when}"], rect.w - 56, 18)
        self.text(rect.x + 36 + (rect.w - 44) / 2, rect.cy, line, rect.w - 56, 18, ORANGE, 'center', bold=True)
        self.region = region

    def v6_trait_badge(self):
        """보드 윗테두리 왼쪽의 현재 라운드 고유 특성 배지(procgen_v6.match_view). 클릭/포커스로 효과를 펼친다."""
        a, g, s = self.a, self.g, self.s
        if not s.get('v6') or self.phase == 'COMBAT':
            return
        mv = procgen_v6.match_view(g)
        if not mv:
            return
        cur = next((r for r in mv.get('rounds', ()) if r.get('current')), None)
        if not cur:
            return
        uses = cur.get('uses_left')
        suffix = '·소진' if uses == 0 else (f'·{uses}' if uses is not None else '')
        rect = Rect(16, 826, 196, 44)
        region = self.region
        self.use('round-trait', rect)
        text = self.fit_label([f"{cur['badge']}{suffix}", f"{cur['name']}{suffix}", cur['name']], rect.w - 16, 18)
        self.control(rect, text, a.v6_toggle_trait, True, primary=bool(a.v6_ui.get('trait_open')))
        if a.v6_ui.get('trait_open'):
            box = Rect(20, 742, 420, 78)
            self.use('round-trait-detail', box)
            self.frame('panel.png', box)
            self.text(box.x + 16, box.y + box.h - 22, cur['name'], box.w - 32, 18, GOLD, bold=True)
            self.text_block(box.cx, box.y + 30, cur['effect'], box.w - 32, 18, INK, 2)
        self.region = region

    def v6_guide_bar(self):
        """보드 아랫테두리의 길잡이 줄(조작 줄 y 326에 맞춤): 칸 고르기 안내 → 전후 적중률·비용 + [베팅][취소]."""
        a, g, s = self.a, self.g, self.s
        v6 = s.get('v6')
        if (not v6 or self.phase not in ('SELECT', 'RETHROW') or a.action or a.throw_until
                or getattr(a, 'inventory_open', False) or v6.get('pending_loot')):
            return
        y = 304
        bet = v6.get('bet')
        chip = Rect(108, y, 336, 44)
        if bet:
            label = a.label_pos(bet['target'])
            line = (self.fit_label([f"길잡이 {label} · 적중 {round(bet['before'] * 100)}% → {round(bet['after'] * 100)}%",
                                    f"길잡이 · 적중 {round(bet['after'] * 100)}%"], 600, 18)
                    if bet.get('active') else self.fit_label([f'길잡이 {label} · 다시 던져 보정 끝남', '길잡이 보정 끝남'], 600, 18))
            width = min(628, self.a._text_size(line, small=True, bold=True)[0] + 48)
            chip = Rect(108, y, width, 44)
            self.use('guide', chip)
            self.frame('chip.png', chip, 3)
            self.text(chip.cx, chip.cy, line, chip.w - 24, 18, MINT, 'center', bold=True)
            return
        if not a.v6_bet_open():
            return
        preview = a.v6_bet_preview()
        if preview is None:
            cost = units_v6.guide_cost(g)
            line = f"보드 칸을 누르면 길잡이 베팅 · {'무료' if cost == 0 else str(cost) + '점'}"
            width = self.a._text_size(line, small=True, bold=True)[0] + 48
            chip = Rect(108, y, width, 44)
            self.use('guide', chip)
            self.frame('chip.png', chip, 3)
            self.text(chip.cx, chip.cy, line, chip.w - 24, 18, INK, 'center', bold=True)
            return
        self.use('guide', Rect(108, y, 628, 44))
        self.frame('chip.png', chip, 3)
        label = a.label_pos(preview['target'])
        before, after = round(preview['before'] * 100), round(preview['after'] * 100)
        est = '예상 ' if preview.get('estimated') else ''
        if not preview['reachable']:
            options, color = [f'{label} · 이번 패로 닿지 않음', '닿지 않는 칸'], ORANGE
        elif not preview['affordable']:
            options, color = [f"{label} · 점수 부족({preview['cost']}점)", '점수 부족'], ORANGE
        else:
            options = [f"{label} · {est}{before}% → {after}% · 잔액 {preview['pool']}→{preview['pool_after']}",
                       f'{label} · {est}{before}% → {after}%', f'{est}{before}% → {after}%']
            color = MINT
        self.text(chip.cx, chip.cy, self.fit_label(options, chip.w - 24, 18), chip.w - 24, 18, color, 'center',
                  bold=True)
        ok = preview['reachable'] and preview['affordable']
        self.control(Rect(456, y, 148, 44), '베팅 · 무료' if preview['free'] else f"베팅 · {preview['cost']}점",
                     a.v6_bet_confirm, ok)
        self.control(Rect(616, y, 120, 44), '취소', lambda t=preview['target']: a.v6_bet_pick(t))

    def v6_loot_popup(self, panel):
        """가방이 가득 찼을 때 드롭 대기(pending_loot) 창: [장착 · 유닛] / [교체 · 가방 칸] / [포기].
        고를 때까지 다른 버튼을 막는다(새 드롭이 덮어써 사라지지 않게)."""
        a, g, s = self.a, self.g, self.s
        v6 = s.get('v6')
        gear = v6 and v6.get('pending_loot')
        if not gear or a.action or a.throw_until or getattr(a, 'inventory_open', False):
            return
        rows = (min(4, len(v6['units'])) + 1) // 2 + (1 if v6['bag'] else 0) + 1
        height = 190 + rows * 52 - 8 + 16
        panel = Rect(panel.x, panel.y + panel.h - height, panel.w, height)  # 윗변을 고정하고 버튼 줄 수만큼 높이를 맞춘다
        self.use('inventory', panel)
        self.frame('panel.png', panel)
        top, tw = panel.y + panel.h, panel.w - 32
        self.text(panel.cx, top - 30, '가방이 가득 찼소 · 하나를 고르시오', tw, 20, GOLD, 'center', bold=True)
        self.image(drop_asset(gear.get('rarity')), panel.x + 16, top - 108, scale=2)
        skill = v6_skill(g, gear.get('skill'))
        name = f"{gear['name']} · {V6_RARITY.get(gear.get('rarity'), '')}"
        self.text(panel.x + 76, top - 64, name, tw - 60, 20, v6_rarity_color(gear.get('rarity')), bold=True)
        brief = (skill or {}).get('brief') or v6_trigger_text(g, skill)
        self.text(panel.x + 76, top - 94, self.fit_label([brief, v6_trigger_text(g, skill)], tw - 60, 18, False),
                  tw - 60, 18)
        attr = loot_skills.attribute_defs(g).get(gear.get('attr')) if gear.get('attr') else None
        note = f"{attr['name']}: {attr['effect']}" if attr else '장착하면 그 유닛의 습득 기술은 사라지오'
        self.text(panel.cx, top - 124, self.fit_label([note, attr['name'] if attr else '장착 시 기존 기술 소멸'], tw, 18,
                                                     False), tw, 18, MINT if attr else MUTED, 'center')
        width = (panel.w - 48) // 2
        units = [units_v6.unit(g, uid) for uid in v6['field'] + v6['bench']][:4]
        # 위에서 아래로: 장착(유닛 수만큼 2열) → 교체(가방 칸) → 포기. 첫 줄은 안내 글 바로 아래.
        rows = []
        for k in range(0, len(units), 2):
            rows.append([(self.fit_label([f"장착 · {row['name']}", row['name']], width - 24),
                          lambda u=row['uid']: a.v6_resolve_loot('equip', u)) for row in units[k:k + 2]])
        if v6['bag']:
            rows.append([(self.fit_label([f"교체 · {item['name']}", f'교체 · 가방{k + 1}'], width - 24),
                          lambda i=k: a.v6_resolve_loot('replace', index=i)) for k, item in enumerate(v6['bag'][:2])])
        rows.append([('포기', lambda: a.v6_resolve_loot('leave'))])
        y = top - 190
        for line in rows:
            for k, (label, callback) in enumerate(line):
                self.control(Rect(panel.x + 16 + k * (width + 16), y, width, 44), label, callback, overlay=True)
                a.loot_buttons.append((panel.x + 16 + k * (width + 16), y, width, 44, callback))  # 팝업 전용 포커스 목록
            y -= 52
        # 창 밖을 눌러도 아래 화면이 반응하지 않게 화면 전체를 마지막 덮개로 둔다.
        a.overlay_buttons.append((0, 0, 1280, 900, lambda: None))

    def goal_guide(self, cell):
        """목표 안내(2026-12-07): 출발·관문·완주 이름표, 관문·완주 칸 금테, 지금 말에서 관문까지 가장 짧은 길을 점으로 잇는다.
        이동 단계에는 도착 후보 표시가 길을 대신한다."""
        a, g, s = self.a, self.g, self.s
        for pos, label, dx, dy, align in (('0', '출발', 0, -cell - 12, 'center'), ('G', '관문', 0, -cell - 12, 'center'),
                                          ('END', '완주', -cell - 8, 0, 'right')):
            if not any(n['id'] == pos for n in g.board['nodes']):
                continue
            x, y = self.xy(pos)
            if pos != '0':
                self.pulse_outline(Rect(round(x - cell), round(y - cell), cell * 2, cell * 2), 3.0, GOLD, 1)
            if s['phase'] != 'MOVE':  # 이동 단계에는 도착 후보의 '관문 n칸' 표시와 겹치지 않게 이름표를 숨긴다.
                self.text(x + dx, y + dy, label, 64, 18, GOLD, align, role='goal-label', bold=True)
        active = g.active()
        if s['phase'] not in ('DRAW', 'SELECT', 'RETHROW') or not active or a.action or a.throw_until:
            return
        path = g.board_path(active['pos'] or '0', 'G')
        if not path or len(path) < 2:
            return
        points = [self.xy(pos) for pos in path]
        march = 0 if a.reduced else (self.now * 40) % 23
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            length = math.hypot(bx - ax, by - ay)
            t = march
            while t < length:
                px, py = ax + (bx - ax) * t / length, ay + (by - ay) * t / length
                self.a.box(round(px - 2), round(py - 2), 4, 4, GOLD)
                t += 23
        self.record('goal-path', PLAY['board'], steps=len(path) - 1)

    def routes(self, cell):
        """이동 선택지마다 색(가·나·다)을 정해 첫 걸음 방향 화살표와 도착 표시를 둔다.
        가리키거나 고른 선택지는 지나는 칸을 점선으로 미리 보여 준다."""
        a, g = self.a, self.g
        options = a.vm.route_options(g)
        active = g.active()
        start = active['pos'] if active and active['pos'] is not None else '0'
        selected = a.key_route if a.key_route in options else None
        plans = []
        for k, route in enumerate(options):
            key = ROUTE_KEYS[k % len(ROUTE_KEYS)]
            back = g.destinations().get('back', []) if route == 'back' else []
            dest = (back[-1]['pos'] if back else start) if route == 'back' else route
            x, y = self.xy(dest)
            if math.hypot(a.mouse[0] - x, a.mouse[1] - y) <= 22:
                selected = route
            # preview()의 경로 단계는 {'pos': 칸} 사전이다.
            path = [step['pos'] for step in a.preview_route(route)['path']] or [dest]
            plans.append((route, key, dest, x, y, path))
        for route, key, dest, x, y, path in plans:
            if route != selected:
                continue
            points = [self.xy(start)] + [self.xy(pos) for pos in path]
            for (ax, ay), (bx, by) in zip(points, points[1:]):
                length = math.hypot(bx - ax, by - ay)
                count = max(1, math.ceil(length / 30))
                asset = f'map-v4-preview-{key}-{bar_kind(ax, ay, bx, by)}.png'
                for index in range(1, count):
                    px, py = ax + (bx - ax) * index / count, ay + (by - ay) * index / count
                    if not self.image(asset, px - cell, py - cell):
                        self.fill(Rect(round(px - 3), round(py - 3), 6, 6), GOLD)
            a.hover_path = a.preview_route(route)
        sx, sy = self.xy(start)
        for route, key, dest, x, y, path in plans:
            # 첫 걸음 칸 위에 그 선택지 색의 방향 화살표를 둔다.
            fx, fy = self.xy(path[0])
            direction = heading(sx, sy, fx, fy) if (fx, fy) != (sx, sy) else heading(sx, sy, x, y)
            if not self.image(f'map-v4-arrow-{key}-{direction}.png', fx - cell, fy - cell):
                self.image('fx-next-step.png', fx - 24, fy - 24, 4, 0)
            frame = 0 if a.reduced else int(self.now * 6) % 4
            if not self.image(f'map-v4-destination-{key}.png', x - cell, y - cell, 4, frame):
                self.image('cursor-select.png', x - 24, y - 24, 2, 1)
            if route == selected:
                self.image(f'map-v4-route-{key}.png', x - cell, y - cell)
            # 도착 후보마다 관문까지 남은 칸 수를 붙여 어디로 가야 하는지 비교하게 한다(2026-12-07).
            left = g.board_path(dest, 'G') if dest not in ('G', 'END') else [dest]
            guarded = any(b['hp'] > 0 and b['pos'] == dest for b in g.state['guards'])
            if guarded:
                self.pulse_outline(Rect(round(x - cell), round(y - cell), cell * 2, cell * 2), 4.0, ORANGE, 2)
            if left:
                # 칸 간격 80에서 이웃 칸 표시끼리 겹치지 않게 짧게 쓴다(2026-12-07).
                tag = '관문 도착' if len(left) == 1 else f'관문 {len(left) - 1}칸'
                if guarded:  # 적이 선 칸: 도착하면 전투가 시작된다.
                    tag = '전투'
                self.text(x, y + cell + 12, tag, 96, 18, ORANGE if guarded else GOLD if route == selected else INK,
                          'center', role='route-distance', bold=True)
            hit = cell + 2
            a.buttons.append((x - hit, y - hit, hit * 2, hit * 2, lambda r=route: a.pick_destination(r)))
            self.trace['buttons'].append(dict(rect=Rect(round(x - hit), round(y - hit), hit * 2, hit * 2),
                                              text='도착 ' + a.label_pos(dest), enabled=True,
                                              primary=route == selected, region=self.region))

    def v3_effect(self, fx, cx, cy, region=None, scale=3):
        age = self.now - fx['start']
        if self.a.reduced or not 0 <= age < fx['duration']:
            return
        w = 192 if fx['kind'] == 'jackpot' else 32 * scale
        x, y = cx - w / 2, cy - 16 * scale
        if region:
            x = max(region.x, min(x, region.x + region.w - w))
            y = max(region.y, min(y, region.y + region.h - 96))
        frame = min(fx['frames'] - 1, int(age / fx['duration'] * fx['frames']))
        # 'hit'은 적이 내 말을 치는 효과(2026-12-07): 베기 그림을 내 말 쪽에 그린다.
        sprite = 'slash' if fx['kind'] == 'hit' else fx['kind']
        self.image(f"fx-{sprite}.png", x, y, fx['frames'], frame, scale=scale)

    def hp(self, rect, current, maximum, juice=None):
        """HP 막대 3단: 배경 → 밝은 잔상(Damage Trail) → 실제 HP. juice는 CombatJuice.sync()의 결과."""
        self.frame('bar-hp.png', rect, 2)
        if juice:
            current = juice['hp']
            ratio = max(0, min(1, juice['trail'] / max(1, maximum)))
            shown = round(rect.w * max(0, min(1, current / max(1, maximum))))
            trail = round(rect.w * ratio)
            if trail > shown:
                # 충돌 직후 유지 구간은 금색 번쩍임, 따라오는 구간은 상아색 잔상.
                color = TRAIL_HOLD_COLOR if juice['holding'] else TRAIL_DECAY_COLOR
                self.fill(Rect(rect.x + shown, rect.y + 3, trail - shown, rect.h - 6), color)
        fill = self.asset('bar-hp-fill.png')
        width = round(rect.w * max(0, min(1, current / max(1, maximum))))
        if fill and width:
            # 9분할 막대의 안쪽을 채우되 실제 비율에서 오른쪽을 자른다.
            dx = rect.x
            for sx, sw, dw in ((0, 2, 6), (2, fill.w - 4, rect.w - 12), (fill.w - 2, 2, 6)):
                shown = min(width, dw)
                if shown > 0:
                    source = max(1, round(sw * shown / dw))
                    fill.clip_draw(sx, 0, source, fill.h, round(dx + shown / 2),
                                   round(rect.cy), shown, rect.h)
                width -= shown
                dx += dw
        if juice and juice['heal'] > 0 and current > juice['heal_from']:
            # 회복: 잔상 대신 늘어난 구간에 민트 빗금 무늬를 잠깐 덧칠한다.
            left = rect.x + round(rect.w * max(0, min(1, juice['heal_from'] / max(1, maximum))))
            right = rect.x + round(rect.w * max(0, min(1, current / max(1, maximum))))
            for x in range(left, right, 6):
                self.a.box(x, rect.y + 3, min(3, right - x), rect.h - 6, MINT)
        if juice and juice['shield'] > 0:
            # 완전 방어: 잔상 없이 방패가 울리며 테두리가 퍼진다(소리 끄기에서도 보이는 정보).
            d = 2 + (0 if self.a.reduced else round(6 * (1 - juice['shield'])))
            self.a.box(rect.x - d, rect.y - d, rect.w + 2 * d, rect.h + 2 * d, MINT, False)
            self.image('icon-shield.png', rect.x + rect.w - 36, rect.y + 26)
        self.image('icon-heart.png', rect.x, rect.y + 26)
        self.text(rect.x + 44, rect.y + 44, f'{current}/{maximum}', rect.w - 44, 20)

    def combat(self):
        a, g, s = self.a, self.g, self.s
        c = s['combat']
        group = next(group for group in s['groups'] if group['id'] == c['group_id'])
        boss = next(guard for guard in s['guards'] if guard['id'] == c['boss_id'])
        pieces = [s['pieces'][i] for i in group['ids']]
        intent = c['intent']
        preview = g.combat_preview()
        count = len(s.get('rolled', ())) + len(s['selected'])
        self.use('board', PLAY['board'])
        self.frame('battle-panel.png', PLAY['board'], 8)
        self.text(40, 848, f"전투 · {c['boss_name']}", 428, 32)
        # 적 의도: v6 신규 의도(광역·방어막·소환·저주)는 v6 아이콘, 없으면 공격 아이콘으로 대신한다.
        # 숨 고르기·경직(v6 rest)은 아이콘 없이 글자만, 수치도 붙이지 않는다(피해 0).
        resting = intent.get('kind') == 'rest'
        if not resting:
            icon, icon_scale = intent_asset(intent.get('kind'))
            if not self.image(icon, 484, 824, scale=icon_scale):
                self.image('intent-attack.png', 484, 824)
        kind = '경직' if intent.get('staggered') else intent_label(intent.get('kind'))
        value = '' if resting else intent.get('value', '')
        line = f"{c['turn'] + 1}차례 · {kind} {value}".rstrip()
        self.text(544, 848, self.fit_label([line, f'{kind} {value}'.rstrip()], 192), 192, 20,
                  role='combat-intent', bold=True)
        stage = BATTLE['stage']
        self.image('battle-stage.png', stage.x, stage.y)
        juice = getattr(a, 'juice', None)
        # 히트스탑: 포즈 시계만 멈춘다. HP 잔상·입력 잠금은 실제 시각(self.now)으로 계속 간다.
        pose = juice.hitstop.pose_now(self.now) if juice else self.now
        idle = 0 if a.reduced else int(pose * 4) % 4
        piece = 'abcd'[g.carrier(group)]
        enemy = 'gatekeeper' if boss['role'] in ('gate', 'shortcut', 'gatekeeper') else c['boss_tier']
        # 돌진·흔들림(2026-12-07): 공격하는 쪽은 상대 쪽으로 튀어 나갔다 돌아오고, 맞는 쪽은 흔들린다.
        px, ex = self.combat_offset('player'), self.combat_offset('enemy')
        # v6 히어로 원형(도깨비 장수·불꽃 무당·비취 범)은 전용 그림, 그 밖의 말은 기존 말 그림.
        carrier = s['pieces'][group['ids'][g.carrier(group)]] if group['ids'] else None
        hero = self.v6_hero(carrier)
        if not (hero and self.image(hero, 232 + px, 668, scale=2)):
            self.image(f'piece-{piece}-big.png', 232 + px, 668, 4, idle)
        self.image(f'enemy-{enemy}-big.png', 424 + ex, 644, 4, idle)
        self.enemy_sticks()
        self.summon_slots()
        key = a.combat_key(c) if hasattr(a, 'combat_key') else None
        mine = sum(p['hp'] for p in pieces)
        theirs = boss['hp']
        self.hp(BATTLE['player_hp'], mine, sum(g.stats(p)['maxHp'] for p in pieces),
                juice.sync(key, 'player', mine, self.now) if juice else None)
        self.hp(BATTLE['enemy_hp'], theirs, g.stats(boss)['maxHp'],
                juice.sync(key, 'enemy', theirs, self.now) if juice else None)
        self.v6_armor(boss)
        # 글자 폭(18px): '보너스 +12' 93, '방어막 40' 80. 잘리지 않게 칸을 넓혔다(2026-12-07 '..' 잘림).
        statuses = [(40, 'sword', f"공격 {preview['group_attack']}", 84),
                    (164, 'buff', f"보너스 +{preview['buff']}", 100)]
        if c['player_block']:
            statuses.append((304, 'shield', f"방어 {c['player_block']}", 72))
        statuses.append((416, 'shield', f"방어막 {c['enemy_block']}", 110))
        for x, icon, label, width in statuses:
            self.image(f'icon-{icon}.png', x, 508)
            self.text(x + 40, 526, label, width, 18)
        mult = g.rules['scoringV4']['aWinX'][c['boss_tier']]
        self.text(572, 526, f"보상 +{g.enemy_reward(boss)} · A ×{mult:g}", 164, 18, GOLD)
        for fx in a.v3_fx:
            if fx['kind'] in ('slash', 'guard', 'buff', 'hit') and fx['pos'] == c['pos']:
                # 베기·맞기는 2배(192px)로 크게 그려 누가 맞았는지 한눈에 보이게 한다.
                big = 6 if fx['kind'] in ('slash', 'hit') else 4
                self.v3_effect(fx, 496 if fx['kind'] == 'slash' else 280, 716, scale=big)
        self.skill_vfx()
        self.combat_popups()
        r = BATTLE['preview']
        self.frame('chip.png', r, 3)
        roll = preview['roll']
        if roll:
            # 규칙 v4 §4: (말 공격력 + 보너스) × (윷 조합 점수)
            combo = (roll['combo'] or {}).get('name')
            points = f"{roll['steps']}" + (f" + {combo} {roll['combo_bonus']}" if combo else '')
            div = g.rules['scoringV4'].get('combatDamageDiv', 1)
            big = f" × {preview['big_x']}" if preview['big'] else ''
            result = f"공격 {preview['attack_damage']} · 방어 {preview['defend_block']}"
            label = ('꽝! 이번 행동 무효 · 적 피해 ×2' if preview['bust'] else
                     f"({preview['group_attack']} + {preview['buff']}) × ({points})" + (f" ÷ {div}" if div != 1 else '')
                     + big + ' = ' + result)
            if a._text_size(label, bold=True)[0] > r.w - 48:
                # 식이 길면 결과만 남긴다(줄임표 대신, 2026-12-07).
                label = f"윷 {roll['points']}점{big} → {result}"
        else:
            need = g.rules['sticksPerToss']
            if s.get('rolled'):
                label = f"남은 슬롯을 채워 레버를 당기세요 ({count}/{need})"
            else:
                label = f"패 1~{need}장을 골라 레버를 당기세요 ({count}/{need})"
        if getattr(a, 'combat_outro', None):
            label = '적 쓰러짐!' if boss['hp'] <= 0 else '내 말이 쓰러졌소'
        elif getattr(a, 'enemy_turn_active', lambda: False)():
            label = '적 차례 · ' + a.enemy_turn['line']
        elif c.get('stage') == 'draw':
            label = '내 차례 · 빛나는 덱을 눌러 패를 채우시오'
        elif c.get('stage') == 'choose':
            label = '내 차례 · ' + label
            if roll and s.get('v6'):
                atk_sk = loot_skills.preview_combat_skills(g, roll, 'attack')
                def_sk = loot_skills.preview_combat_skills(g, roll, 'defend')
                trig = [f"공격:{sk['name']}" for sk in atk_sk] + [f"방어:{sk['name']}" for sk in def_sk]
                if trig:
                    short_res = f"공격 {preview['attack_damage']}·방어 {preview['defend_block']}"
                    trig_txt = '⚡' + '/'.join(trig)
                    label = self.fit_label([label + ' · ' + trig_txt, f"{short_res} · {trig_txt}", trig_txt],
                                           r.w - 48, 20)
        self.text(r.cx, r.cy, label, r.w - 48, 20, INK, 'center', role='combat-preview', bold=True)
        ready = (bool(preview['ready']) and not a.action and not getattr(a, 'combat_outro', None)
                 and not getattr(a, 'enemy_turn_active', lambda: False)())
        skill_hand = (c.get('skill_hand') or []) if s.get('v6') else []
        if s.get('v6') and c.get('stage') == 'choose' and skill_hand:
            # 슬레이 더 스파이어/하스스톤식 전투: 윷 던진 뒤 제시된 스킬 카드 3장 중 선택해 발동한다.
            self.use('combat-cards', Rect(40, 298, 696, 114))
            for i, card in enumerate(skill_hand[:3]):
                pv = skill_deck_v6.card_preview(g, card, roll)
                cr = Rect(40 + i * 236, 298, 224, 114)
                self.frame('panel.png', cr)
                if pv['synergy'] and ready:
                    self.pulse_outline(cr, 3.0, GOLD, 2)
                head_txt = ('⚡' if pv['synergy'] else '') + f"[{pv['kind_tag']}] {pv['title']}"
                self.text(cr.cx, cr.y + cr.h - 24, self.fit_label([head_txt, pv['title']], cr.w - 16, 18),
                          cr.w - 16, 18, GOLD if pv['synergy'] else INK, 'center', bold=True)
                self.text(cr.cx, cr.y + 56, self.fit_label([pv['summary'], f"피해 {pv['damage']}" if pv['damage'] else f"방어 +{pv['block']}"], cr.w - 16, 18),
                          cr.w - 16, 18, MINT if pv['action'] == 'defend' else ORANGE if pv['action'] == 'attack' else GOLD, 'center', bold=True)
                self.text(cr.cx, cr.y + 22, self.fit_label([pv['trigger'], '전술'], cr.w - 16, 18),
                          cr.w - 16, 18, GOLD if pv['synergy'] else MUTED, 'center')
                self.trace['buttons'].append(dict(rect=cr, text=pv['title'], enabled=ready, primary=bool(pv['synergy'] and ready), region=self.region))
                if ready:
                    a.buttons.append((cr.x, cr.y, cr.w, cr.h, lambda ix=i: a.play_combat_card(ix)))
        else:
            self.control(BATTLE['attack'], '공격', lambda: a.combat_action('attack'),
                         ready, primary=ready, skin='btn-attack')
            self.control(BATTLE['defend'], '방어', lambda: a.combat_action('defend'),
                         ready, skin='btn-defend')
            if s.get('v6'):
                bar = Rect(40, 300, 696, 44)
                self.use('combat-skills', bar)
                self.frame('chip.png', bar, 3)
                draw_n = len(c.get('skill_draw') or ())
                disc_n = len(c.get('skill_discard') or ())
                sks = loot_skills.active_unit_skills(g)
                sdefs = loot_skills.skill_defs(g)
                if sks:
                    parts = [f"{'대표' if r_['slot'] == 'signature' else '습득'}:{r_['name']}({v6_trigger_text(g, sdefs[r_['id']])})"
                             for r_ in sks if r_['id'] in sdefs]
                    stext = f"스킬덱 {draw_n}/{draw_n + disc_n} · " + ' · '.join(parts)
                else:
                    parts = []
                    stext = f"스킬덱 뽑기 {draw_n} · 버림 {disc_n} · 윷 던진 뒤 3장 제시"
                self.text(bar.cx, bar.cy, self.fit_label([stext, parts[0] if parts else f'스킬덱 {draw_n}장'], bar.w - 24, 18),
                          bar.w - 24, 18, MINT if parts else MUTED, 'center', bold=True)

    def skill_vfx(self):
        """스킬 이펙트(v6 64px 원본 ×2). 맞는 쪽 그림 위에서 커졌다가 사라진다. 그림이 없으면 기존 베기."""
        juice = getattr(self.a, 'juice', None)
        if not juice or self.a.reduced:
            return
        for v in juice.live_vfx(self.now):
            cx = 496 if v['side'] == 'enemy' else 280
            if not self.image('v6/' + v['name'] + '.png', cx - 64, 668, scale=2):
                self.image('fx-slash.png', cx - 96, 668, 6, min(5, int(v['t'] * 6)), scale=6)

    def v6_hero(self, piece):
        """전투 큰 그림: 말에 대응한 v6 유닛 원형의 sprite(없으면 None → 기존 말 그림)."""
        row = units_v6.unit_for_piece(self.g, piece) if piece and self.s.get('v6') else None
        if row is None:
            return hero_asset(piece)
        return units_v6.archetypes(self.g).get(row['archetype_id'], {}).get('sprite') or hero_asset(row)

    def summon_slots(self):
        """v6 출전 유닛 슬롯: 전투 무대 왼쪽에 출전 2칸(state['v6']['field'])의 유닛 그림을 둔다."""
        v6 = self.s.get('v6')
        if not v6 or not v6.get('field'):
            return
        for i, uid in enumerate(v6['field'][:2]):
            row = units_v6.unit(self.g, uid)
            if row is None:
                continue
            slot = Rect(40, 732 - i * 92, 160, 84)
            if not self.stretch(SUMMON_SLOT_FRAME, slot):
                self.frame('chip.png', slot, 3)
            self.v6_unit_art(row, slot.cx - 24, slot.y + 18)

    def v6_armor(self, boss):
        """철갑 겹(guard['v6']['armor']): 적 HP 막대 아래 방패 칸, 깨진 겹은 어둡게. HP 글줄(y 612) 오른쪽에 겹 수."""
        info = boss.get('v6') or {}
        total = info.get('armor_max', 0)
        if not total:
            return
        bar = BATTLE['enemy_hp']
        for k in range(total):
            x, y = bar.x + k * 30, bar.y - 30
            self.image('icon-shield.png', x, y, scale=2)
            if k >= info.get('armor', 0):
                self.shade(Rect(x, y, 24, 24))
        self.text(bar.x + bar.w, bar.y + 44, f"갑옷 {info.get('armor', 0)}/{total}", 96, 18,
                  GOLD if info.get('armor', 0) else MUTED, 'right', role='armor', bold=True)

    def combat_offset(self, side):
        moves = getattr(self.a, 'combat_moves', None) or []
        juice = getattr(self.a, 'juice', None)
        dx = 0
        for m in moves:
            # 히트스탑 동안은 돌진·흔들림이 멈춘다(정지된 시간을 나이에서 뺀다).
            age = juice.hitstop.pose_age(m['start'], self.now) if juice else self.now - m['start']
            if m['side'] != side or self.a.reduced or not 0 <= age < m['duration']:
                continue
            t = age / m['duration']
            if m['kind'] == 'lunge':
                dx += round(math.sin(math.pi * t) * 64) * (1 if side == 'player' else -1)
            else:
                dx += round(math.sin(t * math.pi * 6) * 8 * (1 - t))
        return dx

    def enemy_sticks(self):
        """적 차례: 적이 던진 자기 윷 4개를 적 그림 위에 보여 준다(앞면 O·뒷면 X)."""
        turn = getattr(self.a, 'enemy_turn', None)
        if not turn or not turn.get('faces') or not turn['show'] <= self.now < turn['until']:
            return
        faces = turn['faces']
        left = 496 - (len(faces) * 40 - 8) // 2
        for k, face in enumerate(faces):
            art = 'card-v5-face-o.png' if face == 'flat' else 'card-v5-face-x.png'
            if not self.image(art, left + k * 40, 752, scale=2):
                self.text(left + k * 40 + 16, 768, 'O' if face == 'flat' else 'X', 32, 20,
                          MINT if face == 'flat' else ORANGE, 'center', bold=True)
        self.text(496, 806, turn['hand'] + (' ×2!' if turn.get('big') else ''), 160, 20,
                  ORANGE if turn.get('big') else INK, 'center', role='enemy-roll', bold=True)

    def combat_popups(self):
        """떠오르는 피해·방어 수치. 맞은 쪽 그림 위에서 크게 떠오르며 사라진다."""
        popups = getattr(self.a, 'combat_popups', None) or []
        popups[:] = [p for p in popups if self.now < p['start'] + p['duration']]
        stack = {}
        for p in popups:
            age = self.now - p['start']
            if age < 0:
                continue
            t = age / p['duration']
            x = 280 if p['side'] == 'player' else 496
            row = stack.get(p['side'], 0)
            stack[p['side']] = row + 1
            y = 760 + (0 if self.a.reduced else round(48 * (1 - (1 - t) ** 2))) - row * 44
            size = p['size'] if t > .12 or self.a.reduced else 40
            self.text(x, y, p['text'], 220, size, p['color'], 'center', role='combat-popup', bold=True)

    def motion_xy(self, ident, enemy, pos):
        fx = self.a.action_fx or {}
        if fx.get('type') == 'step' and fx['id'] == ident and fx.get('enemy') == enemy:
            ax, ay = self.xy(fx['origin'])
            bx, by = self.xy(fx['pos'])
            t = 1 if self.a.reduced else self.a.effect_progress()
            # 한 칸마다 통통 튀며 이동한다(사용자 요청 2026-12-06).
            hop = 0 if enemy or self.a.reduced else math.sin(math.pi * t) * 14
            return round(ax + (bx - ax) * t), round(ay + (by - ay) * t + hop)
        return self.xy(pos)

    def hand(self):
        """예전 하단 트레이·덱 커버·옻칠 카드와 드로우 연출. 조작은 규칙 v4 §5 클릭 전용."""
        a, g, s = self.a, self.g, self.s
        self.use('hand', PLAY['hand'])
        tray = PLAY['hand']
        if not a.draw_ui_img('ui-hand-tray.png', tray.x, tray.y, tray.w, tray.h):
            a.panel_box(tray.x, tray.y, tray.w, tray.h, (16, 31, 30), (74, 108, 98), (38, 64, 58))
        self.record('asset', tray, name='ui-hand-tray.png', role='hand-tray')
        busy = bool(a.action or a.throw_until)
        # 첫 출전(덱 공개 중)에도 덱이 강조되고, 누르면 출전하면서 첫 패를 뽑는다.
        revealing = a.deck_reveal_started is not None
        combat_draw = (g.in_combat_stage('draw') and not getattr(a, 'combat_outro', None)
                       and not getattr(a, 'enemy_turn_active', lambda: False)())
        can_draw = (self.phase == 'DRAW' or combat_draw) and not busy
        a.draw_deck_cover(*DECK_COVER, clickable=can_draw, count=len(s['draw']),
                          on_click=a.combat_draw if combat_draw else a.enter_and_draw if revealing else a.primary)
        self.record('asset', Rect(*DECK_COVER), name='yut-card-back.png', role='deck')
        if can_draw:
            # 뽑을 차례에는 덱에 강조 외곽선이 생긴다. 덱을 누르면 뽑는다.
            x, y, w, h = DECK_COVER
            frame = 0 if a.reduced else int(self.now * 6) % 4
            if not self.image('v4-fx-deck-ready.png', x - 4, y - 4, 4, frame, scale=1):
                pulse = 0 if a.reduced else round(2 + 2 * math.sin(self.now * 6))
                for k in range(2):
                    a.box(x - 3 - pulse - k, y - 3 - pulse - k, w + 6 + 2 * (pulse + k), h + 6 + 2 * (pulse + k), GOLD, False)
            self.trace['buttons'].append(dict(rect=Rect(x, y - 22, w + 6, h + 22), text='덱 뽑기', enabled=True,
                                              primary=True, region=self.region))
        thrown_stage = bool(s.get('rolled')) and (
            s['phase'] in ('SELECT', 'RETHROW') or g.in_combat_stage('select')
            or g.in_combat_stage('rethrow') or g.in_combat_stage('choose'))
        rolled = s.get('rolled', []) if thrown_stage else []
        thrown = {uid: (s['roll_faces'][i], s['locked'][i]) for i, uid in enumerate(rolled)}
        uids = list(rolled) + list(s['hand'])
        if not uids:
            return
        dealing = self.flow['dealing']
        selecting = self.flow['hand_selecting']
        a.hand_cards(self.now, selecting=selecting, dealing=dealing, uids=uids, rolled=thrown,
                     on_click=None if dealing or busy else a.open_card_menu)
        if dealing:
            # 비행 카드는 덱에서 출발해 트레이 안에서 끝난다.
            self.record('asset', tray, name='yut-card-back.png', role='deal-flight')
        for i, uid, x, y, w, h in a.hand_layout(uids):
            lift = 16 if uid in thrown else PICK_LIFT if (uid in a.picked and selecting) else 0  # 슬롯에 넣은 패는 들지 않는다
            if h < 96:
                lift //= 2
            r = Rect(x, y + lift, w, h)
            self.record('asset', r, name='ui-yut-card-v2.png', role='card')
            if uid in thrown:
                face, locked = thrown[uid]
                # 결과는 앞면 O, 뒷면 X, 코인. 잠금은 패와 슬롯 양쪽에 표시한다.
                art = ('coin-v6-face.png' if face == 'coin' else
                       ('bust-v6-face.png' if self.asset('bust-v6-face.png') else 'gm-v7-icon.png') if face == 'bust' else
                       'card-v5-face-o.png' if face == 'flat' else 'card-v5-face-x.png')
                if face == 'coin' and not self.asset(art):
                    art = 'card-v5-face-o.png'
                if self.image(art, x + 6, r.y + 6, scale=2):
                    self.trace['elements'][-1]['role'] = 'card-face'
                else:
                    self.text(x + 12, r.y + 18, 'O' if face == 'flat' else 'X', 24, 20,
                              MINT if face == 'flat' else ORANGE, bold=True, role='card-face')
                self.image('v4-icon-lock.png' if locked else 'v4-icon-unlock.png', x + w - 40, r.y + 4)
            if g.is_sealed(uid) and not dealing:
                # 게임마스터가 봉인한 패: 어둡게 덮고 자물쇠를 둔다.
                a.draw_lock_overlay(x, r.y, w, h, r.cx, r.cy)
                self.record('asset', r, name='lock-seal.png', role='sealed')
            if not dealing and not busy:
                self.trace['buttons'].append(dict(rect=r, text=f'패 {i + 1}', enabled=True, primary=False,
                                                  region=self.region))
            # 집은 패(a.picked, 여러 장)는 '집음' 틀로만 표시하고, 행동은 조작 패널 버튼이 맡는다.

    def score_values(self):
        a, g, s = self.a, self.g, self.s
        fx = a.action_fx or {}
        if fx.get('value'):
            return fx['value'], fx
        score_fx = next((item for kind in ('mult-up', 'jackpot', 'buff')
                         for item in reversed(a.v3_fx) if item['kind'] == kind), None)
        live = (a.hover_path or {}).get('value')
        # 선택 전 가상의 걸 3칸은 숨긴다. 확정한 이동 패는 pending/rolled에 남는다.
        has_cards = bool(s['selected'] or s.get('rolled') or s.get('pending'))
        if (self.phase in ('DRAW', 'REVEAL') or not has_cards
                or (self.phase == 'COMBAT' and not s.get('pending'))):
            value = dict(round_mult=s.get('round_mult', 1.0), add_score=0, gain=0, hands=[])
            if self.phase == 'COMBAT':
                value['add_score'] = s.get('turn_add', 0)
        else:
            value = live or a.vm.score_preview(g, a.slot_hand_id)
        return value, score_fx

    def flame_hot(self, current):
        """불꽃 규칙(사용자 요청 2026-12-05). 두 상자 각각 (가) 이번 턴 급상승, (나) 목표 돌파 유망이면 탄다.
        (가) A: 이번 턴 시작보다 +surgeA 이상. B: 이번 턴 B가 지난 턴 평균의 surgeBRatio배 이상이고 surgeBMin 이상.
             턴이 끝나면(다음 DRAW) 꺼진다.
        (나) 예상 최종 점수 = 확정·보유 점수 + A × (이번 B + 턴당 평균 B × 남은 던지기)를 정규분포로 근사해
             목표 이상일 확률 P를 구한다. P ≥ promiseP이고, 그 상자 값을 평소 수준(A=시작값, B=턴 평균)으로
             되돌린 확률이 baselineP 미만이면 그 상자가 특출하다고 보고 탄다. 전투·함정 등으로 P가 떨어지면 꺼진다."""
        a, g, s = self.a, self.g, self.s
        cfg = dict(surgeA=.5, surgeBRatio=1.5, surgeBMin=60, promiseP=.7, baselineP=.4,
                   fallbackBPerTurn=40, sigmaRatio=.6)
        cfg.update(g.rules.get('scoringV4', {}).get('flame', {}))
        A, B = current
        context = (s['round'], s.get('demo_cycle', 0))
        track = getattr(a, '_flame_track', None)
        if not track or track['context'] != context:
            track = dict(context=context, turn=s['turn'], start_a=s.get('round_mult', 1.0), hist=[], last_b=0)
            a._flame_track = track
        if s['turn'] != track['turn']:
            if track['last_b'] > 0:
                track['hist'].append(track['last_b'])
            track.update(turn=s['turn'], start_a=s.get('round_mult', 1.0), last_b=0)
        in_turn = self.phase not in ('DRAW', 'REVEAL')
        if in_turn and B > 0:
            track['last_b'] = B
        hist = track['hist']
        mean_b = sum(hist) / len(hist) if hist else cfg['fallbackBPerTurn']
        hot = {'cell': False, 'yut': False}
        if in_turn:
            hot['cell'] = A - track['start_a'] >= cfg['surgeA'] - 1e-9
            hot['yut'] = B >= max(cfg['surgeBMin'], cfg['surgeBRatio'] * mean_b) and bool(hist or B >= cfg['surgeBMin'])
        target = s.get('target', 0)
        if target > 0:
            banked = s.get('score', 0) + sum(grp.get('carry', 0) for grp in g.living())
            left = max(0, s.get('tosses', 0))
            if len(hist) >= 2:
                var = sum((b - mean_b) ** 2 for b in hist) / (len(hist) - 1)
                sigma = max(var ** .5, 1.0)
            else:
                sigma = cfg['sigmaRatio'] * mean_b

            def chance(a_value, b_now):
                mean = banked + a_value * (b_now + mean_b * left)
                sd = a_value * sigma * max(left, 1) ** .5
                return .5 * (1 + math.erf((mean - target) / (sd * 2 ** .5))) if sd > 0 else float(mean >= target)
            p = chance(A, B if in_turn else 0)
            if p >= cfg['promiseP']:
                base_a = g.rules.get('scoringV4', {}).get('aStart', 1.0)
                if A > base_a and chance(base_a, B if in_turn else 0) < cfg['baselineP']:
                    hot['cell'] = True
                if in_turn and B > mean_b and chance(A, mean_b) < cfg['baselineP']:
                    hot['yut'] = True
        return hot

    def boxes(self, value, fx):
        a, s = self.a, self.s
        self.use('boxes', PLAY['boxes'])
        flame = FLAME_V5X if self.asset('scoremorph-v5x-cell-box.png') else FLAME_V5
        frames, fps = flame['frames'], flame['fps']
        ignite_t, burn_t, settle_t = frames[0] / fps[0], frames[1] / fps[1], frames[2] / fps[2]
        lead = ignite_t + settle_t
        state = getattr(a, '_v2_score_motion', None)
        context = (s['round'], s.get('demo_cycle', 0))
        if not state or state.get('context') != context:
            state = dict(context=context, cells={}, fx_key=None, hold_until=0)
            a._v2_score_motion = state
        event = (s['turn'], fx.get('start'), fx.get('kind', fx.get('type'))) if fx else None
        new_event = event is not None and event != state['fx_key']
        if new_event:
            state['fx_key'] = event
            if fx.get('value'):
                cycles = max(1, math.ceil((fx.get('duration', 0) - lead) / burn_t - 1e-9))
                state.update(value=dict(value), hold_until=fx['start'] + lead + cycles * burn_t)
        elif not fx and self.phase == 'RESOLVE' and self.now < state['hold_until']:
            value = state['value']
        # 규칙 v4 §1: 왼쪽 빨강 상자는 A(배율), 오른쪽 파랑 상자는 B(이번 던지기 점수).
        current = (value.get('a_value', value.get('round_mult', value.get('yut_mult', 1.0))),
                   value.get('b_value', value.get('add_score', value.get('cell_value', 0))))
        jackpot = bool(value.get('jackpot') or s.get('turn_jackpot'))
        hot = self.flame_hot(current)
        for kind, x, target, neutral, thresholds, is_mult in (
                ('cell', BOX_X['cell'], current[0], 1, MULT_FLAME_THRESHOLDS, True),
                ('yut', BOX_X['yut'], current[1], 0, ADD_FLAME_THRESHOLDS, False)):
            bump = a.bump_offset(kind)
            # 예전에는 'A > 1'이기만 하면 패를 고를 때마다 빨간 상자가 탔다. 이제 실제 급상승·돌파 유망일 때만 탄다.
            live = hot[kind] and target > neutral
            tier = 3 if jackpot else 1 + sum(abs(target) >= threshold for threshold in thresholds)
            cell = state['cells'].get(kind)
            if cell is None:
                previous = getattr(a, '_v2_score_value', (1.0, 0))[0 if kind == 'cell' else 1]
                cell = dict(target=previous, number=previous, previous=previous, changed=self.now,
                            start=self.now, duration=0, tier=1, live=False)
                state['cells'][kind] = cell
            changed = target != cell['target']
            rose = target > cell['target']
            if changed:
                changed_at = min(self.now, fx['start']) if new_event else self.now
                cell.update(previous=cell['number'], target=target, changed=changed_at)
            event_kind = fx.get('kind') if fx else None
            # 결과 이벤트도 그 상자 값이 실제로 오른 경우에만 점화한다.
            event_for_cell = new_event and rose and (event_kind not in ('mult-up', 'buff')
                                                    or kind == ('cell' if event_kind == 'mult-up' else 'yut'))
            ending = self.phase in ('DRAW', 'REVEAL') or target == neutral
            # 이미 타는 중이면 같은 단계의 값 변화(hover 등)로 다시 점화하지 않는다.
            ignite = (event_for_cell or (rose and live and not ending and not cell['live'])
                      or (live and (not cell['live'] or tier > cell['tier'])))
            if a.reduced:
                cell.update(start=self.now, duration=0, live=False, number=target, previous=target, tier=tier)
            else:
                if ignite:
                    start = fx['start'] if event_for_cell else self.now
                    one = lead + burn_t
                    duration = max(one, state['hold_until'] - start) if event_for_cell else one
                    if tier > cell['tier'] and cell['live']:
                        # 점수가 단계 기준을 넘을 때마다 상자 전체가 다시 타오른다.
                        a.sfx(f'flame-level-up-{min(3, tier)}')
                    elif not cell['live']:
                        a.sfx('flame-ignite')
                    cell.update(start=start, duration=duration, tier=tier)
                elif cell['live'] and not live:
                    # burn 한 바퀴를 마친 뒤 settle로 넘어간다.
                    cycles = max(1, math.ceil((self.now - cell['start'] - ignite_t) / burn_t))
                    cell['duration'] = lead + cycles * burn_t
                cell['live'] = live
                fraction = max(0., min(1., (self.now - cell['changed']) / .4))
                fraction = fraction * fraction * (3 - 2 * fraction)
                cell['number'] = cell['previous'] + (target - cell['previous']) * fraction
            elapsed = self.now - cell['start']
            duration = cell['duration']
            if live and not a.reduced:
                cycles = max(1, math.floor(max(0, elapsed - ignite_t) / burn_t) + 1)
                duration = lead + cycles * burn_t
            phase, index = morph_frame(elapsed, duration, cell['tier'], a.reduced, frames, fps)
            count = 1 if phase == 'box' else frames[1] if phase.startswith('burn') else frames[0] if phase.startswith('ignite') else frames[2]
            prefix = flame['prefix']
            if not self.image(f'{prefix}-{kind}-{phase}.png', x, 548 + bump, count, index):
                self.image(f'{prefix}-{kind}-box.png', x, 548 + bump)
            # 숫자 영역을 고정하고 변형 중에는 값만 보간한다.
            self.digits(score_text(cell['number'], is_mult), kind, Rect(x + 18, flame['digits_y'] + bump, 132, 48))
        a._v2_score_value = current
        self.text(BOX_X['cell'] + 180, 578, '×', 24, 32, INK, 'center', bold=True)
        self.text(BOX_X['yut'] + 180, 578, '×', 24, 32, INK, 'center', bold=True)
        self.bonus_box(value)
        self.coins()
        for effect in a.v3_fx:
            if effect['kind'] == 'mult-up':
                self.v3_effect(effect, 908, 670)

    def bonus_box(self, value):
        """금색 보너스 상자(규칙 v5): 조합 족보와 코인 보너스를 곱한 한 숫자만 보여 준다."""
        a = self.a
        bonus = float(value.get('bonus', 1) or 1)
        bump = a.bump_offset('bonus')
        r = Rect(BOX_X['bonus'], 560 + bump, 96, 120)
        skin = ('bonus-v6-box-jackpot.png' if value.get('coin_jackpot') else
                'bonus-v6-box-hot.png' if bonus > 1 else 'bonus-v6-box.png')
        if self.asset(skin):
            self.frame(skin, r, self.slice_corner(skin, 8))
        else:
            # 리소스가 오기 전 임시 표시.
            self.fill(r, (92, 64, 12) if bonus > 1 else (40, 34, 24))
            a.box(r.x, r.y, r.w, r.h, GOLD, False)
        text = '×' + (f'{bonus:.1f}'.rstrip('0').rstrip('.') if bonus < 10 else f'{bonus:.0f}')
        self.text(r.cx, r.y + 46, text, r.w - 12, 30 if len(text) <= 4 else 24, GOLD if bonus > 1 else MUTED,
                  'center', role='bonus-value', bold=True)
        name = (value.get('combo_hand') or {}).get('name')
        coins = value.get('coins', 0)
        label = '잭팟' if value.get('coin_jackpot') else '꽝' if value.get('bust') else name or (f'코인 {coins}' if coins else '보너스')
        self.text(r.cx, r.y + 92, label, r.w - 8, 18, INK if bonus > 1 else MUTED, 'center', role='bonus-label')
        self.record('asset', r, name=skin, role='bonus-box')

    def slice_corner(self, name, default):
        """v6 리소스 manifest의 9-slice 모서리(원본 px). 없으면 기본값."""
        cache = getattr(self.a, '_v6_slices', None)
        if cache is None:
            import json
            cache = {}
            for manifest in ('manifest-card-v6.json', 'manifest-coin-v6.json'):
                try:
                    data = json.loads((ASSETS / manifest).read_text(encoding='utf-8-sig'))
                except (OSError, ValueError):
                    continue
                rows = data.get('files') or data.get('assets') or []
                for row in rows if isinstance(rows, list) else []:
                    if isinstance(row, dict) and row.get('file') and row.get('slice_corner'):
                        cache[row['file'].split('/')[-1]] = int(row['slice_corner'])
            self.a._v6_slices = cache
        return cache.get(name, default)

    def coins(self):
        """점수 연산·릴 정지 때 분출한 코인. 포물선으로 날아가며 회전한다."""
        a = self.a
        if not a.coin_particles:
            return
        now = self.now
        small, big = self.asset('coin-v6-spin.png'), self.asset('coin-v6-spin-big.png')
        for c in a.coin_particles:
            t = now - c['start']
            if t < 0:
                continue
            x = c['x'] + c['vx'] * t
            y = c['y'] + c['vy'] * t - 900 * t * t / 2
            img = big if (c['big'] and big) else small
            if img is not None:
                frames = max(1, img.w // max(1, img.h))
                fw = img.w // frames
                frame = int(t * c['spin']) % frames
                scale = 3 if c['big'] else 2
                img.clip_draw(frame * fw, 0, fw, img.h, round(x), round(y), fw * scale, img.h * scale)
            else:
                size = 10 if c['big'] else 7
                a.box(round(x - size / 2), round(y - size / 2), size, size, GOLD)

    def digits(self, text, kind, rect):
        atlas = self.asset('digits-cream.png' if kind == 'yut' else 'digits-ink.png')
        if atlas is None:
            self.text(rect.cx, rect.cy, text, rect.w, 40, INK if kind == 'yut' else DARK, 'center', role=kind + '-value', bold=True)
            return
        order = '0123456789×+-,.만'
        native = sum(12 if c == '만' else 8 for c in text)
        x = round(rect.cx - native * 3 / 2)
        y = round(rect.cy - 18)
        for char in text:
            width = 12 if char == '만' else 8
            sx = 120 if char == '만' else order.index(char) * 8
            atlas.clip_draw(sx, 0, width, 12, x + width * 3 / 2, y + 18, width * 3, 36)
            x += width * 3
        drawn = Rect(round(rect.cx - native * 3 / 2), y, native * 3, 36)
        self.record('digits', drawn)
        self.trace['texts'].append(dict(rect=drawn, text=text, size=36, region=self.region, role=kind + '-value', max_w=rect.w))

    def tray(self, value=None, fx=None):
        """전용 조작 패널(사용자 요청 2026-12-05). 패를 누르면 '집기'만 하고, 아래 [선택][리롤][확정]과
        오른쪽 레버가 행동을 맡는다. 눌러야 할 차례의 버튼과 레버는 반짝인다."""
        a, g, s = self.a, self.g, self.s
        area = PLAY['tray']
        self.use('tray', area)
        self.frame('v5-ctrl-panel.png', area, 12)
        capacity = g.rules['sticksPerToss']
        rolled = list(s.get('rolled', ()))
        faces, locked = s.get('roll_faces', []), s.get('locked', [])
        chosen = rolled + list(s['selected'])
        spinning = bool(a.throw_until) and not a.reduced
        batch = set((s.get('roll_batch') or {}).get('items', []))
        reel_y = 380
        for i in range(capacity):
            x = 792 + i * 94
            uid = chosen[i] if i < len(chosen) else None
            if uid is None:
                if not self.image('v5-ctrl-reel-empty.png', x, reel_y):
                    if not self.image('v4-slot-empty.png', x + 10, reel_y + 12):
                        self.fill(Rect(x, reel_y, 84, 120), DARK)
                continue
            coin = g.sticks[g.item(uid)['type']]
            is_rolled = i < len(rolled)
            if is_rolled and uid in batch and (a.reel_spinning(i) if a.reel_stops else spinning):
                if not self.image('v5-ctrl-reel-spin.png', x, reel_y, 4, int(self.now * 16) % 4):
                    if not self.image('v4-slot-reel-spin.png', x + 10, reel_y + 12, 8, int(self.now * 20) % 8):
                        self.image('stick-front.png', x + 18, reel_y + 36)
            elif is_rolled and faces[i] == 'coin':
                # 코인 칸: 전용 코인 릴(없으면 앞면 릴 위에 금색 표시).
                # 릴 칸(84×120) 안에 32px 코인을 2배로 가운데 둔다.
                self.image('v5-ctrl-reel-empty.png', x, reel_y)
                if not self.image('coin-v6-reel.png', x + 10, reel_y + 28, scale=2):
                    self.image('v5-ctrl-reel-front-o.png', x, reel_y)
                    self.text(x + 42, reel_y + 60, '코인', 72, 20, GOLD, 'center', bold=True)
                if i < len(locked) and locked[i]:
                    self.image('v5-ctrl-reel-locked.png', x, reel_y)
            elif is_rolled and faces[i] == 'bust':
                # 꽝(2026-12-07): 전용 하회탈 릴(bust-v6-reel.png)이 있으면 쓰고 없으면 게임마스터 아이콘을 둔다.
                self.image('v5-ctrl-reel-empty.png', x, reel_y)
                if not self.image('bust-v6-reel.png', x + 10, reel_y + 28, scale=2):
                    self.image('gm-v7-icon.png', x + 10, reel_y + 30, scale=4)
                self.text(x + 42, reel_y + 102, '꽝', 72, 18, ORANGE, 'center', bold=True, role='bust-face')
                if i < len(locked) and locked[i]:
                    self.image('v5-ctrl-reel-locked.png', x, reel_y)
            elif is_rolled:
                face = faces[i]
                v5 = 'v5-ctrl-reel-front-o.png' if face == 'flat' else 'v5-ctrl-reel-back-x.png'
                v4 = 'v4-slot-front-o.png' if face == 'flat' else 'v4-slot-back-x.png'
                if not self.image(v5, x, reel_y) and not self.image(v4, x + 10, reel_y + 12):
                    self.image('stick-back.png' if face == 'back' else 'stick-front.png', x + 18, reel_y + 36)
                    self.text(x + 42, reel_y + 96, 'O' if face == 'flat' else 'X', 40, 20,
                              MINT if face == 'flat' else ORANGE, 'center', bold=True)
                if i < len(locked) and locked[i]:
                    if not self.image('v5-ctrl-reel-locked.png', x, reel_y):
                        if not self.image('v4-slot-locked.png', x + 10, reel_y + 12):
                            self.image('icon-lock.png', x + 18, reel_y + 72)
            else:
                if not self.image('v5-ctrl-reel-filled.png', x, reel_y):
                    if not self.image('v4-slot-filled.png', x + 10, reel_y + 12):
                        self.image('stick-marked.png' if coin.get('marked') else 'stick-front.png', x + 18, reel_y + 36)
            # 숫자는 릴 아래쪽 띠(원본 28×10 → 84×30)에 쓴다.
            rank = str(coin['rank'] or 'J') + ('★' if coin.get('marked') else '')
            self.text(x + 42, reel_y + 15, rank, 72, 18, GOLD, 'center', bold=True)
        self.lever()
        self.panel_buttons()
        # 위쪽 상태 띠(506~528): 발동 족보 > 단계 안내 > 족보 확률.
        if value is None:
            value, fx = self.score_values()
        hands = value.get('hands', [])[:4]
        cost = g.rethrow_cost()
        low_pts = s.get('rethrows_left', 0) > 0 and g.rethrow_pool() < cost
        if hands:
            label = ' · '.join(entry['name'] for entry in hands)
        elif self.phase == 'COMBAT':
            if g.in_combat_stage('rethrow'):
                label = (f"점수 부족({cost}점 필요) · [확정]을 누르세요" if low_pts
                         else f"다시 던지기 {s.get('rethrows_left', 0)}회(-{cost}점) · [확정]")
            elif g.in_combat_stage('select') and rolled:
                label = f"고정 {len(rolled)}칸 · 슬롯 {len(chosen)}/{capacity} · 레버로 던짐"
            else:
                label = '발동한 족보 없음'
        elif s['phase'] == 'SELECT' and a.picked:
            label = f"집은 패 {len(a.picked)}장 → [선택] 또는 [리롤]"
        elif s['phase'] == 'SELECT' and len(chosen) < capacity:
            info = a.vm.hand_probabilities(g)
            # 칸 폭 360에 맞게 정수 %로 줄인다(소수점 표기는 380px 넘어 잘렸다, 2026-12-07).
            label = ' · '.join(h['name'] + f" {round(a.visible_hand_probability(info, h['id']) * 100)}%"
                               for h in g.data['hands'] if not h.get('markedOnly'))
        elif s['phase'] == 'SELECT':
            label = (f"고정 {len(rolled)}칸 · 레버로 마저 던지기" if rolled
                     else '레버: 한번에(안전) · [하나씩]: 코인·꽝 도박')
        elif rolled and 'bust' in faces:
            label = '꽝! 확정하면 도 · 점수 부족' if low_pts else '꽝! 확정하면 도 · 꽝 윷을 풀어 다시 던지기'
        elif rolled and s['phase'] == 'RETHROW' and 'coin' in faces:
            coins = faces.count('coin')
            label = (f"코인 {coins}개 · 점수 부족 · [확정]" if low_pts
                     else f"코인 {coins}개 · 1개만 풀면 코인 더 · -{cost}점")
        elif rolled:
            label = (f"점수 부족({cost}점 필요) · [확정]을 누르세요" if low_pts
                     else f"다시 던지기 {s.get('rethrows_left', 0)}회(-{cost}점) · 꽝 위험 · [확정]")
        else:
            label = ''
        if label:
            self.text(976, 517, label, 360, 18, GOLD if hands else INK, 'center', bold=bool(hands))
        for effect in a.v3_fx:
            if effect['kind'] == 'jackpot':
                if s.get('roll_faces', []).count('coin') == 4 or (s.get('pending') or {}).get('coins') == 4:
                    self.image('coin-v6-jackpot-banner.png', 976 - 192, 430, scale=3)
                else:
                    self.v3_effect(effect, 976, 440)

    def lever(self):
        a = self.a
        ready = a.lever_ready()
        lever = Rect(1172, 296, 72, 228)
        pulled = 0 if a.reduced else self.now - a.lever_pulled
        hot = ready and lever.x <= a.mouse[0] <= lever.x + lever.w and lever.y <= a.mouse[1] <= lever.y + lever.h
        flash = 0 if a.reduced else int(self.now * 6) % 4
        if 0 <= pulled < .5:
            drawn = (self.image('v5-ctrl-lever-pull.png', lever.x, lever.y, 8, min(7, int(pulled * 16)))
                     or self.image('v4-slot-lever-pull.png', lever.x, lever.y + 42, 8, min(7, int(pulled * 16))))
        elif 0 <= pulled < .67:
            step = min(1, int((pulled - .5) * 12))
            drawn = (self.image('v5-ctrl-lever-return.png', lever.x, lever.y, 2, step)
                     or self.image('v4-slot-lever-return.png', lever.x, lever.y + 42, 2, step))
        elif ready:
            # 당길 차례에는 레버가 반짝인다(마우스를 올리면 잡은 모양).
            drawn = (self.image('v5-ctrl-lever-grab.png', lever.x, lever.y) if hot else
                     self.image('v5-ctrl-lever-ready.png', lever.x, lever.y, 4, flash))
            drawn = drawn or (self.image('v4-slot-lever-grab.png', lever.x, lever.y + 42) if hot else
                              self.image('v4-slot-lever-ready.png', lever.x, lever.y + 42, 4, flash))
        else:
            drawn = (self.image('v5-ctrl-lever-idle.png', lever.x, lever.y)
                     or self.image('v4-slot-lever-idle.png', lever.x, lever.y + 42))
        if not drawn:
            self.frame('btn-primary.png' if ready else 'btn-disabled.png', lever, 4)
            self.text(lever.cx, lever.cy, '레버', lever.w - 8, 20, DARK if ready else INK, 'center', bold=True)
        self.trace['buttons'].append(dict(rect=lever, text='레버', enabled=ready, primary=ready, region=self.region))
        if ready:
            a.buttons.append((lever.x, lever.y, lever.w, lever.h, a.pull_lever))

    def panel_buttons(self):
        """[선택][리롤][확정]. 집은 패(여러 장 가능)가 있을 때 선택·리롤이, 다시 던지기 단계에서 확정이 반짝인다.
        선택 칸은 묶음 상태에 따라 선택 n·해제 n·잠금 n·풀기 n·봉인으로 바뀐다. 리롤은 집은 패 전부를 1회로 바꾼다."""
        a, g, s = self.a, self.g, self.s
        busy = bool(a.action or a.throw_until)
        options = {} if busy else a.picked_options()
        first_kind = next((k for k in ('select', 'unselect', 'lock', 'unlock') if k in options), 'select')
        first_label, first_ok, _ = options.get(first_kind, ('선택', False, []))
        reroll_label, reroll_ok, _ = options.get('reroll', (f"리롤 {s.get('swaps', 0)}", False, []))
        rethrow = s['phase'] == 'RETHROW' or g.in_combat_stage('rethrow')
        # 세 번째 칸: 다시 던지기 단계엔 [확정], 빈 슬롯에서 4칸을 한번에 채운 선택 단계엔 [하나씩].
        one_ok = ((s['phase'] == 'SELECT' or g.in_combat_stage('select')) and a.lever_ready()
                  and not s.get('rolled') and len(s['selected']) == g.rules['sticksPerToss'])
        third = (('confirm', '확정', rethrow and not busy, a.confirm_toss, rethrow, rethrow) if rethrow or not one_ok
                 else ('one', '하나씩', True, a.toss_one_by_one, True, False))
        self.use('controls', PLAY['controls'])
        for i, (kind, label, ok, callback, glow, primary) in enumerate((
                ('select', first_label, first_ok, lambda: a.picked_action(first_kind), True, False),
                ('reroll', reroll_label, reroll_ok, lambda: a.picked_action('reroll'), True, False),
                third)):
            self.ctrl_button(kind, Rect(792 + i * 127, 300, 114, 51), label, ok, callback, glow, primary)
        self.use('tray', PLAY['tray'])

    def ctrl_button(self, kind, rect, label, enabled, callback, glow, primary):
        a = self.a
        hot = enabled and rect.x <= a.mouse[0] <= rect.x + rect.w and rect.y <= a.mouse[1] <= rect.y + rect.h
        pressed = getattr(a, '_ctrl_pressed', None)
        down = bool(pressed) and pressed[0] == kind and 0 <= self.now - pressed[1] < .15
        state = 'disabled' if not enabled else 'pressed' if down else 'hot' if hot else 'normal'
        if kind == 'one':
            # 하나씩 던지기 전용 금빛 버튼(coin-v6). 없으면 기본 버튼 틀.
            name = 'btn-v6-throw-one-hover.png' if hot or down else 'btn-v6-throw-one.png'
            skinned = bool(self.asset(name)) and (self.frame(name, rect, self.slice_corner(name, 4)) or True)
        else:
            skinned = self.image(f'v5-ctrl-btn-{kind}-{state}.png', rect.x, rect.y)
        if not skinned:
            name = 'btn-disabled.png' if not enabled else 'btn-primary.png' if primary else 'btn-hot.png' if hot else 'btn.png'
            self.frame(name, rect, 4)
        if glow and enabled:
            frame = 0 if a.reduced else int(self.now * 6) % 4
            if not self.image('v5-ctrl-btn-glow.png', rect.x - 3, rect.y - 3, 4, frame):
                pulse = 0 if a.reduced else round(1 + math.sin(self.now * 6))
                a.box(rect.x - 2 - pulse, rect.y - 2 - pulse, rect.w + 4 + 2 * pulse, rect.h + 4 + 2 * pulse, GOLD, False)
        color = MUTED if not enabled else DARK if primary and not skinned else INK
        self.text(rect.cx + 9, rect.cy, label, rect.w - 36, 20, color, 'center', bold=True)
        self.trace['buttons'].append(dict(rect=rect, text=label, enabled=enabled, primary=primary and enabled,
                                          region=self.region))
        if enabled:
            def press(kind=kind, callback=callback):
                a._ctrl_pressed = (kind, self.now)
                callback()
            a.buttons.append((rect.x, rect.y, rect.w, rect.h, press))

    def play_actions(self):
        """행동 줄(족보·추천·소지품 같은 보기 전용). 뽑기는 덱, 넣기·리롤·확정은 조작 패널, 던지기는 레버,
        이동은 도착 칸 클릭이 맡는다."""
        a, g, s = self.a, self.g, self.s
        self.use('action', PLAY['action'])
        busy = bool(a.action or a.throw_until)
        # 넣기·리롤·던지기·확정은 조작 패널([선택][리롤][확정]·레버)에만 둔다(2026-12-07, 중복 제거).
        row = []
        if a.deck_reveal_started is not None:
            # 출전 버튼은 없앴다. 덱 클릭이 출전과 첫 뽑기를 맡는다.
            row.append(('출전 덱 보기', lambda: setattr(a, 'deck_summary_open', True), True, False))
        row.append(('족보', lambda: a.open_hands_help(''), True, False))
        row.append(('추천 ' + ('켜짐' if a.show_recommendations else '꺼짐'), a.toggle_recommendations, True, False))
        v6 = s.get('v6') or {}
        count = (len(s.get('inventory', [])) + len(v6.get('items', []))
                 + len(v6.get('bag', [])) + len(s.get('relics', [])))
        # 보유품이 0개이거나 v6 드롭/소모품만 있어도 항상 열어 확인할 수 있게 한다.
        row.append((f'소지품 {count}', a.toggle_inventory, True, False))
        area, width, gap = PLAY['action'], 194, 12
        left = round(area.cx - (len(row) * width + (len(row) - 1) * gap) / 2)
        for i, (label, callback, enabled, primary) in enumerate(row):
            ok = enabled and not busy
            self.control(Rect(left + i * (width + gap), area.y, width, area.h), label, callback, ok,
                         primary=primary and ok)

    def inventory(self):
        """통합 소지품 창: 소모품(사용), v6 기술 가방(즉시 장착), 소환패·유물."""
        a, g, s = self.a, self.g, self.s
        if not a.inventory_open:
            return
        items = s.get('inventory', [])
        v6 = s.get('v6') or {}
        bag = v6.get('bag', [])
        v6_items = v6.get('items', [])
        relics = s.get('relics', [])
        catalog = g.items
        slots = g.rules['scoringV4']['inventorySlots']
        panel = Rect(784, 292, 472, 316) if s.get('v6') else Rect(784, 292, 472, 180)
        self.use('inventory', panel)
        self.frame('v4-inventory-panel.png', panel, 14)
        top = panel.y + panel.h
        total = len(items) + len(bag) + len(v6_items) + len(relics)
        self.text(panel.x + 28, top - 30, f'소지품 {total}', 280, 20, GOLD, bold=True)
        self.control(Rect(panel.x + panel.w - 108, top - 52, 88, 44), '닫기', a.toggle_inventory,
                     overlay=True)
        art = {'potion': 'v4-item-potion', 'bigPotion': 'v4-item-potion-large', 'luck': 'v4-item-luck',
               'power': 'v4-item-attack-charm', 'guard': 'v4-item-defense-charm'}
        busy = bool(a.action or a.throw_until)
        y_items = top - 128 if s.get('v6') else panel.y + 52
        for i in range(slots):
            r = Rect(panel.x + 22 + i * 72, y_items, 68, 68)
            self.frame('v4-inventory-slot.png', r, 4)
            if i >= len(items):
                continue
            item = catalog.get(items[i], {'name': items[i]})
            if not self.image(art.get(items[i], 'v4-item-potion') + '.png', r.x + 10, r.y + 10):
                self.text(r.cx, r.cy, item['name'][:2], r.w - 8, 18, INK, 'center')
            self.text_block(r.cx, y_items - 24, item['name'], 70, 18, INK, max_lines=2)
            self.trace['buttons'].append(dict(rect=r, text=item['name'], enabled=not busy, primary=False,
                                              region=self.region))
            if not busy:
                a.overlay_buttons.append((r.x, r.y, r.w, r.h, lambda ix=i: a.use_inventory_item(ix)))
        if s.get('v6'):
            self.text(panel.x + 24, panel.y + 120, '기술 가방 (눌러서 장착)', panel.w - 48, 18, MINT, bold=True)
            for k in range(2):
                br = Rect(panel.x + 22 + k * 218, panel.y + 62, 208, 44)
                if k < len(bag):
                    gear = bag[k]
                    lbl = self.fit_label([f"장착 · {gear['name']}", gear['name']], br.w - 16, 18)
                    self.control(br, lbl, lambda ix=k: a.v6_equip_bag_in_play(ix), not busy, overlay=True)
                else:
                    self.frame('v4-inventory-slot.png', br, 4)
                    self.text(br.cx, br.cy, '빈 칸', br.w - 16, 18, MUTED, 'center')
            names = []
            item_defs = units_v6.item_defs(g)
            for iid in v6_items:
                names.append(item_defs.get(iid, {}).get('name', iid))
            for rid in relics:
                names.append(g.relics.get(rid, {}).get('name', rid))
            extra = '보유: ' + (' · '.join(names) if names else '없음')
            self.text(panel.x + 24, panel.y + 32, self.fit_label([extra, f'패·유물 {len(names)}개'], panel.w - 48, 18),
                      panel.w - 48, 18, GOLD if names else MUTED)
        # 창 안의 빈 곳을 눌러도 아래 버튼(레버 등)이 눌리지 않게 창 전체를 마지막 덮개로 등록한다.
        a.overlay_buttons.append((panel.x, panel.y, panel.w, panel.h, lambda: None))
        if a.item_fx and not a.reduced:
            kind, start = a.item_fx
            age = self.now - start
            if age < .43:
                self.image(f'v4-fx-use-{kind}.png', panel.cx - 48, panel.y + 60, 6, min(5, int(age * 14)))

    def notice(self):
        a, g, s = self.a, self.g, self.s
        self.use('notice', NOTICE)
        fx = a.action_fx or {}
        text = ''
        if fx.get('value'):
            value = fx['value']
            add = value.get('add_score', value.get('cell_value', 0))
            mult = value.get('round_mult', value.get('yut_mult', 1.0))
            text = f"A {mult:g} × B {add:,} = {value['gain']:+,}점"
            if fx.get('combat_result'):
                text = f"{fx['title']} · {text}"
            elif value.get('jackpot'):
                text = ('대잭팟 · ' if value['jackpot'] == 'grand' else '잭팟 · ') + text
        elif fx.get('type') == 'heal':
            text = fx['title']
        elif a.notice_until > self.now:
            text = a.notice_text
        elif fx.get('type') == 'master':
            text = '게임마스터 · ' + (fx.get('line') or fx.get('detail') or '')
        elif fx:
            text = fx.get('title') or fx.get('message') or '말이 이동하고 있습니다'
        elif self.phase == 'COMBAT':
            stage = s['combat'].get('stage', 'select')
            cost = g.rethrow_cost()
            low_pts = s.get('rethrows_left', 0) > 0 and g.rethrow_pool() < cost
            text = (('남은 슬롯을 채워 레버를 당기세요' if s.get('rolled') else '패 1~4장을 골라 레버를 당기세요') if stage == 'select'
                    else (f"점수 부족({cost}점 필요) · [확정]으로 마침" if low_pts
                          else f"푼 패만 다시 던짐(-{cost}점) · [확정]으로 마침") if stage == 'rethrow'
                    else '전투가 끝났소' if stage == 'over'
                    else '덱을 눌러 패를 뽑으세요' if stage == 'draw'
                    else '공격 또는 방어를 고르세요')
        elif s.get('master_next'):
            line = s['master_next'].get('announce_line') if isinstance(s['master_next'], dict) else None
            text = '게임마스터 · ' + (line or '다음 턴에 무언가 일어납니다')
        elif self.gm_effects() and s['phase'] in ('DRAW', 'SELECT'):
            text = '게임마스터 · ' + ' · '.join(self.gm_effects())
        elif s['phase'] == 'DRAW':
            text = f"목표 {s.get('target', 0):,}점 · 빛나는 덱을 눌러 패를 뽑으세요"
        elif s['turn'] == 0 and s['phase'] == 'SELECT' and any(b['kind'] == 'scout' and b['hp'] > 0 for b in s['guards']):
            scout = next(b for b in s['guards'] if b['kind'] == 'scout' and b['hp'] > 0)
            # 지금 할 일을 앞에 두고 정찰병 위치는 뒤에 붙인다(첫 턴 안내가 가려지지 않게).
            text = self.select_guide() + ' · 정찰병 ' + a.label_pos(scout['pos'])
        elif s['phase'] == 'SELECT':
            text = self.select_guide()
        elif s['phase'] == 'MOVE':
            text = '도착 칸 한 번: 길 보기 · 두 번: 이동'
        else:
            cost = g.rethrow_cost()
            low_pts = s.get('rethrows_left', 0) > 0 and g.rethrow_pool() < cost
            text = (f"점수 부족({cost}점 필요) · [확정]으로 마침" if low_pts
                    else f"잠금 풀고 다시 던짐(-{cost}점) · [확정]으로 마침")
        # 띠 폭을 문장 길이에 맞춰 짧은 안내에 빈 띠가 남지 않게 한다.
        icon = bool(text.startswith('게임마스터'))
        pad = 24 + (48 if icon else 0)
        fitted = a._fit_text(text, NOTICE.w - pad - 24, small=True, bold=True)
        width = min(NOTICE.w, max(160, a._text_size(fitted, small=True, bold=True)[0] + pad + 24))
        rect = Rect(round(NOTICE.cx - width / 2), NOTICE.y, width, NOTICE.h)
        self.use('notice', rect)
        self.frame('banner-alert.png' if fx.get('type') == 'battleEnd' else 'banner-info.png', rect, 4)
        if icon:
            # 16px 아이콘을 2배로 그려 38px 알림 띠 안에 둔다(겹침 4).
            if not any(self.image(f'gm-v{v}-icon.png', rect.x + 12, rect.y + 3, scale=2) for v in (7, 6, 5)):
                self.image('gm-icon.png', rect.x + 12, rect.y + 3, scale=2)
        self.text(rect.x + pad + (rect.w - pad - 24) / 2, rect.cy, fitted, rect.w - pad - 24, 18, INK, 'center', bold=True)

    def select_guide(self):
        """선택 단계 알림 띠: 지금 할 일 하나만 알려 준다(고르기 → 넣기/리롤 → 던지기 방식)."""
        a, g, s = self.a, self.g, self.s
        need = g.rules['sticksPerToss']
        total = len(s.get('rolled', ())) + len(s['selected'])
        if a.picked_options():
            return '[선택]으로 슬롯에 넣기 · [리롤]로 바꾸기'
        if a.lever_ready() and not s.get('rolled') and len(s['selected']) == need:
            return '레버는 한꺼번에 · [하나씩]은 코인이 나올 수 있음'
        if a.lever_ready():
            return f'레버로 {len(s["selected"])}칸 먼저 던지기 · 슬롯 {total}/{need}'
        if s.get('rolled'):
            return f"고정 {len(s['rolled'])}칸 · 남은 패를 골라 채우세요"
        return f"패를 눌러 고르세요 · 슬롯 {total}/{need}"

    def play(self):
        a, g, s = self.a, self.g, self.s
        if self.phase == 'COMBAT':
            self.combat()
        else:
            self.board()
            for effect in a.v3_fx:
                if effect['kind'] in ('slash', 'guard', 'heal'):
                    x, y = self.xy(effect['pos'] or '0')
                    self.v3_effect(effect, x, y, PLAY['board'])
        self.hand()
        self.use('hud', HUD_COLUMN)
        self.frame('hud-column.png', HUD_COLUMN)
        self.use('head', PLAY['head'])
        label = g.row['id'] + ' · ' + g.row.get('mapName', '윷판')
        if s.get('demo_cycle'):
            label = f"무한 {s['demo_cycle']} · " + label
        # 72px 머리 한 줄: 왼쪽 라운드명, 오른쪽 남은 던지기·재화. 리롤·다시 던지기 수는 조작 패널이 보여 준다.
        self.text(796, PLAY['head'].cy, label, 280, self.fit_size(label, 280))  # 무한 모드 머리말은 작은 글자로
        self.text(1132, PLAY['head'].cy, f"투척 {s.get('tosses', 0)}", 100, 20, INK, 'center', role='tosses', bold=True)
        self.text(1222, PLAY['head'].cy, f"{s['coins']}냥", 72, 20, GOLD, 'center', bold=True)
        self.use('score', PLAY['score'])
        self.text(1020, 772, score_text(s.get('score', 0)) + ' / ' + score_text(s.get('target', 0)), 452, 40, INK, 'center', role='score-target', bold=True)
        value, fx = self.score_values()
        self.boxes(value, fx)
        self.tray(value, fx)
        self.play_actions()
        self.focus_dim()
        self.v6_guide_bar()
        self.v6_trait_badge()
        self.v6_tile_inspector()
        self.notice()
        self.inventory()
        if self.phase != 'COMBAT':
            self.v6_loot_popup(Rect(784, 292, 472, 392))
        self.tutorial()
        self.gm_overlay()

    def tutorial_step(self):
        """지금 보여 줄 튜토리얼 단계 이름. 한 번 지나간 단계는 다시 보이지 않는다."""
        a, g, s = self.a, self.g, self.s
        t = getattr(a, 'tutorial', None)
        if not t or self.phase not in PLAY_PHASES:
            return None
        if t['round'] is None:
            t['round'] = s['round']
        if s['round'] != t['round'] or s.get('demo_cycle'):
            a.finish_tutorial()
            return None
        if (a.action or a.throw_until or a.play_pane or getattr(a, 'inventory_open', False)
                or getattr(a, 'enemy_turn_active', lambda: False)() or getattr(a, 'combat_outro', None)
                or a.deck_reveal_started is not None or (a.action_fx or {}).get('type') == 'master'):
            return None
        phase = s['phase']
        if phase == 'DRAW':
            key = 'draw' if s['turn'] == 0 else 'score'
        elif phase == 'SELECT':
            key = 'throw' if a.lever_ready() else 'select' if getattr(a, 'picked', None) else 'pick'
        elif phase == 'COMBAT' and s.get('combat'):
            stage = s['combat'].get('stage', 'select')
            if stage == 'select':
                key = ('combat-throw' if a.lever_ready() else 'combat-select' if getattr(a, 'picked', None)
                       else 'combat-pick')
            else:
                key = {'rethrow': 'rethrow', 'choose': 'combat-choose', 'draw': 'combat-draw'}.get(stage)
        else:
            key = {'RETHROW': 'rethrow', 'MOVE': 'move'}.get(phase)
        if key == 'rethrow' and g.rethrow_pool() < g.rethrow_cost():
            key = None
        if key != t['last']:
            if t['last']:
                t['seen'].add(t['last'])
            t['last'] = key
        return None if key is None or key in t['seen'] else key

    def tutorial_holes(self, names):
        a, s = self.a, self.s
        holes = []
        for name in names:
            if name == 'deck':
                x, y, w, h = DECK_COVER
                holes.append(Rect(x - 10, y - 30, w + 20, h + 40))
            elif name == 'cards':
                thrown = bool(s.get('rolled')) and (
                    s['phase'] in ('SELECT', 'RETHROW') or self.g.in_combat_stage('select')
                    or self.g.in_combat_stage('rethrow') or self.g.in_combat_stage('choose'))
                uids = (list(s.get('rolled', [])) if thrown else []) + list(s['hand'])
                rects = [(x, y, w, h) for _, _, x, y, w, h in (a.hand_layout(uids) or [])]
                if rects:
                    # 추천·족보 꼬리표(카드 윗변 위 22px, 카드보다 4px 넓음)와 빛 테두리(10px)까지 담는다(2026-12-07).
                    # 위쪽 이웃(조작 패널 y 294, 대사 창 y 300)과는 겹치지 않는다.
                    left, bottom = min(r[0] for r in rects), min(r[1] for r in rects)
                    right = max(r[0] + r[2] for r in rects)
                    top = max(r[1] + r[3] for r in rects) + PICK_LIFT + 22 + 6
                    holes.append(Rect(left - 12, bottom - 10, right - left + 24, top - bottom + 10))
            elif name == 'select':
                holes.append(Rect(786, 294, 126, 63))
            elif name == 'right':
                holes.append(Rect(1040, 290, 212, 240))
            elif name == 'lever':
                holes.append(Rect(1164, 288, 88, 244))
            elif name == 'board':
                holes.append(PLAY['board'])
            elif name == 'score':
                holes.append(Rect(776, 548, 488, 252))
            elif name == 'battle':
                holes.append(Rect(32, 346, 712, 134))  # 미리보기 줄과 [공격][방어]
        return holes

    def spotlight(self, holes, alpha=150):
        """구멍 밖을 반투명 검정으로 덮는다. x 경계로 세로 띠를 나누고, 띠마다 구멍이 없는 높이만 칠한다."""
        self.trace['spotlight'] = list(holes)
        xs = sorted({0, SCREEN.w} | {h.x for h in holes} | {h.x + h.w for h in holes})
        for x0, x1 in zip(xs, xs[1:]):
            if x1 <= x0:
                continue
            cover = sorted((h.y, h.y + h.h) for h in holes if h.x <= x0 and x1 <= h.x + h.w)
            y = 0
            for y0, y1 in cover + [(SCREEN.h, SCREEN.h)]:
                if y0 > y:
                    self.a.shade(x0, y, x1 - x0, y0 - y, alpha)
                    self.record('shade', Rect(x0, y, x1 - x0, y0 - y), region='shade')
                y = max(y, y1)
        for hole in holes:
            # 밝힌 곳에는 빛 테두리 리소스를 두르고, 금테가 천천히 숨 쉰다.
            if self.asset('card-glow-s.png') is not None:
                self.frame('card-glow-s.png', Rect(hole.x - 6, hole.y - 6, hole.w + 12, hole.h + 12), 6)
                self.trace['elements'][-1]['region'] = 'shade'
            self.pulse_outline(hole, 2.0, GOLD, 2)

    def tutorial(self):
        a = self.a
        key = self.tutorial_step()
        if not key:
            return
        names, box, lines = TUTORIAL[key]
        self.spotlight(self.tutorial_holes(names))
        self.use('tutorial', box)
        self.frame('panel.png', box)
        top = box.y + box.h
        if not any(self.image(f'gm-v{v}-icon.png', box.x + 20, top - 70, scale=3) for v in (7, 6, 5)):
            self.image('gm-icon.png', box.x + 20, top - 70, scale=3)
        left = box.x + 84
        width = box.x + box.w - 24 - left
        self.text(left, top - 30, '게임마스터', 120, 18, GOLD, bold=True, role='tutorial-title')
        for k, line in enumerate(lines):
            self.text(left, top - 72 - k * 30, line, width, self.fit_size(line, width, (20, 18)), INK,
                      role='tutorial-line')
        if key == 'score':
            # 마지막 안내를 닫는 버튼은 금색 주 버튼으로 눈에 띄게 한다.
            self.control(Rect(box.x + box.w - 160, top - 54, 136, 44), '알겠소', a.finish_tutorial, primary=True,
                         overlay=True)
        else:
            def skip(step=key):
                a.tutorial['seen'].add(step)
            # 버튼 폭은 굵은 20px 글자가 잘리지 않게 넉넉히 둔다(2026-12-07 '안내..' 잘림).
            self.control(Rect(box.x + box.w - 284, top - 54, 116, 44), '건너뛰기', skip, overlay=True)
            self.control(Rect(box.x + box.w - 160, top - 54, 136, 44), '안내 끄기', a.finish_tutorial, overlay=True)
        # 대사 상자 빈 곳을 눌러도 아래 버튼이 눌리지 않게 덮개로 등록한다.
        a.overlay_buttons.append((box.x, box.y, box.w, box.h, lambda: None))

    def gm_sheet(self, name):
        """하회탈 흰 한복(gm-v7-*) → 1차 하회탈(gm-v6-*) → 각시탈(gm-v5-*) → v4 순으로 있는 시안을 쓴다."""
        for newer in ('gm-v7-', 'gm-v6-', 'gm-v5-'):  # v7 = 하회탈 남자·흰 한복, v6 = 1차 하회탈
            candidate = name.replace('gm-v4-', newer)
            if self.asset(candidate) is not None:
                return candidate
        return name

    def gm_effects(self):
        """지금 걸려 있는 게임마스터 패 간섭."""
        s, turn = self.s, self.s['turn']
        effects = []
        ban, seal, luck = s.get('gm_ban'), s.get('gm_seal'), s.get('gm_luck')
        if ban:
            effects.append(f"{ban.get('name', ban['combo'])} 금지 {max(1, ban['until'] - turn)}턴")
        if seal:
            effects.append(f"패 봉인 {max(1, seal['until'] - turn)}턴")
        if luck:
            effects.append(f"앞면 {round(luck['delta'] * 100):+d}%p")
        return effects

    def gm_overlay(self):
        """규칙 v4 §6: 이벤트·예고를 반투명 오버레이와 게임마스터(하회탈) 대사로 보여 준다."""
        a = self.a
        fx = a.action_fx or {}
        voice = a.gm_voice
        if fx.get('type') != 'master' or not voice:
            a.gm_voice = None
            return
        if voice.get('pos') and self.phase != 'COMBAT':
            try:
                tx, ty = self.xy(voice['pos'])
                self.spotlight([Rect(round(tx - 40), round(ty - 40), 80, 80)])
                pcol = ORANGE if voice.get('polarity') == 'demerit' else MINT
                self.pulse_outline(Rect(round(tx - 42), round(ty - 42), 84, 84), 6.0, pcol, 3)
            except (KeyError, ValueError):
                a.dim_background()
        else:
            a.dim_background()
        panel = Rect(200, 392, 880, 260)
        self.use('gm', panel)
        img = self.asset('gm-v4-event-panel.png')
        try:
            if img is not None:
                img.opacify(192 / 255)
            self.frame('gm-v4-event-panel.png', panel, 12)
        finally:
            if img is not None:
                img.opacify(1)
        # 글자마다 한 음절씩 조잘거린다.
        line = voice['line']
        interval = a.sound.interval
        shown = len(line) if a.reduced else max(0, min(len(line), int((self.now - voice['start']) / interval) + 1))
        if self.now < voice['start']:
            shown = 0
        while voice['spoken'] < shown:
            a.sound.babble(line[voice['spoken']])
            voice['spoken'] += 1
        typing = shown < len(line)
        event = voice.get('event')
        age = max(0., self.now - voice['start'])
        if voice.get('kind') == 'announce' or event not in GM_SHEETS:
            sheet, count = ('gm-v4-talk.png', 4) if typing else ('gm-v4-idle.png', 4)
            sheet = self.gm_sheet(sheet)
            frame = 0 if a.reduced else int(age * 6) % count
        else:
            sheet, count = GM_SHEETS[event]
            sheet = self.gm_sheet(sheet)
            frame = count - 1 if a.reduced else (min(count - 1, int(age * 6)) if count == 6 else int(age * 6) % count)
        if not self.image(sheet, panel.x + 28, panel.y + 34, count, frame, scale=4):
            self.image('gm-icon.png', panel.x + 60, panel.y + 70, scale=8)
        bubble = Rect(panel.x + 252, panel.y + 36, 596, 188)
        self.frame('gm-v4-speech-bubble.png', bubble, 12)
        self.image('gm-v4-speech-tail.png', bubble.x - 30, bubble.cy - 18)
        icon = GM_ICONS.get(event)
        title = '게임마스터 · ' + ('예고' if voice.get('kind') == 'announce' else '이벤트')
        if icon:
            self.image(icon, bubble.x + 20, bubble.y + bubble.h - 92, scale=3)
        self.text(bubble.x + (104 if icon else 28), bubble.y + bubble.h - 36, title, 400, 20, DARK, bold=True)
        lines = a._wrap_lines(line[:shown], bubble.w - 56, bold=True)
        for k, text in enumerate(lines[:3]):
            self.text(bubble.x + 28, bubble.y + bubble.h - 92 - k * 34, text, bubble.w - 56, 20, DARK, bold=True,
                      role='gm-line')


def render(app, now):
    """지원하지 않는 상세 화면은 기존 렌더러로 돌려 보존한다."""
    app._v2_frame_active = False
    app.ui_v2_trace = None
    if app.splash == 'loading' or app.play_pane or app.deck_summary_open:
        return False
    app.tick_motion(now)
    if (app.game.state['phase'] == 'REVEAL' and app.drawing_until > 0
            and now >= app.drawing_until):
        app.fresh_reveal = (set(app.game.state['last_draw']), now)
        app.game.reveal_hand()
        app.drawing_until = 0
    phase = app.game.state['phase']
    fx = app.action_fx or {}
    combat_result = fx.get('combat_result')
    if not app.splash and phase in PLAY_PHASES and phase != 'COMBAT' and not combat_result and not app.map_overview:
        return False
    if fx.get('type') == 'wager':
        return False
    if not app.splash and phase not in PLAY_PHASES + ('ROUND', 'TRAIT', 'SHOP', 'REWARD', 'CHOICE', 'PREP', 'DEMO_END', 'WIN', 'LOSE'):
        return False
    context = (app.splash, app.game.state['round'], app.game.state['phase'])
    if context != app.play_context:
        app.play_context = context
        app.pane()
        app.card_click = None
        app.inspect_coin = None
        app._v2_hand_page = 0
        app.card_menu = None
        if hasattr(app, 'v6_clear_modes'):
            app.v6_clear_modes()  # 단계가 바뀌면 공방 선택 단계·길잡이 목표를 지운다(탭·고른 유닛은 둔다).
            if app.game.state['phase'] != 'SHOP':
                app.v6_ui['tab'] = 'goods'
    app.buttons = []
    app.overlay_buttons = []
    app.loot_buttons = []
    app.card_hitboxes = []
    app.hover_path = None
    app.p.clear_canvas()
    app._v2_frame_active = True
    view = View(app, now)
    view.background(not app.splash and view.phase in PLAY_PHASES)
    if app.splash == 'title':
        view.title()
    elif app.splash == 'deck':
        view.decks()
    elif view.phase in PLAY_PHASES:
        view.play()
    elif app.game.state['phase'] == 'ROUND':
        view.rounds()
    elif app.game.state['phase'] == 'TRAIT':
        view.risks()
    elif app.game.state['phase'] == 'SHOP':
        view.shop()
    else:
        view.results()
    app.present()
    return True
