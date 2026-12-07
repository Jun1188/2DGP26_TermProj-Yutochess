"""Rules v4 acceptance cases. User-run without SDL."""
import unittest
from unittest.mock import patch

from tests.helpers import v4_scene as scene


PLAIN = ('coin1', 'coin2', 'coin4', 'coin6')
PAIR = ('coin1', 'coin1', 'coin3', 'coin5')


class V4RulesTests(unittest.TestCase):
    @staticmethod
    def cards(game, kinds):
        return [game.add_item(kind) for kind in kinds]

    def roll(self, game, hand='do', kinds=PLAIN, confirm=True):
        game.draw_hand()
        game.reveal_hand()
        items = self.cards(game, kinds)
        game.state['hand'][:4] = items
        for uid in items:
            game.select(uid)
        self.assertTrue(game.toss(hand))
        if confirm:
            self.assertTrue(game.confirm_toss())

    def test_score_parts_calculate_and_preview_expose_a_times_b(self):
        g = scene()
        g.state['round_mult'] = 1.25
        self.roll(g, kinds=PAIR)
        pending = g.state['pending']
        parts = g.score_parts(pending['items'], 1, combo=pending['combo'])
        self.assertEqual((parts['a_value'], parts['b_value'], parts['gain']), (1.25, 30, 38))
        for value in (g.calculate(pending, steps=1, arrival='2'), g.score_preview()):
            self.assertEqual((value['round_mult'], value['add_score'], value['gain']), (1.25, 30, 38))
            self.assertEqual((value['move_b'], value['combo_b']), (10, 20))

    def test_rethrow_deducts_five_from_b_and_relocks(self):
        # 2026-12-07: 다시 던지기 비용 5점은 보유·확정 점수에서 즉시 차감하고 B에서 중복 감점하지 않는다.
        g = scene()
        g.state['score'] = 10
        self.roll(g, confirm=False)
        self.assertEqual(g.score_preview()['b_value'], 10)
        self.assertFalse(g.rethrow())
        for step, penalty in enumerate((5, 10), 1):
            self.assertTrue(g.toggle_lock(1))
            self.assertTrue(g.rethrow('do'))
            self.assertEqual(g.state['locked'], [True] * 4)
            preview = g.score_preview()
            self.assertEqual((preview['rethrow_penalty'], preview['b_value']), (penalty, 10))
            self.assertEqual(g.state['score'], 10 - step * 5)
        self.assertTrue(g.confirm_toss())
        self.assertEqual(g.preview('2')['value']['gain'], 10)
        self.assertEqual(g.score_parts([], steps=0, rethrows=2)['b_value'], 0)

    def test_number_combos_only_add_to_b_in_movement(self):
        for kinds, bonus in (
            (PLAIN, 0),
            (PAIR, 20),
            (('coin1', 'coin1', 'coin2', 'coin2'), 40),
            (('coin3', 'coin3', 'coin3', 'coin5'), 60),
            (('coin1', 'coin2', 'coin3', 'coin4'), 80),
            (('coin1',) * 4, 120),
        ):
            with self.subTest(kinds=kinds):
                g = scene()
                self.roll(g, kinds=kinds)
                value = g.score_preview()
                self.assertEqual(value['hand']['id'], 'do')
                self.assertEqual((value['a_value'], value['b_value']), (1, 10 + bonus))
                self.assertEqual((value['combo_buff'], value['prob_bonus']), (0, 0))

    def test_landing_tile_and_odd_trait_add_to_turn_a(self):
        for tile, modifier, expected_a, gain in (
            ('fortune', .5, 2, 60), ('tax', -.3, 1.2, 36),
        ):
            with self.subTest(tile=tile):
                g = scene('tile:' + tile)
                g.state['deck_traits'] = [dict(id='oddOnly', level=1)]
                self.roll(g, kinds=PAIR)
                self.assertEqual(g.score_preview()['a_value'], 1.5)
                projection = g.preview('5')
                value = projection['value']
                self.assertEqual((value['special_a'], value['trait_a_add']), (modifier, .5))
                self.assertEqual((value['a_value'], value['b_value'], value['gain']), (expected_a, 30, gain))
                self.assertEqual(projection['state']['round_mult'], 1)
        self.assertEqual(g.score_parts([], steps=1, special_a=-1)['a_value'], .5)

    def test_trait_factors_accumulate_into_later_turns(self):
        # v5: 같은 숫자 윷·모 잭팟은 없어지고, 덱 특성 A 배율만 다음 턴으로 누적된다.
        g = scene()
        g.state['deck_traits'] = [dict(id='evenFeast', level=1)]
        self.roll(g, 'yut', ('coin2', 'coin4', 'coin6', 'coin6'))
        self.assertIsNone(g.state['pending']['jackpot'])
        self.assertEqual([hit['id'] for hit in g.state['pending']['trait_hits']], ['evenFeast'])
        self.assertEqual(g.state['round_mult'], 1.5)
        self.assertTrue(g.commit(g.preview('2')))

        self.roll(g, 'mo', ('coin1',) * 4)
        self.assertIsNone(g.state['pending']['jackpot'])
        self.assertEqual(g.state['round_mult'], 1.5)
        self.assertTrue(g.commit(g.preview('3')))

        self.roll(g)
        self.assertIsNone(g.state['pending']['jackpot'])
        self.assertEqual(g.score_preview()['a_value'], 1.5)

    def test_carry_is_banked_only_at_finish(self):
        g = scene()
        self.roll(g)
        self.assertTrue(g.commit(g.preview('2')))
        self.assertEqual((g.active()['carry'], g.state['score']), (10, 0))

        g.place(g.active(), 'J')
        self.roll(g)
        projection = g.preview('G')
        self.assertEqual(projection['arrival'], 'END')
        value = projection['value']
        self.assertEqual((value['finish_add'], value['gain'], value['banked']), (100, 110, 120))
        self.assertTrue(g.commit(projection))
        self.assertEqual((g.active()['carry'], g.state['score']), (0, 120))

    def test_catch_clears_only_carry(self):
        g = scene('round:0')
        group, guard = g.active(), g.state['guards'][0]
        group['carry'] = 85
        g.state.update(score=45, round_mult=2.25)
        g.state['pieces'][0]['hp'] = 1
        guard.update(hp=1000, baseAttack=999)
        g.state['hand'] = self.cards(g, PLAIN)
        self.assertTrue(g.start_combat(group, guard))
        self.assertTrue(g.auto_resolve_combat())
        result = g.state['events'][-1]
        self.assertEqual((result['caught'], result['reason']), (True, 'hp_depleted'))
        self.assertEqual((group['carry'], g.state['score'], g.state['round_mult']), (0, 45, 2.25))

    def test_stacking_adds_both_existing_carries_and_turn_gain(self):
        g = scene(pieces=2)
        mover, partner = g.state['groups']
        mover['carry'], partner['carry'] = 40, 65
        g.place(partner, '2')
        self.roll(g)
        self.assertTrue(g.commit(g.preview('2')))
        self.assertEqual(len(g.state['groups']), 1)
        self.assertEqual(g.active()['ids'], [0, 1])
        self.assertEqual(g.state['score'], 0)
        self.assertEqual(g.active()['carry'], 115)

    def test_turn_regeneration_has_minimum_and_max_hp_cap(self):
        g = scene(pieces=3)
        a, b, c = g.state['pieces']
        for piece, full, hp in ((a, 100, 70), (b, 10, 4), (c, 100, 99)):
            piece.update(baseHealth=full, healthCoeff=0, hp=hp)
        g.finish_turn(run_enemies=False)
        self.assertEqual((a['hp'], b['hp'], c['hp']), (80, 6, 100))

    def test_combat_victory_heals_thirty_percent_before_turn_regen(self):
        g = scene('round:0')
        piece, guard = g.state['pieces'][0], g.state['guards'][0]
        piece.update(baseHealth=100, healthCoeff=0, hp=20)
        guard['hp'] = 1
        g.state['hand'] = self.cards(g, PLAIN)
        self.assertTrue(g.start_combat(g.active(), guard))
        self.assertTrue(g.auto_resolve_combat())
        self.assertTrue(g.state['events'][-1]['win'])
        self.assertEqual(g.state['events'][-1]['player_after'], 50)
        self.assertEqual(g.state['round_mult'], 1.5)
        g.finish_turn(run_enemies=False)
        self.assertEqual(piece['hp'], 60)

    def test_shop_item_cost_sold_flag_and_inventory_capacity(self):
        g = scene('shop')
        g.state['deck_traits'] = []
        g.state['shop'] = [dict(kind='item', ref='potion', sold=False),
                           dict(kind='item', ref='luck', sold=False)]
        g.state['inventory'] = ['power'] * 5
        coins = g.state['coins']
        self.assertTrue(g.buy(0))
        self.assertEqual(g.state['coins'], coins - 3)
        self.assertEqual(g.state['inventory'], ['power'] * 5 + ['potion'])
        self.assertTrue(g.state['shop'][0]['sold'])
        self.assertFalse(g.buy(0))
        self.assertFalse(g.buy(1))
        self.assertEqual(g.state['coins'], coins - 3)
        self.assertFalse(g.state['shop'][1]['sold'])

    def test_potions_heal_active_piece_and_consume_only_on_use(self):
        g = scene(pieces=2)
        active, other = g.state['pieces']
        active.update(baseHealth=100, healthCoeff=0, hp=30)
        other['hp'] = 20
        g.state['inventory'] = ['potion', 'bigPotion', 'potion']
        self.assertEqual(g.use_item(0)['id'], 'potion')
        self.assertEqual((active['hp'], other['hp']), (70, 20))
        self.assertEqual(g.use_item(0)['id'], 'bigPotion')
        self.assertEqual(active['hp'], 100)
        self.assertIsNone(g.use_item(0))
        self.assertEqual(g.state['inventory'], ['potion'])

    def test_luck_charm_raises_front_probability_until_turn_end(self):
        g = scene()
        normal, feather = self.cards(g, ('coin1', 'feather'))
        g.state['inventory'] = ['luck']
        self.assertEqual(g.use_item(0)['id'], 'luck')
        self.assertEqual(g.state['inventory'], [])
        self.assertAlmostEqual(g.front_probability(normal), .65)
        self.assertAlmostEqual(g.front_probability(feather), 1)
        g.finish_turn(run_enemies=False)
        self.assertAlmostEqual(g.front_probability(normal), .5)
        self.assertAlmostEqual(g.front_probability(feather), .85)

    def test_combat_select_rethrow_choose_uses_carry_power_and_guard(self):
        g = scene('round:0')
        group, guard = g.active(), g.state['guards'][0]
        g.state.update(inventory=['power', 'guard'], hand=self.cards(g, PAIR))
        group['carry'] = 150
        guard.update(hp=1000, baseAttack=14)
        self.assertEqual(g.use_item(0)['id'], 'power')
        self.assertTrue(g.start_combat(group, guard))
        self.assertEqual(g.use_item(0)['id'], 'guard')
        self.assertEqual(g.state['inventory'], [])
        self.assertEqual(g.state['combat']['player_block'], 10)
        self.assertTrue(g.in_combat_stage('select'))
        self.assertFalse(g.combat_action('attack'))
        for uid in g.state['hand'][:4]:
            g.select(uid)
        before = (g.state['turn'], g.state['tosses'])
        self.assertTrue(g.toss('do'))
        self.assertTrue(g.in_combat_stage('rethrow'))
        self.assertFalse(g.combat_action('attack'))
        self.assertFalse(g.combat_preview()['ready'])
        self.assertFalse(g.rethrow())
        self.assertTrue(g.toggle_lock(1))
        self.assertTrue(g.rethrow('gae'))
        self.assertEqual(g.state['roll_faces'], ['flat', 'flat', 'back', 'back'])
        self.assertTrue(g.confirm_toss())
        self.assertTrue(g.in_combat_stage('choose'))
        self.assertFalse(g.confirm_toss())
        value = g.combat_preview()
        attack = g.stats(g.state['pieces'][0])['attack']
        self.assertTrue(value['ready'])
        # 2026-12-07: 전투 중 다시 던지기 1회로 carry 150 → 145가 되어 carry_bonus는 2(145 // 50).
        self.assertEqual(group['carry'], 145)
        self.assertEqual((value['carry_bonus'], value['power'], value['points']), (2, 5, 5))
        damage = int((attack + 7) * 5 / g.rules['scoringV4']['combatDamageDiv'] + .5)  # 공격력 환산 ÷ combatDamageDiv
        self.assertEqual((value['attack_damage'], value['defend_block']), (damage, 10))

        action = g.combat_action('attack')
        self.assertEqual((action['player_damage'], action['enemy_damage']), (damage, 4))
        self.assertEqual(g.state['combat']['player_block'], 0)
        self.assertTrue(g.in_combat_stage('select'))
        self.assertEqual((g.state['turn'], g.state['tosses']), before)

    def test_reroll_replaces_one_card_and_spends_one_swap(self):
        g = scene()
        g.draw_hand()
        g.reveal_hand()
        hand = list(g.state['hand'])
        selected, old = hand[0], hand[2]
        replacement = g.state['draw'][-1]
        g.state['swaps'] = 1
        g.select(selected)
        self.assertIsNone(g.reroll_card(selected))
        self.assertEqual(g.state['swaps'], 1)
        self.assertEqual(g.reroll_card(old), replacement)
        hand[2] = replacement
        self.assertEqual(g.state['hand'], hand)
        self.assertEqual(g.state['selected'], [selected])
        self.assertIn(old, g.state['draw'])
        self.assertCountEqual(g.state['hand'] + g.state['draw'], g.state['deck'])
        self.assertEqual(g.state['swaps'], 0)
        self.assertIsNone(g.reroll_card(replacement))

    def test_master_ban_seal_and_luck_announce_apply_and_expire(self):
        for kind, duration in (('ban', 2), ('seal', 2), ('luck', 1)):
            with self.subTest(event=kind):
                g = scene()
                g.data['gameMaster']['eventsV4']['weights'] = {kind: 1}
                s = g.state
                pair = self.cards(g, PAIR)
                uid = s['deck'][0]
                s['draw'].remove(uid)
                s.update(phase='SELECT', hand=[uid], turn=2)
                g.select(uid)
                base = g.front_probability(uid)
                with patch.object(g, 'random', return_value=.01):
                    announcement = g.master_phase()
                    self.assertEqual((announcement['kind'], announcement['event']), ('announce', kind))
                    self.assertEqual(announcement['line'], announcement['change']['announce_line'])
                    self.assertIsNone(s['gm_' + kind])
                    s['turn'] = 3
                    applied = g.master_phase()
                self.assertEqual((applied['kind'], applied['event']), ('apply', kind))
                self.assertEqual(applied['line'], applied['change']['line'])
                self.assertIsNone(s['master_next'])
                self.assertEqual(s['gm_' + kind]['until'], 3 + duration)

                if kind == 'ban':
                    self.assertEqual(g.banned_combo(), 'pair')
                    self.assertIsNone(g.poker(pair))
                    self.assertEqual(g.combat_roll(pair, ['flat', 'back', 'back', 'back'])['combo_bonus'], 0)
                elif kind == 'seal':
                    self.assertTrue(g.is_sealed(uid))
                    self.assertEqual(s['selected'], [])
                    g.select(uid)
                    self.assertEqual(s['selected'], [])
                else:
                    self.assertAlmostEqual(g.luck_bonus(), -.1)
                    self.assertAlmostEqual(g.front_probability(uid), base - .1)

                s['turn'] += duration - 1
                g.finish_turn(run_enemies=False)
                self.assertIsNotNone(s['gm_' + kind])
                s['turn'] += 1
                g.finish_turn(run_enemies=False)
                self.assertIsNone(s['gm_' + kind])
                self.assertEqual(g.poker(pair)['id'], 'pair')
                self.assertAlmostEqual(g.front_probability(uid), base)
                g.draw_hand()
                g.reveal_hand()
                g.select(uid)
                self.assertIn(uid, s['selected'])


if __name__ == '__main__':
    unittest.main()
