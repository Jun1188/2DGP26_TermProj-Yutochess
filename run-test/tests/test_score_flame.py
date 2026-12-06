"""Pico2D 없이 점수 불꽃 프레임 경계를 검사한다. 사용자 실행용."""
import unittest
from unittest.mock import Mock

from app import App
from layout import morph_frame
from ui_v2 import View


class ScoreFlameTests(unittest.TestCase):
    def test_ignite_burn_settle_boundaries(self):
        for tier in (1, 2, 3):
            for elapsed, phase, frame in (
                (-.001, 'box', 0), (0, 'ignite', 0),
                (.375 - .000001, 'ignite', 5), (.375, 'burn', 0),
                (1.175 - .000001, 'burn', 7), (1.175, 'settle', 0),
                (1.55 - .000001, 'settle', 5), (1.55, 'box', 0),
                (2, 'box', 0),
            ):
                with self.subTest(tier=tier, elapsed=elapsed):
                    expected = phase if phase == 'box' else f'{phase}-t{tier}'
                    self.assertEqual(morph_frame(elapsed, 1.55, tier), (expected, frame))

    def test_live_duration_extension_keeps_burn_without_reigniting(self):
        # live 호출자가 한 루프씩 duration을 연장하며 start는 유지한다.
        for boundary, duration in ((1.175, 2.35), (1.975, 3.15), (2.775, 3.95)):
            for offset, frame in ((-.000001, 7), (0, 0), (.000001, 0)):
                with self.subTest(boundary=boundary, offset=offset):
                    self.assertEqual(morph_frame(boundary + offset, duration, 2),
                                     ('burn-t2', frame))
        self.assertEqual(morph_frame(1.3, 2.35, 2), morph_frame(1.3, 3.15, 2))

    def test_live_release_finishes_current_burn_loop_before_settle(self):
        # 1.3초에 live 해제: 두 번째 burn 끝(1.975) + settle(.375).
        duration = 2.35
        for elapsed, expected in (
            (1.3, ('burn-t3', 1)), (1.975 - .000001, ('burn-t3', 7)),
            (1.975, ('settle-t3', 0)), (2.35 - .000001, ('settle-t3', 5)),
            (2.35, ('box', 0)),
        ):
            with self.subTest(elapsed=elapsed):
                self.assertEqual(morph_frame(elapsed, duration, 3), expected)

    def test_reduced_motion_and_zero_duration_return_box(self):
        self.assertEqual(morph_frame(.5, 1.55, 3, reduced=True), ('box', 0))
        self.assertEqual(morph_frame(0, 0, 1), ('box', 0))

    def test_v5x_uses_eight_twelve_eight_frames_at_twelve_fps(self):
        options = dict(frames=(8, 12, 8), fps=(12, 12, 12))
        ignite_end = 8 / 12
        burn_end = ignite_end + 1
        duration = burn_end + 8 / 12
        for elapsed, expected in (
            (-.001, ('box', 0)), (0, ('ignite-t3', 0)),
            (ignite_end - .000001, ('ignite-t3', 7)), (ignite_end, ('burn-t3', 0)),
            (burn_end - .000001, ('burn-t3', 11)), (burn_end, ('settle-t3', 0)),
            (duration - .000001, ('settle-t3', 7)), (duration, ('box', 0)),
        ):
            with self.subTest(elapsed=elapsed):
                self.assertEqual(morph_frame(elapsed, duration, 3, **options), expected)
        self.assertEqual(morph_frame(1, duration, 3, reduced=True, **options), ('box', 0))

    def test_v5x_extended_burn_wraps_and_then_settles(self):
        options = dict(frames=(8, 12, 8), fps=(12, 12, 12))
        first_burn_end = 8 / 12 + 1
        second_burn_end = 8 / 12 + 2
        duration = second_burn_end + 8 / 12
        self.assertEqual(morph_frame(first_burn_end - .000001, duration, 2, **options), ('burn-t2', 11))
        self.assertEqual(morph_frame(first_burn_end + .000001, duration, 2, **options), ('burn-t2', 0))
        self.assertEqual(morph_frame(second_burn_end, duration, 2, **options), ('settle-t2', 0))

    def test_score_boxes_reignite_only_when_live_score_enters_a_higher_tier(self):
        for has_v5x in (True, False):
            with self.subTest(has_v5x=has_v5x):
                app = App()
                app.sound.enabled = False
                app.game.state.update(phase='SELECT', selected=[1])
                app._v2_score_value = (1.0, 0)
                prefix = 'scoremorph-v5x' if has_v5x else 'scoremorph-v5'
                ignite_count, burn_count = (8, 12) if has_v5x else (6, 8)
                for now, a_value, b_value, stage, tier in (
                    (1.0, 1.5, 90, 'ignite', 1),
                    (1.8, 1.8, 99, 'burn', 1),
                    (2.0, 2.0, 100, 'ignite', 2),
                    (2.8, 3.9, 299, 'burn', 2),
                    (3.0, 4.0, 300, 'ignite', 3),
                ):
                    view = View(app, now)
                    view.asset = Mock(return_value=has_v5x)
                    view.image = Mock(return_value=True)
                    view.digits = view.text = Mock()
                    view.bonus_box = Mock()  # 금색 보너스 상자는 불꽃 리소스와 따로 검사한다.
                    view.boxes({'a_value': a_value, 'b_value': b_value}, None)
                    count = ignite_count if stage == 'ignite' else burn_count
                    with self.subTest(a=a_value, b=b_value):
                        for kind, x, call in zip(('cell', 'yut'), (780, 972), view.image.call_args_list, strict=True):
                            self.assertEqual(call.args[:4], (f'{prefix}-{kind}-{stage}-t{tier}.png', x, 548, count))
                self.assertEqual(app._v2_score_value, (4.0, 300))
