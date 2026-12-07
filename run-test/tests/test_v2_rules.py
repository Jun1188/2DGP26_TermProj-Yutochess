import unittest
from copy import deepcopy
from engine import Game
from tests.helpers import v4_baseline, v4_scene as scene, ready


class V2RulesTests(unittest.TestCase):
    def test_lock_and_rethrow_limit_and_config(self):
        g = scene('normal:gain')
        g.draw_hand()
        g.reveal_hand()
        picks = g.state['hand'][:4]
        # 2026-12-07: 다시 던지기는 회당 5점이 필요하다.
        g.state['score'] = 10
        for uid in picks[:3]:
            g.select(uid)
        # 2026-12-07: 슬롯 일부(3장)만 채워도 부분 투척 가능하지만, 이 테스트는 4장 일괄 투척 흐름을 확인한다.
        self.assertEqual(len(g.state['selected']), 3)
        self.assertEqual(g.state['phase'], 'SELECT')

        g.select(picks[3])
        self.assertTrue(g.toss())
        self.assertEqual(g.state['phase'], 'RETHROW')
        self.assertEqual(g.state['rethrows_left'], 2)
        self.assertEqual(g.state['rethrows_used'], 0)
        self.assertEqual(g.state['locked'], [True] * 4)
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

        self.assertEqual(g.state['locked'], [True] * 4)
        for i in (2, 3):
            self.assertTrue(g.toggle_lock(i))
        self.assertTrue(g.rethrow())
        self.assertEqual(g.state['rethrows_left'], 0)
        self.assertEqual(g.state['rethrows_used'], 2)
        self.assertEqual(g.state['roll_faces'][:2], fixed)

        # 3rd rethrow exceeds limit even with an unlocked stick.
        self.assertTrue(g.toggle_lock(2))
        self.assertFalse(g.rethrow())
        self.assertEqual(g.state['rethrows_left'], 0)

        self.assertTrue(g.confirm_toss())
        self.assertEqual(g.state['phase'], 'MOVE')
        self.assertFalse(g.state['pending']['one_shot'])
        self.assertEqual(g.state['pending']['rethrows_used'], 2)

        # Configurable rethrowsPerTurn in game-data
        data = deepcopy(g.data)
        data['rules']['rethrowsPerTurn'] = 1
        g2 = v4_baseline(Game(data=data, seed=1234))
        g2.start()
        g2.state['score'] = 10
        g2.draw_hand()
        g2.reveal_hand()
        for uid in g2.state['hand'][:4]:
            g2.select(uid)
        self.assertTrue(g2.toss())
        self.assertEqual(g2.state['rethrows_left'], 1)
        self.assertTrue(g2.toggle_lock(0))
        self.assertTrue(g2.rethrow())
        self.assertTrue(g2.toggle_lock(0))
        self.assertFalse(g2.rethrow())

    def test_number_combos_do_not_change_probability_or_preview_table(self):
        g = scene('normal:gain')
        make = lambda *types: [g.add_item(kind) for kind in types]

        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin2', 'coin4', 'coin6')), 0.0)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin1', 'coin3', 'coin5')), 0.0)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin1', 'coin2', 'coin2')), 0.0)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin3', 'coin3', 'coin3', 'coin5')), 0.0)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin2', 'coin3', 'coin4')), 0.0)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin1', 'coin1', 'coin1')), 0.0)
        self.assertAlmostEqual(g.combo_prob_bonus(make('coin1', 'coin1', 'coin1', 'joker')), 0.0)

        # Four coin1 retain their base pFlat=0.5.
        four_c1 = make('coin1', 'coin1', 'coin1', 'coin1')
        dist = g.display_distribution(four_c1)
        self.assertEqual(set(dist.keys()), {'do', 'gae', 'geol', 'yut', 'mo'})
        self.assertAlmostEqual(sum(dist.values()), 1.0)
        self.assertAlmostEqual(dist['yut'], 0.5 ** 4)
        self.assertAlmostEqual(dist['mo'], 0.5 ** 4)
        self.assertAlmostEqual(dist['geol'], 4 * (0.5 ** 3) * 0.5)

        # A four-of-a-kind does not alter feather's pFlat=0.85.
        four_feathers = make('feather', 'feather', 'feather', 'feather')
        self.assertAlmostEqual(g.display_distribution(four_feathers)['yut'], 0.85 ** 4)

        # Backdo is merged into do in display_distribution
        with_marked = make('marked', 'coin2', 'coin4', 'coin6')
        odds = g.outcomes(with_marked)
        self.assertGreater(odds['backdo']['probability'], 0.0)
        merged = g.display_distribution(with_marked)
        self.assertAlmostEqual(merged['do'], odds['do']['probability'] + odds['backdo']['probability'])

        # RETHROW respects locked sticks without a number-combo probability bonus.
        g.state['score'] = 10  # 2026-12-07: 다시 던지기 가능 상태(5점 이상)에서의 조건부 확률 확인.
        g.draw_hand()
        g.reveal_hand()
        g.state['hand'][:4] = four_c1
        for uid in four_c1:
            g.select(uid)
        self.assertTrue(g.toss('geol'))
        g.state['roll_faces'] = ['flat', 'flat', 'flat', 'back']
        self.assertTrue(g.toggle_lock(3))
        cond = g.conditional_outcomes()
        self.assertAlmostEqual(cond['probs']['yut'], 0.5)
        self.assertAlmostEqual(cond['probs']['geol'], 0.5)

    def test_legacy_yut_bonuses_stay_inactive_and_rethrow_reduces_b(self):
        g = scene('normal:gain')
        for hid, expected in (('do', 1.0), ('gae', 1.0), ('geol', 1.0), ('yut', 1.0), ('mo', 1.0), ('backdo', 1.0)):
            with self.subTest(hand=hid):
                self.assertAlmostEqual(g.yut_multipliers(g.hands[hid])['mult'], expected)

        stacked_all = g.yut_multipliers(g.hands['geol'], one_shot=True, streak=True, stacked=True, shortcut=True)
        self.assertAlmostEqual(stacked_all['mult'], 1.0)
        self.assertEqual(stacked_all['hands'], [])

        # Stacking, streaks and shortcuts add no legacy multiplier to A.
        g1 = scene('normal:gain', pieces=2)
        g1.state['groups'] = [dict(id=0, ids=[0, 1], pos='2', route='outer',
                                   history=[dict(pos=None, route='outer'), dict(pos='1', route='outer')])]
        for plan in g1.state['master']['plans']:
            plan['tiles'] = []
        g1.state['last_roll'] = 'geol'
        ready(g1, 'geol')
        p1 = g1.preview('5')
        self.assertAlmostEqual(p1['value']['yut_mult'], 1.0)
        self.assertEqual(p1['value']['cell_value'], 30 + p1['value']['combo_add'])
        self.assertEqual(p1['value']['gain'], 30 + p1['value']['combo_add'])

        # 2026-12-07: 다시 던지기는 점수에서 5점을 차감하며 B에서 중복 감점하지 않는다.
        g2 = scene('normal:gain', pieces=2)
        g2.state['score'] = 10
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
        for i in range(4):
            self.assertTrue(g2.toggle_lock(i))
        self.assertTrue(g2.rethrow('geol'))
        self.assertTrue(g2.confirm_toss())
        p2 = g2.preview('5')
        self.assertAlmostEqual(p2['value']['yut_mult'], 1.0)
        self.assertEqual(p2['value']['rethrow_penalty'], 5)
        self.assertEqual(p2['value']['gain'], 30 + p2['value']['combo_add'])
        self.assertEqual(g2.state['score'], 5)

    def test_removed_legacy_score_modifiers_have_no_effect(self):
        def run_gae(risk_id='standard', pollute=False):
            g = v4_baseline(Game(seed=20261109))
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
        # 규칙 정리 뒤 남은 리스크는 표준·속공·만찬 세 가지다.
        for risk_id in ('standard', 'feast', 'rush'):
            with self.subTest(risk=risk_id):
                _, polluted = run_gae(risk_id, pollute=True)
                # Isolate the two moved steps from each hand's number-combo score.
                self.assertEqual(polluted['value']['gain'] - polluted['value']['combo_add'], 20)
                self.assertEqual(polluted['value']['gain'] - polluted['value']['combo_add'],
                                 base['value']['gain'] - base['value']['combo_add'])

        # Risks keep targetX and rewardX multipliers
        g_rush = v4_baseline(Game(seed=20261109))
        g_rush.start(risk='rush', practice=True)
        self.assertEqual(g_rush.state['target'], 563)  # 1-1 목표 450 × 1.25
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
        self.assertEqual(p_norm['value']['cell_value'], 30 + p_norm['value']['combo_add'])
        self.assertEqual(p_norm['value']['gain'], 30 + p_norm['value']['combo_add'])

        # 2. Fortune adds 0.5 to A.
        g_sp = scene('tile:fortune')
        ready(g_sp, 'do')
        p_sp = g_sp.preview('5')
        self.assertEqual(p_sp['value']['cell_kind'], 'special')
        self.assertEqual(p_sp['value']['cell_value'], 10 + p_sp['value']['combo_add'])
        self.assertEqual(p_sp['value']['a_value'], 1.5)
        self.assertEqual(p_sp['value']['gain'], g_sp._round_score(1.5 * p_sp['value']['b_value']))

        # 3. Enemy cell won: scout (40) at [5, 3] (node '2') on 1-1.toml
        g_win = v4_baseline(Game(seed=20261109))
        g_win.start(practice=True)
        scout_pos = g_win.board['pos_to_id'][(5, 3)]
        self.assertEqual(scout_pos, '2')
        g_win.place(g_win.active(), '1')
        g_win.grow(g_win.state['pieces'][0], 5000)
        ready(g_win, 'do')
        p_win = g_win.preview(scout_pos)
        self.assertEqual(p_win['value']['cell_kind'], 'enemy')
        self.assertEqual(p_win['value']['cell_value'], 50 + p_win['value']['combo_add'])
        self.assertEqual(p_win['value']['gain'], g_win._round_score((50 + p_win['value']['combo_add']) * 1.5))

        # 4. Enemy cell lost: 0
        g_lose = v4_baseline(Game(seed=20261109))
        g_lose.start(practice=True)
        g_lose.place(g_lose.active(), '1')
        g_lose.state['pieces'][0]['hp'] = 1
        g_lose.state['pieces'][0]['baseAttack'] = 1
        g_lose.state['pieces'][0]['attackCoeff'] = 0
        g_lose.state['guards'][0]['hp'] = 10000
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
        self.assertEqual(p_boss['value']['cell_value'], 110 + p_boss['value']['combo_add'])
        # The boss multiplies round A by three, and fortune adds 0.5 for this move.
        self.assertEqual(p_boss['state']['round_mult'], 3)
        self.assertEqual(p_boss['value']['a_value'], 3.5)
        self.assertEqual(p_boss['value']['gain'], g_boss._round_score(3.5 * p_boss['value']['b_value']))

        # 6. Finish cell (gate cleared): move 10 + finish 100 + number combo.
        g_fin = scene('finish')
        g_fin.state['score'] = 0
        for guard in g_fin.state['guards']:
            guard['hp'] = 0
        ready(g_fin, 'do')
        p_fin = g_fin.preview('G')
        self.assertEqual(p_fin['arrival'], 'END')
        self.assertEqual(p_fin['value']['cell_kind'], 'finish')
        self.assertEqual(p_fin['value']['cell_value'], 110 + p_fin['value']['combo_add'])
        self.assertEqual(p_fin['value']['gain'], 110 + p_fin['value']['combo_add'])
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
