"""pico2d scene runner. SDL is imported only when App.run() is called."""
from collections import OrderedDict
from pathlib import Path
import math
import os
import time
import json
from engine import Game, ROOT, SHARED
from view_model import FrameViewModel, LAYER_NAMES, snapshot_layers, visible_layers
from sound import Sound
from combat_juice import CombatJuice

W, H = 1280, 900
DEAL_FLIGHT, DEAL_STAGGER = .38, .065
# 규칙 v4 §5: 리롤한 패가 덱으로 갔다가 새 패가 같은 자리로 돌아오는 시간.
REROLL_FLIGHT = .5
DECK_CENTER = (93, 155)
CARD_RATIO = 94 / 130  # 덱 뒷면(DECK_COVER)과 같은 폭:높이
CARD_GLOW_PAD = 4  # card-v5 추천 빛: manifest-card-v5 display_outset(화면 4px), 카드 뒤에 그린다
INK, MUTED, GOLD, RED, GREEN = (245, 233, 206), (187, 196, 212), (247, 196, 109), (251, 154, 135), (135, 224, 179)
NAVY, PANEL, EDGE = (25, 30, 43), (35, 43, 58), (74, 89, 114)
BLUE, CORAL, DARK_INK = (142, 198, 245), RED, (18, 21, 33)
# 불꽃 4단 색: 외곽선 -> 바깥 -> 중간 -> 심지
FLAME_RED = ((92, 18, 34), (226, 70, 58), (250, 176, 82), (255, 238, 196))
FLAME_BLUE = ((16, 34, 92), (52, 118, 226), (128, 196, 255), (228, 246, 255))
PIXEL_ASSETS = SHARED / 'assets' / 'pixel'
LACQUER_ASSETS = SHARED / 'assets' / 'lacquer'
PIXEL_V2_ASSETS = SHARED / 'assets' / 'pixel-v2'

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

from layout import PICK_LIFT


class App:
    # 집은 패 목록(다중 선택). card_menu는 예전 한 장 API와의 호환용: 마지막에 집은 패, None을 넣으면 모두 놓는다.
    @property
    def card_menu(self):
        picked = getattr(self, 'picked', None)
        return picked[-1] if picked else None

    @card_menu.setter
    def card_menu(self, uid):
        self.picked = [] if uid is None else [uid]

    def __init__(self, seed=20261109, font=None, data=None):
        self.game = Game(data=data, seed=seed)
        # 전투가 HP 0으로 끝나면 그 장면을 COMBAT_OUTRO초 보여 준 뒤 닫는다(2026-12-07).
        self.game.defer_combat_end = True
        self.game.manual_combat_draw = True  # 전투 다음 차례도 덱을 눌러 패를 뽑는다(2026-12-07)
        self.combat_popups, self.combat_moves = [], []
        self.combat_outro = None
        self.enemy_turn = None
        # HP 잔상·히트스탑·스킬 이펙트 일정(v6 손맛, 2026-12-11). 화면은 juice.sync()로 그린다.
        self.juice = CombatJuice()
        self._seen_skill_events = None
        # v6 코어(유닛 소환·공방·길잡이·드롭·웨이브, docs/architecture/v6-contract.md). 실제 판 시작(tick_loading)에서만
        # 켠다. 테스트·검토 장면이 game.start를 직접 부르면 꺼진 채로 남아 기존 규칙·기대값과 같다.
        self.v6 = True
        self.v6_seen_seq = 0
        self.v6_reset_ui()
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
        self.loot_buttons = []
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
        self.v3_fx = []
        # 규칙 v4 조작 상태: 패 위 버튼, 리롤 비행, 레버, 소지품 창.
        self.card_menu = None
        self.reroll_fx = None
        self.lever_pulled = 0.0
        self.inventory_open = False
        self.gm_focus = None
        self.inspected_tile = None
        self.item_fx = None
        self.overlay_buttons = []
        self.sound = Sound(enabled=not self.testing)
        self.gm_voice = None  # (대사, 시작 시각, 재생한 글자 수)
        self.throw_until = self.throw_started = 0
        self.route_defer = False
        # 규칙 v5 연출: 연산마다 상자 튀기·코인 분출, 하나씩 던지기 릴 정지 시각.
        self.score_ops = []
        self.box_bump = {}
        self.coin_particles = []
        self.reel_stops = []
        self.layers = {name: True for name in LAYER_NAMES}
        self.buttons = []; self.mouse = (0, 0); self.hover_path = None
        self.key_focus = None
        self.focus_view = None
        self.shop_services = False; self.edit = False; self.edit_index = 0; self.target = 0; self.inventory_page = 0
        self.message = '장면 선택 후 드로우 → 공개 → 윷 4개 선택 → 투척'
        self.reduced = False; self.effects = True; self.fx_start = 0; self.fx_rows = []; self.drawing_until = 0
        self.help_return = ''
        self.metric_start = 0; self.sprite = None; self.reset_score_feedback()

    @property
    def compact(self):
        return not self.testing and not self.edit and not self.developer

    @property
    def show_recommendations(self):
        return not self.game.state.get('hints_off', False)

    def pane(self, mode=''):
        self.play_pane = mode
        self.play_index = 0

    def open_hands_help(self, return_to=''):
        self.help_return = return_to
        self.pane('hands')

    def toggle_recommendations(self):
        self.game.toggle_hints()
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
        # pixel-v2(card-v5 등 v2 화면 전용 리소스)는 맨 뒤에서 찾는다. 예전 화면이 쓰는 같은 이름 파일을 가리지 않는다.
        paths = (LACQUER_ASSETS / filename, PIXEL_ASSETS / filename) + tuple(
            directory / name for name in names for directory in (ROOT / 'assets', SHARED / 'assets')
        ) + (PIXEL_V2_ASSETS / filename,)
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

    def draw_deck_cover(self, x, y, w, h, clickable=False, count=0, on_click=None):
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
            self.buttons.append((x, y - 22, w + 6, h + 22, on_click or self.primary))

    def toggle_map(self):
        # 규칙 v4: 확대 지도 기능을 없앴다. 항상 전체 보드 화면을 쓴다.
        self.map_overview = True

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

    def begin_loading(self, basic_board=False):
        self.basic_board = basic_board
        self.board_failed = False
        self.splash = 'loading'
        self.loading_tick = time.monotonic()
        self.loading_bar = 0
        self.load_error = ''

    def pick_starter(self, starter):
        self.starter = starter
        self.map_overview = True
        self.deck_reveal_started = self.inspect_coin = self.battle_view = None
        self.v3_fx.clear()
        self._v2_score_motion = None
        self.notice_until = self.opening_cue_until = 0
        self.combat_outro = self.enemy_turn = None
        self.juice.reset()
        self.v6_seen_seq = 0
        self.v6_reset_ui()
        self.message = ''
        # 첫 판의 1라운드에만 게임마스터 튜토리얼을 띄운다. 끝까지 보거나 건너뛰면 이 실행 동안 다시 띄우지 않는다.
        self.tutorial = None if getattr(self, 'tutorial_finished', False) else dict(seen=set(), last=None, round=None)
        self.begin_loading()

    def finish_tutorial(self):
        self.tutorial = None
        self.tutorial_finished = True

    def starter_page(self):
        start = self.deck_page * 3
        return self.game.data['starterDecks'][start:start + 3]

    def draw_splash(self):
        if self.splash == 'title':
            if not self.draw_ui_img('title-board.png', 568, 132, 700, 616):
                self.draw_ui_img('title-crest.png', 746, 300, 300, 300)
            self.draw_ui_img('title-crest.png', 104, 654, 48, 48)
            self._draw_text_raw(self.wordmark, 102, 569, '윷토체스', INK)
            self.box(104, 510, 146, 2, GOLD)
            self.text(104, 462, '윷을 던져 길을 고르고,', INK, big=True, max_w=442)
            self.text(104, 419, '말이 완주하면 점수를 얻습니다.', MUTED, max_w=442)
            self.button(106, 310, 300, 62, '게임 시작 [Enter]', lambda: setattr(self, 'splash', 'deck'), primary=True)
            motion = '켜짐' if self.reduced else '꺼짐'
            self.button(106, 242, 210, 40, '동작 줄이기 · ' + motion, self.toggle_motion)
            return
        if self.splash == 'deck' and self.compact:
            decks = self.game.data['starterDecks']
            pages = max(1, (len(decks) + 2) // 3)
            page = self.play_index % pages
            visible = decks[page * 3:page * 3 + 3]
            title = '출전 덱 선택' + (f'  ({page + 1}/{pages})' if pages > 1 else '')
            self.text(84, 790, title, INK, hero=True)
            self.text_right(1196, 788, '시작 덱 하나를 고르세요.', MUTED, max_w=520)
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
            if getattr(self, 'board_failed', False):
                self.button(440, 304, 400, 44, '기본 판으로 시작', lambda: self.begin_loading(True))
            self.button(440, 362, 190, 44, '다시 시도', self.begin_loading, primary=True)
            if not self.testing:
                self.button(650, 362, 190, 38, '덱 선택으로', lambda: setattr(self, 'splash', 'deck'))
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
                self.game.v6 = self.v6  # 새 판마다 v6 켜기(엔진 start가 시작 말을 유닛으로 대응시킨다)
                try:
                    self.game.start(starter=self.starter, prepare=True, select_rounds=True,
                                    seeded_match=not getattr(self, 'basic_board', False))
                except ValueError as error:
                    self.load_error = str(error) or '전장 생성 실패'
                    self.board_failed = True
                    return
                self.v6_seen_seq = 0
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

    def find_pixel_font(self):
        """assets/fonts의 갈무리 글꼴 3종이 모두 있으면 경로를 돌려준다. 하나라도 없으면 기존 글꼴을 쓴다."""
        folder = ROOT / 'assets' / 'fonts'
        files = {'9': folder / 'Galmuri9.ttf', '11': folder / 'Galmuri11.ttf', '11b': folder / 'Galmuri11-Bold.ttf'}
        if all(path.is_file() for path in files.values()):
            return {key: str(path) for key, path in files.items()}
        return None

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
            img, w_px, h_px = entry
            # 홀수 크기를 가운데 기준으로 그리면 0.5px 어긋나 번지므로 정수 좌하단에 맞춘다.
            img.draw_to_origin(round(x), round(y - h_px / 2), w_px, h_px)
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
            unit = 22.5 if hero else 16.6 if big else 10.1 if small else 10.9
            w_px = round(sum(unit * (1.55 if ord(c) > 127 else 0.72) for c in txt))
            h_px = 40 if hero else 32 if big else 18 if small else 20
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

    def shade(self, x, y, w, h, alpha=70):
        """반투명 어둡게(사용자 요청 2026-12-07): 지금 단계에서 누를 것이 없는 영역을 살짝 가라앉힌다."""
        if not getattr(self, 'p', None):
            return
        try:
            from pico2d import pico2d as canvas
            canvas.SDL_SetRenderDrawBlendMode(canvas.renderer, canvas.SDL_BLENDMODE_BLEND)
        except Exception:
            return
        try:
            self.p.draw_rectangle(round(x), round(y), round(x + w), round(y + h), 10, 21, 27, alpha, filled=True)
        finally:
            canvas.SDL_SetRenderDrawBlendMode(canvas.renderer, canvas.SDL_BLENDMODE_NONE)

    def rounded_box(self, x, y, w, h, r, color, top_only=False):
        """모서리가 둥근 단색 상자(외곽선 없음)."""
        r = max(0, min(r, w // 2, h // 2))
        body_y = y if top_only else y + r
        self.box(x, body_y, w, h - r - (body_y - y), color)
        for i in range(r):
            inset = r - int(math.sqrt(max(0.0, r * r - (r - i - .5) ** 2)))
            self.box(x + inset, y + h - 1 - i, w - inset * 2, 1, color)
            if not top_only:
                self.box(x + inset, y + i, w - inset * 2, 1, color)

    def draw_frame9(self, filename, x, y, w, h, corner=.24):
        """장식 카드 틀을 9분할로 그린다: 모서리는 비율 유지, 변과 가운데만 늘린다."""
        img = self.load_ui_asset(filename)
        if img is None or not hasattr(img, 'clip_draw'):
            return False
        iw, ih = img.w, img.h
        c = round(min(iw, ih) * corner)
        t = max(8, min(round(min(w, h) * .3), round(c * min(w / iw, h / ih))))
        xs = ((0, c, x, t), (c, iw - 2 * c, x + t, w - 2 * t), (iw - c, c, x + w - t, t))
        ys = ((0, c, y, t), (c, ih - 2 * c, y + t, h - 2 * t), (ih - c, c, y + h - t, t))
        for sx, sw, dx, dw in xs:
            for sy, sh, dy, dh in ys:
                if dw > 0 and dh > 0:
                    img.clip_draw(sx, sy, sw, sh, dx + dw / 2, dy + dh / 2, dw, dh)
        return True

    def draw_pixel9(self, filename, x, y, w, h, corner, frames=1, frame=0):
        """픽셀아트 9-slice: 모서리는 정수배(3·2·1배 중 들어가는 가장 큰 배율), 변과 가운데만 늘린다."""
        img = self.load_ui_asset(filename)
        if img is None or not hasattr(img, 'clip_draw'):
            return False
        fw, ih = img.w // frames, img.h
        ox = (frame % frames) * fw
        scale = next((k for k in (3, 2, 1) if min(w, h) >= corner * k * 2 + k), 1)
        t = corner * scale
        xs = ((0, corner, x, t), (corner, fw - 2 * corner, x + t, w - 2 * t), (fw - corner, corner, x + w - t, t))
        ys = ((0, corner, y, t), (corner, ih - 2 * corner, y + t, h - 2 * t), (ih - corner, corner, y + h - t, t))
        for sx, sw, dx, dw in xs:
            for sy, sh, dy, dh in ys:
                if sw > 0 and sh > 0 and dw > 0 and dh > 0:
                    img.clip_draw(ox + sx, sy, sw, sh, round(dx + dw / 2), round(dy + dh / 2), round(dw), round(dh))
        return True

    def draw_pixel_sprite(self, filename, x, y, scale):
        """작은 픽셀 배지를 정수배로 그린다(x, y는 왼쪽 아래)."""
        img = self.load_ui_asset(filename)
        if img is None or not hasattr(img, 'draw'):
            return False
        img.draw(round(x + img.w * scale / 2), round(y + img.h * scale / 2), img.w * scale, img.h * scale)
        return True

    def panel_box(self, x, y, w, h, fill=PANEL, border=EDGE, inner=EDGE):
        # 그림자가 어긋나 들어 있던 패널 이미지 대신 단색 패널을 그린다.
        self.box(x + 4, y - 4, w, h, (10, 13, 20))
        self.box(x, y, w, h, (26, 32, 46))
        self.box(x, y, w, h, EDGE, False)
        self.box(x + 1, y + h - 2, w - 2, 1, (64, 76, 98))
        if border in (RED, GREEN, BLUE, GOLD):
            self.box(x + w * .12, y + h - 4, min(60, w * .18), 2, border)

    def button(self, x, y, w, h, title, callback, enabled=True, primary=False):
        hot = enabled and x <= self.mouse[0] <= x + w and y <= self.mouse[1] <= y + h
        kind = 'disabled' if not enabled else 'primary' if primary else 'secondary'
        skin = f"ui-btn-{kind}{'-hot' if hot else ''}.png"
        ink = DARK_INK if enabled and primary else INK if enabled else MUTED
        if not self.draw_ui_img(skin, x, y, w, h):
            self.box(x, y, w, h, GREEN if enabled and primary else PANEL)
            self.box(x, y, w, h, EDGE, False)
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
        if getattr(self, '_v2_frame_active', False):
            from layout import PLAY
            r = PLAY['board']
            return r.x, r.y, r.x + r.w, r.y + r.h
        return (336, 318, 1256, 858) if (self.compact and not self.edit) else None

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
        if getattr(self, '_v2_frame_active', False):
            from layout import board_geometry
            centers, transform = board_geometry(board)
            self._board_grid_transform = transform
            self._board_min_px = 48
            return centers, 1.0
        if self.compact and not self.edit and not self.map_overview:
            fx, fy = self._focus_logical()
            key = (id(board), True, False, False, round(fx, 2), round(fy, 2))
        else:
            fx = fy = 0.0
            key = (id(board), self.compact, self.edit, self.map_overview, 0.0, 0.0)
        cached = self._board_geom_cache
        if cached and cached[0] == key:
            self._board_min_px = cached[3]
            self._board_grid_transform = cached[4]
            return cached[1], cached[2]
        min_x = min(n['x'] for n in nodes)
        max_x = max(n['x'] for n in nodes)
        min_y = min(n['y'] for n in nodes)
        max_y = max(n['y'] for n in nodes)
        span_x = max(1.0, max_x - min_x)
        span_y = max(1.0, max_y - min_y)
        if self.compact and not self.edit:
            if self.map_overview:
                x0, y0, x1, y1 = self._board_rect()
                usable_w = (x1 - x0) - 96
                usable_h = (y1 - y0) - 100
                sx = sy = min(usable_w / span_x, usable_h / span_y)  # 6x6 윷판 정사각형 비율 유지
                cx = (x0 + x1) / 2
                cy = (y0 + y1) / 2 + 6
                ox = cx - span_x * sx / 2
                oy = cy + span_y * sy / 2
                centers = {n['id']: (round(ox + (n['x'] - min_x) * sx), round(oy - (n['y'] - min_y) * sy)) for n in nodes}
                transform = (ox, oy, min_x, min_y, sx, sy)
            else:
                zoom = 118.0
                centers = {n['id']: (round(792 + (n['x'] - fx) * zoom), round(540 - (n['y'] - fy) * zoom)) for n in nodes}
                transform = (792.0 - fx * zoom, 540.0 + fy * zoom, 0.0, 0.0, zoom, zoom)
        else:
            scale = min(460.0 / span_x, 440.0 / span_y)
            centers = {n['id']: (round(300 + (n['x'] - min_x) * scale), round(795 - (n['y'] - min_y) * scale)) for n in nodes}
            transform = (300.0, 795.0, min_x, min_y, scale, scale)
        pts = [centers[n['id']] for n in nodes if n['id'] != 'J']
        min_px = 999.0
        for i in range(len(pts)):
            ax, ay = pts[i]
            for j in range(i + 1, len(pts)):
                d = math.hypot(ax - pts[j][0], ay - pts[j][1])
                if 1.0 < d < min_px:
                    min_px = d
        tile_scale = max(0.85, min(1.38, min_px / 48.0))
        self._board_min_px = min_px
        self._board_grid_transform = transform
        self._board_geom_cache = (key, centers, tile_scale, min_px, transform)
        return centers, tile_scale

    def _grid_xy(self, col, row):
        self._board_geom()
        ox, oy, min_x, min_y, sx, sy = self._board_grid_transform
        return round(ox + (col - min_x) * sx), round(oy - (row - min_y) * sy)

    def xy(self, pos):
        pid = self.game.physical(pos or '0')
        centers, _ = self._board_geom()
        return centers[pid]

    def _board_tile_scale(self, nodes):
        _, tile_scale = self._board_geom()
        return tile_scale

    def piece_xy(self, unit):
        if getattr(self, '_v2_frame_active', False) and unit['pos'] is None:
            active = self.game.active()
            if active and active['id'] == unit['id']:
                return self.xy('0')
            reserves = [g for g in self.game.living() if g['pos'] is None and
                        (not active or g['id'] != active['id'])]
            slot = next((i for i, g in enumerate(reserves) if g['id'] == unit['id']), 0)
            return 52, 280 + slot * 64
        if unit['pos'] is None:
            if self.compact and not self.edit:
                x0, y0 = self.xy('0')
                active = self.game.active()
                if active and active['id'] == unit['id']:
                    return x0, y0
                # Stage inactive waiting pieces beside END so they never overlap 0, G, or END
                reserves = [g for g in self.game.living() if g['pos'] is None and (not active or g['id'] != active['id'])]
                slot = next((idx for idx, g in enumerate(reserves) if g['id'] == unit['id']), 0)
                ex, ey = self.xy('END')
                rect = self._board_rect()
                max_x = (rect[2] - 28) if rect else (ex + 80)
                max_y = (rect[3] - 28) if rect else (ey + 180)
                return min(max_x, round(ex + 56)), min(max_y, round(ey + slot * 48))
            return 300 + unit['ids'][0] * 70, 310
        return self.xy(unit['pos'])

    def reset_score_feedback(self):
        self.key_route = None
        self.preview_revision = None
        self.route_previews = {}
        self.roll_start = 0
        self.v3_fx.clear()
        self._v2_score_motion = None
        self._v2_score_value = (0, 1.0)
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

    def toss(self, mode='all'):
        if self.action or self.throw_until:
            return
        g = self.game
        bet = (g.state.get('v6') or {}).get('bet')
        if bet and bet['active']:
            mode = bet['mode']
        if not g.toss(self.forced_hand(), mode=mode):
            if not g.state['selected']:
                self.announce('던질 윷을 1개 이상 슬롯에 넣으세요.')
            return
        if self.compact:
            self.pane()
        self.key_route = None
        self.throw_started = time.monotonic()
        flight = .10 if self.reduced else self.motion_config['tossMs'] / 1000
        self.throw_until = self.throw_started + flight + .24
        self.roll_start = self.throw_started
        self.route_defer = False
        self.schedule_reel_stops(flight, one_by_one=g.state.get('throw_mode') == 'one')

    def toss_one_by_one(self):
        """[하나씩 던지기]: 4칸을 한 번에 채웠을 때 릴이 하나씩 멈추고 코인 10%·2번째부터 꽝 12%."""
        g, s = self.game, self.game.state
        if (not self.lever_ready() or not (s['phase'] == 'SELECT' or g.in_combat_stage('select'))
                or s.get('rolled') or len(s['selected']) != g.rules['sticksPerToss']):
            return
        self.card_menu = None
        self.lever_pulled = time.monotonic()
        self.sfx('lever-pull')
        self.toss('one')

    def schedule_reel_stops(self, flight, one_by_one=False):
        """릴마다 멈추는 시각. 하나씩 던지기는 한 칸씩 간격을 두고 멈춰 기대감을 만든다."""
        s = self.game.state
        batch = (s.get('roll_batch') or {}).get('items', [])
        indices = [i for i, uid in enumerate(s.get('rolled', [])) if uid in batch]
        gap = 0 if self.reduced else (.42 if one_by_one else 0)
        start = self.throw_started + flight
        self.reel_stops = [dict(index=i, at=start + k * gap, done=False) for k, i in enumerate(indices)]
        if gap:
            self.throw_until = start + gap * max(0, len(indices) - 1) + .3

    def reel_spinning(self, index):
        stop = next((r for r in self.reel_stops if r['index'] == index), None)
        return stop is not None and not stop['done']

    def tick_reels(self, now):
        s = self.game.state
        faces = s.get('roll_faces', [])
        for stop in self.reel_stops:
            if stop['done'] or now < stop['at']:
                continue
            stop['done'] = True
            face = faces[stop['index']] if stop['index'] < len(faces) else 'back'
            self.sfx('coin-reel-stop' if face == 'coin' else 'coin-danger' if face == 'bust'
                     else 'reel-stop-o' if face == 'flat' else 'reel-stop-x')
            if face == 'coin':
                self.spawn_coins('reel', 4, index=stop['index'])
        if self.reel_stops and all(r['done'] for r in self.reel_stops):
            self.reel_stops = []
            self.announce_coins()

    def announce_coins(self):
        """코인 수에 따라 멈출지 더 노릴지 고르게 알려 준다(하이리스크 하이리턴)."""
        g, s = self.game, self.game.state
        if not (s['phase'] == 'RETHROW' or g.in_combat_stage('rethrow')):
            return
        info = g.coin_info(s.get('roll_faces', []))
        coins, left = info['coins'], s.get('rethrows_left', 0)
        can_more = left > 0 and g.rethrow_pool() >= g.rethrow_cost()
        if 'bust' in s.get('roll_faces', []):
            # 꽝(하회탈, 2026-12-07): 게임마스터가 웃는다. 꽝 윷을 풀어 다시 던질 수 있다.
            self.sound.voice('gm-laugh')
            self.announce('꽝! 게임마스터의 하회탈' + (' · 꽝을 풀어 다시 던지기' if can_more else ''))
        elif coins == 4:
            self.sfx('jackpot')
            self.add_v3_fx('jackpot')
            self.spawn_coins('bonus', 40, big=True)
            self.announce('잭팟! 코인 4개')
        elif coins and can_more:
            # 초반 훅: 게임마스터가 하나만 더 던져 보라고 부추긴다(다시 던지면 꽝 위험).
            self.sound.voice('gm-laugh')
            self.announce('게임마스터: 코인 %d개, B +%d… 하나만 더 던져 보겠소?' % (coins, g.coin_add_b(info)))
        elif coins:
            self.announce('코인 %d개 · B +%d' % (coins, g.coin_add_b(info)))

    def toggle_lock(self, index):
        if self.action or self.throw_until:
            return
        g, s = self.game, self.game.state
        if g.toggle_lock(index):
            self.sfx('card-lock' if s['locked'][index] else 'card-unlock')
            if not s['locked'][index] and g.rethrow_pool() < g.rethrow_cost():
                self.announce(f"점수 부족 · 다시 던지기는 {g.rethrow_cost()}점이 필요합니다")

    def rethrow(self):
        if self.action or self.throw_until:
            return
        g, s = self.game, self.game.state
        if not g.rethrow():
            if (s['phase'] == 'RETHROW' or g.in_combat_stage('rethrow')) and s.get('rethrows_left', 0) > 0 and g.rethrow_pool() < g.rethrow_cost():
                self.announce(f"점수 부족 · 다시 던지기는 {g.rethrow_cost()}점이 필요합니다")
            return
        cost = g.rethrow_cost()
        if cost > 0:
            if s['phase'] == 'COMBAT':
                self.combat_popup('player', f'점수 -{cost}', GOLD, size=20)
            self.announce(f"다시 던지기 -{cost}점 · 남은 {s['rethrows_left']}회")
        self.throw_started = time.monotonic()
        flight = .10 if self.reduced else self.motion_config['tossMs'] / 1000
        self.throw_until = self.throw_started + flight + .24
        self.roll_start = self.throw_started
        self.route_defer = False
        self.schedule_reel_stops(flight)

    def add_v3_fx(self, kind, pos=None, *, tier=None, delay=0.0):
        if self.reduced:
            return
        frames = 8 if kind == 'jackpot' else 6
        self.v3_fx = [fx for fx in self.v3_fx if fx['kind'] != kind]
        self.v3_fx.append(dict(kind=kind, start=time.monotonic() + delay, duration=frames / 12,
                               frames=frames, pos=pos, tier=tier))

    COMBAT_OUTRO = 1.6  # 적·내 HP 0 장면을 보여 주는 시간(초)
    ENEMY_TURN = 1.2    # 적 차례 연출 동안 내 조작을 막는 시간(초)

    def enemy_turn_active(self):
        return bool(self.enemy_turn) and time.monotonic() < self.enemy_turn['until']

    def combat_action(self, kind):
        g, s = self.game, self.game.state
        if self.action or s['phase'] != 'COMBAT' or self.combat_outro or self.enemy_turn_active():
            return
        combat = s['combat']
        detail = s.get('roll_detail') or {}
        before = detail.get('value')
        hp_before = self.combat_hp()
        result = g.combat_action(kind)
        if not result:
            return
        action = result if result.get('type') != 'combat' else result['last_action']
        if action:
            self.combat_feedback(action, combat['pos'], hp_before, result)
        if result.get('ending'):
            # HP 0이 된 장면을 그대로 보여 주고, 잠시 뒤 tick_motion이 전투를 닫는다.
            self.combat_outro = dict(until=time.monotonic() + (0 if self.reduced else self.COMBAT_OUTRO),
                                     before=before, pos=combat['pos'])
            self.announce('적을 쓰러뜨렸다!' if result['ending'] == 'win' else '말이 쓰러졌다…')
            return
        self.after_combat(result, before, combat['pos'])

    def combat_draw(self):
        """전투 중 덱 클릭: 손패를 채우고 평소처럼 덱에서 카드가 날아온다(2026-12-07)."""
        g, s = self.game, self.game.state
        if (self.action or self.combat_outro or self.enemy_turn_active() or not g.in_combat_stage('draw')
                or time.monotonic() < self.drawing_until):
            return
        if not g.combat_draw():
            self.sfx('battle-defeat')
            self.announce('패가 떨어져 잡힘! 출발로')
            return
        self.sfx('deck-draw')
        draw_ms, stagger_ms, _, _ = self.draw_motion()
        flight, stagger = draw_ms / 1000, stagger_ms / 1000
        duration = flight + stagger * max(0, len(s['last_draw']) - 1)
        self.drawing_until = time.monotonic() + (0 if self.reduced else duration)
        self.combat_dealing = True

    def combat_dealing_now(self):
        return bool(getattr(self, 'combat_dealing', False)) and time.monotonic() < self.drawing_until

    def finish_combat_outro(self):
        outro, self.combat_outro = self.combat_outro, None
        result = self.game.finish_combat()
        if result:
            self.after_combat(result, outro['before'], outro['pos'])

    def after_combat(self, result, before, pos):
        g, s = self.game, self.game.state
        detail = s.get('roll_detail') or {}
        if result.get('type') == 'combat':
            self.sfx('battle-victory' if result['win'] else 'battle-defeat')
        if result.get('type') != 'combat':
            return
        if result['win']:
            mult_gain = result['mult_gain']
            if mult_gain > 0:
                self.add_v3_fx('mult-up')
            message = f"전투 승리 · A ×{mult_gain:g}"
        else:
            message = '잡힘! 출발로'
        self.announce(message)
        if s['phase'] == 'COMBAT':
            self.combat_ready()
        else:
            settled = detail.get('value')
            if settled is not None and settled is not before:
                # 엔진이 이미 끝낸 정산을 표시하는 이벤트만 재생한다.
                event = dict(type='score', title=message, value=settled, pos=pos,
                             combat_result=True)
                self.action = (frame for frame in (event,))
                self.advance_animation()

    # 한 합의 연출 순서(초, 2026-12-07): 내 돌진·타격 → 적 윷 4개 공개 → 적 돌진·타격.
    MY_HIT_AT = .18
    ENEMY_SHOW_AT = .8      # 내 행동 뒤 적 차례 시작(적 윷 공개)
    ENEMY_HIT_AFTER = .55   # 적 윷 공개 뒤 적 타격까지
    ENEMY_TURN_TAIL = 1.0   # 적 타격 뒤 결과를 보여 주는 시간

    def combat_popup(self, side, text, color, delay=0.0, size=40, duration=1.3):
        """전투 장면 위에 크게 떠오르는 글자(피해 수치·방어·꽝 등). side: 'player' 또는 'enemy'."""
        if not hasattr(self, 'combat_popups'):
            self.combat_popups = []
        start = time.monotonic() + (0 if self.reduced else delay)
        self.combat_popups.append(dict(side=side, text=text, color=color, start=start,
                                       duration=duration, size=size))

    def combat_lunge(self, side, delay=0.0, duration=.36):
        """공격하는 쪽 그림이 상대 쪽으로 돌진했다 돌아오고, 맞는 쪽은 흔들린다."""
        if not hasattr(self, 'combat_moves'):
            self.combat_moves = []
        start = time.monotonic() + (0 if self.reduced else delay)
        self.combat_moves.append(dict(side=side, kind='lunge', start=start, duration=duration))
        other = 'enemy' if side == 'player' else 'player'
        self.combat_moves.append(dict(side=other, kind='shake', start=start + duration * .5, duration=.3))

    def combat_key(self, combat=None):
        """전투 한 판의 식별자. 바뀌면 HP 잔상을 처음부터 센다."""
        combat = combat if combat is not None else self.game.state.get('combat')
        if not combat:
            return None
        return (combat.get('group_id'), combat.get('boss_id'), combat.get('pos'))

    def combat_hp(self):
        """지금 전투의 양쪽 HP(아군 묶음 합·적). 전투가 아니면 None."""
        g, s = self.game, self.game.state
        combat = s.get('combat')
        if not combat:
            return None
        group = next((gr for gr in s.get('groups', ()) if gr['id'] == combat.get('group_id')), None)
        boss = next((b for b in s.get('guards', ()) if b['id'] == combat.get('boss_id')), None)
        if group is None or boss is None:
            return None
        pieces = [s['pieces'][i] for i in group['ids']]
        return dict(key=self.combat_key(combat), player=sum(p['hp'] for p in pieces),
                    player_max=sum(g.stats(p)['maxHp'] for p in pieces), enemy=boss['hp'])

    def fresh_skill_events(self, action, result=None):
        """스레드 1 엔진의 skill_events(없으면 빈 목록). 상태에 남은 같은 목록은 다시 재생하지 않는다."""
        s = self.game.state
        for source in (action, result, s.get('combat'), s):
            events = (source or {}).get('skill_events') if isinstance(source, dict) else None
            if events:
                if events is self._seen_skill_events:
                    return []
                self._seen_skill_events = events
                return [e for e in events if isinstance(e, dict)]
        return []

    def combat_feedback(self, action, pos, hp_before=None, result=None):
        """한 합의 결과를 돌진·큰 타격 효과·떠오르는 수치·소리로 보여 준다(2026-12-07 사용자 요청:
        공격했는지 받았는지 화면에서 분명해야 한다)."""
        self.combat_moves = []
        now = time.monotonic()
        hit_at = now + (0 if self.reduced else self.MY_HIT_AT)
        hp_after = self.combat_hp()
        same = bool(hp_before and hp_after and hp_before['key'] == hp_after['key'])
        events = self.fresh_skill_events(action, result)
        if same:
            # 충돌 프레임(MY_HIT_AT)에 적 HP를 자르고 잔상을 남긴다. 조합 스킬·×2는 강공 정지(65ms).
            key = hp_after['key']
            if action.get('kind') == 'attack' and not action.get('bust'):
                full_block = action.get('player_damage', 0) <= 0 and bool(action.get('blocked'))
                self.juice.strike(key, 'enemy', hp_before['enemy'], hp_after['enemy'], hit_at,
                                  heavy=bool(action.get('big') or events), blocked=full_block,
                                  stop_ms=0 if self.reduced else None)
            mine = [e for e in events if e.get('target') in ('player', 'self', 'ally')]
            self.juice.skill_events([e for e in events if e not in mine], 'enemy', hit_at)
            self.juice.skill_events(mine, 'player', hit_at)
            for e in events:
                if e.get('label'):
                    self.combat_popup('enemy' if e not in mine else 'player', str(e['label']), GOLD,
                                      delay=self.MY_HIT_AT + .3, size=20)
        if action.get('bust'):
            self.sfx('gm-bust')
            self.sound.voice('gm-laugh')
            self.combat_popup('player', '꽝! 행동 무효', RED, size=32)
        elif action['kind'] == 'attack':
            self.combat_lunge('player')
            self.add_v3_fx('slash', pos, delay=self.MY_HIT_AT)
            self.sfx('battle-hit')
            text = f"-{action['player_damage']}" + (' ×2!' if action.get('big') else '')
            self.combat_popup('enemy', text, GOLD, delay=self.MY_HIT_AT)
            if action.get('blocked'):
                self.combat_popup('enemy', f"방어막 -{action['blocked']}", INK, delay=self.MY_HIT_AT + .2, size=20)
        else:
            self.add_v3_fx('guard', pos)
            self.sfx('battle-guard')
            block = action['preview']['defend_block']
            self.combat_popup('player', f"방어 +{block}" + (' ×2!' if action.get('big') else ''), GREEN)
        if action.get('fixed_damage'):
            self.combat_popup('enemy', f"고정 -{action['fixed_damage']}", GOLD, delay=self.MY_HIT_AT + .45, size=20)
        if action.get('extra_turn'):
            self.combat_popup('player', '한 번 더!', GOLD, delay=.5, size=32)
        enemy = action.get('enemy_action')
        if enemy and enemy.get('kind') in ('attack', 'heavy', 'aoe'):
            self.start_enemy_turn(enemy, pos, self.ENEMY_SHOW_AT, hp_before if same else None)
        self.announce(self.combat_line(action))

    def start_enemy_turn(self, enemy, pos=None, delay=0.0, hp_before=None):
        """적 차례: 적이 자기 윷 4개를 던져 보이고, 돌진해 내 말을 친다. 끝날 때까지 내 조작을 막는다."""
        now = time.monotonic()
        if self.reduced:
            delay = 0.0
        hit = delay + (0 if self.reduced else self.ENEMY_HIT_AFTER)
        hp = self.combat_hp()
        if hp:
            # 적 타격 프레임에 내 HP를 자른다. 적 선공(전투 시작 전 계산)은 받은 피해로 이전 HP를 되짚는다.
            taken = enemy.get('damage', enemy.get('taken', 0)) or 0
            before = hp_before['player'] if hp_before else min(hp['player_max'], hp['player'] + taken)
            full_block = taken <= 0 and enemy.get('blocked', 0) > 0
            self.juice.strike(hp['key'], 'player', before, hp['player'], now + hit,
                              heavy=enemy.get('kind') == 'heavy' or bool(enemy.get('big')), blocked=full_block,
                              stop_ms=0 if self.reduced else None)
        self.enemy_turn = dict(show=now + delay, hit=now + hit,
                               until=now + hit + (0 if self.reduced else self.ENEMY_TURN_TAIL),
                               line=self.enemy_line(enemy), faces=list(enemy.get('faces', [])),
                               hand=enemy.get('hand', ''), big=enemy.get('big', False))
        self.combat_lunge('enemy', delay=hit - .18)
        if pos is not None:
            self.add_v3_fx('hit', pos, delay=hit)
        self.sfx('battle-hit')
        text = f"-{enemy.get('damage', enemy['taken'])}" + (' ×2!' if enemy.get('big') or enemy.get('mult', 1) > 1 else '')
        self.combat_popup('player', text, RED, delay=hit)
        blocked = enemy.get('blocked', 0)
        if blocked:
            self.combat_popup('player', f"막음 {blocked}", GREEN, delay=hit + .2, size=20)

    def combat_line(self, action):
        mine = ('꽝! 내 행동 무효' if action.get('bust') else
                f"내 공격 {action['player_damage']}" if action['kind'] == 'attack' else '내 방어')
        if action.get('big'):
            mine += ' (×2)'
        enemy = action.get('enemy_action')
        if action.get('extra_turn'):
            return mine + ' · 윷·모! 한 번 더'
        if not enemy:
            return mine
        return mine + ' · ' + self.enemy_line(enemy)

    @staticmethod
    def enemy_line(enemy):
        marks = ''.join('O' if f == 'flat' else 'X' for f in enemy.get('faces', []))
        tags = (' ×2' if enemy.get('big') else '') + (' 꽝 ×2' if enemy.get('mult', 1) > 1 else '')
        return f"적 윷 {marks} {enemy.get('hand', '')}{tags} → 피해 {enemy.get('damage', enemy['taken'])}"

    def combat_ready(self):
        self._v2_hand_page = 0
        self.key_focus = None
        combat = self.game.state['combat']
        if combat['buff']:
            self.add_v3_fx('buff', combat['pos'])
        g, s = self.game, self.game.state
        if g.in_combat_stage('select') and len(s.get('rolled', ())) + sum(1 for uid in s['hand'] if not g.is_sealed(uid)) < g.rules['sticksPerToss']:
            # 덱과 버린 패로도 4장을 채우지 못하면 패 소진 패배다.
            g._end_combat(False, 'cards_exhausted')
            self.sfx('battle-defeat')
            self.announce('패가 떨어져 잡힘! 출발로')

    def confirm_toss(self):
        if self.action or self.throw_until:
            return
        g = self.game
        if not g.confirm_toss():
            return
        self.sfx('arrival-confirm')
        if g.state['phase'] == 'COMBAT':
            # 전투 한 합의 확정: 공격·방어 선택 단계로 간다. 꽝이면 고를 것 없이 바로 적 차례다.
            self.card_menu = None
            if g.combat_preview()['bust']:
                self.combat_action('attack')
            return
        pending = g.state.get('pending') or {}
        if pending.get('bust'):
            # 꽝으로 확정: 게임마스터가 보너스를 빼앗고 도로 처리한다.
            self.sfx('gm-bust')
            self.sound.voice('gm-laugh')
            self.announce('게임마스터: 꽝이오! (보너스 없이 도)')
        elif pending.get('coin_guarded'):
            self.sfx('coin-gain-m')
            self.announce('복주머니가 꽝을 막았다')
        elif (pending.get('hand') or {}).get('id') in g.rules['extraTossOn']:
            # 초반 훅: 윷·모는 던지기 +1을 배너로 크게 알린다.
            self.sfx('multiplier-up')
            self.add_v3_fx('mult-up', tier=2)
            self.announce('한 번 더! %s · 던지기 +1' % pending['hand']['name'])
        if self.compact:
            self.pane()
        self.key_route = None
        options = g.route_options()
        if len(options) < 2 or g.state['roll_detail'].get('skipped'):
            self.move(options[0] if options else None)

    def primary(self):
        if self.splash or self.action or self.throw_until:
            return
        s = self.game.state
        if self.edit or self.action is not None: return
        if s['phase'] == 'DRAW':
            self.game.draw_hand()
            self.sfx('deck-draw')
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
        elif s['phase'] == 'RETHROW': self.confirm_toss()
        elif s['phase'] == 'REWARD': self.game.claim_reward('shop' if s['select_rounds'] else None)
        elif s['phase'] == 'DEMO_END':
            (self.continue_infinite if self.show_infinite_option else self.back_to_title)()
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
            self.v3_fx.clear()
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
                bv['log'].append(('win', f"{bv['enemy_name']} 격파 · 칸 결과 +{fx['delta']}"))
            else:
                bv['log'].append(('lose', '잡힘! 출발로'))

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
        if fx['type'] == 'combatStart':
            self.action = self.action_fx = self.battle_view = None
            combat = self.game.state.get('combat') or {}
            opening = combat.get('opening')
            if opening:
                # 적이 다가온 전투: 적 선턴 공격을 먼저 보여 주고, 그동안 내 조작을 막는다.
                self.combat_moves = []
                self.start_enemy_turn(opening, combat['pos'], .3)
                self.announce('적 선공! ' + self.enemy_line(opening))
            else:
                self.announce('내 선공! 패 4장을 골라 던지시오')
            self.combat_ready()
            return
        if fx['type'] == 'heal':
            if fx['amount'] > 0:
                self.add_v3_fx('heal', fx['pos'])
            fx['title'] = f"숫자 족보 회복 · HP +{fx['amount']}"
        if fx['type'] in ('loot', 'wave_warning', 'wave_spawn'):
            self.v6_move_event(fx)
        self.sync_battle_view(fx)
        if fx['type'] == 'wager':
            self.wager_index = 0
        durations = {'step': 'stepMs', 'score': 'scoreMs', 'tile': 'scoreMs',
                     'strike': 'strikeMs', 'battleEnd': 'resultMs', 'wagerResult': 'tossMs'}
        fx['start'] = time.monotonic()
        alerts = self.game.data['presentation'].get('alerts', {})
        if fx['type'] == 'master':
            milliseconds = alerts.get('masterMs', 2200)
            line = fx.get('line') or fx.get('detail') or ''
            # 대사가 다 나온 뒤 잠깐 머무를 시간을 더한다.
            milliseconds = max(milliseconds, 900 + len(line) * 1000 * self.sound.interval)
            self.gm_voice = dict(line=line, start=time.monotonic() + .25, spoken=0, kind=fx.get('kind'),
                                 event=fx.get('event'), pos=fx.get('pos'),
                                 polarity=fx.get('polarity', 'demerit' if fx.get('event') == 'place' else 'merit'),
                                 title=fx.get('name') or fx.get('title') or '',
                                 detail=fx.get('effect_text') or fx.get('detail') or line)
            if fx.get('pos'):
                self.gm_focus = dict(pos=fx['pos'], polarity=self.gm_voice['polarity'],
                                     title=self.gm_voice['title'], detail=self.gm_voice['detail'],
                                     until=time.monotonic() + 5.5)
            self.sfx('gm-event-open')
            if fx.get('event') in ('ban', 'seal', 'luck', 'push'):
                self.sound.voice('gm-warning')
            elif fx.get('event') in ('tile', 'place'):
                self.sound.voice('gm-laugh')
        elif fx['type'] in ('telegraph', 'alert', 'loot', 'wave_warning', 'wave_spawn'):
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
        if fx.get('value') and self.compact and not self.reduced:
            fx['duration'] = .75 + max(1, math.ceil((fx['duration'] - .75) / .8 - 1e-9)) * .8
        if fx['type'] == 'step' and not fx.get('enemy'):
            self.sfx('piece-step')
        ops = (fx.get('value') or {}).get('ops') if fx['type'] in ('score', 'tile') else None
        if ops and not fx.get('combat_result'):
            # 연산 하나마다 0.45초: 상자가 튀어 오르고 코인이 분출된다.
            fx['duration'] = max(fx['duration'], .5 + .45 * len(ops) + .3)
            self.start_score_ops(ops, fx['start'])
        if fx['type'] == 'battleEnd' and not fx.get('win'):
            self.announce('잡힘! 출발로')
        if fx['type'] in ('score', 'tile', 'battleEnd', 'strike'):
            g, s = self.game, self.game.state
            self.metric_before, self.metric_after = self.metric_after, sum(g.weight(group) for group in g.living())
            self.settled_before, self.settled_after = self.settled_after, s['score']
            self.metric_start = fx['start']
            if 'delta' in fx and fx['delta'] and fx['type'] == 'score':
                self.fx_rows = [dict(source=fx.get('title', '점수'), delta=fx['delta'], start=fx['start'], metric='settled')]

    def start_score_ops(self, ops, start):
        self.score_ops = [dict(op, at=start + .4 + i * .45, done=False) for i, op in enumerate(ops)]

    def tick_score_ops(self, now):
        for op in self.score_ops:
            if op['done'] or now < op['at']:
                continue
            op['done'] = True
            box = {'a': 'cell', 'b': 'yut'}.get(op['box'], 'bonus')
            self.box_bump[box] = now
            self.sfx('box-bump')
            if op['op'] == 'bust':
                self.sfx('gm-bust')
                continue
            before, after = max(1, op['before']), max(0, op['after'])
            ratio = after / before
            # 많이 얻을수록 코인이 많이 분출된다(3~40개, 소리 3단계).
            count = max(3, min(40, round(4 + 10 * math.log2(max(1.0, ratio)) + (after - before) / 60)))
            self.spawn_coins(box, count, big=count >= 30)
            self.sfx('coin-gain-l' if count >= 24 else 'coin-gain-m' if count >= 10 else 'coin-gain-s')
        if self.score_ops and all(op['done'] for op in self.score_ops):
            self.score_ops = []

    def spawn_coins(self, box, count, big=False, index=0):
        if self.reduced:
            return
        import random
        origin = {'cell': (864, 700), 'yut': (1056, 700), 'bonus': (1212, 690),
                  'reel': (834 + index * 94, 470)}[box]
        now = time.monotonic()
        for _ in range(count):
            angle = random.uniform(math.radians(55), math.radians(125))
            speed = random.uniform(260, 520) * (1.25 if big else 1)
            self.coin_particles.append(dict(x=origin[0] + random.uniform(-30, 30), y=origin[1],
                                            vx=math.cos(angle) * speed, vy=math.sin(angle) * speed,
                                            start=now, life=random.uniform(.7, 1.1), big=big,
                                            spin=random.uniform(10, 18)))
        del self.coin_particles[:-160]

    def bump_offset(self, box):
        """연산이 일어난 상자는 0.35초 동안 살짝 올라갔다 내려온다."""
        start = self.box_bump.get(box)
        if start is None or self.reduced:
            return 0
        t = (time.monotonic() - start) / .35
        return round(math.sin(math.pi * t) * 12) if 0 <= t < 1 else 0

    def tick_motion(self, now):
        self.consume_v6_events()
        self.v3_fx[:] = [fx for fx in self.v3_fx if now < fx['start'] + fx['duration']]
        self.tick_reels(now)
        self.tick_score_ops(now)
        self.coin_particles[:] = [c for c in self.coin_particles if now < c['start'] + c['life']]
        if self.combat_outro and now >= self.combat_outro['until']:
            self.finish_combat_outro()
        if getattr(self, 'combat_dealing', False) and now >= self.drawing_until:
            self.combat_dealing = False
            self.fresh_reveal = (set(self.game.state.get('last_draw', [])), now)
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

    def draw_compact_effect(self, fx, progress):
        kind = fx['type']
        if kind in ('telegraph', 'strike', 'battleEnd') and self.battle_view:
            self.draw_battle_arena(fx, progress)
            return
        if kind == 'step':
            return
        if kind == 'score':
            val = fx.get('value')
            delta = fx.get('delta', 0)
            self.panel_box(480, 728, 520, 88, (22, 34, 46), GOLD if delta >= 0 else RED, EDGE)
            if val:
                expr = f"×{val['yut_mult']:g}  ×  {val['cell_value']:+d}" if val['cell_value'] < 0 else f"×{val['yut_mult']:g}  ×  {val['cell_value']:,}"
                self.text_center(740, 788, f"{val['cell_label']} · {expr}", INK, bold=True, max_w=492)
            else:
                self.text_center(740, 788, fx.get('title', '점수'), INK, bold=True, max_w=492)
            self.text_center(740, 754, f"{delta:+,}점", GOLD if delta > 0 else RED if delta < 0 else MUTED, big=True, max_w=492)
            return
        title = fx.get('title', '')
        detail = fx.get('detail', '')
        border = RED if kind == 'alert' else GOLD if kind == 'master' else GREEN if fx.get('positive') else CORAL
        self.panel_box(480, 738, 520, 74, (22, 32, 44), border, EDGE)
        self.text_center(740, 786, title, border, bold=True, max_w=492)
        if detail:
            self.text_center(740, 758, detail, INK, small=True, max_w=492)

    def draw_action(self):
        fx = self.action_fx
        g = self.game
        if not fx:
            s = g.state
            rolled = s.get('rolled', [])
            if not rolled or self.edit:
                return
            if self.compact and not self.throw_until:
                return
            left, bottom = (514, 728) if self.compact and self.throw_until else (454, 520) if self.throw_until else (890, 279)
            w_box = 556 if self.compact and self.throw_until else 352
            h_box = 84 if self.compact and self.throw_until else 115
            self.box(left, bottom, w_box, h_box, (22, 30, 44))
            self.box(left, bottom, w_box, h_box, GOLD, False)
            age = time.monotonic() - self.throw_started
            flip = self.throw_until and age < self.motion_config['tossMs'] / 1000 and not self.reduced
            for i, (uid, face) in enumerate(zip(rolled, s['roll_faces'])):
                coin = g.sticks[g.item(uid)['type']]
                x = left + (84 if self.compact and self.throw_until else 36) + i * 86
                cy_c = bottom + (44 if self.compact and self.throw_until else 54)
                animation = flip and uid in (s.get('roll_batch') or {}).get('items', ())
                self.sprite_frame(self.coin_art(coin),
                                  'toss' if animation else 'front' if face == 'flat' else 'back',
                                  x, cy_c, 42 if self.compact and self.throw_until else 48,
                                  progress=age / max(.01, self.motion_config['tossMs'] / 1000))
                self.text_center(x, bottom + 14, ('★' if coin.get('marked') else '') + str(coin['rank'] or 'J') + (' 앞' if face == 'flat' else ' 뒤'), INK, small=True)
            if not flip and len(rolled) == g.rules['sticksPerToss']:
                hand = s['pending']['hand'] if s.get('pending') else g.hand_for(rolled, s['roll_faces'])
                distance = '뒤로 1칸' if hand['move'] < 0 else f"{hand['move']}칸"
                tx_h = left + (446 if self.compact and self.throw_until else 176)
                ty_h = bottom + (42 if self.compact and self.throw_until else 96)
                self.text_center(tx_h, ty_h, f"{hand['name']} · {distance}", GOLD, bold=True)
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
        if kind == 'strike':
            value = round(fx['before'] + (fx['after'] - fx['before']) * progress)
            self.text(890, 674, f"피해 {fx['damage']}  ·  남은 HP {value}", RED, True)
            self.box(890, 650, 320, 8, (78, 53, 56))
            if value:
                self.box(890, 650, round(320 * value / max(1, fx['before'])), 8, RED)
            self.sprite_frame('impact', 'burst', 1052, 571, 96, progress)
        elif kind == 'battleEnd':
            self.text(890, 676, '격파' if fx['win'] else '잡힘! 출발로', GOLD if fx['win'] else RED, True)
            if fx['win']:
                self.text(890, 624, f"칸 결과 +{fx['delta']}", GREEN)
        else:
            delta = fx.get('delta', 0)
            self.sprite_frame('tile' if kind == 'tile' else 'score', 'burst', 1080, 580, 96, progress)
            self.text(890, 680, f"{delta:+,}점", GREEN if delta >= 0 else RED, True)
            if fx.get('detail'):
                self.lines(890, 640, fx['detail'], 32, GOLD)
            value = fx.get('value')
            if value:
                self.text(890, 640, value['cell_label'])
                self.text(890, 612, f"×{value['yut_mult']:g} × {value['cell_value']} = {value['gain']:+,}", GOLD)

    def sidebar(self):
        self.text(20, 790, '윷토체스', GOLD, True)
        self.button(20, 739, 204, 32, '족보 보기', lambda: setattr(self, 'details', not self.details))
        if self.details:
            for i, hand in enumerate(self.game.data['hands']):
                self.text(21, 718 - 21 * (i + 1), f"{hand['name']} · ×{hand['mult']:g}")
            for i, poker in enumerate(self.game.combo_table()):
                self.text(21, 574 - 23 * i, f"{poker['name']} · 앞면 +{round(poker['probBonus'] * 100)}%p", GOLD)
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
            v = roll['value']
            self.text(21, 445, '직전 투척', GOLD)
            self.text(21, 420, f"×{v['yut_mult']:g} × {v['cell_value']} = {v['gain']:+,}", INK)
            for i, h in enumerate(v.get('hands', [])[:5]):
                self.text(21, 395 - 21 * i, f"{h['name']} ×{h['mult']:g}", MUTED)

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
            self.draw_frame9('ui-board-frame.png', x0, y0, x1 - x0, y1 - y0, corner=.16)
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
        hover_node = None
        ts = self._board_tile_scale(layers['board']['nodes']) if 'board' in layers else 1.0
        if 'board' in layers and self._in_board_rect(*self.mouse):
            points = [node for node in layers['board']['nodes'] if not node.get('aliasOf')]
            closest = min(points, key=lambda node: math.dist(self.xy(node['id']), self.mouse), default=None)
            if closest is not None and math.dist(self.xy(closest['id']), self.mouse) <= max(24, round(28 * ts)):
                hover_node = closest['id']
        detail = self.edit or self.diagnostics or not self.compact
        if 'board' in layers:
            if rect is not None:
                x0, y0, x1, y1 = rect
                if not self.load_ui_asset('ui-board-frame.png'):
                    for y in range(y0 + 24, y1 - 12, 48):
                        for x in range(x0 + 24, x1 - 12, 48):
                            self.sprite_frame('felt', 'idle', x, y)
            else:
                for y in range(325, 819, 48):
                    for x in range(290, 857, 48):
                        self.sprite_frame('felt', 'idle', x, y)
            obstacles = set(layers['board'].get('obstacles', []))
            grid_size = layers['board'].get('size', 6)
            path_coords = {tuple(n['gridPos']) for n in layers['board']['nodes'] if n.get('gridPos') is not None}
            wall_coords = {tuple(w) for w in layers['board'].get('walls', [])}
            self._board_geom()
            _, _, _, _, g_sx, g_sy = self._board_grid_transform
            # Draw subtle 6x6 grid board surface and cells so the 6x6 layout reads clearly at a glance
            tl_x, tl_y = self._grid_xy(0, 0)
            br_x, br_y = self._grid_xy(grid_size - 1, grid_size - 1)
            pad_g = round(min(g_sx, g_sy) * 0.44)
            gx0, gy0 = tl_x - pad_g, br_y - pad_g
            gx1, gy1 = br_x + pad_g, tl_y + pad_g
            if rect is not None:
                gx0 = max(rect[0] + 10, gx0)
                gy0 = max(rect[1] + 10, gy0)
                gx1 = min(rect[2] - 10, gx1)
                gy1 = min(rect[3] - 10, gy1)
            if gx1 > gx0 + 20 and gy1 > gy0 + 20:
                self.box(gx0, gy0, gx1 - gx0, gy1 - gy0, (15, 22, 31))
                self.box(gx0, gy0, gx1 - gx0, gy1 - gy0, (66, 86, 98), False)
            cell_px = max(24, round(min(g_sx, g_sy) * 0.78 / 2) * 2)
            for row in range(grid_size):
                for col in range(grid_size):
                    cx_g, cy_g = self._grid_xy(col, row)
                    if not self._in_board_rect(cx_g, cy_g, 16):
                        continue
                    on_path = (col, row) in path_coords
                    is_wall = (col, row) in wall_coords
                    bx_g, by_g = round(cx_g - cell_px / 2), round(cy_g - cell_px / 2)
                    if is_wall and not on_path:
                        self.box(bx_g, by_g, cell_px, cell_px, (42, 24, 28))
                        self.box(bx_g, by_g, cell_px, cell_px, (168, 76, 70), False)
                        self._draw_board_line(bx_g + 6, by_g + 6, bx_g + cell_px - 6, by_g + cell_px - 6, (168, 76, 70))
                        self._draw_board_line(bx_g + 6, by_g + cell_px - 6, bx_g + cell_px - 6, by_g + 6, (168, 76, 70))
                    elif on_path:
                        self.box(bx_g, by_g, cell_px, cell_px, (24, 34, 46))
                        self.box(bx_g, by_g, cell_px, cell_px, (54, 72, 92), False)
                    else:
                        self.box(bx_g, by_g, cell_px, cell_px, (18, 24, 34))
                        self.box(bx_g, by_g, cell_px, cell_px, (38, 49, 66), False)
            # Wider, high-contrast path lines; segments touching walls are visibly broken
            thickness = {'outer': 10, 'finish': 10}
            tones = {'outer': (188, 206, 186), 'finish': GOLD}
            routes = layers['board']['paths']
            for name in sorted(routes, key=lambda key: thickness.get(key, 7)):
                color = tones.get(name, (148, 168, 212))
                width = thickness.get(name, 7)
                for a, b in zip(routes[name], routes[name][1:]):
                    ax, ay = self.xy(a)
                    bx, by = self.xy(b)
                    if a in obstacles or b in obstacles:
                        for offset in (-1, 0, 1):
                            self._draw_board_line(ax + offset, ay, bx + offset, by, (86, 46, 52))
                            self._draw_board_line(ax, ay + offset, bx, by + offset, (86, 46, 52))
                        continue
                    for w, col in ((width + 4, DARK_INK), (width, color)):
                        for offset in range(-(w // 2), w - w // 2):
                            self._draw_board_line(ax + offset, ay, bx + offset, by, col)
                            self._draw_board_line(ax, ay + offset, bx, by + offset, col)
            landmarks = {'0': '출발', 'C': '중앙', 'G': '관문', 'END': '완주'}
            normal_tiles = self.game.data['normalTiles']
            loss_nodes = set(self.game.loss_nodes)
            special_nodes = {self.game.physical(t['pos']) for t in layers.get('specials', [])}
            for n in layers['board']['nodes']:
                pos = n['id']
                if pos == 'J':
                    continue
                x, y = self.xy(pos)
                if not self._in_board_rect(x, y, 18):
                    continue
                tile_file, ring_col, size_mul = self._board_tile_asset(n, obstacles, loss_nodes, special_nodes)
                tile_sz = 44 if n.get('tag') or pos in special_nodes or pos in obstacles else 36
                if pos in ('0', 'G', 'END', 'C'):
                    tile_sz = 48
                tile_sz = max(20, round(tile_sz * ts / 2) * 2)
                if pos in obstacles:
                    half = tile_sz // 2
                    if not self.draw_ui_img(tile_file, x - half, y - half, tile_sz, tile_sz):
                        self.box(x - half, y - half, tile_sz, tile_sz, (44, 24, 28))
                    # Bold blocked frame + X crossbars so walls read immediately as impassable
                    self.box(x - half, y - half, tile_sz, tile_sz, (196, 82, 74), False)
                    self.box(x - half + 1, y - half + 1, tile_sz - 2, tile_sz - 2, (196, 82, 74), False)
                    inset = max(6, half // 3)
                    for off in (-1, 0, 1):
                        self._draw_board_line(x - half + inset + off, y - half + inset, x + half - inset + off, y + half - inset, (224, 108, 98))
                        self._draw_board_line(x - half + inset + off, y + half - inset, x + half - inset + off, y - half + inset, (224, 108, 98))
                    board_labels.append((x, y, '벽', (255, 224, 218), (64, 22, 26), (196, 82, 74), 'center'))
                    continue
                if not self.draw_ui_img(tile_file, x - tile_sz / 2, y - tile_sz / 2, tile_sz, tile_sz):
                    self.sprite_frame('node', 'idle', x, y, round((42 if n.get('tag') else 34) * ts))
                if pos in ('0', 'C', 'G', 'END') or pos in loss_nodes or pos.startswith(('a', 'b')) or n.get('tag') == 'corner':
                    hr = round(tile_sz * 0.5)
                    self.box(x - hr, y - hr, hr * 2, hr * 2, ring_col, False)
                    if pos in ('0', 'G', 'END'):
                        self.box(x - hr - 1, y - hr - 1, hr * 2 + 2, hr * 2 + 2, ring_col, False)
                if pos == '0' and self.game.state['phase'] == 'DRAW' and self.game.state['turn'] == 0:
                    halo = tile_sz + 22
                    self.draw_ui_img('fx-dest-ring.png', x - halo / 2, y - halo / 2, halo, halo)
                if pos in loss_nodes and (detail or pos == hover_node or pos == 'e1'):
                    board_labels.append((x + round(18 * ts), y + round(15 * ts), f"{normal_tiles['loss']:+d}", CORAL, NAVY, RED, 'left'))
                label = pos if self.edit or self.diagnostics else landmarks.get(pos) if pos != 'C' or hover_node == pos else None
                if label:
                    if pos in ('0', 'G', 'END') and not (self.edit or self.diagnostics):
                        lbl_col = GREEN if pos == '0' else (RED if pos == 'G' else GOLD)
                        ly = y - round(33 * ts)
                        if rect is not None:
                            ly = max(rect[1] + 12, min(rect[3] - 12, ly))
                        board_labels.append((x, ly, label, lbl_col, (12, 24, 26), lbl_col, 'center'))
                    else:
                        ly = y - round((34 if pos in occupied_nodes else 28) * ts)
                        if rect is not None:
                            ly = max(rect[1] + 16, min(rect[3] - 16, ly))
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
                if active_tile or hover_node == t['pos']:
                    self.draw_ui_img('fx-aura-special.png', x - sp_aura / 2, y - sp_aura / 2, sp_aura, sp_aura)
                self.sprite_frame(t['type'], 'activate' if active_tile else 'idle', x, y, round(36 * ts), progress if active_tile else 0)
                sp_lbl = spec_labels.get(t['type'])
                if sp_lbl and (detail or active_tile or hover_node == t['pos']):
                    phys = self.game.physical(t['pos'])
                    if phys in occupied_nodes:
                        board_labels.append((x - round(22 * ts), y, sp_lbl, GOLD, (22, 34, 24), GOLD, 'right'))
                    else:
                        board_labels.append((x, y - round(24 * ts), sp_lbl, GOLD, (22, 34, 24), (176, 146, 78), 'center'))
        mn = self.game.state.get('master_next')
        if mn and mn.get('pos'):
            mx, my = self.xy(mn['pos'])
            if self._in_board_rect(mx, my, 18):
                mr = round(23 * ts)
                self.box(mx - mr, my - mr, mr * 2, mr * 2, GOLD, False)
                self.box(mx - mr + 2, my - mr + 2, mr * 2 - 4, mr * 2 - 4, GOLD, False)
        # Layer 6: Hover/selected route preview path
        if layers.get('path'):
            self.draw_hover_path(layers['path'])
        # Layer 7: Move destination target rings & non-overlapping click hitboxes
        active = self.game.active()
        dest_badges = []
        if self.game.state['phase'] == 'MOVE' and not self.edit and not self.action and not self.throw_until:
            min_px = getattr(self, '_board_min_px', 54.0)
            hit_r = min(max(24, round(28 * ts)), max(18, int(min_px * 0.46)))
            ring_r = round(22 * ts)
            dest_sz = round(56 * ts * (1.0 if self.reduced else (1.0 + 0.08 * math.sin(now_t * 4.4))))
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
            for b in layers['bosses']:
                nxt = b.get('next')
                if b.get('kind') != 'scout' or not nxt:
                    continue
                sx, sy = self.xy(b['pos'])
                nx, ny = self.xy(nxt)
                if self._in_board_rect(nx, ny, 18):
                    nr = round(20 * ts)
                    self.box(nx - nr, ny - nr, nr * 2, nr * 2, CORAL, False)
                    self.box(nx - nr + 1, ny - nr + 1, nr * 2 - 2, nr * 2 - 2, CORAL, False)
                    dx, dy = nx - sx, ny - sy
                    dist = math.hypot(dx, dy)
                    if dist > 4:
                        ux, uy = dx / dist, dy / dist
                        p0, p1 = min(dist * 0.35, 18 * ts), min(dist * 0.35, 20 * ts)
                        ax, ay = sx + ux * p0, sy + uy * p0
                        bx, by = nx - ux * p1, ny - uy * p1
                        self._draw_board_line(ax, ay, bx, by, CORAL)
                        for side in (-1, 1):
                            self._draw_board_line(bx, by,
                                                  bx - 7 * ux - side * 4 * uy,
                                                  by - 7 * uy + side * 4 * ux, CORAL)
            for idx, b in enumerate(layers['bosses']):
                x, y = self.xy(b['pos'])
                x, y, clip = motion_position(b['id'], True, x, y)
                if not self._in_board_rect(x, y, 20):
                    continue
                if action.get('type') == 'strike' and action.get('pos') == b['pos']:
                    clip = 'hit' if action['side'] == 'player' else 'attack'
                is_boss = b.get('role') == 'extra'
                is_keeper = b.get('role') in ('gate', 'shortcut', 'gatekeeper')
                bob = 0.0 if (self.reduced or clip != 'idle') else math.sin(now_t * 3.2 + idx * 1.1) * 1.8
                en_aura = round((60 if is_boss or is_keeper else 52) * ts * pulse)
                if detail or is_boss or is_keeper or hover_node == b['pos'] or clip != 'idle':
                    self.draw_ui_img('fx-aura-enemy.png', x - en_aura / 2, y - en_aura / 2 - 2, en_aura, en_aura)
                sprite_sz = round((50 if is_boss or is_keeper else 44) * ts)
                self.sprite_frame(b['kind'], clip, x, y + bob, sprite_sz, progress if clip != 'idle' else 0 if self.reduced else now_t % 1)
                hp = b['hp']
                if action.get('type') == 'strike' and action['side'] == 'player' and action['id'] == b['id'] and not self.reduced:
                    hp = round(action['before'] + (action['after'] - action['before']) * progress)
                b_max = max(1, self.game.stats(b)['maxHp'])
                b_ratio = max(0., min(1., hp / b_max))
                bar_w = 40
                px = round(x - bar_w / 2)
                py = round(y + round(24 * ts))
                if rect is not None:
                    py = min(rect[3] - 12, py)
                bar_border = GOLD if is_boss else CORAL if is_keeper else (148, 62, 54)
                self.box(px, py, bar_w, 6, (34, 17, 20))
                if b_ratio > 0:
                    self.box(px + 1, py + 1, max(1, round((bar_w - 2) * b_ratio)), 4, (232, 94, 80))
                self.box(px, py, bar_w, 6, bar_border, False)
                if is_boss or is_keeper or hover_node == b['pos']:
                    role_lbl = '보스' if is_boss else ('수문장' if is_keeper else '정예' if b.get('kind') == 'trailScout' else '적')
                    ly_r = y - round(26 * ts)
                    if rect is not None:
                        ly_r = max(rect[1] + 14, ly_r)
                    if b['pos'] not in ('0', 'G', 'END'):
                        board_labels.append((x, ly_r, role_lbl, GOLD if is_boss else (255, 214, 186), (48, 18, 22), bar_border, 'center'))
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
                piece_badges.append((x, y - round(16 * ts), label, GOLD if is_act else INK, (12, 24, 26), GOLD if is_act else (96, 132, 120)))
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
            if detail or lbl in ('벽', '출발', '관문', '완주', '보스', '수문장'):
                self._draw_board_pill(lx, ly, lbl, fg=fg, bg=bg, border=bd, align=align)
            elif align == 'left':
                self.text(lx, ly, lbl, fg, bold=True, small=True)
            elif align == 'right':
                self.text_right(lx, ly, lbl, fg, small=True)
            else:
                self.text_center(lx, ly, lbl, fg, small=True)
        for bx_p, by_p, lbl, fg, bg, bd in piece_badges:
            self._draw_board_pill(bx_p, by_p, lbl, fg=fg, bg=bg, border=bd, align='center')
        for dx_b, dy_b, lbl, fg, bg, bd in dest_badges:
            self._draw_board_pill(dx_b, dy_b, lbl, fg=fg, bg=bg, border=bd, align='center')
        # Layer 11: Floating board FX popups (-damage / +score) and combat/finish bursts
        if action.get('pos') and (action.get('type') in ('strike', 'tile', 'score')
                                  or (action.get('type') == 'battleEnd' and not action.get('win'))):
            fx_x, fx_y = self.xy(action['pos'])
            if self._in_board_rect(fx_x, fx_y, 18):
                drift = 0 if self.reduced else round(progress * 26)
                if action['type'] == 'strike':
                    bsz = round(54 * ts)
                    self.draw_ui_img('fx-combat-clash.png', fx_x - bsz / 2, fx_y - bsz / 2, bsz, bsz)
                    if action.get('damage'):
                        self.text_center(fx_x, fx_y + 34 + drift, f"-{action['damage']}", GREEN if action['side'] == 'player' else RED, big=True)
                elif action['type'] == 'battleEnd':
                    self.text_center(fx_x, fx_y + 34 + drift, '잡힘! 출발로', RED, big=True)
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
            if self.map_overview and 'east' in self.game.board['drawPaths']:
                self.text(x0 + 30, y1 - 25, '우회길', GREEN, small=True)
                self.text_right(x1 - 30, y1 - 25, '빠른길', CORAL, small=True)
            if hover_node and self.game.state['phase'] != 'MOVE':
                tail = next((entry['pos'] for entry in layers.get('specials', []) if entry['pos'] == hover_node), None)
                name = self.label_pos(hover_node)
                if tail:
                    tile = next(entry for entry in layers['specials'] if entry['pos'] == tail)
                    event = next(entry for entry in self.game.data['specialTiles'] if entry['id'] == tile['type'])
                    name += ' · ' + event['name']
                self.text_center((x0 + x1) / 2, y1 - 25, name, INK, small=True, max_w=484)
            if mn and mn.get('pos'):
                self.text_center((x0 + x1) / 2, y1 + 18,
                                 f"{mn['turn']}턴 예고 · {self.label_pos(mn['pos'])} → {mn['name']}",
                                 GOLD, bold=True, small=True, max_w=x1 - x0 - 40)
        if self.compact:
            return
        master_note = f"  ·  {mn['turn']}턴 예고 {mn['pos']}→{mn['name']}" if (mn and mn.get('pos')) else ''
        self.text(280, 825, f"보드 {len(self.game.board['nodes'])}칸  ·  특수칸 {len(self.game.plan_now()['tiles'])}개{master_note}", GOLD)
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
            bet = (self.game.state.get('v6') or {}).get('bet')
            if bet and bet['active'] and group['id'] != bet['group_id']:
                self.announce('길잡이를 건 말로 던지세요')
                return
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
            self.shop_detail = None  # 재진열하면 펼친 자세히 창을 닫는다.
            if self.compact:
                self.announce(f"상점 재진열 · 잔액 {s['coins']}냥")

    def right_panel(self):
        g, s = self.game, self.game.state
        phase_names = dict(DRAW='드로우', REVEAL='손패 공개', SELECT='윷 선택', RETHROW='고정 · 다시 던지기', MOVE='갈림길',
                           REWARD='라운드 보상', PREP='출전 준비', CHOICE='다음 행선지', TRAIT='리스크 선택',
                           RESOLVE='이동·전투', SHOP='상점', WIN='승리', LOSE='패배')
        show_field = s['phase'] in ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE')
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
                val = projection.get('value')
                if val:
                    self.text(900, y + 57, f"×{val['yut_mult']:g} × {val['cell_value']} = {val['gain']:+,}점 · {val['cell_label']}", MUTED)
                self.text(900, y + 38, '칸 ' + str(len(projection['path'])) + ' / 전투 ' + str(len(projection['state']['events'])), MUTED)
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
        elif s['phase'] in ('DRAW', 'REVEAL', 'SELECT', 'RETHROW'):
            forced = self.forced_hand()
            label = '체험 투척' if forced and s.get('practice_fixed') else '플레이어 투척'
            if self.testing:
                self.button(900, 689, 350, 31, label + ' · ' + (g.hands[forced]['name'] if forced else '난수'), self.cycle_forced)
            if s['phase'] in ('SELECT', 'RETHROW'):
                prob_info = self.vm.hand_probabilities(g)
                self.text(900, 662, prob_info['condition'], GOLD, small=True, max_w=350)
                summary = ' · '.join(
                    f"{h['name']} {self._fmt_prob(self.visible_hand_probability(prob_info, h['id']))}"
                    for h in g.data['hands'] if not h.get('markedOnly'))
                self.lines(900, 636, summary, color=INK, max_w=350, line_h=22, small=True)
            if s['phase'] == 'RETHROW':
                rem = s.get('rethrows_left', 0)
                can_rethrow = g.can_rethrow()
                self.button(900, 560, 170, 34, f'다시 던지기 ({rem})', self.rethrow, can_rethrow and not self.throw_until)
                self.button(1080, 560, 170, 34, '확정 [Enter]', self.confirm_toss, not self.throw_until, primary=True)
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
            outcome = '격파' if e['boss_after'] == 0 else ('잡힘! 출발로' if e.get('caught') or e['player_after'] == 0 else '생존')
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
            nxt_tag = f" → {boss['next']}" if boss.get('next') else ''
            self.text(900, y, boss['name'] + ' @' + boss['pos'] + nxt_tag + ' HP ' + str(boss['hp']), RED)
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
                    self.button(x, 63, 115, 26, f'판매 +{g.sale_refund(uid)}냥', lambda uid=uid: g.remove_stick(uid, True), len(s['collection']) > min_deck)
                    self.button(x, 31, 115, 26, f'삭제 {remove_cost}냥', lambda uid=uid: g.remove_stick(uid), uid in remove_offers and len(s['collection']) > min_deck and s['coins'] >= remove_cost)
            return
        phase = s['phase']
        if phase not in ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE'): return
        deck_x, deck_y, deck_w, deck_h = 1150, 64, 92, 138
        self.box(269, 39, 986, 169, (23, 53, 53))
        draw = phase == 'DRAW'
        self.draw_deck_cover(deck_x, deck_y, deck_w, deck_h, clickable=draw and not self.edit, count=len(s['draw']))
        if phase == 'RETHROW':
            rem = s.get('rethrows_left', 0)
            rolled, faces, locked = s.get('rolled', []), s.get('roll_faces', []), s.get('locked', [])
            hand = g.hand_for(rolled, faces) if len(rolled) == g.rules['sticksPerToss'] else None
            self.text(277, 231, f"{hand['name'] if hand else ''} · 고정할 윷을 누르세요 (1~4)", GOLD)
            can_rethrow = g.can_rethrow() and not self.throw_until and not self.edit
            self.button(785, 215, 214, 32, f'다시 던지기 ({rem})', self.rethrow, can_rethrow)
            self.button(1010, 215, 233, 32, '확정 [Enter]', self.confirm_toss, not self.throw_until and not self.edit, primary=True)
            for i, (uid, face) in enumerate(zip(rolled, faces)):
                is_locked = locked[i] if i < len(locked) else False
                coin = g.sticks[g.item(uid)['type']]
                x = 340 + i * 190
                y = 54
                self.box(x, y, 168, 138, (46, 56, 44) if is_locked else PANEL)
                self.box(x, y, 168, 138, GOLD if is_locked else EDGE, False)
                self.sprite_frame(self.coin_art(coin), 'front' if face == 'flat' else 'back', x + 84, y + 86, 56)
                self.text_center(x + 84, y + 42, f"{coin['rank'] or 'J'} · {'앞면' if face == 'flat' else '뒷면'}", BLUE if face == 'flat' else CORAL, bold=True)
                self.button(x + 16, y + 8, 136, 26, '고정됨' if is_locked else '고정', lambda idx=i: self.toggle_lock(idx), not self.throw_until and not self.edit, primary=is_locked)
            return
        picked = len(s['selected'])
        filled = len(s.get('rolled', []))
        self.text(277, 231, f"손패 {len(s['hand'])}장  ·  선택 {picked}/{g.rules['sticksPerToss']}", INK)
        if draw:
            self.text(881, 231, '오른쪽 아래 덱을 눌러 뽑기   [Space]', GOLD)
        if phase in ('REVEAL', 'SELECT'):
            title = '손패 공개' if phase == 'REVEAL' else f'던지기 ({picked}/{g.rules["sticksPerToss"]})'
            ready = (phase != 'REVEAL' or time.monotonic() >= self.drawing_until) and (phase != 'SELECT' or (picked == g.rules['sticksPerToss'] and not self.throw_until))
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
            self.text(693, 575, f"×{value['yut_mult']:g} × {value['cell_value']}", MUTED)
            self.text(693, 552, f"{value['cell_label']} {value['gain']:+,}점", GREEN if value['gain'] >= 0 else RED)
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
            self.box(240, 839, 809, 1, EDGE)
            self.text(274, 882, '점수 / 목표', MUTED, small=True)
            self.text(274 + (shake if settled_event else 0), 855 + (lift if settled_event else 0),
                      f"{settled:,} / {s['target']:,}", color if settled_event else INK, hero=True, max_w=260)
            target = max(1, s['target'])
            self.box(274, 840, 260, 3, EDGE)
            if settled:
                self.box(274, 840, 260 * min(1, settled / target), 3, GREEN)
            self.text(749, 882, '남은 투척 / 교체', MUTED, small=True)
            tosses, swaps = s.get('tosses'), s.get('swaps')
            low = isinstance(tosses, int) and tosses <= 2
            self.text(749, 855, f"{'-' if tosses is None else tosses} / {'-' if swaps is None else swaps}", CORAL if low else INK, big=True)
            self.text_right(1030, 880, '소지금', MUTED, small=True)
            self.text_right(1030, 855, f"{s['coins']}냥", GOLD, big=True)
            if event:
                self.text(274, 819, f"{event['source']} {event['delta']:+,}", color, small=True, max_w=260)
        else:
            if event:
                for inset in range(2):
                    self.box(820 + inset, 838 + inset, 360 - inset * 2, 56 - inset * 2, color, False)
            self.text(275, 868, '윷토체스 pico2d · ' + g.row['id'], GOLD, bold=True)
            self.text(830 + (shake if settled_event else 0), 876 + (lift if settled_event else 0), f"점수 {settled:,} / 목표 {s['target']:,}", color if settled_event else INK, bold=True)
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
            self.text(lx, by + bh - 44, f"{g.row['id']} 라운드 완료", GOLD, big=True)
            self.text(lx, by + bh - 92, f"{s['score']:,}점  /  목표 {s['target']:,}점", INK, big=True)
            if r.get('fast_finish_mult', 1) > 1:
                self.text(lx, by + bh - 128, f"빨리 끝내기 ×{r['fast_finish_mult']:g} (+{r['fast_finish_bonus']:,}점 · 남은 투척 {r['remaining_tosses']}회)", GREEN, bold=True, max_w=bw - 68)
            elif r['overflow']:
                self.text(lx, by + bh - 128, f"목표 초과  +{r['overflow']:,}점", GREEN, bold=True)
            self.box(lx, by + bh - 148, bw - 68, 1, (68, 96, 88))
            rows = [(n, k) for n, k in [('기본 보상', 'base'), ('남은 투척', 'remaining'), ('이자', 'interest'), ('초과 점수 보너스', 'bonus')] if r[k]]
            for i, (name, key) in enumerate(rows):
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
                    pct = round(stick.get('pFlat', .5) * 100)
                    self.text(lx, by + bh - 244, f"{stick['name']} · {rk_lbl} · 앞면 {pct}%", GOLD, bold=True)
                    self.lines(lx, by + bh - 278, stick['effect'], color=INK, max_w=bw - 68, line_h=24)
                    uid = offer.get('uid')
                    slot = next((i for i, item in enumerate(s['collection']) if item['uid'] == uid), None)
                    if slot is not None:
                        self.text(lx, by + 54, f"구매한 윷 #{uid} · 보유함 {slot // 8 + 1}쪽", GREEN, bold=True)
            if phase == 'PREP':
                self.text(lx, by + bh - 252, f"{s['risk']['name']}  ·  목표 {s['target']:,}점", GOLD, big=True)

    def draw_demo_end(self):
        """데모(1막 3라운드) 종료 화면: 요약과 다음 선택."""
        g, s = self.game, self.game.state
        self.panel_box(304, 300, 672, 420)
        self.text_center(640, 670, '데모 종료', GOLD, hero=True)
        self.text_center(640, 624, '1막 세 라운드를 모두 완주했습니다.', INK, max_w=600)
        cleared = len(s.get('completed_rounds', [])) or 3
        rows = [('완주한 라운드', f'{cleared}개'), ('누적 점수', f"{s.get('total', 0):,}점"), ('남은 재화', f"{s.get('coins', 0)}냥")]
        for i, (label, value) in enumerate(rows):
            y = 556 - i * 52
            self.text(360, y, label, MUTED, max_w=300)
            self.text_right(920, y, value, INK, big=True, max_w=300)
        actions = [('타이틀로', self.back_to_title, True)]
        if self.show_infinite_option:
            actions.insert(0, ('계속하기 (무한 모드)', self.continue_infinite, True))
        self.quick_actions(actions, y=330, width=300)

    show_infinite_option = True

    def back_to_title(self):
        self.splash = 'title'

    def continue_infinite(self):
        if self.game.continue_infinite():
            self.announce(f"무한 모드 {self.game.state['demo_cycle']}회차 · 목표와 적이 강해집니다")

    def quick_actions(self, rows, y=62, width=202, gap=12):
        if not rows:
            return
        total = len(rows) * width + (len(rows) - 1) * gap
        start = max(40, (W - total) // 2)
        for i, (text, action, enabled) in enumerate(rows):
            is_primary = i == 0 and any(k in text for k in ('윷 뽑기', '던지기', '이동', '보상', '선택', '확정', '계속', '구매', '타이틀'))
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
        return f"강화 +{item['level']}" if item.get('level') else ''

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
        front_pct = round(g.front_probability(uid) * 100)
        rk_tag = '조커' if coin['rank'] is None else ('표시 빽도' if coin.get('marked') else f"숫자 {coin['rank']}")
        self.text(x + 150, y + 40, f"{rk_tag} · 앞면 {front_pct}%", GOLD, small=True, max_w=236)
        hint = ('숫자 족보 대체 (앞면 확률 보너스)' if coin['rank'] is None
                else '단독 앞면 시 빽도 (×2)' if coin.get('marked')
                else '숫자 족보 시 앞면 확률 상승')
        self.text(x + 150, y + 16, hint, MUTED, small=True, max_w=236)

    def compact_pick(self, uid):
        g, s = self.game, self.game.state
        if s['phase'] == 'COMBAT':
            g.select(uid)
            self.sfx('slot-insert' if uid in s['selected'] else 'card-select')
            return
        if s['phase'] != 'SELECT':
            return
        if uid not in s['selected'] and len(s['selected']) + len(s.get('rolled', [])) >= g.rules['sticksPerToss']:
            self.announce('윷 결과 슬롯이 찼습니다. 선택한 패를 다시 눌러 해제할 수 있습니다.')
            return
        g.select(uid)
        self.selection_fx = (uid, time.monotonic()) if uid in s['selected'] else None
        self.sfx('slot-insert' if uid in s['selected'] else 'card-select')
        if self.selection_fx and len(s['selected']) + len(s.get('rolled', [])) == g.rules['sticksPerToss']:
            self.announce('윷 결과 슬롯 준비 완료')

    def hand_layout(self, uids=None):
        uids = self.game.state['hand'] if uids is None else uids
        count = len(uids)
        if not count:
            return
        # 손패 카드는 덱 뒷면(94×130)과 같은 세로 비율로 그린다(사용자 요청 2026-12-06).
        # 세로 카드는 폭이 좁아 한 줄에 11장까지 들어가고, 그보다 많을 때만 두 줄로 나눈다.
        per_row = 11
        columns = min(count, per_row)
        rows = max(1, (count + per_row - 1) // per_row)
        gap = 8
        # 두 줄일 때는 줄 사이를 10px 띄워 올린 패·태그가 아랫줄과 겹치지 않게 한다.
        height = 122 if rows == 1 else (120 - 10 * (rows - 1)) // rows
        width = min(round(height * CARD_RATIO), (1064 - gap * (columns - 1)) // max(1, columns))
        total_w = columns * width + gap * (columns - 1)
        start_x = 168 + max(0, (1064 - total_w) // 2)
        for i, uid in enumerate(uids):
            col, row = i % per_row, i // per_row
            x = start_x + col * (width + gap)
            y = 74 if rows == 1 else (200 - height - row * (height + 10))
            yield i, uid, x, y, width, height

    def card_quick_tag(self, coin, item):
        if coin['rank'] is None:
            return ('조커', (58, 50, 22), (255, 228, 156))
        if coin.get('marked'):
            return ('빽도 ×2', (168, 48, 36), (255, 240, 232))
        pct = round(coin.get('pFlat', .5) * 100)
        return (f"앞 {pct}%", (222, 208, 182), (74, 62, 46))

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

    def hand_cards(self, now, selecting=False, dealing=False, uids=None, rolled=None, on_click=None):
        """rolled: 던진 윷 {uid: (면, 잠금)}. 던진 패는 손패 자리에 올라간 채 남는다(규칙 v4 §5)."""
        g, s = self.game, self.game.state
        rolled = rolled or {}
        syn = self.vm.hand_synergy(g) if selecting else None
        fresh_uids, fresh_at = self.fresh_reveal
        fresh_age = now - fresh_at if fresh_uids else 1.0
        reroll = self.reroll_fx
        if reroll and now - reroll['start'] >= REROLL_FLIGHT:
            reroll = self.reroll_fx = None
        # 묶음 리롤이면 새 패 여러 장이 함께 덱에 갔다 돌아온다.
        reroll_new = {new for _, new in reroll.get('pairs', [(reroll['old'], reroll['new'])])} if reroll else set()
        for i, uid, x, y, width, height in self.hand_layout(uids):
            if uid in reroll_new and not self.reduced:
                # 앞 절반은 옛 패가 덱으로, 뒤 절반은 새 패가 덱에서 같은 자리로 온다.
                half = REROLL_FLIGHT / 2
                age = now - reroll['start']
                outward = age < half
                progress = min(1., (age if outward else age - half) / half)
                eased = 1. - (1. - progress) ** 3
                sx, sy = x + width / 2, y + height / 2
                dx, dy = DECK_CENTER
                t = eased if outward else 1. - eased
                cx, cy = sx + (dx - sx) * t, sy + (dy - sy) * t + math.sin(progress * math.pi) * 36
                scale = 1. - .32 * t
                self.draw_flying_card(cx, cy, width * scale, height * scale, -18 * t)
                continue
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
            thrown = rolled.get(uid)
            is_joker = coin['rank'] is None
            is_marked = coin.get('marked', False)
            is_matched = bool(selected and syn and uid in syn['matched_uids'])
            tier = syn['tier'] if is_matched else 0
            rec = None if (selected or not syn or not self.show_recommendations) else syn['recommended'].get(uid)
            open_pair = bool(self.show_recommendations and not selected and not rec and syn and syn['total'] == 0 and syn['opening_hint'] and uid in syn['opening_hint']['uids'])
            age = now - self.selection_fx[1] if self.selection_fx and self.selection_fx[0] == uid else 1
            # 슬롯에 넣은 패는 들어 올리지 않는다(2026-12-07). 들린 패 = 지금 집은 패 하나의 뜻만 갖게 해서,
            # 넣은 4장과 집은 패가 함께 올라가 5장 넘게 들린 것처럼 보이던 문제를 없앤다. 넣은 패는 틀 색으로 구별한다.
            lift = 0
            if uid in self.picked and not thrown and selecting:
                # 집은 패는 넣은 패보다 조금 더 들어 올려 '지금 고른 패'가 한눈에 보이게 한다(사용자 요청 2026-12-06).
                # 일부만 먼저 던진 상태(rolled가 비어 있지 않음)에서도 남은 슬롯을 채우려고 집은 패는 그대로 올려 준다.
                lift = PICK_LIFT
            if thrown:
                lift = 16
            elif rolled and not selecting:
                lift = 0
            if height < 96:
                lift //= 2
            if not self.reduced and uid in fresh_uids and fresh_age < .26:
                lift += round(math.sin((fresh_age / .26) * math.pi) * 10)
            cy_card = y + lift
            hot = selecting and x <= self.mouse[0] <= x + width and cy_card <= self.mouse[1] <= cy_card + height
            # 추천 패는 card-v5 전용 빛 테두리(4프레임 6fps), 없으면 예전 빛을 쓴다.
            glow_frame = 0 if self.reduced else int(now * 6) % 4
            if rec and self.draw_pixel9('card-v5-glow-recommend.png', x - CARD_GLOW_PAD, cy_card - CARD_GLOW_PAD,
                                        width + 2 * CARD_GLOW_PAD, height + 2 * CARD_GLOW_PAD, 12, 4, glow_frame):
                pass
            elif (selected and tier >= 2) or rec:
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
            if thrown:
                border, outer_rim = (GOLD, (255, 218, 112)) if thrown[1] else ((107, 196, 245), (42, 138, 214))
            elif rolled and not selecting:
                border = (62, 74, 78)
            if uid in self.picked and not thrown:
                border, outer_rim = GOLD, (255, 236, 170)
            # 카드 앞면: 상태별 card-v5 틀(덱 뒷면과 한 벌). 없으면 예전 틀과 테두리 색을 쓴다.
            if g.is_sealed(uid):
                skin = 'sealed'
            elif (uid in self.picked and not thrown) or (thrown and thrown[1]):
                skin = 'picked'
            elif selected:
                skin = f't{min(4, tier)}' if tier >= 2 else 'selected'
            elif is_joker:
                skin = 'joker'
            elif is_marked:
                skin = 'marked'
            else:
                skin = 'base'
            # 화투풍 card-v6가 있으면 먼저 쓰고, 없으면 card-v5.
            v6_skin = f'card-v6-{skin}.png'
            v6_drawn = self.draw_pixel9(v6_skin, x, cy_card, width, height, self.v6_corner(v6_skin, 8))
            if v6_drawn:
                # card-v6는 한지색 면이므로 manifest의 어두운 글자 색을 쓴다.
                name_ink = self.v6_color(v6_skin, 'ink', name_ink)
                sub_ink = self.v6_color(v6_skin, 'sub_ink', sub_ink)
            if v6_drawn or self.draw_pixel9(f'card-v5-{skin}.png', x, cy_card, width, height, 8):
                if hot and skin in ('base', 'joker', 'marked'):
                    self.box(x, cy_card, width, height, GOLD, False)
            else:
                if not is_joker and self.draw_frame9('ui-round-ready.png', x, cy_card, width, height, corner=.2):
                    self.box(x, cy_card, width, height, border, False)
                else:
                    self.box(x, cy_card, width, height, fill)
                    self.box(x + 4, cy_card + 4, width - 8, height - 8, inner, False)
                    self.box(x, cy_card, width, height, border, False)
                if outer_rim is not None:
                    self.box(x - 1, cy_card - 1, width + 2, height + 2, border, False)
                    self.box(x - 2, cy_card - 2, width + 4, height + 4, outer_rim, False)
            # 배지: 위 모서리에는 숫자·강화 꼬리표가 있으므로 추천·페어 힌트는 위 가운데, 표시 윷 별은 왼쪽 아래.
            badge_scale = 2 if height >= 96 else 1
            if rec or open_pair:
                art = 'card-v5-badge-recommend.png' if rec else 'card-v5-badge-pair.png'
                self.draw_pixel_sprite(art, x + (width - 16 * badge_scale) // 2, cy_card + height - 16 * badge_scale - 4,
                                       badge_scale)
            if is_marked:
                self.draw_pixel_sprite('card-v5-badge-star.png', x + 4, cy_card + 4, badge_scale)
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
                plate = {4: 'four', 3: 'straight' if c_id == 'straight' else 'three'}.get(tier) or (
                    'twoPair' if c_id == 'twoPair' else 'pair' if tier == 2 else 'select')
                if not self.draw_combo_plate(plate, bx_s, by_s, bw, 22, st_lbl):
                    self.box(bx_s, by_s, bw, 22, st_bg)
                    self.box(bx_s, by_s, bw, 22, st_bd, False)
                    self.text_in_box(bx_s, by_s, bw, 22, st_lbl, (255, 250, 238), small=True, pad=3)
            elif rec:
                lbl = rec['label']
                bw = min(width + 4, max(68, self._text_size(lbl, small=True)[0] + 14))
                bx_s, by_s = x + (width - bw) // 2, cy_card + height - 1
                rec_bg = (30, 128, 224) if rec['next'] >= 3 else (24, 112, 188)
                if not self.draw_combo_plate('recommend', bx_s, by_s, bw, 22, lbl):
                    self.box(bx_s, by_s, bw, 22, rec_bg)
                    self.box(bx_s, by_s, bw, 22, (150, 220, 255), False)
                    self.text_in_box(bx_s, by_s, bw, 22, lbl, (240, 249, 255), small=True, pad=4)
            elif open_pair:
                oh = syn['opening_hint']
                lbl = f"{oh.get('combo_name', '짝')} 후보" if oh.get('combo_id') in ('straight', 'twoPair', 'three', 'four') else f"짝 {oh['count']}장"
                bw = min(width + 2, max(66, self._text_size(lbl, small=True)[0] + 14))
                bx_s, by_s = x + (width - bw) // 2, cy_card + height - 1
                if not self.draw_combo_plate('candidate', bx_s, by_s, bw, 21, lbl):
                    self.box(bx_s, by_s, bw, 21, (19, 64, 98))
                    self.box(bx_s, by_s, bw, 21, (116, 201, 247), False)
                    self.text_in_box(bx_s, by_s, bw, 21, lbl, (216, 242, 255), small=True, pad=3)
            rank = str(coin['rank'] or 'J') + ('★' if is_marked else '')
            rw_t = min(34 if len(rank) > 1 else 26, width - 12)
            self.box(x + 6, cy_card + height - 28, rw_t, 22, tag_bg)
            self.text_in_box(x + 6, cy_card + height - 28, rw_t, 22, rank, tag_ink, small=True, pad=2)
            badge = '만능' if is_joker else ('빽도' if is_marked else (f"+{item['level']}" if item['level'] else ''))
            # 두 줄 손패처럼 좁은 세로 카드에서는 숫자 꼬리표만 남긴다(만능·빽도는 J·★로 드러난다).
            if badge and width >= 88:
                bw_t = 40
                self.box(x + width - bw_t - 6, cy_card + height - 28, bw_t, 22, (38, 76, 80) if is_joker else (194, 69, 52) if is_marked else (226, 211, 176))
                self.text_in_box(x + width - bw_t - 6, cy_card + height - 28, bw_t, 22, badge, (255, 229, 163) if is_joker else (255, 244, 238) if is_marked else (31, 25, 19), small=True, pad=2)
            art_size = 48 if height >= 96 else 24
            face = 'back' if thrown and thrown[0] == 'back' else 'front'
            self.sprite_frame(self.coin_art(coin), face, x + width // 2, cy_card + height // 2 + 2, art_size)
            if selected and age < .28 and not self.reduced:
                self.sprite_frame('select', 'burst', x + width // 2, cy_card + height // 2 + 2, art_size + 10, age / .28)
            level = f"+{item['level']}" if item['level'] else ''
            name_w = width - 12
            generic = coin.get('rank') is not None and coin['name'] == f"{coin['rank']} 코인"
            if not generic or level:
                self.text_center(x + 6 + name_w / 2, cy_card + 15, ('' if generic else coin['name']) + level, name_ink, bold=True, small=width < 112, max_w=name_w)
            self.card_hitboxes.append((x, cy_card, width, height, uid))
            if on_click is not None:
                self.buttons.append((x, cy_card, width, height, lambda u=uid: on_click(u)))
            elif selecting:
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

    def click_hand_card(self, uid):
        if uid in self.game.state.get('rolled', ()):
            self.open_card_menu(uid)
            return
        if self.game.state['phase'] == 'COMBAT':
            self.compact_pick(uid)
            return
        now = time.monotonic()
        if self.card_click:
            prev_uid, expiry, context = self.card_click
            if uid == prev_uid and now < expiry and self.play_context == context:
                self.card_click = None
                state = self.game.state
                # 더블클릭: 바로 슬롯에 넣거나 뺀다(설명 창은 오른쪽 클릭). 집은 표시는 거둔다.
                if uid in self.picked:
                    self.picked.remove(uid)
                if state['phase'] == 'SELECT':
                    self.activate(lambda: self.compact_pick(uid))
                return
            self.finish_card_click(force=True)
        if self.map_overview:
            # 규칙 v4 §5: 패를 누르면 패 위에 선택/리롤 버튼이 뜬다.
            self.activate(lambda: self.open_card_menu(uid))
        elif self.game.state['phase'] == 'SELECT':
            self.activate(lambda: self.compact_pick(uid))
        # 더블클릭 판정은 0.28초로 짧게 둔다(2026-12-07). 집었다가 바로 내려놓으려는 두 번째 클릭이
        # 슬롯 넣기로 잘못 읽히던 문제를 줄인다.
        self.card_click = (uid, now + .28, self.play_context)

    def v6_manifest(self):
        """card-v6·coin-v6 manifest(9-slice 모서리·글자 색). 없으면 빈 사전."""
        cache = getattr(self, '_v6_manifest', None)
        if cache is None:
            import json
            cache = {}
            for name in ('manifest-card-v6.json', 'manifest-coin-v6.json'):
                try:
                    data = json.loads((PIXEL_V2_ASSETS / name).read_text(encoding='utf-8-sig'))
                except (OSError, ValueError):
                    continue
                rows = data.get('files') or data.get('assets') or []
                for row in rows if isinstance(rows, list) else []:
                    if isinstance(row, dict) and row.get('file'):
                        cache[row['file'].split('/')[-1]] = row
            self._v6_manifest = cache
        return cache

    def v6_corner(self, name, default):
        row = self.v6_manifest().get(name) or {}
        try:
            return int(row.get('slice_corner') or default)
        except (TypeError, ValueError):
            return default

    def v6_color(self, name, key, default):
        value = (self.v6_manifest().get(name) or {}).get(key)
        if isinstance(value, str) and value.startswith('#') and len(value) == 7:
            return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            return tuple(value[:3])
        return default

    def draw_combo_plate(self, kind, x, y, w, h, label):
        """숫자 족보 꼬리표를 combo-v6 리소스로 그린다(사용자 요청: 일반 박스 → 리소스). 없으면 False."""
        name = f'combo-v6-plate-{kind}.png'
        if not self.draw_pixel9(name, x, y, w, h, self.v6_corner(name, 6)):
            return False
        ink = self.v6_color(name, 'ink', self.v6_color(name, 'text_color', (255, 250, 238)))
        self.text_in_box(x, y, w, h, label, ink, small=True, pad=3)
        return True

    def sfx(self, name):
        sound = getattr(self, 'sound', None)
        if sound is not None:
            sound.play(name)

    def open_card_menu(self, uid):
        """패를 누르면 집은 목록에 넣거나 뺀다(여러 장 집기 가능). 행동은 손패 아래 행동 줄·조작 패널 버튼이 한다.
        다시 던지기 단계에서 굴린 패를 누르면 바로 잠금/풀기를 바꾼다."""
        g, s = self.game, self.game.state
        rolled = s.get('rolled', [])
        if uid in rolled:
            if (s['phase'] == 'RETHROW' or g.in_combat_stage('rethrow')) and not (self.action or self.throw_until):
                self.toggle_lock(rolled.index(uid))
            return
        if uid in self.picked:
            self.picked.remove(uid)
        else:
            self.picked.append(uid)
            self.sfx('button-click')

    def picked_options(self):
        """집은 패 묶음에 대한 패널 버튼 상태. {종류: (글자, 가능 여부, 대상 패)}.
        종류: select(넣기)·unselect(빼기)·reroll·lock·unlock. 여러 장이면 글자 뒤에 장수를 붙인다."""
        g, s = self.game, self.game.state
        if self.action or self.throw_until:
            return {}
        count = lambda word, uids: word + (f' {len(uids)}' if len(uids) > 1 else '')
        rolled = s.get('rolled', [])
        if s['phase'] == 'RETHROW' or g.in_combat_stage('rethrow'):
            mine = [uid for uid in self.picked if uid in rolled]
            if not mine:
                return {}
            unlocked = [uid for uid in mine if not s['locked'][rolled.index(uid)]]
            if unlocked:
                return {'lock': (count('잠금', unlocked), True, unlocked)}
            return {'unlock': (count('풀기', mine), True, mine)}
        if not (s['phase'] == 'SELECT' or g.in_combat_stage('select')):
            return {}
        mine = [uid for uid in self.picked if uid in s['hand']]
        if not mine:
            return {}
        options = {}
        waiting = [uid for uid in mine if uid not in s['selected']]
        free = g.rules['sticksPerToss'] - len(s.get('rolled', ())) - len(s['selected'])
        joinable = [uid for uid in waiting if not g.is_sealed(uid)]
        if joinable:
            options['select'] = (count('선택', joinable), free > 0, joinable)
        elif waiting:
            options['select'] = ('봉인', False, [])
        else:
            options['unselect'] = (count('해제', mine), True, mine)
        if s['phase'] == 'SELECT' and waiting:
            # 집은 패 전부를 리롤 1회로 바꾼다. 덱에 그만큼 패가 남아 있어야 한다.
            options['reroll'] = (f"리롤 {s['swaps']}", s['swaps'] > 0 and len(s['draw']) >= len(waiting), waiting)
        return options

    def picked_action(self, kind):
        """패널 버튼: 집은 패 묶음에 한 번에 적용한다. 슬롯이 모자라 못 넣은 패는 집은 채로 남는다."""
        g, s = self.game, self.game.state
        option = self.picked_options().get(kind)
        if not option or not option[1]:
            return
        uids = option[2]
        left = []
        if kind == 'select':
            for uid in uids:
                if len(s.get('rolled', ())) + len(s['selected']) >= g.rules['sticksPerToss']:
                    left.append(uid)
                    continue
                self.compact_pick(uid)
        elif kind == 'unselect':
            for uid in uids:
                self.compact_pick(uid)
        elif kind == 'reroll':
            self.reroll_hand_cards(uids)
        elif kind in ('lock', 'unlock'):
            for uid in uids:
                self.toggle_lock(s['rolled'].index(uid))
        self.picked = left

    def card_menu_options(self, uid):
        """패 위 버튼 목록: (글자, 종류, 가능 여부). 종류는 select·reroll·lock·unlock."""
        g, s = self.game, self.game.state
        if self.action or self.throw_until:
            return []
        rolled = s.get('rolled', [])
        if uid in rolled and (s['phase'] == 'RETHROW' or g.in_combat_stage('rethrow')):
            locked = s['locked'][rolled.index(uid)]
            return [('풀기', 'unlock', True)] if locked else [('잠금', 'lock', True)]
        if uid not in s['hand'] or not (s['phase'] == 'SELECT' or g.in_combat_stage('select')):
            return []
        if uid in s['selected']:
            return [('해제', 'select', True)]
        full = len(s.get('rolled', ())) + len(s['selected']) >= g.rules['sticksPerToss']
        options = [('봉인' if g.is_sealed(uid) else '선택', 'select', not full and not g.is_sealed(uid))]
        if s['phase'] == 'SELECT':
            options.append((f"리롤 {s['swaps']}", 'reroll', s['swaps'] > 0 and bool(s['draw'])))
        return options

    def card_menu_action(self, uid, kind):
        s = self.game.state
        self.card_menu = None
        if kind == 'select':
            self.compact_pick(uid)
        elif kind == 'reroll':
            self.reroll_hand_card(uid)
        elif kind in ('lock', 'unlock') and uid in s.get('rolled', []):
            self.toggle_lock(s['rolled'].index(uid))

    def reroll_hand_card(self, uid):
        self.reroll_hand_cards([uid])

    def reroll_hand_cards(self, uids):
        if self.action or self.throw_until:
            return
        pairs = self.game.reroll_cards(uids)
        if not pairs:
            return
        self.reroll_fx = dict(old=pairs[0][0], new=pairs[0][1], pairs=pairs, start=time.monotonic())
        self.sfx('card-reroll')
        what = f'{len(pairs)}장 ' if len(pairs) > 1 else ''
        self.announce(f"리롤 {what}· 남은 {self.game.state['swaps']}회")

    def lever_ready(self):
        g, s = self.game, self.game.state
        if (self.action or self.throw_until or self.combat_outro or self.enemy_turn_active()
                or self.combat_dealing_now()):
            return False
        if s['phase'] == 'SELECT' or g.in_combat_stage('select'):
            already = len(s.get('rolled', ()))
            sel = len(s['selected'])
            usable_rest = sum(1 for u in s['hand'] if u not in s['selected'] and not g.is_sealed(u))
            return (1 <= sel <= g.rules['sticksPerToss'] - already
                    and already + sel + usable_rest >= g.rules['sticksPerToss']
                    and bool(g.active() or s['phase'] == 'COMBAT')
                    and (s['phase'] == 'COMBAT' or s['tosses'] > 0))
        if s['phase'] == 'RETHROW' or g.in_combat_stage('rethrow'):
            return g.can_rethrow(require_unlocked=True)
        return False

    def pull_lever(self):
        """규칙 v4 §5: 슬롯 4칸이 차면 레버로 던지고, 잠금을 푼 윷이 있으면 다시 던진다."""
        g, s = self.game, self.game.state
        if not self.lever_ready():
            return
        self.card_menu = None
        self.lever_pulled = time.monotonic()
        self.sfx('lever-pull')
        if s['phase'] == 'SELECT' or g.in_combat_stage('select'):
            self.toss()
        else:
            self.rethrow()

    def toggle_inventory(self):
        self.inventory_open = not self.inventory_open

    def use_inventory_item(self, index):
        s = self.game.state
        inv = s.get('inventory', [])
        if 0 <= index < len(inv):
            meta = self.game.items.get(inv[index], {})
            if meta.get('passive'):
                self.announce('자동 발동 · ' + meta.get('brief', meta.get('name', '')))
                return
        item = self.game.use_item(index)
        if item is None:
            self.announce('지금은 쓸 수 없습니다')
            return
        kind = 'heal' if item.get('heal') else 'luck' if item.get('luck') else 'attack'
        self.item_fx = (kind, time.monotonic())
        self.sfx('potion-use' if item.get('heal') else 'button-click')
        self.announce(item['name'] + ' 사용')
        if not self.game.state.get('inventory') and not (self.game.state.get('v6') or {}).get('bag'):
            self.inventory_open = False

    def v6_equip_bag_in_play(self, bag_index):
        import loot_skills, units_v6
        g, s = self.game, self.game.state
        v6 = s.get('v6')
        if not v6 or not (0 <= bag_index < len(v6.get('bag', []))):
            return False
        uid = None
        group = g.active()
        if group:
            for pid in group['ids']:
                u = units_v6.unit_for_piece(g, s['pieces'][pid])
                if u:
                    uid = u['uid']
                    break
        if uid is None and v6.get('field'):
            uid = v6['field'][0]
        if uid is None:
            self.announce('장착할 출전 유닛이 없소')
            return False
        gear = v6['bag'][bag_index]
        if loot_skills.equip_from_bag(g, uid, bag_index):
            owner = units_v6.unit(g, uid)
            self.sfx('button-click')
            self.announce(f"{gear['name']} → {owner['name']} 장착")
            return True
        self.announce('지금은 장착할 수 없소')
        return False

    def v6_inspect_tile(self, pos):
        self.inspected_tile = None if self.inspected_tile == pos else pos
        if self.inspected_tile is not None:
            self.v6_ui['trait_open'] = False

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
        front_pct = round(g.front_probability(uid) * 100)
        rk_tag = '조커' if coin['rank'] is None else ('표시 빽도 (×2)' if coin.get('marked') else f"숫자 {coin['rank']}")
        self.text(x + 92, y + h - 54, f"{rk_tag} · 앞면 {front_pct}%", GOLD, small=True, max_w=w - 104)
        hint = ('숫자 족보 대체' if coin['rank'] is None
                else '단독 앞면 시 빽도' if coin.get('marked')
                else f"보유 #{uid}")
        self.text(x + 92, y + h - 80, hint, MUTED, small=True, max_w=w - 104)
        if label and callback:
            self.button(x + 12, y + 12, w - 24, 34, label, callback, enabled)

    def compact_help(self):
        self.panel_box(160, 24, 960, 246, (20, 38, 36), (132, 162, 146), (62, 92, 84))
        if self.play_pane == 'hands':
            self.text(192, 244, '족보표 · 윷 이동 + 숫자 점수와 버프', GOLD, True)
            self.text_right(1088, 244, 'J 또는 Esc로 닫기', MUTED, small=True)
            hands = self.game.data['hands']
            for idx, h in enumerate(hands[:6]):
                cx = 192 + idx * 148
                self.box(cx, 188, 138, 38, (30, 56, 50))
                self.box(cx, 188, 138, 38, (86, 120, 108), False)
                mv = '뒤1' if h['move'] < 0 else f"{h['move']}칸"
                self.text_in_box(cx, 188, 138, 38, f"{h['name']} ({mv})", INK, small=True, bold=True)
            scoring = self.game.rules['scoringV3']
            gains = scoring['multGain']
            for idx, (key, name) in enumerate((('scout', '정찰병'), ('elite', '정예'),
                                                ('boss', '보스·수문장'), ('jackpot', '잭팟'))):
                cx = 192 + idx * 224
                self.box(cx, 146, 214, 32, (28, 46, 54))
                self.box(cx, 146, 214, 32, BLUE, False)
                self.text_in_box(cx, 146, 214, 32, f"{name} 곱 +{gains[key]:g}", BLUE, small=True, bold=True)
            active = self.game.combo_table()
            n_act = max(1, len(active))
            gap_p = 10
            card_w = (896 - gap_p * (n_act - 1)) // n_act
            for i, row in enumerate(active):
                cx = 192 + i * (card_w + gap_p)
                self.box(cx, 88, card_w, 48, (28, 52, 48))
                self.box(cx, 88, card_w, 48, (96, 132, 118), False)
                self.text_center(cx + card_w / 2, 120, row['name'], GOLD, bold=True, small=True, max_w=card_w - 12)
                add = scoring['numberComboAdd'][row['id']]
                buff = scoring['numberComboBuff'][row['id']]
                self.text_center(cx + card_w / 2, 100, f"점수 +{add} · 버프 +{buff}", INK, small=True, max_w=card_w - 12)
            self.quick_actions([
                ('점수 공식 보기', lambda: self.pane('points'), True),
                ('추천 표시 ' + ('ON [H/G]' if self.show_recommendations else 'OFF [H/G]'), self.toggle_recommendations, True),
                ('닫기 [Esc/J]', lambda: self.pane(self.help_return), True),
            ], y=36, width=212)
            return
        self.text(192, 236, '점수 공식', GOLD, True)
        boxes = [('더하기 점수', '이동 · 숫자 족보 · 칸 보상', (54, 42, 22), GOLD),
                 ('곱 배율', '전투 승리 · 잭팟으로 상승', (26, 48, 70), BLUE),
                 ('턴 점수', '목표 달성 시 남은 투척 ×0.1', (24, 52, 44), GREEN)]
        for idx, (title, sub, bg, bd) in enumerate(boxes):
            cx = 192 + idx * 308
            self.box(cx, 152, 268, 62, bg)
            self.box(cx, 152, 268, 62, bd, False)
            self.text(cx + 16, 192, title, bd, bold=True)
            self.text(cx + 16, 168, sub, INK, small=True, max_w=236)
            if idx < 2:
                self.text_center(cx + 288, 183, '×' if idx == 0 else '=', GOLD, big=True)
        self.text(192, 116, '일반 칸: 이동 칸 수 × 10  ·  특수/적/보스: 칸별 보상  ·  완주: 100', INK, small=True)
        self.quick_actions([
            ('족보표 보기', lambda: self.pane('hands'), True),
            ('닫기 [Esc]', lambda: self.pane(self.help_return), True),
        ], y=36)

    def compact_hand(self, now):
        g, s = self.game, self.game.state
        phase = s['phase']
        if self.action or self.throw_until:
            return
        area = self.play_pane
        if area in ('hands', 'points'):
            self.compact_help()
        elif phase == 'RETHROW':
            if not self.draw_ui_img('ui-hand-tray.png', 24, 16, 1232, 256):
                self.panel_box(24, 16, 1232, 256, (16, 31, 30), (74, 108, 98), (38, 64, 58))
            rolled = s.get('rolled', [])
            faces = s.get('roll_faces', [])
            locked = s.get('locked', [False] * len(rolled))
            rem = s.get('rethrows_left', 0)
            hand = g.hand_for(rolled, faces) if len(rolled) == g.rules['sticksPerToss'] else None
            bonus = g.combo_prob_bonus(rolled)
            combo = g.poker(rolled, partial=True) if rolled else None
            head = f"{hand['name']} · {'뒤 1칸' if hand['move'] < 0 else str(hand['move']) + '칸'}" if hand else ''
            if combo and bonus > 0:
                head += f"  ·  {combo['name']} 앞면 +{round(bonus * 100)}%p"
            self.text(46, 252, head, GOLD, bold=True, max_w=720)
            self.text_right(1234, 252, '고정할 윷 클릭 [1~4]', MUTED, small=True, max_w=360)
            card_w, card_h, gap = 176, 140, 24
            total_w = len(rolled) * card_w + max(0, len(rolled) - 1) * gap
            start_x = (W - total_w) // 2
            for i, (uid, face) in enumerate(zip(rolled, faces)):
                is_locked = locked[i] if i < len(locked) else False
                coin = g.sticks[g.item(uid)['type']]
                x = start_x + i * (card_w + gap)
                y = 86 + (8 if is_locked else 0)
                hot = x <= self.mouse[0] <= x + card_w and y <= self.mouse[1] <= y + card_h
                fill = (42, 54, 42) if is_locked else PANEL
                border = GOLD if is_locked else (BLUE if hot else EDGE)
                self.box(x + 3, y - 3, card_w, card_h, (8, 12, 18))
                self.box(x, y, card_w, card_h, fill)
                self.box(x, y, card_w, card_h, border, False)
                if is_locked:
                    self.box(x - 1, y - 1, card_w + 2, card_h + 2, GOLD, False)
                rk = str(coin['rank'] or 'J') + ('★' if coin.get('marked') else '')
                self.text(x + 12, y + card_h - 18, f"{i + 1} · {rk}", GOLD if is_locked else INK, bold=True, small=True)
                self.text_right(x + card_w - 12, y + card_h - 18, '앞면' if face == 'flat' else '뒷면', BLUE if face == 'flat' else CORAL, bold=True, small=True)
                self.sprite_frame(self.coin_art(coin), 'front' if face == 'flat' else 'back', x + card_w // 2, y + 76, 56)
                lock_bg = GOLD if is_locked else (36, 46, 62)
                lock_fg = DARK_INK if is_locked else INK
                self.box(x + 16, y + 10, card_w - 32, 28, lock_bg)
                self.box(x + 16, y + 10, card_w - 32, 28, GOLD if is_locked else EDGE, False)
                self.text_in_box(x + 16, y + 10, card_w - 32, 28, '고정됨' if is_locked else '고정', lock_fg, bold=is_locked, small=True)
                self.buttons.append((x, y, card_w, card_h, lambda idx=i: self.toggle_lock(idx)))
            can_rethrow = rem > 0 and not all(locked)
            self.quick_actions([
                ('확정 [Enter]', self.confirm_toss, True),
                (f'다시 던지기 ({rem}) [Space]', self.rethrow, can_rethrow),
                ('족보 [J]', lambda: self.open_hands_help(''), True),
            ], y=26, width=228, gap=14)
        elif phase == 'MOVE':
            options = g.route_options()
            if not options:
                return
            active = g.active()
            hand = s['pending']['hand']
            selected_dest = self.key_route if self.key_route in options else options[0]
            if self.key_route in options:
                self.hover_path = self.preview_route(self.key_route)
            pages = max(1, (len(options) + 5) // 6)
            page = self.play_index % pages
            visible = options[page * 6:page * 6 + 6]
            if not self.draw_ui_img('ui-hand-tray.png', 24, 16, 1232, 256):
                self.panel_box(24, 16, 1232, 256, (16, 31, 30), (74, 108, 98), (38, 64, 58))
            self.text(46, 254, f"도착 칸 선택 · {hand['name']} ({len(options)}곳)", GOLD, bold=True)
            projection = self.preview_route(selected_dest)
            can_stack = lambda pos: pos not in (None, 'END') and any(other['id'] != active['id'] and g.same(other['pos'], pos) for other in g.living())
            stacks_now = can_stack(projection['arrival'])
            special_map = {g.physical(t['pos']): next(st for st in g.data['specialTiles'] if st['id'] == t['type']) for t in g.plan_now()['tiles']}
            val = projection.get('value')
            self.box(46, 74, 368, 152, (46, 39, 19) if stacks_now else (16, 30, 32))
            self.box(46, 74, 368, 152, GOLD if stacks_now else (96, 134, 122), False)
            self.text(62, 204, f"{self.label_pos(projection['arrival'])} · {len(projection['path'])}칸" + (' · 업기' if stacks_now else ''), GOLD, bold=True, max_w=338)
            if val:
                expr = f"×{val['yut_mult']:g} × {val['cell_value']:+d}" if val['cell_value'] < 0 else f"×{val['yut_mult']:g} × {val['cell_value']:,}"
                self.text(62, 172, f"{expr} = {val['gain']:+,}점", GREEN if val['gain'] >= 0 else RED, big=True, max_w=338)
                self.text(62, 138, val['cell_label'], INK, small=True, max_w=338)
                chips_txt = ' · '.join(f"{h['name']}×{h['mult']:g}" for h in val.get('hands', []))
                self.text(62, 108, chips_txt, BLUE, small=True, max_w=338)
            if projection['state']['events']:
                self.text(62, 86, f"교전 {len(projection['state']['events'])}회", CORAL, bold=True, small=True, max_w=338)
            for idx, dest in enumerate(visible):
                proj = self.preview_route(dest)
                cx = 430 + (idx % 3) * 268
                cy = 158 - (idx // 3) * 74
                picked = self.key_route == dest
                stacks = can_stack(proj['arrival'])
                has_sp = proj['arrival'] is not None and g.physical(proj['arrival']) in special_map
                mark = (' 업기' if stacks else ' [교전]' if proj['state']['events'] else ' 완주' if proj['arrival'] in ('G', 'END')
                        else ' [특수]' if has_sp else '')
                title = f"{idx + 1}  {self.label_pos(dest)} · {len(proj['path'])}칸{mark}"
                self.button(cx, cy, 256, 62, title, lambda d=dest: self.pick_destination(d), primary=picked)
                if picked or stacks:
                    self.box(cx - 1, cy - 1, 258, 64, GOLD if picked else GREEN, False)
            actions = [('이동 [Enter]', lambda d=selected_dest: self.move(d), True)]
            if pages > 1:
                actions.append(('이전', lambda: setattr(self, 'play_index', (page - 1) % pages), True))
                actions.append((f'다음 ({page + 1}/{pages})', lambda: self.cycle_index(pages), True))
            self.quick_actions(actions, y=24, width=216, gap=14)
        elif area == 'menu':
            can_piece = not s.get('rolled') and phase in ('DRAW', 'SELECT')
            self.panel_box(180, 30, 920, 234, (20, 38, 36), (132, 162, 146), (62, 92, 84))
            self.text(212, 230, '메뉴', GOLD, True)
            cards = [
                ('족보표 [J]', '윷 배율 · 숫자 앞면 확률', lambda: self.open_hands_help('menu'), True),
                ('점수 공식', '윷 배율 × 칸 결과', lambda: self.pane('points'), True),
                ('말 바꾸기', '움직일 말 선택' if can_piece else '변경 불가', lambda: self.pane('piece'), can_piece),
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
                ('추천 ' + ('ON [H]' if self.show_recommendations else 'OFF [H]'), self.toggle_recommendations, True),
                ('동작 줄이기 ' + ('ON' if self.reduced else 'OFF'), self.toggle_motion, True),
                ('개발자', lambda: setattr(self, 'developer', True), True),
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
                    hp_now = sum(s['pieces'][i]['hp'] for i in group['ids'])
                    self.text(x + 16, 162, f"HP {hp_now}", MUTED)
                    self.button(x + 14, 122, 224, 30, '선택됨' if is_cur else '선택',
                                lambda grp=group: self.compact_piece(grp), not is_cur)
            self.quick_actions([self.quick_return()], y=54)
        elif phase == 'DRAW':
            if not self.draw_ui_img('ui-hand-tray.png', 24, 16, 1232, 256):
                self.panel_box(24, 16, 1232, 256, (16, 31, 30), (74, 108, 98), (38, 64, 58))
            self.draw_deck_cover(46, 90, 94, 130, clickable=True, count=len(s['draw']))
            if s['hand']:
                self.hand_cards(now)
            else:
                if s['round'] == 0 and s['turn'] == 0 and self.opening_cue_until > now:
                    self.text(204, 150, '! 1번 칸 도깨비', CORAL, big=True, max_w=492)
            self.quick_actions([
                ('족보 [J]', lambda: self.open_hands_help(''), True),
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
        elif phase == 'SELECT':
            if not self.draw_ui_img('ui-hand-tray.png', 24, 16, 1232, 256):
                self.panel_box(24, 16, 1232, 256, (16, 31, 30), (74, 108, 98), (38, 64, 58))
            self.draw_deck_cover(46, 90, 94, 130, clickable=False, count=len(s['draw']))
            selected = len(s['selected'])
            capacity = g.rules['sticksPerToss']
            active = g.active()
            pb = g.piggyback_plan()
            is_res = bool(pb and active and active['pos'] is None)
            if pb:
                if is_res:
                    self.button(1022, 240, 218, 28, f"말 {g.name(pb['lead'])} 선택", lambda grp=pb['lead']: self.compact_piece(grp))
                else:
                    self.button(1002, 240, 238, 28, f"+ 말 {g.name(pb['reserve'])} 출발 (업기)", lambda grp=pb['reserve']: self.compact_piece(grp))
            self.hand_cards(now, selecting=True)
            throw_lbl = '던지기 [Space]' if selected == capacity else f'던지기 ({selected}/{capacity})'
            actions = [
                (throw_lbl, self.toss, bool(selected == capacity and active and s['tosses'] > 0)),
                (f"교체 ({s['swaps']}) [R]", self.compact_swap, bool(selected and s['swaps'])),
                ('족보 [J]', lambda: self.open_hands_help(''), True),
            ]
            if len(g.living()) > 1:
                actions.append((f"말 ({g.name(active) if active else '-'})", lambda: self.pane('piece'), True))
            actions.append(('메뉴', lambda: self.pane('menu'), True))
            btn_w = 188
            self.quick_actions(actions, y=28, width=btn_w, gap=10)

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
        ready = [card for card in cards if card['available']]
        if not ready:
            self.round_lock(cards)
            return
        types = {'normal': '일반', 'elite': '정예', 'boss': '보스'}
        sprites = {'normal': 'goblin', 'elite': 'tiger', 'boss': 'reaper'}
        self.text(90, 793, f"{g.row['act']}막 · 다음 전장", INK, hero=True)
        self.text_right(1194, 793, f"조건 변경 {s['round_rerolls']}회", MUTED)
        self.box(90, 760, 1100, 2, EDGE)
        for slot, card in enumerate(cards):
            x = 74 + slot * 396
            available = card['available']
            accent = GREEN if available else GOLD if card['done'] else MUTED
            self.draw_frame9('ui-round-ready.png' if available else 'ui-round-quiet.png', x - 18, 276, 384, 470)
            self.text_center(x + 174, 668, f"{card['id']}  {types[card['type']]}", accent, bold=True)
            if not available:
                status = '완료' if card['done'] else card['unlock']
                self.draw_ui_img('tile-finish-v2.png' if card['done'] else 'lock-seal.png', x + 149, 518, 50, 50)
                self.text_center(x + 174, 461, status, accent, bold=True, max_w=280)
                self.text_center(x + 174, 426, card['map_name'], MUTED, max_w=276)
                continue
            self.sprite_frame(sprites[card['type']], 'idle', x + 174, 586, 96)
            self.text_center(x + 174, 522, card['map_name'], INK, max_w=288)
            self.text_center(x + 174, 473, f"완주 목표 {card['target']:,}점", INK, big=True, max_w=288)
            self.text_center(x + 174, 433, f"기본 보상 +{card['reward']}냥", GOLD, bold=True, max_w=276)
            self.text_center(x + 174, 400, card['condition'], MUTED, small=True, max_w=280)
            number = ready.index(card) + 1
            self.button(x + 29, 341, 290, 43, f"{card['id']} 출전 [{number}]",
                        lambda index=card['index']: self.choose_round(index), primary=True)
            self.button(x + 66, 301, 216, 34, '조건 바꾸기',
                        lambda index=card['index']: self.reroll_round_card(index), s['round_rerolls'] > 0)
            if x <= self.mouse[0] <= x + 348 and 400 <= self.mouse[1] <= 715:
                self.text_in_box(x, 243, 348, 38, card['threat'], CORAL, small=True)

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
        deck = next((row for row in g.data['starterDecks'] if row['id'] == self.starter), None)
        if not self.deck_summary_open:
            self.draw_ui_img('ui-hand-tray.png', 24, 20, 1232, 226)
            self.text(56, 190, f"{g.row['id']} · {g.row.get('mapName', '윷판')}", INK, big=True, max_w=690)
            self.text(56, 143, f"{s['risk']['name']}  ·  목표 {s['target']:,}점", GOLD, max_w=690)
            self.button(56, 57, 216, 44, f"출전 덱 {len(s['deck'])}장",
                        lambda: setattr(self, 'deck_summary_open', True))
            # 출전·뽑기 버튼은 없앴다. 강조된 덱을 눌러 출전하며 첫 패를 뽑는다.
            return
        self.dim_background()
        self.panel_box(190, 198, 900, 490)
        self.text(232, 625, deck['name'] if deck else '출전 덱', INK, big=True)
        counts = {}
        for uid in s['deck']:
            kind = g.item(uid)['type']
            counts[kind] = counts.get(kind, 0) + 1
        for idx, (kind, count) in enumerate(counts.items()):
            coin = g.sticks[kind]
            x, y = 228 + idx % 4 * 205, 557 - idx // 4 * 46
            self.text(x, y, f"{coin['name']} · {count}장", INK, max_w=192)
        self.button(232, 237, 205, 44, '닫기 [Esc]', lambda: setattr(self, 'deck_summary_open', False))

    def enter_and_draw(self):
        self.continue_round()
        self.primary()

    def compact_risk(self):
        g, s = self.game, self.game.state
        self.buttons.clear()
        self.text(90, 795, f"{g.row['id']} · 조건 선택", INK, hero=True)
        self.box(90, 758, 1100, 2, EDGE)
        tiers = [('안정', GREEN), ('도전', GOLD), ('고위험', CORAL)]
        for idx, key in enumerate(s['risk_offers'][:3]):
            risk = next(row for row in g.data['riskChoices'] if row['id'] == key)
            tier = min(2, risk['risk'])
            title, color = tiers[tier]
            x = 60 + idx * 416
            hot = x <= self.mouse[0] <= x + 352 and 252 <= self.mouse[1] <= 725
            self.draw_frame9('ui-risk-card.png', x - 30, 226, 412, 532, corner=.18)
            self.text(x + 28, 689, title, color, bold=True)
            self.sprite_frame(('well', 'tax', 'thorns')[tier], 'idle', x + 296, 668, 48)
            self.text(x + 28, 639, risk['name'], INK, big=True, max_w=260)
            goal = math.floor(g.row['target'] * risk['targetX'] + .5)
            reward = max(1, math.floor(g.row['baseReward'] * risk['rewardX'] + .5))
            self.text(x + 28, 586, f"{goal:,}점", INK, hero=True)
            self.text_right(x + 322, 586, f"+{reward}냥", GOLD, bold=True)
            self.box(x + 28, 558, 292, 1, EDGE)
            self.text(x + 28, 514, f"목표 배율  ×{risk['targetX']:g}", CORAL if risk['targetX'] > 1 else GREEN, bold=True)
            self.text(x + 28, 468, f"보상 배율  ×{risk['rewardX']:g}", GOLD, bold=True)
            self.button(x + 28, 272, 296, 48, f"선택 [{idx + 1}]",
                        lambda k=key: self.choose_risk(k), primary=hot)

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
        elif kind == 'item':
            slots = g.rules['scoringV4']['inventorySlots']
            where = f"소지품 ({len(s.get('inventory', []))}/{slots})"
            after_note = '라운드 중 소지품 버튼으로 사용'
        elif kind == 'relic':
            owned = s.get('relics', []).count(key)
            where = f"코인 유물 · 보유 {owned}개" + (' · 겹쳐 살 수 있음' if product.get('stack') else '')
            after_note = '다음 라운드부터 런 동안 상시 발동'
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
        elif kind == 'item':
            slots = g.rules['scoringV4']['inventorySlots']
            if len(s.get('inventory', [])) >= slots:
                return False, f"소지품 가득 ({slots}/{slots})", where, after_note, cost
        elif kind == 'relic':
            if key in s.get('relics', []) and not product.get('stack'):
                return False, '이미 보유 중인 유물', where, after_note, cost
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
            self.sfx('shop-buy')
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

    def buy_piece(self):
        g = self.game
        if self.v6_on():
            self.v6_tab('units')
            self.announce('유닛 공방에서 소환하세요')
            return
        cost = g.next_piece_cost()
        if g.buy_piece():
            s = g.state
            self.announce(f"말 영입 완료 · 잔액 {s['coins']}냥")
        elif cost is None:
            self.announce('보유 말이 최대입니다')
        elif g.state['phase'] == 'SHOP':
            self.announce('잔액 부족')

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

    # ── v6: 상점 유닛 공방 · 길잡이 베팅 · 드롭 장착 · 웨이브 알림 (2026-12-12) ─────────────
    # 엔진 함수는 docs/architecture/v6-contract.md 7절 그대로 부른다. 화면은 ui_v2.View가 그린다.
    V6_RARITY = {'common': '일반', 'rare': '희귀', 'epic': '영웅', 'legendary': '전설'}
    V6_FAIL = {'budget': '초과점이 모자라오', 'closed': '이번 상점의 소환은 끝났소', 'coins': '냥이 모자라오',
               'last_field': '마지막 출전 유닛은 쓸 수 없소', 'max_mastery': '숙련이 이미 최대요',
               'no_jangdanpae': '장단패가 없소', 'no_silver_ring': '은가락지가 없소', 'not_ready': '2성 또는 숙련 2가 필요하오',
               'no_branch': '전직할 갈래가 없는 유닛이오', 'no_token': '증강권이 없소', 'duplicate': '이미 같은 증강이오',
               'target': '대상을 다시 고르시오', 'phase': '지금은 할 수 없소', 'skill': '숙련을 올릴 기술이 아니오',
               'unreachable': '이번 패로 닿지 않는 칸이오', 'score': '보유 점수가 모자라오'}

    def v6_reset_ui(self):
        """공방 탭·고른 유닛·진행 중인 선택(재료·교체·전직·각인)·길잡이 목표. 판·상점이 바뀌면 지운다."""
        self.v6_ui = dict(tab='goods', unit=None, mode=None, material=None, skill=None, keep=None,
                          confirm=None, bet_mode='all', jangdanpae=False, ring=False, bet_target=None, bet_cache=None,
                          trait_open=False)

    def v6_toggle_trait(self):
        self.v6_ui['trait_open'] = not self.v6_ui.get('trait_open', False)
        if self.v6_ui['trait_open']:
            self.inspected_tile = None

    def v6_choose_starter(self, archetype_id):
        import units_v6
        if units_v6.choose_starter(self.game, archetype_id):
            row = units_v6.archetype(self.game, archetype_id)
            self.announce(f"시작 유닛 · {row['name'] if row else archetype_id}")
            self.sfx('coin-gain-s')
            return True
        return False

    def v6_bet_toggle_mode(self):
        ui = self.v6_ui
        ui['bet_mode'] = 'one' if ui.get('bet_mode', 'all') == 'all' else 'all'
        ui['bet_cache'] = None

    def v6_clear_modes(self):
        self.v6_ui.update(mode=None, material=None, skill=None, keep=None, confirm=None, bet_target=None,
                          bet_cache=None)
        self.inspected_tile = None

    def v6_on(self):
        return bool(self.game.state.get('v6'))

    def v6_unit(self, uid):
        import units_v6
        return units_v6.unit(self.game, uid) if uid is not None and self.v6_on() else None

    def v6_fail(self, result):
        reason = result.get('reason') if isinstance(result, dict) else None
        self.announce(self.V6_FAIL.get(reason, '할 수 없소'))
        self.sfx('gm-bust')

    def v6_move_event(self, fx):
        """이동 생성기의 v6 사건(loot·wave_warning·wave_spawn)을 알림 띠 제목·소리로 바꾼다."""
        self.v6_seen_seq = max(self.v6_seen_seq, fx.get('seq', 0))
        if fx['type'] == 'loot':
            gear = fx.get('gear') or {}
            rarity = self.V6_RARITY.get(fx.get('rarity'), '')
            where = {'bag': '가방에 넣음', 'items': '소지품', 'pending': '가방이 가득 참'}.get(fx.get('where'), '')
            fx['title'] = f"드롭 · {gear.get('name', '물건')} ({rarity}) · {where}"
            self.sfx('coin-gain-l' if fx.get('rarity') in ('epic', 'legendary') else 'coin-gain-s')
        elif fx['type'] == 'wave_warning':
            remaining = fx.get('remaining', 1)
            fx['title'] = f"증원 예고 · {fx.get('name', '적')} · {remaining}번 이동 뒤 {self.label_pos(fx.get('node'))}"
            self.sfx('gm-event-open')
            self.sound.voice('gm-warning')
        else:
            fx['title'] = f"증원 등장 · {fx.get('name', '적')} · {self.label_pos(fx.get('node'))}"
            self.sfx('gm-event-open')

    def consume_v6_events(self):
        """상점·전투에서 쌓인 v6 사건(이동 생성기 밖)을 seq 순서로 한 번씩만 알린다."""
        v6 = self.game.state.get('v6')
        if not v6:
            return
        fresh = [e for e in v6.get('events', ()) if e.get('seq', 0) > self.v6_seen_seq]
        if not fresh:
            return
        self.v6_seen_seq = max(e['seq'] for e in fresh)
        in_combat = bool(self.game.state.get('combat'))
        for event in fresh:
            kind = event.get('type')
            if kind == 'loot' and event.get('from_enemy'):
                gear = event.get('gear') or {}
                self.announce(f"처치 보상 · {gear.get('name', '기술')}"
                              + (' · 가방이 가득 찼소' if event.get('where') == 'pending' else ''))
            elif kind == 'augment_offer':
                self.announce('증강 선택지가 열렸소 · 상점 [유닛 공방]에서 하나를 고르시오')
            elif kind == 'guide_result':
                self.announce('길잡이 적중!' if event.get('hit') else '길잡이가 빗나갔소')
                if event.get('hit'):
                    self.sfx('coin-gain-m')
            elif kind == 'boss_phase':
                self.announce('탈문지기 가면이 뒤집혔소! 다음 길을 살피시오')
                self.sound.voice('gm-warning')
            elif kind in ('wave_warning', 'wave_spawn') and event.get('summoned_by'):
                self.announce(f"{'증원 예고' if kind == 'wave_warning' else '증원 등장'} · {event.get('name', '적')}")
            elif in_combat and kind == 'heavy_broken':
                self.combat_popup('enemy', '강공 끊김', GREEN, delay=self.MY_HIT_AT + .45, size=20)
            elif in_combat and kind == 'armor' and event.get('broken'):
                self.combat_popup('enemy', f"갑옷 -{event['broken']}", GOLD, delay=self.MY_HIT_AT + .15, size=20)
            elif in_combat and kind == 'mark':
                self.combat_popup('player', '북 표식', RED, delay=self.ENEMY_SHOW_AT, size=20)

    # 상점 공방 ---------------------------------------------------------
    def v6_tab(self, tab):
        self.v6_clear_modes()
        self.v6_ui['tab'] = tab
        if tab == 'units' and self.v6_unit(self.v6_ui['unit']) is None:
            v6 = self.game.state['v6']
            self.v6_ui['unit'] = (v6['field'] or v6['bench'] or [None])[0]

    def v6_cancel(self):
        self.v6_ui.update(mode=None, material=None, skill=None, keep=None, confirm=None)

    def v6_pick_unit(self, uid):
        """유닛 카드 버튼. 진행 중인 선택이 있으면 그 대상(교체·재료)으로, 없으면 공방 대상 유닛으로 고른다."""
        ui = self.v6_ui
        if ui['mode'] == 'replace':
            self.v6_summon(replace_uid=uid)
        elif ui['mode'] in ('sacrifice', 'merge'):
            if uid != ui['unit']:
                ui.update(material=uid, keep=None)
        else:
            ui.update(unit=uid, mode=None, material=None, skill=None, confirm=None)

    def v6_summon_targets(self):
        """교체 소환 대상: 마지막 출전 유닛(대기 없음)은 교체할 수 없다(엔진 last_field 규칙)."""
        v6 = self.game.state['v6']
        return [u['uid'] for u in v6['units']
                if not (u['uid'] in v6['field'] and len(v6['field']) <= 1 and not v6['bench'])]

    def v6_summon(self, replace_uid=None):
        import units_v6
        ui = self.v6_ui
        result = units_v6.summon_unit(self.game, replace_uid, None, ui['jangdanpae'], ui['ring'])
        if result.get('ok'):
            row = result['unit']
            ui.update(mode=None, jangdanpae=False, ring=False, unit=row['uid'])
            paid = '무료' if result['free'] else f"-{result['cost']}점"
            line = f"소환 · {row['name']} ({self.V6_RARITY.get(result['rarity'], '')}) {paid}"
            if result.get('replaced'):
                line += f" · {result['replaced']['name']} 떠남"
            if result.get('pity'):
                line += ' · 다음 소환 계열 고정'
            self.announce(line)
            self.sfx('coin-gain-l' if result['rarity'] == 'epic' else 'coin-gain-m')
        elif result.get('reason') == 'need_replace':
            ui.update(mode='replace', material=None, confirm=None)
            self.announce('빈자리가 없소 · 바꿀 유닛을 고르시오(고른 유닛은 떠나오)')
        else:
            self.v6_fail(result)
        return result

    def v6_codex_options(self):
        import units_v6
        return [None] + [a['id'] for a in units_v6.config(self.game)['archetypes'] if a['summon']]

    def v6_cycle_codex(self):
        """도감 목표를 다음 원형으로 바꾼다. 목표가 바뀌면 천장 누적이 0으로 돌아간다(엔진 set_codex_target)."""
        import units_v6
        summon = self.game.state['v6']['summon']
        options = self.v6_codex_options()
        current = summon['codex'] if summon['codex'] in options else None
        target = options[(options.index(current) + 1) % len(options)]
        reset = bool(summon['misses'] or summon['lock'])
        units_v6.set_codex_target(self.game, target)
        name = units_v6.archetype(self.game, target)['name'] if target else '없음'
        self.announce(f'도감 목표 · {name}' + (' · 천장 누적 초기화' if reset else ''))

    def v6_toggle_item(self, item_id):
        """장단패는 없으면 2냥에 사고, 있으면 이번 소환에 쓸지 켜고 끈다. 은가락지는 드롭으로만 얻는다."""
        import units_v6
        key = 'jangdanpae' if item_id == 'jangdanpae' else 'ring'
        if not units_v6.has_item(self.game, item_id):
            if item_id == 'jangdanpae' and units_v6.buy_jangdanpae(self.game):
                self.v6_ui['jangdanpae'] = True
                self.announce('장단패 구매 · 다음 소환 계열을 장단으로 고정')
            else:
                self.v6_fail(dict(reason='coins' if item_id == 'jangdanpae' else 'no_silver_ring'))
            return
        self.v6_ui[key] = not self.v6_ui[key]

    def v6_workshop(self, op):
        """공방 4종·자리 교체의 첫 단계. 재료·갈래·증강권을 고르는 단계로 들어가거나 바로 실행한다."""
        import units_v6
        ui, g = self.v6_ui, self.game
        uid = ui['unit']
        if self.v6_unit(uid) is None:
            self.announce('먼저 유닛 카드를 고르시오')
            return
        if op == 'swap':
            field = uid in g.state['v6']['field']
            if units_v6.swap_slot(g, uid):
                self.announce('대기로 보냈소' if field else '출전시켰소')
            else:
                self.announce('마지막 출전 유닛이거나 빈자리가 없소')
            return
        if op == 'promote' and not units_v6.promote_options(g, uid):
            self.v6_fail(dict(reason='not_ready' if units_v6.archetype(g, self.v6_unit(uid)['archetype_id'])['promotesTo']
                              else 'no_branch'))
            return
        if op == 'imprint' and not g.state['v6']['augment_tokens']:
            self.v6_fail(dict(reason='no_token'))
            return
        ui.update(mode=op, material=None, skill=None, keep=None, confirm=None)

    def v6_material_ok(self, uid):
        """지금 단계에서 이 유닛을 재료로 쓸 수 있는가(제물: 마지막 출전 제외, 합성: 같은 원형·성급)."""
        import units_v6
        ui, g = self.v6_ui, self.game
        owner = ui['unit']
        if uid == owner:
            return False
        if ui['mode'] == 'sacrifice':
            return uid in units_v6.sacrifice_targets(g, owner)
        if ui['mode'] == 'merge':
            preview = units_v6.merge_preview(g, owner, uid)
            return bool(preview and preview['valid'])
        return False

    def v6_sacrifice_skill(self):
        row = self.v6_unit(self.v6_ui['unit'])
        if row is None:
            return None
        learned = (row.get('learned') or {}).get('skill')
        return self.v6_ui['skill'] if self.v6_ui['skill'] in (row['signature'], learned) else row['signature']

    def v6_cycle_sacrifice_skill(self):
        row = self.v6_unit(self.v6_ui['unit'])
        learned = (row.get('learned') or {}).get('skill') if row else None
        if learned:
            self.v6_ui['skill'] = learned if self.v6_sacrifice_skill() == row['signature'] else row['signature']

    def v6_merge_keep(self):
        """합성 뒤 남길 증강을 가진 쪽 uid. 한쪽만 증강이 있으면 그쪽을 보존한다."""
        ui = self.v6_ui
        owner = self.v6_unit(ui['unit']) or {}
        material = self.v6_unit(ui['material']) or {}
        if bool(owner.get('augment')) != bool(material.get('augment')):
            return ui['unit'] if owner.get('augment') else ui['material']
        return ui['keep'] if ui['keep'] in (ui['unit'], ui['material']) else ui['unit']

    def v6_toggle_merge_keep(self):
        ui = self.v6_ui
        ui['keep'] = ui['material'] if self.v6_merge_keep() == ui['unit'] else ui['unit']

    def v6_confirm(self):
        """제물 강화·합성 확정."""
        import units_v6
        ui, g = self.v6_ui, self.game
        owner, material = ui['unit'], ui['material']
        if ui['mode'] == 'sacrifice':
            result = units_v6.sacrifice_unit(g, owner, material, self.v6_sacrifice_skill())
            if result.get('ok'):
                self.announce(f"제물 강화 · 숙련 {result['mastery']} · -{result['cost']}냥")
        elif ui['mode'] == 'merge':
            result = units_v6.merge_units(g, owner, material, self.v6_merge_keep())
            if result.get('ok'):
                lost = len(result['lost_augments'])
                self.announce(f"합성 · {result['star']}성 승급 · -{result['cost']}냥" + (f' · 증강 {lost}개 소멸' if lost else ''))
        else:
            return
        if result.get('ok'):
            self.sfx('coin-gain-m')
            self.v6_cancel()
        else:
            self.v6_fail(result)

    def v6_promote(self, branch_id):
        import units_v6
        result = units_v6.promote_unit(self.game, self.v6_ui['unit'], branch_id)
        if result.get('ok'):
            self.announce(f"전직 · {result['unit']['name']} · 대표 기술이 바뀌었소")
            self.sfx('coin-gain-m')
            self.v6_cancel()
        else:
            self.v6_fail(result)

    def v6_imprint(self, augment_id, confirm=False):
        import units_v6
        result = units_v6.imprint_augment(self.game, self.v6_ui['unit'], augment_id, confirm)
        if result.get('needs_confirm'):
            self.v6_ui['confirm'] = dict(augment=augment_id, lost=result['lost'], lost_name=result['lost_name'])
            from ui_v2 import josa
            self.announce(f"기존 증강 {josa(result['lost_name'])} 사라지오 · [바꾸기 확정]을 누르면 바꾸오")
        elif result.get('ok'):
            name = units_v6.augment_defs(self.game)[augment_id]['name']
            self.announce(f'증강 각인 · {name}')
            self.sfx('coin-gain-m')
            self.v6_cancel()
        else:
            self.v6_fail(result)

    def v6_pick_augment(self, augment_id):
        import units_v6
        if units_v6.pick_augment(self.game, augment_id):
            self.announce(f"증강권 · {units_v6.augment_defs(self.game)[augment_id]['name']} · [증강 각인]으로 새기시오")

    def v6_equip_bag(self, index):
        import loot_skills
        uid = self.v6_ui['unit']
        if self.v6_unit(uid) is None:
            self.announce('먼저 장착할 유닛 카드를 고르시오')
            return
        if loot_skills.equip_from_bag(self.game, uid, index):
            self.announce(f"장착 · {self.v6_unit(uid)['learned']['name']}")
        else:
            self.v6_fail(dict(reason='target'))

    # 드롭 대기(가방이 가득 찼을 때) ----------------------------------------
    def v6_resolve_loot(self, action, uid=None, index=None):
        import loot_skills
        gear = self.game.state['v6']['pending_loot'] or {}
        if loot_skills.resolve_pending(self.game, action, uid, index):
            self.announce({'equip': f"장착 · {gear.get('name', '')}", 'replace': f"가방 교체 · {gear.get('name', '')}",
                           'leave': '두고 갔소'}[action])
        else:
            self.v6_fail(dict(reason='target'))

    # 길잡이(이동 전 목표 칸 베팅) -----------------------------------------
    def v6_bet_open(self):
        """길잡이를 걸 수 있는 때: 선택 단계, 슬롯이 다 던져지지 않았고, 아직 이번 투척에 걸지 않았다."""
        s = self.game.state
        v6 = s.get('v6')
        return bool(v6 and s['phase'] == 'SELECT' and not s.get('combat') and v6.get('bet') is None
                    and len(s.get('rolled', ())) < self.game.rules['sticksPerToss']
                    and not self.action and not self.throw_until)

    def tile_summary_line(self, pos):
        """보드 칸의 메리트/디메리트·특수효과·드롭·적·GM 변화를 한 줄 요약으로 만든다."""
        g, s = self.game, self.game.state
        parts, pol = [], None
        tile = next((t for t in g.plan_now()['tiles'] if t['pos'] == pos), None)
        if tile:
            meta = next((x for x in g.data['specialTiles'] if x['id'] == tile['type']), None)
            if meta:
                pol = 'demerit' if tile['type'] in ('tax', 'thorns') else 'merit'
                parts.append(f"{meta['name']}({meta.get('effect', '')})")
        if s.get('v6'):
            import loot_skills
            drop = next((d for d in (loot_skills.drops_view(g) or ()) if d['pos'] == pos and not d['consumed']), None)
            if drop:
                pol = pol or 'merit'
                parts.append(f"드롭 {drop['name']}")
        guard = next((b for b in s.get('guards', ()) if b['hp'] > 0 and b['pos'] == pos), None)
        if guard:
            pol = 'demerit'
            arm = (guard.get('v6') or {}).get('armor', 0)
            atk = g.stats(guard)['attack']
            parts.append(f"{guard['name']} HP{guard['hp']}/공{atk}" + (f"/갑{arm}" if arm else ''))
        focus = getattr(self, 'gm_focus', None)
        if focus and focus.get('pos') == pos and focus.get('until', 0) > time.monotonic():
            parts.append(f"GM:{focus.get('detail', focus.get('title', ''))}")
        tag = '[디메리트]' if pol == 'demerit' else '[메리트]' if pol == 'merit' else '[칸]'
        return f"{tag} {self.label_pos(pos)} · " + (' · '.join(parts) if parts else '일반 칸')

    def v6_bet_pick(self, pos):
        """보드 칸을 누르면 길잡이 목표로 정하고 칸 효과 요약을 알린다. 같은 칸을 다시 누르면 해제한다."""
        ui = self.v6_ui
        ui['bet_target'] = None if ui['bet_target'] == pos else pos
        ui['bet_cache'] = None
        if ui['bet_target'] is not None:
            self.v6_ui['trait_open'] = False
            self.inspected_tile = None
            self.announce(self.tile_summary_line(pos))

    def v6_bet_preview(self):
        """목표 칸의 조작 전/후 적중률·비용·잔액(units_v6.bet_preview). 패·상태가 바뀔 때만 다시 센다."""
        import units_v6
        ui, s = self.v6_ui, self.game.state
        target = ui['bet_target']
        if target is None or not self.v6_on():
            return None
        mode = ui['bet_mode']
        key = (s['revision'], target, mode)
        cache = ui['bet_cache']
        if not cache or cache[0] != key:
            cache = ui['bet_cache'] = (key, units_v6.bet_preview(self.game, target, mode))
        return cache[1]

    def v6_bet_confirm(self):
        import units_v6
        target = self.v6_ui['bet_target']
        result = units_v6.bet_target_tile(self.game, target, self.v6_ui['bet_mode'])
        if result.get('ok'):
            cost = '무료(점지)' if result['free'] else f"-{result['cost']}점"
            self.announce(f"길잡이 · {self.label_pos(target)} · {'예상 ' if result['estimated'] else ''}적중 {round(result['after'] * 100)}% · {cost}")
            self.sfx('coin-gain-s')
            self.v6_ui.update(bet_target=None, bet_cache=None, bet_mode='all')
            self.inspected_tile = None
        else:
            self.v6_fail(result)

    def compact_shop(self):
        g, s = self.game, self.game.state
        panel = self.play_pane
        min_deck = g.rules['minDeckSize']
        equip_cost = g.price(g.data['economy'].get('equipDeckCost', 1))
        remove_cost = g.price(g.data['economy']['removeStickCost'])
        remove_reroll_cost = g.price(g.data['economy'].get('removeRerollCost', 2))
        if panel:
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
            # 규칙 v5 정리: 옛 강화(실패·파괴)는 폐지했으므로 보관 상태만 보여 준다.
            self.text(140, 546, ('출전 중' if equipped else '보관 중') + f" · #{uid} · {g.sticks[item['type']]['effect']}", GOLD, small=True, max_w=1000)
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
                self.lines(rx + 16, 636, f"보유 {len(s['templates'])}→{len(s['templates'])+1}마리\n업기 시 윷 배율 ×1.5", color=INK, max_w=224, line_h=22, small=True)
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

        kinds = {'stick': '윷', 'deckTrait': '덱 특성', 'pieceTrait': '말 특성', 'charm': '부적'}
        sprite_keys = {'deckTrait': 'deck', 'pieceTrait': 'pawn', 'charm': 'fortune'}
        for slot, offer in enumerate(s['shop'][:3]):
            x = 76 + slot * 392
            product = g.product(offer)
            enabled, reason, where, note, cost = self._shop_offer_status(offer)
            hot = x <= self.mouse[0] <= x + 342 and 396 <= self.mouse[1] <= 741
            self.draw_frame9('ui-shelf-card.png', x - 20, 380, 382, 384)
            kind = offer['kind']
            icon = self.coin_art(product) if kind == 'stick' else sprite_keys[kind]
            self.sprite_frame(icon, 'front' if kind == 'stick' else 'idle', x + 171, 651, 96)
            self.text(x + 26, 712, kinds[kind], MUTED, bold=True)
            self.text_right(x + 316, 712, f"{cost}냥", GOLD if enabled else MUTED, big=True)
            self.text(x + 26, 577, product['name'], INK, big=True, max_w=290)
            self.lines(x + 26, 538, product['effect'], color=INK, max_w=290, line_h=22)
            if hot:
                self.text(x + 26, 469, reason if reason else where, CORAL if reason else GREEN, small=True, max_w=290)
                self.text_center(640, 375, note, MUTED, max_w=1030)
            elif reason:
                self.text(x + 26, 469, reason, MUTED, small=True, max_w=290)
            cb = (lambda i=slot: target(i)) if kind == 'pieceTrait' else (lambda i=slot: self.compact_buy(i))
            title = ('말 선택' if kind == 'pieceTrait' else '구매') + f" [{slot+1}]"
            self.button(x + 26, 410, 290, 44, title, cb, enabled)
        e = g.data['economy']
        reroll_cost = e['rerollBase'] + s['rerolls'] * e['rerollStep']
        self.button(96, 307, 226, 46, '덱 편집', lambda: self.pane('shop-tree'))
        self.button(342, 307, 290, 46, f"상품 다시 뽑기 · {reroll_cost}냥",
                    self.reroll, s['coins'] >= reroll_cost)
        next_index = g.next_round_index()
        next_label = '다음 라운드 선택'
        if next_index is not None:
            next_row = g.rounds[next_index]
            if next_row['act'] != g.row['act']:
                next_label = f"{next_row['act']}막 라운드 선택"
            elif next_row['act'] == 1:
                next_label = f"{next_row['id']} 라운드 선택"
        label, callback, enabled = self.shop_exit_action(next_label)
        self.button(884, 307, 294, 46, label + (' [Space]' if enabled else ''), callback, enabled, primary=True)

    def draw_notice(self, message, left):
        lift = int(10 * max(0, (left - 2.39) / .21)) if not self.reduced else 0
        wrapped = self._wrap_lines(message, 512, bold=True)
        height = max(48, 24 + 24 * len(wrapped))
        nx = (W - 560) // 2
        ny = 620 - lift - height
        border = CORAL if '잡힘' in message else GREEN
        self.panel_box(nx, ny, 560, height, (22, 44, 40), border, (64, 118, 96))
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
            header = f"전투 승리 · {bv['enemy_name']} 격파!" if fx['win'] else '잡힘! 출발로'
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
            self.text_center(640, 548, f"칸 결과 +{delta}" if fx['win'] else '잡힘! 출발로', GOLD if fx['win'] else RED, big=True)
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

    def visible_hand_probability(self, info, hand_id):
        if 'display_probs' not in info:
            info['display_probs'] = self.game.display_distribution()
        return info['display_probs'].get(hand_id, 0.0)

    def draw_slot_machine(self):
        g, s = self.game, self.game.state
        prob_info = self.vm.hand_probabilities(g)
        self.vm.flame_thresholds(g)
        phase = s['phase']
        capacity = g.rules['sticksPerToss']
        is_prob_view = phase in ('SELECT', 'RETHROW') and not self.throw_until and not self.action
        if s.get('pending') and s['pending'].get('hand'):
            self.slot_hand_id = s['pending']['hand']['id']
        elif phase == 'RETHROW' and len(s.get('rolled', [])) == capacity:
            self.slot_hand_id = g.hand_for(s['rolled'], s['roll_faces'])['id']
        elif self.slot_hand_id == 'backdo':
            self.slot_hand_id = 'do'
        pv = self.vm.score_preview(g, self.slot_hand_id)
        fx = self.action_fx
        live_val = fx.get('value') if fx else None
        move_val = self.hover_path.get('value') if (phase == 'MOVE' and self.hover_path) else None
        active_val = live_val or move_val
        show_mult = active_val['yut_mult'] if active_val else pv['yut_mult']
        show_hands = active_val['hands'] if active_val else pv['hands']
        show_cell = active_val['cell_value'] if active_val else pv['cell_value']
        show_label = active_val['cell_label'] if active_val else pv['cell_label']
        show_gain = active_val['gain'] if active_val else pv['gain']
        # 왼쪽 사이드바: 라운드 -> 점수/목표 -> [윷 배율] x [칸 결과] + 적용 족보 칩 -> 윷 슬롯 -> 자원 -> 확률
        self.box(14, 282, 304, 608, (20, 25, 37))
        self.box(14, 282, 304, 608, EDGE, False)
        kind = g.row.get('type', 'normal')
        accent = RED if kind == 'boss' else GOLD if kind == 'elite' else GREEN
        self.box(14, 820, 304, 70, (30, 37, 52))
        self.box(14, 820, 6, 70, accent)
        self.text(30, 868, g.row['id'], accent, big=True)
        cycle = s.get('demo_cycle', 0)
        if cycle:
            self.text_right(306, 836, f"무한 {cycle}회차", CORAL, bold=True, small=True, max_w=110)
        self.text(92, 868, g.row.get('mapName', '윷판'), INK, bold=True, max_w=150)
        reward = g.row.get('baseReward')
        self.text(30, 836, f"목표 {s['target']:,}점", GOLD, bold=True, max_w=170)
        if reward is not None:
            self.text_right(306, 868, f"+{reward}냥", GOLD, small=True, max_w=60)
        settled = s.get('score', 0)
        target = max(1, s.get('target', 1))
        event = self.score_event()
        self.text(26, 794, f"{settled:,}", INK, hero=True, max_w=176)
        self.text(26 + min(176, self._text_size(f"{settled:,}", hero=True)[0]) + 8, 788, f"/ {target:,}", MUTED, bold=True)
        if event:
            age = (time.monotonic() - event['start']) / .6
            pop_col = RED if event['delta'] < 0 else GREEN
            lift = round(age * 14)
            self.text_right(306, 804 + lift, f"{event['delta']:+,}", pop_col, big=True)
        self.box(26, 768, 280, 5, (12, 18, 26))
        if settled:
            self.box(26, 768, max(2, round(280 * min(1, settled / target))), 5, GREEN)
        group = g.active()
        if group:
            health = sum(s['pieces'][i]['hp'] for i in group['ids'])
            full = sum(g.stats(s['pieces'][i])['maxHp'] for i in group['ids'])
            efx = self.action_fx or {}
            if not self.reduced and efx.get('type') == 'strike' and efx.get('side') == 'enemy' and efx['id'] == group['id']:
                health = round(efx['before'] + (efx['after'] - efx['before']) * self.effect_progress())
            if health < full:
                ratio = max(0.0, min(1.0, health / max(1, full)))
                self.box(214, 826, 98, 22, (70, 24, 30) if ratio <= .5 else (40, 34, 30))
                self.text_center(263, 837, f"HP {health}/{full}", RED if ratio <= .5 else GOLD, bold=True, small=True, max_w=94)
        # 두 상자: "윷 배율" × "칸 결과"
        bx, by, bw, bh = 24, 666, 126, 82
        rx, ry, rw, rh = 182, 666, 126, 82
        self.rounded_box(bx, by, bw, bh, 8, (24, 54, 82))
        self.box(bx, by, bw, bh, BLUE, False)
        self.text_center(bx + bw / 2, by + bh - 16, '윷 배율', BLUE, bold=True, small=True)
        self.text_center(bx + bw / 2, by + 32, f"×{show_mult:g}", (255, 255, 255), hero=True, max_w=bw - 12)
        self.text_center(166, by + bh / 2 - 4, '×', INK, big=True)
        cell_bg = (74, 30, 34) if show_cell < 0 else (68, 52, 24)
        cell_bd = RED if show_cell < 0 else GOLD
        self.rounded_box(rx, ry, rw, rh, 8, cell_bg)
        self.box(rx, ry, rw, rh, cell_bd, False)
        self.text_center(rx + rw / 2, ry + rh - 16, '칸 결과', cell_bd, bold=True, small=True)
        cell_txt = f"{show_cell:+d}" if show_cell < 0 else f"{show_cell:,}"
        self.text_center(rx + rw / 2, ry + 32, cell_txt, (255, 255, 255), hero=True, max_w=rw - 12)
        # 적용된 윷 족보 짧은 칩 목록
        cx, cy = 24, 632
        for entry in show_hands:
            lbl = f"{entry['name']} ×{entry['mult']:g}"
            tw, _ = self._text_size(lbl, small=True)
            pw = min(138, max(58, tw + 14))
            if cx + pw > 310:
                cx = 24
                cy -= 26
            if cy < 598:
                break
            self.box(cx, cy, pw, 22, (28, 42, 60))
            self.box(cx, cy, pw, 22, BLUE, False)
            self.text_in_box(cx, cy, pw, 22, lbl, INK, small=True, pad=4)
            cx += pw + 6
        # 결과 한 줄
        self.box(24, 558, 284, 28, (12, 18, 26))
        self.text(34, 572, show_label, MUTED, small=True, max_w=150)
        gain_col = GREEN if show_gain > 0 else RED if show_gain < 0 else MUTED
        self.text_right(300, 572, f"{show_gain:+,}점", gain_col, bold=True, max_w=120)
        # 선택/투척 윷 4칸 + 숫자 족보 확률 보너스
        rolled, roll_faces, locked = s.get('rolled', []), s.get('roll_faces', []), s.get('locked', [])
        filled = len(rolled)
        count = len(s['selected'])
        for i in range(capacity):
            x = 60 + i * 64
            uid = rolled[i] if i < filled else s['selected'][i - filled] if i < filled + count else None
            if uid is None:
                self.box(x - 12, 514, 24, 2, EDGE)
                continue
            coin = g.sticks[g.item(uid)['type']]
            face = 'back' if i < filled and roll_faces[i] == 'back' else 'front'
            self.sprite_frame(self.coin_art(coin), face, x, 524, 34)
            is_lk = i < len(locked) and locked[i]
            self.text_center(x + 20, 514, str(coin['rank'] or 'J'), GOLD if is_lk else (INK if i < filled else BLUE), small=True)
            if is_lk:
                self.box(x - 16, 504, 32, 3, GOLD)
        cb = pv.get('combo')
        if cb and pv.get('prob_bonus', 0) > 0:
            self.text_center(166, 486, f"{cb['name']} · 앞면 +{round(pv['prob_bonus'] * 100)}%p", GOLD, bold=True, small=True, max_w=284)
        tosses, swaps = s.get('tosses'), s.get('swaps')
        for x0, label, value, low in ((24, '투척', tosses, isinstance(tosses, int) and tosses <= 2),
                                      (124, '교체', swaps, False)):
            self.box(x0, 420, 92, 50, (30, 37, 52))
            self.text_center(x0 + 46, 456, label, MUTED, small=True)
            self.text_center(x0 + 46, 434, '-' if value is None else str(value), CORAL if low else INK, big=True)
        self.box(224, 420, 84, 50, (40, 34, 22))
        self.text_center(266, 456, '소지금', MUTED, small=True)
        self.text_center(266, 434, f"{s.get('coins', 0)}냥", GOLD, big=True, max_w=80)
        if phase == 'MOVE' and s.get('pending') and not live_val:
            hand = s['pending']['hand']
            mv = '뒤 1칸' if hand['move'] < 0 else f"{hand['move']}칸"
            self.box(24, 300, 284, 100, (38, 32, 17))
            self.box(24, 300, 4, 100, GOLD)
            self.text_center(166, 366, f"{hand['name']} · {mv}", (255, 238, 176), big=True, max_w=270)
            self.text_center(166, 328, '도착 칸 선택', INK, small=True, max_w=270)
            return
        if not is_prob_view:
            return
        hands = [h for h in g.data['hands'] if not h.get('markedOnly')]
        for idx, h in enumerate(hands):
            x = 26 + idx * 56
            chance = self.visible_hand_probability(prob_info, h['id'])
            active = h['id'] == self.slot_hand_id or (self.slot_hand_id == 'backdo' and h['id'] == 'do')
            self.text_center(x + 26, 366, h['name'], BLUE if active else INK, bold=True)
            self.text_center(x + 26, 340, self._fmt_prob(chance), BLUE if active else MUTED, small=True, max_w=52)
            self.box(x + 6, 322, 40, 3, EDGE)
            if chance:
                self.box(x + 6, 322, max(2, chance * 40), 3, BLUE if active else MUTED)
            if phase == 'SELECT':
                self.buttons.append((x, 314, 52, 66, lambda hid=h['id']: setattr(self, 'slot_hand_id', hid)))

    def draw_box_flames(self, x, y, w, h, flame_h, ramp, t, seed):
        """점수 상자를 감싸는 불꽃: 윗변은 상자 뒤에서 솟고, 좌우 옆면에도 작게 붙는다."""
        self.draw_rising_flames(x - 10, y + h - 14, w + 20, flame_h + 10, ramp, t, seed)
        strip = self.load_ui_asset('flame-strip-red.png' if ramp is FLAME_RED else 'flame-strip-blue.png')
        if strip is None or not hasattr(strip, 'clip_composite_draw'):
            return
        fw, fh = strip.w // 4, strip.h
        side = max(10, round(flame_h * .42))
        for k, (rad, cx) in enumerate(((math.pi / 2, x - side / 2 + 8), (-math.pi / 2, x + w + side / 2 - 8))):
            frame = 0 if self.reduced else int((t * 9 + seed + 1.5 + k) % 4)
            strip.clip_composite_draw(frame * fw, 0, fw, fh, rad, '', round(cx), round(y + h / 2 + 4), h + 10, side)

    def draw_rising_flames(self, x, base_y, width, max_h, ramp, t, seed, trim=0):
        """상자 윗변에서 솟는 불꽃. Meshy 불꽃 시트(가로 4프레임)가 있으면 그것을 쓴다."""
        if max_h <= 0:
            return
        strip = self.load_ui_asset('flame-strip-red.png' if ramp is FLAME_RED else 'flame-strip-blue.png')
        if strip is not None and hasattr(strip, 'clip_draw'):
            fw, fh = strip.w // 4, strip.h
            frame = 0 if self.reduced else int((t * 9 + seed) % 4)
            dh = max(8, round(max_h * 1.25))
            cut = round(fh * trim)  # 앞쪽 불꽃은 시트 바닥선을 잘라 상자 위에서 띠가 보이지 않게 한다
            strip.clip_draw(frame * fw, cut, fw, fh - cut, round(x + width / 2), round(base_y + dh / 2), round(width), dh)
            return
        if self.reduced:
            t = 0.0
        col = 4
        n = max(1, int(width // col))
        tongues = max(3, int(width // 30))
        heights = [max_h * .30 * math.sin(math.pi * (i + .5) / n) ** .35 * (.9 + .1 * math.sin(t * 9 + i)) for i in range(n)]
        for k in range(tongues):
            ph = seed * 1.7 + k * 2.39
            center = (k + .5) / tongues * n + math.sin(t * 2.6 + ph) * 1.6
            half = n / tongues * (1.05 + .15 * math.sin(t * 3.3 + ph * 1.3))
            edge = math.sin(math.pi * (k + .5) / tongues) ** .5
            peak = max_h * edge * (.78 + .22 * math.sin(t * 6.1 + ph) + .10 * math.sin(t * 10.7 + ph * 2.1))
            for i in range(n):
                d = abs(i + .5 - center) / max(.1, half)
                if d < 1:
                    heights[i] = max(heights[i], peak * (1 - d) ** .8)
        for i, hv in enumerate(heights):
            h = int(hv) // 4 * 4
            if h <= 0:
                continue
            cx = x + i * col
            for lh, color in ((h + 4, ramp[0]), (h, ramp[1]), (int(h * .62) // 4 * 4, ramp[2]), (int(h * .32) // 4 * 4, ramp[3])):
                if lh > 0:
                    self.box(cx, base_y, col, lh, color)
        if not self.reduced:
            for k in range(3):
                ph = seed * 5.1 + k * 3.7
                life = (t * .9 + k / 3 + seed * .13) % 1.0
                sx = x + (math.sin(ph) * .5 + .5) * width + math.sin(t * 4 + ph) * 6
                sy = base_y + max_h * (.55 + life * .9)
                self.box(round(sx / 4) * 4, round(sy / 4) * 4, 4, 4, ramp[2] if life < .6 else ramp[1])

    def render_compact(self, now):
        g, s = self.game, self.game.state
        phase = s['phase']
        if phase in ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE', 'RESOLVE', 'COMBAT'):
            if self.deck_reveal_started is None:
                self.compact_hand(now)
            self.draw_slot_machine()
            layers = visible_layers(snapshot_layers(g, self.hover_path, fast=True), self.layers)
            self.draw_board(layers)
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
        elif phase == 'DEMO_END':
            self.draw_demo_end()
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
        self._v2_frame_active = False
        if self.compact or self.game.state['phase'] == 'COMBAT' or (self.action_fx or {}).get('combat_result'):
            from ui_v2 import render as render_v2
            if render_v2(self, time.monotonic()):
                return
        self.loot_buttons = []
        self.buttons = []; self.card_hitboxes = []; self.hover_path = None; self.overlay_buttons = []
        self.p.clear_canvas()
        phase = self.game.state['phase']
        bg_asset = ('ui-bg-title.png' if self.splash in ('title', 'deck')
                    else 'ui-bg-round.png' if phase in ('ROUND', 'TRAIT')
                    else 'ui-bg-shop.png' if phase == 'SHOP'
                    else 'ui-bg-main.png')
        if not self.draw_ui_img(bg_asset, 0, 0, W, H):
            self.box(0, 0, W, H, NAVY)
        else:  # 장식이 많은 배경은 어둡게 눌러 UI보다 뒤로 물린다
            from pico2d import pico2d as canvas
            canvas.SDL_SetRenderDrawBlendMode(canvas.renderer, canvas.SDL_BLENDMODE_BLEND)
            try:
                self.p.draw_rectangle(0, 0, W, H, 10, 13, 22, 196, filled=True)
            finally:
                canvas.SDL_SetRenderDrawBlendMode(canvas.renderer, canvas.SDL_BLENDMODE_NONE)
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
        if self.compact or self.game.state['phase'] == 'COMBAT':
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
                bool(getattr(self, 'loot_buttons', None)), self.v6_ui['tab'],
                self.deck_reveal_started, self.inspect_coin, self.action_fx['type'] if self.action_fx else None)
        if self.inspect_coin is not None:
            self.coin_detail()
        if view != self.focus_view:
            self.key_focus = None
            self.focus_view = view
        focus_list = self.loot_buttons if getattr(self, 'loot_buttons', None) else self.buttons
        if self.key_focus is not None and self.key_focus < len(focus_list):
            x, y, w, h, _ = focus_list[self.key_focus]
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
        if not self.splash and self.inventory_open and key == p.SDLK_ESCAPE:
            self.inventory_open = False
            self.key_focus = None
            return
        if not self.splash and self.inspected_tile is not None and key == p.SDLK_ESCAPE:
            self.inspected_tile = None
            return
        if not self.splash and (state.get('v6') or {}).get('pending_loot'):
            choices = getattr(self, 'loot_buttons', ())
            if key == p.SDLK_TAB and choices:
                self.key_focus = 0 if self.key_focus is None else (self.key_focus + 1) % len(choices)
            elif confirm and self.key_focus is not None and self.key_focus < len(choices):
                self.activate(choices[self.key_focus][4])
            return
        if (state['phase'] == 'SHOP' and state.get('v6') and self.v6_ui['tab'] != 'goods'
                and index is not None and not self.splash):
            return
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
            if key == p.SDLK_ESCAPE and self.deck_summary_open:
                self.deck_summary_open = False
            elif confirm:
                self.activate(self.enter_and_draw)
            return
        if not self.splash and not self.action and not self.throw_until and state['phase'] in ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE', 'COMBAT'):
            if key == getattr(p, 'SDLK_j', ord('j')):
                if self.play_pane == 'hands':
                    self.pane(self.help_return)
                else:
                    self.open_hands_help(self.play_pane)
                return
            if key in (getattr(p, 'SDLK_h', ord('h')), getattr(p, 'SDLK_g', ord('g'))):
                self.toggle_recommendations()
                return
        if fx and fx.get('combat_result'):
            return
        if not self.splash and state['phase'] == 'COMBAT' and not self.play_pane and not self.action:
            if key == p.SDLK_ESCAPE:
                self.key_focus = None
                for uid in list(state['selected']):
                    game.select(uid)
            elif index is not None:
                # 예전 손패 트레이는 모든 패를 한 화면에 보여 주므로 1~8은 앞 8장에 바로 대응한다.
                if index < len(state['hand']):
                    self.activate(lambda: self.compact_pick(state['hand'][index]))
            elif key == p.SDLK_TAB and self.buttons:
                self.key_focus = 0 if self.key_focus is None else (self.key_focus + 1) % len(self.buttons)
            elif confirm and self.key_focus is not None and self.key_focus < len(self.buttons):
                self.activate(self.buttons[self.key_focus][4])
            elif key in (ord('a'), ord('d')) or (confirm and self.key_focus is None):
                if 1 <= len(state['selected']) <= 4:
                    self.activate(lambda: self.combat_action('defend' if key == ord('d') else 'attack'))
            return
        round_picker = state['phase'] == 'ROUND'
        risk_popup = state['phase'] == 'TRAIT' and state['select_rounds']
        if (self.compact or round_picker or risk_popup or state['phase'] == 'COMBAT') and not self.splash:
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
            if round_picker and index is not None:
                available = [card for card in game.round_cards() if card['available']]
                if available:
                    if index < len(available):
                        self.activate(lambda: self.choose_round(available[index]['index']))
                    return
            if state['phase'] == 'SHOP' and not self.play_pane and confirm and self.key_focus is None:
                # 상점은 Enter·Space 한 번으로 닫히지 않는다. 출구는 클릭 또는 Tab 선택 후 Enter.
                self.announce('상점에서 계속 준비하세요. 출구는 클릭 또는 Tab 선택 후 Enter로 실행합니다.')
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
            if (state['phase'] == 'RETHROW' and not self.play_pane and not self.action and not self.throw_until):
                if index is not None and index < len(state.get('rolled', [])):
                    self.activate(lambda idx=index: self.toggle_lock(idx))
                    return
                if key == p.SDLK_RETURN and self.key_focus is None:
                    self.activate(self.confirm_toss)
                    return
                if key in (p.SDLK_SPACE, getattr(p, 'SDLK_r', ord('r'))) and self.key_focus is None:
                    if game.can_rethrow():
                        self.activate(self.rethrow)
                    else:
                        self.activate(self.confirm_toss)
                    return
            if (state['phase'] == 'SELECT' and not self.play_pane and not self.action and not self.throw_until):
                if index is not None:
                    if index < len(state['hand']):
                        self.activate(lambda: self.compact_pick(state['hand'][index]))
                    return
                picked_opts = self.picked_options()
                if key == getattr(p, 'SDLK_r', ord('r')):
                    if 'reroll' in picked_opts:
                        self.activate(lambda: self.picked_action('reroll'))
                    elif state['selected'] and state['swaps'] and not state.get('rolled'):
                        self.activate(self.compact_swap)
                    return
                if key == getattr(p, 'SDLK_o', ord('o')):
                    # O: 하나씩 던지기(코인 도박).
                    self.activate(self.toss_one_by_one)
                    return
                if key == p.SDLK_RETURN and self.key_focus is None and picked_opts:
                    # Enter: 들어 올린 패를 슬롯에 넣거나 뺀다.
                    kind = next((k for k in ('select', 'unselect') if k in picked_opts), None)
                    if kind:
                        self.activate(lambda k=kind: self.picked_action(k))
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
            elif phase == 'RETHROW':
                if index is not None and index < len(state.get('rolled', [])):
                    self.toggle_lock(index)
                elif key == p.SDLK_r:
                    self.rethrow()
                elif confirm:
                    self.confirm_toss()
            elif phase == 'SELECT' and index is not None and index < len(state['hand']):
                self.compact_pick(state['hand'][index])
            elif key == p.SDLK_r:
                game.swap()
            elif confirm:
                self.primary()

    def run(self):
        import pico2d as p
        self.p = p; p.open_canvas(W, H, sync=False)
        self.sound.start_bgm()
        import sdl2
        sdl2.SDL_SetHint(b'SDL_RENDER_SCALE_QUALITY', b'0')  # 픽셀 아트는 보간 없이 확대해 또렷하게
        try:
            pixel = None if self.font_path else self.find_pixel_font()
            if pixel:
                # 갈무리(SIL OFL 1.1) 픽셀 글꼴은 설계 크기의 정수배에서만 또렷하다.
                # 18 → Galmuri9 ×2(18), 20 → Galmuri11 ×2(22), 32 → ×3(33), 40 → ×4(44), 로고 76 → ×7(77).
                self.small = p.load_font(pixel['9'], 18)
                self.font = p.load_font(pixel['11'], 22)
                self.bold = p.load_font(pixel['11b'], 22)
                self.large = p.load_font(pixel['11b'], 33)
                self.hero = p.load_font(pixel['11b'], 44)
                self.wordmark = p.load_font(pixel['11b'], 77)
            else:
                reg_path, bold_path = self.find_font()
                self.small = p.load_font(bold_path, 18)
                self.font = p.load_font(reg_path, 20)
                self.bold = p.load_font(bold_path, 20)
                self.large = p.load_font(bold_path, 32)
                self.hero = p.load_font(bold_path, 40)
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
                    elif event.type == p.SDL_MOUSEBUTTONDOWN and event.button == 3:
                        if not self.splash and self.inspect_coin is None and not self.action and not self.throw_until and not self.play_pane:
                            mx, my = event.x, H - 1 - event.y
                            card = next((c for c in reversed(self.card_hitboxes)
                                         if c[0] <= mx <= c[0] + c[2] and c[1] <= my <= c[1] + c[3]), None)
                            if card:
                                self.card_click = None
                                input_used = True
                                self.open_coin_detail(card[4])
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
                            over = next((b for b in self.overlay_buttons
                                         if b[0] <= mx <= b[0] + b[2] and b[1] <= my <= b[1] + b[3]), None)
                            if over and not input_used:
                                input_used = True
                                self.sfx('button-select')
                                self.activate(over[4])
                                continue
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
                                self.sfx('button-select')
                                self.activate(hit[4])
                            elif self.inspect_coin is not None:
                                input_used = True
                            elif self.edit and not self.splash:
                                nearest = min(self.game.board['nodes'], key=lambda n: math.dist(self.xy(n['id']), self.mouse))
                                hit_edit = max(24, round(28 * self._board_tile_scale(self.game.board['nodes'])))
                                if math.dist(self.xy(nearest['id']), self.mouse) <= hit_edit:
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
