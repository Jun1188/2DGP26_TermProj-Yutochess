"""실제 한글 TTF·SDL dummy 렌더러의 글자 영역 검사. 사용자 실행용."""
import unittest

from capture_screens import boot, p
from layout import SCREEN, PLAY, BATTLE, NOTICE, BOARD_STEP, Rect, board_geometry
from app import App
from types import SimpleNamespace
from ui_review_scenes import traces


def text_layer(text):
    # 소지품·GM·상점 자세히·튜토리얼 대사 창은 배경 화면을 덮는다. 같은 레이어 안에서 충돌을 찾는다.
    return text['region'] if text['region'] in ('inventory', 'gm', 'shop-detail', 'tutorial') else 'base'


class LayoutOverlapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = boot()
        try:
            cls.frames = traces(app)
        finally:
            p.close_canvas()

    def test_review_scenes_have_live_trace(self):
        names = {name for name, _ in self.frames}
        self.assertTrue({'08a-play-card-menu', '08d-reroll-out', '08e-reroll-in', '08f-inventory',
                         '08i-gm-overlay', '08j-multi-pick', '10-play-rethrow', '11a-play-move-preview',
                         '11f-combat-choose', '14a-shop-item'} <= names)
        for name, trace in self.frames:
            with self.subTest(screen=name):
                self.assertIsNotNone(trace, 'v2 경로에서 빠진 화면')

    def test_text_stays_in_screen_and_assigned_region(self):
        for name, trace in self.frames:
            for text in trace['texts']:
                with self.subTest(screen=name, text=text['text']):
                    self.assertGreaterEqual(text['size'], 18)
                    self.assertLessEqual(text['rect'].w, text['max_w'])
                    self.assertTrue(SCREEN.contains(text['rect']))
                    self.assertTrue(trace['regions'][text['region']].contains(text['rect']))

    def test_text_does_not_overlap_other_text(self):
        for name, trace in self.frames:
            texts = trace['texts']
            for index, left in enumerate(texts):
                for right in texts[index + 1:]:
                    if text_layer(left) != text_layer(right):
                        continue
                    with self.subTest(screen=name, left=left['text'], right=right['text']):
                        self.assertFalse(left['rect'].overlaps(right['rect']))

    def test_visual_line_budget(self):
        for name, trace in self.frames:
            ys = sorted({round(t['rect'].cy) for t in trace['texts'] if text_layer(t) == 'base'})
            lines = []
            for y in ys:
                if not lines or y - lines[-1] > 12:
                    lines.append(y)
            limit = 12 if trace['screen'] in (
                'DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE', 'RESOLVE', 'COMBAT', 'SHOP'
            ) else 18
            with self.subTest(screen=name):
                self.assertLessEqual(len(lines), limit)


    def test_hand_asset_geometry_and_role_overlap_exceptions(self):
        seen_roles = set()
        for name, trace in self.frames:
            if 'hand' not in trace['regions']:
                continue
            assets = [e for e in trace['elements'] if e['region'] == 'hand']
            with self.subTest(screen=name):
                self.assertEqual(trace['regions']['hand'], Rect(24, 16, 1232, 256))
                deck = [e['rect'] for e in assets if e.get('role') == 'deck']
                self.assertEqual(deck, [Rect(46, 90, 94, 130)])
                for asset in assets:
                    seen_roles.add(asset.get('role'))
                    self.assertTrue(PLAY['hand'].contains(asset['rect']))
                    if asset.get('role') in ('hand-tray', 'deal-flight'):
                        self.assertEqual(asset['rect'], PLAY['hand'])
                cards = [e['rect'] for e in assets if e.get('role') == 'card']
                for i, card in enumerate(cards):
                    self.assertFalse(card.overlaps(deck[0]))
                    self.assertFalse(card.overlaps(NOTICE))
                    self.assertFalse(card.overlaps(PLAY['action']))
                    self.assertTrue(all(not card.overlaps(other) for other in cards[i + 1:]))
                for button in trace['buttons']:
                    if button['region'] == 'hand' and button['text'].startswith('패 '):
                        self.assertIn(button['rect'], cards)
                if name == '08b-play-select-last-card':
                    self.assertEqual(len(cards), 8)
                    # 덱 뒷면 비율 88×122 카드 8장을 가운데 정렬: 시작 320, 간격 96.
                    # 2026-12-07: 슬롯에 넣은 패는 들지 않으므로 마지막 카드도 기본 높이 74에 있다.
                    self.assertEqual(cards[-1], Rect(992, 74, 88, 122))
                if name == '08c-play-two-rows':
                    self.assertEqual(len(cards), 16)
        self.assertTrue({'hand-tray', 'deck', 'deal-flight', 'card'} <= seen_roles)

    def test_picked_card_uses_fixed_control_panel_buttons(self):
        # 패를 누르면 집기만 하고, 조작 패널의 [선택][리롤][확정]이 행동을 맡는다(패 위 작은 버튼 없음).
        for name, labels, enabled in (
            ('08a-play-card-menu', ('선택', '리롤', '확정'), (True, True, False)),
            ('08h-gm-sealed-menu', ('봉인', '리롤', '확정'), (False, None, False)),
            # 다시 던지기 단계의 패 클릭은 바로 잠금/풀기를 바꾸므로 집은 패가 없다.
            ('10a-play-unlock-menu', ('선택', '리롤', '확정'), (False, False, True)),
            ('08j-multi-pick', ('선택', '리롤', '확정'), (None, True, False)),
        ):
            trace = dict(self.frames)[name]
            buttons = [b for b in trace['buttons'] if b['region'] == 'controls']
            lever, = [b['rect'] for b in trace['buttons'] if b['region'] == 'tray']
            with self.subTest(screen=name):
                self.assertFalse([b for b in trace['buttons'] if b['region'] == 'hand' and b['rect'].h == 27])
                self.assertEqual(tuple(b['text'].split()[0] for b in buttons), labels)
                if name == '08j-multi-pick':
                    self.assertEqual(buttons[0]['text'], '선택 3')
                self.assertEqual(tuple(None if want is None else b['enabled'] for b, want in zip(buttons, enabled)),
                                 enabled)
                self.assertEqual([b['rect'] for b in buttons], [Rect(792 + i * 127, 300, 114, 51) for i in range(3)])
                self.assertTrue(all(PLAY['tray'].contains(b['rect']) and not b['rect'].overlaps(lever)
                                    for b in buttons))

    def test_slot_rethrow_and_combat_geometry(self):
        frames = dict(self.frames)
        for name in ('10-play-rethrow', '10b-play-rethrow-ready', '11e-combat-rethrow', '11f-combat-choose'):
            trace = frames[name]
            v5 = [e['rect'] for e in trace['elements']
                  if e.get('name') in ('v5-ctrl-reel-front-o.png', 'v5-ctrl-reel-back-x.png')]
            v4 = [e['rect'] for e in trace['elements']
                  if e.get('name') in ('v4-slot-front-o.png', 'v4-slot-back-x.png')]
            reels = v5 or v4
            lever, = [b['rect'] for b in trace['buttons'] if b['region'] == 'tray']
            with self.subTest(screen=name):
                self.assertEqual(reels, [Rect(792 + i * 94, 380, 84, 120) for i in range(4)] if v5 else
                                 [Rect(802 + i * 94, 392, 63, 96) for i in range(4)])
                self.assertEqual(lever, Rect(1172, 296, 72, 228))
                self.assertTrue(all(PLAY['tray'].contains(r) and not r.overlaps(lever) for r in reels))
                # O/X는 card-v5 면 표시 그림이 있으면 그림, 없으면 글자로 그린다.
                faces = [t for t in trace['texts'] if t['role'] == 'card-face']
                arts = [e for e in trace['elements'] if e.get('role') == 'card-face']
                self.assertEqual(len(faces) + len(arts), 4)
                self.assertTrue(all(t['text'] in ('O', 'X') for t in faces))
                self.assertTrue(all(e['name'] in ('card-v5-face-o.png', 'card-v5-face-x.png') for e in arts))
        trace = frames['11f-combat-choose']
        hearts = [e['rect'] for e in trace['elements'] if e.get('name') == 'icon-heart.png']
        self.assertEqual(hearts, [Rect(bar.x, bar.y + 26, 36, 36)
                                  for bar in (BATTLE['player_hp'], BATTLE['enemy_hp'])])
        # 체력 숫자는 하트 오른쪽(x+44), 막대 위 y+44 줄에 둔다.
        hp_texts = [t['rect'] for t in trace['texts'] if t['region'] == 'board'
                    and t['text'].replace('/', '').isdigit() and '/' in t['text']]
        self.assertEqual([r.x for r in hp_texts], [bar.x + 44 for bar in (BATTLE['player_hp'], BATTLE['enemy_hp'])])
        for rect, bar in zip(hp_texts, (BATTLE['player_hp'], BATTLE['enemy_hp'])):
            self.assertLessEqual(abs(rect.cy - (bar.y + 44)), 1)
        for label, rect in (('공격', BATTLE['attack']), ('방어', BATTLE['defend'])):
            self.assertIn(rect, [b['rect'] for b in trace['buttons'] if b['text'] == label])

    def test_inventory_and_gm_overlay_regions(self):
        frames = dict(self.frames)
        inventory = frames['08f-inventory']
        panel = inventory['regions']['inventory']
        slots = [e['rect'] for e in inventory['elements'] if e.get('name') == 'v4-inventory-slot.png']
        self.assertEqual(slots, [Rect(panel.x + 22 + i * 72, panel.y + 52, 68, 68) for i in range(6)])
        buttons = [b['rect'] for b in inventory['buttons'] if b['region'] == 'inventory']
        close, *items = buttons
        self.assertEqual(items, slots[:3])
        self.assertTrue(panel.contains(close))
        self.assertTrue(all(panel.contains(slot) and not slot.overlaps(close) for slot in slots))
        gm = frames['08i-gm-overlay']
        speech, = [e['rect'] for e in gm['elements'] if e.get('name') == 'gm-v4-speech-bubble.png']
        lines = [t['rect'] for t in gm['texts'] if t['role'] == 'gm-line']
        self.assertTrue(lines)
        self.assertTrue(all(speech.contains(line) for line in lines))
        notice = frames['08g-gm-interference']
        icon, = [e['rect'] for e in notice['elements']
                 if e['region'] == 'notice' and e.get('name') in ('gm-v7-icon.png', 'gm-v6-icon.png', 'gm-v5-icon.png', 'gm-icon.png')]
        self.assertEqual((icon.w, icon.h), (32, 32))
        self.assertTrue(notice['regions']['notice'].contains(icon))

    def test_move_destinations_and_preview_stay_on_board(self):
        frames = dict(self.frames)
        draw_pieces = [e['rect'] for e in frames['06-play-draw']['elements']
                       if e['region'] == 'board' and e.get('name') == 'piece-a.png']
        self.assertEqual(draw_pieces, [Rect(48, 324, 48, 48)])
        self.assertTrue(PLAY['board'].contains(draw_pieces[0]))
        trace = frames['11a-play-move-preview']
        buttons = [b for b in trace['buttons'] if b['region'] == 'board']
        self.assertGreaterEqual(len(buttons), 2)
        for i, b in enumerate(buttons):
            self.assertTrue(PLAY['board'].contains(b['rect']))
            self.assertTrue(all(not b['rect'].overlaps(other['rect']) for other in buttons[i + 1:]))
        preview = [e for e in trace['elements']
                   if e.get('name', '').startswith(('map-v5-preview-', 'map-v4-preview-'))]
        self.assertTrue(preview)
        self.assertTrue(all(PLAY['board'].contains(e['rect']) for e in preview))

    def test_draw_flight_uses_tray_summary(self):
        trace = dict(self.frames)['06b-play-deal-flight']
        flights = [e for e in trace['elements'] if e.get('role') == 'deal-flight']
        self.assertEqual([(e['region'], e['rect']) for e in flights], [('hand', PLAY['hand'])])
        # 실제 회전 카드 외접 영역은 이 trace에 기록되지 않는다.

    def test_action_row_geometry(self):
        for name, trace in self.frames:
            buttons = [b['rect'] for b in trace['buttons'] if b['region'] == 'action']
            if not buttons:
                continue
            with self.subTest(screen=name):
                area = PLAY['action']
                left = round(area.cx - (len(buttons) * 194 + (len(buttons) - 1) * 12) / 2)
                self.assertEqual(buttons, [Rect(left + i * 206, 20, 194, 40)
                                          for i in range(len(buttons))])
                self.assertTrue(all(area.contains(r) for r in buttons))
                self.assertTrue(all(not r.overlaps(NOTICE) for r in buttons))

    def test_slot_cards_stay_down_and_only_picked_cards_lift(self):
        # 2026-12-07 버그: 슬롯에 넣은 4장과 집은 패가 모두 들려 5장 넘게 올라가 보였다. 들린 패는 집은 패뿐이다.
        frames = dict(self.frames)
        for name, lifted in (('09-play-selected', 0), ('08j-multi-pick', 3)):
            cards = [e['rect'] for e in frames[name]['elements']
                     if e['region'] == 'hand' and e.get('role') == 'card']
            base = min(r.y for r in cards)
            with self.subTest(screen=name):
                self.assertEqual(sum(1 for r in cards if r.y > base), lifted)

    def test_card_lift_and_tags_clear_notice_and_actions(self):
        # hand_cards의 꼬리표는 trace 밖이다. 두 줄의 아랫줄 꼬리표 겹침은 캡처에서 확인한다.
        for count in (8, 16):
            for selected in (False, True):
                app = SimpleNamespace(game=SimpleNamespace(state={'hand': list(range(count))}))
                layout = list(App.hand_layout(app))
                # 세로 카드(덱 뒷면 비율)는 한 줄에 11장까지 둔다.
                if count == 16:
                    self.assertEqual(layout[0][3] - (layout[11][3] + layout[11][5]), 10)
                for _, _, _, _, w, h in layout:
                    self.assertLess(abs(w / h - 94 / 130), .02)
                for i, _, x, y, w, h in layout:
                    lift = (12 if count == 8 else 6) if selected else 0
                    card = Rect(x, y + lift, w, h)
                    tag = Rect(card.x - 2, card.y + card.h - 1, card.w + 4, 22)
                    with self.subTest(count=count, selected=selected, card=i):
                        self.assertFalse(tag.overlaps(NOTICE))
                        self.assertFalse(tag.overlaps(PLAY['action']))
                        if count == 16 and i >= 11:
                            self.assertLess(card.y + card.h, layout[i - 11][3])

    def test_board_cells_fit_inside_border_frame(self):
        # 2026-12-07 버그: 맵 테두리(map-v4-border, 원본 24px × 3 = 72px 두께) 안쪽보다 칸 격자가 커서
        # 맨 위·아래 줄 칸이 테두리에 가렸다. 6×6 칸(36px)과 관문·완주 칸이 모두 테두리 안쪽에 있어야 한다.
        border = 72
        area = PLAY['board']
        inner = Rect(area.x + border, area.y + border, area.w - 2 * border, area.h - 2 * border)
        nodes = [{'id': f'{x},{y}', 'x': x, 'y': y} for x in range(6) for y in range(6)]
        points, _ = board_geometry({'nodes': nodes})
        for key, (x, y) in points.items():
            with self.subTest(cell=key):
                self.assertTrue(inner.contains(Rect(x - 18, y - 18, 36, 36)))

    def test_board_geometry_matches_compact_area(self):
        points, geometry = board_geometry({'nodes': [{'id': '0', 'x': 0, 'y': 0},
                                                    {'id': '25', 'x': 5, 'y': 5}]})
        self.assertEqual(PLAY['board'], Rect(16, 284, 744, 600))
        self.assertEqual(BOARD_STEP, 80)  # 2026-12-07: 테두리 72px 안쪽에 칸이 들어가게 92 → 80
        self.assertEqual(geometry, (188, 784, 0, 0, 80, 80))
        self.assertEqual(points, {'0': (188, 784), '25': (588, 384),
                                  'G': (548, 424), 'END': (508, 424)})
