import unittest
from copy import deepcopy
from engine import Game
from tests.helpers import scene, ready


class V2RulesTests(unittest.TestCase):
    def test_lock_and_rethrow_limit_and_config(self):
        g = scene('normal:gain')
        g.draw_hand()
        g.reveal_hand()
        picks = g.state['hand'][:4]
        for uid in picks[:3]:
            g.select(uid)
        self.assertFalse(g.toss())
        self.assertEqual(g.state['phase'], 'SELECT')

        g.select(picks[3])
        self.assertTrue(g.toss())
        self.assertEqual(g.state['phase'], 'RETHROW')
        self.assertEqual(g.state['rethrows_left'], 2)
        self.assertEqual(g.state['rethrows_used'], 0)
        self.assertEqual(g.state['locked'], [False, False, False, False])

        for i in range(4):
            self.assertTrue(g.toggle_lock(i))
        # All 4 locked: cannot rethrow and limit is untouched
        self.assertFalse(g.rethrow())
        self.assertEqual(g.state['rethrows_left'], 2)

        # Unlock indices 2 and 3; indices 0 and 1 stay locked
        self.assertTrue(g.toggle_lock(2))
        self.assertTrue(g.toggle_lock(3))
        fixed = list(g.state['roll_faces'][:2])

        self.assertTrue(g.rethrow())
        self.assertEqual(g.state['rethrows_left'], 1)
        self.assertEqual(g.state['rethrows_used'], 1)
        self.assertEqual(g.state['roll_faces'][:2], fixed)

        self.assertTrue(g.rethrow())
        self.assertEqual(g.state['rethrows_left'], 0)
        self.assertEqual(g.state['rethrows_used'], 2)
        self.assertEqual(g.state['roll_faces'][:2], fixed)

        # 3rd rethrow exceeds limit
        self.assertFalse(g.rethrow())
        self.assertEqual(g.state['rethrows_left'], 0)

        self.assertTrue(g.confirm_toss())
        self.assertEqual(g.state['phase'], 'MOVE')
        self.assertFalse(g.state['pending']['one_shot'])
        self.assertEqual(g.state['pending']['rethrows_used'], 2)

        # Configurable rethrowsPerTurn in game-data
        data = deepcopy(g.data)
        data['rules']['rethrowsPerTurn'] = 1
        g2 = Game(data=data, seed=1234)
        g2.start()
        g2.draw_hand()
        g2.reveal_hand()
        for uid in g2.state['hand'][:4]:
            g2.select(uid)
        self.assertTrue(g2.toss())
        self.assertEqual(g2.state['rethrows_left'], 1)
        self.assertTrue(g2.rethrow())
        self.assertFalse(g2.rethrow())

    def test_number_combo_probability_bonus_and_preview_table(self):
        g = scene('normal:gain')
        make = lambda *types: [g.add_item(kind) for kind in types]

        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin2', 'coin4', 'coin6')), 0.0)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin1', 'coin3', 'coin5')), 0.05)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin1', 'coin2', 'coin2')), 0.08)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin3', 'coin3', 'coin3', 'coin5')), 0.12)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin2', 'coin3', 'coin4')), 0.12)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin1', 'coin1', 'coin1')), 0.20)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin1', 'coin1', 'joker')), 0.20)

        # Four coin1 (base pFlat=0.5 + 0.20 = 0.70 each)
        four_c1 = make('coin1', 'coin1', 'coin1', 'coin1')
        dist = g.display_distribution(four_c1)
        self.assertEqual(set(dist.keys()), {'do', 'gae', 'geol', 'yut', 'mo'})
        self.assertAlmostEqual(sum(dist.values()), 1.0)
        self.assertAlmostEqual(dist['yut'], 0.7 ** 4)
        self.assertAlmostEqual(dist['mo'], 0.3 ** 4)
        self.assertAlmostEqual(dist['geol'], 4 * (0.7 ** 3) * 0.3)

        # Clamping at 1.0 (feather pFlat=0.85 + four 0.20 -> 1.0)
        four_feathers = make('feather', 'feather', 'feather', 'feather')
        self.assertAlmostEqual(g.display_distribution(four_feathers)['yut'], 1.0)

        # Backdo is merged into do in display_distribution
        with_marked = make('marked', 'coin2', 'coin4', 'coin6')
        odds = g.outcomes(with_marked)
        self.assertGreater(odds['backdo']['probability'], 0.0)
        merged = g.display_distribution(with_marked)
        self.assertAlmostEqual(merged['do'], odds['do']['probability'] + odds['backdo']['probability'])

        # Preview in RETHROW respects locked sticks + number combo bonus
        g.draw_hand()
        g.reveal_hand()
        g.state['hand'][:4] = four_c1
        for uid in four_c1:
            g.select(uid)
        self.assertTrue(g.toss('geol'))
        g.state['roll_faces'] = ['flat', 'flat', 'flat', 'back']
        for i in (0, 1, 2):
            g.toggle_lock(i)
        cond = g.conditional_outcomes()
        self.assertAlmostEqual(cond['probs']['yut'], 0.7)
        self.assertAlmostEqual(cond['probs']['geol'], 0.3)

    def test_yut_multiplier_product_and_stacking_hands(self):
        g = scene('normal:gain')
        for hid, expected in (('do', 1.0), ('gae', 1.5), ('geol', 2.0), ('yut', 3.0), ('mo', 4.0), ('backdo', 2.0)):
            with self.subTest(hand=hid):
                self.assertAlmostEqual(g.yut_multipliers(g.hands[hid])['mult'], expected)

        stacked_all = g.yut_multipliers(g.hands['geol'], one_shot=True, streak=True, stacked=True, shortcut=True)
        self.assertAlmostEqual(stacked_all['mult'], 2.0 * 1.5 * 1.5 * 1.5 * 1.5)
        self.assertEqual([h['id'] for h in stacked_all['hands']], ['geol', 'oneShot', 'streak', 'piggyback', 'shortcut'])

        # Full live stacking: 걸(2) × 한 번에(1.5) × 연타(1.5) × 업기(1.5) × 지름길(1.5) × 일반 3칸(30) = 304
        g1 = scene('normal:gain', pieces=2)
        g1.state['groups'] = [dict(id=0, ids=[0, 1], pos='2', route='outer',
                                   history=[dict(pos=None, route='outer'), dict(pos='1', route='outer')])]
        for plan in g1.state['master']['plans']:
            plan['tiles'] = []
        g1.state['last_roll'] = 'geol'
        ready(g1, 'geol')
        p1 = g1.preview('5')
        self.assertAlmostEqual(p1['value']['yut_mult'], 10.125)
        self.assertEqual(p1['value']['cell_value'], 30)
        self.assertEqual(p1['value']['gain'], 304)

        # With a rethrow: 한 번에 does NOT apply -> 걸(2) × 연타(1.5) × 업기(1.5) × 지름길(1.5) = 6.75 -> 203
        g2 = scene('normal:gain', pieces=2)
        g2.state['groups'] = [dict(id=0, ids=[0, 1], pos='2', route='outer',
                                   history=[dict(pos=None, route='outer'), dict(pos='1', route='outer')])]
        for plan in g2.state['master']['plans']:
            plan['tiles'] = []
        g2.state['last_roll'] = 'geol'
        g2.draw_hand()
        g2.reveal_hand()
        for uid in g2.state['hand'][:4]:
            g2.select(uid)
        self.assertTrue(g2.toss('do'))
        self.assertTrue(g2.rethrow('geol'))
        self.assertTrue(g2.confirm_toss())
        p2 = g2.preview('5')
        self.assertAlmostEqual(p2['value']['yut_mult'], 6.75)
        self.assertEqual(p2['value']['gain'], 203)

    def test_removed_legacy_score_modifiers_have_no_effect(self):
        def run_gae(risk_id='standard', pollute=False):
            g = Game(seed=20261109)
            g.start(risk=risk_id, practice=True)
            g.state['guards'] = [u for u in g.state['guards'] if u['role'] != 'monster']
            for plan in g.state['master']['plans']:
                plan['tiles'] = []
            g.place(g.active(), '1')
            if pollute:
                g.state['charms'] = ['magpie', 'tortoise']
                g.state['deck_traits'] = [dict(id='spark', level=3), dict(id='featherMind', level=3)]
                g.state['pieces'][0]['traits'] = ['echo']
                four = [g.add_item('coin1') for _ in range(4)]
                for uid in four:
                    g.item(uid)['level'] = 5
                g.draw_hand()
                g.reveal_hand()
                g.state['hand'][:4] = four
                for uid in four:
                    g.select(uid)
                g.toss('gae')
                g.confirm_toss()
            else:
                ready(g, 'gae')
            return g, g.preview('3')

        _, base = run_gae('standard', pollute=False)
        for risk_id in ('standard', 'allOrNothing', 'feast', 'rush', 'piggyback', 'backdoFest'):
            with self.subTest(risk=risk_id):
                _, polluted = run_gae(risk_id, pollute=True)
                # 개(1.5) × 한 번에(1.5) × 일반 2칸(20) = 45
                self.assertEqual(polluted['value']['gain'], 45)
                self.assertEqual(polluted['value']['gain'], base['value']['gain'])

        # Risks keep targetX and rewardX multipliers
        g_rush = Game(seed=20261109)
        g_rush.start(risk='rush', practice=True)
        self.assertEqual(g_rush.state['target'], 938)
        g_rush.state['score'] = g_rush.state['target']
        g_rush.state['tosses'] = 0
        g_rush.finish_turn(run_enemies=False)
        self.assertEqual(g_rush.state['reward']['base'], 3)

    def test_cell_results_normal_special_enemy_boss_finish(self):
        # 1. Normal cell: 3 steps -> 30
        g_norm = scene('normal:gain')
        for plan in g_norm.state['master']['plans']:
            plan['tiles'] = []
        ready(g_norm, 'geol')
        p_norm = g_norm.preview('4')
        self.assertEqual(p_norm['value']['cell_kind'], 'normal')
        self.assertEqual(p_norm['value']['cell_value'], 30)
        self.assertEqual(p_norm['value']['gain'], 90)  # 걸(2) × 한 번에(1.5) × 30

        # 2. Special cells: fortune(+60), tax(-30)
        g_sp = scene('tile:fortune')
        ready(g_sp, 'do')
        p_sp = g_sp.preview('5')
        self.assertEqual(p_sp['value']['cell_kind'], 'special')
        self.assertEqual(p_sp['value']['cell_value'], 60)
        # 도(1) × 한 번에(1.5) × 지름길(1.5) × 60 = 135
        self.assertEqual(p_sp['value']['gain'], 135)

        # 3. Enemy cell won: scout (40) at [5, 3] (node '2') on 1-1.toml
        g_win = Game(seed=20261109)
        g_win.start(practice=True)
        scout_pos = g_win.board['pos_to_id'][(5, 3)]
        self.assertEqual(scout_pos, '2')
        g_win.place(g_win.active(), '1')
        g_win.grow(g_win.state['pieces'][0], 5000)
        ready(g_win, 'do')
        p_win = g_win.preview(scout_pos)
        self.assertEqual(p_win['value']['cell_kind'], 'enemy')
        self.assertEqual(p_win['value']['cell_value'], 40)
        self.assertEqual(p_win['value']['gain'], 60)  # 도(1) × 한 번에(1.5) × 40

        # 4. Enemy cell lost: 0
        g_lose = Game(seed=20261109)
        g_lose.start(practice=True)
        g_lose.place(g_lose.active(), '1')
        g_lose.state['pieces'][0]['hp'] = 1
        g_lose.state['pieces'][0]['baseAttack'] = 1
        g_lose.state['pieces'][0]['attackCoeff'] = 0
        ready(g_lose, 'do')
        p_lose = g_lose.preview(scout_pos)
        self.assertEqual(p_lose['value']['cell_kind'], 'enemy')
        self.assertEqual(p_lose['value']['cell_value'], 0)
        self.assertEqual(p_lose['value']['gain'], 0)

        # 5. Boss / gatekeeper won: shortcutKeeper (100) at C
        g_boss = scene('combat')
        g_boss.grow(g_boss.state['pieces'][0], 20000)
        ready(g_boss, 'do')
        p_boss = g_boss.preview('C')
        self.assertEqual(p_boss['value']['cell_kind'], 'boss')
        self.assertEqual(p_boss['value']['cell_value'], 100)
        # 도(1) × 한 번에(1.5) × 지름길(1.5) × 100 = 225
        self.assertEqual(p_boss['value']['gain'], 225)

        # 6. Finish cell (gate cleared): 100
        g_fin = scene('finish')
        g_fin.state['score'] = 0
        for guard in g_fin.state['guards']:
            guard['hp'] = 0
        ready(g_fin, 'do')
        p_fin = g_fin.preview('G')
        self.assertEqual(p_fin['arrival'], 'END')
        self.assertEqual(p_fin['value']['cell_kind'], 'finish')
        self.assertEqual(p_fin['value']['cell_value'], 100)
        self.assertEqual(p_fin['value']['gain'], 150)  # 도(1) × 한 번에(1.5) × 100
        # Target not reached yet: piece loops back to start instead of losing
        self.assertEqual(p_fin['state']['phase'], 'DRAW')
        self.assertIsNone(p_fin['state']['groups'][0]['pos'])

    def test_round_fast_finish_bonus(self):
        g = scene('normal:gain')
        g.state['target'] = 500
        g.state['score'] = 500
        g.state['tosses'] = 3
        g.finish_turn(run_enemies=False)
        self.assertEqual(g.state['phase'], 'REWARD')
        self.assertEqual(g.state['score'], 650)
        self.assertAlmostEqual(g.state['reward']['fast_finish_mult'], 1.3)
        self.assertEqual(g.state['reward']['fast_finish_bonus'], 150)

        # Calling finish_turn again is idempotent
        g.finish_turn(run_enemies=False)
        self.assertEqual(g.state['score'], 650)

        # Zero remaining tosses: ×1.0 (no bonus)
        g2 = scene('normal:gain')
        g2.state['target'] = 500
        g2.state['score'] = 500
        g2.state['tosses'] = 0
        g2.finish_turn(run_enemies=False)
        self.assertEqual(g2.state['score'], 500)
        self.assertAlmostEqual(g2.state['reward']['fast_finish_mult'], 1.0)
        self.assertEqual(g2.state['reward']['fast_finish_bonus'], 0)


if __name__ == '__main__':
    unittest.main()
