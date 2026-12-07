import unittest
from copy import deepcopy
from tests.helpers import v4_scene as scene, ready

class FeatureTests(unittest.TestCase):
    @staticmethod
    def _monster(game):
        return next(b for b in game.state['guards'] if b['role'] == 'monster')

    def test_boss_waits_outside_vision_without_rng_consumption(self):
        g = scene('boss:outside'); b = self._monster(g); old = (b['pos'], g.state['rng'])
        g.enemy_phase()
        self.assertEqual((b['pos'], g.state['rng']), old); self.assertIsNone(b['targetPieceId'])

    def test_monster_detects_at_three_edges_and_moves_one_step(self):
        g = scene('boss:detect')
        monster = self._monster(g)
        self.assertEqual(len(g.board_path(monster['pos'], '1')) - 1, 3)
        g.enemy_phase()
        self.assertEqual((monster['targetPieceId'], monster['pos']), (0, '3'))

    def test_monster_reselects_a_nearer_visible_piece(self):
        g = scene('boss:detect', pieces=2)
        monster = self._monster(g)
        monster['targetPieceId'] = 0
        g.place(g.state['groups'][1], '3')
        g.enemy_phase()
        self.assertEqual((monster['targetPieceId'], monster['pos']), (1, '3'))
        self.assertEqual(g.state['phase'], 'COMBAT')

    def test_finished_target_is_replaced(self):
        g = scene('boss:combat', pieces=2); b = self._monster(g); b['targetPieceId'] = 0
        g.state['groups'][0]['pos'] = 'END'; g.state['pieces'][0]['settled'] = True
        g.place(g.state['groups'][1], '3'); g.enemy_phase(); self.assertEqual(b['targetPieceId'], 1)

    def test_keepers_never_get_enemy_turns(self):
        g = scene('boss:combat')
        keepers = [b for b in g.state['guards'] if b['role'] != 'monster']
        before = [(b['id'], b['pos']) for b in keepers]
        reports = g.enemy_phase()
        self.assertEqual([(b['id'], b['pos']) for b in keepers], before)
        self.assertEqual(len(reports), 1)

    def test_scout_contact_opens_combat_with_first_contact_flag(self):
        g = scene('boss:combat')
        g.draw_hand(); g.reveal_hand()
        combat = g.fight(g.active(), self._monster(g), True)
        self.assertEqual(g.state['phase'], 'COMBAT')
        self.assertTrue(combat['boss_first'])
        self.assertTrue(g.in_combat_stage('select'))
        self.assertEqual(combat['intent']['kind'], 'attack')
        g.auto_resolve_combat()
        result = next(e for e in g.state['events'] if e.get('type') == 'combat')
        # 2026-12-07: 적이 다가온 전투는 적 선턴이다.
        self.assertEqual(result['events'][0]['side'], 'enemy')
        self.assertGreater(result['player_after'], 0)

    def test_regular_tile_positive_feedback(self):
        g = ready(scene('normal:gain')); p = g.preview('2')
        # Movement and the number combo score become the group's carry.
        self.assertEqual(p['value']['cell_kind'], 'normal')
        self.assertEqual(p['value']['cell_value'], 10 + p['value']['combo_add'])
        self.assertEqual(p['value']['gain'], 10 + p['value']['combo_add'])
        self.assertEqual(p['value']['carry'], p['value']['gain'])
        self.assertEqual(p['score_gain'], 0)

    def test_special_tile_tax_reduces_turn_multiplier(self):
        g = scene('tile:tax')
        g.state['score'] = 200
        ready(g, 'do')
        p = g.preview('5')
        value = p['value']
        self.assertEqual(value['cell_kind'], 'special')
        self.assertEqual(value['special_a'], -.3)
        self.assertEqual(value['a_value'], .7)
        self.assertEqual(value['b_value'], 10 + value['combo_b'])
        self.assertEqual(value['carry'], g._round_score(.7 * value['b_value']))
        self.assertEqual(p['state']['score'], 200)
        self.assertEqual(p['state']['round_mult'], 1)

    def test_all_special_tile_effects(self):
        expected_scores = dict(fortune=60, tax=-30, well=20, haste=10, thorns=50)
        for kind, expected_val in expected_scores.items():
            with self.subTest(tile=kind):
                g = scene('tile:' + kind); p = g.state['pieces'][0]; g.place(g.active(), '5')
                before = deepcopy(p); info = g.apply_tile(g.active())
                self.assertEqual(info['scoreValue'], expected_val)
                if kind == 'well': self.assertEqual(p['hp'] - before['hp'], 25)
                if kind == 'haste': self.assertEqual(p['moveBonus'], 1)
                if kind == 'thorns': self.assertLess(p['hp'], before['hp'])

    def test_preview_leaves_state_rng_and_hp_untouched(self):
        g = ready(scene('boss:combat')); before = deepcopy(g.state)
        first, second = g.preview(), g.preview()
        self.assertEqual(first, second); self.assertEqual(before, g.state)
        self.assertTrue(g.commit(first)); self.assertEqual(g.state['rng'], first['state']['rng'])

    def test_stat_edit_preserves_damage(self):
        g = scene(); p = g.state['pieces'][0]; p['hp'] -= 10
        g.edit_unit(p, weight=p['weight'] + 100)
        self.assertEqual(g.stats(p)['maxHp'] - p['hp'], 10)
        with self.assertRaises(ValueError): g.edit_unit(p, healthScale=float('nan'))

    def test_vision_editor_rejects_invalid_values(self):
        g = scene('boss:detect'); b = self._monster(g); g.edit_unit(b, visionRange=6)
        self.assertEqual(b['visionRange'], 6)
        for value in [-1, 31, 1.5]:
            with self.assertRaises(ValueError): g.edit_unit(b, visionRange=value)

    def test_shop_deducts_money_once(self):
        g = scene('product:stick:wood'); before = g.state['coins']; cost = g.price(g.product(g.state['shop'][0])['price'])
        self.assertTrue(g.buy(0)); self.assertEqual(g.state['coins'], before - cost)
        self.assertFalse(g.buy(0)); self.assertEqual(g.state['coins'], before - cost)

    def test_same_number_rules_and_joker_substitution(self):
        g = scene()
        make = lambda *types: [g.add_item(kind) for kind in types]
        self.assertEqual(g.poker(make('coin1', 'coin2', 'coin3', 'coin4'))['id'], 'straight')
        self.assertEqual(g.poker(make('coin1', 'coin1', 'coin2', 'coin2'))['id'], 'twoPair')
        three = g.poker(make('coin3', 'coin3', 'joker', 'coin5'))
        self.assertEqual((three['id'], three['jokerRanks']), ('three', [3]))

    def test_probability_table_is_normalized_and_read_only(self):
        g = scene('hand:backdo'); g.draw_hand()
        items = sorted(g.state['hand'], key=lambda uid: not g.sticks[g.item(uid)['type']].get('marked', False))[:4]
        before = deepcopy(g.state); odds = g.outcomes(items)
        self.assertAlmostEqual(sum(r['probability'] for r in odds.values()), 1)
        self.assertGreater(odds['backdo']['probability'], 0)
        self.assertEqual(g.state, before)

    def test_capacity_and_trait_management(self):
        g = scene('shop'); old = g.state['capacity']; self.assertTrue(g.expand_capacity())
        self.assertEqual(g.state['capacity'], old + 1)
        self.assertTrue(g.upgrade_deck_trait(0)); self.assertEqual(g.state['deck_traits'][0]['level'], 2)
        g.remove_deck_trait(0); self.assertEqual(g.state['deck_traits'], [])

    def test_draw_motion_validation_and_defaults(self):
        from editor_data import validate_data
        g = scene()
        data = deepcopy(g.data)
        motion = data['presentation']['motion']
        self.assertEqual((motion['drawMs'], motion['drawStaggerMs'], motion['drawArcPx'], motion['drawAngleDeg']), (340, 45, 24, -8))
        for key in ('drawMs', 'drawStaggerMs', 'drawArcPx', 'drawAngleDeg'):
            motion.pop(key)
        validate_data(data)
        for key, bad in (('drawMs', 10), ('drawStaggerMs', -1), ('drawArcPx', 200), ('drawAngleDeg', 120)):
            broken = deepcopy(data)
            broken['presentation']['motion'][key] = bad
            with self.assertRaises(ValueError):
                validate_data(broken)

    def test_yut_board_routes_and_obstacles(self):
        g = scene('round:1')
        self.assertFalse(g.is_grid)
        self.assertEqual(g.board['size'], 6)
        self.assertEqual(g.board['id'], '1-2')
        # 6x6 전통 윷판의 대각선 지름길을 따라 이동하고, 벽([2,0] = '8')은 통과할 수 없다.
        g.place(g.active(), '5')
        ready(g, 'mo')
        dests = g.destinations()
        self.assertEqual([step['pos'] for step in dests['C']], ['a1', 'a2', 'C'])
        self.assertNotIn('8', dests)
        self.assertNotIn('9', dests)
        # 2-2(6x6)의 a2([3,2]) 벽은 통과할 수 없어 대각선으로 중앙에 닿지 못한다.
        g2 = ready(scene('round:4'), 'mo')
        self.assertEqual(g2.board['id'], '2-2')
        g2.place(g2.active(), '5')
        blocked_dests = g2.destinations()
        self.assertNotIn('C', blocked_dests)
        self.assertIn('a1', blocked_dests)
        obstacles = set(g2.obstacles)
        self.assertIn('a2', obstacles)
        self.assertFalse(set(blocked_dests) & obstacles)
        for path in blocked_dests.values():
            self.assertFalse({step['pos'] for step in path} & obstacles)

    def test_move_limit_caps_range_and_shop_adjusts_next_round(self):
        g = scene('shop', pieces=3)
        self.assertEqual(g.move_limit(g.state['templates'][0]), 5)
        self.assertTrue(g.set_move_limit(0, -1))
        self.assertTrue(g.set_move_limit(0, -1))
        self.assertEqual(g.move_limit(g.state['templates'][0]), 3)
        # Clamp bounds 1..8
        for _ in range(10):
            g.set_move_limit(1, 1)
        self.assertEqual(g.move_limit(g.state['templates'][1]), 8)
        self.assertFalse(g.set_move_limit(1, 1))
        for _ in range(10):
            g.set_move_limit(2, -1)
        self.assertEqual(g.move_limit(g.state['templates'][2]), 1)
        self.assertFalse(g.set_move_limit(2, -1))
        # 다음 라운드의 전통 윷판(6칸 변)에서도 모(5칸)를 이동 상한 3칸으로 제한한다.
        g.advance_round()
        g.set_risk('standard')
        g.start_round()
        self.assertEqual(g.move_limit(g.state['pieces'][0]), 3)
        ready(g, 'mo')
        dests = g.destinations()
        self.assertTrue(dests)
        self.assertLessEqual(max(len(path) for path in dests.values()), 3)

    def test_grid_round_backdo_returns_to_previous_tile(self):
        g = scene('round:1')
        g.place(g.active(), '1')
        g.draw_hand(); g.reveal_hand()
        marked = next((uid for uid in g.state['hand'] if g.sticks[g.item(uid)['type']].get('marked')), None)
        if marked is None:
            marked = g.add_item('marked')
            g.state['hand'][0] = marked
            g.state['deck'].append(marked)
        chosen = [marked] + [u for u in g.state['hand'] if u != marked][:3]
        for u in chosen:
            g.select(u)
        self.assertTrue(g.toss('backdo'))
        self.assertTrue(g.confirm_toss())
        self.assertEqual(g.route_options(), ['back'])
        proj = g.preview('back')
        self.assertIsNone(proj['arrival'])

    def test_caught_piece_returns_to_start_with_full_hp_and_round_continues(self):
        g = scene('round:0')
        g.state['tosses'] = 5
        g.active()['carry'] = 75
        g.place(g.active(), '1')
        g.state['pieces'][0]['hp'] = 1
        g.state['guards'][0]['hp'] = 10000  # The hand attack must not kill the scout first.
        ready(g, 'do')
        proj = g.preview('2')
        self.assertEqual(proj['value']['cell_value'], 0)
        self.assertEqual(proj['value']['gain'], 0)
        self.assertTrue(g.commit(proj))
        grp = g.active()
        self.assertIsNotNone(grp)
        self.assertIsNone(grp['pos'])
        self.assertEqual(grp['history'], [])
        self.assertEqual(grp['carry'], 0)
        self.assertFalse(g.state['pieces'][0]['dead'])
        self.assertEqual(g.state['pieces'][0]['hp'], g.stats(g.state['pieces'][0])['maxHp'])
        self.assertEqual(g.state['phase'], 'DRAW')
        self.assertTrue(g.state['events'][-1]['caught'])
        self.assertFalse(g.state['events'][-1]['win'])

    def test_only_scouts_move_and_avoid_walls_start_join_and_gate(self):
        g = scene('round:3')  # 2-1: wall at '12', elite at '2', scout at '7'
        elite = next(b for b in g.state['guards'] if b['kind'] == 'trailScout')
        scout = next(b for b in g.state['guards'] if b['kind'] == 'scout')
        elite['pos'] = '4'
        g.place(g.active(), '5')
        self.assertEqual(scout['next'], '6')
        self.assertIsNone(elite['next'])
        g.enemy_phase()
        self.assertEqual(elite['pos'], '4')
        self.assertEqual(scout['pos'], '6')
        self.assertEqual(scout['next'], '5')
        # Scout never enters 'J' or 'G'
        scout['pos'] = '19'
        for forbidden in ('J', 'G'):
            g.place(g.active(), forbidden)
            self.assertIsNone(scout['next'])
            g.enemy_phase()
            self.assertEqual(scout['pos'], '19')
        # Scout never crosses '0'
        scout['pos'] = '1'
        g.place(g.active(), '19')
        self.assertIsNone(scout['next'])
        g.enemy_phase()
        self.assertEqual(scout['pos'], '1')
        # Scout detours around wall '12' rather than entering it
        scout['pos'] = '11'
        scout['visionRange'] = 12
        g.place(g.active(), '13')
        self.assertEqual(scout['next'], '10')
        g.enemy_phase()
        self.assertEqual(scout['pos'], '10')

    def test_master_announces_one_turn_ahead_and_changes_one_tile_every_three_turns(self):
        g = scene('round:1')  # 1-2 has 2 special tiles
        g.data['gameMaster']['eventsV4']['weights'] = {'tile': 1}
        before_tiles = deepcopy(g.plan_now()['tiles'])
        self.assertIsNone(g.state['master_next'])
        g.state['turn'] = 1
        self.assertIsNone(g.master_phase())
        self.assertIsNone(g.state['master_next'])
        self.assertEqual(g.plan_now()['tiles'], before_tiles)
        g.state['turn'] = 2
        res2 = g.master_phase()
        self.assertEqual((res2['kind'], res2['event']), ('announce', 'tile'))
        self.assertEqual(res2['line'], res2['change']['announce_line'])
        announced = deepcopy(g.state['master_next'])
        self.assertIsNotNone(announced)
        self.assertEqual(announced['turn'], 3)
        self.assertEqual(g.plan_now()['tiles'], before_tiles)
        g.state['turn'] = 3
        res3 = g.master_phase()
        self.assertEqual((res3['kind'], res3['event']), ('apply', 'tile'))
        self.assertEqual(res3['line'], res3['change']['line'])
        self.assertIsNone(g.state['master_next'])
        after_tiles = g.plan_now()['tiles']
        changed = [(b, a) for b, a in zip(before_tiles, after_tiles) if b != a]
        self.assertEqual(len(changed), 1)
        self.assertEqual((changed[0][1]['pos'], changed[0][1]['type']), (announced['pos'], announced['type']))
        self.assertNotEqual(changed[0][0]['type'], changed[0][1]['type'])
        g.state['turn'] = 4
        self.assertIsNone(g.master_phase())
        self.assertIsNone(g.state['master_next'])
        g.state['turn'] = 5
        g.master_phase()
        self.assertEqual(g.state['master_next']['turn'], 6)
        snap5 = deepcopy(g.plan_now()['tiles'])
        g.state['turn'] = 6
        g.master_phase()
        self.assertIsNone(g.state['master_next'])
        diff6 = [(b, a) for b, a in zip(snap5, g.plan_now()['tiles']) if b != a]
        self.assertEqual(len(diff6), 1)
