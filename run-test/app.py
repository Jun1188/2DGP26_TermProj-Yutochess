"""pico2d scene runner. SDL is imported only when App.run() is called."""
from pathlib import Path
import math
import os
import time
import json
from engine import Game, ROOT, SHARED
from view_model import LAYER_NAMES, snapshot_layers, visible_layers

W, H = 1280, 900
DEAL_FLIGHT, DEAL_STAGGER = .32, .044
INK, MUTED, GOLD, RED, GREEN = (230, 234, 240), (150, 160, 180), (237, 190, 95), (245, 120, 130), (110, 222, 177)

class App:
    def __init__(self, seed=20261109, font=None, data=None):
        self.game = Game(data=data, seed=seed)
        self.testing = False
        self.font_path = font
        self.diagnostics = False
        self.splash = 'title'
        self.details = False
        self.developer = False
        self.load_error = ''
        self.loaded_art = {}
        self.loading_bar = 0
        self.loading_tick = 0
        self.starter = None
        self.deck_page = 0
        self.motion_config = self.game.data['presentation']['motion']
        self.action = self.action_fx = None
        self.throw_until = self.throw_started = 0
        self.route_defer = False
        self.layers = {name: True for name in LAYER_NAMES}
        self.buttons = []; self.mouse = (0, 0); self.hover_path = None
        self.key_focus = None
        self.focus_view = None
        self.shop_services = False; self.edit = False; self.edit_index = 0; self.target = 0; self.inventory_page = 0
        self.message = '장면 선택 후 드로우 → 공개 → 윷 4개 선택 → 투척'
        self.reduced = False; self.effects = True; self.fx_start = 0; self.fx_rows = []; self.drawing_until = 0
        self.metric_start = 0; self.sprite = None; self.reset_score_feedback()

    def sprite_frame(self, key, clip, x, y, size=48, progress=0.0):
        spec = self.game.data['presentation']['sprites']
        entry = spec['objects'].get(key)
        if not entry or key not in self.loaded_art:
            return False
        image = self.loaded_art[key]
        cell = spec['cell']
        frames = entry['clips'].get(clip) or next(iter(entry['clips'].values()))
        frame = min(frames['frames'] - 1, max(0, int(progress * frames['frames'])))
        image.clip_draw(frame * cell, image.h - cell * (frames['row'] + 1), cell, cell,
                        round(x), round(y), round(size), round(size))
        return True

    def read_art(self, key, data):
        sprites = data['presentation']['sprites']
        sheet = sprites['objects'][key]
        path = SHARED / sheet['file']
        try:
            image = self.p.load_image(str(path))
        except (OSError, RuntimeError) as error:
            reason = str(error) or 'PNG가 누락되었거나 손상되었습니다.'
            raise OSError(f"{sheet['file']} 읽기 실패 · {reason}") from error
        clips = sheet['clips'].values()
        expected = sprites['cell'] * max(clip['frames'] for clip in clips), sprites['cell'] * len(clips)
        if (image.w, image.h) != expected:
            raise OSError(f"{sheet['file']} 크기 오류 · {expected[0]}×{expected[1]}px 필요")
        return image

    def load_art(self, key):
        self.loaded_art[key] = self.read_art(key, self.game.data)

    def begin_loading(self):
        self.splash = 'loading'
        self.loading_tick = time.monotonic()
        self.loading_bar = 0
        self.load_error = ''

    def pick_starter(self, starter):
        self.starter = starter
        self.begin_loading()

    def starter_page(self):
        start = self.deck_page * 3
        return self.game.data['starterDecks'][start:start + 3]

    def draw_splash(self):
        if self.splash == 'title':
            self.sprite_frame('pawn', 'idle', 633, 657, 120)
            self.text(504, 558, '윷토체스', GOLD, True)
            self.text(504, 509, '윷코인으로 길을 열고, 말을 완주시키세요.', INK)
            self.button(503, 401, 264, 46, '게임 시작  [Enter]', lambda: setattr(self, 'splash', 'deck'))
            motion = '켜짐' if self.reduced else '꺼짐'
            self.button(503, 349, 264, 33, '동작 줄이기 · ' + motion, self.toggle_motion)
            return
        if self.splash == 'deck':
            self.text(174, 660, '시작 덱 선택', GOLD, True)
            for i, deck in enumerate(self.starter_page()):
                x = 174 + i * 316
                self.box(x, 442, 292, 172, (48, 42, 42))
                self.sprite_frame(('coin', 'joker', 'deck')[i], 'front', x + 146, 578, 48)
                self.button(x + 16, 467, 260, 50, f"{i + 1}  {deck['name']}", lambda key=deck['id']: self.pick_starter(key))
                self.text(x + 20, 537, f"{deck['theme']}  ·  {deck['coins']}냥  ·  코인 {self.game.rules['deckSize']}개", GOLD)
                if self.details:
                    self.lines(x + 16, 455, deck['modifier'], 24)
            self.button(174, 346, 142, 34, '세부사항', lambda: setattr(self, 'details', not self.details))
            self.button(324, 346, 142, 34, '뒤로', lambda: setattr(self, 'splash', 'title'))
            total = len(self.game.data['starterDecks'])
            if total > 3:
                self.button(790, 346, 132, 34, '이전 덱 [PgUp]', lambda: self.change_deck_page(-1), self.deck_page > 0)
                self.button(930, 346, 132, 34, '다음 덱 [PgDn]', lambda: self.change_deck_page(1), (self.deck_page + 1) * 3 < total)
            return
        self.text(453, 535, '보드 준비 중', GOLD, True)
        self.box(453, 476, 374, 14, (58, 57, 53))
        if self.loading_bar:
            self.box(453, 476, round(374 * self.loading_bar), 14, GOLD)
        if self.load_error:
            self.lines(453, 452, self.load_error, 47, RED)
            self.button(453, 381, 160, 30, '다시 시도  [Enter]', self.begin_loading)
            if not self.testing:
                self.button(625, 381, 160, 30, '덱 선택으로  [Esc]', lambda: setattr(self, 'splash', 'deck'))
        else:
            self.text(453, 443, f"{self.loading_bar:.0%}", INK)

    def tick_loading(self, now):
        objects = self.game.data['presentation']['sprites']['objects']
        if self.load_error:
            return
        missing = next((key for key in objects if key not in self.loaded_art), None)
        if missing:
            try:
                self.load_art(missing)
            except (OSError, RuntimeError) as error:
                self.load_error = str(error)
                return
        ready = len(self.loaded_art) / len(objects)
        target = ready if self.reduced else min(ready, (now - self.loading_tick) / .8)
        self.loading_bar = max(self.loading_bar, min(1, target))
        if self.loading_bar >= 1:
            if not self.testing:
                self.game.start(starter=self.starter, prepare=True)
            self.splash = None
            self.reset_score_feedback()

    def change_deck_page(self, offset):
        end = (len(self.game.data['starterDecks']) - 1) // 3
        self.deck_page = min(end, max(0, self.deck_page + offset))

    def choose_risk(self, risk):
        if self.game.set_risk(risk) and self.game.start_round():
            self.reset_score_feedback()

    def find_font(self):
        candidates = [self.font_path] if self.font_path else []
        candidates += [str(ROOT / 'assets' / 'font.ttf'), str(Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / 'malgun.ttf'), '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc']
        found = next((p for p in candidates if p and Path(p).is_file()), None)
        if not found: raise RuntimeError('한글 TTF가 필요합니다. --font 경로를 지정하거나 assets/font.ttf를 넣으세요.')
        return found

    def text(self, x, y, value, color=INK, big=False):
        (self.large if big else self.font).draw(round(x), round(y), str(value), color)

    def box(self, x, y, w, h, color=(38, 45, 60), filled=True):
        self.p.draw_rectangle(round(x), round(y), round(x + w), round(y + h), *color, filled=filled)

    def button(self, x, y, w, h, title, callback, enabled=True):
        hot = x <= self.mouse[0] <= x + w and y <= self.mouse[1] <= y + h
        self.box(x, y, w, h, (65, 82, 110) if hot and enabled else (38, 45, 60))
        self.text(x + 7, y + h / 2 - 4, title, INK if enabled else (95, 100, 115))
        if enabled: self.buttons.append((x, y, w, h, callback))
        return hot

    def lines(self, x, y, text, width=30, color=MUTED):
        for paragraph in str(text).splitlines():
            for offset in range(0, max(1, len(paragraph)), width):
                self.text(x, y, paragraph[offset:offset + width], color); y -= 20
        return y

    def xy(self, pos):
        board = self.game.board
        if getattr(self, '_layout_board', None) is not board:
            nodes = board['nodes']
            scale = min(460 / max(n['x'] for n in nodes), 440 / max(n['y'] for n in nodes))
            self._board_centers = {n['id']: (round(300 + n['x'] * scale), round(795 - n['y'] * scale)) for n in nodes}
            self._layout_board = board
        return self._board_centers[self.game.physical(pos or '0')]

    def piece_xy(self, unit):
        if unit['pos'] is None:
            return 300 + unit['ids'][0] * 70, 310
        return self.xy(unit['pos'])

    def reset_score_feedback(self):
        self.key_route = None
        self.preview_revision = None
        self.route_previews = {}
        self.roll_start = 0
        self.fx_rows = []; self.metric_round = self.game.state['round']
        self.metric_before = self.metric_after = sum(self.game.weight(g) for g in self.game.living())
        self.settled_before = self.settled_after = self.game.state['score']

    def score_event(self):
        if self.reduced: return None
        now = time.monotonic()
        return next((r for r in self.fx_rows if 0 <= now - r['start'] < .6), None)

    def feedback(self):
        self.fx_start = time.monotonic()
        self.fx_rows = [r for r in self.fx_rows if self.fx_start < r['start'] + .6]
        start = max(self.fx_start, self.fx_rows[-1]['start'] + .65 if self.fx_rows else self.fx_start)
        for row in self.game.state['feedback']:
            if self.reduced or not row['delta']: continue
            self.fx_rows.append(dict(row, start=start)); start += .65
        self.metric_before = self.metric_after
        self.settled_before, self.settled_after = self.settled_after, self.game.state['score']
        self.metric_after = sum(self.game.weight(g) for g in self.game.living()); self.metric_start = self.fx_start
        events = self.game.state['events']
        if events:
            e = events[-1]
            self.message = ('보스 선공' if e['boss_first'] else '말 선공') + ' · 말 HP ' + str(e['player_before']) + ' → ' + str(e['player_after']) + ' / 보스 ' + str(e['boss_before']) + ' → ' + str(e['boss_after'])

    def preview_route(self, route):
        revision = self.game.state['revision']
        if self.preview_revision != revision:
            self.route_previews.clear()
            self.preview_revision = revision
        if route not in self.route_previews:
            self.route_previews[route] = self.game.preview(route)
        return self.route_previews[route]

    def move(self, route):
        if self.edit or self.action or self.throw_until or self.game.state['phase'] != 'MOVE':
            return
        self.hover_path = self.key_route = None
        self.action = self.game.move_steps(route)
        self.advance_animation()

    def forced_hand(self):
        return None

    def toss(self):
        if self.action or self.throw_until:
            return
        g = self.game
        if not g.toss(self.forced_hand()):
            return
        self.key_route = None
        self.throw_started = time.monotonic()
        self.throw_until = self.throw_started + (.12 if self.reduced else self.motion_config['tossMs'] / 1000 + .24)
        self.roll_start = self.throw_started
        self.route_defer = g.state['phase'] == 'MOVE'

    def primary(self):
        if self.splash or self.action or self.throw_until:
            return
        s = self.game.state
        if self.edit or self.action is not None: return
        if s['phase'] == 'DRAW':
            self.game.draw_hand()
            duration = DEAL_FLIGHT + DEAL_STAGGER * max(0, len(s['last_draw']) - 1)
            self.drawing_until = time.monotonic() + (0 if self.reduced else duration)
        elif s['phase'] == 'REVEAL' and time.monotonic() >= self.drawing_until: self.game.reveal_hand()
        elif s['phase'] == 'SELECT': self.toss()
        elif s['phase'] == 'REWARD': self.game.claim_reward()
        elif s['phase'] == 'PREP' and len(s['deck']) >= self.game.rules['minDeckSize']:
            self.game.start_round()
            self.message = ''

    def toggle_layer(self, name): self.layers[name] = not self.layers[name]

    def toggle_motion(self):
        self.reduced = not self.reduced
        if self.reduced:
            self.drawing_until = 0
            self.roll_start = 0
            self.fx_rows.clear()
            self.metric_start = 0

    def choose_wager(self, uid=None):
        fx = self.action_fx
        if fx and fx['type'] == 'wager' and (uid is None or uid in fx['coins']):
            self.advance_animation(uid)

    def advance_animation(self, wager=None):
        if self.action is None:
            return
        try:
            self.action_fx = dict(self.action.send(wager))
        except StopIteration:
            self.action = self.action_fx = None
            self.route_previews.clear()
            return
        fx = self.action_fx
        durations = {'step': 'stepMs', 'score': 'scoreMs', 'tile': 'scoreMs',
                     'strike': 'strikeMs', 'battleEnd': 'resultMs', 'wagerResult': 'tossMs'}
        fx['start'] = time.monotonic()
        fx['duration'] = (.1 if self.reduced else self.motion_config[durations.get(fx['type'], 'scoreMs')] / 1000)
        if fx['type'] in ('score', 'tile', 'battleEnd', 'strike'):
            g, s = self.game, self.game.state
            self.metric_before, self.metric_after = self.metric_after, sum(g.weight(group) for group in g.living())
            self.settled_before, self.settled_after = self.settled_after, s['score']
            self.metric_start = fx['start']
            if 'delta' in fx and fx['delta']:
                self.fx_rows = [dict(source=fx.get('title', '효과'), delta=fx['delta'], start=fx['start'],
                                     metric='settled' if fx.get('title') == '완주 정산' else 'live')]

    def tick_motion(self, now):
        if self.throw_until and now >= self.throw_until:
            self.throw_until = 0
            if self.route_defer:
                self.route_defer = False
                options = self.game.route_options()
                if len(options) < 2 or self.game.state['roll_detail'].get('skipped'):
                    self.move(options[0] if options else None)
        if self.action_fx and self.action_fx['type'] != 'wager' and now >= self.action_fx['start'] + self.action_fx['duration']:
            self.advance_animation()

    def effect_progress(self):
        if not self.action_fx:
            return 1
        return min(1., max(0., (time.monotonic() - self.action_fx['start']) / self.action_fx['duration']))

    def draw_action(self):
        fx = self.action_fx
        g = self.game
        if not fx:
            s = g.state
            rolled = s.get('rolled', [])
            if not rolled or self.edit:
                return
            left, bottom = (454, 520) if self.throw_until else (890, 279)
            self.box(left, bottom, 352, 115, (32, 38, 44))
            self.text(left + 21, bottom + 92, f"윷코인 {len(rolled)}/{g.rules['sticksPerToss']}", GOLD)
            age = time.monotonic() - self.throw_started
            flip = self.throw_until and age < self.motion_config['tossMs'] / 1000 and not self.reduced
            for i, (uid, face) in enumerate(zip(rolled, s['roll_faces'])):
                coin = g.sticks[g.item(uid)['type']]
                x = left + 36 + i * 75
                animation = flip and uid in s['roll_batch']['items']
                self.sprite_frame('joker' if coin['rank'] is None else 'coin',
                                  'toss' if animation else 'front' if face == 'flat' else 'back',
                                  x, bottom + 50, progress=age / (self.motion_config['tossMs'] / 1000))
                self.text(x - 13, bottom + 14, ('★ ' if coin.get('marked') else '') + str(coin['rank'] or 'J'), INK)
            if s['phase'] == 'MOVE' and not flip:
                self.text(left + 207, bottom + 92, s['pending']['hand']['name'], GOLD, True)
            return
        kind = fx['type']
        if kind == 'step':
            return
        self.box(872, 421, 381, 352, (35, 40, 48))
        self.text(890, 742, fx.get('title', '아군 타격' if fx.get('side') == 'player' else '적 타격'), GOLD, True)
        progress = self.effect_progress()
        if kind == 'wager':
            self.text(890, 698, f"말 {fx['group']} HP {fx['playerHp']}  /  적 HP {fx['enemyHp']}")
            self.text(890, 665, f"기본 피해 {fx['attack']} / 반격 {fx['counter']}  ·  " + ('적 선공' if fx['bossFirst'] else '아군 선공'))
            rules = g.data['coinRules']['battle']
            self.text(890, 632, f"앞면 ×{rules['front']:g}  /  뒷면 ×{rules['back']:g}  ·  첫 타격", GOLD)
            self.text(890, 610, f"전투 유효 weight {fx['combatWeight']:,}", MUTED)
            for i, uid in enumerate(fx['coins']):
                coin = g.sticks[g.item(uid)['type']]
                x, y = 890 + (i % 2) * 177, 577 - (i // 2) * 33
                self.button(x, y, 166, 29, f"{i + 1}  {coin['name']} · {coin['pFlat']:.0%}",
                            lambda uid=uid: self.choose_wager(uid))
            self.button(890, 438, 345, 33, '코인 없이 싸우기  [Space/Esc]', self.choose_wager)
        elif kind == 'strike':
            value = round(fx['before'] + (fx['after'] - fx['before']) * progress)
            self.text(890, 674, f"피해 {fx['damage']}  ·  남은 HP {value}", RED, True)
            self.box(890, 650, 320, 8, (78, 53, 56))
            if value:
                self.box(890, 650, round(320 * value / max(1, fx['before'])), 8, RED)
            self.sprite_frame('impact', 'burst', 1052, 571, 96, progress)
        elif kind == 'wagerResult':
            flipping = not self.reduced and progress < .65
            coin = g.sticks[g.item(fx['item'])['type']]
            self.sprite_frame('joker' if coin['rank'] is None else 'coin',
                              'toss' if flipping else 'front' if fx['face'] == 'flat' else 'back',
                              1052, 630, 96, progress / .65)
            if not flipping:
                self.text(890, 540, f"첫 타격 ×{fx['factor']:g}", GOLD, True)
        elif kind == 'battleEnd':
            self.text(890, 676, '격파' if fx['win'] else '말 쓰러짐', GOLD if fx['win'] else RED, True)
            if fx['win']:
                self.text(890, 637, f"weight {fx['restored']:,} 복구 · 대표 말 ×{fx['multiplier']:g}")
            self.text(890, 589, f"{fx['delta']:+,} 보유점수", GREEN if fx['delta'] >= 0 else RED)
        else:
            delta = fx.get('delta', 0)
            self.sprite_frame('tile' if kind == 'tile' else 'score', 'burst', 1080, 580, 96, progress)
            self.text(890, 680, f"{delta:+,}", GREEN if delta >= 0 else RED, True)
            if fx.get('detail'):
                self.lines(890, 640, fx['detail'], 32, GOLD)
            value = fx.get('value')
            if value:
                poker = value['poker']['name'] if value['poker'] else '숫자 족보 없음'
                self.text(890, 640, poker)
                self.text(890, 612, f"{value['n']:,} × {value['m']:g} × {value['x']:.2f}", GOLD)

    def sidebar(self):
        self.text(20, 790, '윷토체스', GOLD, True)
        self.button(20, 739, 204, 32, '족보 보기', lambda: setattr(self, 'details', not self.details))
        if self.details:
            for i, hand in enumerate(self.game.data['hands']):
                self.text(21, 718 - 21 * (i + 1), f"{hand['name']} · {hand['chips']}칩 ×{hand['mult']:g}")
            for i, poker in enumerate(self.game.data['coinRules']['poker']):
                self.text(21, 574 - 23 * i, f"{poker['name']} · +{poker['n']} / +{poker['m']} / ×{poker['x']:g}", GOLD)
        self.button(20, 213, 204, 30, '동작 줄이기 ' + ('ON' if self.reduced else 'OFF'), self.toggle_motion)
        self.button(20, 173, 204, 30, '개발자', lambda: setattr(self, 'developer', not self.developer))
        if self.developer:
            g = self.game
            self.text(21, 150, f"시드 {g.state['seed']}  ·  rev {g.state['revision']}", MUTED)
            self.text(21, 127, f"난수 {g.state['rng']}", MUTED)
        roll = self.game.state.get('roll_detail')
        if self.details and roll and roll.get('value'):
            self.text(21, 445, '이번 투척 · 칩 / 배수 / 곱', GOLD)
            for i, (source, n, m, x) in enumerate(roll['value']['lines'][:6]):
                self.text(21, 420 - 21 * i, f"{source[:9]} {n:g} / {m:g} / ×{x:.2f}", MUTED)

    def draw_hover_path(self, path):
        points = [self.xy(self.game.active()['pos'])] + [self.xy(step['pos']) for step in path]
        for index, ((ax, ay), (bx, by)) in enumerate(zip(points, points[1:])):
            length = math.hypot(bx - ax, by - ay)
            if not length: continue
            dx, dy = (bx - ax) / length, (by - ay) / length
            end = length
            if index == len(points) - 2:
                end = max(1, length - 21)
                tip_x, tip_y = ax + end * dx, ay + end * dy
                for side in (-1, 1):
                    self.p.draw_line(round(tip_x), round(tip_y),
                                     round(tip_x - 8 * dx - side * 4 * dy),
                                     round(tip_y - 8 * dy + side * 4 * dx), *GOLD)
            for start in range(0, math.ceil(end), 9):
                stop = min(start + 4, end)
                self.p.draw_line(round(ax + start * dx), round(ay + start * dy),
                                 round(ax + stop * dx), round(ay + stop * dy), *GOLD)

    def draw_board(self, layers):
        action = self.action_fx or {}
        progress = self.effect_progress()
        def motion_position(ident, enemy, x, y):
            if action.get('type') != 'step' or action['id'] != ident or action['enemy'] != enemy:
                return x, y, 'idle'
            ax, ay = self.xy(action['origin'])
            bx, by = self.xy(action['pos'])
            return ax + (bx - ax) * progress, ay + (by - ay) * progress, 'walk'
        if 'board' in layers:
            for y in range(325, 819, 48):
                for x in range(290, 857, 48):
                    self.sprite_frame('felt', 'idle', x, y)
            for route in layers['board']['paths'].values():
                for a, b in zip(route, route[1:]): self.p.draw_line(*self.xy(a), *self.xy(b), 90, 104, 128)
            landmarks = {'0': '출발', 'C': '중앙', 'G': '관문', 'END': '완주'}
            normal_tiles = self.game.data['normalTiles']
            for n in layers['board']['nodes']:
                pos = n['id']
                x, y = self.xy(pos)
                self.sprite_frame('node', 'idle', x, y, 32 if n.get('tag') else 24)
                if pos in normal_tiles['lossNodes']:
                    self.text(x + 11, y + 6, f"{normal_tiles['loss']:+d}", RED)
                label = pos if self.edit or self.diagnostics else landmarks.get(pos)
                if label: self.text(x - 10, y - 24, label, MUTED)
        if 'specials' in layers:
            for t in layers['specials']:
                x, y = self.xy(t['pos']); effect = next(v for v in self.game.data['specialTiles'] if v['id'] == t['type'])
                active_tile = action.get('type') == 'tile' and action.get('pos') == t['pos']
                self.sprite_frame(t['type'], 'activate' if active_tile else 'idle', x, y, 40, progress if active_tile else 0)
        if 'bosses' in layers:
            for b in layers['bosses']:
                x, y = self.xy(b['pos'])
                x, y, clip = motion_position(b['id'], True, x, y)
                if action.get('type') == 'strike' and action.get('pos') == b['pos']:
                    clip = 'hit' if action['side'] == 'player' else 'attack'
                self.sprite_frame(b['kind'], clip, x, y, 52, progress if clip != 'idle' else 0 if self.reduced else time.monotonic() % 1)
                self.text(x - 18, y + 25, str(b['hp']), RED)
        if layers.get('path'): self.draw_hover_path(layers['path'])
        active = self.game.active()
        if 'pieces' in layers:
            for unit in layers['pieces']:
                x, y = self.piece_xy(unit)
                if unit['pos'] is not None:
                    x, y, clip = motion_position(unit['id'], False, x, y)
                else:
                    clip = 'idle'
                if action.get('type') == 'strike' and self.game.same(action.get('pos'), unit['pos']):
                    clip = 'attack' if action['side'] == 'player' else 'hit'
                self.sprite_frame('pawn', clip, x, y, 42, progress if clip != 'idle' else 0)
                label = ''.join('ABCD'[i] for i in unit['ids'])
                self.text(x - 4 * len(label), y - 21, label)
                if active and active['id'] == unit['id']:
                    self.box(x - 18, y - 18, 36, 36, GOLD, False)
        if action.get('type') == 'strike' and action['side'] == 'player' and action['after'] == 0:
            self.sprite_frame(action['sprite'], 'defeat', *self.xy(action['pos']), 52, progress)
        if action.get('type') == 'strike' and action.get('defeated'):
            self.sprite_frame('pawn', 'defeat', *self.xy(action['pos']), 42, progress)
        self.text(280, 825, f"보드 {len(self.game.board['nodes'])}칸  ·  특수칸 {len(self.game.plan_now()['tiles'])}개", GOLD)
        living_ids = {i for group in self.game.living() for i in group['ids']}
        for i in range(4):
            selected = active and i in active['ids']
            label = '말 ' + 'ABCD'[i] + (' · 선택됨' if selected else ' 선택')
            enabled = i in living_ids and not self.edit and not self.throw_until and not self.game.state.get('rolled') and self.game.state['phase'] in ('DRAW', 'REVEAL', 'SELECT')
            self.button(275 + i * 145, 263, 135, 30, label, lambda i=i: self.choose_piece(i), enabled)

    def choose_piece(self, index):
        if self.edit or self.throw_until or self.game.state.get('rolled') or self.game.state['phase'] not in ('DRAW', 'REVEAL', 'SELECT'): return
        group = next((g for g in self.game.living() if index in g['ids']), None)
        if group is not None:
            self.game.state['active'] = group['id']
            self.game.touch()

    def shop_management(self):
        g, s = self.game, self.game.state
        self.text(900, 718, '덱 특성 관리', GOLD)
        for i, trait in enumerate(s['deck_traits']):
            y = 650 - i * 60
            self.text(900, y + 35, g.traits[trait['id']]['name'] + ' Lv' + str(trait['level']))
            self.button(900, y, 165, 28, '특성 강화', lambda i=i: g.upgrade_deck_trait(i))
            self.button(1080, y, 165, 28, '특성 삭제', lambda i=i: g.remove_deck_trait(i))
        self.button(900, 490, 350, 28, '말 특성 대상: ' + 'ABCD'[self.target], lambda: setattr(self, 'target', (self.target + 1) % 4))
        for i, trait in enumerate(s['templates'][self.target]['traits']):
            self.button(900, 450 - i * 35, 350, 30, g.piece_traits[trait]['name'] + ' 삭제', lambda i=i: g.remove_piece_trait(self.target, i))
        self.text(900, 365, '보유 부적: ' + ', '.join(s['charms']), MUTED)
        self.button(900, 320, 350, 30, '출전 상한 +1 (' + str(g.price(g.config['deckCapacityCost'])) + '냥)', g.expand_capacity)
        self.button(900, 278, 350, 30, '다음 라운드 리스크 선택', g.advance_round, len(s['deck']) >= g.rules['minDeckSize'])

    def reroll(self):
        s = self.game.state; e = self.game.data['economy']; cost = e['rerollBase'] + s['rerolls'] * e['rerollStep']
        if s['phase'] == 'SHOP' and s['coins'] >= cost:
            s['coins'] -= cost; s['rerolls'] += 1; self.game.roll_shop(); self.game.touch()

    def right_panel(self):
        g, s = self.game, self.game.state
        phase_names = dict(DRAW='드로우', REVEAL='손패 공개', SELECT='윷 선택', MOVE='갈림길',
                           REWARD='라운드 보상', PREP='출전 준비', CHOICE='다음 행선지', TRAIT='리스크 선택',
                           RESOLVE='이동·전투', SHOP='상점', WIN='승리', LOSE='패배')
        show_field = s['phase'] in ('DRAW', 'REVEAL', 'SELECT', 'MOVE')
        self.text(900, 795, phase_names[s['phase']] + (' · ' + g.field()['name'] if show_field else ''), GOLD)
        if self.edit and s['pieces']: self.editor_panel(); return
        if s['phase'] == 'MOVE':
            self.text(900, 773, '1·2 경로 보기  /  Enter 이동  /  Esc 미리보기 닫기', MUTED)
            for i, route in enumerate(g.route_options()):
                projection = self.preview_route(route); y = 675 - i * 100
                title = f'{i + 1}  ' + ('지름길' if i else '현재 길') + ' → ' + str(projection['arrival'] or '대기') + ' 이동'
                hot = self.button(900, y, 350, 33, title, lambda route=route: self.move(route))
                if self.key_route == route or (self.key_route is None and hot):
                    self.hover_path = projection
                    self.box(900, y, 350, 33, GOLD, False)
                self.text(900, y + 59, '칸 ' + str(len(projection['path'])) + ' / W ' + str(projection['before']) + ' → ' + str(projection['after']), MUTED)
                self.text(900, y + 39, '내기 없이 예상 정산 +' + str(projection['score_gain']) + ' / 전투 ' + str(len(projection['state']['events'])), MUTED)
            return
        elif s['phase'] in ('PREP', 'REWARD'):
            ready = s['phase'] == 'REWARD' or len(s['deck']) >= g.rules['minDeckSize']
            title = ('이 덱으로 출전' if s['phase'] == 'PREP' else f"보상 수령  +{s['reward']['total']}냥")
            self.button(900, 735, 350, 36, title, self.primary, ready)
            return
        elif s['phase'] in ('DRAW', 'REVEAL', 'SELECT'):
            forced = self.forced_hand()
            label = '체험 투척' if forced and s.get('practice_fixed') else '플레이어 투척'
            if self.testing:
                self.button(900, 689, 350, 31, label + ' · ' + (g.hands[forced]['name'] if forced else '난수'), self.cycle_forced)
            if s['phase'] == 'SELECT' and len(s['selected']) == 4:
                odds = g.outcomes(s['selected'])
                self.lines(900, 625, ' / '.join(g.hands[k]['name'] + ' ' + str(round(v['probability'] * 100)) + '%' for k, v in odds.items()), 32)
            if s.get('rolled'):
                return
        elif s['phase'] == 'CHOICE':
            self.button(900, 735, 350, 35, '1  상점 입장', g.enter_shop)
            self.button(900, 690, 350, 35, '2  상점 건너뛰기 / 추가 이자 +' + str(g.interest()), lambda: g.advance_round(True))
            return
        elif s['phase'] == 'TRAIT':
            for i, key in enumerate(s['risk_offers']):
                risk = next(row for row in g.data['riskChoices'] if row['id'] == key)
                y = 745 - i * 116
                self.button(900, y, 350, 34, f"{i + 1}  {risk['name']}", lambda key=key: self.choose_risk(key))
                self.text(908, y - 17, f"목표 {math.floor(g.row['target'] * risk['targetX'] + .5):,}점   /   기본 보상 ×{risk['rewardX']:g}", GOLD)
                if self.details:
                    self.lines(908, y - 40, risk['effect'], 26)
            return
        elif s['phase'] == 'SHOP':
            self.button(900, 752, 350, 28, '상품 / 빌드 관리 전환', lambda: setattr(self, 'shop_services', not self.shop_services))
            if self.shop_services: self.shop_management(); return
            for i, offer in enumerate(s['shop']):
                product = g.product(offer); y = 690 - i * 75
                self.text(900, y + 47, product['name'] + ' / ' + str(g.price(product['price'])) + '냥', GOLD)
                label = '구매 완료' if offer['sold'] else ('구매 · 대상 말 ' + 'ABCD'[self.target] if offer['kind'] == 'pieceTrait' else '구매')
                self.button(900, y + 4, 350, 31, label, lambda i=i: g.buy(i, self.target), not offer['sold'] and s['coins'] >= g.price(product['price']))
            self.button(900, 496, 170, 28, '구매 대상 ' + 'ABCD'[self.target], lambda: setattr(self, 'target', (self.target + 1) % 4))
            self.button(1080, 496, 170, 28, '상품 다시 뽑기', self.reroll)
            for i in range(4): self.button(900 + (i % 2) * 177, 455 - (i // 2) * 35, 170, 30, '말 ' + 'ABCD'[i] + ' 강화 Lv' + str(s['templates'][i]['level']), lambda i=i: g.upgrade_piece(i))
            self.button(900, 375, 350, 30, '다음 라운드 리스크 선택', g.advance_round, len(s['deck']) >= g.rules['minDeckSize'])
            return
        else:
            self.text(900, 741, '런 완료' if s['phase'] == 'WIN' else '런 종료', GOLD, True)
            self.button(900, 680, 350, 35, '같은 시드로 다시 시작', lambda: self.scene('play') if self.testing else setattr(self, 'splash', 'title'))
        y = 565 if s['phase'] != 'MOVE' else 445
        if s['events']:
            e = s['events'][-1]
            outcome = '격파' if e['boss_after'] == 0 else ('아군 전멸' if e['player_after'] == 0 else '생존')
            self.sprite_frame('pawn', 'idle', 1120, y - 42, 67)
            self.sprite_frame('scout', 'idle', 1207, y - 42, 67)
            self.text(900, y, f"{e['boss']} · {outcome}", GREEN if e['boss_after'] == 0 else RED, True)
            self.text(900, y - 32, f"말 {e['group']} HP  {e['player_before']} → {e['player_after']}")
            self.text(900, y - 56, f"상대 HP  {e['boss_before']} → {e['boss_after']}", GOLD)
            if e.get('survivors') and e['survivors'] != e['group']:
                self.text(900, y - 80, '전투 후 생존 · 말 ' + e['survivors'], GREEN)
            y -= 110
        for boss in s['guards']:
            if boss['role'] != 'monster' or boss['hp'] <= 0:
                continue
            self.text(900, y, boss['name'] + ' @' + boss['pos'] + ' HP ' + str(boss['hp']), RED)
            target = '대기' if boss['targetPieceId'] is None else '말 ' + 'ABCD'[boss['targetPieceId']] + ' 접근'
            self.text(900, y - 20, f"시야 {boss['visionRange']}칸 / {target}", MUTED)
            y -= 45

    def hand_panel(self):
        g, s = self.game, self.game.state
        if s['phase'] == 'SHOP':
            items = s['collection']; pages = max(1, (len(items) + 7) // 8); self.inventory_page %= pages
            self.button(275, 216, 140, 26, '보유함 이전', lambda: setattr(self, 'inventory_page', self.inventory_page - 1), self.inventory_page > 0)
            self.button(425, 216, 140, 26, '보유함 다음', lambda: setattr(self, 'inventory_page', self.inventory_page + 1), self.inventory_page + 1 < pages)
            self.text(590, 226, f"출전 {len(s['deck'])}/{s['capacity']}장   ·   보유함 {self.inventory_page + 1}/{pages}쪽")
            for i, item in enumerate(items[self.inventory_page * 8:self.inventory_page * 8 + 8]):
                uid = item['uid']; x = 275 + i * 122
                equipped = uid in s['deck']
                self.button(x, 150, 115, 55, ('[출전] ' if equipped else '[보관] ') + g.sticks[item['type']]['name'][:6], lambda uid=uid: g.toggle_deck(uid), not self.edit and (equipped or len(s['deck']) < s['capacity']))
                self.text(x, 135, f"#{uid}   Lv {item['level']}")
                if s['phase'] == 'SHOP':
                    self.button(x, 96, 115, 26, '강화', lambda uid=uid: g.upgrade_stick(uid))
                    self.button(x, 63, 55, 26, '삭제', lambda uid=uid: g.remove_stick(uid))
                    self.button(x + 60, 63, 55, 26, '판매', lambda uid=uid: g.remove_stick(uid, True))
            return
        phase = s['phase']
        if phase not in ('DRAW', 'REVEAL', 'SELECT', 'MOVE'): return
        deck_x, deck_y, deck_w, deck_h = 1150, 64, 92, 138
        self.box(269, 39, 986, 169, (23, 53, 53))
        for offset in (6, 3, 0):
            self.box(deck_x + offset, deck_y - offset, deck_w, deck_h, (47, 67, 65))
            self.box(deck_x + offset, deck_y - offset, deck_w, deck_h, (192, 166, 111), False)
        self.sprite_frame('deck', 'idle', deck_x + deck_w // 2, deck_y + deck_h // 2, 80)
        draw = phase == 'DRAW'
        if draw and not self.edit:
            self.buttons.append((deck_x, deck_y - 25, deck_w + 6, deck_h + 25, self.primary))
        self.text(deck_x - 2, deck_y - 17, ('뽑기' if draw else '윷 덱') + f" · {len(s['draw'])}장", GOLD)
        picked = len(s['selected'])
        filled = len(s.get('rolled', []))
        self.text(277, 231, f"손패 {len(s['hand'])}장  ·  던짐 {filled}/4  ·  선택 {picked}", INK)
        if draw:
            self.text(881, 231, '오른쪽 아래 덱을 눌러 뽑기   [Space]', GOLD)
        if phase in ('REVEAL', 'SELECT'):
            title = '손패 공개' if phase == 'REVEAL' else f'{picked}개 던지기  ({filled + picked}/{g.rules["sticksPerToss"]})'
            ready = (phase != 'REVEAL' or time.monotonic() >= self.drawing_until) and (phase != 'SELECT' or (picked > 0 and not self.throw_until))
            self.button(1010, 215, 233, 32, title + '   [Space]', self.primary, ready and not self.edit)
        if phase == 'SELECT':
            self.button(785, 215, 214, 32, f"선택 윷 교체   [R] · {s['swaps']}회", g.swap, bool(picked and s['swaps']) and not self.edit and not filled and not self.throw_until)
        w, h, gap = 96, 140, 9
        hand_width = (w + gap) * len(s['hand']) - gap
        for i, uid in enumerate(s['hand']):
            selected = uid in s['selected']
            x = 706 - hand_width // 2 + i * (w + gap)
            y = 50 + round(6 - 2 * abs(i - (len(s['hand']) - 1) / 2)) + (12 if selected else 0)
            item = g.item(uid); stick = g.sticks[item['type']]
            fresh = uid in s['last_draw']
            concealed = phase == 'REVEAL' and fresh
            if concealed:
                order = s['last_draw'].index(uid)
                end = self.drawing_until - DEAL_STAGGER * (len(s['last_draw']) - 1 - order)
                left = 0 if self.reduced else max(0., min(1., (end - time.monotonic()) / DEAL_FLIGHT))
                cx = round((x + w / 2) * (1 - left) + (deck_x + deck_w / 2) * left)
                cy = round((y + h / 2) * (1 - left) + (deck_y + deck_h / 2) * left)
                self.sprite_frame('deck', 'idle', cx, cy, 68)
                continue
            can_pick = phase == 'SELECT' and not self.edit and not self.throw_until and (selected or picked + filled < 4)
            if can_pick:
                self.buttons.append((x, y, w, h, lambda uid=uid: g.select(uid)))
            self.box(x + 3, y - 4, w, h, (11, 29, 31))
            self.box(x, y, w, h, (244, 229, 196))
            self.box(x, y, w, h, GOLD if selected else (156, 144, 109), False)
            dark = (51, 46, 40)
            self.box(x, y + h - 24, w, 24, (31, 103, 88) if selected else (64, 76, 70))
            self.text(x + 6, y + h - 12, f"{i + 1}   " + ('선택됨' if selected else ('새 윷' if fresh else '남은 윷')), INK)
            special = stick['rank'] is None or stick.get('marked', False)
            self.sprite_frame('joker' if stick['rank'] is None else 'coin', 'front', x + w // 2, y + 83, 55)
            self.text(x + w // 2 - 5, y + 83, str(stick['rank'] or 'J') + ('★' if stick.get('marked') else ''), INK)
            if special:
                self.box(x + 2, y + 27, w - 4, 28, (34, 93, 100))
            upgrade = f" +{item['level']}" if item['level'] else ''
            self.text(x + 8, y + 42, stick['name'] + upgrade, INK if special else dark)
            self.text(x + 6, y + 17, f"배 {stick['pFlat']:.0%}  +{stick['chips']}점", dark)

    def roll_panel(self):
        g, s = self.game, self.game.state
        if self.edit or s['phase'] not in ('DRAW', 'REVEAL', 'SELECT', 'MOVE', 'REWARD', 'LOSE'): return
        detail = s.get('roll_detail')
        if not detail:
            self.text(686, 748, '이번 라운드 목표', GOLD)
            self.text(686, 713, f"{s['target']:,}점", INK, True)
            self.lines(686, 678, '말을 업어 점수를 키우고\n완주해서 정산하세요.', 16)
            return
        hand = g.hands[s['last_roll']]
        self.box(681, 536, 188, 228, (28, 35, 48))
        self.text(693, 746, f"{detail['turn']}턴 투척 결과", GOLD)
        distance = '뒤로 1칸' if hand['move'] < 0 else f"{detail.get('steps', hand['move'])}칸"
        if detail.get('stationary_fight'): distance = '제자리'
        elif detail.get('skipped'): distance = '이동 없음'
        self.text(693, 714, '낙' if detail.get('fall') else f"{hand['name']}  ·  {distance}", INK, True)
        age = time.monotonic() - self.roll_start
        for i, (uid, face) in enumerate(zip(detail['items'], detail['faces'])):
            x = 694 + i * 43
            t = max(0., min(1., (age - i * .025) / .18))
            y = 636 if self.reduced else 636 + round(7 * math.sin(math.pi * t))
            flat = face == 'flat'
            self.box(x, y, 31, 44, (210, 180, 128) if flat else (94, 69, 53))
            self.text(x + 8, y + 22, '배' if flat else '등', (35, 31, 31) if flat else INK)
            if g.sticks[g.item(uid)['type']].get('marked'):
                self.text(x, 621, '표시', GOLD)
        if detail.get('value'):
            pos = detail['arrival']
            dest = {None: '대기', 'J': '귀환', 'G': '관문', 'END': '완주'}.get(pos, pos)
            location = f"{dest} 제자리 교전" if detail.get('stationary_fight') else f"{dest} 도착"
            self.text(693, 598, f"말 {detail['group']} · {location}")
            value = detail['value']
            self.text(693, 575, f"{value['n']:,} × {value['m']:g} × {value['x']:.2f}", MUTED)
            self.text(693, 552, f"윷 성장 +{value['gain']:,}", GREEN)
            if value['poker']:
                self.text(693, 541, value['poker']['name'], GOLD)
        else:
            self.text(693, 598, detail.get('skipped', '이동 경로를 고르세요.'), MUTED)

    def metrics(self):
        s = self.game.state
        if s['phase'] in ('CHOICE', 'REWARD', 'TRAIT', 'PREP', 'SHOP'):
            self.text(275, 862, '윷토체스 pico2d · ' + self.game.row['id'], GOLD)
            self.text(560, 862, f"잔액 {s['coins']}냥", INK, True)
            self.text(850, 862, f"예상 이자 +{self.game.interest()}냥", GOLD)
            return
        live = sum(self.game.weight(g) for g in self.game.living()); t = time.monotonic() - self.metric_start
        anim = not self.reduced and 0 <= t < .6 and self.metric_after == live
        progress = t / .6 if anim else 1
        shown = round(self.metric_before + (live - self.metric_before) * progress) if anim else live
        settled = round(self.settled_before + (s['score'] - self.settled_before) * progress) if anim else s['score']
        event = self.score_event(); lift = shake = 0; color = GREEN
        if event:
            phase = (time.monotonic() - event['start']) / .6; wave = math.sin(phase * math.pi)
            color = RED if event['delta'] < 0 else GREEN
            lift = wave * (-6 if event['delta'] < 0 else 6)
            shake = math.sin(phase * math.pi * 4) * 3 if event['source'] == '전투' else 0
            x, width = (840, 425) if event.get('metric') == 'settled' else (550, 285)
            for inset in range(3): self.box(x + inset, 832 + inset, width - inset * 2, 55 - inset * 2, color, False)
            self.text(560, 838, event['source'] + ' ' + format(event['delta'], '+,'), color)
        self.text(275, 862, '윷토체스 pico2d · ' + self.game.row['id'], GOLD)
        live_event = event and event.get('metric', 'live') == 'live'
        settled_event = event and event.get('metric') == 'settled'
        self.text(560 + (shake if live_event else 0), 862 + (lift if live_event else 0), '보유 ' + format(shown, ','), color if live_event else GREEN, True)
        self.text(850 + (shake if settled_event else 0), 868 + (lift if settled_event else 0), '완주 ' + str(settled) + ' / 목표 ' + str(s['target']), color if settled_event else INK)
        self.text(850, 844, '투척 ' + str(s['tosses']) + ' / 교체 ' + str(s['swaps']) + ' / ' + str(s['coins']) + '냥 / 이자 ' + str(self.game.interest()))

    def draw_score_effect(self):
        event = self.score_event()
        if not self.effects or not event: return
        t = time.monotonic() - event['start']; delta = event['delta']
        power = 3 if abs(delta) >= 1000 else 2 if abs(delta) >= 100 else 1
        lift = math.sin(t / .6 * math.pi) * (-3 * power if delta < 0 else 3 * power)
        size = 50 + 30 * power * t / .6
        x = 1010 if event.get('metric') == 'settled' else 650
        self.sprite_frame('score', 'burst', x, 855 + lift, size, t / .6)

    def between_rounds(self):
        g, s = self.game, self.game.state
        phase = s['phase']
        self.box(275, 344, 588, 444, (24, 45, 47))
        if phase == 'REWARD':
            r = s['reward']
            self.text(300, 740, f"{g.row['id']} 완주 정산", GOLD, True)
            self.text(300, 678, f"{s['score']:,}점  /  목표 {s['target']:,}점", INK, True)
            self.text(300, 636, f"목표 초과  +{r['overflow']:,}점", GREEN)
            if s['roll_detail'] and s['roll_detail'].get('arrival') == 'END':
                self.text(490, 636, f"말 {s['roll_detail']['group']} 완주", INK)
            for i, (name, key) in enumerate([('기본 보상', 'base'), ('남은 투척', 'remaining'), ('이자', 'interest'), ('초과 점수 보너스', 'bonus')]):
                y = 577 - i * 36
                self.text(300, y, name); self.text(665, y, f"+{r[key]}냥", GOLD)
            self.text(300, 400, f"받을 금액  {r['total']}냥     ·     잔액 {s['coins']} → {s['coins'] + r['total']}냥", GOLD, True)
        elif phase == 'CHOICE':
            self.text(300, 740, f"보상 +{s['reward']['total']}냥 수령", GOLD, True)
            self.text(300, 683, f"현재 {s['coins']}냥", INK, True)
            self.text(300, 616, '상점에서 윷을 사거나, 상점을 건너뛰어 추가 이자를 받으세요.')
        elif phase == 'TRAIT':
            self.text(300, 740, f"{g.row['id']} 리스크 선택", GOLD, True)
            self.text(300, 675, '오른쪽 세 조건 중 하나를 고르세요.')
            self.text(300, 626, '선택한 목표 점수와 보상 배율은 이번 라운드에 적용됩니다.', MUTED)
        else:
            self.text(300, 740, '다음 출전 덱' if phase == 'SHOP' else g.row['id'] + ' 출전 준비', GOLD, True)
            self.text(300, 676, f"출전 {len(s['deck'])} / {s['capacity']}장     ·     보유 {len(s['collection'])}장", INK, True)
            self.text(300, 620, '아래 [출전] 윷을 눌러 빼고 [보관] 윷을 눌러 넣으세요.')
            self.text(300, 580, f"최소 {g.rules['minDeckSize']}장이 필요합니다.", MUTED)
            if phase == 'SHOP':
                offer = next((o for o in s['shop'] if o['kind'] == 'stick'), None)
                if offer:
                    stick = g.product(offer)
                    self.text(300, 500, f"{stick['name']}   ·   배 {stick['pFlat']:.0%}   ·   기본점수 +{stick['chips']}", GOLD)
                    self.lines(300, 465, stick['effect'], 36)
                    uid = offer.get('uid')
                    slot = next((i for i, item in enumerate(s['collection']) if item['uid'] == uid), None)
                    if slot is not None:
                        self.text(300, 400, f"구매한 윷   #{uid}   ·   보유함 {slot // 8 + 1}쪽", GREEN)
            if phase == 'PREP':
                self.text(300, 482, f"{s['risk']['name']}   ·   목표 {s['target']:,}점", GOLD)

    def render(self):
        if self.metric_round != self.game.state['round']: self.reset_score_feedback()
        self.buttons = []; self.hover_path = None
        self.p.clear_canvas(); self.box(0, 0, W, H, (24, 28, 36))
        now = time.monotonic()
        if self.splash:
            if self.splash == 'loading':
                self.tick_loading(now)
            if self.splash:
                self.draw_splash()
                self.present()
                return
        self.tick_motion(now)
        if self.testing and not self.action and not self.throw_until:
            self.tester_sidebar()
        else:
            self.sidebar()
        if not self.action and not self.throw_until:
            self.right_panel()
        between = self.game.state['phase'] in ('REWARD', 'CHOICE', 'TRAIT', 'PREP', 'SHOP') and not self.edit
        layers = visible_layers(snapshot_layers(self.game, self.hover_path), self.layers)
        if 'fx' in layers and not between: self.draw_score_effect()
        if 'ui' in layers:
            self.metrics()
            if not self.action:
                self.hand_panel()
            if between:
                self.between_rounds()
            else:
                if not self.throw_until and not self.action and not self.game.state.get('rolled'):
                    self.roll_panel()
                feedback = ' / '.join(r['source'] + ' ' + format(r['delta'], '+,') for r in self.game.state['feedback'])
                self.text(275, 25, feedback[:80], GOLD)
        if not between:
            self.draw_board(layers)
            self.draw_action()
            self.text(15, 12, self.message[:95], MUTED)
        if self.diagnostics:
            self.text(275, 805, '진단: rng=' + str(self.game.state['rng']) + ' rev=' + str(self.game.state['revision']) + ' turn=' + str(self.game.state['turn']), MUTED)
        self.present()

    def present(self):
        view = (self.splash, self.game.state['phase'], self.edit, self.shop_services,
                self.action_fx['type'] if self.action_fx else None)
        if view != self.focus_view:
            self.key_focus = None
            self.focus_view = view
        if self.key_focus is not None and self.key_focus < len(self.buttons):
            x, y, w, h, _ = self.buttons[self.key_focus]
            self.box(x - 1, y - 1, w + 2, h + 2, GOLD, False)
        self.p.update_canvas()

    def activate(self, callback):
        self.buttons.clear()
        self.key_focus = None
        callback()

    def handle_key(self, key):
        p, game = self.p, self.game
        state = game.state
        index = key - ord('1') if ord('1') <= key <= ord('8') else None
        confirm = key in (p.SDLK_RETURN, p.SDLK_SPACE)
        fx = self.action_fx
        wager_open = fx and fx['type'] == 'wager'
        if key == p.SDLK_ESCAPE:
            self.key_focus = None
            if wager_open:
                self.choose_wager()
            elif self.splash == 'loading' and self.load_error and not self.testing:
                self.splash = 'deck'
            elif self.splash == 'deck':
                self.splash = 'title'
            else:
                # An empty route suppresses hover until the pointer moves again.
                self.key_route = '' if not self.splash and state['phase'] == 'MOVE' else None
                self.hover_path = None
            return
        if (self.action and not wager_open) or self.throw_until:
            return
        if wager_open and key == p.SDLK_SPACE:
            self.activate(self.choose_wager)
            return
        if key == p.SDLK_TAB and self.buttons:
            self.key_focus = 0 if self.key_focus is None else (self.key_focus + 1) % len(self.buttons)
            return
        if confirm and self.key_focus is not None and self.key_focus < len(self.buttons):
            self.activate(self.buttons[self.key_focus][4])
            return
        if wager_open:
            if index is not None and index < len(fx['coins']):
                self.choose_wager(fx['coins'][index])
            elif confirm:
                self.choose_wager()
            return
        if self.splash == 'title' and confirm:
            self.splash = 'deck'
        elif self.splash == 'deck':
            if index is not None and index < len(self.starter_page()):
                self.pick_starter(self.starter_page()[index]['id'])
            elif key in (p.SDLK_PAGEUP, p.SDLK_PAGEDOWN):
                self.change_deck_page(-1 if key == p.SDLK_PAGEUP else 1)
        elif self.splash == 'loading' and self.load_error and confirm:
            self.begin_loading()
        elif key == p.SDLK_F5 and self.testing:
            self.save()
        elif not self.splash and not self.edit:
            phase = state['phase']
            if phase == 'TRAIT' and index is not None and index < len(state['risk_offers']):
                self.choose_risk(state['risk_offers'][index])
            elif phase == 'CHOICE' and (confirm or index in (0, 1)):
                game.advance_round(True) if index == 1 else game.enter_shop()
            elif phase == 'MOVE':
                options = game.route_options()
                if index is not None and index < len(options):
                    self.key_route = options[index]
                elif confirm and self.key_route in options:
                    self.move(self.key_route)
            elif phase == 'SELECT' and index is not None and index < len(state['hand']):
                game.select(state['hand'][index])
            elif key == p.SDLK_r:
                game.swap()
            elif confirm:
                self.primary()

    def run(self):
        import pico2d as p
        self.p = p; p.open_canvas(W, H, sync=True)
        try:
            path = self.find_font(); self.font = p.load_font(path, 14); self.large = p.load_font(path, 23)
            if self.testing:
                self.begin_loading()
            else:
                for key in ('coin', 'joker', 'deck', 'pawn'):
                    try:
                        self.load_art(key)
                    except (OSError, RuntimeError):
                        break
            running = True
            while running:
                input_used = False
                for event in p.get_events():
                    if event.type == p.SDL_QUIT:
                        running = False
                    elif event.type == p.SDL_MOUSEMOTION:
                        self.mouse = (event.x, H - 1 - event.y)
                        self.key_route = None
                    elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == 1 and not input_used:
                        self.mouse = (event.x, H - 1 - event.y)
                        hit = next((b for b in self.buttons if b[0] <= self.mouse[0] <= b[0] + b[2] and b[1] <= self.mouse[1] <= b[1] + b[3]), None)
                        try:
                            if hit:
                                input_used = True
                                self.activate(hit[4])
                            elif self.edit and not self.splash:
                                nearest = min(self.game.board['nodes'], key=lambda n: math.dist(self.xy(n['id']), self.mouse))
                                if math.dist(self.xy(nearest['id']), self.mouse) <= 24:
                                    input_used = True
                                    self.teleport(nearest['id'])
                        except (ValueError, KeyError) as error:
                            self.message = str(error)
                    elif event.type == p.SDL_KEYDOWN and not input_used:
                        input_used = True
                        try:
                            self.handle_key(event.key)
                        except (ValueError, KeyError) as error:
                            self.message = str(error)
                self.render(); p.delay(.01)
        finally: p.close_canvas()
