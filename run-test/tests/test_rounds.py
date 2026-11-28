import unittest
from tests.helpers import scene
from engine import Game

class RoundTests(unittest.TestCase):
    def test_all_nine_rounds_have_correct_board_and_tile_counts(self):
        expected = [2, 3, 5, 3, 4, 6, 4, 5, 7]
        normal_size = len(Game().data['board']['routes']['outer'])
        grid_size = len(Game().data['gridBoard']['routes']['outer'])
        obstacle_layouts = set()
        for index, count in enumerate(expected):
            with self.subTest(round=index):
                g = scene('round:' + str(index))
                if index == 0:
                    self.assertFalse(g.is_grid)
                    self.assertEqual(len(g.board['routes']['outer']), normal_size)
                else:
                    self.assertTrue(g.is_grid)
                    self.assertEqual(len(g.board['routes']['outer']), grid_size)
                    obstacles = tuple(g.row['obstacles'])
                    self.assertTrue(obstacles)
                    obstacle_layouts.add(obstacles)
                    for plan in g.state['master']['plans']:
                        self.assertFalse({t['pos'] for t in plan['tiles']} & set(obstacles))
                for plan in g.state['master']['plans']: self.assertEqual(len(plan['tiles']), count)
                self.assertEqual(g.board['routes']['outer'][-3:], ['J', 'G', 'END'])
        self.assertEqual(len(obstacle_layouts), 8)

    def test_first_round_has_two_monsters_and_two_fixed_bosses(self):
        for risk in Game().data['riskChoices']:
            with self.subTest(risk=risk['id']):
                g = Game(); g.start(risk=risk['id'])
                self.assertEqual([unit['role'] for unit in g.state['guards']], ['shortcut', 'gate', 'monster', 'monster'])
                self.assertEqual([unit['pos'] for unit in g.state['guards'][2:]], ['1', '7'])

    def test_opening_decks_hold_one_joker_and_defer_marked_yut(self):
        for starter in Game().data['starterDecks']:
            with self.subTest(starter=starter['id']):
                g = Game()
                g.start(starter=starter['id'])
                g.draw_hand()
                s = g.state
                opening = [g.sticks[g.item(uid)['type']] for uid in s['hand']]
                self.assertEqual(len(s['deck']), 24)
                self.assertEqual(s['capacity'], 28)
                self.assertEqual(sum(coin['id'] == 'joker' for coin in opening), 1)
                self.assertFalse(any(coin.get('marked') for coin in opening))

    def test_first_shop_offers_a_purchasable_joker(self):
        g = scene('shop')
        self.assertEqual(g.state['shop'][0]['ref'], 'joker')
        self.assertTrue(g.buy(0))
        self.assertEqual(g.state['collection'][-1]['type'], 'joker')

    def test_big_round_pulse_excludes_waiting_pieces(self):
        for index, damage in [(2, 5), (5, 10), (8, 15)]:
            with self.subTest(round=index):
                g = scene('round:' + str(index)); g.place(g.active(), '1')
                for plan in g.state['master']['plans']: plan['roundTraitId'] = 'calm'
                a, b = g.state['pieces'][:2]; before_a, before_b = a['hp'], b['hp']
                g.state['turn'] = 3; g.master_phase()
                self.assertEqual(a['hp'], before_a - damage); self.assertEqual(b['hp'], before_b)

    def test_target_and_boss_growth_increase(self):
        targets, weights = [], []
        for i in range(9):
            g = scene('round:' + str(i)); targets.append(g.state['target']); weights.append(g.state['guards'][1]['weight'])
        self.assertEqual(targets, sorted(targets)); self.assertEqual(weights, sorted(weights))
