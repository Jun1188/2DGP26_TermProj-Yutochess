"""규칙 v5(docs/rules-v5.md) 점수 세 상자·코인 검사. SDL 없이 사용자가 실행한다."""
import unittest
from unittest.mock import patch

from tests.helpers import scene

PLAIN = ('coin1', 'coin2', 'coin4', 'coin6')
PAIR = ('coin1', 'coin1', 'coin3', 'coin5')
STRAIGHT = ('coin1', 'coin2', 'coin3', 'coin4')


class V5RulesTests(unittest.TestCase):
    @staticmethod
    def cards(game, kinds):
        return [game.add_item(kind) for kind in kinds]

    def roll(self, game, hand='do', kinds=PLAIN, confirm=True, faces=None, mode='all'):
        game.draw_hand()
        game.reveal_hand()
        items = self.cards(game, kinds)
        game.state['hand'][:4] = items
        for uid in items:
            game.select(uid)
        self.assertTrue(game.toss(hand))
        if faces is not None:
            game.state['roll_faces'] = list(faces)
            game.state['throw_mode'] = mode
        if confirm:
            self.assertTrue(game.confirm_toss())

    def test_yut_lower_hand_adds_to_round_a(self):
        g = scene()
        self.roll(g, 'do')
        self.assertEqual(g.state['round_mult'], 1.1)
        value = g.score_preview()
        self.assertEqual((value['a_value'], value['b_value'], value['bonus'], value['gain']), (1.1, 10, 1, 11))

    def test_yut_upper_hand_multiplies_only_this_turn(self):
        g = scene()
        self.roll(g, 'mo')
        self.assertEqual(g.state['round_mult'], 1)
        value = g.score_preview()
        self.assertEqual((value['a_value'], value['b_value'], value['gain']), (3, 50, 150))

    def test_number_upper_multiplies_b_and_lower_adds(self):
        g = scene()
        self.roll(g, 'do', STRAIGHT)
        self.assertEqual(g.score_preview()['b_value'], 20)
        g = scene()
        self.roll(g, 'do', PAIR)
        self.assertEqual(g.state['round_b'], 5)
        value = g.score_preview()
        self.assertEqual((value['b_value'], value['gain']), (35, 39))

    def test_combo_hand_goes_into_gold_bonus(self):
        g = scene()
        self.roll(g, 'mo', STRAIGHT)
        value = g.score_preview()
        self.assertEqual(value['combo_hand']['id'], 'royal')
        self.assertEqual((value['a_value'], value['b_value'], value['bonus'], value['gain']), (3, 100, 2, 600))
        self.assertEqual([op['box'] for op in value['ops']], ['a', 'b', 'bonus'])

    def test_two_coins_double_bonus(self):
        g = scene()
        self.roll(g, faces=['coin', 'coin', 'flat', 'back'], mode='one', confirm=False)
        value = g.score_preview()
        self.assertEqual(value['hand']['id'], 'do')
        self.assertEqual((value['coins'], value['bonus'], value['b_value'], value['gain']), (2, 2, 10, 22))

    def test_three_coins_bust_and_pouch_guard(self):
        g = scene()
        self.roll(g, faces=['coin', 'coin', 'coin', 'flat'], mode='one', confirm=False)
        value = g.score_preview()
        self.assertTrue(value['bust'])
        self.assertEqual((value['hand']['id'], value['bonus']), ('do', 1))
        g = scene()
        g.state.setdefault('inventory', []).append('luckPouch')
        self.roll(g, faces=['coin', 'coin', 'coin', 'flat'], mode='one')
        self.assertTrue(g.state['pending']['coin_guarded'])
        self.assertNotIn('luckPouch', g.state['inventory'])
        self.assertEqual(g.score_preview()['bonus'], 2)

    def test_four_coins_jackpot_and_gold_coin_relic(self):
        g = scene()
        self.roll(g, faces=['coin'] * 4, mode='one', confirm=False)
        value = g.score_preview()
        self.assertTrue(value['coin_jackpot'])
        self.assertEqual((value['hand']['id'], value['a_value'], value['b_value'], value['bonus']), ('mo', 1, 350, 5))
        g.state['relics'] = ['goldCoin']
        self.assertEqual(g.score_preview()['bonus'], 8)
        self.assertTrue(g.confirm_toss())
        self.assertEqual(g.state['turn_jackpot'], 'jackpot')

    def test_coins_only_on_one_by_one_or_single_rethrow(self):
        g = scene()
        with patch.object(g, 'random', return_value=0.0):
            self.roll(g, None, confirm=False)
            self.assertNotIn('coin', g.state['roll_faces'])
            g.toggle_lock(0)
            g.toggle_lock(1)
            self.assertTrue(g.rethrow())
            self.assertNotIn('coin', g.state['roll_faces'])
            g.toggle_lock(2)
            self.assertTrue(g.rethrow())
            self.assertEqual(g.state['roll_faces'][2], 'coin')
        g = scene()
        with patch.object(g, 'random', return_value=0.0):
            g.draw_hand(); g.reveal_hand()
            items = self.cards(g, PLAIN)
            g.state['hand'][:4] = items
            for uid in items:
                g.select(uid)
            self.assertTrue(g.toss(mode='one'))
            self.assertEqual(g.state['roll_faces'], ['coin'] * 4)

    def test_first_one_by_one_throw_guarantees_a_coin(self):
        g = scene()
        g.state.pop('first_coin_seen', None)
        with patch.object(g, 'random', return_value=.99):
            g.draw_hand(); g.reveal_hand()
            items = self.cards(g, PLAIN)
            g.state['hand'][:4] = items
            for uid in items:
                g.select(uid)
            self.assertTrue(g.toss(mode='one'))
        self.assertEqual(g.state['roll_faces'][-1], 'coin')
        self.assertTrue(g.state['first_coin_seen'])

    def test_move_distance_is_yut_steps_only(self):
        g = scene()
        self.roll(g, 'geol')
        g.state['pieces'][0]['moveBonus'] = 2
        self.assertTrue(all(len(path) <= 3 for path in g.destinations().values()))

    def test_first_shop_offers_clover(self):
        g = scene()
        g.state.pop('first_relic_offered', None)
        g.roll_shop()
        self.assertEqual((g.state['shop'][-1]['kind'], g.state['shop'][-1]['ref']), ('relic', 'clover'))
        g.roll_shop()
        self.assertTrue(g.state['first_relic_offered'])

    def test_only_three_risks_remain(self):
        g = scene()
        self.assertEqual([r['id'] for r in g.data['riskChoices']], ['standard', 'rush', 'feast'])

    def test_clover_relic_stacks_coin_chance(self):
        g = scene()
        g.state['relics'] = ['clover', 'clover']
        self.assertAlmostEqual(g.coin_chance(None), .2)


if __name__ == '__main__':
    unittest.main()
