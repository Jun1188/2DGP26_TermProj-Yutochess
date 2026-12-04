"""데모 루프: 1-1 → 정산·상점 → 1-2 → 정산·상점 → 1-3 → 데모 종료(창 없이)."""
import unittest

from engine import Game


def clear_current(g):
    card = next(c for c in g.round_cards() if c.get('available', True))
    g.choose_round(card['index'])
    g.set_risk('standard')
    g.start_round()
    g.state['score'] = g.state['target']
    g.finish_turn(False)


class DemoLoopTests(unittest.TestCase):
    def setUp(self):
        self.g = Game(seed=7)
        self.g.start(prepare=True, select_rounds=True)

    def test_three_rounds_with_shops_end_in_demo_end(self):
        g = self.g
        visited = []
        for expected in ('1-1', '1-2', '1-3'):
            self.assertEqual(g.state['phase'], 'ROUND')
            clear_current(g)
            visited.append(g.row['id'])
            self.assertEqual(g.state['phase'], 'REWARD')
            coins = g.state['coins']
            g.claim_reward('shop')
            if expected != '1-3':
                self.assertEqual(g.state['phase'], 'SHOP')
                self.assertGreater(g.state['coins'], coins)
                g.advance_round()
        self.assertEqual(visited, ['1-1', '1-2', '1-3'])
        self.assertEqual(g.state['phase'], 'DEMO_END')
        self.assertEqual(g.state['demo_cycle'], 0)

    def test_losing_a_demo_round_is_tosses_exhausted_not_demo_end(self):
        g = self.g
        card = next(c for c in g.round_cards() if c.get('available', True))
        g.choose_round(card['index']); g.set_risk('standard'); g.start_round()
        g.state['tosses'] = 0
        g.state['score'] = 0
        g.active()['carry'] = g.state['target']
        g.finish_turn(False)
        self.assertEqual(g.state['phase'], 'LOSE')
        self.assertEqual(g.state['score'], 0)
        self.assertEqual(g.active()['carry'], g.state['target'])


    def test_continue_infinite_cycles_act_one_with_scaled_numbers(self):
        g = self.g
        base_target = None
        for expected in ('1-1', '1-2', '1-3'):
            card = next(c for c in g.round_cards() if c.get('available', True))
            g.choose_round(card['index'])
            if base_target is None:
                base_target = g.row['target']
            g.set_risk('standard'); g.start_round()
            g.state['score'] = g.state['target']; g.finish_turn(False)
            g.claim_reward('shop')
            if expected != '1-3':
                g.advance_round()
        self.assertEqual(g.state['phase'], 'DEMO_END')
        self.assertTrue(g.continue_infinite())
        self.assertEqual(g.state['demo_cycle'], 1)
        self.assertEqual(g.state['phase'], 'SHOP')
        g.advance_round()
        card = next(c for c in g.round_cards() if c.get('available', True))
        g.choose_round(card['index'])
        self.assertEqual(g.row['id'], '1-1')
        self.assertGreaterEqual(g.row['target'], round(base_target * 1.5) - 1)
        self.assertAlmostEqual(g.difficulty()['enemyHpScale'] / g.data['difficulty'].get('enemyHpScale', 1.0), 1.25, places=2)

    def test_infinite_cycle_increments_after_act_one(self):
        g = self.g
        g.state['demo_cycle'] = 1
        for expected in ('1-1', '1-2', '1-3'):
            card = next(c for c in g.round_cards() if c.get('available', True))
            g.choose_round(card['index']); g.set_risk('standard'); g.start_round()
            g.state['score'] = g.state['target']; g.finish_turn(False)
            g.claim_reward('shop')
            self.assertEqual(g.state['phase'], 'SHOP')
            g.advance_round()
        self.assertEqual(g.state['demo_cycle'], 2)
        card = next(c for c in g.round_cards() if c.get('available', True))
        g.choose_round(card['index'])
        self.assertEqual(g.row['id'], '1-1')


if __name__ == '__main__':
    unittest.main()
