"""주 행동·버튼·필수 정보·큰 빈 직사각형 검사. 사용자 실행용."""
import re
import unittest

from capture_screens import boot, p
from ui_review_scenes import base_scene, traces


def largest_empty_fraction(region, elements):
    # 12px 셀의 히스토그램에서 가장 큰 빈 직사각형을 찾는다.
    cols, rows = max(1, region.w // 12), max(1, region.h // 12)
    heights = [0] * cols
    largest = 0
    for row in range(rows):
        y = region.y + (row + .5) * region.h / rows
        for col in range(cols):
            x = region.x + (col + .5) * region.w / cols
            occupied = any(e['rect'].x <= x <= e['rect'].x + e['rect'].w and
                           e['rect'].y <= y <= e['rect'].y + e['rect'].h for e in elements)
            heights[col] = 0 if occupied else heights[col] + 1
        stack = []
        for col in range(cols + 1):
            height = heights[col] if col < cols else 0
            start = col
            while stack and stack[-1][1] > height:
                left, previous = stack.pop()
                largest = max(largest, previous * (col - left))
                start = left
            if height and (not stack or stack[-1][1] < height):
                stack.append((start, height))
    return largest / (cols * rows)


class UXHeuristicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = boot()
        try:
            cls.frames = traces(app)
        finally:
            p.close_canvas()

    def test_buttons_are_readable_and_reachable(self):
        for name, trace in self.frames:
            for button in trace['buttons']:
                with self.subTest(screen=name, text=button['text']):
                    region, label = button['region'], button['text']
                    minimum = 44
                    if region == 'hand':
                        minimum = 44 if label.startswith(('패 ', '덱 ')) else 27
                    elif region == 'action' or (region == 'board' and label.startswith('도착 ')):
                        minimum = 40
                    elif region == 'inventory' and label == '닫기':
                        minimum = 36
                    self.assertGreaterEqual(button['rect'].h, minimum)
                    self.assertTrue(button['text'].strip())
                    self.assertIsNone(re.search(r'\[(?:Space|Enter|Esc|Tab|[A-Z0-9])\]', label, re.I))

    def test_primary_action_matches_click_stage(self):
        no_primary = {'deck', 'TRAIT', 'REVEAL', 'SELECT', 'MOVE', 'RESOLVE', 'COMBAT'}
        overrides = {
            '05-deck-reveal': ['덱 뽑기'],
            # 2026-12-07: 부분 슬롯(1~3칸)만 채워도 레버로 바로 던질 수 있으므로 레버가 주 행동이 된다.
            '08b-play-select-last-card': ['레버'],
            '08c-play-two-rows': ['레버'],
            '09-play-selected': ['레버'],
            '09a-selected-ignite': ['레버'],
            '09b-selected-burn': ['레버'],
            '10a-play-unlock-menu': ['레버', '확정'],
            '10b-play-rethrow-ready': ['레버', '확정'],
            '11c-combat-selected': ['레버'],
            '11h-combat-partial-roll': ['레버'],
            '11d-combat-lever-ready': ['레버'],
            '11g-combat-draw': ['덱 뽑기'],  # 전투 차례 시작: 덱을 눌러 패를 채운다(2026-12-07)
            '11e-combat-rethrow': ['확정'],
            '11f-combat-choose': ['공격'],
        }
        for scene, trace in self.frames:
            name = base_scene(scene)  # 튜토리얼 같은 파생 장면은 기준 장면의 기대값을 쓴다.
            primary = [b for b in trace['buttons'] if b['primary']]
            labels = [b['text'] for b in primary]
            with self.subTest(screen=scene):
                self.assertTrue(all(b['enabled'] for b in primary))
                if name in overrides:
                    self.assertEqual(labels, overrides[name])
                elif name == '11a-play-move-preview':
                    self.assertEqual(len(primary), 1)
                    self.assertTrue(labels[0].startswith('도착 '))
                else:
                    self.assertEqual(len(primary), int(trace['screen'] not in no_primary))

    def test_play_uses_deck_lever_and_action_row(self):
        for name, trace in self.frames:
            if 'action' not in trace['regions']:
                continue
            row = [b['text'] for b in trace['buttons'] if b['region'] == 'action']
            # 2026-12-07: 넣기·리롤·던지기·확정은 조작 패널(선택·리롤·확정 버튼과 레버)에만 둔다.
            # 행동 줄에 같은 기능이 다시 생기면 실패한다.
            prefix = ['출전 덱 보기'] if name == '05-deck-reveal' else []
            panel_words = ('넣기', '빼기', '리롤', '던지기', '하나씩', '확정', '봉인')
            self.assertFalse([label for label in row if any(word in label for word in panel_words)], name)
            with self.subTest(screen=name):
                self.assertEqual(row[:-1], prefix + ['족보', '추천 켜짐'])
                self.assertTrue(row[-1].startswith('소지품 '))
        frames = dict(self.frames)
        for name in ('05-deck-reveal', '06-play-draw', '17-infinite-play'):
            draw = frames[name]
            self.assertTrue(any(b['region'] == 'hand' and b['text'] == '덱 뽑기' and b['enabled']
                                for b in draw['buttons']))
        for name, enabled in (('08-play-select', False), ('09-play-selected', True),
                              ('10-play-rethrow', False), ('10b-play-rethrow-ready', True)):
            lever, = [b for b in frames[name]['buttons'] if b['region'] == 'tray']
            with self.subTest(screen=name):
                self.assertEqual(lever['enabled'], enabled)

    def test_v4_assets_make_state_visible(self):
        frames = dict(self.frames)
        def assets(name):
            return {e['name'] for e in frames[name]['elements'] if 'name' in e}

        rethrow = assets('10-play-rethrow')
        self.assertIn('v4-icon-lock.png', rethrow)
        self.assertTrue({'v5-ctrl-reel-locked.png', 'v4-slot-locked.png'} & rethrow)
        self.assertIn('v4-icon-unlock.png', assets('10b-play-rethrow-ready'))
        self.assertIn('v4-item-potion-shop.png', assets('14a-shop-item'))
        self.assertTrue({'gm-v7-talk.png', 'gm-v6-talk.png', 'gm-v5-talk.png', 'gm-v4-talk.png'} & assets('08i-gm-overlay'))
        interference = frames['08g-gm-interference']
        notice = ' '.join(t['text'] for t in interference['texts'] if t['region'] == 'notice')
        for status in ('페어 금지', '패 봉인', '-15%p'):
            self.assertIn(status, notice)
        self.assertIn('lock-seal.png', assets('08g-gm-interference'))
        # 점수 상자: 왼쪽 빨강 cell=A(배율), 오른쪽 파랑 yut=B. v5x 불꽃이 있으면 v5x를 쓴다.
        burn = frames['12-score-burn']
        values = {t['role']: t['text'] for t in burn['texts'] if t['role'] in ('cell-value', 'yut-value')}
        self.assertEqual(values, {'cell-value': '×2.5', 'yut-value': '120'})
        flame = 'v5x' if 'scoremorph-v5x-cell-burn-t2.png' in assets('12-score-burn') else 'v5'
        self.assertTrue({f'scoremorph-{flame}-cell-burn-t2.png', f'scoremorph-{flame}-yut-burn-t2.png'}
                        <= assets('12-score-burn'))
        for name, stage in (('09a-selected-ignite', 'ignite'), ('09b-selected-burn', 'burn')):
            with self.subTest(screen=name):
                self.assertTrue(any(asset.startswith(f'scoremorph-{flame}-cell-{stage}-t') for asset in assets(name)))
        move = assets('11a-play-move-preview')
        for color in ('a', 'b'):
            self.assertTrue(any(asset.startswith((f'map-v5-arrow-{color}-', f'map-v4-arrow-{color}-')) for asset in move))
            self.assertTrue({f'map-v5-destination-{color}.png', f'map-v4-destination-{color}.png'} & move)

    def test_required_information(self):
        for name, trace in self.frames:
            roles = {t['role'] for t in trace['texts']}
            screen = trace['screen']
            required = set()
            if screen in ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE', 'RESOLVE', 'COMBAT'):
                required = {'score-target', 'yut-value', 'cell-value', 'tosses'}
                if screen == 'COMBAT':
                    required.update(('combat-intent', 'combat-preview'))
            elif screen == 'ROUND':
                required = {'target', 'reward'}
            elif screen == 'SHOP':
                # 2026-12-07: 카드에는 짧은 소개만, 구매 후 안내(application)는 [자세히]를 펼친 14b에서 본다.
                required = {'price', 'balance', 'shop-intro'}
                if name == '14b-shop-detail':
                    required.update(('shop-detail', 'application'))
            elif screen == 'REWARD':
                required = {'reward', 'balance'}
            elif screen == 'DEMO_END':
                required = {'balance'}
                self.assertEqual(len(trace['buttons']), 2)
            with self.subTest(screen=name):
                self.assertTrue(required <= roles)

    def test_combat_actions_require_confirmed_roll(self):
        for name, trace in self.frames:
            if trace['screen'] != 'COMBAT':
                continue
            with self.subTest(screen=name):
                buttons = trace['buttons']
                attack = next(b for b in buttons if b['text'] == '공격')
                defend = next(b for b in buttons if b['text'] == '방어')
                ready = base_scene(name) == '11f-combat-choose'  # 파생 장면은 기준 장면 기대값
                self.assertEqual((attack['enabled'], attack['primary']), (ready, ready))
                self.assertEqual((defend['enabled'], defend['primary']), (ready, False))
                preview = next(t['text'] for t in trace['texts'] if t['role'] == 'combat-preview')
                if base_scene(name) in ('11e-combat-rethrow', '11f-combat-choose'):
                    self.assertRegex(preview, r'\(\d+ \+ \d+\) × \(.*\)( ÷ \d+)? = 공격 \d+ · 방어 \d+')
                elif base_scene(name) == '11g-combat-draw':
                    self.assertIn('덱', preview)
                else:
                    self.assertIn('레버', preview)

    def test_no_large_empty_region(self):
        backgrounds = {'hud-column.png', 'sidebar.png', 'panel.png', 'demo-end-panel.png',
                       'frame-round.png', 'frame-risk.png', 'frame-shop.png', 'banner-info.png',
                       'banner-alert.png', 'battle-panel.png'}
        for name, trace in self.frames:
            for key, region in trace['regions'].items():
                if key in ('screen', 'hud', 'menu-head', 'title'):
                    continue
                elements = [e for e in trace['elements'] if e['region'] == key and e.get('name') not in backgrounds
                            and e.get('role') not in ('hand-tray', 'deal-flight')]
                # 덮는 창(상점 자세히)이 놓인 자리는 아래 영역에서도 차 있는 것으로 센다.
                elements += [dict(rect=rect) for over, rect in trace['regions'].items()
                             if over == 'shop-detail' and over != key and region.contains(rect)]
                with self.subTest(screen=name, region=key):
                    self.assertTrue(elements)
                    if key in ('hand', 'board', 'inventory', 'gm', 'shop-detail', 'tutorial'):
                        # 맵 통로, 덱과 손패 사이, 빈 소지품 칸, 말풍선·상점 자세히 창 여백은 영역별 검사를 사용한다.
                        continue
                    self.assertLessEqual(largest_empty_fraction(region, elements), .4)


    def test_shop_cards_show_intro_without_ellipsis(self):
        # 2026-12-07: 상점 카드 첫 화면(이름·소개·가격·이유·버튼)은 줄임표 없이 다 보여야 한다. 전문은 [자세히]에서 본다.
        for name, trace in self.frames:
            if trace['screen'] != 'SHOP':
                continue
            for text in trace['texts']:
                if text['region'] == 'shop-detail':
                    continue
                with self.subTest(screen=name, text=text['text']):
                    self.assertFalse(text['text'].endswith(('..', '…')))

    def test_no_text_is_clipped_with_ellipsis_in_any_scene(self):
        # 2026-12-07 일괄 검사: 모든 검토 장면(파생 포함)에서 글자가 줄임표로 잘리면 실패한다.
        # View.text가 trace에 clipped·full을 남긴다. 상세 보기도 예외 없이 다 보여야 한다.
        clipped = [(name, t['region'], t['max_w'], t['full'])
                   for name, trace in self.frames for t in trace['texts'] if t.get('clipped')]
        self.assertEqual(clipped, [])

    def test_tutorial_spotlight_holds_card_tags_without_overlapping(self):
        # 패를 밝힐 때 추천·족보 꼬리표(카드 위 22px)까지 구멍 안에 들고, 다른 구멍·대사 창과 겹치지 않는다.
        for name, trace in self.frames:
            holes = trace.get('spotlight') or []
            if not name[3:].startswith('-tutorial-') or not holes:
                continue
            cards = [e['rect'] for e in trace['elements'] if e.get('role') == 'card']
            with self.subTest(screen=name):
                for i, hole in enumerate(holes):
                    self.assertFalse(hole.overlaps(trace['regions']['tutorial']))
                    for other in holes[i + 1:]:
                        self.assertFalse(hole.overlaps(other))
                card_holes = [h for h in holes if any(h.contains(c) for c in cards)] if cards else []
                for hole in card_holes:
                    # trace의 카드 영역은 들림이 이미 반영돼 있다. 꼬리표 22px까지 담아야 한다.
                    top = max(c.y + c.h for c in cards if hole.contains(c))
                    self.assertGreaterEqual(hole.y + hole.h, top + 22)

    def test_tutorial_box_never_covers_spotlight(self):
        # 2026-12-07: 1라운드 튜토리얼 대사 창은 대사가 가리키는 조작 위치(밝힌 구멍)를 가리지 않는다.
        tutorial = [(name, trace) for name, trace in self.frames if name[3:].startswith('-tutorial-')]
        self.assertEqual(len(tutorial), 9)  # 2026-12-07 전투 덱 뽑기 안내 추가
        for name, trace in tutorial:
            with self.subTest(screen=name):
                box = trace['regions']['tutorial']
                holes = trace.get('spotlight') or []
                self.assertTrue(holes)
                self.assertTrue(all(not box.overlaps(hole) for hole in holes))
                lines = [t['text'] for t in trace['texts'] if t['role'] == 'tutorial-line']
                self.assertEqual(len(lines), 2)
                # 대사·제목·버튼 글자 모두 줄임표 없이 다 보여야 한다(2026-12-07 '안내..' 잘림).
                drawn = [t['text'] for t in trace['texts'] if t['region'] == 'tutorial']
                self.assertFalse([t for t in drawn if t.endswith(('..', '…'))])
                self.assertIn('안내 끄기', drawn)
                labels = [b['text'] for b in trace['buttons'] if b['region'] == 'tutorial']
                self.assertEqual(labels, ['건너뛰기', '안내 끄기'])

    def test_move_destinations_draw_above_enemies(self):
        # 2026-12-07: 적이 선 칸으로 갈 때 도착 표시가 적 그림에 가려 어디를 누를지 몰랐다. 도착 표시는 적·말 그림보다 뒤에 그린다.
        for name in ('11-play-move', '11a-play-move-preview'):
            elements = [e.get('name', '') for e in dict(self.frames)[name]['elements']]
            figures = [i for i, n in enumerate(elements) if n.startswith(('enemy-', 'piece-'))]
            marks = [i for i, n in enumerate(elements) if 'destination' in n]
            with self.subTest(screen=name):
                self.assertTrue(figures and marks)
                self.assertLess(max(figures), min(marks))

    def test_button_labels_are_bold(self):
        for name, trace in self.frames:
            for button in trace['buttons']:
                region, label = button['region'], button['text']
                if (region == 'tray' or (region == 'hand' and button['rect'].h != 27)
                        or (region == 'board' and label.startswith('도착 '))
                        or (region == 'inventory' and label != '닫기')):
                    continue  # 그림 클릭 영역은 버튼 안의 별도 라벨을 그리지 않는다.
                labels = [t for t in trace['texts'] if t['region'] == button['region']
                          and button['rect'].contains(t['rect'])]
                with self.subTest(screen=name, button=button['text']):
                    self.assertTrue(labels)
                    self.assertTrue(all(t['bold'] for t in labels))
