"""flow_bt 진행·모달·입력 정규화 Behavior Tree 단위·불변식 테스트(2026-12-12)."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from app import App
import flow_bt


class _Keys(SimpleNamespace):
    pass


class FlowBtTests(unittest.TestCase):
    def setUp(self):
        a = self.app = App()
        a.splash = None
        a.reduced = True
        a.sound.enabled = False
        a.p = _Keys(SDLK_RETURN=13, SDLK_SPACE=32, SDLK_ESCAPE=27, SDLK_TAB=9)
        a.game.v6 = True
        a.game.start(101, prepare=True, select_rounds=True)
        a.choose_round(0)
        a.choose_risk('standard')
        a.continue_round()
        a.game.draw_hand()
        a.game.reveal_hand()

    def test_bt_primitives_selector_and_sequence(self):
        log = []
        tree = flow_bt.Selector(
            'root',
            flow_bt.Sequence('fail_branch',
                             flow_bt.Condition('false', lambda bb: False),
                             flow_bt.Action('never', lambda bb: log.append('never'))),
            flow_bt.Sequence('ok_branch',
                             flow_bt.Condition('true', lambda bb: True),
                             flow_bt.Action('hit', lambda bb: log.append('hit'))),
            flow_bt.Action('later', lambda bb: log.append('later')),
        )
        bb = {'trace': []}
        self.assertEqual(tree.tick(bb), flow_bt.SUCCESS)
        self.assertEqual(log, ['hit'])
        self.assertEqual(bb['trace'], ['hit'])

    def test_modal_tree_priority_and_top_down_close(self):
        a, g = self.app, self.app.game
        a.inspected_tile = '3'
        a.v6_ui['bet_target'] = '4'
        a.v6_ui['trait_open'] = True
        a.inventory_open = True
        a.action_fx = dict(type='master', line='예고')
        a.gm_voice = dict(kind='announce', line='예고', start=0.0, spoken=0)
        g.state['v6']['pending_loot'] = dict(skill='thorn_strike', name='가시')

        self.assertEqual(flow_bt.active_modal(a), 'pending_loot')
        g.state['v6']['pending_loot'] = None
        self.assertEqual(flow_bt.active_modal(a), 'gm_overlay')
        a.gm_voice = None
        self.assertEqual(flow_bt.active_modal(a), 'inventory')

        # Escape/close_top_modal은 최상단 모달부터 하나씩만 닫는다.
        self.assertTrue(flow_bt.close_top_modal(a))
        self.assertFalse(a.inventory_open)
        self.assertEqual(flow_bt.active_modal(a), 'trait_detail')
        self.assertTrue(flow_bt.close_top_modal(a))
        self.assertEqual(flow_bt.active_modal(a), 'guide_preview')
        self.assertTrue(flow_bt.close_top_modal(a))
        self.assertEqual(flow_bt.active_modal(a), 'tile_inspector')
        self.assertTrue(flow_bt.close_top_modal(a))
        self.assertEqual(flow_bt.active_modal(a), 'none')

    def test_board_input_tree_invariants(self):
        a, g = self.app, self.app.game
        # SELECT + 길잡이 가능
        res = flow_bt.evaluate(a)
        self.assertEqual(res['board_mode'], 'bet_pick')
        self.assertTrue(res['hand_selecting'])

        # 일부만 던진 SELECT(rolled 비어 있지 않음): 여전히 hand_selecting=True
        g.select(g.state['hand'][0])
        g.toss()
        self.assertEqual(g.state['phase'], 'SELECT')
        self.assertEqual(len(g.state['rolled']), 1)
        res_part = flow_bt.evaluate(a)
        self.assertTrue(res_part['hand_selecting'])

        # RETHROW: board_mode='inspect', hand_selecting=False
        for uid in g.state['hand'][:3]:
            g.select(uid)
        g.toss()
        self.assertEqual(g.state['phase'], 'RETHROW')
        res_re = flow_bt.evaluate(a)
        self.assertEqual(res_re['board_mode'], 'inspect')
        self.assertFalse(res_re['hand_selecting'])

        # MOVE: board_mode='move_routes', hand_selecting=False (칸 조사 금지)
        g.confirm_toss()
        self.assertEqual(g.state['phase'], 'MOVE')
        res_mv = flow_bt.evaluate(a)
        self.assertEqual(res_mv['board_mode'], 'move_routes')
        self.assertFalse(res_mv['hand_selecting'])

        # 모달(inventory) 열림: modal_block
        a.inventory_open = True
        res_inv = flow_bt.evaluate(a)
        self.assertEqual(res_inv['board_mode'], 'modal_block')
        self.assertFalse(res_inv['hand_selecting'])
        a.inventory_open = False

        # 바쁨(throw_until): locked
        a.throw_until = 999.0
        res_lock = flow_bt.evaluate(a)
        self.assertEqual(res_lock['board_mode'], 'locked')
        self.assertFalse(res_lock['hand_selecting'])

    def test_modal_key_dispatch_isolates_pending_loot_and_workshop(self):
        a, g = self.app, self.app.game
        called = []
        a.loot_buttons = [(0, 0, 10, 10, lambda: called.append('loot'))]
        g.state['v6']['pending_loot'] = dict(skill='thorn_strike', name='가시')
        self.assertTrue(flow_bt.dispatch_modal_key(a, ord('1')))
        self.assertEqual(called, [])
        self.assertTrue(flow_bt.dispatch_modal_key(a, a.p.SDLK_TAB))
        self.assertTrue(flow_bt.dispatch_modal_key(a, a.p.SDLK_RETURN))
        self.assertEqual(called, ['loot'])

        g.state['v6']['pending_loot'] = None
        g.state['phase'] = 'SHOP'
        a.v6_ui['tab'] = 'units'
        self.assertTrue(flow_bt.dispatch_modal_key(a, ord('1')))
        a.v6_ui['tab'] = 'goods'
        self.assertFalse(flow_bt.dispatch_modal_key(a, ord('1')))


if __name__ == '__main__':
    unittest.main()
