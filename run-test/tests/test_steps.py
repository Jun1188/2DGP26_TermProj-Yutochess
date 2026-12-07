import unittest
from tests.helpers import v4_scene as scene, ready
from scenes import next_player_hand

class StepTests(unittest.TestCase):
    def test_stack_scene_plays_three_hands_once(self):
        g = scene('stack')
        picks = {'do': '5', 'geol': '8', 'mo': '13'}
        for expected in ('do', 'geol', 'mo'):
            ready(g, next_player_hand(g))
            self.assertEqual(g.state['last_roll'], expected)
            if expected == 'geol':
                options = g.route_options()
                self.assertIn('8', options)
                self.assertIn('C', options)
            self.assertTrue(g.commit(g.preview(picks[expected])))
            if expected == 'do':
                self.assertEqual(g.active()['ids'], [0, 1])
        self.assertIsNone(next_player_hand(g))

        g.state['score'] = g.state['target']
        g.finish_turn()
        g.claim_reward()
        g.advance_round(True)
        g.set_risk('standard')
        g.start_round()
        self.assertIsNone(next_player_hand(g))

    def test_scene_forced_hand_and_random_override(self):
        g = scene('stack')
        g.state.update(practice_fixed=False, forced=None)
        self.assertIsNone(next_player_hand(g))
        g.state['forced'] = 'yut'
        self.assertEqual(next_player_hand(g), 'yut')
        self.assertIsNone(next_player_hand(scene('play')))
        self.assertEqual(next_player_hand(scene('hand:geol')), 'geol')
        self.assertEqual(next_player_hand(scene('combat')), 'gae')

    def test_shortcut_fight_and_tile_interrupt_the_path(self):
        g = scene('combat')
        g.grow(g.state['pieces'][0], 20000)
        g.plan_now()['tiles'] = [{'pos': 'C', 'type': 'fortune'}]
        ready(g, 'gae')
        projection = g.preview('a3')
        self.assertEqual([step['pos'] for step in projection['path']], ['C', 'a3'])
        fight = projection['state']['events'][0]
        self.assertEqual(fight['boss_after'], 0)
        # The intermediate victory adds to B and multiplies A. Only the landing tile adds to A.
        value = projection['value']
        self.assertEqual(value['cell_kind'], 'normal')
        self.assertEqual(value['b_value'], 120 + value['combo_b'])
        self.assertEqual((value['special_a'], value['a_value']), (0, 3))
        self.assertEqual(value['carry'], 3 * value['b_value'])
        self.assertEqual(projection['score_gain'], 0)

    def test_draw_reveal_select_has_no_automatic_selection(self):
        g = scene(); self.assertEqual(g.state['phase'], 'DRAW')
        g.draw_hand(); self.assertEqual(g.state['phase'], 'REVEAL'); self.assertEqual(g.state['selected'], [])
        g.select(g.state['hand'][0]); self.assertEqual(g.state['selected'], [])
        g.reveal_hand(); self.assertEqual(g.state['phase'], 'SELECT')
        for uid in g.state['hand']: g.select(uid)
        self.assertEqual(len(g.state['selected']), 4)
        uid = g.state['selected'][0]; g.select(uid); self.assertNotIn(uid, g.state['selected'])

    def test_yahtzee_lock_rethrow_confirm_and_return_coins(self):
        g = scene()
        g.state['score'] = 10  # 2026-12-07: 다시 던지기 2회 비용(10점) 확보.
        g.draw_hand()
        g.reveal_hand()
        used = g.state['hand'][:4]
        start_turn = g.state['turn']
        for uid in used:
            g.select(uid)
        self.assertTrue(g.toss('do'))
        self.assertEqual(g.state['phase'], 'RETHROW')
        self.assertEqual(g.state['locked'], [True] * 4)
        self.assertEqual(g.state['turn'], start_turn)
        self.assertEqual(g.state['rethrows_left'], g.rules['rethrowsPerTurn'])
        self.assertFalse(set(used) & set(g.state['draw']))
        self.assertFalse(set(used) & set(g.state['hand']))
        locked_face = g.state['roll_faces'][0]
        self.assertFalse(g.rethrow())
        self.assertTrue(g.toggle_lock(1))
        self.assertTrue(g.rethrow('gae'))
        self.assertEqual(g.state['roll_faces'][0], locked_face)
        self.assertEqual(g.state['roll_batch']['items'], [used[1]])
        self.assertTrue(g.toggle_lock(2))
        self.assertTrue(g.rethrow('geol'))
        self.assertTrue(g.toggle_lock(3))
        self.assertFalse(g.rethrow())
        self.assertTrue(g.confirm_toss())
        self.assertEqual(g.state['phase'], 'MOVE')
        self.assertEqual(g.state['pending']['items'], used)
        self.assertEqual(g.score_preview()['rethrow_penalty'], 10)
        self.assertEqual(g.state['turn'], start_turn + 1)
        self.assertTrue(g.commit(g.preview()))
        self.assertTrue(set(used) <= set(g.state['draw']))
        self.assertEqual(sorted(g.state['hand'] + g.state['draw']), sorted(g.state['deck']))

    def test_roll_faces_survive_commit_and_next_draw(self):
        g = ready(scene('finish'))
        selected = list(g.state['pending']['items'])
        faces = list(g.state['pending']['faces'])
        projection = g.preview()
        self.assertNotIn('arrival', g.state['roll_detail'])
        self.assertTrue(g.commit(projection))
        result = g.state['roll_detail']
        self.assertEqual((result['items'], result['faces']), (selected, faces))
        self.assertEqual(result['arrival'], 'END')
        self.assertEqual(result['value'], projection['value'])

        g = ready(scene('normal:gain'))
        self.assertTrue(g.commit(g.preview()))
        g.draw_hand()
        self.assertEqual(g.state['roll_detail']['faces'].count('flat'), 1)

    def test_commit_rejects_stale_and_double_application(self):
        g = ready(scene()); p = g.preview(); g.edit_unit(g.state['pieces'][0], weight=200)
        self.assertFalse(g.commit(p)); current = g.preview(); self.assertTrue(g.commit(current)); self.assertFalse(g.commit(current))

    def test_reward_choice_shop_and_next_round(self):
        g = scene('reward'); before = g.state['coins']; reward = g.state['reward']['total']
        g.claim_reward(); g.claim_reward(); self.assertEqual(g.state['coins'], before + reward)
        self.assertEqual(g.state['phase'], 'CHOICE'); g.enter_shop(); self.assertEqual(g.state['phase'], 'SHOP')
        g.advance_round(); self.assertEqual(g.state['phase'], 'TRAIT')
        g.set_risk('standard'); self.assertEqual(g.state['phase'], 'PREP')
        g.start_round(); self.assertEqual(g.state['phase'], 'DRAW'); self.assertEqual(g.state['round'], 1)

    def test_finish_shop_purchase_and_next_round_keep_deck(self):
        g = ready(scene('finish'))
        self.assertTrue(g.commit(g.preview()))
        self.assertEqual(g.state['phase'], 'REWARD')
        g.claim_reward()
        g.enter_shop()
        g.state['coins'] = 100
        self.assertTrue(g.buy(0))
        uid = g.state['collection'][-1]['uid']
        self.assertNotIn(uid, g.state['deck'])
        g.toggle_deck(uid)
        g.advance_round()
        g.set_risk('rush')
        g.start_round()
        g.draw_hand()
        # 규칙 v5 정리: 리스크는 정석·질주·잔칫날 3종. 1-2 기본 목표 1000 × 질주 1.25.
        self.assertEqual((g.row['id'], g.state['target']), ('1-2', 1250))
        self.assertIn(uid, g.state['hand'] + g.state['draw'])

    def test_skip_shop_grants_one_extra_interest(self):
        g = scene('choice'); before = g.state['coins']; interest = g.interest()
        g.advance_round(True); g.advance_round(True)
        self.assertEqual(g.state['coins'], before + interest); self.assertEqual(g.state['round'], 1)

    def test_boss_and_master_follow_player_move(self):
        g = ready(scene('boss:combat')); p = g.preview('3')
        self.assertTrue(p['state']['enemies']); self.assertTrue(p['state']['events'][0]['boss_first'])
        self.assertEqual(p['state']['phase'], 'DRAW')

    def test_swap_preserves_unselected_hand_and_refills(self):
        g = scene(); g.draw_hand(); g.reveal_hand(); keep = set(g.state['hand'][2:])
        for uid in g.state['hand'][:2]: g.select(uid)
        g.swap(); self.assertEqual(g.state['phase'], 'DRAW'); self.assertTrue(keep <= set(g.state['hand']))
        self.assertEqual(g.state['last_draw'], [])
        g.draw_hand(); self.assertEqual(g.state['phase'], 'REVEAL'); self.assertEqual(len(g.state['hand']), g.rules['handSize'])
        self.assertEqual(sorted(g.state['hand'] + g.state['draw']), sorted(g.state['deck']))

    def test_duplicate_risk_and_start_do_not_change_the_round(self):
        g = scene()
        g.start(prepare=True)
        self.assertTrue(g.set_risk('standard'))
        before = (g.state['target'], g.state['revision'], g.state['rng'])
        self.assertFalse(g.set_risk('rush'))
        self.assertEqual((g.state['target'], g.state['revision'], g.state['rng']), before)
        self.assertTrue(g.start_round())
        started = (g.state['rng'], g.state['revision'], list(g.state['draw']))
        self.assertFalse(g.start_round())
        self.assertEqual((g.state['rng'], g.state['revision'], g.state['draw']), started)

    def test_finish_movement_precedes_settlement_and_hud_change(self):
        g = ready(scene('finish'))
        for guard in g.state['guards']:
            guard['hp'] = 0  # Isolate movement ordering from the separate COMBAT pause.
        start_score = g.state['score']
        g.active()['carry'] = 25
        reached = False
        scored = False
        for event in g.move_steps():
            if event['type'] == 'step' and event['pos'] == 'END':
                self.assertEqual(g.active()['pos'], 'G')
                self.assertEqual(g.state['score'], start_score)
                self.assertFalse(g.state['pieces'][0]['settled'])
                reached = True
            elif event['type'] == 'score':
                self.assertTrue(reached)
                self.assertEqual(g.state['groups'][0]['pos'], 'END')
                self.assertEqual(event['value']['banked'], 25 + event['delta'])
                self.assertEqual(g.state['score'], start_score + event['value']['banked'])
                self.assertEqual(g.state['groups'][0]['carry'], 0)
                scored = True
        self.assertTrue(reached and scored)
        self.assertTrue(g.state['pieces'][0]['settled'])
        self.assertEqual(g.state['phase'], 'REWARD')

    def test_gate_finish_settles_once(self):
        g = ready(scene('finish')); p = g.preview(); self.assertEqual(p['state']['phase'], 'REWARD')
        self.assertTrue(g.commit(p)); score = g.state['score']; self.assertGreaterEqual(score, g.state['target'])
        self.assertFalse(g.commit(p)); self.assertEqual(g.state['score'], score)

    def test_last_toss_ends_in_loss_without_finish(self):
        g = ready(scene('failure')); p = g.preview(); self.assertEqual(p['state']['phase'], 'LOSE')
