import unittest
from copy import deepcopy
from tests.helpers import scene
from engine import Game
from maps import is_finish_reachable, unreachable_nodes

class RoundTests(unittest.TestCase):
    def test_all_nine_rounds_have_correct_board_and_tile_counts(self):
        obstacle_layouts = set()
        for index in range(9):
            with self.subTest(round=index):
                g = scene('round:' + str(index))
                self.assertFalse(g.is_grid)
                self.assertEqual(g.board['size'], 6)
                self.assertEqual(g.board['paths'], 'yut')
                self.assertEqual(g.board['id'], g.row['id'])
                self.assertTrue(is_finish_reachable(g.board))
                self.assertEqual(unreachable_nodes(g.board), [])
                self.assertFalse(any(u['pos'] in ('0', 'J', 'G') for u in g.state['guards']))
                # 29 traditional yut stations (20 outer + 8 diagonals + C) + G + END = 31 non-alias nodes
                physical_nodes = [n for n in g.board['nodes'] if 'aliasOf' not in n]
                self.assertEqual(len(physical_nodes), 31)
                obstacles = tuple(g.obstacles)
                if obstacles:
                    obstacle_layouts.add(obstacles)
                expected_specials = len(g.board['specials'])
                for plan in g.state['master']['plans']:
                    self.assertFalse({t['pos'] for t in plan['tiles']} & set(obstacles))
                    self.assertEqual(len(plan['tiles']), expected_specials)
                self.assertEqual(g.board['routes']['outer'][-3:], ['J', 'G', 'END'])
                if g.row['type'] == 'boss':
                    self.assertTrue(any(u['role'] == 'extra' for u in g.state['guards']))
        self.assertGreaterEqual(len(obstacle_layouts), 5)

    def test_first_round_has_one_scout_and_no_walls(self):
        for risk in Game().data['riskChoices']:
            with self.subTest(risk=risk['id']):
                g = Game(); g.start(risk=risk['id'])
                self.assertEqual(g.obstacles, [])
                self.assertEqual([unit['role'] for unit in g.state['guards']], ['monster'])
                self.assertEqual(g.state['guards'][0]['kind'], 'scout')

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

    def test_big_round_master_keeps_pulse_damage_off(self):
        for index in (2, 5, 8):
            with self.subTest(round=index):
                g = scene('round:' + str(index), pieces=2); g.place(g.active(), '1')
                a, b = g.state['pieces'][:2]
                before = (a['hp'], b['hp'], a['weight'], b['weight'])
                before_tiles = deepcopy(g.plan_now()['tiles'])
                g.data['gameMaster']['eventsV4']['weights'] = {'tile': 1}
                g.state['turn'] = 2; g.master_phase()
                self.assertEqual(g.state['master_next']['turn'], 3)
                g.state['turn'] = 3
                applied = g.master_phase()
                self.assertEqual((applied['kind'], applied['event']), ('apply', 'tile'))
                self.assertEqual((a['hp'], b['hp'], a['weight'], b['weight']), before)
                self.assertNotEqual(g.plan_now()['tiles'], before_tiles)
                self.assertEqual(g.state['round_mult'], 1)
                self.assertTrue(all(group['carry'] == 0 for group in g.state['groups']))

    def test_target_and_boss_growth_increase(self):
        targets, boss_weights = [], []
        for i in range(9):
            g = scene('round:' + str(i))
            targets.append(g.state['target'])
            if g.row['type'] == 'boss':
                boss = next(u for u in g.state['guards'] if u['role'] == 'extra')
                boss_weights.append(boss['weight'])
        self.assertEqual(targets, sorted(targets))
        self.assertEqual(boss_weights, sorted(boss_weights))
        self.assertEqual(len(boss_weights), 3)
