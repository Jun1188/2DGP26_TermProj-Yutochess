"""Screen-independent flow checks without SDL or a game window."""
from types import SimpleNamespace
from unittest.mock import Mock
import unittest

from app import App


class _Keys(SimpleNamespace):
    def __getattr__(self, name):
        return -1


class ScreenFlowTests(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.app.splash = None
        self.app.p = _Keys(SDLK_RETURN=13, SDLK_SPACE=32, SDLK_ESCAPE=27, SDLK_TAB=9, SDLK_m=109, SDLK_r=114)
        self.drawn = []
        def text(x, y, value, *args, **kwargs):
            self.drawn.append((x, y, str(value)))
        for name in ('text', 'text_center', 'text_right'):
            setattr(self.app, name, text)
        self.app.text_in_box = lambda x, y, w, h, value, *a, **k: text(x, y, value)
        self.app._text_size = lambda value, *a, **k: (len(str(value)) * 9, 18)
        for name in ('box', 'panel_box', 'sprite_frame'):
            setattr(self.app, name, Mock())
        self.app.draw_ui_img = Mock(return_value=True)
        self.app.game.start(prepare=True, select_rounds=True)

    def clear_round(self, index):
        g = self.app.game
        self.assertTrue(g.choose_round(index))
        self.assertTrue(g.set_risk('standard'))
        self.assertTrue(g.start_round())
        g.state['score'] = g.state['target']
        g.finish_turn(False)
        self.assertEqual(g.state['phase'], 'REWARD')

    def test_act_one_rewards_open_shop_before_each_next_round(self):
        g = self.app.game
        for index, round_id in enumerate(('1-1', '1-2', '1-3')):
            self.assertEqual(g.row['id'], round_id)
            self.clear_round(index)
            self.app.primary()
            if round_id == '1-3':
                break
            self.assertEqual(g.state['phase'], 'SHOP')
            self.app.shop_exit_action('다음 라운드')[1]()
            self.assertEqual(g.state['phase'], 'ROUND')
        self.assertEqual(g.state['phase'], 'DEMO_END')  # 데모는 1-3에서 끝난다

    def test_unfocused_confirm_never_exits_shop(self):
        self.clear_round(0)
        self.app.primary()
        self.app.key_focus = None
        for key in (13, 32, 13, 32):
            self.app.handle_key(key)
            self.assertEqual(self.app.game.state['phase'], 'SHOP')

    def test_hud_draws_before_round_starts(self):
        # 라운드 시작 전(투척·교체 값이 없는 상태)에도 HUD가 예외 없이 그려져야 한다.
        state = self.app.game.state
        for key in ('tosses', 'swaps'):
            state.pop(key, None)
        for phase in ('ROUND', 'TRAIT', 'PREP', 'SHOP'):
            state['phase'] = phase
            self.app.metrics()


if __name__ == '__main__':
    unittest.main()
