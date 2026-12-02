"""실제 한글 TTF·SDL dummy 렌더러의 글자 영역 검사. 사용자 실행용."""
import unittest

from capture_screens import boot, p
from layout import SCREEN
from ui_review_scenes import traces


class LayoutOverlapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = boot()
        try:
            cls.frames = traces(app)
        finally:
            p.close_canvas()

    def test_review_scenes_have_live_trace(self):
        self.assertGreaterEqual(len(self.frames), 13)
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
                    with self.subTest(screen=name, left=left['text'], right=right['text']):
                        self.assertFalse(left['rect'].overlaps(right['rect']))

    def test_visual_line_budget(self):
        for name, trace in self.frames:
            ys = sorted({round(t['rect'].cy) for t in trace['texts']})
            lines = []
            for y in ys:
                if not lines or y - lines[-1] > 12:
                    lines.append(y)
            limit = 12 if trace['screen'] in ('DRAW', 'REVEAL', 'SELECT', 'RETHROW', 'MOVE', 'RESOLVE') else 18
            with self.subTest(screen=name):
                self.assertLessEqual(len(lines), limit)
