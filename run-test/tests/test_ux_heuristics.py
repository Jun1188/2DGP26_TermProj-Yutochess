"""주 행동·버튼·필수 정보·큰 빈 직사각형 검사. 사용자 실행용."""
import re
import unittest

from capture_screens import boot, p
from ui_review_scenes import traces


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
                    self.assertGreaterEqual(button['rect'].h, 44)
                    self.assertTrue(button['text'].strip())
                    self.assertFalse(re.search(r'(?<!\[)(?:Space|Enter|Esc)(?!\])', button['text']))

    def test_one_enabled_primary_action(self):
        for name, trace in self.frames:
            if trace['screen'] == 'RESOLVE':
                continue  # 종료 시간이 정해진 연출에는 입력이 없다.
            with self.subTest(screen=name):
                self.assertEqual(sum(b['enabled'] and b['primary'] for b in trace['buttons']), 1)

    def test_required_information(self):
        for name, trace in self.frames:
            roles = {t['role'] for t in trace['texts']}
            screen = trace['screen']
            required = set()
            if screen in ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE', 'RESOLVE'):
                required = {'score-target', 'yut-value', 'cell-value', 'tosses'}
            elif screen == 'ROUND':
                required = {'target', 'reward'}
            elif screen == 'SHOP':
                required = {'price', 'balance', 'application'}
            elif screen == 'REWARD':
                required = {'reward', 'balance'}
            elif screen == 'DEMO_END':
                required = {'balance'}
                self.assertEqual(len(trace['buttons']), 2)
            with self.subTest(screen=name):
                self.assertTrue(required <= roles)

    def test_no_large_empty_region(self):
        backgrounds = {'hud-column.png', 'sidebar.png', 'panel.png', 'demo-end-panel.png',
                       'frame-round.png', 'frame-risk.png', 'frame-shop.png', 'banner-info.png', 'banner-alert.png'}
        for name, trace in self.frames:
            for key, region in trace['regions'].items():
                if key in ('screen', 'hud', 'menu-head', 'title'):
                    continue
                elements = [e for e in trace['elements'] if e['region'] == key and e.get('name') not in backgrounds]
                with self.subTest(screen=name, region=key):
                    self.assertTrue(elements)
                    self.assertLessEqual(largest_empty_fraction(region, elements), .4)
