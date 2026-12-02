"""기존 Game·입력 처리를 사용하는 v2 화면. 개발자·상세 패널은 App에 남긴다."""
import math

from engine import SHARED
from layout import (Rect, SCREEN, PLAY, SIDEBAR, CARDS, CARD_AREA, MENU_ACTION,
                    RESULT, RESULT_ACTION, NOTICE, board_geometry, score_text, morph_frame)
from view_model import snapshot_layers, visible_layers

INK, MUTED, GOLD = (246, 238, 220), (120, 127, 150), (253, 199, 73)
MINT, TEAL, ORANGE, DARK = (171, 226, 185), (2, 70, 74), (232, 92, 52), (14, 16, 26)
ASSETS = SHARED / 'assets' / 'pixel-v2'
PLAY_PHASES = ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE', 'RESOLVE')


class View:
    def __init__(self, app, now):
        self.a, self.g, self.s, self.now = app, app.game, app.game.state, now
        self.trace = dict(screen=app.splash or self.s['phase'], regions={}, texts=[], elements=[], buttons=[])
        app.ui_v2_trace = self.trace
        self.region = 'screen'
        self.trace['regions']['screen'] = SCREEN

    def use(self, name, rect):
        self.region = name
        self.trace['regions'][name] = rect

    def record(self, kind, rect, **fields):
        self.trace['elements'].append(dict(kind=kind, rect=rect, region=self.region, **fields))

    def fill(self, rect, color=TEAL):
        self.a.box(rect.x, rect.y, rect.w, rect.h, color)
        self.record('shape', rect)

    def asset(self, name):
        return self.a.load_ui_asset('pixel-v2/' + name)

    def image(self, name, x, y, frames=1, frame=0):
        img = self.asset(name)
        if img is None:
            return False
        w, h = img.w // frames, img.h
        x, y = round(x), round(y)
        img.clip_draw((frame % frames) * w, 0, w, h,
                      x + w * 3 / 2, y + h * 3 / 2, w * 3, h * 3)
        self.record('asset', Rect(x, y, w * 3, h * 3), name=name)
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

    def text(self, x, y, value, width, size=20, color=INK, align='left', role=None):
        a = self.a
        flags = dict(big=size == 32, hero=size == 40, small=size == 18)
        text = a._fit_text(value, width, **flags)
        tw, th = a._text_size(text, **flags)
        left = round(x - tw / 2 if align == 'center' else x - tw if align == 'right' else x)
        a._draw_text_raw(a._get_font(**flags), left, round(y), text, color)
        entry = dict(rect=Rect(left, round(y - th / 2), tw, th), text=text,
                     size=size, region=self.region, role=role, max_w=width)
        self.trace['texts'].append(entry)
        self.record('text', entry['rect'])

    def control(self, rect, title, callback, enabled=True, primary=False, round_button=False):
        a = self.a
        hot = enabled and rect.x <= a.mouse[0] <= rect.x + rect.w and rect.y <= a.mouse[1] <= rect.y + rect.h
        if round_button:
            state = 'disabled' if not enabled else 'hot' if hot else ''
            if not self.image('btn-throw' + ('-' + state if state else '') + '.png', rect.x, rect.y):
                self.frame('btn-primary.png' if primary else 'btn.png', rect, 4)
        else:
            name = 'btn-disabled.png' if not enabled else 'btn-primary.png' if primary else 'btn-hot.png' if hot else 'btn.png'
            self.frame(name, rect, 4)
        self.text(rect.cx, rect.cy, title, rect.w - 24, 20, DARK if enabled and primary else INK, 'center')
        self.trace['buttons'].append(dict(rect=rect, text=title, enabled=enabled, primary=primary, region=self.region))
        if enabled:
            a.buttons.append((rect.x, rect.y, rect.w, rect.h, callback))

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
        self.text(40, 832, heading, 224, 32)
        self.text(40, 584, f"{g.row['act']}막 · {g.row['id']}", 224, 32)
        self.text(40, 516, f"잔액 {s['coins']}냥", 224, 32, GOLD, role='balance')
        self.text(40, 448, f"출전 {len(s['deck'])}/{s.get('capacity', g.rules['startingDeckMax'])}장", 224)
        self.text(40, 380, f"보유 {len(s['collection'])}장", 224)
        if s.get('demo_cycle'):
            self.image('icon-infinite.png', 40, 294)
            self.text(84, 312, f"무한 {s['demo_cycle']}회차", 180, color=MINT)
        self.text(40, 226, '점수 = 윷 배율 × 칸 결과', 224, 18)
        self.text(40, 174, '숫자 족보는 확률을 높임', 224, 18, MUTED)

    def menu_head(self, text):
        self.use('menu-head', Rect(304, 740, 960, 144))
        self.text(328, 828, text, 912, 32)

    def card(self, index, frame='frame-round.png', kind='normal'):
        rect = CARDS[index]
        self.use('card-' + str(index), rect)
        self.frame(frame, rect)
        self.frame('card-band-' + kind + '.png', Rect(rect.x + 24, 636, 248, 48), 4)
        return rect

    def title(self):
        self.use('title', Rect(80, 160, 1120, 620))
        self.image('logo.png', 680, 448)
        self.image('emblem-boss.png', 848, 228)
        self.text(104, 660, '윷토체스', 510, 40)
        self.text(104, 580, '윷을 고르고, 길을 고르고,', 510, 32)
        self.text(104, 532, '완주 점수를 쌓으세요.', 510, 32)
        self.text(104, 452, '1막 세 라운드 · 이후 무한 모드', 510)
        self.control(Rect(104, 304, 440, 64), '게임 시작 [Enter]', lambda: setattr(self.a, 'splash', 'deck'), primary=True)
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
            self.text(r.cx, 332, deck.get('summary', deck.get('modifier', '')), 248, 18, INK, 'center')
            self.text(r.cx, 272, f"시작 {deck['coins']}냥", 248, 32, GOLD, 'center')
            self.control(Rect(r.x + 24, 120, 248, 56), f'출발 [{i + 1}]', lambda key=deck['id']: a.pick_starter(key), primary=i == 0)
        self.use('menu-action', MENU_ACTION)
        self.control(Rect(304, 24, 300, 48), '타이틀로 [Esc]', a.back_to_title)
        self.control(Rect(616, 24, 300, 48), '덱 구성 보기', lambda: a.toggle_pane('deck-detail'))
        if pages > 1:
            self.control(Rect(928, 24, 336, 48), '다음 덱 목록', lambda: a.cycle_index(pages))

    def rounds(self):
        a, g, s = self.a, self.g, self.s
        cards = g.round_cards()
        ready = [c for c in cards if c['available']]
        self.sidebar('라운드')
        self.menu_head('다음 전장')
        for i, card in enumerate(cards[:3]):
            r = self.card(i, kind=card['type'])
            self.text(r.cx, 660, card['id'] + ' ' + {'normal': '일반', 'elite': '정예', 'boss': '보스'}[card['type']], 248, 32, align='center')
            self.image('emblem-' + card['type'] + '.png', r.x + 76, 452)
            self.text(r.cx, 416, card['map_name'], 248, 20, INK, 'center')
            self.text(r.cx, 356, f"{card['target']:,}점", 248, 40, INK, 'center', role='target')
            self.text(r.cx, 300, f"보상 +{card['reward']}냥", 248, 20, GOLD, 'center', role='reward')
            self.text(r.cx, 246, card['condition'] if card['available'] else '완료' if card['done'] else card['unlock'], 248, 18, MUTED, 'center')
            number = ready.index(card) + 1 if card['available'] else i + 1
            self.control(Rect(r.x + 24, 180, 248, 48), f'출전 [{number}]' if card['available'] else '완료' if card['done'] else '잠김',
                         lambda ix=card['index']: a.choose_round(ix), card['available'], primary=bool(ready and card == ready[0]))
            self.control(Rect(r.x + 24, 120, 248, 48), '조건 변경', lambda ix=card['index']: a.reroll_round_card(ix), card['available'] and s['round_rerolls'] > 0)
        self.use('menu-action', MENU_ACTION)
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
            self.text(r.cx, 384, f"{math.floor(g.row['target'] * risk['targetX'] + .5):,}점", 248, 40, INK, 'center', role='target')
            reward = max(1, math.floor(g.row['baseReward'] * risk['rewardX'] + .5))
            self.text(r.cx, 320, f'보상 +{reward}냥', 248, 20, GOLD, 'center', role='reward')
            self.text(r.cx, 252, f"목표 ×{risk['targetX']:g} · 보상 ×{risk['rewardX']:g}", 248, 18, MUTED, 'center')
            self.control(Rect(r.x + 24, 120, 248, 56), f'선택 [{i + 1}]', lambda k=key: a.choose_risk(k), primary=i == 0)

    def shop(self):
        a, g, s = self.a, self.g, self.s
        self.sidebar('상점')
        self.menu_head('다음 라운드 준비')
        self.control(Rect(940, 744, 300, 48), '초기화권 구매', a.round_refill,
                     not s.get('round_refill_bought', False) and s['coins'] >= g.round_refill_cost())
        icons = {'stick': 'shop-stick.png', 'deckTrait': 'shop-trait.png', 'pieceTrait': 'shop-piece.png', 'charm': 'shop-charm.png'}
        for i, offer in enumerate(s['shop'][:3]):
            product = g.product(offer)
            enabled, reason, where, after, cost = a._shop_offer_status(offer)
            r = self.card(i, 'frame-shop.png')
            self.text(r.cx, 660, product['name'], 248, 32, align='center')
            self.image(icons[offer['kind']], r.x + 124, 500)
            self.text(r.cx, 436, f'{cost}냥', 248, 40, GOLD, 'center', role='price')
            self.text(r.cx, 376, product.get('effect', ''), 248, 18, INK, 'center')
            self.text(r.cx, 320, where, 248, 18, MUTED, 'center')
            self.text(r.cx, 264, after, 248, 18, MINT, 'center', role='application')
            self.text(r.cx, 208, reason if not enabled else f"구매 후 {s['coins'] - cost}냥", 248, 18, GOLD, 'center')
            def buy(ix=i, kind=offer['kind']):
                if kind == 'pieceTrait':
                    a.shop_target = ix
                    a.pane('shop-target')
                else:
                    a.compact_buy(ix)
            self.control(Rect(r.x + 24, 120, 248, 56), f'구매 [{i + 1}]' if enabled else reason, buy, enabled)
        self.use('menu-action', MENU_ACTION)
        self.control(Rect(304, 24, 248, 48), '덱 편집', lambda: a.pane('shop-tree'))
        reroll_cost = g.data['economy']['rerollBase'] + s.get('rerolls', 0) * g.data['economy']['rerollStep']
        self.control(Rect(564, 24, 248, 48), f'재진열 {reroll_cost}냥', a.reroll, s['coins'] >= reroll_cost)
        next_index = g.next_round_index()
        label = '다음 ' + (g.rounds[next_index]['id'] if next_index is not None and next_index < len(g.rounds) else '라운드')
        title, callback, enabled = a.shop_exit_action(label)
        self.control(Rect(824, 24, 440, 48), title, callback, enabled, primary=enabled)

    def results(self):
        a, g, s = self.a, self.g, self.s
        phase = s['phase']
        if phase == 'REWARD':
            title = g.row['id'] + ' 라운드 완료'
            reward = s['reward']
            rows = [('완주 점수', f"{s['score']:,} / {s['target']:,}점"),
                    ('기본 보상', f"+{reward['base']}냥"), ('남은 투척', f"+{reward['remaining']}냥"),
                    ('이자·초과 보너스', f"+{reward['interest'] + reward['bonus']}냥"),
                    ('받을 금액', f"+{reward['total']}냥"), ('잔액', f"{s['coins']} → {s['coins'] + reward['total']}냥")]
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
            actions = [('출전 [Space]', a.primary, g.ready_for_next_round())]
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
        self.use('board', PLAY['board'])
        board = g.board
        nodes = [n for n in board['nodes'] if not n.get('aliasOf')]
        layers = visible_layers(snapshot_layers(g, fast=True), a.layers)
        obstacles = set(g.obstacles)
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
                    # 길 조각을 3배 원본으로 이어 붙이고 칸이 양 끝을 덮는다.
                    count = max(1, math.ceil(length / 42))
                    asset = 'path-h.png' if abs(by - ay) < 1 else 'path-v.png' if abs(bx - ax) < 1 else 'path-diag.png'
                    for index in range(1, count):
                        x, y = ax + (bx - ax) * index / count, ay + (by - ay) * index / count
                        self.image(asset, x - 24, y - 24)
            for node in nodes:
                x, y = self.xy(node['id'])
                if not PLAY['board'].contains(Rect(x - 24, y - 24, 48, 48)):
                    continue
                name = 'board-cell-wall.png' if node['id'] in obstacles else 'board-cell-start.png' if node['id'] == '0' else 'board-cell-center.png' if node['id'] == 'C' else 'board-cell-corner.png' if node['id'] in ('5', '10', '15', 'G', 'END') else 'board-cell.png'
                if not self.image(name, x - 24, y - 24):
                    self.fill(Rect(x - 24, y - 24, 48, 48), TEAL)
                if node['id'] in ('0', 'G', 'END'):
                    self.image('special-gate.png', x - 24, y - 24)
            for wall in board.get('walls', []):
                x, y = 108 + wall[0] * 112, 840 - wall[1] * 112
                self.image('board-cell-wall.png', x - 24, y - 24)
        if 'specials' in layers:
            for tile in layers['specials']:
                x, y = self.xy(tile['pos'])
                name = 'special-trap.png' if tile['type'] in ('tax', 'thorns', 'trap') else 'special-treasure.png' if tile['type'] in ('treasure', 'fortune') else 'special-bonus.png'
                self.image(name, x - 24, y - 24)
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
            for group in g.living():
                x, y = a.piece_xy(group)
                if group['pos'] is not None:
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
        if s['phase'] == 'MOVE' and not a.action and not a.throw_until:
            options = a.vm.route_options(g)
            selected = a.key_route if a.key_route in options else None
            for route in options:
                back = g.destinations().get('back', []) if route == 'back' else []
                dest = (back[-1]['pos'] if back else g.active()['pos'] or '0') if route == 'back' else route
                x, y = self.xy(dest)
                self.image('cursor-select.png', x - 24, y - 24, 2, 1)
                if math.hypot(a.mouse[0] - x, a.mouse[1] - y) <= 30:
                    selected = route
                a.buttons.append((x - 26, y - 26, 52, 52, lambda r=route: a.pick_destination(r)))
            if selected is not None:
                a.hover_path = a.preview_route(selected)
                a.draw_hover_path(a.hover_path['path'])
        fx = a.action_fx or {}
        if fx.get('type') in ('strike', 'battleEnd'):
            x, y = self.xy(fx.get('pos') or '0')
            name = 'fx-caught.png' if fx['type'] == 'battleEnd' and not fx.get('win') else 'fx-hit.png'
            self.image(name, x - 48, y - 48, 6, min(5, int(a.effect_progress() * 6)))
        elif fx.get('type') in ('step', 'score', 'tile'):
            x, y = self.xy(fx.get('pos') or '0')
            name = 'fx-dust.png' if fx['type'] == 'step' else 'fx-score-pop.png' if fx['type'] == 'score' else 'fx-sparkle.png'
            rect = PLAY['board']
            self.image(name, max(rect.x, min(x - 48, rect.x + rect.w - 96)),
                       max(rect.y, min(y - 48, rect.y + rect.h - 96)), 6, min(5, int(a.effect_progress() * 6)))

    def motion_xy(self, ident, enemy, pos):
        fx = self.a.action_fx or {}
        if fx.get('type') == 'step' and fx['id'] == ident and fx.get('enemy') == enemy:
            ax, ay = self.xy(fx['origin'])
            bx, by = self.xy(fx['pos'])
            t = 1 if self.a.reduced else self.a.effect_progress()
            return round(ax + (bx - ax) * t), round(ay + (by - ay) * t)
        return self.xy(pos)

    def hand(self):
        a, g, s = self.a, self.g, self.s
        self.use('hand', PLAY['hand'])
        pages = max(1, (len(s['hand']) + 6) // 7)
        page = getattr(a, '_v2_hand_page', 0) % pages
        start_index = min(page * 7, max(0, len(s['hand']) - 7))
        hand = list(s['hand'])[start_index:start_index + 7]
        count = len(hand)
        start = PLAY['hand'].x + (PLAY['hand'].w - (count * 96 + max(0, count - 1) * 8)) // 2
        needed = s['phase'] == 'SELECT' and len(s['selected']) < 4
        first = next((uid for uid in hand if uid not in s['selected']), None)
        a._v2_hand_can_choose = first is not None
        for i, uid in enumerate(hand):
            selected = uid in s['selected']
            r = Rect(start + i * 104, 24 + (12 if selected else 0), 96, 144)
            self.image('card-back.png' if s['phase'] == 'REVEAL' else 'card-face.png', r.x, r.y)
            if s['phase'] != 'REVEAL':
                coin = g.sticks[g.item(uid)['type']]
                rank = coin['rank']
                self.image('stick-joker.png' if rank is None else f'stick-num-{rank}.png', r.x + 36, r.y + 36)
                self.text(r.cx, r.y + 18, '조커' if rank is None else str(rank), 80, 18, INK, 'center')
            if selected:
                self.image('icon-lock.png', r.x + 60, r.y + 102)
            if s['phase'] == 'SELECT' and not a.action and not a.throw_until:
                a.card_hitboxes.append((r.x, r.y, r.w, r.h, uid))
                a.buttons.append((r.x, r.y, r.w, r.h, lambda key=uid: a.click_hand_card(key)))
                self.trace['buttons'].append(dict(rect=r, text=f'윷 선택 {i + 1}', enabled=True, primary=needed and uid == first, region=self.region))
        if not hand:
            for i in range(min(7, g.rules['handSize'])):
                self.image('card-back.png', 28 + i * 104, 28)

    def score_values(self):
        a, g, s = self.a, self.g, self.s
        fx = a.action_fx or {}
        live = fx.get('value') or (a.hover_path or {}).get('value')
        # DRAW에는 직전 점수나 가상의 걸 결과를 남기지 않는다.
        if s['phase'] == 'DRAW' and not a.action:
            return dict(yut_mult=1, cell_value=0, gain=0, hands=[]), None
        pv = a.vm.score_preview(g, a.slot_hand_id)
        return live or pv, fx if fx.get('value') else None

    def boxes(self, value, fx):
        a, s = self.a, self.s
        self.use('boxes', PLAY['boxes'])
        state = getattr(a, '_v2_score_motion', None)
        if fx:
            key = (s['round'], s['turn'], fx.get('start'), fx.get('type'))
            if not state or state['key'] != key:
                previous = getattr(a, '_v2_score_value', (1, 0))
                # 점화·연소·진정의 완전한 주기 길이로 올림한다.
                cycles = max(1, math.ceil((fx.get('duration', 0) - .75) / .8 - 1e-9))
                state = dict(key=key, start=fx['start'], duration=.75 + cycles * .8, previous=previous, value=dict(value))
                a._v2_score_motion = state
        elif state and self.now - state['start'] < state['duration'] and s['phase'] != 'DRAW':
            value = state['value']
        else:
            state = None
        if s['phase'] == 'DRAW' and not a.action:
            a._v2_score_motion = None
            state = None
        elapsed = self.now - state['start'] if state else -1
        fraction = min(1, max(0, elapsed / .4)) if state else 1
        fraction = fraction * fraction * (3 - 2 * fraction)
        displayed = (value['yut_mult'], value['cell_value'])
        if state and not a.reduced:
            displayed = tuple(old + (new - old) * fraction for old, new in zip(state['previous'], displayed))
        a._v2_score_value = (value['yut_mult'], value['cell_value'])
        tier = 3 if abs(value['gain']) >= 300 else 2 if abs(value['gain']) >= 100 else 1
        phase, index = morph_frame(elapsed, state['duration'] if state else 0, tier, a.reduced)
        for kind, x, number in (('yut', 824, displayed[0]), ('cell', 1048, displayed[1])):
            frames = 1 if phase == 'box' else 8 if phase.startswith('burn') else 6
            name = f'scoremorph-v5-{kind}-{phase}.png'
            if not (ASSETS / name).is_file():
                name = f'scoremorph-{kind}-{phase}.png'
            if not self.image(name, x, 548, frames, index):
                a.rounded_box(x + 12, 548, 144, 72, 12, TEAL if kind == 'yut' else ORANGE)
                self.record('shape', Rect(x + 12, 548, 144, 72))
            # 왼쪽 위 (6,38,44,16)를 왼쪽 아래 (6,2)로 바꾼 고정 숫자 영역.
            bounce = round(2 * math.sin((elapsed - .4) / .18 * math.pi)) if state and not a.reduced and .4 <= elapsed < .58 else 0
            self.digits(score_text(number, kind == 'yut'), kind, Rect(x + 18, 554 + bounce, 132, 48))
        self.text(1020, 578, '×', 48, 32, INK, 'center')

    def digits(self, text, kind, rect):
        atlas = self.asset('digits-cream.png' if kind == 'yut' else 'digits-ink.png')
        if atlas is None:
            self.text(rect.cx, rect.cy, text, rect.w, 40, INK if kind == 'yut' else DARK, 'center')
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

    def tray(self):
        a, g, s = self.a, self.g, self.s
        self.use('tray', PLAY['tray'])
        self.image('tray.png', 876, 342)
        rolled = s.get('rolled', [])
        chosen = rolled or s['selected']
        for i, uid in enumerate(chosen[:4]):
            coin = g.sticks[g.item(uid)['type']]
            face = s.get('roll_faces', [])[i] if rolled else 'flat'
            name = 'stick-back.png' if face == 'back' else 'stick-marked.png' if coin.get('marked') else 'stick-front.png'
            x = 912 + i * 64
            self.image(name, x, 384)
            locked = bool(rolled and s['locked'][i])
            if locked:
                self.image('icon-lock.png', x - 6, 452)
            if s['phase'] == 'RETHROW' and not a.action and not a.throw_until:
                r = Rect(x - 12, 376, 48, 112)
                a.buttons.append((r.x, r.y, r.w, r.h, lambda ix=i: a.toggle_lock(ix)))
                self.trace['buttons'].append(dict(rect=r, text=f'고정 {i + 1}', enabled=True, primary=False, region=self.region))
        info = a.vm.hand_probabilities(g)
        self.text(1020, 358, ' · '.join(h['name'] + ' ' + a._fmt_prob(a.visible_hand_probability(info, h['id']))
                  for h in g.data['hands'] if not h.get('markedOnly')), 452, 18, INK, 'center')

    def play_actions(self):
        a, g, s = self.a, self.g, self.s
        self.use('action', PLAY['action'])
        phase = s['phase']
        busy = bool(a.action or a.throw_until)
        if a.deck_reveal_started is not None:
            label, callback, enabled = '윷 뽑기 [Space]', a.enter_and_draw, True
        elif phase == 'DRAW':
            label, callback, enabled = '윷 뽑기 [Space]', a.primary, True
        elif phase == 'REVEAL':
            label, callback, enabled = '펼치기 [Space]', a.primary, True
        elif phase == 'SELECT':
            label, callback, enabled = '던지기 [Space]', a.toss, len(s['selected']) == g.rules['sticksPerToss']
        elif phase == 'RETHROW':
            label, callback = '다시 [Space]', a.rethrow
            enabled = s.get('rethrows_left', 0) > 0 and not all(s.get('locked', []))
        elif phase == 'MOVE':
            options = a.vm.route_options(g)
            route = a.key_route if a.key_route in options else options[0] if options else None
            label, callback, enabled = '이동 [Enter]', lambda: a.move(route), bool(options)
        else:
            label, callback, enabled = '이동 중', lambda: None, False
        self.control(Rect(792, 36, 192, 192), label, callback, enabled and not busy,
                     primary=enabled and not busy and phase != 'RETHROW', round_button=True)
        top = Rect(1008, 194, 232, 44)
        if a.deck_reveal_started is not None:
            self.control(top, '출전 덱 보기', lambda: setattr(a, 'deck_summary_open', True))
        elif phase == 'RETHROW':
            self.control(top, '확정 [Enter]', a.confirm_toss, not busy, primary=not busy)
        elif phase == 'SELECT':
            self.control(top, '교체 [R]', a.compact_swap,
                         bool(s['selected']) and s['swaps'] > 0 and not busy)
        else:
            self.control(top, '지도 [M]', a.toggle_map, not busy)
        pages = max(1, (len(s['hand']) + 6) // 7)
        page = getattr(a, '_v2_hand_page', 0) % pages
        if pages > 1:
            self.control(Rect(1008, 138, 232, 44), f'다음 손패 {page + 1}/{pages}',
                         lambda: setattr(a, '_v2_hand_page', (page + 1) % pages), not busy,
                         primary=phase == 'SELECT' and not enabled and not getattr(a, '_v2_hand_can_choose', True) and not busy)
        else:
            self.control(Rect(1008, 138, 232, 44), '지도 [M]', a.toggle_map, not busy)
        self.control(Rect(1008, 82, 232, 44), '족보 [J]', lambda: a.open_hands_help(''), not busy)
        self.control(Rect(1008, 26, 232, 44), '추천 [G] ' + ('켜짐' if a.show_recommendations else '꺼짐'), a.toggle_recommendations, not busy)

    def notice(self):
        a, g, s = self.a, self.g, self.s
        self.use('notice', NOTICE)
        fx = a.action_fx or {}
        text = ''
        if a.notice_until > self.now:
            text = a.notice_text
        elif fx.get('value'):
            value = fx['value']
            text = f"윷 배율 {value['yut_mult']:g} × 칸 결과 {value['cell_value']} = {value['gain']:+,}점"
        elif fx:
            text = fx.get('title') or fx.get('message') or '말이 이동하고 있습니다'
        elif s.get('master_next'):
            text = '게임마스터 · 다음 턴 칸 변화 예고'
        elif s['turn'] == 0:
            scout = next((b for b in s['guards'] if b['kind'] == 'scout' and b['hp'] > 0), None)
            text = '정찰병 · ' + a.label_pos(scout['pos']) if scout else '윷 4개를 고르고 길을 확인하세요'
        elif s['phase'] == 'MOVE':
            text = '빛나는 도착 칸을 선택하고 확정하세요'
        else:
            text = '고정한 윷은 남기고 나머지를 다시 던질 수 있습니다'
        # 띠 폭을 문장 길이에 맞춰 짧은 안내에 빈 띠가 남지 않게 한다.
        icon = bool(s.get('master_next') or fx.get('title') == '게임마스터')
        pad = 24 + (48 if icon else 0)
        fitted = a._fit_text(text, NOTICE.w - pad - 24, small=True)
        width = min(NOTICE.w, max(160, a._text_size(fitted, small=True)[0] + pad + 24))
        rect = Rect(round(NOTICE.cx - width / 2), NOTICE.y, width, NOTICE.h)
        self.use('notice', rect)
        self.frame('banner-alert.png' if fx.get('type') == 'battleEnd' else 'banner-info.png', rect, 4)
        if icon:
            self.image('gm-icon.png', rect.x + 12, rect.y)
        self.text(rect.x + pad + (rect.w - pad - 24) / 2, rect.cy, fitted, rect.w - pad - 24, 18, INK, 'center')

    def play(self):
        a, g, s = self.a, self.g, self.s
        self.board()
        self.hand()
        self.use('hud', Rect(776, 16, 488, 868))
        self.frame('hud-column.png', Rect(776, 16, 488, 868))
        self.use('head', PLAY['head'])
        label = g.row['id'] + ' · ' + g.row.get('mapName', '윷판')
        if s.get('demo_cycle'):
            label = f"무한 {s['demo_cycle']} · " + label
        # 72px 머리에는 라운드명 한 줄만 둔다. 공식은 점수 상자 사이 ×와 득점 알림이 보여 준다.
        self.text(796, PLAY['head'].cy, label, 400, 32)
        self.image('icon-target.png', 1204, 832)
        self.use('score', PLAY['score'])
        self.text(1020, 772, score_text(s.get('score', 0)) + ' / ' + score_text(s.get('target', 0)), 452, 40, INK, 'center', role='score-target')
        value, fx = self.score_values()
        self.boxes(value, fx)
        self.use('chips', PLAY['chips'])
        hands = value.get('hands', [])[:4]
        # 칩 수에 맞춰 가운데 정렬해 한쪽만 비지 않게 한다.
        chips_left = round(PLAY['chips'].cx - (len(hands) * 120 - 8) / 2)
        for i, entry in enumerate(hands):
            r = Rect(chips_left + i * 120, 509, 112, 30)
            self.frame('chip-hot.png' if fx else 'chip.png', r, 3)
            self.text(r.cx, r.cy, entry['name'], 100, 18, INK, 'center')
        if not hands:
            self.text(1020, 524, '윷 4개 선택 → 투척 → 확정', 452, 18, MUTED, 'center')
        self.tray()
        self.use('resources', PLAY['resources'])
        for i, (name, val) in enumerate((('투척', s.get('tosses', 0)), ('다시', s.get('rethrows_left', 0)), ('재화', s['coins']))):
            self.text(856 + i * 164, 294, f'{name} {val}', 144, 20, GOLD if i == 2 else INK, 'center', role='tosses' if i == 0 else None)
        self.play_actions()
        self.notice()


def render(app, now):
    """지원하지 않는 상세 화면은 기존 렌더러로 돌려 보존한다."""
    app._v2_frame_active = False
    app.ui_v2_trace = None
    if app.splash == 'loading' or app.play_pane or app.deck_summary_open:
        return False
    if not app.splash and app.game.state['phase'] in PLAY_PHASES and not app.map_overview:
        return False
    fx = app.action_fx or {}
    if fx.get('type') == 'wager':
        return False
    if not app.splash and app.game.state['phase'] not in PLAY_PHASES + ('ROUND', 'TRAIT', 'SHOP', 'REWARD', 'CHOICE', 'PREP', 'DEMO_END', 'WIN', 'LOSE'):
        return False
    context = (app.splash, app.game.state['round'], app.game.state['phase'])
    if context != app.play_context:
        app.play_context = context
        app.pane()
        app.card_click = None
        app.inspect_coin = None
        app._v2_hand_page = 0
    app.buttons = []
    app.card_hitboxes = []
    app.hover_path = None
    app.p.clear_canvas()
    app.tick_motion(now)
    app._v2_frame_active = True
    view = View(app, now)
    view.background(not app.splash and app.game.state['phase'] in PLAY_PHASES)
    if app.splash == 'title':
        view.title()
    elif app.splash == 'deck':
        view.decks()
    elif app.game.state['phase'] in PLAY_PHASES:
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
