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
        g.finish_turn(False)
        self.assertNotEqual(g.state['phase'], 'DEMO_END')


if __name__ == '__main__':
    unittest.main()
