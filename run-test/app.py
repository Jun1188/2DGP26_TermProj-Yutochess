"""pico2d scene runner. SDL is imported only when App.run() is called."""
from collections import OrderedDict
from pathlib import Path
import math
import os
import time
import json
from engine import Game, ROOT, SHARED
from view_model import FrameViewModel, LAYER_NAMES, snapshot_layers, visible_layers

W, H = 1280, 900
DEAL_FLIGHT, DEAL_STAGGER = .38, .065
INK, MUTED, GOLD, RED, GREEN = (246, 248, 253), (190, 205, 228), (250, 207, 127), (255, 151, 143), (125, 227, 199)
NAVY, PANEL, EDGE = (23, 35, 58), (36, 52, 79), (89, 112, 146)
BLUE, CORAL, DARK_INK = (106, 174, 255), (255, 151, 143), (17, 35, 46)
PIXEL_ASSETS = SHARED / 'assets' / 'pixel'

# Optional Meshy-generated v2 assets are preferred when present on disk; originals remain intact for fallback/HTML parity.
_UI_V2_PREFERRED = {
    'ui-bg-main.png': 'ui-bg-main-v2.png',
    'ui-bg-title.png': 'ui-bg-menu-v2.png',
    'ui-bg-round.png': 'ui-bg-menu-v2.png',
    'ui-bg-shop.png': 'ui-bg-menu-v2.png',
    'ui-panel-frame.png': 'ui-panel-frame-v2.png',
    'ui-card-surface.png': 'ui-card-surface-v2.png',
    'ui-yut-card.png': 'ui-yut-card-v2.png',
    'ui-btn-primary.png': 'ui-btn-primary-v2.png',
    'ui-btn-secondary.png': 'ui-btn-secondary-v2.png',
    'ui-btn-disabled.png': 'ui-btn-disabled-v2.png',
    'ui-hud-plaque.png': 'ui-hud-plaque-v2.png',
    'ui-hud-score-plaque.png': 'ui-hud-plaque-v2.png',
    'ui-hud-goal-plaque.png': 'ui-hud-plaque-v2.png',
    'ui-board-frame.png': 'ui-board-frame-v2.png',
    'ui-score-blue.png': 'ui-score-blue-v2.png',
    'ui-score-red.png': 'ui-score-red-v2.png',
    'flame-box-blue-1.png': 'flame-full-blue-1-v2.png',
    'flame-box-blue-2.png': 'flame-full-blue-2-v2.png',
    'flame-box-blue-3.png': 'flame-full-blue-3-v2.png',
    'flame-box-red-1.png': 'flame-full-red-1-v2.png',
    'flame-box-red-2.png': 'flame-full-red-2-v2.png',
    'flame-box-red-3.png': 'flame-full-red-3-v2.png',
    'fx-aura-ally.png': 'fx-aura-ally-v2.png',
    'fx-aura-enemy.png': 'fx-aura-enemy-v2.png',
    'fx-aura-special.png': 'fx-aura-special-v2.png',
    'fx-dest-ring.png': 'fx-dest-ring-v2.png',
    'fx-aura-stack.png': 'fx-aura-stack-v2.png',
    'fx-combat-clash.png': 'fx-combat-clash-v2.png',
    'fx-finish-settle.png': 'fx-finish-settle-v2.png',
}

class App:
    def __init__(self, seed=20261109, font=None, data=None):
        self.game = Game(data=data, seed=seed)
        self.testing = False
        self.font_path = font
        self.diagnostics = False
        self.splash = 'title'
        self.details = False
        self.developer = False
        self.play_context = None
        self.play_pane = ''
        self.play_index = self.wager_index = 0
        self.managed_item = self.shop_target = 0
        self.selection_fx = None
        self.notice_text = ''
        self.notice_until = 0
        self.deck_reveal_started = None
        self.deck_summary_open = False
        self.inspect_coin = None
        self.battle_view = None
        self.fresh_reveal = (set(), 0.0)
        self.card_hitboxes = []
        self.card_click = None
        self.inspect_started = 0.0
        self.opening_cue_until = 0
        self.load_error = ''
        self.loaded_art = {}
        self.loading_bar = 0
        self.loading_tick = 0
        self.starter = None
        self.deck_page = 0
        self.map_overview = True
        self.card_back = None
        self.ui_art = {}
        self.vm = FrameViewModel()
        self._text_cache = OrderedDict()
        self._board_geom_cache = None
        self.slot_hand_id = 'geol'
        self.slot_prev_n = self.slot_prev_eff = None
        self.blue_surge_at = self.red_surge_at = 0.0
        self.fuse_stick_target = self.fuse_stick_mat = 0
        self.fuse_piece_target, self.fuse_piece_mat = 0, 1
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
        self.show_recommendations = True
        self.help_return = ''
        self.metric_start = 0; self.sprite = None; self.reset_score_feedback()

    @property
    def compact(self):
        return not self.testing and not self.edit and not self.developer

    def pane(self, mode=''):
        self.play_pane = mode
        self.play_index = 0

    def open_hands_help(self, return_to=''):
        self.help_return = return_to
        self.pane('hands')

    def toggle_recommendations(self):
        self.show_recommendations = not self.show_recommendations
        self.announce('숫자 족보 추천 표시 ' + ('켜짐' if self.show_recommendations else '꺼짐 (조합·확률은 유지)'))

    def step_back_pane(self):
        parent = {
            'shop-item': 'shop-inventory',
            'shop-fuse-stick': 'shop-fuse-hub',
            'shop-fuse-piece': 'shop-fuse-hub',
            'shop-inventory': 'shop-tree',
            'shop-remove': 'shop-tree',
            'shop-fuse-hub': 'shop-tree',
            'shop-pieces': 'shop-tree',
            'shop-traits': 'shop-tree',
            'shop-tree': '',
            'shop-target': '',
            'sources': 'points',
            'hands': self.help_return,
            'points': self.help_return,
        }.get(self.play_pane, '')
        self.pane(parent)

    def announce(self, text):
        self.notice_text = text
        self.notice_until = time.monotonic() + 2.6

    def coin_art(self, coin):
        return coin.get('sprite', 'joker' if coin['rank'] is None else 'coin')

    def draw_motion(self):
        m = self.motion_config
        return (
            float(m.get('drawMs', DEAL_FLIGHT * 1000)),
            float(m.get('drawStaggerMs', DEAL_STAGGER * 1000)),
            float(m.get('drawArcPx', 24)),
            float(m.get('drawAngleDeg', -8)),
        )

    def sprite_frame(self, key, clip, x, y, size=48, progress=0.0, angle=0.0):
        spec = self.game.data['presentation']['sprites']
        entry = spec['objects'].get(key)
        if not entry or key not in self.loaded_art:
            return False
        image = self.loaded_art[key]
        cell = spec['cell']
        frames = entry['clips'].get(clip) or next(iter(entry['clips'].values()))
        frame = min(frames['frames'] - 1, max(0, int(progress * frames['frames'])))
        if angle and hasattr(image, 'clip_composite_draw'):
            image.clip_composite_draw(frame * cell, image.h - cell * (frames['row'] + 1), cell, cell,
                                      math.radians(angle), '', round(x), round(y), round(size), round(size))
        else:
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

    def load_ui_asset(self, filename):
        if filename in self.ui_art:
            return self.ui_art[filename]
        if not getattr(self, 'p', None):
            return None
        preferred = _UI_V2_PREFERRED.get(filename)
        names = (preferred, filename) if preferred else (filename,)
        paths = (PIXEL_ASSETS / filename,) + tuple(
            directory / name for name in names for directory in (ROOT / 'assets', SHARED / 'assets')
        )
        for path in paths:
            if path.is_file():
                try:
                    image = self.p.load_image(str(path))
                    self.ui_art[filename] = image
                    return image
                except (OSError, RuntimeError):
                    pass
        self.ui_art[filename] = None
        return None

    def load_card_back(self):
        if self.card_back is not None or not getattr(self, 'p', None):
            return self.card_back
        self.card_back = self.load_ui_asset('yut-card-back.png')
        return self.card_back

    def draw_deck_cover(self, x, y, w, h, clickable=False, count=0):
        hot = clickable and x <= self.mouse[0] <= x + w and y - 22 <= self.mouse[1] <= y + h
        for offset in (6, 3):
            self.box(x + offset, y - offset, w, h, (35, 52, 50))
            self.box(x + offset, y - offset, w, h, (132, 118, 86), False)
        image = self.load_card_back()
        if image is not None and hasattr(image, 'draw'):
            self.box(x, y, w, h, (25, 42, 42))
            image.draw(round(x + w / 2), round(y + h / 2), round(w), round(h))
        else:
            self.box(x, y, w, h, (47, 67, 65))
            self.sprite_frame('deck', 'idle', x + w // 2, y + h // 2, min(w, h) - 10)
        border = GOLD if (clickable or hot) else (155, 138, 98)
        self.box(x, y, w, h, border, False)
        if hot:
            self.box(x - 1, y - 1, w + 2, h + 2, GOLD, False)
        self.text_center(x + w / 2, y - 14, ('뽑기' if clickable else '윷 덱') + f' · {count}장', GOLD if clickable else INK, bold=clickable, max_w=w + 24)
        if clickable:
            self.buttons.append((x, y - 22, w + 6, h + 22, self.primary))

    def toggle_map(self):
        self.map_overview = not self.map_overview

    def label_pos(self, pos):
        fixed = {None: '출발 대기', '0': '출발', 'J': '귀환', 'C': '중앙 C', 'G': '완주 관문', 'END': '완주', 'back': '직전 칸'}
        if pos in fixed:
            return fixed[pos]
        text = str(pos)
        if text.startswith('h') and text[1:].isdigit():
            return f'가로 다리 {text[1:]}'
        if text.startswith('v') and text[1:].isdigit():
            return f'세로 다리 {text[1:]}'
        if text.startswith('a') and text[1:].isdigit():
            return f'지름길 A{text[1:]}'
        if text.startswith('b') and text[1:].isdigit():
            return f'지름길 B{text[1:]}'
        if text.startswith('e') and text[1:].isdigit():
            return f"빠른길 {text[1:]}" + (' · 감점' if text == 'e1' else '')
        if text.startswith('w') and text[1:].isdigit():
            return f"우회길 {text[1:]}"
        if text.startswith('x') and text[1:].isdigit():
            return f'확장 {text[1:]}'
        if text.isdigit():
            return f'외곽 {text}번'
        return f'{text}번'

    def adjust_difficulty(self, key=None, delta=0.0):
        if key is None:
            self.game.set_difficulty(enemyHpScale=1.0, enemyAttackScale=1.0, targetScale=1.0, rewardScale=1.0)
            self.message = '전역 난이도 배율 1.0× 초기화'
            return
        cur = self.game.difficulty().get(key, 1.0)
        res = self.game.set_difficulty(**{key: round(cur + delta, 2)})
        self.message = f'난이도 {key} = {res[key]:.1f}×'

    def pick_destination(self, dest):
        if self.key_route == dest:
            self.move(dest)
        else:
            self.key_route = dest

    def adjust_move_limit(self, index, delta):
        if self.game.set_move_limit(index, delta):
            lim = self.game.move_limit(self.game.state['templates'][index])
            if self.compact:
                self.announce(f"말 {'ABCD'[index]} 이동 상한 {lim}칸 · 다음 라운드 적용")

    def begin_loading(self):
        self.splash = 'loading'
        self.loading_tick = time.monotonic()
        self.loading_bar = 0
        self.load_error = ''

    def pick_starter(self, starter):
        self.starter = starter
        self.map_overview = True
        self.deck_reveal_started = self.inspect_coin = self.battle_view = None
        self.notice_until = self.opening_cue_until = 0
        self.message = ''
        self.begin_loading()

    def starter_page(self):
        start = self.deck_page * 3
        return self.game.data['starterDecks'][start:start + 3]

    def draw_splash(self):
        if self.splash == 'title':
            if not self.draw_ui_img('title-board.png', 568, 132, 700, 616):
                self.draw_ui_img('title-crest.png', 746, 300, 300, 300)
            self._draw_text_raw(self.wordmark, 104, 592, '윷토체스', INK)
            self.box(106, 530, 66, 4, GREEN)
            self.box(178, 530, 18, 4, BLUE)
            self.text(106, 482, '윷패를 조합해 말을 키우고', INK, big=True, max_w=440)
            self.text(106, 437, '완주로 점수를 확정하세요.', INK, big=True, max_w=440)
            self.button(106, 310, 300, 62, '게임 시작 [Enter]', lambda: setattr(self, 'splash', 'deck'), primary=True)
            motion = '켜짐' if self.reduced else '꺼짐'
            self.button(106, 242, 210, 40, '동작 줄이기 · ' + motion, self.toggle_motion)
            return
        if self.splash == 'deck' and self.compact:
            decks = self.game.data['starterDecks']
            pages = max(1, (len(decks) + 2) // 3)
            page = self.play_index % pages
            visible = decks[page * 3:page * 3 + 3]
            self.panel_box(48, 204, 1184, 624, (14, 27, 29), (138, 120, 82), (46, 74, 68))
            title = '출전 덱 선택' + (f'  ({page + 1}/{pages})' if pages > 1 else '')
            self.text(84, 788, title, (252, 242, 218), big=True)
            self.text_right(1196, 788, '숫자 1~3 또는 클릭으로 시작 덱을 고르세요.', MUTED, max_w=520)
            self.box(84, 760, 1112, 1, (64, 96, 86))
            accents = [(94, 196, 158), (104, 184, 232), (240, 190, 86)]
            for idx, deck in enumerate(visible):
                i = page * 3 + idx
                x = 84 + idx * 376
                accent = accents[i % 3]
                hot = x <= self.mouse[0] <= x + 360 and 302 <= self.mouse[1] <= 736
                self.box(x + 4, 297, 360, 434, (7, 14, 15))
                if not self.draw_ui_img('ui-card-surface.png', x, 302, 360, 434):
                    self.box(x, 302, 360, 434, (25, 46, 46))
                    self.box(x, 302, 360, 434, accent if hot else (92, 118, 112), False)
                if hot:
                    self.box(x + 2, 304, 356, 430, accent, False)
                # Clean archetype header band without redundant nested boxes
                self.box(x + 14, 684, 332, 38, (14, 28, 30))
                self.box(x + 14, 684, 332, 2, accent)
                self.text(x + 24, 703, deck.get('style', deck['theme']), accent, bold=True)
                self.text_right(x + 336, 703, f"{idx + 1}. {deck['name']}", (252, 242, 218), bold=True, max_w=230)
                # Unboxed emblem directly over quiet card surface
                self.sprite_frame(('coin1', 'feather', 'anvil')[i % 3], 'front', x + 180, 628, 80)
                # Signature trait highlight strip (wrapped cleanly — never clipped)
                trait = self.game.traits.get(deck['trait'], {})
                if not self.draw_ui_img('ui-banner-gain.png', x + 16, 476, 328, 98):
                    self.box(x + 16, 476, 328, 98, (12, 26, 28))
                    self.box(x + 16, 476, 4, 98, accent)
                self.text(x + 32, 552, '고유 특성 · ' + trait.get('name', deck['theme']), (148, 250, 200), bold=True, max_w=300)
                self.lines(x + 32, 524, deck.get('summary', deck['modifier']), color=(238, 252, 244), max_w=296, line_h=22, bold=True)
                # 3-stat numeric strip or full deck breakdown
                if self.play_pane == 'deck-detail':
                    detail = ' · '.join(f"{self.game.sticks[key]['name']}×{count}" for key, count in deck['sticks'].items() if count)
                    self.box(x + 16, 386, 328, 80, (11, 22, 24))
                    self.lines(x + 26, 446, detail, color=INK, max_w=308, line_h=22, small=True)
                else:
                    stats = [(f"{self.game.rules['deckSize']}장", '기본 윷', INK),
                             (f"{deck['sticks'].get('joker', 0)}장", '조커', INK),
                             (f"{deck['coins']}냥", '시작 재화', GOLD)]
                    for sidx, (val, lbl, col) in enumerate(stats):
                        sx = x + 16 + sidx * 111
                        self.box(sx, 396, 105, 64, (12, 24, 26))
                        self.box(sx, 396, 105, 64, (62, 86, 82), False)
                        self.text_center(sx + 52, 438, val, col, big=True, max_w=96)
                        self.text_center(sx + 52, 410, lbl, MUTED, small=True, max_w=96)
                self.button(x + 16, 322, 328, 52, f"{idx + 1}  이 덱으로 출발", lambda key=deck['id']: self.pick_starter(key), primary=True)
            actions = [('구성 닫기' if self.play_pane == 'deck-detail' else '덱 구성 보기',
                        lambda: self.toggle_pane('deck-detail'), True)]
            if pages > 1:
                actions.append(('다음 덱 목록', lambda: self.cycle_index(pages), True))
            actions.append(('타이틀로', lambda: setattr(self, 'splash', 'title'), True))
            self.quick_actions(actions, y=228, width=216)
            return
        if self.splash == 'deck':
            self.text(174, 660, '시작 덱 선택', GOLD, True)
            for i, deck in enumerate(self.starter_page()):
                x = 174 + i * 316
                self.box(x, 442, 292, 172, (48, 42, 42))
                self.sprite_frame(('coin', 'joker', 'deck')[i], 'front', x + 146, 578, 48)
                self.button(x + 16, 467, 260, 50, f"{i + 1}  {deck['name']}", lambda key=deck['id']: self.pick_starter(key))
                self.text(x + 20, 537, f"{deck['theme']} · {deck['coins']}냥 · {self.game.rules['deckSize']}장", GOLD, max_w=252)
                if self.details:
                    self.lines(x + 16, 455, deck['modifier'], max_w=260, line_h=22)
            self.button(174, 346, 142, 36, '세부사항', lambda: setattr(self, 'details', not self.details))
            self.button(324, 346, 142, 36, '뒤로', lambda: setattr(self, 'splash', 'title'))
            total = len(self.game.data['starterDecks'])
            if total > 3:
                self.button(790, 346, 132, 36, '이전 덱 [PgUp]', lambda: self.change_deck_page(-1), self.deck_page > 0)
                self.button(930, 346, 132, 36, '다음 덱 [PgDn]', lambda: self.change_deck_page(1), (self.deck_page + 1) * 3 < total)
            return
        self.panel_box(390, 340, 500, 230, (17, 34, 34), GOLD, (68, 102, 94))
        self.text_center(640, 524, '보드 준비 중', GOLD, big=True)
        self.box(440, 466, 400, 18, (40, 52, 50))
        self.box(440, 466, 400, 18, (96, 126, 114), False)
        if self.loading_bar:
            self.box(442, 468, max(2, round(396 * self.loading_bar)), 14, GOLD)
        if self.load_error:
            self.lines(440, 438, self.load_error, color=RED, max_w=400, line_h=22)
            self.button(440, 362, 190, 38, '다시 시도  [Enter]', self.begin_loading, primary=True)
            if not self.testing:
                self.button(650, 362, 190, 38, '덱 선택으로  [Esc]', lambda: setattr(self, 'splash', 'deck'))
        else:
            self.text_center(640, 434, f"{self.loading_bar:.0%}", INK, bold=True)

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
            self.load_card_back()
            if not self.testing:
                self.game.start(starter=self.starter, prepare=True, select_rounds=True)
            self.splash = None
            self.reset_score_feedback()

    def change_deck_page(self, offset):
        end = (len(self.game.data['starterDecks']) - 1) // 3
        self.deck_page = min(end, max(0, self.deck_page + offset))

    def choose_risk(self, risk):
        if self.game.set_risk(risk) and self.game.start_round():
            self.reset_score_feedback()
            self.map_overview = True
            self.deck_reveal_started = time.monotonic()
            self.deck_summary_open = False

    def continue_round(self):
        self.deck_reveal_started = None
        if self.game.state['round'] == 0 and self.game.data['onboarding'].get('opening'):
            self.opening_cue_until = time.monotonic() + 2.2

    _GLYPH_MAP = str.maketrans({
        '−': '-', '✓': '[완료]', '⚔': '[교전]', '↻': '[다시]',
        '›': '>', '▲': '+', '▼': '-', '●': '·', '•': '·', '◀': '<', '▶': '>',
        '…': '...', '—': '-', '–': '-',
    })

    def find_font(self):
        win_fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
        local_fonts = Path(os.environ.get('LOCALAPPDATA', '')) / 'Microsoft' / 'Windows' / 'Fonts'
        if self.font_path:
            custom = Path(self.font_path)
            if not custom.is_file():
                raise RuntimeError(f'지정한 한글 TTF를 찾을 수 없습니다: {self.font_path}')
            stem = custom.stem
            parent = custom.parent
            sibling_bolds = [
                parent / (stem.replace('-Regular', '-Bold').replace('-Medium', '-Bold') + custom.suffix),
                parent / (stem + 'bd' + custom.suffix),
                parent / (stem + '-Bold' + custom.suffix),
                parent / (stem + 'Bold' + custom.suffix),
            ]
            bold = next((str(p) for p in sibling_bolds if p != custom and p.is_file()), str(custom))
            return str(custom), bold
        # Same-family (regular, bold) pairs so headings, body, HUD, and tester share one typeface family.
        family_pairs = [
            (ROOT / 'assets' / 'Pretendard-Medium.ttf', ROOT / 'assets' / 'Pretendard-Bold.ttf'),
            (ROOT / 'assets' / 'Pretendard-Regular.ttf', ROOT / 'assets' / 'Pretendard-Bold.ttf'),
            (ROOT / 'assets' / 'font.ttf', ROOT / 'assets' / 'font-bold.ttf'),
            (local_fonts / 'Pretendard-Medium.ttf', local_fonts / 'Pretendard-Bold.ttf'),
            (local_fonts / 'Pretendard-Regular.ttf', local_fonts / 'Pretendard-Bold.ttf'),
            (win_fonts / 'Pretendard-Medium.ttf', win_fonts / 'Pretendard-Bold.ttf'),
            (win_fonts / 'malgun.ttf', win_fonts / 'malgunbd.ttf'),
            (win_fonts / 'NanumGothic.ttf', win_fonts / 'NanumGothicBold.ttf'),
            (Path('/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc'), Path('/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc')),
            (Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'), Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc')),
        ]
        for reg_p, bold_p in family_pairs:
            if reg_p.is_file():
                return str(reg_p), str(bold_p) if bold_p.is_file() else str(reg_p)
        raise RuntimeError('한글 TTF가 필요합니다. --font 경로를 지정하거나 assets/font.ttf를 넣으세요.')

    def _build_glyph_map(self, font):
        table = dict(self._GLYPH_MAP)
        try:
            from sdl2 import sdlttf
            if hasattr(sdlttf, 'TTF_GlyphIsProvided'):
                for ch, fallback in (('→', '->'), ('←', '<-'), ('★', '*'), ('×', 'x'), ('·', '/'), ('°', 'deg'), ('±', '+/-')):
                    if not sdlttf.TTF_GlyphIsProvided(font.font, ord(ch)):
                        table[ord(ch)] = fallback
        except Exception:
            pass
        self._active_glyph_map = table

    def _sanitize_text(self, value):
        table = getattr(self, '_active_glyph_map', None) or self._GLYPH_MAP
        return str(value).translate(table)

    def _get_font(self, big=False, bold=False, small=False, hero=False):
        if hero and getattr(self, 'hero', None):
            return self.hero
        if big:
            return self.large
        if small and getattr(self, 'small', None):
            return self.small
        return (getattr(self, 'bold', None) or self.font) if bold else self.font

    def _cached_text_image(self, font, txt, color, shadow=True):
        use_shadow = shadow and (color[0] + color[1] + color[2] > 260)
        key = (id(font), txt, color, use_shadow)
        cache = self._text_cache
        entry = cache.get(key)
        if entry is not None:
            cache.move_to_end(key)
            return entry
        try:
            import ctypes
            from pico2d import pico2d as canvas
            import sdl2
            fg_col = canvas.SDL_Color(color[0], color[1], color[2])
            fg_surf = canvas.TTF_RenderUTF8_Blended(font.font, txt.encode('utf-8'), fg_col)
            if fg_surf:
                if use_shadow:
                    sh_col = canvas.SDL_Color(6, 10, 12)
                    sh_surf = canvas.TTF_RenderUTF8_Blended(font.font, txt.encode('utf-8'), sh_col)
                    if sh_surf:
                        w_s = fg_surf.contents.w + 2
                        h_s = fg_surf.contents.h + 2
                        comp = sdl2.SDL_CreateRGBSurfaceWithFormat(0, w_s, h_s, 32, sdl2.SDL_PIXELFORMAT_RGBA32)
                        if comp:
                            sdl2.SDL_SetSurfaceBlendMode(sh_surf, sdl2.SDL_BLENDMODE_BLEND)
                            sdl2.SDL_SetSurfaceBlendMode(fg_surf, sdl2.SDL_BLENDMODE_BLEND)
                            dst_sh = sdl2.SDL_Rect(1, 2, sh_surf.contents.w, sh_surf.contents.h)
                            dst_fg = sdl2.SDL_Rect(0, 0, fg_surf.contents.w, fg_surf.contents.h)
                            sdl2.SDL_BlitSurface(sh_surf, None, comp, ctypes.byref(dst_sh))
                            sdl2.SDL_BlitSurface(fg_surf, None, comp, ctypes.byref(dst_fg))
                            canvas.SDL_FreeSurface(sh_surf)
                            canvas.SDL_FreeSurface(fg_surf)
                            fg_surf = comp
                        else:
                            canvas.SDL_FreeSurface(sh_surf)
                texture = canvas.SDL_CreateTextureFromSurface(canvas.renderer, fg_surf)
                canvas.SDL_FreeSurface(fg_surf)
                if texture:
                    img = canvas.Image(texture)
                    entry = (img, img.w, img.h)
                    cache[key] = entry
                    if len(cache) > 512:
                        cache.popitem(last=False)
                    return entry
        except Exception:
            pass
        return None

    def _draw_text_raw(self, font, x, y, txt, color):
        if not txt:
            return
        entry = self._cached_text_image(font, txt, color)
        if entry is not None:
            img, w_px, _ = entry
            img.draw(round(x + w_px / 2), round(y))
        else:
            font.draw(round(x), round(y), txt, color)

    def _text_size(self, value, big=False, bold=False, small=False, hero=False):
        txt = self._sanitize_text(value)
        font = self._get_font(big, bold, small, hero)
        cache = getattr(self, '_text_measure_cache', None)
        if cache is None:
            cache = self._text_measure_cache = {}
        key = (id(font), txt)
        if key in cache:
            return cache[key]
        w_px = h_px = 0
        try:
            import ctypes
            from sdl2 import sdlttf
            cw, ch = ctypes.c_int(0), ctypes.c_int(0)
            if sdlttf.TTF_SizeUTF8(font.font, txt.encode('utf-8'), ctypes.byref(cw), ctypes.byref(ch)) == 0:
                w_px, h_px = cw.value, ch.value
        except Exception:
            pass
        if w_px <= 0:
            unit = 18.0 if hero else 14.5 if big else 8.0 if small else 9.8
            w_px = round(sum(unit * (1.55 if ord(c) > 127 else 0.72) for c in txt))
            h_px = 32 if hero else 26 if big else 15 if small else 18
        if len(cache) > 4096:
            cache.clear()
        cache[key] = (w_px, h_px)
        return w_px, h_px

    def _fit_text(self, value, max_w, big=False, bold=False, small=False, hero=False):
        txt = self._sanitize_text(value)
        if max_w <= 12 or self._text_size(txt, big, bold, small, hero)[0] <= max_w:
            return txt
        lo, hi = 1, len(txt)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self._text_size(txt[:mid] + '..', big, bold, small, hero)[0] <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return txt[:max(1, lo)] + '..'

    def text(self, x, y, value, color=INK, big=False, bold=False, small=False, hero=False, max_w=None):
        txt = self._fit_text(value, max_w, big, bold, small, hero) if max_w else self._sanitize_text(value)
        self._draw_text_raw(self._get_font(big, bold, small, hero), x, y, txt, color)

    def text_center(self, cx, cy, value, color=INK, big=False, bold=False, max_w=None, small=False, hero=False):
        txt = self._fit_text(value, max_w, big, bold, small, hero) if max_w else self._sanitize_text(value)
        tw, _ = self._text_size(txt, big, bold, small, hero)
        self._draw_text_raw(self._get_font(big, bold, small, hero), cx - tw / 2, cy, txt, color)

    def text_right(self, rx, cy, value, color=INK, big=False, bold=False, max_w=None, small=False, hero=False):
        txt = self._fit_text(value, max_w, big, bold, small, hero) if max_w else self._sanitize_text(value)
        tw, _ = self._text_size(txt, big, bold, small, hero)
        self._draw_text_raw(self._get_font(big, bold, small, hero), rx - tw, cy, txt, color)

    def text_in_box(self, x, y, w, h, value, color=INK, big=False, bold=False, pad=10, small=False, hero=False):
        self.text_center(x + w / 2, y + h / 2, value, color, big=big, bold=bold, max_w=max(16, w - pad * 2), small=small, hero=hero)

    def draw_ui_img(self, filename, x, y, w, h):
        img = self.load_ui_asset(filename)
        if img is not None and hasattr(img, 'draw'):
            img.draw(round(x + w / 2), round(y + h / 2), round(w), round(h))
            return True
        return False

    def box(self, x, y, w, h, color=(38, 45, 60), filled=True):
        self.p.draw_rectangle(round(x), round(y), round(x + w), round(y + h), *color, filled=filled)

    def dim_background(self):
        from pico2d import pico2d as canvas
        canvas.SDL_SetRenderDrawBlendMode(canvas.renderer, canvas.SDL_BLENDMODE_BLEND)
        try:
            self.p.draw_rectangle(0, 0, W, H, 10, 21, 27, 166, filled=True)
        finally:
            canvas.SDL_SetRenderDrawBlendMode(canvas.renderer, canvas.SDL_BLENDMODE_NONE)

    def panel_box(self, x, y, w, h, fill=PANEL, border=EDGE, inner=EDGE):
        self.box(x + 2, y - 2, w, h, (13, 22, 39))
        if not self.draw_ui_img('ui-panel-frame.png', x, y, w, h):
            self.box(x, y, w, h, PANEL)
        self.box(x, y, w, h, border if border in (RED, GREEN, BLUE) else EDGE, False)

    def button(self, x, y, w, h, title, callback, enabled=True, primary=False):
        hot = enabled and x <= self.mouse[0] <= x + w and y <= self.mouse[1] <= y + h
        if not enabled:
            fill, border, ink = (34, 45, 65), EDGE, MUTED
        elif primary:
            fill, border, ink = ((158, 242, 220) if hot else GREEN), GREEN, DARK_INK
        else:
            fill, border, ink = ((57, 76, 107) if hot else NAVY), (BLUE if hot else EDGE), INK
        self.box(x, y, w, h, fill)
        self.box(x, y, w, h, border, False)
        compact_btn = h < 28 or w < 54
        self.text_in_box(x, y, w, h, title, ink, bold=primary or not compact_btn,
                         small=compact_btn, pad=4 if compact_btn else 8)
        if enabled:
            self.buttons.append((x, y, w, h, callback))

    def _wrap_lines(self, text, max_w, bold=False, small=False):
        out = []
        for paragraph in str(text).splitlines() or ['']:
            s = self._sanitize_text(paragraph)
            if not s or self._text_size(s, bold=bold, small=small)[0] <= max_w:
                out.append(s)
                continue
            words = s.split(' ')
            cur = ''
            for word in words:
                cand = (cur + ' ' + word) if cur else word
                if self._text_size(cand, bold=bold, small=small)[0] <= max_w:
                    cur = cand
                else:
                    if cur:
                        out.append(cur)
                        cur = ''
                    if self._text_size(word, bold=bold, small=small)[0] <= max_w:
                        cur = word
                    else:
                        part = ''
                        for ch in word:
                            if part and self._text_size(part + ch, bold=bold, small=small)[0] > max_w:
                                out.append(part)
                                part = ch
                            else:
                                part += ch
                        cur = part
            if cur:
                out.append(cur)
        return out

    def lines(self, x, y, text, width=30, color=MUTED, max_w=None, line_h=24, bold=False, small=False):
        px_limit = max_w if max_w is not None else max(120, round(width * (10.5 if small else 13.5)))
        for row in self._wrap_lines(text, px_limit, bold=bold, small=small):
            self.text(x, y, row, color, bold=bold, small=small)
            y -= line_h
        return y

    def _board_rect(self):
        return (332, 282, 1252, 822) if (self.compact and not self.edit) else None

    def _in_board_rect(self, x, y, pad=18):
        rect = self._board_rect()
        if rect is None:
            return True
        x0, y0, x1, y1 = rect
        return x0 + pad <= x <= x1 - pad and y0 + pad <= y <= y1 - pad

    @staticmethod
    def _clip_line(ax, ay, bx, by, x0, y0, x1, y1):
        dx, dy = bx - ax, by - ay
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
            if p == 0:
                if q < 0:
                    return None
            else:
                r = q / p
                if p < 0:
                    if r > t1: return None
                    t0 = max(t0, r)
                else:
                    if r < t0: return None
                    t1 = min(t1, r)
        return round(ax + t0 * dx), round(ay + t0 * dy), round(ax + t1 * dx), round(ay + t1 * dy)

    def _draw_board_line(self, ax, ay, bx, by, color):
        rect = self._board_rect()
        if rect is not None:
            clipped = self._clip_line(ax, ay, bx, by, *rect)
            if clipped is None:
                return
            ax, ay, bx, by = clipped
        self.p.draw_line(round(ax), round(ay), round(bx), round(by), *color)

    def _focus_logical(self):
        board = self.game.board
        nodes = {n['id']: n for n in board['nodes']}
        def coord(pid):
            n = nodes[self.game.physical(pid or '0')]
            return float(n['x']), float(n['y'])
        action = self.action_fx or {}
        if action.get('type') == 'step' and not action.get('enemy'):
            progress = 1.0 if self.reduced else self.effect_progress()
            ax, ay = coord(action['origin'])
            bx, by = coord(action['pos'])
            return ax + (bx - ax) * progress, ay + (by - ay) * progress
        active = self.game.active()
        return coord(active['pos'] if active else '0')

    def _board_geom(self):
        board = self.game.board
        nodes = board['nodes']
        if self.compact and not self.edit and not self.map_overview:
            fx, fy = self._focus_logical()
            key = (id(board), True, False, False, round(fx, 2), round(fy, 2))
        else:
            fx = fy = 0.0
            key = (id(board), self.compact, self.edit, self.map_overview, 0.0, 0.0)
        cached = self._board_geom_cache
        if cached and cached[0] == key:
            return cached[1], cached[2]
        if self.compact and not self.edit:
            if self.map_overview:
                min_x = min(n['x'] for n in nodes)
                max_x = max(n['x'] for n in nodes)
                min_y = min(n['y'] for n in nodes)
                max_y = max(n['y'] for n in nodes)
                span_x = max(1.0, max_x - min_x)
                span_y = max(1.0, max_y - min_y)
                x0, y0, x1, y1 = self._board_rect()
                usable_w = (x1 - x0) - 124
                usable_h = (y1 - y0) - 86
                sy = usable_h / span_y
                sx = min(usable_w / span_x, sy * 1.48)
                cx = (x0 + x1) / 2 - 14
                cy = (y0 + y1) / 2 - 8
                ox = cx - span_x * sx / 2
                oy = cy + span_y * sy / 2
                centers = {n['id']: (round(ox + (n['x'] - min_x) * sx), round(oy - (n['y'] - min_y) * sy)) for n in nodes}
            else:
                zoom = 112.0
                centers = {n['id']: (round(792 + (n['x'] - fx) * zoom), round(540 - (n['y'] - fy) * zoom)) for n in nodes}
        else:
            scale = min(460 / max(n['x'] for n in nodes), 440 / max(n['y'] for n in nodes))
            centers = {n['id']: (round(300 + n['x'] * scale), round(795 - n['y'] * scale)) for n in nodes}
        pts = [centers[n['id']] for n in nodes if n['id'] != 'J']
        min_px = 999.0
        for i in range(len(pts)):
            ax, ay = pts[i]
            for j in range(i + 1, len(pts)):
                d = math.hypot(ax - pts[j][0], ay - pts[j][1])
                if 1.0 < d < min_px:
                    min_px = d
        tile_scale = max(0.74, min(1.0, min_px / 54.0))
        self._board_min_px = min_px
        self._board_geom_cache = (key, centers, tile_scale)
        return centers, tile_scale

    def xy(self, pos):
        pid = self.game.physical(pos or '0')
        centers, _ = self._board_geom()
        return centers[pid]

    def _board_tile_scale(self, nodes):
        _, tile_scale = self._board_geom()
        return tile_scale

    def piece_xy(self, unit):
        if unit['pos'] is None:
            if self.compact and not self.edit:
                x0, y0 = self.xy('0')
                active = self.game.active()
                if active and active['id'] == unit['id']:
                    return x0, y0
                # Stage inactive waiting pieces in open right margin beside '0' so they never overlap G or 19
                reserves = [g for g in self.game.living() if g['pos'] is None and (not active or g['id'] != active['id'])]
                slot = next((idx for idx, g in enumerate(reserves) if g['id'] == unit['id']), 0)
                rect = self._board_rect()
                max_x = (rect[2] - 28) if rect else (x0 + 180)
                return min(max_x, round(x0 + 76 + slot * 36)), y0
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
        if self.compact:
            self.pane()
        self.key_route = None
        self.throw_started = time.monotonic()
        flight = .10 if self.reduced else self.motion_config['tossMs'] / 1000
        self.throw_until = self.throw_started + flight + (1.35 if g.state['phase'] == 'MOVE' else .54)
        self.roll_start = self.throw_started
        self.route_defer = g.state['phase'] == 'MOVE'

    def primary(self):
        if self.splash or self.action or self.throw_until:
            return
        s = self.game.state
        if self.edit or self.action is not None: return
        if s['phase'] == 'DRAW':
            self.game.draw_hand()
            if self.compact:
                flight, stagger = DEAL_FLIGHT, DEAL_STAGGER
            else:
                draw_ms, stagger_ms, _, _ = self.draw_motion()
                flight, stagger = draw_ms / 1000, stagger_ms / 1000
            duration = flight + stagger * max(0, len(s['last_draw']) - 1)
            self.drawing_until = time.monotonic() + (0 if self.reduced else duration)
        elif s['phase'] == 'REVEAL' and time.monotonic() >= self.drawing_until:
            self.fresh_reveal = (set(s['last_draw']), time.monotonic())
            self.game.reveal_hand()
        elif s['phase'] == 'SELECT': self.toss()
        elif s['phase'] == 'REWARD': self.game.claim_reward('shop' if s['select_rounds'] else None)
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

    def sync_battle_view(self, fx):
        g, s = self.game, self.game.state
        kind = fx['type']
        if kind not in ('telegraph', 'wager', 'wagerResult', 'strike', 'battleEnd'):
            self.battle_view = None
            return
        if kind == 'telegraph' and fx.get('pos'):
            pos = g.physical(fx['pos'])
            guard = next((b for b in s['guards'] if g.physical(b['pos']) == pos), None) or next((b for b in s['guards'] if b['name'] == fx['title']), None)
            group = next((gr for gr in s['groups'] if gr['ids'] and gr['pos'] is not None and g.physical(gr['pos']) == pos), None) or g.active()
            p_hp = sum(s['pieces'][i]['hp'] for i in group['ids']) if group else 0
            p_max = sum(g.stats(s['pieces'][i])['maxHp'] for i in group['ids']) if group else max(1, p_hp)
            e_hp = guard['hp'] if guard else 0
            e_max = g.stats(guard)['maxHp'] if guard else max(1, e_hp)
            boss_first = fx.get('detail') == '적 선공'
            self.battle_view = dict(
                group_name=f"말 {g.name(group)}" if group else '아군 말',
                enemy_name=guard['name'] if guard else fx['title'],
                enemy_kind=guard['kind'] if guard else 'goblin',
                player_hp=p_hp, player_max=p_max, enemy_hp=e_hp, enemy_max=e_max,
                boss_first=boss_first, exchange=0,
                log=[('info', '적 선공으로 전투 시작' if boss_first else '아군 선공으로 전투 시작')],
            )
            return
        if kind == 'wager':
            pos = g.physical(fx['pos']) if fx.get('pos') is not None else None
            guard = next((b for b in s['guards'] if pos is not None and g.physical(b['pos']) == pos), None)
            if not self.battle_view:
                self.battle_view = dict(
                    group_name=f"말 {fx['group']}", enemy_name=fx['title'],
                    enemy_kind=guard['kind'] if guard else 'goblin',
                    player_hp=fx['playerHp'], player_max=max(1, fx['playerHp']),
                    enemy_hp=fx['enemyHp'], enemy_max=max(1, fx['enemyHp']),
                    boss_first=fx['bossFirst'], exchange=0,
                    log=[('info', '적 선공으로 전투 시작' if fx['bossFirst'] else '아군 선공으로 전투 시작')],
                )
            else:
                self.battle_view.update(group_name=f"말 {fx['group']}", player_hp=fx['playerHp'],
                                        enemy_hp=fx['enemyHp'], boss_first=fx['bossFirst'])
            return
        if kind == 'wagerResult' and self.battle_view:
            self.battle_view['log'].append(('wager', f"코인 내기 · {fx['title']} (아군 첫 타격 ×{fx['factor']:g})"))
            return
        if kind == 'strike':
            if not self.battle_view:
                self.battle_view = dict(
                    group_name='아군 말', enemy_name='적', enemy_kind=fx.get('sprite', 'goblin'),
                    player_hp=fx['before'] if fx['side'] == 'enemy' else 1,
                    player_max=max(1, fx.get('maxHp', fx['before'])) if fx['side'] == 'enemy' else 1,
                    enemy_hp=fx['before'] if fx['side'] == 'player' else 1,
                    enemy_max=max(1, fx.get('maxHp', fx['before'])) if fx['side'] == 'player' else 1,
                    boss_first=fx['side'] == 'enemy', exchange=0, log=[],
                )
            bv = self.battle_view
            bv['exchange'] += 1
            if fx['side'] == 'player':
                bv['enemy_hp'] = fx['after']
                bv['enemy_max'] = max(bv['enemy_max'], fx.get('maxHp', fx['before']))
                bv['log'].append(('player', f"{bv['exchange']}합 · {bv['group_name']} 공격 → {bv['enemy_name']} −{fx['damage']} (HP {fx['after']})"))
            else:
                bv['player_hp'] = fx['after']
                bv['player_max'] = max(bv['player_max'], fx.get('maxHp', fx['before']))
                bv['log'].append(('enemy', f"{bv['exchange']}합 · {bv['enemy_name']} 공격 → {bv['group_name']} −{fx['damage']} (HP {fx['after']})"))
            return
        if kind == 'battleEnd' and self.battle_view:
            bv = self.battle_view
            if fx['win']:
                bv['log'].append(('win', f"{bv['enemy_name']} 격파! 보유점수 {fx['delta']:+,}"))
            else:
                bv['log'].append(('lose', f"{bv['group_name']} 쓰러짐"))

    def advance_animation(self, wager=None):
        if self.action is None:
            return
        try:
            self.action_fx = dict(self.action.send(wager))
        except StopIteration:
            self.action = self.action_fx = self.battle_view = None
            self.route_previews.clear()
            return
        fx = self.action_fx
        self.sync_battle_view(fx)
        if fx['type'] == 'wager':
            self.wager_index = 0
        durations = {'step': 'stepMs', 'score': 'scoreMs', 'tile': 'scoreMs',
                     'strike': 'strikeMs', 'battleEnd': 'resultMs', 'wagerResult': 'tossMs'}
        fx['start'] = time.monotonic()
        alerts = self.game.data['presentation'].get('alerts', {})
        if fx['type'] == 'master':
            milliseconds = alerts.get('masterMs', 2200)
        elif fx['type'] in ('telegraph', 'alert'):
            milliseconds = alerts.get('telegraphMs', 900)
        elif fx.get('value'):
            milliseconds = alerts.get('scoreRevealMs', 960)
        else:
            milliseconds = self.motion_config[durations.get(fx['type'], 'scoreMs')]
        if fx['type'] == 'strike':
            milliseconds = max(820, milliseconds)
        elif fx['type'] == 'battleEnd':
            milliseconds = max(1200, milliseconds)
        elif fx['type'] == 'wagerResult':
            milliseconds = max(860, milliseconds)
        if self.reduced:
            if fx['type'] == 'step':
                milliseconds = 70
            elif fx['type'] == 'strike':
                milliseconds = 300
            elif fx['type'] == 'tile' and not fx.get('value'):
                milliseconds = min(520, milliseconds)
        fx['duration'] = milliseconds / 1000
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
            if self.compact and not self.throw_until:
                if s['phase'] != 'MOVE':
                    # During partial toss in SELECT, confirmed faces already show in the slot reels; keep probability tabs unobstructed.
                    return
                left, bottom, w_box, h_box = 34, 294, 274, 118
                self.box(left, bottom, w_box, h_box, (14, 26, 27))
                self.box(left, bottom, w_box, h_box, (98, 128, 116), False)
                self.text_center(left + w_box / 2, bottom + h_box - 16, f"투척 결과 · 윷 {len(rolled)}/{g.rules['sticksPerToss']}", GOLD, bold=True)
                for i, (uid, face) in enumerate(zip(rolled, s['roll_faces'])):
                    coin = g.sticks[g.item(uid)['type']]
                    cx_c = left + 36 + i * 67
                    self.sprite_frame(self.coin_art(coin), 'front' if face == 'flat' else 'back', cx_c, bottom + 58, 44)
                    self.text_center(cx_c, bottom + 18, ('★' if coin.get('marked') else '') + str(coin['rank'] or 'J') + (' 앞' if face == 'flat' else ' 뒤'), INK)
                return
            left, bottom = (514, 728) if self.compact and self.throw_until else (454, 520) if self.throw_until else (890, 279)
            w_box = 556 if self.compact and self.throw_until else 352
            h_box = 88 if self.compact and self.throw_until else 115
            if self.compact and self.throw_until and self.draw_ui_img('ui-ribbon-bar.png', left, bottom, w_box, h_box):
                pass
            else:
                self.box(left, bottom, w_box, h_box, (18, 33, 32))
                self.box(left, bottom, w_box, h_box, GOLD, False)
            if self.compact and self.throw_until:
                self.draw_flow_steps(left + 12, bottom + 64, 1)
            self.text(left + 16, bottom + (42 if self.compact and self.throw_until else 92), f"윷 {len(rolled)}/{g.rules['sticksPerToss']}", GOLD)
            age = time.monotonic() - self.throw_started
            flip = self.throw_until and age < self.motion_config['tossMs'] / 1000 and not self.reduced
            for i, (uid, face) in enumerate(zip(rolled, s['roll_faces'])):
                coin = g.sticks[g.item(uid)['type']]
                x = left + (116 if self.compact and self.throw_until else 36) + i * 74
                cy_c = bottom + (36 if self.compact and self.throw_until else 50)
                animation = flip and uid in s['roll_batch']['items']
                self.sprite_frame(self.coin_art(coin),
                                  'toss' if animation else 'front' if face == 'flat' else 'back',
                                  x, cy_c, 38 if self.compact and self.throw_until else 48,
                                  progress=age / (self.motion_config['tossMs'] / 1000))
                self.text(x - 12, bottom + (6 if self.compact and self.throw_until else 14), ('★' if coin.get('marked') else '') + str(coin['rank'] or 'J') + (' 앞' if face == 'flat' else ' 뒤'), INK)
            if s['phase'] == 'MOVE' and not flip:
                hand = s['pending']['hand']
                distance = '이동 없음' if s['roll_detail'].get('skipped') else '뒤로 1칸' if hand['move'] < 0 else f"{hand['move']}칸"
                tx_h = left + (408 if self.compact and self.throw_until else 157)
                ty_h = bottom + (34 if self.compact and self.throw_until else 92)
                self.text(tx_h, ty_h, hand['name'] + ' · ' + distance, GOLD, True)
            return
        kind = fx['type']
        if kind == 'step' and not self.compact and not fx.get('title'):
            return
        if self.compact or kind == 'master':
            self.draw_compact_effect(fx, self.effect_progress())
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
                self.button(x, y, 166, 29, f"{i + 1}  {coin['name']}",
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
            self.sprite_frame(self.coin_art(coin),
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
            self.text(21, 152, f"시드 {g.state['seed']} · rev {g.state['revision']}", MUTED)
            diff = g.difficulty()
            rows = [('enemyHpScale', '적HP'), ('enemyAttackScale', '적공'), ('targetScale', '목표'), ('rewardScale', '보상')]
            for idx, (key, lbl) in enumerate(rows):
                dy = 122 - idx * 24
                self.text(20, dy + 6, f"{lbl} {diff[key]:.1f}×", GOLD)
                self.button(124, dy, 46, 21, '−', lambda k=key: self.adjust_difficulty(k, -0.1))
                self.button(176, dy, 48, 21, '+', lambda k=key: self.adjust_difficulty(k, 0.1))
            self.button(20, 24, 204, 22, '난이도 1.0× 초기화', lambda: self.adjust_difficulty(None))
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
                    self._draw_board_line(tip_x, tip_y,
                                          tip_x - 8 * dx - side * 4 * dy,
                                          tip_y - 8 * dy + side * 4 * dx, GOLD)
            for start in range(0, math.ceil(end), 9):
                stop = min(start + 4, end)
                self._draw_board_line(ax + start * dx, ay + start * dy,
                                      ax + stop * dx, ay + stop * dy, GOLD)

    def _board_tile_asset(self, node, obstacles, loss_nodes, special_nodes=()):
        pos = node['id']
        if pos in obstacles:
            return 'tile-blocked-v2.png', (110, 126, 134), 1.05
        if pos == '0':
            return 'tile-special-v2.png', GREEN, 1.18
        if pos == 'C':
            return 'tile-center-v2.png', GOLD, 1.24
        if pos == 'G':
            return 'tile-gate-v2.png', RED, 1.22
        if pos == 'END':
            return 'tile-finish-v2.png', (252, 224, 138), 1.24
        if pos in special_nodes:
            return 'tile-event-v2.png', GOLD, 1.08
        if pos in loss_nodes:
            return 'tile-hazard-v2.png', (224, 96, 86), 1.02
        if node.get('tag') == 'shortcut':
            return 'tile-shortcut-v2.png', CORAL, 1.08
        if node.get('tag') == 'detour':
            return 'tile-favored-v2.png', GREEN, 1.08
        if pos.startswith(('h', 'v')):
            return 'tile-bridge-v2.png', (214, 174, 108), 1.04
        if pos.startswith(('a', 'b')):
            return 'tile-shortcut-v2.png', (226, 186, 104), 1.04
        if node.get('tag') == 'corner':
            return 'tile-corner-v2.png', (182, 212, 198), 1.14
        return 'tile-normal-v2.png', (114, 148, 152), 1.0

    def _draw_board_pill(self, cx, cy, label, fg=INK, bg=(12, 24, 26), border=(84, 114, 106), align='center'):
        tw, _ = self._text_size(label, small=True)
        pw = max(24, tw + 12)
        ph = 18
        px = round(cx) if align == 'left' else round(cx - pw) if align == 'right' else round(cx - pw / 2)
        py = round(cy - ph / 2)
        self.box(px, py, pw, ph, bg)
        self.box(px, py, pw, ph, border, False)
        self.text_in_box(px, py, pw, ph, label, fg, small=True, pad=3)

    def draw_board(self, layers):
        action = self.action_fx or {}
        progress = 1 if self.reduced else self.effect_progress()
        rect = self._board_rect()
        if rect is not None:
            x0, y0, x1, y1 = rect
            self.box(x0, y0, x1 - x0, y1 - y0, (22, 42, 42))
        def motion_position(ident, enemy, x, y):
            if action.get('type') != 'step' or action['id'] != ident or action['enemy'] != enemy:
                return x, y, 'idle'
            ax, ay = self.xy(action['origin'])
            bx, by = self.xy(action['pos'])
            key = next((guard['kind'] for guard in self.game.state['guards'] if guard['id'] == ident), 'pawn') if enemy else 'pawn'
            clips = self.game.data['presentation']['sprites']['objects'][key]['clips']
            return ax + (bx - ax) * progress, ay + (by - ay) * progress, 'move' if 'move' in clips else 'walk'
        boss_nodes = {self.game.physical(b['pos']) for b in layers.get('bosses', [])}
        piece_nodes = {self.game.physical(u['pos'] or '0') for u in layers.get('pieces', [])}
        occupied_nodes = boss_nodes | piece_nodes
        board_labels = []
        if 'board' in layers:
            ts = self._board_tile_scale(layers['board']['nodes'])
            if rect is not None:
                x0, y0, x1, y1 = rect
                if not self.draw_ui_img('ui-board-frame.png', x0, y0, x1 - x0, y1 - y0):
                    for y in range(y0 + 24, y1 - 12, 48):
                        for x in range(x0 + 24, x1 - 12, 48):
                            self.sprite_frame('felt', 'idle', x, y)
            else:
                for y in range(325, 819, 48):
                    for x in range(290, 857, 48):
                        self.sprite_frame('felt', 'idle', x, y)
            obstacles = set(layers['board'].get('obstacles', []))
            if layers['board'].get('grid'):
                edges = self.game.map_edges(False)
                seen_edges = set()
                for a, nbrs in edges.items():
                    for b in nbrs:
                        pair = (a, b) if a < b else (b, a)
                        if pair in seen_edges:
                            continue
                        seen_edges.add(pair)
                        self._draw_board_line(*self.xy(a), *self.xy(b), (78, 102, 118))
                self._draw_board_line(*self.xy('G'), *self.xy('END'), (122, 146, 136))
            else:
                for rname, route in layers['board']['paths'].items():
                    rcol = {'east': CORAL, 'west': (99, 178, 177), 'finish': GREEN,
                            'outer': EDGE}.get(rname, (171, 145, 104))
                    for a, b in zip(route, route[1:]):
                        ax, ay = self.xy(a); bx, by = self.xy(b)
                        self._draw_board_line(ax, ay, bx, by, rcol)
                        self._draw_board_line(ax + 1, ay + 1, bx + 1, by + 1, rcol)
            landmarks = {'0': '출발', 'C': '중앙', 'G': '관문', 'END': '완주'}
            normal_tiles = self.game.data['normalTiles']
            loss_nodes = set(self.game.loss_nodes)
            special_nodes = {self.game.physical(t['pos']) for t in layers.get('specials', [])}
            obs_r = round(15 * ts)
            for n in layers['board']['nodes']:
                pos = n['id']
                if pos == 'J':
                    continue
                x, y = self.xy(pos)
                if not self._in_board_rect(x, y, 20):
                    continue
                tile_file, ring_col, size_mul = self._board_tile_asset(n, obstacles, loss_nodes, special_nodes)
                tile_sz = round(28 * ts * size_mul)
                if pos in obstacles:
                    if not self.draw_ui_img(tile_file, x - tile_sz / 2, y - tile_sz / 2, tile_sz, tile_sz):
                        self.box(x - obs_r, y - obs_r, obs_r * 2, obs_r * 2, (26, 34, 38))
                        self.box(x - obs_r, y - obs_r, obs_r * 2, obs_r * 2, ring_col, False)
                        self.p.draw_line(round(x - obs_r + 5), round(y - obs_r + 5), round(x + obs_r - 5), round(y + obs_r - 5), *ring_col)
                        self.p.draw_line(round(x - obs_r + 5), round(y + obs_r - 5), round(x + obs_r - 5), round(y - obs_r + 5), *ring_col)
                    continue
                if not self.draw_ui_img(tile_file, x - tile_sz / 2, y - tile_sz / 2, tile_sz, tile_sz):
                    self.sprite_frame('node', 'idle', x, y, round((30 if n.get('tag') else 24) * ts))
                    if pos in ('0', 'C', 'G', 'END') or pos in loss_nodes or pos.startswith(('a', 'b', 'h', 'v')) or n.get('tag') == 'corner':
                        hr = round(tile_sz * 0.48)
                        self.box(x - hr, y - hr, hr * 2, hr * 2, ring_col, False)
                if pos == '0' and self.game.state['phase'] == 'DRAW' and self.game.state['turn'] == 0:
                    edge = round(tile_sz / 2 + 5)
                    self.box(x - edge, y - edge, edge * 2, edge * 2, GREEN, False)
                if pos in loss_nodes:
                    board_labels.append((x + round(14 * ts), y + round(14 * ts), f"{normal_tiles['loss']:+d}", (255, 198, 192), (56, 18, 22), RED, 'left'))
                label = pos if self.edit or self.diagnostics else landmarks.get(pos)
                if label:
                    if pos in ('0', 'G', 'END') and not (self.edit or self.diagnostics):
                        # Anchor start/gate/finish labels to the open right margin so vertical 0-G-END never collides
                        lbl_col = GREEN if pos == '0' else (RED if pos == 'G' else GOLD)
                        board_labels.append((x + round(22 * ts), y, label, lbl_col, (12, 24, 26), lbl_col, 'left'))
                    else:
                        ly = y - round((30 if pos in occupied_nodes else 24) * ts)
                        board_labels.append((x, ly, label, GOLD if pos == 'C' else INK, (12, 24, 26), (92, 120, 112), 'center'))
        else:
            ts = 1.0
        now_t = time.monotonic()
        pulse = 1.0 if self.reduced else (1.0 + 0.05 * math.sin(now_t * 3.0))
        bv_spec = self.vm.ui_spec(self.game).get('boardVisuals') or {}
        spec_labels = bv_spec.get('specialLabels') or {'fortune': '축복', 'well': '샘', 'tax': '통행세', 'haste': '질주', 'thorns': '가시'}
        # Layer 4 + 5: Special tile ground auras & icons (labels deferred to top text layer)
        if 'specials' in layers:
            for idx, t in enumerate(layers['specials']):
                x, y = self.xy(t['pos'])
                if not self._in_board_rect(x, y, 22):
                    continue
                active_tile = action.get('type') == 'tile' and action.get('pos') == t['pos']
                sp_aura = round(48 * ts * (1.14 if active_tile else pulse))
                self.draw_ui_img('fx-aura-special.png', x - sp_aura / 2, y - sp_aura / 2, sp_aura, sp_aura)
                self.sprite_frame(t['type'], 'activate' if active_tile else 'idle', x, y, round(36 * ts), progress if active_tile else 0)
                sp_lbl = spec_labels.get(t['type'])
                if sp_lbl and not (self.edit or self.diagnostics):
                    phys = self.game.physical(t['pos'])
                    if phys in occupied_nodes:
                        board_labels.append((x - round(22 * ts), y, sp_lbl, GOLD, (22, 34, 24), GOLD, 'right'))
                    else:
                        board_labels.append((x, y - round(24 * ts), sp_lbl, GOLD, (22, 34, 24), (176, 146, 78), 'center'))
        # Layer 6: Hover/selected route preview path
        if layers.get('path'):
            self.draw_hover_path(layers['path'])
        # Layer 7: Move destination target rings & non-overlapping click hitboxes
        active = self.game.active()
        dest_badges = []
        if self.game.state['phase'] == 'MOVE' and not self.edit and not self.action and not self.throw_until:
            min_px = getattr(self, '_board_min_px', 54.0)
            hit_r = min(max(18, round(22 * ts)), max(14, int(min_px * 0.44)))
            ring_r = round(18 * ts)
            dest_sz = round(48 * ts * (1.0 if self.reduced else (1.0 + 0.08 * math.sin(now_t * 4.4))))
            for dest in self.vm.route_options(self.game):
                proj = self.preview_route(dest)
                target_pos = proj['arrival'] if dest == 'back' else dest
                dx, dy = self.xy(target_pos)
                if not self._in_board_rect(dx, dy, 22):
                    continue
                chosen = self.key_route == dest
                stacks = bool(active and target_pos not in (None, 'END') and any(
                    o['id'] != active['id'] and self.game.same(o['pos'], target_pos) for o in self.game.living()
                ))
                ring_asset = 'fx-aura-stack.png' if stacks else 'fx-dest-ring.png'
                if not self.draw_ui_img(ring_asset, dx - dest_sz / 2, dy - dest_sz / 2, dest_sz, dest_sz):
                    self.draw_ui_img('fx-dest-ring.png', dx - dest_sz / 2, dy - dest_sz / 2, dest_sz, dest_sz)
                if chosen:
                    self.box(dx - ring_r - 2, dy - ring_r - 2, ring_r * 2 + 4, ring_r * 2 + 4, GOLD, False)
                if stacks or proj['state']['events']:
                    tag_t = '★업기' if stacks else '[교전]'
                    tag_bg = (146, 102, 22) if stacks else (154, 42, 38)
                    tag_bd = GOLD if stacks else (255, 178, 164)
                    phys_t = self.game.physical(target_pos)
                    # Lift arrival badge clear above HP bar when a unit occupies the target node
                    by_off = round((34 if phys_t in occupied_nodes else 21) * ts)
                    top_clamp = (rect[3] - 24) if rect else 810
                    dest_badges.append((dx, min(top_clamp, dy + by_off), tag_t, (255, 250, 236), tag_bg, tag_bd))
                self.buttons.append((dx - hit_r, dy - hit_r, hit_r * 2, hit_r * 2, lambda d=dest: self.pick_destination(d)))
        # Layer 8 + 9: Enemies & Pieces (ground aura under sprite, compact HP bar above)
        if 'bosses' in layers:
            for idx, b in enumerate(layers['bosses']):
                x, y = self.xy(b['pos'])
                x, y, clip = motion_position(b['id'], True, x, y)
                if not self._in_board_rect(x, y, 24):
                    continue
                if action.get('type') == 'strike' and action.get('pos') == b['pos']:
                    clip = 'hit' if action['side'] == 'player' else 'attack'
                bob = 0.0 if (self.reduced or clip != 'idle') else math.sin(now_t * 3.2 + idx * 1.1) * 1.8
                en_aura = round(54 * ts * pulse)
                self.draw_ui_img('fx-aura-enemy.png', x - en_aura / 2, y - en_aura / 2 - 2, en_aura, en_aura)
                self.sprite_frame(b['kind'], clip, x, y + bob, round(46 * ts), progress if clip != 'idle' else 0 if self.reduced else now_t % 1)
                hp = b['hp']
                if action.get('type') == 'strike' and action['side'] == 'player' and action['id'] == b['id'] and not self.reduced:
                    hp = round(action['before'] + (action['after'] - action['before']) * progress)
                b_max = max(1, self.game.stats(b)['maxHp'])
                b_ratio = max(0., min(1., hp / b_max))
                px, py = round(x - 17), round(y + round(22 * ts))
                self.box(px, py, 34, 6, (34, 17, 20))
                if b_ratio > 0:
                    self.box(px + 1, py + 1, max(1, round(32 * b_ratio)), 4, (232, 94, 80))
                self.box(px, py, 34, 6, (148, 62, 54), False)
        piece_badges = []
        if 'pieces' in layers:
            for idx, unit in enumerate(layers['pieces']):
                x, y = self.piece_xy(unit)
                x, y, clip = motion_position(unit['id'], False, x, y)
                if not self._in_board_rect(x, y, 22):
                    continue
                if action.get('type') == 'strike' and self.game.same(action.get('pos'), unit['pos']):
                    clip = 'attack' if action['side'] == 'player' else 'hit'
                is_act = bool(active and active['id'] == unit['id'])
                is_stacked = len(unit['ids']) >= 2
                bob = 0.0 if (self.reduced or clip != 'idle') else math.sin(now_t * 3.6 + idx) * (2.2 if is_act else 1.0)
                if is_stacked:
                    st_aura = round(58 * ts * pulse)
                    if not self.draw_ui_img('fx-aura-stack.png', x - st_aura / 2, y - st_aura / 2 - 1, st_aura, st_aura):
                        self.draw_ui_img('fx-aura-ally.png', x - st_aura / 2, y - st_aura / 2 - 1, st_aura, st_aura)
                elif is_act:
                    al_aura = round(52 * ts * pulse)
                    self.draw_ui_img('fx-aura-ally.png', x - al_aura / 2, y - al_aura / 2 - 1, al_aura, al_aura)
                self.sprite_frame('pawn', clip, x, y + bob, round(40 * ts), progress if clip != 'idle' else 0)
                label = ''.join('ABCD'[i] for i in unit['ids'])
                piece_badges.append((x, y - round(22 * ts), label, GOLD if is_act else INK, (12, 24, 26), GOLD if is_act else (96, 132, 120)))
                p_hp = sum(self.game.state['pieces'][i]['hp'] for i in unit['ids'])
                if action.get('type') == 'strike' and action['side'] == 'enemy' and action['id'] == unit['id'] and not self.reduced:
                    p_hp = round(action['before'] + (action['after'] - action['before']) * progress)
                p_max = max(1, sum(self.game.stats(self.game.state['pieces'][i])['maxHp'] for i in unit['ids']))
                p_ratio = max(0., min(1., p_hp / p_max))
                px, py = round(x - 17), round(y + round(22 * ts))
                self.box(px, py, 34, 6, (13, 25, 26))
                if p_ratio > 0:
                    self.box(px + 1, py + 1, max(1, round(32 * p_ratio)), 4, RED if p_ratio <= .3 else GREEN)
                self.box(px, py, 34, 6, GOLD if is_act else (62, 92, 86), False)
        # Layer 10: All text labels & pills drawn ABOVE auras and sprites so effects never obscure text
        for lx, ly, lbl, fg, bg, bd, align in board_labels:
            self._draw_board_pill(lx, ly, lbl, fg=fg, bg=bg, border=bd, align=align)
        for bx_p, by_p, lbl, fg, bg, bd in piece_badges:
            self._draw_board_pill(bx_p, by_p, lbl, fg=fg, bg=bg, border=bd, align='center')
        for dx_b, dy_b, lbl, fg, bg, bd in dest_badges:
            self._draw_board_pill(dx_b, dy_b, lbl, fg=fg, bg=bg, border=bd, align='center')
        # Layer 11: Floating board FX popups (-damage / +score) and combat/finish bursts
        if action.get('pos') and action.get('type') in ('strike', 'tile', 'score'):
            fx_x, fx_y = self.xy(action['pos'])
            if self._in_board_rect(fx_x, fx_y, 18):
                drift = 0 if self.reduced else round(progress * 26)
                if action['type'] == 'strike':
                    bsz = round(54 * ts)
                    self.draw_ui_img('fx-combat-clash.png', fx_x - bsz / 2, fx_y - bsz / 2, bsz, bsz)
                    if action.get('damage'):
                        self.text_center(fx_x, fx_y + 34 + drift, f"-{action['damage']}", GREEN if action['side'] == 'player' else RED, big=True)
                elif action.get('pos') == 'END' and action.get('delta'):
                    bsz = round(68 * ts)
                    self.draw_ui_img('fx-finish-settle.png', fx_x - bsz / 2, fx_y - bsz / 2, bsz, bsz)
                    self.text_center(fx_x, fx_y + 34 + drift, f"{action['delta']:+,}점", GOLD, big=True)
                elif action.get('delta'):
                    d_val = action['delta']
                    self.text_center(fx_x, fx_y + 34 + drift, f"{d_val:+,}점", GOLD if d_val > 0 else RED, big=True)
        if action.get('type') == 'strike' and action['side'] == 'player' and action['after'] == 0:
            sx, sy = self.xy(action['pos'])
            if self._in_board_rect(sx, sy, 22):
                self.sprite_frame(action['sprite'], 'defeat', sx, sy, 52, progress)
        if action.get('type') == 'strike' and action.get('defeated'):
            sx, sy = self.xy(action['pos'])
            if self._in_board_rect(sx, sy, 22):
                self.sprite_frame('pawn', 'defeat', sx, sy, 42, progress)
        if rect is not None:
            x0, y0, x1, y1 = rect
            mode_tag = '전체 지도' if self.map_overview else '말 주변 시야'
            map_name = self.game.row.get('mapName', '')
            head = f"{self.game.row['id']}" + (f" · {map_name}" if map_name else '') + f" · {mode_tag} (M)"
            self._draw_board_pill(x0 + 18, y1 - 22, head, fg=INK, bg=NAVY, border=EDGE, align='left')
            if self.map_overview and 'east' in self.game.board['drawPaths']:
                loss = self.game.data['normalTiles']['loss']
                self._draw_board_pill(x1 - 18, y1 - 22, f'빠른길 {loss:+d}', CORAL, NAVY, EDGE, align='right')
                self._draw_board_pill(x1 - 142, y1 - 22, '우회길', GREEN, NAVY, EDGE, align='right')
        if self.compact:
            return
        self.text(280, 825, f"보드 {len(self.game.board['nodes'])}칸  ·  특수칸 {len(self.game.plan_now()['tiles'])}개", GOLD)
        living_ids = {i for group in self.game.living() for i in group['ids']}
        for i in range(len(self.game.state['pieces'])):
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
        count_t = max(1, len(s['templates']))
        self.target %= count_t
        self.button(900, 490, 350, 28, '말 관리 대상: ' + 'ABCD'[self.target], lambda: setattr(self, 'target', (self.target + 1) % max(1, len(s['templates']))))
        lim = g.move_limit(s['templates'][self.target])
        self.text(900, 464, f"이동 상한 {lim}칸 (1~{g.move_range['max']} · 다음 라운드)", GOLD)
        self.button(1146, 452, 48, 26, '−', lambda: self.adjust_move_limit(self.target, -1), lim > 1)
        self.button(1202, 452, 48, 26, '+', lambda: self.adjust_move_limit(self.target, 1), lim < g.move_range['max'])
        for i, trait in enumerate(s['templates'][self.target]['traits']):
            self.button(900, 412 - i * 35, 350, 30, g.piece_traits[trait]['name'] + ' 삭제', lambda i=i: g.remove_piece_trait(self.target, i))
        self.text(900, 350, '보유 부적: ' + ', '.join(s['charms']), MUTED)
        self.button(900, 310, 350, 30, '출전 상한 +1 (' + str(g.price(g.config['deckCapacityCost'])) + '냥)', g.expand_capacity)
        self.button(900, 272, 350, 30, '다음 라운드 리스크 선택', g.advance_round, len(s['deck']) >= g.rules['minDeckSize'])

    def reroll(self):
        s = self.game.state; e = self.game.data['economy']; cost = e['rerollBase'] + s['rerolls'] * e['rerollStep']
        if s['phase'] == 'SHOP' and s['coins'] >= cost:
            s['coins'] -= cost; s['rerolls'] += 1; self.game.roll_shop(); self.game.touch()
            if self.compact:
                self.announce(f"상점 재진열 · 잔액 {s['coins']}냥")

    def right_panel(self):
        g, s = self.game, self.game.state
        phase_names = dict(DRAW='드로우', REVEAL='손패 공개', SELECT='윷 선택', MOVE='갈림길',
                           REWARD='라운드 보상', PREP='출전 준비', CHOICE='다음 행선지', TRAIT='리스크 선택',
                           RESOLVE='이동·전투', SHOP='상점', WIN='승리', LOSE='패배')
        show_field = s['phase'] in ('DRAW', 'REVEAL', 'SELECT', 'MOVE')
        self.text(900, 795, phase_names[s['phase']] + (' · ' + g.field()['name'] if show_field else ''), GOLD)
        if self.edit and s['pieces']: self.editor_panel(); return
        if s['phase'] == 'MOVE':
            options = g.route_options()
            pages = max(1, (len(options) + 3) // 4)
            page = self.play_index % pages
            visible = options[page * 4:page * 4 + 4]
            self.text(900, 773, f'도착 {len(options)}곳 · 보드 클릭/1~4 미리보기 / Enter 이동', MUTED)
            for i, route in enumerate(visible):
                projection = self.preview_route(route); y = 685 - i * 96
                title = f'{i + 1}  {self.label_pos(route)} → {self.label_pos(projection["arrival"])} 이동'
                hot = self.button(900, y, 350, 33, title, lambda route=route: self.move(route))
                if self.key_route == route or (self.key_route is None and hot):
                    self.hover_path = projection
                    self.box(900, y, 350, 33, GOLD, False)
                self.text(900, y + 57, '칸 ' + str(len(projection['path'])) + ' / W ' + str(projection['before']) + ' → ' + str(projection['after']), MUTED)
                self.text(900, y + 38, '내기 없이 예상 정산 +' + str(projection['score_gain']) + ' / 전투 ' + str(len(projection['state']['events'])), MUTED)
            if pages > 1:
                self.button(900, 278, 170, 28, f'이전 ({page + 1}/{pages})', lambda: setattr(self, 'play_index', (page - 1) % pages))
                self.button(1080, 278, 170, 28, '다음 목록', lambda: self.cycle_index(pages))
            return
        elif s['phase'] == 'REWARD':
            for i, (label, callback, enabled) in enumerate(self.reward_actions()):
                self.button(900, 735 - 45 * i, 350, 36, label, callback, enabled)
            return
        elif s['phase'] == 'PREP':
            self.button(900, 735, 350, 36, '이 덱으로 출전', self.primary, len(s['deck']) >= g.rules['minDeckSize'])
            return
        elif s['phase'] in ('DRAW', 'REVEAL', 'SELECT'):
            forced = self.forced_hand()
            label = '체험 투척' if forced and s.get('practice_fixed') else '플레이어 투척'
            if self.testing:
                self.button(900, 689, 350, 31, label + ' · ' + (g.hands[forced]['name'] if forced else '난수'), self.cycle_forced)
            if s['phase'] == 'SELECT':
                prob_info = self.vm.hand_probabilities(g)
                self.text(900, 662, prob_info['condition'], GOLD, small=True, max_w=350)
                summary = ' · '.join(
                    f"{h['name']} {self._fmt_prob(self.visible_hand_probability(prob_info, h['id']))}"
                    for h in g.data['hands'] if not h.get('markedOnly'))
                self.lines(900, 636, summary, color=INK, max_w=350, line_h=22, small=True)
            if s.get('rolled'):
                return
        elif s['phase'] == 'CHOICE':
            self.button(900, 735, 350, 35, '1  상점 입장', g.enter_shop)
            self.button(900, 690, 350, 35, '2  상점 건너뛰기 / 추가 이자 +' + str(g.interest()), lambda: g.advance_round(True), g.ready_for_next_round())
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
            count_t = max(1, len(s['templates']))
            self.target %= count_t
            self.button(900, 496, 170, 28, '구매 대상 ' + 'ABCD'[self.target], lambda: setattr(self, 'target', (self.target + 1) % max(1, len(s['templates']))))
            self.button(1080, 496, 170, 28, '상품 다시 뽑기', self.reroll)
            for i in range(len(s['templates'])): self.button(900 + (i % 2) * 177, 455 - (i // 2) * 35, 170, 30, '말 ' + 'ABCD'[i] + ' 강화 Lv' + str(s['templates'][i]['level']), lambda i=i: g.upgrade_piece(i))
            pcost = g.next_piece_cost()
            if pcost is not None:
                self.button(900 + (len(s['templates']) % 2) * 177, 455 - (len(s['templates']) // 2) * 35, 170, 30, f"말 {'ABCD'[len(s['templates'])]} 영입 {pcost}냥", g.buy_piece, s['coins'] >= pcost)
            self.button(900, 375, 350, 30, *self.shop_exit_action('다음 라운드 선택' if s['select_rounds'] else '다음 리스크 선택'))
            if s['select_rounds']:
                cost = g.round_refill_cost()
                self.button(900, 333, 350, 30, '초기화권 충전 완료' if s['round_refill_bought'] else f'초기화권 +1 · {cost}냥',
                            self.round_refill, not s['round_refill_bought'] and s['coins'] >= cost)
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
            min_deck = g.rules['minDeckSize']
            equip_cost = g.price(g.data['economy'].get('equipDeckCost', 1))
            remove_cost = g.price(g.data['economy']['removeStickCost'])
            remove_offers = set(s.get('remove_offers', []))
            self.button(275, 216, 130, 26, '보유함 이전', lambda: setattr(self, 'inventory_page', self.inventory_page - 1), self.inventory_page > 0)
            self.button(415, 216, 130, 26, '보유함 다음', lambda: setattr(self, 'inventory_page', self.inventory_page + 1), self.inventory_page + 1 < pages)
            self.button(555, 216, 210, 26, f"삭제4장 재뽑기 · {g.price(g.data['economy'].get('removeRerollCost', 2))}냥", g.reroll_remove_offers, len(s['collection']) > min_deck and s['coins'] >= g.price(g.data['economy'].get('removeRerollCost', 2)))
            self.text(775, 226, f"출전 {len(s['deck'])}/{s['capacity']}(최소{min_deck}) · {self.inventory_page + 1}/{pages}쪽")
            for i, item in enumerate(items[self.inventory_page * 8:self.inventory_page * 8 + 8]):
                uid = item['uid']; x = 275 + i * 122
                equipped = uid in s['deck']
                can_toggle = (len(s['deck']) > min_deck) if equipped else (len(s['deck']) < s['capacity'] and s['coins'] >= equip_cost)
                self.button(x, 150, 115, 55, ('[출전] ' if equipped else f'[+{equip_cost}냥] ') + g.sticks[item['type']]['name'][:5], lambda uid=uid: g.toggle_deck(uid), not self.edit and can_toggle)
                self.text(x, 135, f"#{uid} Lv{item['level']}" + (' [삭]' if uid in remove_offers else ''), GOLD if uid in remove_offers else INK)
                if s['phase'] == 'SHOP':
                    self.button(x, 96, 115, 26, '강화', lambda uid=uid: g.upgrade_stick(uid))
                    self.button(x, 63, 115, 26, f'판매 +{g.sale_refund(uid)}냥', lambda uid=uid: g.remove_stick(uid, True), len(s['collection']) > min_deck)
                    self.button(x, 31, 115, 26, f'삭제 {remove_cost}냥', lambda uid=uid: g.remove_stick(uid), uid in remove_offers and len(s['collection']) > min_deck and s['coins'] >= remove_cost)
            return
        phase = s['phase']
        if phase not in ('DRAW', 'REVEAL', 'SELECT', 'MOVE'): return
        deck_x, deck_y, deck_w, deck_h = 1150, 64, 92, 138
        self.box(269, 39, 986, 169, (23, 53, 53))
        draw = phase == 'DRAW'
        self.draw_deck_cover(deck_x, deck_y, deck_w, deck_h, clickable=draw and not self.edit, count=len(s['draw']))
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
                draw_ms, stagger_ms, arc_px, angle_deg = self.draw_motion()
                flight, stagger = max(.01, draw_ms / 1000), stagger_ms / 1000
                order = s['last_draw'].index(uid)
                end = self.drawing_until - stagger * (len(s['last_draw']) - 1 - order)
                progress = 1. if self.reduced else max(0., min(1., 1. - (end - time.monotonic()) / flight))
                if progress <= 0:
                    continue
                eased = 1. - (1. - progress) ** 3
                cx = round((deck_x + deck_w / 2) + ((x + w / 2) - (deck_x + deck_w / 2)) * eased)
                cy = round((deck_y + deck_h / 2) + ((y + h / 2) - (deck_y + deck_h / 2)) * eased + math.sin(progress * math.pi) * arc_px)
                self.sprite_frame('coin', 'back', cx, cy, round(42 + 22 * eased), angle=angle_deg * (1. - eased))
                continue
            inspectable = phase == 'SELECT' and not self.edit and not self.throw_until
            can_pick = inspectable and (selected or picked + filled < g.rules['sticksPerToss'])
            self.box(x + 3, y - 4, w, h, (11, 29, 31))
            self.box(x, y, w, h, (244, 229, 196))
            self.box(x, y, w, h, GOLD if selected else (156, 144, 109), False)
            dark = (51, 46, 40)
            self.box(x, y + h - 24, w, 24, (31, 103, 88) if selected else (64, 76, 70))
            self.text(x + 6, y + h - 12, f"{i + 1}   " + ('선택됨' if selected else ('새 윷' if fresh else '남은 윷')), INK)
            special = stick['rank'] is None or stick.get('marked', False)
            self.sprite_frame(self.coin_art(stick), 'front', x + w // 2, y + 83, 55)
            self.text(x + w // 2 - 5, y + 83, str(stick['rank'] or 'J') + ('★' if stick.get('marked') else ''), INK)
            if special:
                self.box(x + 2, y + 27, w - 4, 28, (34, 93, 100))
            upgrade = f" +{item['level']}" if item['level'] else ''
            self.text(x + 8, y + 42, stick['name'] + upgrade, INK if special else dark)
            if inspectable:
                if can_pick:
                    self.buttons.append((x, y + 26, w, h - 26, lambda u=uid: self.compact_pick(u)))
                self.button(x + 3, y + 2, w - 6, 22, '상세 보기', lambda u=uid: setattr(self, 'inspect_coin', u))
            else:
                rk_lbl = '조커' if stick['rank'] is None else ('표시 빽도' if stick.get('marked') else f"숫자 {stick['rank']}")
                self.text_center(x + w / 2, y + 14, rk_lbl, dark, small=True, max_w=w - 8)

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
        g, s = self.game, self.game.state
        self.draw_ui_img('ui-hud-bar.png', 0, 832, W, 68)
        if s['phase'] in ('CHOICE', 'REWARD', 'TRAIT', 'PREP', 'SHOP'):
            if not self.draw_ui_img('ui-hud-plaque.png', 20, 838, 300, 56):
                self.box(20, 838, 300, 56, (14, 26, 28))
                self.box(20, 838, 300, 56, (86, 114, 106), False)
            self.text_center(170, 876, '윷토체스 · ' + g.row['id'], MUTED, small=True, max_w=276)
            self.text_center(170, 853, g.row.get('mapName', '전장 준비'), GOLD, bold=True, max_w=276)
            if not self.draw_ui_img('ui-hud-score-plaque.png', 336, 838, 290, 56):
                self.box(336, 838, 290, 56, (14, 26, 28))
                self.box(336, 838, 290, 56, GOLD, False)
            self.text_center(481, 878, '보유 재화', MUTED, small=True)
            self.text_center(481, 853, f"{s['coins']}냥", GOLD, big=True, max_w=260)
            if not self.draw_ui_img('ui-hud-goal-plaque.png', 642, 838, 300, 56):
                self.box(642, 838, 300, 56, (14, 26, 28))
                self.box(642, 838, 300, 56, (86, 114, 106), False)
            self.text_center(792, 878, '다음 예상 이자', MUTED, small=True)
            self.text_center(792, 853, f"+{g.interest()}냥", GREEN, big=True, max_w=270)
            if not self.draw_ui_img('ui-hud-plaque.png', 958, 838, 302, 56):
                self.box(958, 838, 302, 56, (14, 26, 28))
                self.box(958, 838, 302, 56, (86, 114, 106), False)
            self.text_center(1109, 878, '출전 덱 / 보관', MUTED, small=True)
            self.text_center(1109, 853, f"{len(s['deck'])}/{s['capacity']}장 · 총 {len(s['collection'])}장", INK, bold=True, max_w=278)
            return
        live = sum(g.weight(gr) for gr in g.living()); t = time.monotonic() - self.metric_start
        anim = not self.reduced and 0 <= t < .6 and self.metric_after == live
        progress = t / .6 if anim else 1
        shown = round(self.metric_before + (live - self.metric_before) * progress) if anim else live
        settled = round(self.settled_before + (s['score'] - self.settled_before) * progress) if anim else s['score']
        event = self.score_event(); lift = shake = 0; color = GREEN
        live_event = bool(event and event.get('metric', 'live') == 'live')
        settled_event = bool(event and event.get('metric') == 'settled')
        if event:
            phase_e = (time.monotonic() - event['start']) / .6; wave = math.sin(phase_e * math.pi)
            color = RED if event['delta'] < 0 else GREEN
            lift = wave * (-5 if event['delta'] < 0 else 5)
            shake = math.sin(phase_e * math.pi * 4) * 3 if event['source'] == '전투' else 0
        if self.compact and s['phase'] not in ('WIN', 'LOSE'):
            # Numeric-first grouped top dashboard plaques (y=838..894, height 56px)
            # Group 2: Live unsettled score (x=254..464)
            if not self.draw_ui_img('ui-hud-score-plaque.png', 254, 838, 210, 56):
                self.box(254, 838, 210, 56, (12, 24, 26))
                self.box(254, 838, 210, 56, (66, 104, 96), False)
            self.text_center(359, 882, '보유 (미정산)', MUTED, small=True, max_w=192)
            self.text_center(359 + (shake if live_event else 0), 856 + (lift if live_event else 0),
                             f"{shown:,}점", color if live_event else BLUE, hero=True, max_w=194)
            # Group 3: Settled vs Target score + goal bar (x=472..794)
            if not self.draw_ui_img('ui-hud-goal-plaque.png', 472, 838, 322, 56):
                self.box(472, 838, 322, 56, (12, 24, 26))
                self.box(472, 838, 322, 56, (94, 118, 98), False)
            target_v = max(1, s['target'])
            ratio = max(0.0, min(1.0, settled / target_v))
            self.text(488, 882, '완주 정산 / 목표', MUTED, small=True)
            self.text_right(778, 882, f"{round(ratio * 100)}%", GREEN if ratio >= 1.0 else GOLD, small=True)
            self.text_center(633 + (shake if settled_event else 0), 860 + (lift if settled_event else 0),
                             f"{settled:,} / {s['target']:,}점", color if settled_event else INK, hero=True, max_w=296)
            self.box(488, 843, 290, 5, (20, 32, 34))
            if ratio > 0:
                self.box(488, 843, max(3, round(290 * ratio)), 5, GREEN if ratio >= 1.0 else GOLD)
            # Group 4: Remaining Tosses & Coins (x=802..1056)
            if not self.draw_ui_img('ui-hud-plaque.png', 802, 838, 254, 56):
                self.box(802, 838, 254, 56, (12, 24, 26))
                self.box(802, 838, 254, 56, (76, 102, 96), False)
            toss_col = RED if s['tosses'] <= 2 else GOLD if s['tosses'] <= 4 else INK
            self.text_center(866, 882, '남은 투척', MUTED, small=True, max_w=112)
            self.text_center(866, 856, f"{s['tosses']}회", toss_col, big=True, max_w=114)
            self.box(929, 846, 1, 40, (62, 86, 80))
            self.text_center(992, 882, f"재화 · 교체 {s['swaps']}", MUTED, small=True, max_w=116)
            self.text_center(992, 856, f"{s['coins']}냥", GOLD, big=True, max_w=114)
            if event:
                ex, ew = (472, 322) if settled_event else (254, 210)
                for inset in range(2):
                    self.box(ex + inset, 838 + inset, ew - inset * 2, 56 - inset * 2, color, False)
                self.box(ex + 20, 816, ew - 40, 22, (12, 24, 26))
                self.box(ex + 20, 816, ew - 40, 22, color, False)
                self.text_in_box(ex + 20, 816, ew - 40, 22, f"{event['source']} {event['delta']:+,}", color, bold=True, small=True, pad=4)
        else:
            if event:
                ex, ew = (820, 360) if settled_event else (540, 260)
                for inset in range(2):
                    self.box(ex + inset, 838 + inset, ew - inset * 2, 56 - inset * 2, color, False)
            self.text(275, 868, '윷토체스 pico2d · ' + g.row['id'], GOLD, bold=True)
            self.text(550 + (shake if live_event else 0), 868 + (lift if live_event else 0), '보유 ' + format(shown, ','), color if live_event else GREEN, big=True)
            self.text(830 + (shake if settled_event else 0), 876 + (lift if settled_event else 0), f"완주 {settled:,} / 목표 {s['target']:,}", color if settled_event else INK, bold=True)
            self.text(830, 850, f"투척 {s['tosses']} / 교체 {s['swaps']} / {s['coins']}냥 / 이자 {g.interest()}", MUTED, small=True)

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
        bx, by, bw, bh = (290, 348, 700, 444) if self.compact else (275, 344, 588, 444)
        self.panel_box(bx, by, bw, bh, (20, 38, 38), GOLD, (72, 102, 94))
        lx, rx = bx + 34, bx + bw - 34
        if phase == 'REWARD':
            r = s['reward']
            self.text(lx, by + bh - 44, f"{g.row['id']} 완주 정산", GOLD, big=True)
            self.text(lx, by + bh - 92, f"{s['score']:,}점  /  목표 {s['target']:,}점", INK, big=True)
            self.text(lx, by + bh - 128, f"목표 초과  +{r['overflow']:,}점", GREEN, bold=True)
            if s['roll_detail'] and s['roll_detail'].get('arrival') == 'END':
                self.text_right(rx, by + bh - 128, f"말 {s['roll_detail']['group']} 완주", INK, bold=True)
            self.box(lx, by + bh - 148, bw - 68, 1, (68, 96, 88))
            for i, (name, key) in enumerate([('기본 보상', 'base'), ('남은 투척', 'remaining'), ('이자', 'interest'), ('초과 점수 보너스', 'bonus')]):
                y = by + bh - 180 - i * 38
                self.text(lx, y, name, INK)
                self.text_right(rx, y, f"+{r[key]}냥", GOLD, bold=True)
            self.box(lx, by + 84, bw - 68, 1, (92, 118, 96))
            self.text(lx, by + 50, f"받을 금액  +{r['total']}냥", GOLD, big=True)
            self.text_right(rx, by + 50, f"잔액 {s['coins']} → {s['coins'] + r['total']}냥", GREEN, bold=True)
        elif phase == 'CHOICE':
            self.text(lx, by + bh - 46, f"보상 +{s['reward']['total']}냥 수령 완료", GOLD, big=True)
            self.text(lx, by + bh - 102, f"현재 잔액  {s['coins']}냥", INK, hero=True)
            self.lines(lx, by + bh - 168, '상점에서 윷과 말을 강화하거나, 상점을 건너뛰고 추가 이자를 받아 다음 라운드로 이동하세요.', color=INK, max_w=bw - 68, line_h=28)
        elif phase == 'TRAIT':
            self.text(lx, by + bh - 46, f"{g.row['id']} 리스크 선택", GOLD, big=True)
            self.text(lx, by + bh - 100, '오른쪽 세 조건 중 하나를 고르세요.', INK)
            self.lines(lx, by + bh - 144, '선택한 목표 점수와 보상 배율은 이번 라운드에 적용됩니다.', color=MUTED, max_w=bw - 68, line_h=24)
        else:
            self.text(lx, by + bh - 46, '다음 출전 덱' if phase == 'SHOP' else g.row['id'] + ' 출전 준비', GOLD, big=True)
            self.text(lx, by + bh - 100, f"출전 {len(s['deck'])} / {s['capacity']}장  ·  보유 {len(s['collection'])}장", INK, big=True)
            if not self.compact:
                self.text(lx, by + bh - 148, '아래 [출전] 윷을 눌러 빼고 [보관] 윷을 눌러 넣으세요.', INK)
            self.text(lx, by + bh - 186, f"최소 출전 {g.rules['minDeckSize']}장이 필요합니다.", MUTED)
            if phase == 'SHOP':
                offer = next((o for o in s['shop'] if o['kind'] == 'stick'), None)
                if offer:
                    stick = g.product(offer)
                    rk_lbl = '조커' if stick['rank'] is None else ('표시 빽도' if stick.get('marked') else f"숫자 {stick['rank']}")
                    self.text(lx, by + bh - 244, f"{stick['name']} · {rk_lbl} · 공정 50:50", GOLD, bold=True)
                    self.lines(lx, by + bh - 278, stick['effect'], color=INK, max_w=bw - 68, line_h=24)
                    uid = offer.get('uid')
                    slot = next((i for i, item in enumerate(s['collection']) if item['uid'] == uid), None)
                    if slot is not None:
                        self.text(lx, by + 54, f"구매한 윷 #{uid} · 보유함 {slot // 8 + 1}쪽", GREEN, bold=True)
            if phase == 'PREP':
                self.text(lx, by + bh - 252, f"{s['risk']['name']}  ·  목표 {s['target']:,}점", GOLD, big=True)

    def quick_actions(self, rows, y=62, width=202, gap=12):
        if not rows:
            return
        total = len(rows) * width + (len(rows) - 1) * gap
        start = max(40, (W - total) // 2)
        for i, (text, action, enabled) in enumerate(rows):
            is_primary = i == 0 and any(k in text for k in ('윷 뽑기', '던지기', '이동', '보상', '선택', '확정', '계속', '구매'))
            self.button(start + i * (width + gap), y, width, 38, text, action, enabled, primary=is_primary)

    def cycle_index(self, count):
        if count:
            self.play_index = (self.play_index + 1) % count
        self.key_route = None

    def toggle_pane(self, name):
        self.play_pane = '' if self.play_pane == name else name

    def quick_return(self, mode=''):
        return ('돌아가기', lambda: self.pane(mode), True)

    def _stick_upgrade_summary(self, item):
        upgrades = [row['bonus'] for row in self.game.data['stickUpgrade']['levels'] if row['level'] <= item['level']]
        if not upgrades:
            return ''
        chips = sum(row.get('chips', 0) for row in upgrades)
        mult = sum(row.get('addMult', 0) for row in upgrades)
        factor = math.prod(row.get('xMult', 1) for row in upgrades)
        parts = [p for p in (f'기본+{chips}' if chips else '', f'배율+{mult}' if mult else '', f'×{factor:g}' if factor != 1 else '') if p]
        return ' · '.join(parts)

    def compact_coin(self, uid, x, y):
        g, s = self.game, self.game.state
        item = g.item(uid)
        coin = g.sticks[item['type']]
        selected = uid in s['selected']
        t = time.monotonic() - self.selection_fx[1] if self.selection_fx and self.selection_fx[0] == uid else 1
        if selected:
            y += 8 if self.reduced else round(8 * min(1, t / .15))
        self.box(x, y, 395, 92, (47, 72, 60) if selected else (28, 46, 44))
        self.box(x, y, 395, 92, GOLD if selected else (106, 134, 122), False)
        self.text(x + 16, y + 52, str(coin['rank'] or 'J') + ('★' if coin.get('marked') else ''), GOLD, big=True)
        self.sprite_frame(self.coin_art(coin), 'front', x + 104, y + 46, 68)
        if selected and t < .28 and not self.reduced:
            self.sprite_frame('select', 'burst', x + 104, y + 46, 76, t / .28)
        level = f" +{item['level']}" if item['level'] else ''
        self.text(x + 150, y + 66, coin['name'] + level + (' · 선택됨' if selected else ''), INK, bold=True, max_w=236)
        up_text = self._stick_upgrade_summary(item)
        rk_tag = '만능 조커' if coin['rank'] is None else ('표시 빽도 (+4배)' if coin.get('marked') else f"숫자 {coin['rank']} · 공정 50:50")
        self.text(x + 150, y + 40, up_text or rk_tag, GOLD, small=True, max_w=236)
        hint = ('가장 큰 숫자 족보 자동 대체' if coin['rank'] is None
                else '단독 앞면 시 빽도 발동' if coin.get('marked')
                else '같은 숫자를 모아 족보 보너스 획득')
        self.text(x + 150, y + 16, hint, MUTED, small=True, max_w=236)

    def compact_pick(self, uid):
        g, s = self.game, self.game.state
        if uid not in s['selected'] and len(s['selected']) + len(s.get('rolled', [])) >= g.rules['sticksPerToss']:
            self.announce('윷 결과 슬롯이 찼습니다. 선택한 패를 다시 눌러 해제할 수 있습니다.')
            return
        g.select(uid)
        self.selection_fx = (uid, time.monotonic()) if uid in s['selected'] else None
        if self.selection_fx and len(s['selected']) + len(s.get('rolled', [])) == g.rules['sticksPerToss']:
            self.announce('윷 결과 슬롯 준비 완료')

    def hand_layout(self):
        count = len(self.game.state['hand'])
        if not count:
            return
        columns = min(count, 8)
        rows = max(1, (count + 7) // 8)
        gap = 8
        width = min(128, (1064 - gap * (columns - 1)) // max(1, columns))
        total_w = columns * width + gap * (columns - 1)
        start_x = 168 + max(0, (1064 - total_w) // 2)
        height = 122 if rows == 1 else (126 - 6 * (rows - 1)) // rows
        for i, uid in enumerate(self.game.state['hand']):
            col, row = i % 8, i // 8
            x = start_x + col * (width + gap)
            y = 74 if rows == 1 else (206 - height - row * (height + 6))
            yield i, uid, x, y, width, height

    def card_quick_tag(self, coin, item):
        if coin['rank'] is None:
            return ('만능 숫자', (58, 50, 22), (255, 228, 156))
        if coin.get('marked'):
            return ('빽도 +4배', (168, 48, 36), (255, 240, 232))
        cond = {'flat': '앞 ', 'back': '뒤 '}.get(coin['trigger'], '')
        if coin['xMult'] != 1:
            return (f"{cond}×{coin['xMult']:g}", (222, 186, 108), (78, 48, 6))
        if coin['addMult']:
            return (f"{cond}배+{coin['addMult']}", (228, 178, 134), (116, 48, 12))
        if coin['chips']:
            return (f"{cond}+{coin['chips']}칩", (196, 224, 208), (20, 86, 60))
        return (f"강화 +{item['level']}" if item['level'] else '기본 윷', (222, 208, 182), (74, 62, 46))

    def resonance_max_factor(self, match_count):
        table = self.game.data['coinRules'].get('faceResonance', {'2': 1.15, '3': 1.3, '4': 1.5})
        return table.get(str(min(4, max(2, match_count))), 1.15)

    def draw_flying_card(self, cx, cy, w, h, angle):
        image = self.load_card_back()
        if image is not None and hasattr(image, 'clip_composite_draw'):
            image.clip_composite_draw(0, 0, image.w, image.h, math.radians(angle), '', round(cx), round(cy), round(w), round(h))
        elif image is not None and hasattr(image, 'draw'):
            image.draw(round(cx), round(cy), round(w), round(h))
        else:
            x, y = round(cx - w / 2), round(cy - h / 2)
            self.box(x, y, round(w), round(h), (24, 52, 50))
            self.box(x, y, round(w), round(h), GOLD, False)
            self.sprite_frame('coin', 'back', cx, cy, round(min(w, h) * .62), angle=angle)

    def hand_cards(self, now, selecting=False, dealing=False):
        g, s = self.game, self.game.state
        syn = self.vm.hand_synergy(g) if selecting else None
        fresh_uids, fresh_at = self.fresh_reveal
        fresh_age = now - fresh_at if fresh_uids else 1.0
        for i, uid, x, y, width, height in self.hand_layout():
            if dealing and uid in s['last_draw']:
                count = len(s['last_draw'])
                order = s['last_draw'].index(uid)
                end = self.drawing_until - DEAL_STAGGER * (count - 1 - order)
                progress = 1. if self.reduced else max(0., min(1., 1. - (end - now) / DEAL_FLIGHT))
                if progress > 0:
                    eased = 1. - (1. - progress) ** 3
                    tx, ty = x + width / 2, y + height / 2
                    cx = 94 + (tx - 94) * eased
                    cy = 152 + (ty - 152) * eased + math.sin(progress * math.pi) * 44
                    scale = .68 + .32 * eased
                    self.draw_flying_card(cx, cy, width * scale, height * scale, -18 * (1. - eased))
                continue
            item = g.item(uid)
            coin = g.sticks[item['type']]
            selected = uid in s['selected']
            is_joker = coin['rank'] is None
            is_marked = coin.get('marked', False)
            is_matched = bool(selected and syn and uid in syn['matched_uids'])
            tier = syn['tier'] if is_matched else 0
            rec = None if (selected or not syn or not self.show_recommendations) else syn['recommended'].get(uid)
            open_pair = bool(self.show_recommendations and not selected and not rec and syn and syn['total'] == 0 and syn['opening_hint'] and uid in syn['opening_hint']['uids'])
            age = now - self.selection_fx[1] if self.selection_fx and self.selection_fx[0] == uid else 1
            lift = (12 if self.reduced else round(12 * min(1, age / .15))) if selected else 0
            if not self.reduced and uid in fresh_uids and fresh_age < .26:
                lift += round(math.sin((fresh_age / .26) * math.pi) * 10)
            cy_card = y + lift
            hot = selecting and x <= self.mouse[0] <= x + width and cy_card <= self.mouse[1] <= cy_card + height
            # Luminous ambient card glow for combo cards (matching HTML Balatro glow)
            if (selected and tier >= 2) or rec:
                self.draw_ui_img('fx-card-glow.png', x - 10, cy_card - 10, width + 20, height + 20)
            # Keep the number and name readable over the same quiet surface.
            self.box(x + 4, cy_card - 4, width, height, (8, 18, 19))
            if is_joker:
                fill, inner, border, name_ink, sub_ink = (45, 53, 90), EDGE, GOLD, INK, GOLD
                tag_bg, tag_ink = GOLD, DARK_INK
            elif is_marked:
                fill, inner, border, name_ink, sub_ink = PANEL, EDGE, CORAL, INK, MUTED
                tag_bg, tag_ink = CORAL, DARK_INK
            else:
                fill, inner, border, name_ink, sub_ink = PANEL, EDGE, BLUE, INK, MUTED
                tag_bg, tag_ink = NAVY, MUTED
            outer_rim = None
            if selected:
                if tier >= 4:
                    border, outer_rim = (255, 92, 114), (255, 218, 112)
                elif tier == 3:
                    border, outer_rim = (255, 148, 66), (255, 196, 108)
                elif tier == 2:
                    border, outer_rim = (255, 212, 92), (242, 178, 52)
                else:
                    border, outer_rim = (244, 205, 120), GOLD
            elif rec:
                border, outer_rim = (73, 182, 255), (42, 138, 214)
            elif open_pair:
                border = (107, 196, 245)
            elif hot:
                border = GOLD
            if not is_joker and self.draw_ui_img('ui-yut-card.png', x, cy_card, width, height):
                self.box(x, cy_card, width, height, border, False)
            else:
                self.box(x, cy_card, width, height, fill)
                self.box(x + 4, cy_card + 4, width - 8, height - 8, inner, False)
                self.box(x, cy_card, width, height, border, False)
            if outer_rim is not None:
                self.box(x - 1, cy_card - 1, width + 2, height + 2, border, False)
                self.box(x - 2, cy_card - 2, width + 4, height + 4, outer_rim, False)
            if selected:
                c_id = syn['combo']['id'] if (is_matched and syn and syn.get('combo')) else None
                if tier >= 4:
                    st_lbl, st_bg, st_bd = '★포카드', (212, 42, 72), (255, 240, 168)
                elif c_id == 'straight':
                    st_lbl, st_bg, st_bd = '4연속!', (224, 96, 28), (255, 211, 153)
                elif tier == 3:
                    st_lbl, st_bg, st_bd = '트리플!', (224, 96, 28), (255, 211, 153)
                elif c_id == 'twoPair':
                    st_lbl, st_bg, st_bd = '투페어', (196, 140, 24), (255, 234, 156)
                elif tier == 2:
                    st_lbl, st_bg, st_bd = '페어', (196, 140, 24), (255, 234, 156)
                else:
                    st_lbl, st_bg, st_bd = '선택', (78, 93, 86), (217, 196, 150)
                bw = min(width - 2, max(58, self._text_size(st_lbl, small=True)[0] + 16))
                bx_s, by_s = x + (width - bw) // 2, cy_card + height - 1
                self.box(bx_s, by_s, bw, 22, st_bg)
                self.box(bx_s, by_s, bw, 22, st_bd, False)
                self.text_in_box(bx_s, by_s, bw, 22, st_lbl, (255, 250, 238), small=True, pad=3)
            elif rec:
                lbl = rec['label']
                bw = min(width + 4, max(68, self._text_size(lbl, small=True)[0] + 14))
                bx_s, by_s = x + (width - bw) // 2, cy_card + height - 1
                rec_bg = (30, 128, 224) if rec['next'] >= 3 else (24, 112, 188)
                self.box(bx_s, by_s, bw, 22, rec_bg)
                self.box(bx_s, by_s, bw, 22, (150, 220, 255), False)
                self.text_in_box(bx_s, by_s, bw, 22, lbl, (240, 249, 255), small=True, pad=4)
            elif open_pair:
                oh = syn['opening_hint']
                lbl = f"{oh.get('combo_name', '짝')} 후보" if oh.get('combo_id') in ('straight', 'twoPair', 'three', 'four') else f"짝 {oh['count']}장"
                bw = min(width + 2, max(66, self._text_size(lbl, small=True)[0] + 14))
                bx_s, by_s = x + (width - bw) // 2, cy_card + height - 1
                self.box(bx_s, by_s, bw, 21, (19, 64, 98))
                self.box(bx_s, by_s, bw, 21, (116, 201, 247), False)
                self.text_in_box(bx_s, by_s, bw, 21, lbl, (216, 242, 255), small=True, pad=3)
            rank = str(coin['rank'] or 'J') + ('★' if is_marked else '')
            rw_t = 34 if len(rank) > 1 else 26
            self.box(x + 6, cy_card + height - 28, rw_t, 22, tag_bg)
            self.text_in_box(x + 6, cy_card + height - 28, rw_t, 22, rank, tag_ink, small=True, pad=2)
            badge = '만능' if is_joker else ('빽도' if is_marked else (f"+{item['level']}" if item['level'] else ''))
            if badge:
                bw_t = 40
                self.box(x + width - bw_t - 6, cy_card + height - 28, bw_t, 22, (38, 76, 80) if is_joker else (194, 69, 52) if is_marked else (226, 211, 176))
                self.text_in_box(x + width - bw_t - 6, cy_card + height - 28, bw_t, 22, badge, (255, 229, 163) if is_joker else (255, 244, 238) if is_marked else (31, 25, 19), small=True, pad=2)
            art_size = 48 if height >= 96 else 24
            self.sprite_frame(self.coin_art(coin), 'front', x + width // 2, cy_card + height // 2 + 2, art_size)
            if selected and age < .28 and not self.reduced:
                self.sprite_frame('select', 'burst', x + width // 2, cy_card + height // 2 + 2, art_size + 10, age / .28)
            level = f"+{item['level']}" if item['level'] else ''
            name_w = width - 12
            self.text_center(x + 6 + name_w / 2, cy_card + 15, coin['name'] + level, name_ink, bold=True, small=width < 112, max_w=name_w)
            self.card_hitboxes.append((x, cy_card, width, height, uid))
            if selecting:
                self.buttons.append((x, cy_card, width, height, lambda u=uid: self.compact_pick(u)))

    def open_coin_detail(self, uid):
        self.inspect_coin = uid
        self.inspect_started = time.monotonic()
        self.buttons.clear()

    def finish_card_click(self, force=False):
        if self.card_click is None:
            return
        uid, expiry, context = self.card_click
        if not force and time.monotonic() < expiry:
            return
        self.card_click = None
        state = self.game.state
        if (context == self.play_context and state['phase'] == 'SELECT' and uid in state['hand']
                and not self.inspect_coin and not self.play_pane and not self.action and not self.throw_until):
            self.activate(lambda: self.compact_pick(uid))

    def click_hand_card(self, uid):
        now = time.monotonic()
        if self.card_click:
            prev_uid, expiry, context = self.card_click
            if uid == prev_uid and now < expiry and self.play_context == context:
                self.card_click = None
                self.open_coin_detail(uid)
                return
            self.finish_card_click(force=True)
        self.card_click = (uid, now + .25, self.play_context)

    def coin_detail(self):
        g = self.game
        item = g.item(self.inspect_coin)
        coin = g.sticks[item['type']]
        self.buttons.clear()
        self.dim_background()
        self.panel_box(258, 227, 764, 446)
        level = f"강화 {item['level']}단계"
        rank = '조커' if coin['rank'] is None else f"숫자 {coin['rank']}"
        self.text(290, 622, coin['name'], INK, big=True, max_w=680)
        grades = {'basic': '기본', 'common': '일반', 'rare': '희귀', 'legendary': '전설'}
        grade = grades.get(coin.get('rarity'), '기본')
        self.text(290, 582, f"{rank} · {level} · {grade}", MUTED, max_w=695)
        progress = 1 if self.reduced else min(1, (time.monotonic() - self.inspect_started) / .24)
        width = max(2, round(136 * abs(1 - progress * 2)))
        back_x = 361 - width / 2
        if not self.draw_ui_img('yut-card-back.png', back_x, 344, width, 204):
            self.box(back_x, 344, width, 204, NAVY)
            self.box(back_x, 344, width, 204, BLUE, False)
        face = 'back' if progress >= .5 else 'front'
        self.sprite_frame(self.coin_art(coin), face, 361, 446, max(2, min(96, width)))
        front = g.front_probability(item['uid'])
        self.text(462, 540, '앞면', BLUE, bold=True)
        self.text(730, 540, '뒷면', CORAL, bold=True)
        self.text(462, 497, self._fmt_prob(front), INK, hero=True)
        self.text(730, 497, self._fmt_prob(1 - front), INK, hero=True)
        self.box(462, 466, 516, 6, CORAL)
        if front:
            self.box(462, 466, 516 * front, 6, BLUE)
        desc = coin.get('effect') or '윷패 조합에 숫자를 사용합니다.'
        self.lines(462, 429, desc, color=INK, max_w=516, line_h=26)
        upgrades = self._stick_upgrade_summary(item)
        if upgrades:
            self.text(462, 344, '강화 · ' + upgrades, GREEN, max_w=516)
        self.button(789, 254, 192, 46, '닫기 [Esc]', lambda: setattr(self, 'inspect_coin', None), primary=True)

    def compact_piece(self, group):
        self.choose_piece(group['ids'][0])
        self.pane()
        self.announce('이동할 말 ' + self.game.name(group))

    def compact_coin_tile(self, uid, x, y, w=272, h=164, label=None, callback=None, enabled=True, badge=''):
        g, s = self.game, self.game.state
        item = g.item(uid)
        coin = g.sticks[item['type']]
        selected = uid in s['selected']
        t = time.monotonic() - self.selection_fx[1] if self.selection_fx and self.selection_fx[0] == uid else 1
        if selected and badge == '':
            y += 6 if self.reduced else round(6 * min(1, t / .15))
        if not self.draw_ui_img('ui-card-surface.png', x, y, w, h):
            self.box(x, y, w, h, (47, 72, 60) if selected else (28, 46, 44))
            self.box(x, y, w, h, GOLD if selected else (96, 126, 118), False)
        elif selected:
            self.box(x, y, w, h, GOLD, False)
        self.text(x + 14, y + h - 30, str(coin['rank'] or 'J') + ('★' if coin.get('marked') else ''), GOLD, big=True)
        self.sprite_frame(self.coin_art(coin), 'front', x + 56, y + h - 76, 56)
        if selected and badge == '' and t < .28 and not self.reduced:
            self.sprite_frame('select', 'burst', x + 56, y + h - 76, 62, t / .28)
        level = f" +{item['level']}" if item['level'] else ''
        head = (badge + ' ' if badge else '') + coin['name'] + level
        self.text(x + 92, y + h - 26, head, GREEN if '[출전]' in badge else GOLD if '[보관]' in badge else INK, bold=True, max_w=w - 104)
        up_text = self._stick_upgrade_summary(item)
        rk_tag = '만능 숫자(조커)' if coin['rank'] is None else ('표시 빽도 (+4배)' if coin.get('marked') else f"숫자 {coin['rank']}")
        self.text(x + 92, y + h - 54, up_text or rk_tag, GOLD, small=True, max_w=w - 104)
        hint = ('최고 숫자 족보 자동 대체' if coin['rank'] is None
                else '단독 앞면 시 빽도 발동' if coin.get('marked')
                else f"보유 #{uid} · 강화 Lv.{item['level']}")
        self.text(x + 92, y + h - 80, hint, MUTED, small=True, max_w=w - 104)
        if label and callback:
            self.button(x + 12, y + 12, w - 24, 34, label, callback, enabled)

    def compact_help(self):
        rules = self.game.data['coinRules']
        self.panel_box(160, 24, 960, 246, (20, 38, 36), (132, 162, 146), (62, 92, 84))
        if self.play_pane == 'hands':
            self.text(192, 236, '족보표 · 윷 족보 + 숫자 족보', GOLD, True)
            self.text_right(1088, 236, 'H 또는 Esc로 닫기', MUTED, small=True)
            hands = self.game.data['hands']
            for idx, h in enumerate(hands[:6]):
                cx = 192 + idx * 148
                self.box(cx, 176, 138, 44, (30, 56, 50))
                self.box(cx, 176, 138, 44, (86, 120, 108), False)
                self.text(cx + 12, 200, f"{h['name']} · {'뒤1' if h['move'] < 0 else str(h['move']) + '칸'}", GOLD)
                self.text(cx + 12, 182, f"+{h['chips']}칩 ×{h['mult']:g}", INK)
            active = [p for p in rules['poker'] if not rules.get('matchCountOnly') or p['id'] in ('four', 'three', 'pair')]
            n_act = max(1, len(active))
            gap_p = 10
            card_w = (896 - gap_p * (n_act - 1)) // n_act
            for i, row in enumerate(active):
                cx = 192 + i * (card_w + gap_p)
                bonus = [b for b in (f"기본 +{row['n']}" if row['n'] else '', f"배율 +{row['m']}" if row['m'] else '', f"×{row['x']:g}" if row['x'] != 1 else '') if b]
                self.box(cx, 106, card_w, 54, (28, 52, 48))
                self.box(cx, 106, card_w, 54, (96, 132, 118), False)
                self.text(cx + 10, 140, row.get('label', row['name']), GOLD, bold=True, small=n_act > 3, max_w=card_w - 20)
                self.text(cx + 10, 118, ' · '.join(bonus), INK, small=n_act > 3, max_w=card_w - 20)
            rule_note = '조커(J)는 가장 점수가 큰 숫자 족보에 필요한 숫자를 자동으로 대신합니다.' + ('' if rules.get('matchCountOnly') else ' (4연속·투페어 활성)')
            self.text(192, 84, rule_note, MUTED, max_w=896)
            self.quick_actions([
                ('점수 공식 보기', lambda: self.pane('points'), True),
                ('추천 표시 ' + ('ON [G]' if self.show_recommendations else 'OFF [G]'), self.toggle_recommendations, True),
                ('닫기 [Esc/H]', lambda: self.pane(self.help_return), True),
            ], y=36, width=212)
            return
        elif self.play_pane == 'sources':
            value = (self.game.state.get('roll_detail') or {}).get('value') or {}
            rows = value.get('lines', [])
            pages = max(1, (len(rows) + 3) // 4)
            page = self.play_index % pages
            self.text(192, 236, f'직전 투척 내역 ({page + 1}/{pages})', GOLD, True)
            for i, (name, chips, mult, factor) in enumerate(rows[page * 4:page * 4 + 4]):
                parts = [p for p in (f'기본 {chips:+g}' if chips else '', f'배율 {mult:+g}' if mult else '', f'추가 ×{factor:g}' if factor != 1 else '') if p]
                self.text(192, 196 - i * 28, f"{name}   ·   " + (' · '.join(parts) or '효과 없음'), INK)
            self.quick_actions([('다음 항목', lambda: self.cycle_index(pages), pages > 1), self.quick_return('points')], y=36)
            return
        else:
            self.text(192, 236, '점수 공식', GOLD, True)
            boxes = [('기본점수', '윷 족보 + 숫자 족보', (32, 58, 52), (96, 132, 118)),
                     ('배율', '윷 배율 + 숫자 족보', (32, 58, 52), (96, 132, 118)),
                     ('추가배율', '숫자 족보 · 업기', (32, 58, 52), (96, 132, 118)),
                     ('말 보유점수', '완주 시 목표 합산', (59, 46, 25), GOLD)]
            for idx, (title, sub, bg, bd) in enumerate(boxes):
                cx = 192 + idx * 230
                self.box(cx, 166, 198, 52, bg)
                self.box(cx, 166, 198, 52, bd, False)
                self.text(cx + 14, 196, title, GOLD)
                self.text(cx + 14, 176, sub, INK)
                if idx < 3:
                    self.text(cx + 208, 186, '×' if idx < 2 else '=', GOLD, True)
            self.text(192, 136, '1. 같은 숫자 패를 모을수록 숫자 족보가 커지고, 윷 족보와 합쳐져 점수를 얻습니다.', INK)
            self.text(192, 112, '2. 얻은 점수는 말에 쌓이며, 말이 완주해야 목표 점수에 더해집니다.', INK)
            value = (self.game.state.get('roll_detail') or {}).get('value')
            actions = [('족보표 보기', lambda: self.pane('hands'), True)]
            if value:
                self.text(192, 86, f"직전 투척: {value['n']:,} × {value['m']:g} × {value['x']:.2f} = +{value['gain']:,}점", GOLD)
                if value.get('lines'):
                    actions.insert(0, ('직전 투척 상세', lambda: self.pane('sources'), True))
            actions.append(('닫기 [Esc]', lambda: self.pane(self.help_return), True))
            self.quick_actions(actions, y=36)

    def compact_hand(self, now):
        g, s = self.game, self.game.state
        phase = s['phase']
        if self.action or self.throw_until:
            return
        area = self.play_pane
        if area in ('hands', 'points', 'sources'):
            self.compact_help()
        elif phase == 'MOVE':
            options = g.route_options()
            if not options:
                return
            active = g.active()
            lim = g.move_limit(s['pieces'][g.carrier(active)]) if active else g.move_range['default']
            hand = s['pending']['hand']
            selected_dest = self.key_route if self.key_route in options else options[0]
            if self.key_route in options:
                self.hover_path = self.preview_route(self.key_route)
            pages = max(1, (len(options) + 5) // 6)
            page = self.play_index % pages
            visible = options[page * 6:page * 6 + 6]
            if not self.draw_ui_img('ui-hand-tray.png', 24, 16, 1232, 256):
                self.panel_box(24, 16, 1232, 256, (16, 31, 30), (74, 108, 98), (38, 64, 58))
            self.text(46, 254, f"도착점 선택 · {hand['name']} (상한 {lim}칸 · 후보 {len(options)}곳)", GOLD, bold=True)
            self.text_right(1240, 254, '지도에서 빛나는 칸을 누르거나 아래 후보를 선택하세요 (M: 확대·축소)', MUTED, max_w=640)
            projection = self.preview_route(selected_dest)
            can_stack = lambda pos: pos not in (None, 'END') and any(other['id'] != active['id'] and g.same(other['pos'], pos) for other in g.living())
            stacks_now = can_stack(projection['arrival'])
            special_map = {g.physical(t['pos']): next(st for st in g.data['specialTiles'] if st['id'] == t['type']) for t in g.plan_now()['tiles']}
            loss_set = set(g.loss_nodes)
            field_info = g.field()
            def route_tile_summary(proj):
                hits, seen_sp = [], set()
                for step in proj['path']:
                    sp = special_map.get(g.physical(step['pos']))
                    if sp and sp['id'] not in seen_sp:
                        seen_sp.add(sp['id'])
                        hits.append(f"{sp['name']}({sp['effect']})")
                if hits:
                    return '특수칸: ' + ', '.join(hits[:2])
                arr = proj['arrival']
                if arr in loss_set:
                    return f"감점 칸 ({g.data['normalTiles']['loss']:+d}점)"
                if arr in ('G', 'END'):
                    return '완주 관문 돌파 · 정산 구간'
                if arr not in (None, '0', 'J', 'C'):
                    return f"일반 칸 (+{g.data['normalTiles']['gain']}점)"
                return '특수 칸 효과 없음'
            self.box(46, 74, 368, 152, (46, 39, 19) if stacks_now else (16, 30, 32))
            self.box(46, 74, 368, 152, GOLD if stacks_now else (96, 134, 122), False)
            self.text(62, 206, f"{self.label_pos(projection['arrival'])} · {len(projection['path'])}칸" + (' ★업기!' if stacks_now else ''), GOLD, bold=True, max_w=338)
            self.text(62, 178, f"예상 보유 {projection['before']:,} -> {projection['after']:,}점", INK, bold=True, max_w=338)
            self.text(62, 152, ('★ 업기 합류로 보유점수 증폭!' if stacks_now else f"교전 {len(projection['state']['events'])}회 · 완주 정산 +{projection['score_gain']:,}"), GREEN if stacks_now else MUTED, small=True, max_w=338)
            self.text(62, 126, route_tile_summary(projection), (255, 224, 148) if any(g.physical(st['pos']) in special_map for st in projection['path']) else (255, 168, 156) if projection['arrival'] in loss_set else INK, small=True, max_w=338)
            self.text(62, 100, f"판 효과: {field_info['name']} · 말 {g.name(active)} ({g.weight(active):,}점)" if active else f"판 효과: {field_info['name']}", MUTED, small=True, max_w=338)
            for idx, dest in enumerate(visible):
                proj = self.preview_route(dest)
                cx = 430 + (idx % 3) * 268
                cy = 158 - (idx // 3) * 74
                picked = self.key_route == dest
                stacks = can_stack(proj['arrival'])
                has_sp = any(g.physical(st['pos']) in special_map for st in proj['path'])
                mark = (' ★업기' if stacks else ' [교전]' if proj['state']['events'] else ' ★완주' if proj['arrival'] in ('G', 'END')
                        else ' [특수]' if has_sp else ' [-5]' if proj['arrival'] in loss_set else '')
                title = f"{idx + 1}  {self.label_pos(dest)} · {len(proj['path'])}칸{mark}"
                self.button(cx, cy, 256, 62, title, lambda d=dest: self.pick_destination(d), primary=picked)
                if picked or stacks:
                    self.box(cx - 1, cy - 1, 258, 64, GOLD if picked else GREEN, False)
            actions = [('이 칸으로 이동', lambda d=selected_dest: self.move(d), True)]
            if pages > 1:
                actions.append(('이전 도착', lambda: setattr(self, 'play_index', (page - 1) % pages), True))
                actions.append((f'다음 도착 ({page + 1}/{pages})', lambda: self.cycle_index(pages), True))
            actions.append(('경로 닫기' if self.key_route in options else '경로 보기',
                            lambda d=selected_dest: setattr(self, 'key_route', '' if self.key_route in options else d), True))
            self.quick_actions(actions, y=24, width=216, gap=14)
        elif area == 'menu':
            can_piece = not s.get('rolled') and phase in ('DRAW', 'SELECT')
            self.panel_box(180, 30, 920, 234, (20, 38, 36), (132, 162, 146), (62, 92, 84))
            self.text(212, 230, '행동 메뉴', GOLD, True)
            cards = [
                ('족보표 [H]', '이동 칸수와 같은 숫자 보너스 확인', lambda: self.open_hands_help('menu'), True),
                ('점수 공식', '기본점수 × 배율 계산과 직전 내역', lambda: self.pane('points'), True),
                ('말 바꾸기', '이번 턴에 움직일 말 고르기' if can_piece else '던지는 중에는 변경 불가', lambda: self.pane('piece'), can_piece),
            ]
            for idx, (title, sub, cb, enabled) in enumerate(cards):
                cx = 212 + idx * 292
                hot = enabled and cx <= self.mouse[0] <= cx + 276 and 112 <= self.mouse[1] <= 204
                self.box(cx + 3, 109, 276, 92, (9, 17, 18))
                self.box(cx, 112, 276, 92, (42, 72, 66) if hot else (28, 50, 46) if enabled else (24, 34, 37))
                self.box(cx, 112, 276, 92, GOLD if hot else (102, 134, 122) if enabled else (62, 74, 78), False)
                self.text(cx + 16, 172, f'{idx + 1}. {title}', GOLD if enabled else MUTED, True)
                self.text(cx + 16, 134, sub, INK if enabled else (110, 120, 128))
                if enabled:
                    self.buttons.append((cx, 112, 276, 92, cb))
            self.quick_actions([
                ('추천 표시 ' + ('ON [G]' if self.show_recommendations else 'OFF [G]'), self.toggle_recommendations, True),
                ('동작 줄이기 ' + ('ON' if self.reduced else 'OFF'), self.toggle_motion, True),
                ('개발자 보기', lambda: setattr(self, 'developer', True), True),
                self.quick_return(),
            ], y=46, width=204, gap=12)
        elif area == 'piece':
            groups = g.living()
            active = g.active()
            self.text(110, 236, '움직일 말 선택', GOLD, True)
            if groups:
                for idx, group in enumerate(groups[:4]):
                    x = 110 + idx * 268
                    is_cur = active and group['id'] == active['id']
                    self.box(x, 114, 252, 106, (44, 68, 58) if is_cur else (34, 52, 50))
                    self.box(x, 114, 252, 106, GOLD if is_cur else MUTED, False)
                    self.text(x + 16, 190, f"말 {g.name(group)} · {self.label_pos(group['pos'])}", GOLD if is_cur else INK, True)
                    self.text(x + 16, 162, f"보유 {g.weight(group):,}점", MUTED)
                    self.button(x + 14, 122, 224, 30, '현재 선택됨' if is_cur else '이 말을 움직이기',
                                lambda grp=group: self.compact_piece(grp), not is_cur)
            self.quick_actions([self.quick_return()], y=54)
        elif phase == 'DRAW':
            if not self.draw_ui_img('ui-hand-tray.png', 24, 16, 1232, 256):
                self.panel_box(24, 16, 1232, 256, (16, 31, 30), (74, 108, 98), (38, 64, 58))
            self.draw_deck_cover(46, 90, 94, 130, clickable=True, count=len(s['draw']))
            self.text(46, 248, '다음 행동 · 윷 뽑기', GREEN, big=True)
            if s['hand']:
                self.hand_cards(now)
            else:
                cue = '조커가 든 첫 손패를 뽑아 길을 여세요.' if (s['round'] == 0 and s['turn'] == 0 and g.data['onboarding'].get('opening')) else '왼쪽 덱이나 아래 버튼으로 부족한 윷을 뽑으세요.'
                self.text(204, 174, cue, INK, True)
                self.text(204, 138, '윷 네 개를 채운 다음, 지도에서 도착할 칸을 고르세요.', MUTED)
                if s['round'] == 0 and s['turn'] == 0 and self.opening_cue_until > now:
                    self.text(204, 108, '첫 길목 · 1번 칸에 도깨비 길잡이', CORAL, max_w=492)
            self.quick_actions([
                ('윷 뽑기 [Space]', self.primary, True),
                ('족보 보기 [H]', lambda: self.open_hands_help(''), True),
                ('추천 ' + ('ON [G]' if self.show_recommendations else 'OFF [G]'), self.toggle_recommendations, True),
                ('메뉴', lambda: self.pane('menu'), True),
            ], y=24, width=194, gap=12)
        elif phase == 'REVEAL':
            if now >= self.drawing_until:
                self.fresh_reveal = (set(s['last_draw']), now)
                g.reveal_hand()
            else:
                if not self.draw_ui_img('ui-hand-tray.png', 24, 16, 1232, 256):
                    self.panel_box(24, 16, 1232, 256, (16, 31, 30), (74, 108, 98), (38, 64, 58))
                self.draw_deck_cover(46, 90, 94, 130, clickable=False, count=len(s['draw']))
                self.hand_cards(now, dealing=True)
                self.text(46, 254, '덱에서 손패로 윷을 뽑는 중...', GOLD, bold=True)
        elif phase == 'SELECT':
            if not self.draw_ui_img('ui-hand-tray.png', 24, 16, 1232, 256):
                self.panel_box(24, 16, 1232, 256, (16, 31, 30), (74, 108, 98), (38, 64, 58))
            self.draw_deck_cover(46, 90, 94, 130, clickable=False, count=len(s['draw']))
            selected = len(s['selected'])
            filled = len(s.get('rolled', []))
            capacity = g.rules['sticksPerToss']
            active = g.active()
            syn = self.vm.hand_synergy(g)
            pb = None if filled else g.piggyback_plan()
            is_res = bool(pb and active and active['pos'] is None)
            # Clean unified top header strip (y=236..270) — strictly separated from cards (y<=224)
            hdr_left = f"손패 · 말 {g.name(active) if active else '-'}" + (' (출발 대기)' if is_res else '') + f"  ({syn['total']}/{capacity})"
            self.text(46, 254, hdr_left, GOLD, bold=True)
            if pb:
                if is_res:
                    msg = f"★ 업기 대기 -> 말 {g.name(pb['lead'])}({self.label_pos(pb['lead']['pos'])}) 합류 시 +{pb['support_bonus_pct']}%!"
                    self.text_center(680, 254, msg, GOLD, bold=True, max_w=540)
                    self.button(1002, 240, 238, 28, f"앞선 말 {g.name(pb['lead'])} 계속", lambda grp=pb['lead']: self.compact_piece(grp))
                else:
                    msg = f"대기 말 {g.name(pb['reserve'])} 출발 -> 말 {g.name(pb['lead'])}에 업기 (+{pb['support_bonus_pct']}%)"
                    self.text_center(680, 254, msg, GREEN, bold=True, max_w=540)
                    self.button(992, 240, 248, 28, f"+ 말 {g.name(pb['reserve'])} 출발 (업기)", lambda grp=pb['reserve']: self.compact_piece(grp), primary=True)
            else:
                if syn['total'] == capacity:
                    c_lbl = syn['combo']['name'] if syn.get('combo') else '단일'
                    hint_txt = f"4장 준비 완료 ({c_lbl}) · 왼쪽 슬롯에서 윷 족보별 점수를 확인하고 던지세요."
                    hint_col = GREEN
                elif not self.show_recommendations:
                    c_lbl = syn['combo']['name'] if syn.get('combo') else ('단일' if syn['total'] else '미선택')
                    hint_txt = f"추천 꺼짐 · 현재 조합: {c_lbl} (H: 족보표 · G: 추천 켜기)"
                    hint_col = MUTED
                elif syn.get('guide'):
                    hint_txt = syn['guide']
                    hint_col = (124, 208, 255)
                elif syn['recommended']:
                    hint_txt = '파란 표시 패를 추가하면 숫자 족보가 승격됩니다.'
                    hint_col = (124, 208, 255)
                elif syn['total'] == 0 and syn['opening_hint']:
                    h = syn['opening_hint']
                    hint_txt = f"손패에 {h.get('combo_name', '짝')} 후보 ({h['count']}장) 보유"
                    hint_col = (124, 208, 255)
                else:
                    hint_txt = '같은 숫자를 모으면 숫자 족보 점수가 올라갑니다.'
                    hint_col = MUTED
                self.text_right(1240, 254, hint_txt, hint_col, max_w=820)
            self.hand_cards(now, selecting=True)
            self.text(46, 70, '클릭 선택 · 더블 클릭 상세', MUTED, small=True, max_w=270)
            actions = [
                (f'{selected}개 던지기 [Space]', self.toss, bool(selected and active and s['tosses'] > 0)),
                (f"교체 · {s['swaps']}회 [R]", self.compact_swap, bool(selected and s['swaps'] and not filled)),
                ('족보 보기 [H]', lambda: self.open_hands_help(''), True),
                ('추천 ' + ('ON [G]' if self.show_recommendations else 'OFF [G]'), self.toggle_recommendations, True),
            ]
            if not filled and len(g.living()) > 1:
                lbl_p = f"+ 말 {g.name(pb['reserve'])} 출발" if (pb and not is_res) else f"말 바꾸기 ({g.name(active) if active else '-'})"
                actions.append((lbl_p, lambda: self.pane('piece'), True))
            actions.append(('메뉴', lambda: self.pane('menu'), True))
            btn_w = 176 if len(actions) >= 6 else 188
            self.quick_actions(actions, y=28, width=btn_w, gap=8 if len(actions) >= 6 else 10)

    def compact_swap(self):
        self.game.swap()
        self.pane()

    def draw_lock_overlay(self, x, y, w, h, cx, cy):
        from pico2d import pico2d as canvas
        canvas.SDL_SetRenderDrawBlendMode(canvas.renderer, canvas.SDL_BLENDMODE_BLEND)
        try:
            self.p.draw_rectangle(round(x), round(y), round(x + w), round(y + h), 10, 15, 19, 148, filled=True)
        finally:
            canvas.SDL_SetRenderDrawBlendMode(canvas.renderer, canvas.SDL_BLENDMODE_NONE)
        lock_img = self.load_ui_asset('lock-seal.png')
        if lock_img is not None and hasattr(lock_img, 'draw'):
            lock_img.draw(round(cx), round(cy), 76, 76)
            return
        self.box(cx - 13, cy + 4, 26, 20, GOLD, False)
        self.box(cx - 20, cy - 22, 40, 28, (24, 34, 48))
        self.box(cx - 20, cy - 22, 40, 28, GOLD, False)
        self.box(cx - 4, cy - 10, 8, 8, GOLD)

    def round_picker(self):
        g, s = self.game, self.game.state
        cards = g.round_cards()
        available = [card for card in cards if card['available']]
        if not available:
            self.round_lock(cards)
            return
        types = dict(normal='일반', elite='정예', boss='보스')
        sprites = dict(normal='goblin', elite='tiger', boss='reaper')
        accents = dict(normal=(92, 181, 154), elite=(234, 183, 79), boss=(223, 91, 76))
        self.panel_box(58, 244, 1164, 604, (14, 27, 29), (148, 126, 82), (46, 74, 68))
        # Header bar + unlock feedback + Reroll box
        self.text(94, 796, f"{g.row['act']}막 라운드 선택", INK, big=True)
        done_ids = [c['id'] for c in cards if c['done']]
        avail_ids = [c['id'] for c in available]
        if done_ids and avail_ids:
            unlock_msg = f"{'·'.join(done_ids)} 완료 → {', '.join(avail_ids)} 해금!"
            self.text_center(640, 796, unlock_msg, GREEN, bold=True, max_w=540)
        elif g.row['act'] > 1 and not done_ids:
            self.text_center(640, 796, f"{g.row['act'] - 1}막 통과 → {g.row['act']}막 진입!", GOLD, bold=True, max_w=540)
        else:
            self.text_center(640, 796, '1-1 일반 → 1-2 정예 → 1-3 보스 순으로 해금됩니다.', MUTED, small=True, max_w=540)
        self.box(1024, 778, 162, 36, (16, 30, 32))
        self.box(1024, 778, 162, 36, GOLD, False)
        self.text_in_box(1024, 778, 162, 36, f"초기화권  {s['round_rerolls']}", GOLD, bold=True)
        # 3-step Act progress track (3 equal centered columns)
        self.box(94, 722, 1092, 38, (10, 20, 22))
        self.box(94, 722, 1092, 38, (54, 78, 74), False)
        for idx, card in enumerate(cards):
            col_x = 94 + idx * 364
            mark = '[완료]' if card['done'] else ('[진행]' if card['available'] else '[잠김]')
            col = GREEN if card['done'] else (GOLD if card['available'] else MUTED)
            self.text_in_box(col_x, 722, 364, 38, f"{mark}  {card['id']} {types[card['type']]} · {card['map_name']}", col, bold=card['available'], small=True)
        # 3 Balatro-style Blind cards
        start = (W - (368 * len(cards) - 12)) // 2
        open_slot = 0
        for slot, card in enumerate(cards):
            x = start + slot * 368
            locked_card = not card['done'] and not card['available']
            accent = accents[card['type']]
            hot = card['available'] and x <= self.mouse[0] <= x + 356 and 296 <= self.mouse[1] <= 700
            bg = (22, 44, 40) if card['done'] else (20, 29, 32) if locked_card else (25, 45, 45)
            border = (92, 164, 126) if card['done'] else (84, 96, 104) if locked_card else (GOLD if hot else accent)
            self.box(x + 4, 291, 356, 404, (7, 14, 15))
            if not self.draw_ui_img('ui-card-surface.png', x, 296, 356, 404):
                self.box(x, 296, 356, 404, bg)
                self.box(x, 296, 356, 404, border, False)
            if hot:
                self.box(x + 2, 298, 352, 400, GOLD, False)
            # Top Blind ribbon (cleanly inset inside rounded card frame)
            self.box(x + 12, 648, 332, 42, (18, 25, 29) if locked_card else (14, 28, 30))
            self.box(x + 12, 648, 332, 2, EDGE if locked_card else GREEN)
            self.text(x + 24, 669, card['id'] + ' · ' + card['map_name'], MUTED if locked_card else (250, 240, 216), bold=True, max_w=236)
            self.box(x + 266, 657, 68, 24, (24, 32, 36) if locked_card else (14, 26, 28))
            self.box(x + 266, 657, 68, 24, (98, 110, 118) if locked_card else accent, False)
            self.text_in_box(x + 266, 657, 68, 24, types[card['type']], MUTED if locked_card else accent, bold=True, small=True, pad=4)
            # Enemy medallion
            self.sprite_frame(sprites[card['type']], 'idle', x + 178, 600, 68)
            # Hero Target Score + inline Reward / Condition pills
            self.text_center(x + 178, 546, '완주 목표', MUTED if locked_card else INK)
            self.text_center(x + 178, 516, f"{card['target']:,}점", MUTED if locked_card else INK, hero=True, max_w=320)
            if not self.draw_ui_img('ui-banner-goal.png', x + 16, 456, 158, 36):
                self.box(x + 16, 456, 158, 36, (24, 30, 34) if locked_card else (48, 38, 20))
                self.box(x + 16, 456, 158, 36, (82, 94, 102) if locked_card else GOLD, False)
            self.text_in_box(x + 16, 456, 158, 36, f"보상 +{card['reward']}냥", MUTED if locked_card else (255, 232, 152), bold=True, small=True, pad=8)
            if not self.draw_ui_img('ui-hud-plaque.png', x + 182, 456, 158, 36):
                self.box(x + 182, 456, 158, 36, (20, 26, 30) if locked_card else (16, 32, 34))
                self.box(x + 182, 456, 158, 36, (82, 94, 102) if locked_card else (94, 126, 118), False)
            self.text_in_box(x + 182, 456, 158, 36, card['condition'], MUTED if locked_card else INK, bold=not locked_card, small=True, pad=8)
            # Board variant & threat summary strip
            self.box(x + 16, 418, 324, 30, (16, 22, 26) if locked_card else (28, 24, 26))
            self.box(x + 16, 418, 324, 30, (66, 78, 86) if locked_card else (124, 86, 78), False)
            self.text_in_box(x + 16, 418, 324, 30, card['threat'], MUTED if locked_card else (246, 204, 186), small=True, pad=6)
            if card['done']:
                self.box(x + 18, 322, 320, 48, (20, 54, 42))
                self.box(x + 18, 322, 320, 48, GREEN, False)
                self.text_in_box(x + 18, 322, 320, 48, '클리어 완료', GREEN, bold=True)
            elif locked_card:
                self.draw_lock_overlay(x, 296, 356, 404, x + 178, 600)
                self.box(x + 18, 322, 320, 48, (14, 20, 24))
                self.box(x + 18, 322, 320, 48, (112, 124, 134), False)
                self.text_in_box(x + 18, 322, 320, 48, card['unlock'], GOLD, pad=8)
            else:
                open_slot += 1
                self.button(x + 18, 360, 320, 46, f"{open_slot}  {card['id']} 출전하기",
                            lambda index=card['index']: self.choose_round(index), primary=True)
                self.button(x + 18, 314, 320, 34, '조건 바꾸기 (초기화권 1)',
                            lambda index=card['index']: self.reroll_round_card(index), s['round_rerolls'] > 0)
        if self.notice_until > time.monotonic():
            self.text(94, 264, self.notice_text, GREEN)

    def choose_round(self, index):
        if self.game.choose_round(index):
            self.notice_until = 0

    def reroll_round_card(self, index):
        if self.game.reroll_round(index):
            card = next(card for card in self.game.round_cards() if card['index'] == index)
            self.announce(f"{card['id']} 조건 변경 · {card['condition']} · 남은 초기화권 {self.game.state['round_rerolls']}개")

    def round_lock(self, cards):
        self.buttons.clear()
        self.dim_background()
        self.panel_box(222, 272, 836, 372, (20, 38, 38), GOLD, (72, 102, 94))
        self.text(262, 598, '선택할 수 있는 라운드가 없습니다', GOLD, big=True)
        y = 550
        for card in cards:
            if card['unlock'] and not card['done']:
                self.text(262, y, card['id'] + ' · ' + card['unlock'], INK)
                y -= 28
        self.lines(262, 438, '라운드 선택 초기화로 진행 가능한 라운드를 다시 찾습니다. 초기화권은 사용하지 않습니다.', color=MUTED, max_w=756, line_h=24)
        if self.notice_until > time.monotonic():
            self.text(262, 386, self.notice_text, RED, max_w=756)
        self.button(262, 304, 290, 46, '1  라운드 선택 초기화', self.reset_round_picker, primary=True)
        self.button(568, 304, 232, 46, '2  타이틀로 돌아가기', lambda: setattr(self, 'splash', 'title'))

    def reset_round_picker(self):
        if self.game.reset_round_selection():
            self.announce('라운드 선택을 초기화했습니다.')
        else:
            self.announce('이 진행 상태에서 선택 가능한 라운드를 복구할 수 없습니다. 타이틀에서 새로 시작할 수 있습니다.')

    def round_refill(self):
        g, s = self.game, self.game.state
        if g.buy_round_refill():
            self.announce(f"라운드 초기화권 {s['round_rerolls']}개")

    def deck_reveal(self, now):
        g, s = self.game, self.game.state
        self.buttons.clear()
        self.dim_background()
        bottom = 198 if self.deck_summary_open else 300
        self.panel_box(190, bottom, 900, 700 - bottom)
        self.text(224, 653, f"{g.row['id']} 라운드 시작", INK, big=True)
        self.text(224, 603, f"완주 목표 {s['target']:,}점", INK, hero=True)
        deck = next((row for row in g.data['starterDecks'] if row['id'] == self.starter), None)
        self.text(224, 550, f"{deck['name'] if deck else '출전 덱'} · 윷 {len(s['deck'])}장", MUTED)
        self.text(224, 516, s['risk']['name'], MUTED, small=True)
        if self.deck_summary_open:
            contents = {}
            for uid in s['deck']:
                kind = g.item(uid)['type']
                contents[kind] = contents.get(kind, 0) + 1
            for idx, (kind, count) in enumerate(contents.items()):
                coin = g.sticks[kind]
                x, y = 224 + idx % 4 * 210, 480 - idx // 4 * 36
                self.text(x, y, f"{coin['name']} · {count}장", INK, small=True, max_w=198)
        self.button(224, bottom + 30, 206, 46, '덱 구성 닫기' if self.deck_summary_open else '출전 덱 보기',
                    lambda: setattr(self, 'deck_summary_open', not self.deck_summary_open))
        self.button(816, bottom + 30, 240, 46, '판으로 이동 [Space]', self.continue_round, primary=True)

    def compact_risk(self):
        g, s = self.game, self.game.state
        self.buttons.clear()
        self.panel_box(48, 200, 1184, 642, (16, 23, 27), (168, 138, 86), (56, 68, 72))
        self.text(84, 800, f"{g.row['id']} · 리스크 선택", INK, big=True)
        self.text_right(1196, 800, '얻는 것과 감수할 것을 비교해 증강 1개를 고르세요.', MUTED, max_w=540)
        self.box(84, 772, 1112, 1, (64, 84, 82))
        tiers = [('안정', (157, 199, 190)), ('도전', (242, 190, 84)), ('고위험', (245, 118, 98))]
        for idx, key in enumerate(s['risk_offers'][:3]):
            risk = next(row for row in g.data['riskChoices'] if row['id'] == key)
            tier_label, accent = tiers[min(2, risk['risk'])]
            x = 84 + idx * 376
            hot = x <= self.mouse[0] <= x + 360 and 286 <= self.mouse[1] <= 754
            self.box(x + 4, 281, 360, 468, (7, 11, 13))
            if not self.draw_ui_img('ui-risk-card.png', x, 286, 360, 468):
                self.box(x, 286, 360, 468, (22, 31, 36))
                self.box(x, 286, 360, 468, accent if hot else (96, 112, 118), False)
            self.box(x + 4, 300, 3, 438, accent)
            if hot:
                self.box(x + 2, 288, 356, 464, accent, False)
            # Top tier pill
            if not self.draw_ui_img('ui-chip-pill.png', x + 112, 712, 136, 28):
                self.box(x + 112, 712, 136, 28, (14, 22, 26))
                self.box(x + 112, 712, 136, 28, accent, False)
            self.text_in_box(x + 112, 712, 136, 28, tier_label, accent, bold=True, pad=6)
            # Unboxed emblem
            self.sprite_frame(('well', 'tax', 'thorns')[min(2, risk['risk'])], 'idle', x + 180, 662, 48)
            # Name + Target Banner
            self.text_center(x + 180, 600, f"{idx + 1}. {risk['name']}", (255, 246, 222), big=True, max_w=328)
            goal = math.floor(g.row['target'] * risk['targetX'] + .5)
            reward = max(1, math.floor(g.row['baseReward'] * risk['rewardX'] + .5))
            if not self.draw_ui_img('ui-banner-goal.png', x + 18, 548, 324, 38):
                self.box(x + 18, 548, 324, 38, (44, 36, 20))
                self.box(x + 18, 548, 324, 38, (156, 128, 68), False)
            self.text_in_box(x + 18, 548, 324, 38, f"목표 {goal:,}점 · 기본 +{reward:,}냥", INK, bold=True, pad=8)
            # Benefit & Risk strips with wrapped multi-line support (never clipped with '..')
            if not self.draw_ui_img('ui-banner-gain.png', x + 18, 468, 324, 70):
                self.box(x + 18, 468, 324, 70, (12, 36, 28))
                self.box(x + 18, 468, 4, 70, (89, 201, 150))
            self.text(x + 34, 520, '얻는 것', (144, 250, 196), small=True)
            self.lines(x + 34, 496, risk.get('upside', f"보상 ×{risk['rewardX']:g}"), color=(232, 255, 242), max_w=292, line_h=21, bold=True)
            if not self.draw_ui_img('ui-banner-risk.png', x + 18, 388, 324, 70):
                self.box(x + 18, 388, 324, 70, (46, 16, 20))
                self.box(x + 18, 388, 4, 70, (235, 107, 88))
            self.text(x + 34, 440, '감수할 것', (255, 162, 142), small=True)
            self.lines(x + 34, 416, risk.get('downside', f"목표 ×{risk['targetX']:g}"), color=(255, 232, 224), max_w=292, line_h=21, bold=True)
            if self.play_pane == 'risk-detail':
                self.box(x + 18, 350, 324, 38, NAVY)
                self.lines(x + 24, 380, risk['effect'], color=MUTED, max_w=312, small=True, line_h=14)
            self.button(x + 18, 300, 324, 48, f"{idx + 1}  이 증강 선택", lambda k=key: self.choose_risk(k), primary=True)
        self.quick_actions([
            ('상세 닫기' if self.play_pane == 'risk-detail' else '효과 상세 보기',
             lambda: self.toggle_pane('risk-detail'), True),
        ], y=224, width=220)

    def _shop_offer_status(self, offer):
        g, s = self.game, self.game.state
        product = g.product(offer)
        cost = g.price(product['price'])
        kind, key = offer['kind'], offer['ref']
        equip_cost = g.price(g.data['economy'].get('equipDeckCost', 1))
        if kind == 'stick':
            where = f"보유함 보관 ({len(s['collection'])}/{g.config['collectionMax']}) · 편입 {equip_cost}냥"
            after_note = f"구매 후 덱 편집→보유함에서 {equip_cost}냥에 출전 편입"
        elif kind == 'deckTrait':
            where = f"덱 특성 즉시 적용 ({len(s['deck_traits'])}/{g.rules['deckTraitSlots']})"
            after_note = '다음 라운드부터 덱 전체에 상시 적용'
        elif kind == 'pieceTrait':
            where = f"말 선택 부여 (보유 {len(s['templates'])}마리 · 슬롯 {g.rules['pieceTraitSlots']})"
            after_note = '구매 시 적용할 말을 선택합니다'
        else:
            where = f"부적 슬롯 즉시 적용 ({len(s['charms'])}/{g.rules['charmSlots']})"
            after_note = '다음 라운드부터 런 동안 상시 발동'
        if offer['sold']:
            return False, '판매 완료', where, ('보유함 보관됨 → 덱 편집에서 편입' if kind == 'stick' else '구매 및 적용 완료'), cost
        if s['coins'] < cost:
            return False, f"잔액 부족 ({cost - s['coins']}냥 더 필요)", where, after_note, cost
        if kind == 'stick' and len(s['collection']) >= g.config['collectionMax']:
            return False, f"보유함 가득 ({len(s['collection'])}/{g.config['collectionMax']})", where, after_note, cost
        if kind == 'deckTrait':
            if any(t['id'] == key for t in s['deck_traits']):
                return False, '이미 보유 중인 덱 특성', where, after_note, cost
            if len(s['deck_traits']) >= g.rules['deckTraitSlots']:
                return False, f"덱 특성 슬롯 가득 ({len(s['deck_traits'])}/{g.rules['deckTraitSlots']})", where, after_note, cost
        elif kind == 'pieceTrait':
            eligible = any(key not in t['traits'] and len(t['traits']) < g.rules['pieceTraitSlots'] for t in s['templates'])
            if not eligible:
                return False, '적용 가능한 말 없음 (중복/슬롯 가득)', where, after_note, cost
        elif kind == 'charm':
            if key in s['charms']:
                return False, '이미 보유 중인 부적', where, after_note, cost
            if len(s['charms']) >= g.rules['charmSlots']:
                return False, f"부적 슬롯 가득 ({len(s['charms'])}/{g.rules['charmSlots']})", where, after_note, cost
        return True, '', where, after_note, cost

    def compact_buy(self, index, target=0):
        g, s = self.game, self.game.state
        offer = s['shop'][index]
        product = g.product(offer)
        equip_cost = g.price(g.data['economy'].get('equipDeckCost', 1))
        if g.buy(index, target):
            if offer['kind'] == 'stick':
                self.announce(f"{product['name']} 구매 · 보유함 보관 (덱 편집→보유함에서 {equip_cost}냥 편입) · 잔액 {s['coins']}냥")
            elif offer['kind'] == 'pieceTrait':
                self.announce(f"{product['name']} → 말 {'ABCD'[target]} 적용 · 잔액 {s['coins']}냥")
            else:
                self.announce(f"{product['name']} 구매·적용 완료 · 잔액 {s['coins']}냥")
            if self.play_pane == 'shop-target':
                self.pane()
        else:
            _, reason, _, _, _ = self._shop_offer_status(offer)
            if reason:
                self.announce(reason)

    def compact_manage(self, uid):
        self.managed_item = uid
        self.pane('shop-item')

    def reward_actions(self):
        g, s = self.game, self.game.state
        final_round = (len(s['completed_rounds']) + 1 == len(g.rounds) if s['select_rounds']
                       else s['round'] == len(g.rounds) - 1)
        if final_round:
            return [('보상 받고 런 결과 보기', self.primary, True)]
        if s['select_rounds']:
            bonus = g.interest(s['coins'] + s['reward']['total'])
            return [('보상 받고 상점으로', self.primary, True),
                    (f'상점 건너뛰기 · +{bonus}냥', lambda: g.claim_reward('skip'), g.ready_for_next_round())]
        return [(f"보상 +{s['reward']['total']}냥 받기", self.primary, True)]

    def shop_exit_action(self, label):
        g, s = self.game, self.game.state
        missing = max(0, g.rules['minDeckSize'] - len(s['deck']))
        over = max(0, len(s['deck']) - s['capacity'])
        if missing:
            label = f'출전 윷 {missing}장 부족'
        elif over:
            label = f'출전 상한 {over}장 초과'
        return label, g.advance_round, g.ready_for_next_round()

    def compact_shop(self):
        g, s = self.game, self.game.state
        panel = self.play_pane
        min_deck = g.rules['minDeckSize']
        equip_cost = g.price(g.data['economy'].get('equipDeckCost', 1))
        remove_cost = g.price(g.data['economy']['removeStickCost'])
        remove_reroll_cost = g.price(g.data['economy'].get('removeRerollCost', 2))
        self.panel_box(58, 286, 1164, 536, (22, 34, 34), GOLD, (78, 108, 98))
        self.text(96, 788, f"상점 · {g.row['id']} 완료", INK, big=True)
        self.text(342, 788, f"잔액 {s['coins']}냥 · 예상 이자 +{g.interest()}냥", GOLD, bold=True, max_w=400)
        self.text_right(1186, 802, f"출전 {len(s['deck'])}/{s['capacity']}장 · 최소 {min_deck}장 · 말 {len(s['templates'])}/4", INK, max_w=405)
        self.text_right(1186, 778, f"덱 특성 {len(s['deck_traits'])}/{g.rules['deckTraitSlots']} · 부적 {len(s['charms'])}/{g.rules['charmSlots']}", MUTED, small=True, max_w=405)
        self.box(94, 764, 1092, 1, (76, 98, 86))
        back = self.quick_return
        if panel == 'shop-target':
            offer = s['shop'][self.shop_target]
            product = g.product(offer)
            cost = g.price(product['price'])
            self.text(98, 738, f"상점 > 말 특성 적용 · {product['name']} ({cost}냥 · 잔액 {s['coins']}→{s['coins'] - cost}냥)", GOLD, bold=True)
            self.text(98, 712, product['effect'], INK, small=True, max_w=1060)
            for idx, t in enumerate(s['templates']):
                x = 98 + idx * 272
                dup = offer['ref'] in t['traits']
                full = len(t['traits']) >= g.rules['pieceTraitSlots']
                poor = s['coins'] < cost
                enabled = not offer['sold'] and not poor and not dup and not full
                reason = '판매 완료' if offer['sold'] else '잔액 부족' if poor else '이미 보유한 특성' if dup else '특성 슬롯 가득' if full else ''
                if not self.draw_ui_img('ui-card-surface.png', x, 434, 256, 256):
                    self.box(x, 434, 256, 256, (32, 52, 49))
                    self.box(x, 434, 256, 256, GOLD if enabled else MUTED, False)
                self.sprite_frame('pawn', 'idle', x + 44, 650, 44)
                self.text(x + 76, 658, f"말 {'ABCD'[t['id']]} · Lv.{t['level']}", GOLD if enabled else MUTED, bold=True)
                self.text(x + 76, 634, f"W {t['baseWeight']} · HP {t['baseHealth']} · 공 {t['baseAttack']}", INK, small=True, max_w=168)
                t_names = ', '.join(g.piece_traits[k]['name'] for k in t['traits']) or '없음'
                self.text(x + 18, 594, f"특성 {len(t['traits'])}/{g.rules['pieceTraitSlots']} → {min(g.rules['pieceTraitSlots'], len(t['traits']) + 1)}/{g.rules['pieceTraitSlots']}", GOLD, small=True)
                self.lines(x + 18, 570, '보유: ' + t_names, color=MUTED, max_w=220, line_h=20, small=True)
                self.text(x + 18, 504, reason if reason else f"적용 후 잔액 {s['coins'] - cost}냥", RED if reason else GREEN, small=True, max_w=220)
                self.button(x + 16, 450, 224, 40, reason if reason else f"말 {'ABCD'[t['id']]}에 적용 ({cost}냥)",
                            lambda ix=t['id']: self.compact_buy(self.shop_target, ix), enabled, primary=enabled)
            self.quick_actions([('← 상점으로 [Esc]', lambda: self.pane(''), True)], y=352, width=240)
            return
        if panel == 'shop-tree':
            cap_cost = g.price(g.config['deckCapacityCost'])
            cap_full = s['capacity'] >= g.config['deckCapacityMax']
            can_remove = len(s['collection']) > min_deck
            pcost = g.next_piece_cost()
            fs_cost = g.price(g.config.get('fuseStickCost', 2))
            fp_cost = g.price(g.config.get('fusePieceCost', 3))
            def expand():
                if g.expand_capacity():
                    self.announce(f"출전 상한 {s['capacity'] - 1}→{s['capacity']}장 · 잔액 {s['coins']}냥")
            self.text(98, 738, f"상점 > 덱 편집 · 출전 {len(s['deck'])}/{s['capacity']}장 (최소 {min_deck}) · 보유 {len(s['collection'])}장 · 말 {len(s['templates'])}/4마리", INK, bold=True)
            cards = [
                ('윷 추가·출전 편성', f"출전 {len(s['deck'])}/{s['capacity']}장 · 편입 {equip_cost}냥\n보유 윷 출전 편입·강화·판매\n최소 출전 {min_deck}장 유지", '보유함 열기', lambda: self.pane('shop-inventory'), True),
                ('윷 삭제 (랜덤 4장)', f"보유 {len(s['collection'])}장 · 삭제 {remove_cost}냥\n후보 재뽑기 {remove_reroll_cost}냥\n" + ('덱 압축으로 족보 확률 상승' if can_remove else f'제한: 최소 {min_deck}장 도달'), '삭제 후보 보기', lambda: self.pane('shop-remove'), True),
                ('윷·말 확률 합성', f"윷 {fs_cost}냥 · 말 {fp_cost}냥\n재료 1개를 소모해 확률 강화\n실패 시 재료만 소모 (위험 확인)", '합성소 열기', lambda: self.pane('shop-fuse-hub'), True),
                ('말 영입·강화', f"보유 {len(s['templates'])}/4마리\n" + (f"새 말 영입 {pcost}냥 · 업기 전략\n말 강화·이동 상한·특성 관리" if pcost is not None else '최대 4마리 보유 완료\n말 강화·이동 상한·특성 관리'), '말 관리 열기', lambda: self.pane('shop-pieces'), True),
            ]
            for idx, (title, sub, label, action, enabled) in enumerate(cards):
                x = 98 + idx * 272
                if not self.draw_ui_img('ui-card-surface.png', x, 444, 256, 266):
                    self.box(x, 444, 256, 266, (32, 52, 49))
                    self.box(x, 444, 256, 266, GOLD, False)
                self.text_center(x + 128, 678, title, GOLD, bold=True, max_w=232)
                self.lines(x + 18, 636, sub, color=INK, max_w=220, line_h=24, small=True)
                self.button(x + 16, 462, 224, 40, label, action, enabled, primary=(idx == 0))
            actions = [
                (f"덱 특성 ({len(s['deck_traits'])}/{g.rules['deckTraitSlots']})", lambda: self.pane('shop-traits'), True),
                ('출전 상한 최대' if cap_full else f"상한 {s['capacity']}→{s['capacity']+1} · {cap_cost}냥", expand, not cap_full and s['coins'] >= cap_cost),
            ]
            if s['select_rounds']:
                rcost = g.round_refill_cost()
                actions.append(('초기화권 충전 완료' if s['round_refill_bought'] else f"초기화권 {s['round_rerolls']}→{s['round_rerolls']+1} · {rcost}냥",
                                self.round_refill, not s['round_refill_bought'] and s['coins'] >= rcost))
            actions.append(('← 상점으로 [Esc]', lambda: self.pane(''), True))
            self.quick_actions(actions, y=358, width=236, gap=12)
            return
        if panel == 'shop-fuse-hub':
            fs_cost = g.price(g.config.get('fuseStickCost', 2))
            fp_cost = g.price(g.config.get('fusePieceCost', 3))
            can_stick = len(s['collection']) > min_deck
            can_piece = len(s['templates']) >= 2
            self.text(110, 728, '상점 › 덱 편집 › 확률 합성소', INK, True)
            cards = [
                ('윷 합성 (확률 강화)', f"비용 {fs_cost}냥 · 재료 윷 1장 소모\n같은 숫자/조커 재료 시 성공률 +20%\n실패 시 대상 윷 레벨 유지",
                 '윷 합성 열기' if can_stick else f'최소 {min_deck}장 도달', lambda: self.pane('shop-fuse-stick'), can_stick),
                ('말 합성 (확률 강화)', f"비용 {fp_cost}냥 · 재료 말 1마리 소모\n성공 시 대폭 성장 + 특성 1개 계승\n실패 시에도 +12W/+6HP 소폭 보전",
                 '말 합성 열기' if can_piece else f"말 2마리 이상 필요 ({len(s['templates'])}마리)", lambda: self.pane('shop-fuse-piece'), can_piece),
            ]
            for idx, (title, desc, btn_lbl, cb, enabled) in enumerate(cards):
                x = 180 + idx * 468
                if not self.draw_ui_img('ui-card-surface.png', x, 444, 444, 240):
                    self.box(x, 444, 444, 240, (32, 52, 49))
                    self.box(x, 444, 444, 240, GOLD if enabled else MUTED, False)
                self.text(x + 24, 648, title, GOLD, True)
                self.lines(x + 24, 604, desc, color=INK, max_w=396, line_h=26)
                self.button(x + 22, 464, 400, 42, btn_lbl, cb, enabled, primary=enabled)
            self.quick_actions([('← 덱 편집으로 [Esc]', lambda: self.pane('shop-tree'), True)], y=362, width=240)
            return
        if panel == 'shop-fuse-stick':
            fs_cost = g.price(g.config.get('fuseStickCost', 2))
            max_lv = len(g.data['stickUpgrade']['levels'])
            col = s['collection']
            if not any(i['uid'] == self.fuse_stick_target and i['level'] < max_lv for i in col):
                cand = next((i for i in col if i['level'] < max_lv), col[0] if col else None)
                self.fuse_stick_target = cand['uid'] if cand else 0
            if not any(i['uid'] == self.fuse_stick_mat and i['uid'] != self.fuse_stick_target for i in col):
                cand = next((i for i in col if i['uid'] != self.fuse_stick_target), col[0] if col else None)
                self.fuse_stick_mat = cand['uid'] if cand else 0
            t_item = next((i for i in col if i['uid'] == self.fuse_stick_target), None)
            m_item = next((i for i in col if i['uid'] == self.fuse_stick_mat), None)
            chance = g.stick_fuse_chance(t_item['uid'], m_item['uid']) if t_item and m_item else 0.0
            tb = g.sticks[t_item['type']] if t_item else None
            mb = g.sticks[m_item['type']] if m_item else None
            same_b = bool(tb and mb and (tb['rank'] == mb['rank'] or tb['rank'] is None or mb['rank'] is None))
            can_fuse = bool(t_item and m_item and t_item['uid'] != m_item['uid'] and t_item['level'] < max_lv and len(col) > min_deck and s['coins'] >= fs_cost)
            self.text(110, 728, f"상점 › 확률 합성소 › 윷 합성 (보유 {len(col)}장 / 최소 {min_deck}장)", INK, True)
            def cycle_stick(is_target, delta):
                uids = [i['uid'] for i in col]
                if not uids: return
                cur = self.fuse_stick_target if is_target else self.fuse_stick_mat
                idx = (uids.index(cur) + delta) % len(uids) if cur in uids else 0
                nxt = uids[idx]
                if is_target:
                    self.fuse_stick_target = nxt
                    if self.fuse_stick_mat == nxt and len(uids) > 1:
                        self.fuse_stick_mat = uids[(idx + 1) % len(uids)]
                else:
                    if nxt == self.fuse_stick_target and len(uids) > 1:
                        nxt = uids[(idx + delta) % len(uids)]
                    self.fuse_stick_mat = nxt
            def run_stick_fuse():
                res = g.fuse_sticks(self.fuse_stick_target, self.fuse_stick_mat)
                if res:
                    self.announce(f"{'윷 합성 성공!' if res['ok'] else '윷 합성 실패 ·'} {res['name']} +{res['level']} ({round(res['chance']*100)}%) · 잔액 {s['coins']}냥")
            if t_item:
                self.text(110, 682, '대상 윷 (강화)', GOLD)
                self.compact_coin(t_item['uid'], 110, 578)
                self.button(110, 536, 190, 32, '◀ 이전 대상', lambda: cycle_stick(True, -1))
                self.button(315, 536, 190, 32, '다음 대상 ▶', lambda: cycle_stick(True, 1))
            self.box(540, 566, 200, 114, (27, 34, 26))
            self.box(540, 566, 200, 114, GOLD, False)
            self.text(596, 636, f"{round(chance * 100)}%", GOLD, True)
            self.text(586, 608, '성공 확률', INK)
            self.text(552, 582, '같은 숫자·조커 +20%!' if same_b else '같은 숫자 시 +20%', GREEN if same_b else MUTED)
            if m_item:
                self.text(770, 682, '재료 윷 (소모)', RED)
                self.compact_coin(m_item['uid'], 770, 578)
                self.button(770, 536, 190, 32, '◀ 이전 재료', lambda: cycle_stick(False, -1))
                self.button(975, 536, 190, 32, '다음 재료 ▶', lambda: cycle_stick(False, 1))
            self.quick_actions([
                (f'윷 합성 시도 · {fs_cost}냥 ({round(chance*100)}%)', run_stick_fuse, can_fuse),
                ('← 합성소로', lambda: self.pane('shop-fuse-hub'), True),
            ], y=430, width=280, gap=18)
            return
        if panel == 'shop-fuse-piece':
            fp_cost = g.price(g.config.get('fusePieceCost', 3))
            tpls = s['templates']
            if len(tpls) < 2:
                self.text(360, 580, '말 합성은 2마리 이상 보유해야 합니다. 말 영입 후 이용하세요.', MUTED)
                self.quick_actions([('← 합성소로', lambda: self.pane('shop-fuse-hub'), True)], y=460)
                return
            self.fuse_piece_target %= len(tpls)
            if self.fuse_piece_mat >= len(tpls) or self.fuse_piece_mat == self.fuse_piece_target:
                self.fuse_piece_mat = next(i for i in range(len(tpls)) if i != self.fuse_piece_target)
            tp, mp = tpls[self.fuse_piece_target], tpls[self.fuse_piece_mat]
            chance = g.piece_fuse_chance(tp['id'], mp['id'])
            can_fuse = tp['level'] < 6 and s['coins'] >= fp_cost
            self.text(110, 728, f"상점 › 확률 합성소 › 말 합성 (보유 {len(tpls)}마리)", INK, True)
            def cycle_piece(is_target):
                if is_target:
                    self.fuse_piece_target = (self.fuse_piece_target + 1) % len(tpls)
                    if self.fuse_piece_mat == self.fuse_piece_target:
                        self.fuse_piece_mat = (self.fuse_piece_target + 1) % len(tpls)
                else:
                    self.fuse_piece_mat = (self.fuse_piece_mat + 1) % len(tpls)
                    if self.fuse_piece_mat == self.fuse_piece_target:
                        self.fuse_piece_mat = (self.fuse_piece_mat + 1) % len(tpls)
            def run_piece_fuse():
                res = g.fuse_pieces(self.fuse_piece_target, self.fuse_piece_mat)
                if res:
                    self.announce(f"{'말 합성 성공!' if res['ok'] else '말 합성 실패 ·'} 말 {'ABCD'[res['target_id']]} Lv.{res['level']} ({round(res['chance']*100)}%) · 잔액 {s['coins']}냥")
            # Target piece box
            self.box(140, 520, 350, 162, (32, 52, 49))
            self.box(140, 520, 350, 162, GOLD, False)
            self.text(160, 650, f"대상 말 {'ABCD'[tp['id']]} · Lv.{tp['level']}", GOLD, True)
            self.text(160, 616, f"W {tp['baseWeight']} / HP {tp['baseHealth']} / 공 {tp['baseAttack']}", INK)
            self.text(160, 586, '성공 시 +45W / +20HP / +8공 + 특성 계승', GREEN)
            self.button(160, 536, 310, 34, '다른 대상 말 선택', lambda: cycle_piece(True))
            # Center probability
            self.box(540, 540, 200, 126, (27, 34, 26))
            self.box(540, 540, 200, 126, GOLD, False)
            self.text(596, 622, f"{round(chance * 100)}%", GOLD, True)
            self.text(586, 590, '성공 확률', INK)
            self.text(558, 562, '재료 Lv당 +15%', MUTED)
            # Material piece box
            self.box(790, 520, 350, 162, (48, 30, 32))
            self.box(790, 520, 350, 162, RED, False)
            self.text(810, 650, f"재료 말 {'ABCD'[mp['id']]} · Lv.{mp['level']}", RED, True)
            self.text(810, 616, f"W {mp['baseWeight']} / HP {mp['baseHealth']} / 공 {mp['baseAttack']}", INK)
            self.text(810, 586, '합성 시 소모 (실패 시 +12W/+6HP)', MUTED)
            self.button(810, 536, 310, 34, '다른 재료 말 선택', lambda: cycle_piece(False))
            self.quick_actions([
                (f'말 합성 시도 · {fp_cost}냥 ({round(chance*100)}%)', run_piece_fuse, can_fuse),
                ('← 합성소로', lambda: self.pane('shop-fuse-hub'), True),
            ], y=430, width=280, gap=18)
            return
        if panel == 'shop-remove':
            can_remove = len(s['collection']) > min_deck
            offers = [next((entry for entry in s['collection'] if entry['uid'] == uid), None) for uid in s.get('remove_offers', [])]
            offers = [it for it in offers if it is not None]
            self.text(98, 728, f"상점 › 덱 편집 › 윷 삭제 (랜덤 4장 · 보유 {len(s['collection'])}장 / 최소 {min_deck}장)", INK, bold=True)
            self.text(98, 694, f"무작위 4장 중 삭제({remove_cost}냥)하거나 {remove_reroll_cost}냥으로 후보 4장을 다시 뽑으세요.", MUTED)
            def do_del(uid):
                if g.remove_stick(uid, False):
                    self.announce(f"윷 삭제 완료 · 잔액 {s['coins']}냥")
            def do_reroll_rm():
                if g.reroll_remove_offers():
                    self.announce(f"삭제 후보 4장 다시 뽑기 · 잔액 {s['coins']}냥")
            if offers:
                for idx, item in enumerate(offers):
                    uid = item['uid']
                    equipped = uid in s['deck']
                    self.compact_coin_tile(
                        uid, 76 + idx * 284, 500, w=272, h=164,
                        label=(f'삭제 · {remove_cost}냥' if can_remove else f'최소 {min_deck}장 유지'),
                        callback=lambda u=uid: do_del(u),
                        enabled=can_remove and s['coins'] >= remove_cost,
                        badge='[출전]' if equipped else '[보관]',
                    )
            else:
                self.text_center(640, 580, '이번 4장 후보를 모두 삭제했습니다. 다시 뽑기를 이용하세요.', MUTED)
            self.quick_actions([
                (f'후보 4장 다시 뽑기 · {remove_reroll_cost}냥', do_reroll_rm, can_remove and s['coins'] >= remove_reroll_cost),
                ('← 덱 편집으로', lambda: self.pane('shop-tree'), True),
            ], y=406, width=264, gap=16)
            return
        if panel == 'shop-inventory':
            items = sorted(s['collection'], key=lambda item: (item['uid'] in s['deck'], -item['uid']))
            pages = max(1, (len(items) + 3) // 4)
            page = self.play_index % pages
            self.text(98, 728, f"상점 › 덱 편집 › 보유함 ({page + 1}/{pages}쪽 · 출전 추가 {equip_cost}냥)", INK, bold=True)
            for idx, item in enumerate(items[page * 4:page * 4 + 4]):
                uid = item['uid']
                equipped = uid in s['deck']
                self.compact_coin_tile(
                    uid, 76 + idx * 284, 500, w=272, h=164,
                    label='관리 · 강화', callback=lambda u=uid: self.compact_manage(u),
                    badge='[출전]' if equipped else '[보관]',
                )
            actions = []
            if pages > 1:
                actions.append(('이전 4장', lambda: setattr(self, 'play_index', (page - 1) % pages), page > 0))
                actions.append(('다음 4장', lambda: self.cycle_index(pages), True))
            actions.append(('← 덱 편집으로', lambda: self.pane('shop-tree'), True))
            self.quick_actions(actions, y=406, width=230)
            return
        if panel == 'shop-item':
            uid = self.managed_item
            item = next((entry for entry in s['collection'] if entry['uid'] == uid), None)
            if item is None:
                self.text(440, 560, '이 윷은 보유함에서 빠졌습니다.', MUTED)
                self.quick_actions([back('shop-inventory')], y=430)
                return
            equipped = uid in s['deck']
            self.compact_coin(uid, 442, 580)
            level = next((r for r in g.data['stickUpgrade']['levels'] if r['level'] == item['level'] + 1), None)
            up_cost = g.price(level['cost']) if level else 0
            fail_note = ('실패 시 레벨 유지' if level['onFail'] == 'keep' else '실패 시 -1단계 하락') if level else '최대 단계 도달'
            self.text(140, 546, ('출전 중' if equipped else '보관 중') + f" · Lv.{item['level']} · #{uid} · 다음 강화: " + (f"Lv.{item['level']}→{level['level']} ({level['success']:.0%}, {up_cost}냥, {fail_note})" if level else '최대'), GOLD, small=True, max_w=1000)
            def toggle():
                if g.toggle_deck(uid):
                    self.announce(f"출전 윷 {len(s['deck'])} / {s['capacity']}장 · 잔액 {s['coins']}냥 (다음 라운드 반영)")
            def upgrade():
                result = g.upgrade_stick(uid)
                self.announce(f"{'강화 성공' if result else '강화 실패'} · Lv.{item['level']} · 잔액 {s['coins']}냥")
            def sell_it():
                if g.remove_stick(uid, True):
                    self.announce(f"판매 완료 · 잔액 {s['coins']}냥")
                    self.pane('shop-inventory')
            can_unequip = len(s['deck']) > min_deck
            can_equip = len(s['deck']) < s['capacity'] and s['coins'] >= equip_cost
            stock = len(s['collection']) > min_deck
            if equipped:
                toggle_lbl = '출전에서 빼기 (무료)' if can_unequip else f'최소 {min_deck}장 유지'
            else:
                toggle_lbl = f'출전에 넣기 · {equip_cost}냥' if can_equip else ('출전 상한 가득' if len(s['deck']) >= s['capacity'] else f'잔액 부족 ({equip_cost}냥)')
            up_ok = bool(level and s['coins'] >= up_cost)
            up_lbl = (f"강화 · {up_cost}냥 ({level['success']:.0%})" if up_ok else (f'잔액 부족 ({up_cost}냥)' if level else '최대 강화'))
            refund = g.sale_refund(uid)
            status_line = (f"편입 시 잔액 {s['coins']}→{s['coins']-equip_cost}냥 · " if (not equipped and can_equip) else '') + f"판매 시 +{refund}냥 (최소 보유 {min_deck}장 제한)"
            self.text_center(640, 514, status_line, MUTED, small=True, max_w=960)
            self.quick_actions([
                (toggle_lbl, toggle, can_unequip if equipped else can_equip),
                (up_lbl, upgrade, up_ok),
                (f'판매 · +{refund}냥' if stock else f'최소 {min_deck}장 제한', sell_it, stock),
                ('윷 삭제 (랜덤 4장)', lambda: self.pane('shop-remove'), True),
            ], y=428, width=236, gap=14)
            self.quick_actions([('← 보유함으로 [Esc]', lambda: self.pane('shop-inventory'), True)], y=354, width=240)
            return
        if panel == 'shop-traits':
            self.text(98, 738, f"상점 > 덱 편집 > 덱 특성 ({len(s['deck_traits'])}/{g.rules['deckTraitSlots']} 슬롯)", INK, bold=True)
            if not s['deck_traits']:
                self.text(110, 620, '보유한 덱 특성이 없습니다.', MUTED)
            for idx, trait in enumerate(s['deck_traits']):
                x = 98 + idx * 366
                cost = g.price(g.config['traitUpgradeCost'] * trait['level'])
                maxed = trait['level'] >= 3
                can_up = not maxed and s['coins'] >= cost
                info = g.traits[trait['id']]
                if not self.draw_ui_img('ui-card-surface.png', x, 444, 348, 266):
                    self.box(x, 444, 348, 266, (32, 52, 49))
                    self.box(x, 444, 348, 266, GOLD, False)
                self.text(x + 20, 678, f"{info['name']} · Lv.{trait['level']}/3", GOLD, bold=True, max_w=308)
                self.lines(x + 20, 640, info['effect'], color=INK, max_w=308, line_h=22, small=True)
                up_hint = '최대 단계 도달' if maxed else (f"Lv.{trait['level']}→{trait['level']+1} · 잔액 {s['coins']}→{s['coins']-cost}냥" if can_up else f"잔액 부족 ({cost - s['coins']}냥 더 필요)")
                self.text(x + 20, 566, up_hint, GREEN if can_up else MUTED if maxed else RED, small=True, max_w=308)
                def do_up(i=idx, title=info['name']):
                    if g.upgrade_deck_trait(i):
                        self.announce(f"{title} Lv.{s['deck_traits'][i]['level']} 강화 · 잔액 {s['coins']}냥")
                def do_rm(i=idx, title=info['name']):
                    g.remove_deck_trait(i)
                    self.announce(f"{title} 삭제 완료 (빈 슬롯 확보)")
                self.button(x + 18, 512, 312, 38, '최대 단계' if maxed else (f'특성 강화 · {cost}냥' if can_up else f'잔액 부족 ({cost}냥)'), do_up, can_up, primary=can_up)
                self.button(x + 18, 464, 312, 34, '특성 삭제 (슬롯 비우기)', do_rm)
            self.quick_actions([('← 덱 편집으로 [Esc]', lambda: self.pane('shop-tree'), True)], y=362, width=240)
            return
        if panel == 'shop-pieces':
            pcost = g.next_piece_cost()
            c = g.config
            self.text(98, 738, f"상점 > 덱 편집 > 말 영입·강화 (보유 {len(s['templates'])}/4마리 · 다음 라운드 반영)", INK, bold=True)
            for idx, t in enumerate(s['templates']):
                x = 98 + idx * 272
                cost = g.price(c['pieceUpgradeCost'] * (t['level'] + 1))
                maxed = t['level'] >= 6
                can_up = not maxed and s['coins'] >= cost
                lim = g.move_limit(t)
                if not self.draw_ui_img('ui-card-surface.png', x, 388, 256, 326):
                    self.box(x, 388, 256, 326, (32, 52, 49))
                    self.box(x, 388, 256, 326, GOLD, False)
                self.sprite_frame('pawn', 'idle', x + 38, 678, 38)
                self.text(x + 64, 686, f"말 {'ABCD'[t['id']]} · Lv.{t['level']}/6", GOLD, bold=True)
                self.text(x + 64, 662, f"W {t['baseWeight']} · HP {t['baseHealth']} · 공 {t['baseAttack']}", INK, small=True, max_w=178)
                nxt_txt = '최대 단계' if maxed else f"강화: +{c['pieceUpgradeWeight']}W/+{c['pieceUpgradeHealth']}HP/+{c['pieceUpgradeAttack']}공"
                self.text(x + 16, 634, nxt_txt, GREEN if can_up else MUTED, small=True, max_w=224)
                self.text(x + 16, 602, f"이동 상한 {lim}칸 (1~{g.move_range['max']})", INK, small=True)
                self.button(x + 150, 588, 40, 26, '−', lambda i=t['id']: self.adjust_move_limit(i, -1), lim > 1)
                self.button(x + 196, 588, 40, 26, '+', lambda i=t['id']: self.adjust_move_limit(i, 1), lim < g.move_range['max'])
                def do_up(i=t['id']):
                    if g.upgrade_piece(i):
                        self.announce(f"말 {'ABCD'[i]} Lv.{s['templates'][i]['level']} 강화 · 잔액 {s['coins']}냥")
                up_lbl = '최대 단계' if maxed else (f"말 강화 · {cost}냥" if can_up else f"잔액 부족 ({cost}냥)")
                self.button(x + 16, 540, 224, 34, up_lbl, do_up, can_up, primary=can_up)
                if not maxed:
                    self.text(x + 16, 518, f"강화 후 잔액 {s['coins']}→{s['coins']-cost}냥" if can_up else f"{cost - s['coins']}냥 더 필요", GREEN if can_up else RED, small=True, max_w=224)
                for j, key in enumerate(t['traits']):
                    def do_rm(i=t['id'], k=j, title=g.piece_traits[key]['name']):
                        g.remove_piece_trait(i, k)
                        self.announce(f"말 {'ABCD'[i]} · {title} 삭제")
                    self.button(x + 16, 468 - j * 38, 224, 30, g.piece_traits[key]['name'] + ' 삭제', do_rm)
            if pcost is not None:
                rx = 98 + len(s['templates']) * 272
                nxt_n = 'ABCD'[len(s['templates'])]
                can_rec = s['coins'] >= pcost
                def do_recruit():
                    if g.buy_piece():
                        self.announce(f"새 말 {nxt_n} 영입 완료 · 보유 {len(s['templates'])}마리 · 잔액 {s['coins']}냥 (다음 라운드 출전)")
                if not self.draw_ui_img('ui-card-surface.png', rx, 388, 256, 326):
                    self.box(rx, 388, 256, 326, (19, 44, 38))
                    self.box(rx, 388, 256, 326, GREEN, False)
                self.sprite_frame('pawn', 'idle', rx + 38, 678, 38)
                self.text(rx + 64, 682, f"+ 말 {nxt_n} 영입", GREEN, bold=True)
                self.lines(rx + 16, 636, f"보유 {len(s['templates'])}→{len(s['templates'])+1}마리\n대기 말 출발 → 앞선 말에 업기(+50%) 가능", color=INK, max_w=224, line_h=22, small=True)
                self.text(rx + 16, 488, f"영입 후 잔액 {s['coins']}→{s['coins']-pcost}냥" if can_rec else f"잔액 부족 ({pcost - s['coins']}냥 더 필요)", GREEN if can_rec else RED, small=True, max_w=224)
                self.button(rx + 16, 412, 224, 42, f'말 {nxt_n} 영입 · {pcost}냥' if can_rec else f'잔액 부족 ({pcost}냥)', do_recruit, can_rec, primary=can_rec)
            actions = []
            if len(s['templates']) >= 2:
                actions.append(('말 확률 합성', lambda: self.pane('shop-fuse-piece'), True))
            actions.append(('← 덱 편집으로 [Esc]', lambda: self.pane('shop-tree'), True))
            self.quick_actions(actions, y=322, width=236, gap=14)
            return
        def target(index):
            self.shop_target = index
            self.pane('shop-target')
        kind_names = dict(stick='윷', deckTrait='덱 특성', pieceTrait='말 특성', charm='부적')
        for i, offer in enumerate(s['shop'][:3]):
            product = g.product(offer)
            enabled, reason, where, after_note, cost = self._shop_offer_status(offer)
            x = 98 + i * 366
            if not self.draw_ui_img('ui-card-surface.png', x, 408, 350, 342):
                self.box(x, 408, 350, 342, (32, 52, 49))
                self.box(x, 408, 350, 342, GOLD if enabled else MUTED, False)
            elif enabled:
                self.box(x, 408, 350, 342, GOLD, False)
            # Top slot key + price pill
            self.box(x + 16, 712, 108, 24, (14, 26, 28))
            self.box(x + 16, 712, 108, 24, GOLD if enabled else MUTED, False)
            self.text_in_box(x + 16, 712, 108, 24, f"{i + 1}. {kind_names[offer['kind']]}", GOLD if enabled else MUTED, small=True, pad=4)
            self.text_right(x + 334, 724, '판매 완료' if offer['sold'] else f'{cost}냥', MUTED if offer['sold'] else (GOLD if s['coins'] >= cost else RED), bold=True)
            # Sprite icon + Product name + Apply destination
            spr_key = self.coin_art(product) if offer['kind'] == 'stick' else ('pawn' if offer['kind'] == 'pieceTrait' else 'deck' if offer['kind'] == 'deckTrait' else 'score')
            spr_clip = 'front' if offer['kind'] == 'stick' else ('burst' if spr_key == 'score' else 'idle')
            self.sprite_frame(spr_key, spr_clip, x + 46, 676, 46)
            self.text(x + 80, 686, product['name'], INK if not offer['sold'] else MUTED, bold=True, max_w=254)
            self.text(x + 80, 660, where, GOLD if enabled else MUTED, small=True, max_w=254)
            self.box(x + 16, 642, 318, 1, (64, 92, 84))
            # Effect copy (wrapped cleanly)
            self.lines(x + 18, 622, product['effect'], color=INK if not offer['sold'] else MUTED, max_w=314, line_h=24)
            # Pre-purchase Balance / Disabled Reason / Post-purchase Guidance strip
            st_bg = (26, 53, 65) if enabled else (NAVY if offer['sold'] else (62, 39, 55))
            st_bd = GREEN if enabled else (EDGE if offer['sold'] else CORAL)
            self.box(x + 16, 477, 318, 65, st_bg)
            self.box(x + 16, 477, 318, 65, st_bd, False)
            line1 = f"구매 후 잔액 {s['coins']} → {s['coins'] - cost}냥" if enabled else reason
            line1_col = GREEN if enabled else (MUTED if offer['sold'] else RED)
            self.text(x + 26, 526, line1, line1_col, bold=True, max_w=298)
            self.lines(x + 26, 505, after_note, color=MUTED, max_w=296, line_h=17, small=True)
            action = (lambda ix=i: target(ix)) if offer['kind'] == 'pieceTrait' else (lambda ix=i: self.compact_buy(ix))
            btn_lbl = '판매 완료' if offer['sold'] else (f"{i + 1}  말 선택 · {cost}냥" if offer['kind'] == 'pieceTrait' else f"{i + 1}  {cost}냥에 구매") if enabled else reason
            self.button(x + 18, 424, 314, 46, btn_lbl, action, enabled)
        e = g.data['economy']
        reroll_cost = e['rerollBase'] + s['rerolls'] * e['rerollStep']
        ui_str = self.vm.ui_spec(g).get('strings') or {}
        shop_str = ui_str.get('shopRoot') or {}
        can_reroll = s['coins'] >= reroll_cost
        reroll_lbl = f"{shop_str.get('reroll', '상품 다시 뽑기')} · {reroll_cost}냥" if can_reroll else f"다시 뽑기 {reroll_cost}냥 (잔액 부족)"
        # Strictly 3 root options below the 3 shop offers: 덱 편집 / 상품 다시 뽑기 / 다음 라운드 시작
        self.button(182, 332, 292, 44, shop_str.get('deckEdit', '덱 편집') + ' · 출전·강화·말',
                    lambda: self.pane('shop-tree'))
        self.button(494, 332, 292, 44, reroll_lbl, self.reroll, can_reroll)
        next_index = g.next_round_index()
        if next_index is None:
            next_label = '다음 라운드 선택'
        else:
            next_row = g.rounds[next_index]
            next_label = (f"{next_row['act']}막 라운드 선택" if next_row['act'] != g.row['act']
                          else f"{next_row['id']} 라운드 선택" if next_row['act'] == 1 else '다음 라운드 선택')
        label, callback, enabled = self.shop_exit_action(next_label)
        self.button(806, 332, 292, 44, label + (' [Space]' if enabled else ''), callback, enabled, primary=True)

    def draw_notice(self, message, left):
        lift = int(10 * max(0, (left - 2.39) / .21)) if not self.reduced else 0
        wrapped = self._wrap_lines(message, 512, bold=True)
        height = max(48, 24 + 24 * len(wrapped))
        nx = (W - 560) // 2
        ny = 620 - lift - height
        self.panel_box(nx, ny, 560, height, (22, 44, 40), GREEN, (64, 118, 96))
        cy = ny + height - 22
        for row in wrapped:
            self.text_center(W / 2, cy, row, INK, bold=True, max_w=524)
            cy -= 24

    def draw_battle_arena(self, fx, progress):
        g = self.game
        bv = self.battle_view
        kind = fx['type']
        alerts = g.data['presentation'].get('alerts', {})
        p_strike = kind == 'strike' and fx['side'] == 'player'
        e_strike = kind == 'strike' and fx['side'] == 'enemy'
        is_end = kind == 'battleEnd'
        limit = fx.get('maxHp', bv['player_max']) * alerts.get('lowHpRatio', .25)
        warn = e_strike and fx['before'] > limit >= fx['after'] > 0
        lucky = is_end and fx['win'] and (fx.get('multiplier') or 1) >= alerts.get('luckyFactor', 1.8)
        fill = (62, 42, 18) if lucky else (44, 20, 26)
        border = GOLD if lucky else RED
        self.dim_background()
        if not self.draw_ui_img('ui-modal-battle.png', 240, 382, 800, 326):
            self.panel_box(240, 382, 800, 326, fill, border, (124, 72, 68))
        # Stage header badge
        if kind == 'telegraph':
            header = '전투 돌입 · ' + ('적 선공' if bv['boss_first'] else '아군 선공')
        elif kind == 'strike':
            header = f"{bv['exchange']}합 · " + (f"{bv['group_name']} 공격!" if p_strike else f"{bv['enemy_name']} 공격!")
        else:
            header = f"전투 승리 · {bv['enemy_name']} 격파!" if fx['win'] else f"전투 패배 · {bv['group_name']} 쓰러짐"
        prefix = 'LUCKY · ' if lucky else ('WARNING · ' if warn else '')
        self.box(420, 666, 440, 30, (143, 99, 24) if lucky else (154, 48, 38))
        self.box(420, 666, 440, 30, GOLD if lucky else (255, 176, 156), False)
        self.text_in_box(420, 666, 440, 30, prefix + header, (255, 246, 236), bold=True, pad=10)
        # Live animated HP values & lunge/shake offsets
        p_hp = round(fx['before'] + (fx['after'] - fx['before']) * (1 if self.reduced else progress)) if e_strike else bv['player_hp']
        e_hp = round(fx['before'] + (fx['after'] - fx['before']) * (1 if self.reduced else progress)) if p_strike else bv['enemy_hp']
        lunge = 0 if self.reduced else round(math.sin(min(1., progress * 1.6) * math.pi) * 18)
        shake = 0 if self.reduced else (round(math.sin(progress * math.pi * 6) * 6) if progress < .65 else 0)
        p_dx = lunge if p_strike else (shake if e_strike else 0)
        e_dx = -lunge if e_strike else (shake if p_strike else 0)
        p_clip = 'attack' if p_strike else ('defeat' if (e_strike and fx['after'] <= 0) or (is_end and not fx['win']) else 'hit' if e_strike else 'idle')
        e_clip = 'attack' if e_strike else ('defeat' if (p_strike and fx['after'] <= 0) or (is_end and fx['win']) else 'hit' if p_strike else 'idle')
        # Left fighter (Player)
        self.box(268, 506, 264, 146, (18, 44, 38))
        self.box(268, 506, 264, 146, GOLD if p_strike else GREEN, False)
        self.sprite_frame('pawn', p_clip, 400 + p_dx, 604, 72, progress)
        self.text_center(400, 554, bv['group_name'], INK, big=True, max_w=240)
        self.text_center(400, 532, f"HP {p_hp} / {bv['player_max']}", GREEN if p_hp > 0 else RED, bold=True)
        self.box(284, 513, 232, 9, (34, 56, 52))
        if p_hp > 0:
            self.box(284, 513, round(232 * p_hp / max(1, bv['player_max'])), 9, GREEN)
        # Right fighter (Enemy)
        self.box(748, 506, 264, 146, (56, 22, 26))
        self.box(748, 506, 264, 146, (255, 142, 120) if e_strike else RED, False)
        self.sprite_frame(bv['enemy_kind'], e_clip, 880 + e_dx, 604, 72, progress)
        self.text_center(880, 554, bv['enemy_name'], INK, big=True, max_w=240)
        self.text_center(880, 532, f"HP {e_hp} / {bv['enemy_max']}", RED, bold=True)
        self.box(764, 513, 232, 9, (78, 36, 40))
        if e_hp > 0:
            self.box(764, 513, round(232 * e_hp / max(1, bv['enemy_max'])), 9, RED)
        # Center clash visual
        if kind == 'telegraph':
            self.text_center(640, 592, 'VS', GOLD, hero=True)
            self.text_center(640, 550, '적 선공' if bv['boss_first'] else '아군 선공', INK, bold=True)
        elif kind == 'strike':
            if not self.draw_ui_img('fx-combat-clash.png', 596, 560, 88, 88):
                self.sprite_frame('warning' if warn else 'impact', 'burst', 640, 604, 80, progress)
            arrow = '> ' if p_strike else '< '
            self.text_center(640, 548, f"{arrow}-{fx['damage']}", GREEN if p_strike else RED, big=True)
            self.text_center(640, 520, '아군 타격' if p_strike else '적 반격', INK)
        else:
            if fx['win'] and self.draw_ui_img('fx-finish-settle.png', 596, 560, 88, 88):
                pass
            else:
                self.sprite_frame('score' if fx['win'] else 'impact', 'burst', 640, 604, 80, progress)
            delta = fx.get('delta', 0)
            self.text_center(640, 548, f"{delta:+,}점" if fx['win'] else '패배', GOLD if fx['win'] else RED, big=True)
            if fx['win'] and fx.get('multiplier'):
                self.text_center(640, 520, f"보유점수 ×{fx['multiplier']:g}", GREEN, bold=True)
        # Turn-by-turn combat exchange log
        self.box(268, 396, 744, 100, (14, 18, 22))
        self.box(268, 396, 744, 100, (92, 74, 68), False)
        entries = bv['log'][-4:]
        for idx, (tag, line) in enumerate(entries):
            col = GREEN if tag == 'player' else RED if tag in ('enemy', 'lose') else GOLD if tag in ('wager', 'win') else MUTED
            self.text(282, 476 - idx * 23, line, col, small=True, max_w=716)

    def draw_flow_steps(self, x, y, active_step):
        steps = ('1. 투척', '2. 점수', '3. 이동', '4. 효과·전투')
        cx = x
        for idx, lbl in enumerate(steps, 1):
            w_s = 88 if idx < 4 else 124
            bg = (69, 52, 20) if idx == active_step else (26, 45, 43)
            bd = GOLD if idx == active_step else (61, 117, 92) if idx < active_step else (47, 74, 68)
            fg = (255, 228, 156) if idx == active_step else GREEN if idx < active_step else MUTED
            self.box(cx, y, w_s, 22, bg)
            self.box(cx, y, w_s, 22, bd, False)
            self.text_in_box(cx, y, w_s, 22, lbl, fg, small=True, pad=4)
            cx += w_s + 8

    def _draw_flame_box(self, color_kind, tier, bx, by, bw, bh, now_t, fps_list, phase_offset=0.0, flare=0):
        """Render tier 0 static score box or tier 1..3 full-box 4-frame animated flame loop."""
        base_file = f'ui-score-{color_kind}.png'
        if tier > 0:
            overlay = self.load_ui_asset(f'flame-overlay-{color_kind}-{tier}.png')
            if overlay is not None and hasattr(overlay, 'clip_draw'):
                edge = BLUE if color_kind == 'blue' else CORAL
                self.box(bx, by, bw, bh, NAVY)
                self.box(bx, by, bw, bh, edge, False)
                width, height = overlay.w // 4, overlay.h
                frame = 0 if self.reduced else int((now_t * fps_list[tier] + phase_offset) % 4)
                pad = 6 + 2 * tier + flare
                overlay.clip_draw(frame * width, 0, width, height, round(bx + bw / 2),
                                  round(by + bh / 2), round(bw + 2 * pad), round(bh + 2 * pad))
                return
            v2_name = f'flame-full-{color_kind}-{tier}-v2.png'
            flame_v2 = self.load_ui_asset(v2_name)
            if flame_v2 is not None and hasattr(flame_v2, 'clip_draw'):
                fw = max(1, flame_v2.w // 4)
                fh = flame_v2.h
                frame = 3 if self.reduced else int((now_t * fps_list[tier] + phase_offset) % 4)
                # Full-box v2 sheet (512x128, 4x 128x128 frames): box body is 104x54 centered at cell (64, 85) top-origin
                draw_w = round(bw * 128 / 104)
                draw_h = round(bh * 128 / 54)
                draw_cy = round(by + bh / 2 + (85 - 64) / 54 * bh)
                flame_v2.clip_draw(frame * fw, 0, fw, fh, round(bx + bw / 2), draw_cy, draw_w, draw_h)
                return
            legacy = self.load_ui_asset(f'flame-box-{color_kind}-{tier}.png')
            if legacy is not None and hasattr(legacy, 'clip_draw'):
                fw = max(1, legacy.w // 4)
                fh = legacy.h
                frame = 3 if self.reduced else int((now_t * fps_list[tier] + phase_offset) % 4)
                legacy.clip_draw(frame * fw, 0, fw, fh, round(bx + bw / 2), round(by + bh / 2 + 16),
                                 round(bw * 1.16), round(bh * 1.66))
                return
        if not self.draw_ui_img(base_file, bx, by, bw, bh):
            if color_kind == 'blue':
                self.box(bx, by, bw, bh, (24, 96, 196))
                self.box(bx, by, bw, bh, (117, 191, 255), False)
            else:
                self.box(bx, by, bw, bh, (198, 40, 44))
                self.box(bx, by, bw, bh, (255, 148, 138), False)

    @staticmethod
    def _fmt_prob(prob):
        pct = prob * 100.0
        if pct <= 0.001:
            return '0%'
        if abs(pct - round(pct)) < 0.05 or pct >= 99.95:
            return f'{round(pct)}%'
        return f'{pct:.1f}%'

    @staticmethod
    def visible_hand_probability(info, hand_id):
        probs = info['probs']
        return probs.get(hand_id, 0.0) + (probs.get('backdo', 0.0) if hand_id == 'do' else 0.0)

    def draw_slot_machine(self):
        g, s = self.game, self.game.state
        syn = self.vm.hand_synergy(g)
        prob_info = self.vm.hand_probabilities(g)
        filled = len(s.get('rolled', []))
        count = len(s['selected'])
        capacity = g.rules['sticksPerToss']
        is_select = s['phase'] == 'SELECT' and not self.throw_until and not self.action
        if s.get('pending') and s['pending'].get('hand'):
            self.slot_hand_id = s['pending']['hand']['id']
        elif self.slot_hand_id == 'backdo':
            self.slot_hand_id = 'do'
        pv = self.vm.score_preview(g, self.slot_hand_id)
        ft = self.vm.flame_thresholds(g)
        tiers = self.vm.flame_tiers(g)
        fx = self.action_fx
        live_val = fx.get('value') if fx else None
        show_n = live_val['n'] if live_val else pv['total_n']
        show_m = live_val['m'] if live_val else pv['total_m']
        show_x = live_val['x'] if live_val else pv['total_x']
        show_eff = round(show_m * show_x, 2)
        show_gain = fx.get('delta', live_val['gain']) if live_val else pv['gain']
        has_sel = count > 0 or filled > 0 or bool(live_val)
        b_bon, b_liv = tiers['blueBonus'], tiers['blueLive']
        r_add, r_x = tiers['redAdd'], tiers['redX']
        b_diff = show_n - pv['base_chips']
        r_diff = show_eff - pv['base_mult']
        blue_tier = 0 if not has_sel else (
            3 if (b_diff >= b_bon[2] or (bool(live_val) and show_n >= b_liv[2])) else
            2 if (b_diff >= b_bon[1] or (bool(live_val) and show_n >= b_liv[1])) else
            1 if (b_diff >= b_bon[0] or (bool(live_val) and show_n >= b_liv[0])) else 0
        )
        red_tier = 0 if not has_sel else (
            3 if (show_x >= r_x[2] or r_diff >= r_add[2]) else
            2 if (show_x >= r_x[1] or r_diff >= r_add[1]) else
            1 if (show_x >= r_x[0] or r_diff >= r_add[0]) else 0
        )
        b_hot, r_hot = blue_tier > 0, red_tier > 0
        fire_lvl = max(blue_tier, red_tier)
        # Outer cabinet frame (x=24..318, y=282..822)
        cab_border = (255, 86, 56) if fire_lvl >= 3 else (232, 130, 50) if fire_lvl == 2 else (168, 135, 74)
        cab_inner = (160, 54, 42) if fire_lvl >= 3 else (120, 74, 42) if fire_lvl == 2 else (45, 70, 64)
        if self.draw_ui_img('ui-slot-cabinet.png', 24, 282, 294, 540):
            if fire_lvl >= 2:
                self.box(24, 282, 294, 540, cab_border, False)
                self.box(25, 283, 292, 538, cab_border, False)
        else:
            self.panel_box(24, 282, 294, 540, (16, 26, 27), cab_border, cab_inner)
        crown = self.load_ui_asset('slot-header.png')
        if crown is not None and hasattr(crown, 'draw'):
            crown.draw(171, 800, 274, 34)
        self.text(38, 770, '투척 슬롯', GOLD, bold=True)
        self.text_right(302, 770, f"{syn['total']} / {capacity}", INK, bold=True)
        self.box(36, 758, 270, 1, (48, 72, 66))
        # Recessed mechanical reel housing + right lever (y=704..754)
        self.box(34, 704, 274, 50, (8, 15, 16))
        self.box(34, 704, 274, 50, (60, 84, 77), False)
        rolled, roll_faces = s.get('rolled', []), s.get('roll_faces', [])
        for i in range(capacity):
            rx = 40 + i * 62
            if i < filled:
                coin = g.sticks[g.item(rolled[i])['type']]
                rk, sub = str(coin['rank'] or 'J'), ('앞' if roll_faces[i] == 'flat' else '뒤')
                rbg, rbd, rfg = (29, 47, 44), (181, 151, 90), (249, 227, 178)
            elif i < filled + count:
                uid = s['selected'][i - filled]
                coin = g.sticks[g.item(uid)['type']]
                rk = str(coin['rank'] or 'J')
                sub = '만능' if coin['rank'] is None else ('표시' if coin.get('marked') else '대기')
                matched = uid in syn['matched_uids']
                rbg, rbd, rfg = ((94, 21, 36), (242, 68, 91), (255, 244, 194)) if (matched and syn['tier'] >= 4) else \
                                ((79, 35, 14), (240, 126, 44), (255, 217, 173)) if (matched and syn['tier'] == 3) else \
                                ((60, 44, 14), (244, 193, 73), (255, 235, 156)) if (matched and syn['tier'] == 2) else \
                                ((39, 34, 21), (217, 178, 94), (255, 242, 204))
            else:
                rk, sub = '·', '빈칸'
                rbg, rbd, rfg = (12, 21, 21), (43, 65, 60), (118, 142, 136)
            if not self.draw_ui_img('ui-reel-slot.png', rx, 708, 56, 42):
                self.box(rx, 708, 56, 42, rbg)
            self.box(rx, 708, 56, 42, rbd, False)
            self.text_center(rx + 28, 735, rk, rfg, bold=True, max_w=48)
            self.text_center(rx + 28, 717, sub, MUTED, small=True, max_w=48)
        pulled = syn['total'] == capacity or bool(self.throw_until)
        self.box(292, 710, 10, 38, (32, 49, 47))
        self.box(292, 710, 10, 38, (107, 90, 56), False)
        knob_y = 712 if pulled else 738
        self.box(291, knob_y, 12, 10, GOLD if pulled else (224, 80, 59))
        # Balatro Blue × Red Score Stage (y=528..698) — full-box 4-side flame headroom & surge on uiSpec deltas
        now_t = time.monotonic()
        b_delta_min = float(ft.get('blueSurgeDelta', 20))
        r_delta_min = float(ft.get('redSurgeDelta', 1.0))
        if not has_sel:
            self.blue_surge_at = self.red_surge_at = 0.0
        else:
            if b_hot and self.slot_prev_n is not None and show_n >= self.slot_prev_n + b_delta_min:
                self.blue_surge_at = now_t
            elif not b_hot or (self.slot_prev_n is not None and show_n < self.slot_prev_n):
                self.blue_surge_at = 0.0
            if r_hot and self.slot_prev_eff is not None and show_eff >= self.slot_prev_eff + r_delta_min:
                self.red_surge_at = now_t
            elif not r_hot or (self.slot_prev_eff is not None and show_eff < self.slot_prev_eff):
                self.red_surge_at = 0.0
        self.slot_prev_n, self.slot_prev_eff = show_n, show_eff
        b_prog = (now_t - self.blue_surge_at) / 0.44 if (b_hot and self.blue_surge_at and not self.reduced) else 2.0
        r_prog = (now_t - self.red_surge_at) / 0.44 if (r_hot and self.red_surge_at and not self.reduced) else 2.0
        b_surge = b_hot and 0.0 <= b_prog < 1.0
        r_surge = r_hot and 0.0 <= r_prog < 1.0
        st_bg, st_bd = (17, 28, 48), EDGE
        self.box(34, 528, 274, 170, st_bg)
        self.box(34, 528, 274, 170, st_bd, False)
        cb = live_val['poker'] if live_val else pv['combo']
        c_name = cb.get('label', cb['name']) if cb else ('단일' if pv['tier'] == 1 else '없음')
        n_parts = ' '.join(p for p in (str(pv['base_chips']), f"+{pv['combo_chips']}" if pv['combo_chips'] else '', f"+{pv['up_chips']}" if pv['up_chips'] else '') if p)
        m_parts = ' '.join(p for p in (str(pv['base_mult']), f"+{pv['combo_mult']}" if pv['combo_mult'] else '', f"+{pv['extra_mult']}" if pv['extra_mult'] else '') if p)
        m_sub = (f"{show_m:g} ×{show_x:g}" if show_x != 1 else '확정 배율') if live_val else (m_parts + (f" ×{pv['total_x']:g}" if pv['total_x'] != 1 else ''))
        fps_list = tiers.get('fpsByTier', [0, 6.0, 8.0, 10.5])
        b_pop = round(math.sin(b_prog * math.pi) * 3) if b_surge else 0
        r_pop = round(math.sin(r_prog * math.pi) * 4) if r_surge else 0
        # Draw both flame/base score boxes FIRST so rising flames never obscure labels, x symbol, or combo pill
        bx, by, bw, bh = 44, 588, 104, 66
        rx, ry, rw, rh = 194, 588, 104, 66
        self._draw_flame_box('blue', blue_tier, bx, by, bw, bh, now_t, fps_list, flare=b_pop)
        self._draw_flame_box('red', red_tier, rx, ry, rw, rh, now_t, fps_list, 1.5, r_pop)
        # Header label + combo pill drawn above flame headroom
        self.text(44, 684, f"{pv['hand']['name']} 기준", INK, bold=True, small=True)
        if not self.draw_ui_img('ui-chip-pill.png', 184, 673, 118, 22):
            c_bg = (156, 26, 50) if pv['tier'] >= 4 else (143, 59, 16) if pv['tier'] == 3 else (107, 75, 14) if pv['tier'] == 2 else (32, 52, 51)
            self.box(184, 673, 118, 22, c_bg)
            self.box(184, 673, 118, 22, GOLD if cb else (72, 105, 99), False)
        c_ink = (255, 166, 170) if pv['tier'] >= 4 else (255, 214, 136) if pv['tier'] == 3 else GOLD if cb else MUTED
        self.text_in_box(184, 673, 118, 22, c_name, c_ink, small=True, pad=5)
        # Score box numbers & multiplication sign drawn LAST
        self.text_center(bx + bw / 2, by + bh - 14, '기본점수', INK, small=True, max_w=bw - 8)
        self.text_center(bx + bw / 2, by + 23, f"{show_n:,}", BLUE, hero=True, max_w=bw - 10)
        self.text_center(171, 618, '×', MUTED, big=True)
        self.text_center(rx + rw / 2, ry + rh - 14, '배율', INK, small=True, max_w=rw - 8)
        self.text_center(rx + rw / 2, ry + 23, f"{show_eff:g}", CORAL, hero=True, max_w=rw - 10)
        self.box(42, 566, 258, 17, NAVY)
        self.text_center(bx + bw / 2, 575, '확정 합계' if live_val else n_parts, MUTED, small=True, max_w=bw + 8)
        self.text_center(rx + rw / 2, 575, m_sub, MUTED, small=True, max_w=rw + 8)
        # Projected Score + Target Ratio Bar (y=532..568)
        pct = min(100, round(pv['target_ratio'] * 100))
        if not self.draw_ui_img('ui-total-bar.png', 42, 540, 258, 26):
            self.box(42, 540, 258, 26, (10, 18, 20))
            self.box(42, 540, 258, 26, (59, 88, 82), False)
        self.text(52, 553, '보유 증가' if live_val else '예상 보유', MUTED, small=True)
        self.text_center(174, 553, f"+{show_gain:,}점", GOLD, bold=True, max_w=138)
        self.text_right(292, 553, f"{pct}%", GREEN, bold=True, small=True)
        self.box(44, 532, 254, 5, (12, 23, 24))
        if pct > 0:
            bar_col = (255, 84, 61) if fire_lvl >= 3 else GOLD if fire_lvl == 2 else (61, 164, 240)
            self.box(44, 532, max(2, round(254 * pct / 100)), 5, bar_col)
        # Move phase: confirmed hand banner cleanly above docked rolled sticks (y=424..516)
        if s['phase'] == 'MOVE' and s.get('pending') and not live_val:
            hand = s['pending']['hand']
            mv = '뒤로 1칸' if hand['move'] < 0 else f"{hand['move']}칸"
            if not self.draw_ui_img('ui-banner-goal.png', 34, 428, 274, 84):
                self.box(34, 428, 274, 84, (38, 32, 17))
                self.box(34, 428, 4, 84, GOLD)
            self.text_center(171, 486, f"{hand['name']} · {mv} 확정", (255, 238, 176), big=True, max_w=250)
            self.text_center(171, 452, '보드에서 빛나는 칸을 선택하세요.', INK, small=True, max_w=250)
            return
        # Real-time conditional Yut Hand Probabilities + Score Preview Tabs (y=346..522)
        cond_bg = (16, 44, 42) if prob_info['is_exact'] else (16, 30, 36)
        cond_bd = GREEN if prob_info['is_exact'] else (78, 126, 140)
        self.box(34, 502, 274, 21, cond_bg)
        self.box(34, 502, 274, 21, cond_bd, False)
        self.text_in_box(34, 502, 274, 21, '확률 · ' + prob_info['condition'], GREEN if prob_info['is_exact'] else (172, 224, 242), small=True, pad=5)
        hands_to_show = [h for h in g.data['hands'] if not h.get('markedOnly')]
        cols = 3
        for idx, h in enumerate(hands_to_show):
            col, row_i = idx % cols, idx // cols
            tx = 34 + col * 93
            ty = 426 - row_i * 76
            hp = self.vm.score_preview(g, h['id'])
            pr = self.visible_hand_probability(prob_info, h['id'])
            zero_p = pr <= 0.0001
            active_tab = h['id'] == pv['hand']['id']
            tab_img = 'ui-tab-hand-active.png' if active_tab else 'ui-tab-hand.png'
            if not self.draw_ui_img(tab_img, tx, ty, 88, 70):
                tbg = (47, 38, 20) if active_tab else ((15, 22, 24) if zero_p else (20, 37, 37))
                tbd = GOLD if active_tab else ((50, 62, 66) if zero_p else ((204, 102, 52) if hp['fire_level'] >= 2 else (53, 82, 75)))
                self.box(tx, ty, 88, 70, tbg)
                self.box(tx, ty, 88, 70, tbd, False)
            elif active_tab:
                self.box(tx, ty, 88, 70, GOLD, False)
            mv = '뒤1' if h['move'] < 0 else f"{h['move']}칸"
            name_col = (255, 238, 174) if active_tab else ((122, 134, 138) if zero_p else INK)
            pct_col = (122, 134, 138) if zero_p else (GOLD if pr >= 0.30 else (136, 228, 255) if pr >= 0.12 else (210, 226, 222))
            self.text(tx + 7, ty + 56, h['name'], name_col, bold=True, small=True, max_w=38)
            self.text_right(tx + 81, ty + 56, self._fmt_prob(pr), pct_col, bold=not zero_p, small=True, max_w=46)
            # Visual probability bar (0..100%)
            self.box(tx + 7, ty + 37, 74, 7, (10, 18, 20))
            if not zero_p:
                fill_w = max(3, round(74 * min(1.0, pr)))
                bar_c = GOLD if pr >= 0.30 else (84, 198, 246) if pr >= 0.12 else (142, 196, 174)
                self.box(tx + 7, ty + 37, fill_w, 7, bar_c)
            self.text_center(tx + 44, ty + 18, f"+{hp['gain']:,} · {mv}", (122, 134, 138) if zero_p else GREEN, small=True, max_w=80)
            self.buttons.append((tx, ty, 88, 70, lambda hid=h['id']: setattr(self, 'slot_hand_id', hid)))
        self.text_in_box(220, 350, 88, 70, '도: 빽도 포함', MUTED, small=True, pad=2)
        # Bottom Recommendation / Guide Strip (y=292..340)
        if is_select and not self.show_recommendations:
            self.box(34, 294, 274, 44, (20, 34, 34))
            self.text_in_box(34, 294, 274, 44, '추천 꺼짐 · 위 윷 족보 탭으로 점수 비교', MUTED, small=True, pad=6)
        elif is_select and syn['total'] < capacity and syn.get('guide'):
            self.box(34, 294, 274, 44, (16, 38, 56))
            self.box(34, 294, 4, 44, (59, 166, 240))
            self.text_in_box(40, 294, 264, 44, syn['guide'], (146, 220, 255), small=True, pad=6)
        elif is_select and syn['total'] < capacity and syn['recommended']:
            best_next = max(r['next'] for r in syn['recommended'].values())
            nxt = '포카드' if best_next >= 4 else '트리플' if best_next == 3 else '원페어'
            self.box(34, 294, 274, 44, (16, 38, 56))
            self.box(34, 294, 4, 44, (59, 166, 240))
            self.text_in_box(40, 294, 264, 44, f"파란 패 추가 -> {nxt} 승격", (146, 220, 255), small=True, pad=6)
        elif is_select and syn['total'] == 0 and syn['opening_hint']:
            h = syn['opening_hint']
            self.box(34, 294, 274, 44, (16, 38, 56))
            self.box(34, 294, 4, 44, (59, 166, 240))
            self.text_in_box(40, 294, 264, 44, f"{h.get('combo_name', '짝')} 후보 ({h['count']}장) 보유", (146, 220, 255), small=True, pad=6)
        elif s['phase'] == 'DRAW':
            self.box(34, 294, 274, 44, (22, 40, 39))
            self.text_in_box(34, 294, 274, 44, '덱을 눌러 윷패를 뽑으세요.', MUTED, small=True, pad=6)
        else:
            self.box(34, 294, 274, 44, (20, 34, 34))
            self.text_in_box(34, 294, 274, 44, '위 윷 족보 탭을 눌러 점수 비교', MUTED, small=True, pad=6)

    def draw_compact_effect(self, fx, progress):
        g = self.game
        kind = fx['type']
        alerts = g.data['presentation'].get('alerts', {})
        if kind == 'step':
            rx, ry, rw, rh = 468, 736, 648, 78
            if not self.draw_ui_img('ui-ribbon-bar.png', rx, ry, rw, rh):
                self.box(rx, ry, rw, rh, (18, 33, 32))
                self.box(rx, ry, rw, rh, GOLD, False)
            self.draw_flow_steps(rx + 14, ry + 52, 3)
            who = '적 이동' if fx.get('enemy') else '말 이동'
            detail = fx.get('title') or f"{who} · {self.label_pos(fx.get('origin'))} → {self.label_pos(fx.get('pos'))}"
            self.text(rx + 16, ry + 18, detail, (247, 236, 210), True)
            return
        if kind == 'master':
            rx, ry, rw, rh = 468, 726, 648, 88
            self.box(rx, ry, rw, rh, (18, 33, 32))
            self.box(rx, ry, rw, rh, GOLD, False)
            self.draw_flow_steps(rx + 14, ry + 62, 4)
            self.text(rx + 16, ry + 36, f"{fx['title']} · 남은 개입 {fx['budget']}", GOLD, bold=True, max_w=616)
            self.text(rx + 16, ry + 14, fx['detail'], INK, small=True, max_w=616)
            return
        if self.battle_view and ((kind == 'telegraph' and fx.get('pos')) or kind in ('strike', 'battleEnd')):
            self.draw_battle_arena(fx, progress)
            return
        limit = fx.get('maxHp', 0) * alerts.get('lowHpRatio', .25)
        warning = kind in ('telegraph', 'alert') or (kind == 'strike' and fx['side'] == 'enemy' and fx['before'] > limit >= fx['after'] > 0)
        if fx.get('hpAfter') is not None:
            warning = warning or fx['hpBefore'] > limit >= fx['hpAfter'] > 0
        value = fx.get('value')
        factor = (value['x'] if value else fx.get('multiplier')) or 1
        lucky = factor >= alerts.get('luckyFactor', 1.8) or (kind == 'tile' and fx.get('positive', False))
        color = RED if warning else GOLD if lucky else GREEN
        fill = (52, 22, 24) if warning else (52, 38, 20) if lucky else (18, 34, 32)
        if value or kind == 'tile':
            rx, ry, rw, rh = 458, 706, 668, 108
            self.box(rx, ry, rw, rh, fill)
            self.box(rx, ry, rw, rh, color, False)
            self.draw_flow_steps(rx + 14, ry + 82, 2 if value else 4)
            if value:
                head = fx['title'] + ' 점수'
                if value['poker']:
                    poker = value['poker']
                    head += ' · ' + poker.get('label', poker['name'])
                    if poker.get('jokerRanks'):
                        head += ' (조커 ' + ','.join(map(str, poker['jokerRanks'])) + ')'
                self.text(rx + 16, ry + 56, head, GOLD, bold=True, max_w=636)
                rows = [('기본', f"{value['n']:,}"), ('배율', f"×{value['m']:g}"),
                        ('추가배율', f"×{value['x']:.2f}"), ('획득', f"{fx['delta']:+,}")]
                for i, (label, amount) in enumerate(rows):
                    if self.reduced or progress >= i * .19:
                        self.text(rx + 16 + i * 160, ry + 32, label, MUTED)
                        self.text(rx + 16 + i * 160, ry + 10, amount, GOLD if i < 3 else GREEN, True)
            else:
                delta = fx.get('delta', 0)
                amount = round(delta * (1 if self.reduced else progress))
                self.text(rx + 16, ry + 52, fx.get('title', '칸 효과'), INK, True)
                self.text(rx + 16, ry + 22, f"{amount:+,}점" if delta else fx.get('detail', ''), GREEN if delta >= 0 else RED, True)
                if fx.get('hpAfter') is not None and fx['hpBefore'] != fx['hpAfter']:
                    hp = round(fx['hpBefore'] + (fx['hpAfter'] - fx['hpBefore']) * (1 if self.reduced else progress))
                    self.text(rx + 280, ry + 22, f"HP {hp} / {fx['maxHp']}", RED if warning else GREEN)
            return
        x, y = 540, 470
        self.box(x, y, 498, 167, fill)
        self.box(x, y, 498, 167, color, False)
        if warning or lucky:
            self.text(x + 17, y + 132, 'WARNING' if warning else 'LUCKY', color, True)
        if kind in ('telegraph', 'alert'):
            self.sprite_frame('warning', 'burst', x + 412, y + 89, 90, progress)
            self.text(x + 17, y + 92, fx['title'], INK, True)
            self.lines(x + 17, y + 54, fx.get('detail', ''), 34)
        elif kind == 'wagerResult':
            flipping = not self.reduced and progress < .65
            coin = g.sticks[g.item(fx['item'])['type']]
            self.sprite_frame(self.coin_art(coin), 'toss' if flipping else 'front' if fx['face'] == 'flat' else 'back',
                              x + 390, y + 85, 102, progress / .65)
            self.text(x + 17, y + 83, '코인 내기' if flipping else fx['title'] + f" · 첫 타격 ×{fx['factor']:g}", GOLD, True)
        elif kind == 'strike':
            hp = round(fx['before'] + (fx['after'] - fx['before']) * (1 if self.reduced else progress))
            title = '아군 HP 위험' if warning else '아군 타격' if fx['side'] == 'player' else '적 타격'
            self.text(x + 17, y + 95, f"{title} · 피해 {fx['damage']}", RED, True)
            self.text(x + 17, y + 67, f"남은 HP {hp} / {fx.get('maxHp', fx['before'])}")
            self.box(x + 17, y + 38, 300, 8, (91, 56, 54))
            if hp:
                self.box(x + 17, y + 38, 300 * hp / max(1, fx.get('maxHp', fx['before'])), 8, RED)
            self.sprite_frame('impact', 'burst', x + 425, y + 75, 88, progress)
        else:
            delta = fx.get('delta', 0)
            label = fx.get('title', '변화')
            if kind == 'battleEnd':
                label += f" 격파 · ×{fx['multiplier']:g}" if fx['win'] else ' · 말 쓰러짐'
            self.text(x + 17, y + 91, label, INK, True)
            amount = round(delta * (1 if self.reduced else progress))
            self.text(x + 17, y + 51, f"{amount:+,}점" if delta else fx.get('detail', ''), GREEN if delta >= 0 else RED, True)
            self.sprite_frame('warning' if warning else 'score' if lucky else 'impact', 'burst', x + 419, y + 71, 88, progress)

    def render_compact(self, now):
        g, s = self.game, self.game.state
        phase = s['phase']
        if phase in ('DRAW', 'REVEAL', 'SELECT', 'MOVE', 'RESOLVE'):
            self.metrics()
            group = g.active()
            if group:
                health = sum(s['pieces'][i]['hp'] for i in group['ids'])
                full = sum(g.stats(s['pieces'][i])['maxHp'] for i in group['ids'])
                fx = self.action_fx or {}
                if not self.reduced and fx.get('type') == 'strike' and fx.get('side') == 'enemy' and fx['id'] == group['id']:
                    health = round(fx['before'] + (fx['after'] - fx['before']) * self.effect_progress())
                if not self.draw_ui_img('ui-hud-plaque.png', 16, 838, 230, 56):
                    self.box(16, 838, 230, 56, (12, 24, 26))
                    self.box(16, 838, 230, 56, (96, 126, 114), False)
                hp_ratio = max(0.0, min(1.0, health / max(1, full)))
                hp_col = RED if hp_ratio <= .3 else GREEN
                self.text(28, 882, f"{g.row['id']} · {g.row.get('mapName', '윷판')}", MUTED, small=True, max_w=206)
                self.text(28, 860, f"말 {g.name(group)}", GOLD, bold=True, max_w=96)
                self.text_right(234, 860, f"HP {health}/{full}", hp_col, bold=True, max_w=114)
                self.box(28, 843, 206, 5, (20, 32, 34))
                if hp_ratio > 0:
                    self.box(28, 843, max(3, round(206 * hp_ratio)), 5, hp_col)
            self.compact_hand(now)
            self.draw_slot_machine()
            layers = visible_layers(snapshot_layers(g, self.hover_path, fast=True), self.layers)
            self.draw_board(layers)
            self.button(1064, 842, 200, 48, '전체 지도 [M]' if self.map_overview else '말 주변 [M]',
                        self.toggle_map, not self.action and not self.throw_until)
            self.draw_action()
        elif phase == 'ROUND':
            self.round_picker()
        elif phase == 'TRAIT':
            self.compact_risk()
        elif phase == 'SHOP':
            self.compact_shop()
        elif phase in ('REWARD', 'CHOICE', 'PREP'):
            self.metrics()
            self.between_rounds()
            if phase == 'REWARD':
                actions = self.reward_actions()
            elif phase == 'CHOICE':
                actions = [('상점으로', g.enter_shop, True),
                           (f'상점 건너뛰기 · +{g.interest()}냥', lambda: g.advance_round(True), g.ready_for_next_round())]
            else:
                actions = [('라운드 출전', self.primary, len(s['deck']) >= g.rules['minDeckSize'])]
            self.quick_actions(actions, y=282, width=240)
        elif phase in ('WIN', 'LOSE'):
            self.metrics()
            self.panel_box(300, 360, 680, 340, (18, 34, 34), GOLD if phase == 'WIN' else RED, (68, 102, 94))
            self.text_center(640, 646, '3막 완주 승리!' if phase == 'WIN' else '라운드 종료', GOLD if phase == 'WIN' else RED, hero=True)
            self.text_center(640, 586, f"완주 확정 {s['score']:,} / 목표 {s['target']:,}점", INK, big=True, max_w=620)
            self.text_center(640, 536, f"도달 라운드 {g.row['id']} · 보유 재화 {s['coins']}냥 · 런 누적 {s['total']:,}점", MUTED, max_w=620)
            self.quick_actions([('같은 시드로 다시 시작', lambda: setattr(self, 'splash', 'title'), True),
                                ('개발자 보기', lambda: setattr(self, 'developer', True), True)], y=408, width=250)
        if self.message and self.message != '장면 선택 후 드로우 → 공개 → 윷 4개 선택 → 투척':
            self.text(22, 16, self.message[:84], MUTED)
        if self.deck_reveal_started is not None:
            self.deck_reveal(now)
        elif not self.action and not self.throw_until:
            if self.notice_until > now:
                self.draw_notice(self.notice_text, self.notice_until-now)

    def render(self):
        if self.metric_round != self.game.state['round']: self.reset_score_feedback()
        self.buttons = []; self.card_hitboxes = []; self.hover_path = None
        self.p.clear_canvas()
        phase = self.game.state['phase']
        bg_asset = ('ui-bg-title.png' if self.splash in ('title', 'deck')
                    else 'ui-bg-round.png' if phase in ('ROUND', 'TRAIT')
                    else 'ui-bg-shop.png' if phase == 'SHOP'
                    else 'ui-bg-main.png')
        if not self.draw_ui_img(bg_asset, 0, 0, W, H):
            self.box(0, 0, W, H, NAVY)
        now = time.monotonic()
        context = (self.splash, self.game.state['round'], self.game.state['phase'])
        if context != self.play_context:
            self.play_context = context
            self.pane()
            self.card_click = None
            self.inspect_coin = None
        if self.splash:
            if self.splash == 'loading':
                self.tick_loading(now)
            if self.splash:
                self.draw_splash()
                self.present()
                return
        self.tick_motion(now)
        if self.compact:
            self.render_compact(now)
            self.present()
            return
        if self.game.state['phase'] == 'ROUND':
            self.round_picker()
            self.present()
            return
        if self.game.state['phase'] == 'TRAIT' and self.game.state['select_rounds'] and not self.edit:
            self.text(84, 770, f"{self.game.row['act']}막 · {self.game.row['id']}", GOLD, True)
            self.draw_deck_cover(97, 546, 108, 162, count=len(self.game.state['deck']))
            self.compact_risk()
            self.present()
            return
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
        if self.deck_reveal_started is not None:
            self.deck_reveal(now)
        elif self.notice_until > now and not self.action and not self.throw_until:
            self.draw_notice(self.notice_text, self.notice_until-now)
        if self.diagnostics:
            self.text(275, 805, '진단: rng=' + str(self.game.state['rng']) + ' rev=' + str(self.game.state['revision']) + ' turn=' + str(self.game.state['turn']), MUTED)
        self.present()

    def present(self):
        view = (self.splash, self.game.state['phase'], self.play_pane, self.edit, self.shop_services,
                self.deck_reveal_started, self.inspect_coin, self.action_fx['type'] if self.action_fx else None)
        if self.inspect_coin is not None:
            self.coin_detail()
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
        if self.inspect_coin is not None:
            if confirm or key == p.SDLK_ESCAPE:
                self.inspect_coin = None
                self.buttons.clear()
            elif key == p.SDLK_TAB:
                self.key_focus = 0
            return
        if self.deck_reveal_started is not None:
            if confirm:
                self.activate(self.continue_round)
            return
        if (key == p.SDLK_m or key in (ord('+'), getattr(p, 'SDLK_KP_PLUS', -1))) and not self.splash and not self.action and not self.throw_until and state['phase'] in ('DRAW', 'REVEAL', 'SELECT', 'MOVE', 'RESOLVE'):
            self.toggle_map()
            return
        round_picker = state['phase'] == 'ROUND'
        risk_popup = state['phase'] == 'TRAIT' and state['select_rounds']
        if (self.compact or round_picker or risk_popup) and not self.splash:
            if key == p.SDLK_ESCAPE:
                self.key_focus = None
                if wager_open:
                    self.choose_wager()
                elif self.play_pane:
                    self.step_back_pane()
                else:
                    self.key_route = ''
                    self.hover_path = None
                return
            if wager_open and key == p.SDLK_SPACE and self.key_focus is None:
                self.choose_wager()
                return
            if key == p.SDLK_TAB and self.buttons:
                self.key_focus = 0 if self.key_focus is None else (self.key_focus + 1) % len(self.buttons)
                return
            if not self.action and not self.throw_until and state['phase'] in ('DRAW', 'SELECT', 'MOVE'):
                if key == getattr(p, 'SDLK_h', ord('h')):
                    if self.play_pane == 'hands':
                        self.pane(self.help_return)
                    elif not self.play_pane or self.play_pane == 'menu':
                        self.open_hands_help(self.play_pane)
                    return
                if key == getattr(p, 'SDLK_g', ord('g')):
                    self.toggle_recommendations()
                    return
            if round_picker and index is not None:
                available = [card for card in game.round_cards() if card['available']]
                if available:
                    if index < len(available):
                        self.activate(lambda: self.choose_round(available[index]['index']))
                    return
            if state['phase'] == 'SHOP' and not self.play_pane and confirm and self.key_focus is None:
                label, callback, enabled = self.shop_exit_action('다음 라운드 선택')
                if enabled:
                    self.activate(callback)
                else:
                    self.announce(label)
                return
            if state['phase'] == 'SHOP' and not self.play_pane and index is not None:
                if index < min(3, len(state['shop'])):
                    offer = state['shop'][index]
                    enabled, reason, _, _, _ = self._shop_offer_status(offer)
                    if enabled:
                        if offer['kind'] == 'pieceTrait':
                            def open_target(ix=index):
                                self.shop_target = ix
                                self.pane('shop-target')
                            self.activate(open_target)
                        else:
                            self.activate(lambda ix=index: self.compact_buy(ix))
                    elif reason:
                        self.announce(reason)
                return
            if state['phase'] == 'MOVE' and not self.play_pane and not self.action and not self.throw_until:
                options = game.route_options()
                if options:
                    pages = max(1, (len(options) + 5) // 6)
                    page = self.play_index % pages
                    visible = options[page * 6:page * 6 + 6]
                    if index is not None:
                        if index < len(visible):
                            self.activate(lambda d=visible[index]: self.pick_destination(d))
                        return
                    if confirm and self.key_focus is None:
                        dest = self.key_route if self.key_route in options else visible[0]
                        self.activate(lambda d=dest: self.move(d))
                        return
            if (state['phase'] == 'SELECT' and not self.play_pane and not self.action and not self.throw_until):
                if index is not None:
                    if index < len(state['hand']):
                        self.activate(lambda: self.compact_pick(state['hand'][index]))
                    return
                if key == getattr(p, 'SDLK_r', ord('r')):
                    if state['selected'] and state['swaps'] and not state.get('rolled'):
                        self.activate(self.compact_swap)
                    return
                if confirm and self.key_focus is None:
                    self.activate(self.toss)
                    return
            if index is not None and index < len(self.buttons):
                self.activate(self.buttons[index][4])
                return
            if confirm and self.buttons:
                self.activate(self.buttons[self.key_focus or 0][4])
                return
            return
        if self.compact and self.splash == 'deck':
            if key == p.SDLK_ESCAPE:
                self.splash = 'title'
            elif key == p.SDLK_TAB and self.buttons:
                self.key_focus = 0 if self.key_focus is None else (self.key_focus + 1) % len(self.buttons)
            elif index is not None and index < len(self.buttons):
                self.activate(self.buttons[index][4])
            elif confirm and self.buttons:
                self.activate(self.buttons[self.key_focus or 0][4])
            return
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
        if wager_open and key == p.SDLK_SPACE and self.key_focus is None:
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
                self.compact_pick(state['hand'][index])
            elif key == p.SDLK_r:
                game.swap()
            elif confirm:
                self.primary()

    def run(self):
        import pico2d as p
        self.p = p; p.open_canvas(W, H, sync=False)
        try:
            reg_path, bold_path = self.find_font()
            self.small = p.load_font(bold_path, 14)
            self.font = p.load_font(reg_path, 18)
            self.bold = p.load_font(bold_path, 18)
            self.large = p.load_font(bold_path, 28)
            self.hero = p.load_font(bold_path, 32)
            self.wordmark = p.load_font(bold_path, 76)
            self._build_glyph_map(self.font)
            if self.testing:
                self.begin_loading()
            else:
                self.load_card_back()
                for fname in (self.game.data.get('uiSpec') or {}).get('uiAssets', []):
                    self.load_ui_asset(fname)
                for key in list(self.game.data['presentation']['sprites']['objects'].keys()):
                    try:
                        self.load_art(key)
                    except (OSError, RuntimeError):
                        pass
            running = True
            frame_budget = 1.0 / 60.0
            while running:
                frame_t0 = time.perf_counter()
                input_used = False
                for event in p.get_events():
                    if event.type == p.SDL_QUIT:
                        running = False
                    elif event.type == p.SDL_MOUSEMOTION:
                        self.mouse = (event.x, H - 1 - event.y)
                        if not self.compact:
                            self.key_route = None
                    elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == 1:
                        self.mouse = (event.x, H - 1 - event.y)
                        mx, my = self.mouse
                        state = self.game.state
                        can_inspect = (self.compact and not self.splash and self.inspect_coin is None
                                       and self.deck_reveal_started is None and not self.action
                                       and not self.throw_until and not self.play_pane
                                       and state['phase'] in ('DRAW', 'SELECT'))
                        card = next((c for c in reversed(self.card_hitboxes)
                                     if c[0] <= mx <= c[0] + c[2] and c[1] <= my <= c[1] + c[3]), None) if can_inspect else None
                        try:
                            if card and (not input_used or (self.card_click and self.card_click[0] == card[4])):
                                input_used = True
                                self.click_hand_card(card[4])
                                continue
                            if input_used:
                                continue
                            self.finish_card_click(force=True)
                            hit = next((b for b in self.buttons
                                        if b[0] <= mx <= b[0] + b[2] and b[1] <= my <= b[1] + b[3]), None)
                            if hit:
                                input_used = True
                                self.activate(hit[4])
                            elif self.inspect_coin is not None:
                                input_used = True
                            elif self.compact and not self.splash and self.deck_reveal_started is None and not self.action and not self.throw_until and self.game.state['phase'] in ('DRAW', 'REVEAL', 'SELECT', 'MOVE'):
                                if self._in_board_rect(*self.mouse, 0):
                                    input_used = True
                                    self.toggle_map()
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
                            if event.key == p.SDLK_ESCAPE:
                                self.card_click = None
                            else:
                                self.finish_card_click(force=True)
                            self.handle_key(event.key)
                        except (ValueError, KeyError) as error:
                            self.message = str(error)
                self.finish_card_click()
                self.render()
                rem = frame_budget - (time.perf_counter() - frame_t0)
                if rem > 0.0015:
                    time.sleep(rem - 0.001)
        finally: p.close_canvas()
