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

    def test_two_coins_add_b_instead_of_multiplying(self):
        # 2026-12-07: 코인 1~3개는 B 합점수(+15/+30/+50). 기본 B 10 + 30 = 40.
        g = scene()
        self.roll(g, faces=['coin', 'coin', 'flat', 'back'], mode='one', confirm=False)
        value = g.score_preview()
        self.assertEqual(value['hand']['id'], 'do')
        self.assertEqual((value['coins'], value['bonus'], value['coin_b'], value['b_value']), (2, 1, 30, 40))
        self.assertIn(('b', '+', 30), [(op['box'], op['op'], op['value']) for op in value['ops']])

    def test_three_coins_no_longer_bust_and_stay_below_jackpot(self):
        g = scene()
        self.roll(g, faces=['coin', 'coin', 'coin', 'flat'], mode='one', confirm=False)
        three = g.score_preview()
        self.assertFalse(three['bust'])
        self.assertEqual((three['bonus'], three['coin_b'], three['b_value']), (1, 50, 60))
        g = scene()
        self.roll(g, faces=['coin'] * 4, mode='one', confirm=False)
        self.assertGreater(g.score_preview()['gain'], three['gain'])

    def test_bust_face_takes_bonus_and_pouch_guards_it(self):
        g = scene()
        self.roll(g, faces=['bust', 'coin', 'flat', 'flat'], mode='one', confirm=False)
        value = g.score_preview()
        self.assertTrue(value['bust'])
        self.assertEqual((value['hand']['id'], value['bonus'], value['coin_b']), ('do', 1, 0))
        g = scene()
        g.state.setdefault('inventory', []).append('luckPouch')
        self.roll(g, faces=['bust', 'coin', 'flat', 'flat'], mode='one')
        self.assertTrue(g.state['pending']['coin_guarded'])
        self.assertFalse(g.state['pending']['bust'])
        self.assertNotIn('luckPouch', g.state['inventory'])
        self.assertEqual(g.state['pending']['hand']['id'], 'gae')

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

    def test_coins_on_single_rethrow_and_bust_from_second_throw_or_second_reel(self):
        g = scene()
        # 2026-12-07: 다시 던지기는 보유·확정 점수 5점이 필요하다.
        g.state['score'] = 10
        with patch.object(g, 'random', return_value=0.0):
            self.roll(g, None, confirm=False)
            # 첫 던지기(한번에)에는 코인도 꽝도 없다.
            self.assertFalse({'coin', 'bust'} & set(g.state['roll_faces']))
        g.toggle_lock(0)
        g.toggle_lock(1)
        with patch.object(g, 'random', return_value=0.0):
            self.assertTrue(g.rethrow())
        # 일부만 풀어 다시 던지면 꽝이 나올 수 있고, 2개 이상이면 코인은 없다.
        self.assertEqual(g.state['roll_faces'][:2], ['bust', 'bust'])
        g.toggle_lock(2)
        with patch.object(g, 'random', side_effect=[.5, .0]):  # 꽝 판정 통과 → 코인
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
            # 하나씩 던지기: 첫 윷은 꽝이 없고 2번째 윷부터 꽝 판정을 먼저 한다(2026-12-07).
            self.assertEqual(g.state['roll_faces'], ['coin', 'bust', 'bust', 'bust'])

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

    def test_partial_slot_toss_accumulates_and_applies_bust_and_coin_rules(self):
        # 2026-12-07: 슬롯 일부(1~3칸)만 채워도 레버로 부분 투척 가능, 2번째 슬롯부터 꽝 12%, 1개 투척은 코인 10%.
        g = scene()
        g.draw_hand(); g.reveal_hand()
        items = self.cards(g, PLAIN)
        g.state['hand'][:4] = items
        g.select(items[0])
        with patch.object(g, 'random', return_value=0.0):
            self.assertTrue(g.toss())
        self.assertEqual(g.state['phase'], 'SELECT')
        self.assertEqual(g.state['rolled'], [items[0]])
        self.assertEqual(g.state['roll_faces'], ['coin'])
        self.assertEqual(g.state['selected'], [])

        # 2칸을 한꺼번에 부분 투척: 2번째 슬롯부터 꽝 판정(0.0 → bust), 2개 동시 투척은 코인 없음.
        g.select(items[1])
        g.select(items[2])
        with patch.object(g, 'random', return_value=0.0):
            self.assertTrue(g.toss())
        self.assertEqual(g.state['phase'], 'SELECT')
        self.assertEqual(g.state['rolled'], items[:3])
        self.assertEqual(g.state['roll_faces'], ['coin', 'bust', 'bust'])

        # 마지막 1칸을 채워 던지면 4칸 완료로 RETHROW 단계 전환.
        g.select(items[3])
        with patch.object(g, 'random', return_value=0.5):
            self.assertTrue(g.toss())
        self.assertEqual(g.state['phase'], 'RETHROW')
        self.assertEqual(g.state['rolled'], items)
        self.assertEqual(g.state['locked'], [True] * 4)

    def test_rethrow_spends_carry_then_score_and_blocks_when_insufficient(self):
        # 2026-12-07: 다시 던지기는 보유 점수(carry) → 확정 점수(score)에서 회당 5점 소모, 부족하면 불가.
        g = scene()
        g.active()['carry'] = 3
        g.state['score'] = 4
        self.roll(g, 'do', confirm=False)
        self.assertEqual(g.rethrow_pool(), 7)
        self.assertTrue(g.toggle_lock(0))
        self.assertTrue(g.can_rethrow())
        self.assertTrue(g.rethrow('gae'))
        self.assertEqual((g.active()['carry'], g.state['score']), (0, 2))
        self.assertEqual(g.state['rethrows_left'], 1)
        # 이미 점수에서 5점을 차감했으므로 B에서 중복 감점하지 않는다(do=1칸 → B 10).
        self.assertEqual(g.score_preview()['b_value'], 10)

        # 남은 점수(2점) < 5점이므로 2회째 다시 던지기는 불가.
        self.assertTrue(g.toggle_lock(0))
        self.assertFalse(g.can_rethrow())
        self.assertFalse(g.rethrow())
        self.assertEqual((g.active()['carry'], g.state['score'], g.state['rethrows_left']), (0, 2, 1))


if __name__ == '__main__':
    unittest.main()
